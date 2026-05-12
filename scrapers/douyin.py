"""抖音对标账号数据采集器 — 通过 CDP 拦截 API 响应提取数据"""

import asyncio
import json
import re
from datetime import datetime, timedelta
from playwright.async_api import Page

from config import Account, Config


class DouyinScraper:
    def __init__(self, page: Page, config: Config):
        self.page = page
        self.config = config
        self._responses: list[dict] = []

    async def scrape(self, account: Account) -> list[dict]:
        """拉取单个抖音账号的最近内容"""
        self._responses = []

        # 监听 API 响应
        def on_response(response):
            url = response.url
            if any(kw in url for kw in [
                "aweme/v1/web/user/profile/",
                "aweme/v1/web/aweme/post",
                "aweme/v1/web/aweme/detail",
                "/aweme/post",
            ]):
                self._responses.append({"url": url, "future": response.json()})

        self.page.on("response", on_response)

        try:
            # 访问用户主页，触发 API 调用
            await self.page.goto(account.url, wait_until="domcontentloaded")
            await self.page.wait_for_timeout(3000)

            # 滚动触发懒加载更多视频
            for _ in range(5):
                await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(2)

            # 等待 API 响应解析完成
            await self.page.wait_for_timeout(2000)

            follower_count = None
            posts = []
            aweme_bodies = []

            # 第一轮：收集所有响应数据
            for item in self._responses:
                try:
                    body = await item["future"]
                except Exception:
                    continue
                url = item["url"]
                if not body or not isinstance(body, dict):
                    continue

                if "user/profile/" in url:
                    user = body.get("user", {})
                    fc = user.get("follower_count", 0) or user.get("total_fans", 0)
                    if fc:
                        follower_count = fc

                elif "aweme/post" in url:
                    aweme_bodies.append(body)

                elif "aweme/detail" in url:
                    aweme_detail = body.get("aweme_detail")
                    if aweme_detail:
                        aweme_bodies.append({"aweme_list": [aweme_detail]})

            # 第二轮：用拿到的粉丝数解析帖子
            for body in aweme_bodies:
                for aweme in body.get("aweme_list", []):
                    post = self._parse_aweme(aweme, follower_count, account)
                    if post:
                        posts.append(post)

            # 过滤：只保留最近 N 天的内容
            cutoff = datetime.now() - timedelta(days=self.config.fetch_days)
            posts = [p for p in posts if p.get("publish_time") and p["publish_time"] >= cutoff]

            # 限制数量
            if self.config.max_posts_per_account > 0:
                posts = posts[:self.config.max_posts_per_account]

            return posts

        finally:
            self.page.remove_listener("response", on_response)

    def _parse_aweme(self, aweme: dict, follower_count, account: Account) -> dict:
        """解析单条 aweme 数据"""
        try:
            aweme_id = aweme.get("aweme_id", "")

            # 统计数据
            statistics = aweme.get("statistics", {})
            comment_count = statistics.get("comment_count", 0)
            digg_count = statistics.get("digg_count", 0)
            share_count = statistics.get("share_count", 0)
            collect_count = statistics.get("collect_count", 0)
            play_count = statistics.get("play_count", 0)

            # 标题和描述
            desc = aweme.get("desc", "") or ""

            # 发布时间
            create_time = aweme.get("create_time", 0)
            publish_time = datetime.fromtimestamp(create_time) if create_time else None

            # 作者信息
            author = aweme.get("author", {})
            author_name = author.get("nickname", "") or author.get("short_id", "")

            # 如果 user/profile 没拿到粉丝数，尝试从 author 字段提取
            fc = follower_count
            if not fc:
                fc = author.get("follower_count", 0) or author.get("total_fans", 0)

            # 视频链接
            share_url = aweme.get("share_url", "")
            if not share_url:
                share_url = f"https://www.douyin.com/video/{aweme_id}"

            # 内容类型
            media_type_raw = aweme.get("media_type", 0)
            media_type = "视频" if media_type_raw == 4 else ("图集" if media_type_raw == 2 else str(media_type_raw))

            # 视频时长（毫秒转秒）
            video = aweme.get("video", {}) or {}
            duration_ms = video.get("duration", 0)
            duration_sec = round(duration_ms / 1000) if duration_ms else 0

            # 认证类型
            author_info = aweme.get("author", {}) or {}
            verify = author_info.get("enterprise_verify_reason", "") or author_info.get("custom_verify", "") or "未认证"

            # OCR 文字内容
            seo_info = aweme.get("seo_info", {}) or {}
            ocr_content = seo_info.get("ocr_content", "") or ""

            return {
                "platform": "douyin",
                "account_name": account.name,
                "note_id": aweme_id,
                "title": desc[:200] if desc else "",
                "description": desc,
                "url": share_url,
                "play_count": play_count or 0,
                "like_count": digg_count or 0,
                "comment_count": comment_count or 0,
                "collect_count": collect_count or 0,
                "share_count": share_count or 0,
                "follower_count": fc or 0,
                "author_name": author_name,
                "publish_time": publish_time,
                "media_type": media_type,
                "duration": duration_sec,
                "verify": verify,
                "ocr_content": ocr_content,
            }
        except Exception:
            return None
