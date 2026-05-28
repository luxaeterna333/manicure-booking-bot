import os
import sqlite3
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)
DB_PATH = os.getenv("DB_PATH", "manicure_bot.db")

MONTHS_RU = {
    1: "января", 2: "февраля", 3: "марта", 4: "апреля",
    5: "мая", 6: "июня", 7: "июля", 8: "августа",
    9: "сентября", 10: "октября", 11: "ноября", 12: "декабря"
}
MONTHS_RU_NOM = {
    1: "Январь", 2: "Февраль", 3: "Март", 4: "Апрель",
    5: "Май", 6: "Июнь", 7: "Июль", 8: "Август",
    9: "Сентябрь", 10: "Октябрь", 11: "Ноябрь", 12: "Декабрь"
}
WEEKDAYS_RU = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]
WEEKDAYS_FULL = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]

PORTFOLIO_CATEGORIES = [
    ("Дизайн", "✨"), ("Френч", "🤍"), ("Люкс", "🖤"),
    ("Нюд", "🌸"), ("Яркие работы", "💅"),
]

ALL_SLOT_TIMES = [
    "08:00", "09:00", "10:00", "11:00", "12:00", "13:00",
    "14:00", "15:00", "16:00", "17:00", "18:00", "19:00", "20:00",
]

SETTINGS_DEFAULTS = {
    "welcome_text": (
        "💅 <b>Добро пожаловать!</b>\n\n"
        "Онлайн-запись к мастеру маникюра.\n\n"
        "💅  Запись на приём\n🪞  Портфолио работ\n"
        "🤍  О мастере\n🕊  Поддержка\n⭐  Отзывы"
    ),
    "about_text": "🤍 Свяжитесь с мастером напрямую для консультации.",
    "contact_phone": "",
    "contact_instagram": "",
    "contact_telegram": "",
    "booking_limit_days": "14",
    "default_times": "10:00,12:00,14:00,16:00,18:00",
    "prepayment_enabled": "0",
    "prepayment_method": "sbp",   # sbp | stars
    "prepayment_amount": "500",   # rubles (for sbp)
    "sbp_phone": "",
    "sbp_timeout_minutes": "60",  # автоотмена через N минут после "Я оплатил"
    "stars_amount": "50",          # Telegram Stars
    "reminder_enabled": "1",
    "backup_enabled": "1",
}


def format_date(date_str: str) -> str:
    d = datetime.strptime(date_str, "%Y-%m-%d")
    return f"{d.day} {MONTHS_RU[d.month]} ({WEEKDAYS_RU[d.weekday()]})"


def format_date_short(date_str: str) -> str:
    d = datetime.strptime(date_str, "%Y-%m-%d")
    return f"{d.day} {MONTHS_RU[d.month]}"


