import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
ADMIN_IDS: list[int] = [
    int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()
]
MASTER_USERNAME: str = os.getenv("MASTER_USERNAME", "@master")
MASTER_CHAT_ID: int = int(os.getenv("MASTER_CHAT_ID", "0"))

SHEETS_WEBHOOK_URL: str = os.getenv("SHEETS_WEBHOOK_URL", "")
