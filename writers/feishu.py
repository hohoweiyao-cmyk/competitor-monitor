"""飞书多维表格写入器"""

import time
import requests
from config import Config

AUTH_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
BITABLE_URL = "https://open.feishu.cn/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records"


class FeishuWriter:
    def __init__(self, config: Config):
        self.config = config
        self._token = self._get_token()

    def _get_token(self) -> str:
        resp = requests.post(AUTH_URL, json={
            "app_id": self.config.feishu_app_id,
            "app_secret": self.config.feishu_app_secret,
        }, timeout=10)
        data = resp.json()
        if data.get("code") != 0:
            raise RuntimeError(f"获取飞书 token 失败: {data}")
        return data["tenant_access_token"]

    def write(self, posts: list[dict]):
        """写入数据到飞书多维表格，自动去重更新"""
        base_url = BITABLE_URL.format(
            app_token=self.config.feishu_app_token,
            table_id=self.config.feishu_table_id,
        )

        # 拉取现有记录，建立 note_id -> record_id 映射
        existing = self._list_existing(base_url)

        to_create = []
        to_update = []

        for post in posts:
            note_id = post["note_id"]
            if note_id in existing:
                # 更新已有记录
                to_update.append({
                    "record_id": existing[note_id],
                    "fields": self._format_fields(post),
                })
            else:
                # 创建新记录
                to_create.append({"fields": self._format_fields(post)})

        # 批量创建
        if to_create:
            for i in range(0, len(to_create), 500):
                batch = to_create[i:i + 500]
                resp = requests.post(
                    f"{base_url}/batch_create",
                    headers=self._headers(),
                    json={"records": batch},
                    timeout=30,
                )
                data = resp.json()
                if data.get("code") != 0:
                    print(f"  [!] 飞书批量创建失败: {data}")
                else:
                    print(f"  [+] 新增 {len(batch)} 条记录")
                time.sleep(0.6)

        # 批量更新
        if to_update:
            for i in range(0, len(to_update), 500):
                batch = to_update[i:i + 500]
                resp = requests.post(
                    f"{base_url}/batch_update",
                    headers=self._headers(),
                    json={"records": batch},
                    timeout=30,
                )
                data = resp.json()
                if data.get("code") != 0:
                    print(f"  [!] 飞书批量更新失败: {data}")
                else:
                    print(f"  [~] 更新 {len(batch)} 条记录")
                time.sleep(0.6)

    def _list_existing(self, base_url: str) -> dict[str, str]:
        """返回 {note_id: record_id} 映射"""
        result = {}
        page_token = None

        while True:
            params = {"page_size": 500}
            if page_token:
                params["page_token"] = page_token

            resp = requests.get(
                base_url,
                headers=self._headers(),
                params=params,
                timeout=30,
            )
            data = resp.json()
            if data.get("code") != 0:
                print(f"  [!] 飞书读取记录失败: {data}")
                break

            items = data.get("data", {}).get("items") or []
            for item in items:
                note_id = item.get("fields", {}).get("笔记ID", "")
                if note_id:
                    result[note_id] = item["record_id"]

            if not data.get("data", {}).get("has_more"):
                break
            page_token = data.get("data", {}).get("page_token", "")

        return result

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    def _format_fields(self, post: dict) -> dict:
        return {
            "平台": post.get("platform", ""),
            "账号": post.get("account_name", ""),
            "笔记ID": post.get("note_id", ""),
            "标题": post.get("title", ""),
            "描述": post.get("description", ""),
            "链接": {"link": post.get("url", ""), "text": "查看原文"},
            "播放量": post.get("play_count", 0),
            "点赞数": post.get("like_count", 0),
            "评论数": post.get("comment_count", 0),
            "收藏数": post.get("collect_count", 0),
            "分享数": post.get("share_count", 0),
            "粉丝数": post.get("follower_count", 0),
            "作者": post.get("author_name", ""),
            "发布时间": int(post["publish_time"].timestamp() * 1000) if post.get("publish_time") else None,
            "内容类型": post.get("media_type", ""),
            "视频时长(秒)": post.get("duration", 0),
            "认证类型": post.get("verify", ""),
            "OCR文字内容": post.get("ocr_content", ""),
        }