def format_date_full(date_str: str) -> str:
    d = datetime.strptime(date_str, "%Y-%m-%d")
    return f"{WEEKDAYS_FULL[d.weekday()]}, {d.day} {MONTHS_RU[d.month]}"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as conn:
        c = conn.cursor()

        c.execute("""
            CREATE TABLE IF NOT EXISTS portfolio (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id TEXT NOT NULL, category TEXT NOT NULL,
                caption TEXT, created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS support_tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL, user_name TEXT NOT NULL,
                username TEXT, message TEXT NOT NULL,
                status TEXT DEFAULT 'open', created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS ticket_replies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id INTEGER NOT NULL, text TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        tr_cols = [r["name"] for r in c.execute("PRAGMA table_info(ticket_replies)").fetchall()]
        for col, typedef in [
            ("from_user", "TEXT DEFAULT 'admin'"),  # 'admin' | 'user'
            ("media_type", "TEXT"),                  # 'photo' | 'video' | None
            ("file_id",    "TEXT"),                  # Telegram file_id для медиа
        ]:
            if col not in tr_cols:
                c.execute(f"ALTER TABLE ticket_replies ADD COLUMN {col} {typedef}")
        c.execute("""
            CREATE TABLE IF NOT EXISTS masters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, specialty TEXT, is_active INTEGER DEFAULT 1
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS services (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, price INTEGER NOT NULL,
                duration_min INTEGER DEFAULT 60, is_active INTEGER DEFAULT 1
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL, user_name TEXT NOT NULL,
                rating INTEGER, text TEXT NOT NULL,
                is_visible INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS blacklist (
                user_id INTEGER PRIMARY KEY, user_name TEXT,
                reason TEXT, created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY, value TEXT NOT NULL
            )
        """)

        # Slots: migrate or create fresh
        slot_cols = [r["name"] for r in c.execute("PRAGMA table_info(slots)").fetchall()]
        if not slot_cols:
            c.execute("""
                CREATE TABLE slots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL, time TEXT NOT NULL,
                    is_available INTEGER DEFAULT 1,
                    master_id INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(date, time, master_id)
                )
            """)
        elif "master_id" not in slot_cols:
            c.execute("ALTER TABLE slots RENAME TO _slots_old")
            c.execute("""
                CREATE TABLE slots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL, time TEXT NOT NULL,
                    is_available INTEGER DEFAULT 1,
                    master_id INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(date, time, master_id)
                )
            """)
            c.execute("INSERT INTO slots (id,date,time,is_available,master_id) "
                      "SELECT id,date,time,is_available,0 FROM _slots_old")
            c.execute("DROP TABLE _slots_old")

        # Bookings: create or migrate
        c.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL, name TEXT NOT NULL,
                phone TEXT NOT NULL, telegram_username TEXT,
                date TEXT NOT NULL, time TEXT NOT NULL,
                status TEXT DEFAULT 'confirmed',
                created_at TEXT DEFAULT (datetime('now')),
                sheets_row INTEGER,
                master_id INTEGER DEFAULT 0, master_name TEXT,
                service_id INTEGER, service_name TEXT, price INTEGER,
                payment_status TEXT DEFAULT 'none'
            )
        """)
        b_cols = [r["name"] for r in c.execute("PRAGMA table_info(bookings)").fetchall()]
        for col, typedef in [
            ("master_id",           "INTEGER DEFAULT 0"),
            ("master_name",         "TEXT"),
            ("service_id",          "INTEGER"),
            ("service_name",        "TEXT"),
            ("price",               "INTEGER"),
            ("payment_status",      "TEXT DEFAULT 'none'"),
            ("payment_notified_at", "TEXT"),        # когда клиент нажал «Я оплатил»
            ("reminder_sent",       "INTEGER DEFAULT 0"),  # 1 = напоминание за 2 ч уже отправлено
        ]:
            if col not in b_cols:
                c.execute(f"ALTER TABLE bookings ADD COLUMN {col} {typedef}")

        # Remove slots with invalid time format (e.g. "14" instead of "14:00")
        # caused by a callback-parsing bug where "14:00" was split into "14"+"00".
        c.execute("DELETE FROM slots WHERE time NOT GLOB '??:??'")

        conn.commit()


# ── Settings ─────────────────────────────────────────────────────────────────

def get_setting(key: str) -> str:
    with get_conn() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else SETTINGS_DEFAULTS.get(key, "")


def set_setting(key: str, value: str):
    with get_conn() as conn:
        conn.execute("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)", (key, value))
        conn.commit()


# ── Slots ────────────────────────────────────────────────────────────────────

def get_available_dates(master_id: int = 0) -> list[str]:
    from datetime import date, timedelta
    limit = int(get_setting("booking_limit_days") or "14")
    today = date.today().isoformat()
    cutoff = (date.today() + timedelta(days=limit)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT date FROM slots "
            "WHERE is_available=1 AND master_id=? AND date > ? AND date <= ? ORDER BY date",
            (master_id, today, cutoff)
        ).fetchall()
        return [r["date"] for r in rows]


def get_available_times(date: str, master_id: int = 0) -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT time FROM slots WHERE date=? AND master_id=? AND is_available=1 ORDER BY time",
            (date, master_id)
        ).fetchall()
        return [r["time"] for r in rows]


def add_slot(date: str, time: str, master_id: int = 0) -> bool:
    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO slots (date,time,is_available,master_id) VALUES (?,?,1,?)",
                (date, time, master_id)
            )
            conn.commit()
        return True
    except Exception as e:
        logger.error(f"add_slot: {e}")
        return False


