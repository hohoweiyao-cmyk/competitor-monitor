#!/usr/bin/env python3
"""对标账号数据拉取工具 — 支持抖音、小红书，输出到飞书多维表格"""

import asyncio
import sys
from datetime import datetime

from playwright.async_api import async_playwright

from config import Config, update_account_name
from scrapers.douyin import DouyinScraper
from scrapers.xiaohongshu import XiaohongshuScraper
from writers.feishu import FeishuWriter

LOGIN_CHECKS = {
    "douyin": {
        "url": "https://www.douyin.com",
        "cookie_key": "odin_tt",
        "name": "抖音",
    },
    "xiaohongshu": {
        "url": "https://www.xiaohongshu.com",
        "cookie_key": "web_session",
        "name": "小红书",
    },
}


async def check_login(page, platform: str) -> bool:
    """检查指定平台是否已登录"""
    check = LOGIN_CHECKS.get(platform)
    if not check:
        return True

    # 先检查已有 cookie
    cookies = await page.context.cookies()
    for c in cookies:
        if check["cookie_key"] in c.get("name", ""):
            return True

    # 访问首页触发登录跳转
    await page.goto(check["url"], wait_until="domcontentloaded")
    await page.wait_for_timeout(2000)

    cookies = await page.context.cookies()
    for c in cookies:
        if check["cookie_key"] in c.get("name", ""):
            return True

    return False


async def main():
    config = Config.load()

    if not config.enabled_accounts:
        print("[!] accounts.json 中没有启用的账号，请先配置对标账号")
        sys.exit(1)

    if not config.feishu_app_id:
        print("[!] 请先复制 .env.example 为 .env 并填入飞书应用配置")
        sys.exit(1)

    print(f"[*] 共 {len(config.enabled_accounts)} 个对标账号")
    print(f"[*] 拉取最近 {config.fetch_days} 天的内容")
    print()

    print(f"[*] 连接 Chrome ({config.chrome_cdp_url}) ...")
    async with async_playwright() as p:
        try:
            browser = await p.chromium.connect_over_cdp(config.chrome_cdp_url)
        except Exception as e:
            print(f"[!] 无法连接 Chrome: {e}")
            print("[!] 请先运行 bash start_chrome.sh 启动 Chrome 远程调试")
            sys.exit(1)

        context = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = await context.new_page()

        # 检查各平台登录状态（只检查有启用的平台）
        platforms_needed = {a.platform for a in config.enabled_accounts}
        login_ok = set()

        for platform in platforms_needed:
            name = LOGIN_CHECKS.get(platform, {}).get("name", platform)
            print(f"[*] 检查 {name} 登录状态...")
            if await check_login(page, platform):
                print(f"  [+] {name} 已登录")
                login_ok.add(platform)
            else:
                print(f"  [!] {name} 未登录，请在 Chrome 中登录后重试")
                print(f"      登录地址: {LOGIN_CHECKS[platform]['url']}")

        if not login_ok:
            print("\n[!] 所有平台都未登录，请先在 Chrome 中登录抖音/小红书")
            await page.close()
            sys.exit(1)

        print()

        all_posts = []

        for i, account in enumerate(config.enabled_accounts, 1):
            if account.platform not in login_ok:
                name = LOGIN_CHECKS.get(account.platform, {}).get("name", account.platform)
                print(f"[{i}/{len(config.enabled_accounts)}] {account.platform}: {account.name} -> 跳过 ({name}未登录)")
                continue

            print(f"[{i}/{len(config.enabled_accounts)}] {account.platform}: {account.name}")

            if account.platform == "douyin":
                scraper = DouyinScraper(page, config)
            elif account.platform == "xiaohongshu":
                scraper = XiaohongshuScraper(page, config)
            else:
                print(f"  [!] 不支持的平台: {account.platform}")
                continue

            try:
                posts = await scraper.scrape(account)
                print(f"  -> 获取到 {len(posts)} 条内容")
                all_posts.extend(posts)
                # 自动更新账号名称（作者可能改了昵称）
                if posts:
                    actual_name = posts[0].get("author_name", "")
                    if actual_name and actual_name != account.name:
                        print(f"  [*] 昵称已更新: {account.name} -> {actual_name}")
                        update_account_name(account.url, actual_name)
            except Exception as e:
                print(f"  [!] 拉取失败: {e}")
                continue

            # 账号之间间隔一下，避免触发风控
            await asyncio.sleep(3)

        await page.close()

    if all_posts:
        print(f"\n[*] 共获取 {len(all_posts)} 条内容，开始写入飞书...")
        try:
            writer = FeishuWriter(config)
            writer.write(all_posts)
            print(f"[+] 写入完成")
        except Exception as e:
            print(f"[!] 飞书写入失败: {e}")
    else:
        print("\n[-] 没有获取到任何内容")

    print(f"\n[*] 完成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")


if __name__ == "__main__":
    asyncio.run(main())
