import os
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")


def normalize_account_url(url: str) -> str:
    """标准化账号链接：去掉尾部斜杠和追踪参数，用于去重比对"""
    url = url.strip().rstrip("/")
    url = re.sub(r"[?&](utm_\w+|source|from|share_id|previous_page|_t|_t_id)=[^&]*", "", url)
    url = re.sub(r"\?$", "", url)
    return url


def update_account_name(url: str, new_name: str) -> bool:
    """按 URL 匹配更新 accounts.json 中的账号名称，返回是否更新成功"""
    accounts_file = BASE_DIR / "accounts.json"
    if not accounts_file.exists():
        return False
    data = json.loads(accounts_file.read_text())
    normalized = normalize_account_url(url)
    for platform in ("douyin", "xiaohongshu"):
        for item in data.get(platform, []):
            if normalize_account_url(item.get("url", "")) == normalized:
                if item.get("name") != new_name:
                    item["name"] = new_name
                    accounts_file.write_text(json.dumps(data, ensure_ascii=False, indent=2))
                return True
    return False


@dataclass
class Account:
    name: str
    url: str
    platform: str
    enabled: bool = True


@dataclass
class Config:
    feishu_app_id: str
    feishu_app_secret: str
    feishu_app_token: str
    feishu_table_id: str
    chrome_cdp_url: str = "http://localhost:9222"
    fetch_days: int = 7
    max_posts_per_account: int = 30
    accounts: list[Account] = field(default_factory=list)

    @property
    def enabled_accounts(self) -> list["Account"]:
        return [a for a in self.accounts if a.enabled]

    @classmethod
    def load(cls) -> "Config":
        accounts = []
        accounts_file = BASE_DIR / "accounts.json"
        example_file = BASE_DIR / "accounts.example.json"
        if not accounts_file.exists() and example_file.exists():
            import shutil
            shutil.copy(example_file, accounts_file)
        if accounts_file.exists():
            data = json.loads(accounts_file.read_text())
            for platform in ("douyin", "xiaohongshu"):
                for item in data.get(platform, []):
                    accounts.append(Account(
                        name=item["name"],
                        url=item["url"],
                        platform=platform,
                        enabled=item.get("enabled", True),
                    ))

        return cls(
            feishu_app_id=os.getenv("FEISHU_APP_ID", ""),
            feishu_app_secret=os.getenv("FEISHU_APP_SECRET", ""),
            feishu_app_token=os.getenv("FEISHU_APP_TOKEN", ""),
            feishu_table_id=os.getenv("FEISHU_TABLE_ID", ""),
            chrome_cdp_url=os.getenv("CHROME_CDP_URL", "http://localhost:9222"),
            fetch_days=int(os.getenv("FETCH_DAYS", "7")),
            max_posts_per_account=int(os.getenv("MAX_POSTS_PER_ACCOUNT", "30")),
            accounts=accounts,
        )
