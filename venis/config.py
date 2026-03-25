import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
VENICE_API_KEY = os.getenv("VENICE_API_KEY")
ADMIN_IDS = [int(id.strip()) for id in os.getenv("ADMIN_IDS", "").split(",") if id.strip()]
LOG_CHANNEL_ID = int(os.getenv("LOG_CHANNEL_ID", "0"))

# Цены подписок (по умолчанию)
SUBSCRIPTION_PRICES = {
    "3days": int(os.getenv("SUBSCRIPTION_3DAYS_PRICE", "50")),
    "week": int(os.getenv("SUBSCRIPTION_WEEK_PRICE", "100")),
    "month": int(os.getenv("SUBSCRIPTION_MONTH_PRICE", "300"))
}

BASE_DIR = Path(__file__).parent

# Черно-белая цветовая схема
COLORS = {
    "black": "⚫️",
    "white": "⚪️",
    "separator": "▬" * 20
}