import sqlite3
from typing import Dict, Optional
from datetime import datetime, timedelta
from contextlib import contextmanager
from config import SUBSCRIPTION_PRICES

class Database:
    def __init__(self, db_path="users.db"):
        self.db_path = db_path
        self.init_db()
    
    @contextmanager
    def get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def init_db(self):
        with self.get_conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    mode TEXT DEFAULT 'normal',
                    subscription_type TEXT,
                    subscription_expiry TEXT,
                    images_generated_today INTEGER DEFAULT 0,
                    last_image_date TEXT
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS subscriptions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    type TEXT,
                    amount INTEGER,
                    purchase_date TEXT,
                    expiry_date TEXT
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS config (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            
            # Сохраняем цены подписок в конфиг
            conn.execute("""
                INSERT OR REPLACE INTO config (key, value) VALUES 
                ('subscription_3days', ?),
                ('subscription_week', ?),
                ('subscription_month', ?)
            """, (str(SUBSCRIPTION_PRICES["3days"]), str(SUBSCRIPTION_PRICES["week"]), str(SUBSCRIPTION_PRICES["month"])))
            
            conn.commit()
    
    def get_user(self, user_id: int) -> Optional[Dict]:
        with self.get_conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
            return dict(row) if row else None
    
    def create_user(self, user_id: int, username: str = None):
        with self.get_conn() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO users (user_id, username, mode) VALUES (?, ?, 'normal')",
                (user_id, username)
            )
            conn.commit()
    
    def set_mode(self, user_id: int, mode: str):
        with self.get_conn() as conn:
            conn.execute("UPDATE users SET mode = ? WHERE user_id = ?", (mode, user_id))
            conn.commit()
    
    def get_mode(self, user_id: int) -> str:
        user = self.get_user(user_id)
        return user.get("mode", "normal") if user else "normal"
    
    def check_daily_limit(self, user_id: int):
        user = self.get_user(user_id)
        if not user:
            return True, 0
        
        today = datetime.now().strftime("%Y-%m-%d")
        last_date = user.get("last_image_date", "")
        
        if last_date != today:
            with self.get_conn() as conn:
                conn.execute(
                    "UPDATE users SET images_generated_today = 0, last_image_date = ? WHERE user_id = ?",
                    (today, user_id)
                )
                conn.commit()
            return True, 0
        
        has_subscription = self.check_subscription(user_id)
        if has_subscription:
            return True, user.get("images_generated_today", 0)
        
        return user.get("images_generated_today", 0) < 1, user.get("images_generated_today", 0)
    
    def increment_image_count(self, user_id: int):
        with self.get_conn() as conn:
            today = datetime.now().strftime("%Y-%m-%d")
            conn.execute("""
                UPDATE users 
                SET images_generated_today = images_generated_today + 1,
                    last_image_date = ?
                WHERE user_id = ?
            """, (today, user_id))
            conn.commit()
    
    def add_subscription(self, user_id: int, sub_type: str, amount: int):
        expiry_map = {
            "3days": timedelta(days=3),
            "week": timedelta(weeks=1),
            "month": timedelta(days=30)
        }
        
        expiry = (datetime.now() + expiry_map[sub_type]).isoformat()
        
        with self.get_conn() as conn:
            conn.execute("""
                UPDATE users 
                SET subscription_type = ?, subscription_expiry = ?
                WHERE user_id = ?
            """, (sub_type, expiry, user_id))
            
            conn.execute("""
                INSERT INTO subscriptions (user_id, type, amount, purchase_date, expiry_date)
                VALUES (?, ?, ?, ?, ?)
            """, (user_id, sub_type, amount, datetime.now().isoformat(), expiry))
            
            conn.commit()
    
    def check_subscription(self, user_id: int) -> bool:
        user = self.get_user(user_id)
        if not user or not user.get("subscription_expiry"):
            return False
        
        try:
            expiry = datetime.fromisoformat(user["subscription_expiry"])
            return expiry > datetime.now()
        except:
            return False
    
    def get_subscription_prices(self) -> Dict[str, int]:
        with self.get_conn() as conn:
            rows = conn.execute("SELECT key, value FROM config WHERE key LIKE 'subscription_%'").fetchall()
            return {row["key"].replace("subscription_", ""): int(row["value"]) for row in rows}
    
    def update_subscription_price(self, sub_type: str, price: int):
        with self.get_conn() as conn:
            conn.execute(
                "UPDATE config SET value = ? WHERE key = ?",
                (str(price), f"subscription_{sub_type}")
            )
            conn.commit()