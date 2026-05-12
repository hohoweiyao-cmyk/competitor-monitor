"""诊断脚本 v4：dump 所有 aweme 相关 URL"""
import asyncio
import json
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")

        target = "https://www.douyin.com/user/MS4wLjABAAAA5VtZxbnWgQclkM8k-b4A7J3P8cJrHHyKemhr8sfedPE"
        page = await browser.contexts[0].new_page()

        all_urls = []

        def on_response(response):
            url = response.url
            all_urls.append(url)
            # 捕获所有包含 aweme 的响应
            if "aweme" in url:
                print(f"  [aweme] {url[:150]}")

        page.on("response", on_response)

        try:
            print(f"访问: {target}")
            await page.goto(target, wait_until="domcontentloaded", timeout=30000)
            print(f"加载完成，当前 URL: {page.url[:120]}")
            await page.wait_for_timeout(3000)

            # 尝试点击作品标签
            try:
                # Douyin 页面上可能有多个标签
                tabs = page.locator('[role="tab"], [class*="tab"], .tab-item, [data-e2e*="tab"]')
                count = await tabs.count()
                print(f"找到 {count} 个 tab 元素")
                for i in range(min(count, 10)):
                    text = await tabs.nth(i).text_content()
                    print(f"  tab {i}: '{text}'")
                    if text and "作品" in text:
                        await tabs.nth(i).click()
                        print(f"  点击了: '{text}'")
                        await page.wait_for_timeout(5000)
                        break
            except Exception as e:
                print(f"点击 tab 失败: {e}")

            # 滚动
            for i in range(3):
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await asyncio.sleep(2)
            await page.wait_for_timeout(2000)

            # 统计 URL
            aweme_urls = [u for u in all_urls if "aweme" in u]
            print(f"\n=== 共 {len(all_urls)} 个请求, {len(aweme_urls)} 个包含 aweme ===")
            for u in aweme_urls:
                print(f"  {u[:200]}")

            # 找出 post 相关的
            post_urls = [u for u in all_urls if "post" in u.lower()]
            print(f"\n=== post 相关请求 ({len(post_urls)}) ===")
            for u in post_urls:
                print(f"  {u[:200]}")

        finally:
            page.remove_listener("response", on_response)
            await page.close()

asyncio.run(main())