def get_all_slots() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM slots ORDER BY date,time").fetchall()
        return [dict(r) for r in rows]


def toggle_slot(date_str: str, time_str: str, master_id: int = 0) -> str:
    """Returns 'added', 'removed', or 'locked' (booked — can't remove)."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT is_available FROM slots WHERE date=? AND time=? AND master_id=?",
            (date_str, time_str, master_id)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO slots (date,time,is_available,master_id) VALUES (?,?,1,?)",
                (date_str, time_str, master_id)
            )
            conn.commit()
            return "added"
        elif row["is_available"] == 1:
            conn.execute(
                "DELETE FROM slots WHERE date=? AND time=? AND master_id=?",
                (date_str, time_str, master_id)
            )
            conn.commit()
            return "removed"
        else:
            return "locked"


def get_day_slots(date_str: str, master_id: int = 0) -> dict[str, str]:
    """Returns {time: 'available'|'booked'} for existing slots on a date."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT time, is_available FROM slots WHERE date=? AND master_id=?",
            (date_str, master_id)
        ).fetchall()
    return {r["time"]: ("available" if r["is_available"] else "booked") for r in rows}


def get_slot_status_for_month(year: int, month: int, master_id: int = 0) -> dict[str, str]:
    """Returns {date: 'free'|'partial'|'full'|'none'} for calendar display."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT date, is_available, COUNT(*) as cnt FROM slots "
            "WHERE strftime('%Y',date)=? AND strftime('%m',date)=? AND master_id=? "
            "GROUP BY date, is_available",
            (f"{year:04d}", f"{month:02d}", master_id)
        ).fetchall()
    by_date: dict[str, dict] = {}
    for r in rows:
        d = r["date"]
        if d not in by_date:
            by_date[d] = {"free": 0, "booked": 0}
        if r["is_available"]:
            by_date[d]["free"] += r["cnt"]
        else:
            by_date[d]["booked"] += r["cnt"]
    result = {}
    for d, counts in by_date.items():
        if counts["free"] > 0 and counts["booked"] > 0:
            result[d] = "partial"
        elif counts["free"] > 0:
            result[d] = "free"
        else:
            result[d] = "full"
    return result


# ── Bookings ─────────────────────────────────────────────────────────────────

def book_slot(
    date: str, time: str, user_id: int, name: str, phone: str,
    username: str = None, master_id: int = 0,
    service_id: Optional[int] = None, service_name: Optional[str] = None,
    price: Optional[int] = None, payment_status: str = "none",
) -> Optional[int]:
    with get_conn() as conn:
        try:
            c = conn.execute(
                "UPDATE slots SET is_available=0 "
                "WHERE date=? AND time=? AND master_id=? AND is_available=1",
                (date, time, master_id)
            )
            if c.rowcount == 0:
                return None
            master = get_master(master_id) if master_id else None
            master_name = master["name"] if master else None
            c2 = conn.execute(
                "INSERT INTO bookings "
                "(user_id,name,phone,telegram_username,date,time,"
                "master_id,master_name,service_id,service_name,price,payment_status) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (user_id, name, phone, username, date, time,
                 master_id, master_name, service_id, service_name, price, payment_status)
            )
            conn.commit()
            return c2.lastrowid
        except Exception as e:
            logger.error(f"book_slot: {e}")
            conn.rollback()
            return None


def get_booking(booking_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
        return dict(row) if row else None


def get_all_bookings() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM bookings ORDER BY date,time").fetchall()
        return [dict(r) for r in rows]


def get_bookings_for_date(date_str: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM bookings WHERE date=? AND status='confirmed'", (date_str,)
        ).fetchall()
        return [dict(r) for r in rows]


def cancel_booking(booking_id: int) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT date,time,master_id FROM bookings WHERE id=?", (booking_id,)
        ).fetchone()
        if not row:
            return False
        conn.execute(
            "UPDATE slots SET is_available=1 WHERE date=? AND time=? AND master_id=?",
            (row["date"], row["time"], row["master_id"] or 0)
        )
        conn.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (booking_id,))
        conn.commit()
        return True


def delete_booking(booking_id: int) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT date,time,status,master_id FROM bookings WHERE id=?", (booking_id,)
        ).fetchone()
        if not row:
            return False
        if row["status"] == "confirmed":
            conn.execute(
                "UPDATE slots SET is_available=1 WHERE date=? AND time=? AND master_id=?",
                (row["date"], row["time"], row["master_id"] or 0)
            )
        conn.execute("DELETE FROM bookings WHERE id=?", (booking_id,))
        conn.commit()
        return True


def set_booking_payment_status(booking_id: int, status: str):
    with get_conn() as conn:
        conn.execute("UPDATE bookings SET payment_status=? WHERE id=?", (status, booking_id))
        conn.commit()


def set_booking_sheets_row(booking_id: int, row: int):
    with get_conn() as conn:
        conn.execute("UPDATE bookings SET sheets_row=? WHERE id=?", (row, booking_id))
        conn.commit()


def set_payment_notified(booking_id: int):
    """Фиксирует момент, когда клиент нажал «Я оплатил»."""
    from datetime import datetime
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        conn.execute("UPDATE bookings SET payment_notified_at=? WHERE id=?", (ts, booking_id))
        conn.commit()


def set_reminder_sent(booking_id: int):
    with get_conn() as conn:
        conn.execute("UPDATE bookings SET reminder_sent=1 WHERE id=?", (booking_id,))
        conn.commit()


def get_unreminded_upcoming_bookings(start: str, end: str) -> list[dict]:
    """Возвращает подтверждённые записи в окне [start, end] без отправленного напоминания.
    start/end — строки вида 'YYYY-MM-DD HH:MM' в московском времени."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM bookings WHERE status='confirmed' AND reminder_sent=0 "
            "AND (date || ' ' || time) BETWEEN ? AND ?",
            (start, end)
        ).fetchall()
        return [dict(r) for r in rows]


