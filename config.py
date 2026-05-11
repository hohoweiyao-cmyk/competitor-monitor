import os
import json
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")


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
                    if not item.get("enabled", True):
                        continue
                    accounts.append(Account(
                        name=item["name"],
                        url=item["url"],
                        platform=platform,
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
