"""小红书对标账号数据采集器 — 通过 CDP 拦截 API 响应提取数据"""

import asyncio
from datetime import datetime, timedelta
from playwright.async_api import Page

from config import Account, Config


class XiaohongshuScraper:
    def __init__(self, page: Page, config: Config):
        self.page = page
        self.config = config
        self._responses: list[dict] = []

    async def scrape(self, account: Account) -> list[dict]:
        """拉取单个小红书账号的最近笔记"""
        self._responses = []

        def on_response(response):
            url = response.url
            if any(kw in url for kw in [
                "/api/sns/web/v1/user/otherinfo",
                "/api/sns/web/v1/user_posted",
                "/api/sns/web/v1/feed",
                "/api/sns/web/v1/note/",
            ]):
                self._responses.append({"url": url, "future": response.json()})

        self.page.on("response", on_response)

        try:
            # 访问用户主页
            await self.page.goto(account.url, wait_until="domcontentloaded")
            await self.page.wait_for_timeout(3000)

            # 滚动触发懒加载
            for _ in range(3):
                await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(1.5)

            await self.page.wait_for_timeout(2000)

            # 解析所有拦截到的响应
            follower_count = 0
            posts = []

            for item in self._responses:
                try:
                    body = await item["future"]
                except Exception:
                    continue

                url = item["url"]
                if not isinstance(body, dict):
                    continue

                # 用户信息
                if "user/otherinfo" in url:
                    data = body.get("data", {})
                    user_data = data.get("user_info", data.get("data", data))
                    if isinstance(user_data, dict):
                        fans = user_data.get("fans", user_data.get("follower_count", 0))
                        follower_count = int(str(fans).replace(",", "")) if fans else 0

                # 用户笔记列表
                elif "user_posted" in url:
                    data = body.get("data", {})
                    for note in data.get("notes", []):
                        post = self._parse_note(note, follower_count, account)
                        if post:
                            posts.append(post)

                # 笔记详情
                elif "/feed" in url:
                    for entry in body.get("data", {}).get("items", []):
                        note_card = entry.get("note_card", {})
                        if note_card:
                            post = self._parse_note(note_card, follower_count, account)
                            if post and post["note_id"] not in {p["note_id"] for p in posts}:
                                posts.append(post)

            # 过滤最近 N 天
            cutoff = datetime.now() - timedelta(days=self.config.fetch_days)
            posts = [p for p in posts if p.get("publish_time") and p["publish_time"] >= cutoff]

            if self.config.max_posts_per_account > 0:
                posts = posts[:self.config.max_posts_per_account]

            return posts

        finally:
            self.page.remove_listener("response", on_response)

    def _parse_note(self, note: dict, follower_count: int, account: Account) -> dict:
        try:
            note_id = note.get("note_id", "")
            title = note.get("title", "") or note.get("display_title", "")

            desc = note.get("desc", "") or ""

            interact = note.get("interact_info", {})
            liked = self._parse_count(interact.get("liked_count", 0))
            collected = self._parse_count(interact.get("collected_count", 0))
            comment = self._parse_count(interact.get("comment_count", 0))
            shared = self._parse_count(interact.get("share_count", 0))
            viewed = self._parse_count(interact.get("viewed_count", interact.get("view_count", 0)))

            pub_time = note.get("time", 0)
            if pub_time and pub_time > 1000000000000:
                pub_time = pub_time / 1000
            publish_time = datetime.fromtimestamp(pub_time) if pub_time else None

            user_info = note.get("user", {})
            author_name = user_info.get("nickname", "") or user_info.get("name", "")

            note_url = f"https://www.xiaohongshu.com/explore/{note_id}"
            xsec_token = note.get("xsec_token", "")
            if xsec_token:
                note_url += f"?xsec_token={xsec_token}"

            return {
                "platform": "xiaohongshu",
                "account_name": account.name,
                "note_id": note_id,
                "title": title[:200] if title else "",
                "description": desc[:500] if desc else "",
                "url": note_url,
                "play_count": viewed,
                "like_count": liked,
                "comment_count": comment,
                "collect_count": collected,
                "share_count": shared,
                "follower_count": follower_count,
                "author_name": author_name,
                "publish_time": publish_time,
            }
        except Exception:
            return None

    @staticmethod
    def _parse_count(value) -> int:
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            s = value.strip().replace(",", "")
            if s.endswith("万"):
                return int(float(s[:-1]) * 10000)
            try:
                return int(s)
            except ValueError:
                return 0
        return 0