def get_pending_sbp_payments_for_timeout(timeout_minutes: int) -> list[dict]:
    """Pending-записи, ожидающие подтверждения СБП дольше timeout_minutes."""
    from datetime import datetime, timedelta
    cutoff = (datetime.now() - timedelta(minutes=timeout_minutes)).strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM bookings WHERE payment_status='pending' AND status='confirmed' "
            "AND payment_notified_at IS NOT NULL AND payment_notified_at <= ?",
            (cutoff,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_booking_by_payment_payload(payload: str) -> Optional[dict]:
    """payload is 'booking_{id}'"""
    try:
        booking_id = int(payload.split("_")[1])
        return get_booking(booking_id)
    except Exception:
        return None


# ── Statistics ────────────────────────────────────────────────────────────────

def get_stats() -> dict:
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) as c FROM bookings").fetchone()["c"]
        confirmed = conn.execute(
            "SELECT COUNT(*) as c FROM bookings WHERE status='confirmed'"
        ).fetchone()["c"]
        cancelled = conn.execute(
            "SELECT COUNT(*) as c FROM bookings WHERE status='cancelled'"
        ).fetchone()["c"]
        revenue = conn.execute(
            "SELECT COALESCE(SUM(price),0) as s FROM bookings "
            "WHERE status='confirmed' AND price IS NOT NULL"
        ).fetchone()["s"]
        this_month = datetime.now().strftime("%Y-%m")
        month_count = conn.execute(
            "SELECT COUNT(*) as c FROM bookings WHERE created_at LIKE ? AND status='confirmed'",
            (f"{this_month}%",)
        ).fetchone()["c"]
        top_services = conn.execute(
            "SELECT service_name, COUNT(*) as cnt FROM bookings "
            "WHERE service_name IS NOT NULL AND status='confirmed' "
            "GROUP BY service_name ORDER BY cnt DESC LIMIT 5"
        ).fetchall()
        pending_payments = conn.execute(
            "SELECT COUNT(*) as c FROM bookings WHERE payment_status='pending'"
        ).fetchone()["c"]
    return {
        "total": total,
        "confirmed": confirmed,
        "cancelled": cancelled,
        "revenue": revenue,
        "month_count": month_count,
        "top_services": [dict(r) for r in top_services],
        "pending_payments": pending_payments,
    }


# ── Portfolio ────────────────────────────────────────────────────────────────

def add_portfolio_photo(file_id: str, category: str, caption: str = None) -> int:
    with get_conn() as conn:
        c = conn.execute(
            "INSERT INTO portfolio (file_id,category,caption) VALUES (?,?,?)",
            (file_id, category, caption)
        )
        conn.commit()
        return c.lastrowid


def get_portfolio_photos(category: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM portfolio WHERE category=? ORDER BY created_at DESC", (category,)
        ).fetchall()
        return [dict(r) for r in rows]


def delete_portfolio_photo(photo_id: int) -> bool:
    with get_conn() as conn:
        c = conn.execute("DELETE FROM portfolio WHERE id=?", (photo_id,))
        conn.commit()
        return c.rowcount > 0


# ── Masters ──────────────────────────────────────────────────────────────────

def get_all_masters() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM masters ORDER BY name").fetchall()]


def get_active_masters() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in
                conn.execute("SELECT * FROM masters WHERE is_active=1 ORDER BY name").fetchall()]


def get_master(master_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM masters WHERE id=?", (master_id,)).fetchone()
        return dict(row) if row else None


def add_master(name: str, specialty: str = None) -> int:
    with get_conn() as conn:
        c = conn.execute("INSERT INTO masters (name,specialty) VALUES (?,?)", (name, specialty))
        conn.commit()
        return c.lastrowid


def toggle_master(master_id: int):
    with get_conn() as conn:
        conn.execute("UPDATE masters SET is_active=1-is_active WHERE id=?", (master_id,))
        conn.commit()


def delete_master(master_id: int) -> bool:
    with get_conn() as conn:
        c = conn.execute("DELETE FROM masters WHERE id=?", (master_id,))
        conn.commit()
        return c.rowcount > 0


# ── Services ─────────────────────────────────────────────────────────────────

def get_all_services() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM services ORDER BY price").fetchall()]


def get_active_services() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in
                conn.execute("SELECT * FROM services WHERE is_active=1 ORDER BY price").fetchall()]


def get_service(service_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM services WHERE id=?", (service_id,)).fetchone()
        return dict(row) if row else None


def add_service(name: str, price: int, duration_min: int = 60) -> int:
    with get_conn() as conn:
        c = conn.execute(
            "INSERT INTO services (name,price,duration_min) VALUES (?,?,?)",
            (name, price, duration_min)
        )
        conn.commit()
        return c.lastrowid


def update_service_price(service_id: int, price: int) -> bool:
    with get_conn() as conn:
        c = conn.execute("UPDATE services SET price=? WHERE id=?", (price, service_id))
        conn.commit()
        return c.rowcount > 0


def toggle_service(service_id: int):
    with get_conn() as conn:
        conn.execute("UPDATE services SET is_active=1-is_active WHERE id=?", (service_id,))
        conn.commit()


def delete_service(service_id: int) -> bool:
    with get_conn() as conn:
        c = conn.execute("DELETE FROM services WHERE id=?", (service_id,))
        conn.commit()
        return c.rowcount > 0


# ── Reviews ──────────────────────────────────────────────────────────────────

def add_review(user_id: int, user_name: str, text: str, rating: Optional[int] = None) -> int:
    with get_conn() as conn:
        c = conn.execute(
            "INSERT INTO reviews (user_id,user_name,text,rating) VALUES (?,?,?,?)",
            (user_id, user_name, text, rating)
        )
        conn.commit()
        return c.lastrowid


def get_all_reviews() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in
                conn.execute("SELECT * FROM reviews ORDER BY created_at DESC").fetchall()]


def get_visible_reviews() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM reviews WHERE is_visible=1 ORDER BY created_at DESC LIMIT 20"
        ).fetchall()]


def toggle_review_visibility(review_id: int):
    with get_conn() as conn:
        conn.execute("UPDATE reviews SET is_visible=1-is_visible WHERE id=?", (review_id,))
        conn.commit()


def delete_review(review_id: int) -> bool:
    with get_conn() as conn:
        c = conn.execute("DELETE FROM reviews WHERE id=?", (review_id,))
        conn.commit()
        return c.rowcount > 0


def user_has_booking(user_id: int) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM bookings WHERE user_id=? AND status='confirmed' LIMIT 1", (user_id,)
        ).fetchone()
        return row is not None


# ── Blacklist ─────────────────────────────────────────────────────────────────

def is_blacklisted(user_id: int) -> bool:
    with get_conn() as conn:
        return bool(conn.execute(
            "SELECT 1 FROM blacklist WHERE user_id=?", (user_id,)
        ).fetchone())


def add_to_blacklist(user_id: int, user_name: str, reason: str = None):
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO blacklist (user_id,user_name,reason) VALUES (?,?,?)",
            (user_id, user_name, reason)
        )
        conn.commit()


def remove_from_blacklist(user_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM blacklist WHERE user_id=?", (user_id,))
        conn.commit()


def get_blacklist() -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in
                conn.execute("SELECT * FROM blacklist ORDER BY created_at DESC").fetchall()]


# ── Support tickets ──────────────────────────────────────────────────────────

def create_ticket(user_id: int, user_name: str, username: str, message: str) -> int:
    with get_conn() as conn:
        c = conn.execute(
            "INSERT INTO support_tickets (user_id,user_name,username,message) VALUES (?,?,?,?)",
            (user_id, user_name, username or "—", message)
        )
        conn.commit()
        return c.lastrowid


def get_ticket(ticket_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM support_tickets WHERE id=?", (ticket_id,)).fetchone()
        return dict(row) if row else None


def get_all_tickets() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM support_tickets ORDER BY "
            "CASE status WHEN 'open' THEN 0 WHEN 'answered' THEN 1 ELSE 2 END, created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def update_ticket_status(ticket_id: int, status: str):
    with get_conn() as conn:
        conn.execute("UPDATE support_tickets SET status=? WHERE id=?", (status, ticket_id))
        conn.commit()


def add_ticket_reply(
    ticket_id: int,
    text: str = "",
    from_user: str = "admin",
    media_type: str = None,
    file_id: str = None,
) -> int:
    with get_conn() as conn:
        c = conn.execute(
            "INSERT INTO ticket_replies (ticket_id,text,from_user,media_type,file_id) VALUES (?,?,?,?,?)",
            (ticket_id, text or "", from_user, media_type, file_id),
        )
        conn.commit()
        return c.lastrowid


def delete_ticket(ticket_id: int) -> bool:
    with get_conn() as conn:
        conn.execute("DELETE FROM ticket_replies WHERE ticket_id=?", (ticket_id,))
        c = conn.execute("DELETE FROM support_tickets WHERE id=?", (ticket_id,))
        conn.commit()
        return c.rowcount > 0


def clear_all_data():
    """Удаляет все данные кроме settings, masters и services."""
    with get_conn() as conn:
        for table in ("bookings", "slots", "support_tickets", "ticket_replies",
                      "reviews", "portfolio", "blacklist"):
            conn.execute(f"DELETE FROM {table}")
        conn.commit()


def get_ticket_replies(ticket_id: int) -> list[dict]:
    with get_conn() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM ticket_replies WHERE ticket_id=? ORDER BY created_at", (ticket_id,)
        ).fetchall()]


def get_user_tickets(user_id: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM support_tickets WHERE user_id=? ORDER BY created_at DESC",
            (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]


# ── Seeding ──────────────────────────────────────────────────────────────────

def seed_slots():
    """Seed default slots for next 7 working days if none exist for master_id=0."""
    from datetime import date, timedelta
    today = date.today().isoformat()
    with get_conn() as conn:
        count = conn.execute(
            "SELECT COUNT(*) as c FROM slots WHERE date > ? AND is_available=1 AND master_id=0",
            (today,)
        ).fetchone()["c"]
        if count > 0:
            return
        default_times = get_setting("default_times").split(",") or ["10:00", "12:00", "14:00", "16:00", "18:00"]
        added, i = 0, 1
        while added < 7:
            d = date.today() + timedelta(days=i)
            i += 1
            if d.weekday() == 6:
                continue
            for t in default_times:
                conn.execute(
                    "INSERT OR IGNORE INTO slots (date,time,is_available,master_id) VALUES (?,?,1,0)",
                    (d.isoformat(), t.strip())
                )
            added += 1
        conn.commit()
