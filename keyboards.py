import calendar as _cal
from datetime import date as _date
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database import (
    format_date, format_date_short, format_date_full,
    PORTFOLIO_CATEGORIES, ALL_SLOT_TIMES, MONTHS_RU_NOM,
)

TICKET_STATUS_ICON = {"open": "🔴", "answered": "🟡", "closed": "✅"}
BOOKING_STATUS_ICON = {"confirmed": "✅", "cancelled": "❌"}
PAYMENT_STATUS_ICON = {"none": "", "pending": "💳", "paid": "✅"}


# ── User menus ────────────────────────────────────────────────────────────────

def main_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="💅  Записаться",  callback_data="menu:booking")
    builder.button(text="🪞  Портфолио",   callback_data="menu:portfolio")
    builder.button(text="🤍  О мастере",   callback_data="menu:contact")
    builder.button(text="🕊  Поддержка",   callback_data="menu:support")
    builder.button(text="⭐  Отзывы",      callback_data="menu:reviews")
    builder.adjust(2, 2, 1)
    return builder.as_markup()


def back_to_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="← Главное меню", callback_data="menu:main")
    return builder.as_markup()


# ── Booking ───────────────────────────────────────────────────────────────────

def masters_keyboard(masters: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for m in masters:
        label = m["name"] + (f"  —  {m['specialty']}" if m.get("specialty") else "")
        builder.button(text=label, callback_data=f"book:master:{m['id']}")
    builder.button(text="← Назад", callback_data="menu:main")
    builder.adjust(1)
    return builder.as_markup()


def services_keyboard(services: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for s in services:
        dur = f"  ({s['duration_min']} мин)" if s.get("duration_min") else ""
        builder.button(text=f"{s['name']}  —  {s['price']} ₽{dur}", callback_data=f"book:service:{s['id']}")
    builder.button(text="← Назад", callback_data="menu:main")
    builder.adjust(1)
    return builder.as_markup()


def booking_nav_keyboard(dates: list[str], current_date: str, times: list[str]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    idx = dates.index(current_date) if current_date in dates else 0
    has_prev = idx > 0
    has_next = idx < len(dates) - 1
    if has_prev:
        builder.button(text=f"‹  {format_date_short(dates[idx-1])}", callback_data=f"book:dnav:{dates[idx-1]}")
    if has_next:
        builder.button(text=f"{format_date_short(dates[idx+1])}  ›", callback_data=f"book:dnav:{dates[idx+1]}")
    nav_count = (1 if has_prev else 0) + (1 if has_next else 0)
    for t in times:
        builder.button(text=t, callback_data=f"book:time:{current_date}:{t}")
    builder.button(text="← Назад", callback_data="menu:main")
    time_rows = [min(3, len(times) - i) for i in range(0, len(times), 3)]
    if nav_count:
        builder.adjust(nav_count, *time_rows, 1)
    else:
        builder.adjust(*time_rows, 1)
    return builder.as_markup()


def confirm_booking_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅  Подтвердить", callback_data="book:confirm")
    builder.button(text="✕  Отмена",       callback_data="menu:main")
    builder.adjust(2)
    return builder.as_markup()


def sbp_payment_keyboard(booking_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅  Я оплатил(-а)", callback_data=f"pay:sbp_done:{booking_id}")
    builder.button(text="✕  Отменить запись", callback_data=f"pay:cancel:{booking_id}")
    builder.adjust(1)
    return builder.as_markup()


def payment_method_keyboard(booking_id: int, sbp_amount: int, stars_amount: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text=f"💳  СБП — {sbp_amount} ₽",          callback_data=f"pay:choose_sbp:{booking_id}:{sbp_amount}")
    builder.button(text=f"⭐  Telegram Stars — {stars_amount}", callback_data=f"pay:choose_stars:{booking_id}:{stars_amount}")
    builder.button(text="✕  Отменить запись",                  callback_data=f"pay:cancel:{booking_id}")
    builder.adjust(1)
    return builder.as_markup()


def cancel_fsm_keyboard(back_callback: str = "menu:main") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="← Отмена", callback_data=back_callback)
    return builder.as_markup()


# ── Reviews ───────────────────────────────────────────────────────────────────

def review_rating_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for i in range(1, 6):
        builder.button(text="⭐" * i, callback_data=f"review:rate:{i}")
    builder.button(text="Без оценки", callback_data="review:rate:0")
    builder.button(text="← Отмена",   callback_data="menu:main")
    builder.adjust(1)
    return builder.as_markup()


def reviews_menu_keyboard(has_booking: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if has_booking:
        builder.button(text="✍️  Оставить отзыв", callback_data="review:write")
    builder.button(text="📖  Читать отзывы",   callback_data="review:read:0")
    builder.button(text="← Назад",            callback_data="menu:main")
    builder.adjust(1)
    return builder.as_markup()


def reviews_nav_keyboard(index: int, total: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if index > 0:
        builder.button(text="‹", callback_data=f"review:read:{index-1}")
    builder.button(text=f"{index+1} / {total}", callback_data="review:noop")
    if index < total - 1:
        builder.button(text="›", callback_data=f"review:read:{index+1}")
    builder.button(text="← К отзывам", callback_data="menu:reviews")
    builder.adjust(3, 1)
    return builder.as_markup()


# ── Portfolio ─────────────────────────────────────────────────────────────────

def portfolio_categories_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for name, emoji in PORTFOLIO_CATEGORIES:
        builder.button(text=f"{emoji}  {name}", callback_data=f"port:cat:{name}")
    builder.button(text="← Назад", callback_data="menu:main")
    builder.adjust(2)
    return builder.as_markup()


def portfolio_nav_keyboard(category: str, index: int, total: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if index > 0:
        builder.button(text="‹", callback_data=f"port:nav:{category}:{index-1}")
    builder.button(text=f"{index+1} / {total}", callback_data="port:noop")
    if index < total - 1:
        builder.button(text="›", callback_data=f"port:nav:{category}:{index+1}")
    builder.button(text="🪞  К категориям", callback_data="menu:portfolio")
    builder.adjust(3, 1)
    return builder.as_markup()


# ── Support (user-facing) ─────────────────────────────────────────────────────

def support_menu_keyboard(has_tickets: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✍️  Написать вопрос", callback_data="support:new")
    if has_tickets:
        builder.button(text="📋  Мои обращения", callback_data="support:my_tickets")
    builder.button(text="← Назад", callback_data="menu:main")
    builder.adjust(1)
    return builder.as_markup()


def user_tickets_keyboard(tickets: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for t in tickets:
        icon = TICKET_STATUS_ICON.get(t["status"], "⚪")
        preview = t["message"][:30] + ("…" if len(t["message"]) > 30 else "")
        builder.button(
            text=f"{icon}  #{t['id']}  {preview}",
            callback_data=f"support:my_ticket:{t['id']}"
        )
    builder.button(text="← Назад", callback_data="menu:support")
    builder.adjust(1)
    return builder.as_markup()


def user_ticket_detail_keyboard(ticket_id: int, status: str = "open") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if status != "closed":
        builder.button(text="✍️  Написать ещё", callback_data=f"support:reply_ticket:{ticket_id}")
    builder.button(text="🗑  Удалить обращение", callback_data=f"support:delete_ticket:{ticket_id}")
    builder.button(text="← К обращениям",        callback_data="support:my_tickets")
    builder.button(text="← Главное меню",         callback_data="menu:main")
    builder.adjust(1)
    return builder.as_markup()


# ── Admin panel ───────────────────────────────────────────────────────────────

def admin_panel_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📋  Записи",        callback_data="admin:bookings")
    builder.button(text="🗓  Слоты",         callback_data="admin:slots")
    builder.button(text="🪞  Портфолио",     callback_data="admin:portfolio")
    builder.button(text="🕊  Поддержка",     callback_data="admin:support")
    builder.button(text="👩  Мастера",       callback_data="admin:masters")
    builder.button(text="💰  Прайс",         callback_data="admin:services")
    builder.button(text="⭐  Отзывы",        callback_data="admin:reviews")
    builder.button(text="🚫  Чёрный список", callback_data="admin:blacklist")
    builder.button(text="📊  Статистика",    callback_data="admin:stats")
    builder.button(text="⚙️  Настройки",    callback_data="admin:settings")
    builder.button(text="🗑  Очистить данные",   callback_data="admin:clear_data")
    builder.button(text="🔗  Тест таблицы",      callback_data="admin:test_sheets")
    builder.adjust(2)
    return builder.as_markup()


# ── Admin — Bookings ─────────────────────────────────────────────────────────

def admin_bookings_keyboard(bookings: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for b in bookings:
        icon = BOOKING_STATUS_ICON.get(b["status"], "•")
        pay = PAYMENT_STATUS_ICON.get(b.get("payment_status", "none"), "")
        label = f"{icon}{pay}  {b['name']} — {format_date(b['date'])} {b['time']}"
        builder.button(text=label, callback_data=f"admin:booking_detail:{b['id']}")
    builder.button(text="← Назад", callback_data="admin:panel")
    builder.adjust(1)
    return builder.as_markup()


def admin_booking_detail_keyboard(booking_id: int, status: str, payment_status: str = "none") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if status == "confirmed":
        builder.button(text="✕  Отменить запись", callback_data=f"admin:cancel_booking:{booking_id}")
    if payment_status == "pending":
        builder.button(text="✅  Подтвердить оплату", callback_data=f"admin:confirm_payment:{booking_id}")
    builder.button(text="🚫  В чёрный список",  callback_data=f"admin:blacklist_from:{booking_id}")
    builder.button(text="🗑  Удалить запись",    callback_data=f"admin:delete_booking:{booking_id}")
    builder.button(text="← К записям",          callback_data="admin:bookings")
    builder.adjust(1)
    return builder.as_markup()


# ── Admin — Slots / Calendar ──────────────────────────────────────────────────

def admin_slots_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📅  Управление по дням",  callback_data="admin:calendar")
    builder.button(text="✏️  Быстрое добавление",  callback_data="admin:add_slot")
    builder.button(text="📋  Показать все слоты",   callback_data="admin:list_slots")
    builder.button(text="← Назад",                  callback_data="admin:panel")
    builder.adjust(1)
    return builder.as_markup()


def admin_select_master_for_slot_keyboard(masters: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for m in masters:
        builder.button(text=m["name"], callback_data=f"admin:slot_master:{m['id']}")
    builder.button(text="Без мастера (общий пул)", callback_data="admin:slot_master:0")
    builder.button(text="← Отмена", callback_data="admin:slots")
    builder.adjust(1)
    return builder.as_markup()


def admin_calendar_keyboard(year: int, month: int, slot_status: dict, master_id: int = 0) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    today = _date.today().isoformat()

    for name in ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]:
        builder.button(text=name, callback_data="cal:noop")

    month_cal = _cal.monthcalendar(year, month)
    for week in month_cal:
        for d in week:
            if d == 0:
                builder.button(text=" ", callback_data="cal:noop")
            else:
                date_str = f"{year:04d}-{month:02d}-{d:02d}"
                if date_str < today:
                    builder.button(text=f"·{d}", callback_data="cal:noop")
                else:
                    status = slot_status.get(date_str, "none")
                    icon = {"free": "🟢", "partial": "🟡", "full": "🔴", "none": "⬜"}.get(status, "⬜")
                    builder.button(text=f"{icon}{d}", callback_data=f"admin:slot_cal:{date_str}:{master_id}")

    if month == 1:
        prev_cb = f"admin:cal_nav:{year-1}:12:{master_id}"
        next_cb = f"admin:cal_nav:{year}:2:{master_id}"
    elif month == 12:
        prev_cb = f"admin:cal_nav:{year}:11:{master_id}"
        next_cb = f"admin:cal_nav:{year+1}:1:{master_id}"
    else:
        prev_cb = f"admin:cal_nav:{year}:{month-1}:{master_id}"
        next_cb = f"admin:cal_nav:{year}:{month+1}:{master_id}"

    builder.button(text="◀ Пред.", callback_data=prev_cb)
    builder.button(text="▶ Вперёд", callback_data=next_cb)
    builder.button(text="← К слотам", callback_data="admin:slots")
    builder.adjust(7, *([7] * len(month_cal)), 2, 1)
    return builder.as_markup()


def admin_day_slots_keyboard(date_str: str, master_id: int, slot_map: dict) -> InlineKeyboardMarkup:
    """slot_map: {time: 'available'|'booked'} — times not in map = not yet added."""
    builder = InlineKeyboardBuilder()
    for t in ALL_SLOT_TIMES:
        # Encode time with dots (14:00 → 14.00) so the colon in HH:MM
        # doesn't collide with the callback data colon separator.
        t_cb = t.replace(":", ".")
        status = slot_map.get(t)
        if status == "available":
            icon, cb = "✅", f"admin:slot_toggle:{date_str}:{t_cb}:{master_id}"
        elif status == "booked":
            icon, cb = "🔒", "cal:noop"
        else:
            icon, cb = "➕", f"admin:slot_toggle:{date_str}:{t_cb}:{master_id}"
        builder.button(text=f"{icon} {t}", callback_data=cb)

    d = _date.fromisoformat(date_str)
    back_cb = f"admin:cal_nav:{d.year}:{d.month}:{master_id}"
    builder.button(text="← К календарю", callback_data=back_cb)
    builder.button(text="← К слотам",    callback_data="admin:slots")
    n = len(ALL_SLOT_TIMES)
    rows = [4] * (n // 4) + ([n % 4] if n % 4 else [])
    builder.adjust(*rows, 2)
    return builder.as_markup()


# ── Admin — Portfolio ─────────────────────────────────────────────────────────

def admin_portfolio_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="+  Добавить фото", callback_data="admin:add_photo")
    for name, emoji in PORTFOLIO_CATEGORIES:
        builder.button(text=f"{emoji}  {name}", callback_data=f"admin:view_portfolio:{name}")
    builder.button(text="← Назад", callback_data="admin:panel")
    builder.adjust(1)
    return builder.as_markup()


def admin_photo_category_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for name, emoji in PORTFOLIO_CATEGORIES:
        builder.button(text=f"{emoji}  {name}", callback_data=f"admin:photo_cat:{name}")
    builder.button(text="← Отмена", callback_data="admin:panel")
    builder.adjust(2)
    return builder.as_markup()


def admin_photo_delete_keyboard(photo_id: int, category: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🗑  Удалить фото", callback_data=f"admin:delete_photo:{photo_id}")
    builder.button(text="← Назад",          callback_data=f"admin:view_portfolio:{category}")
    builder.adjust(1)
    return builder.as_markup()


# ── Admin — Support ──────────────────────────────────────────────────────────

def admin_support_keyboard(tickets: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for t in tickets:
        icon = TICKET_STATUS_ICON.get(t["status"], "⚪")
        preview = t["message"][:28] + ("…" if len(t["message"]) > 28 else "")
        builder.button(text=f"{icon}  #{t['id']}  {t['user_name']}  —  {preview}",
                       callback_data=f"admin:ticket:{t['id']}")
    builder.button(text="← Назад", callback_data="admin:panel")
    builder.adjust(1)
    return builder.as_markup()


def admin_ticket_keyboard(ticket_id: int, status: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✍️  Ответить", callback_data=f"admin:reply_ticket:{ticket_id}")
    if status != "closed":
        builder.button(text="✅  Закрыть тикет", callback_data=f"admin:close_ticket:{ticket_id}")
    builder.button(text="🗑  Удалить тикет", callback_data=f"admin:delete_ticket:{ticket_id}")
    builder.button(text="← К тикетам",      callback_data="admin:support")
    builder.adjust(1)
    return builder.as_markup()


# ── Admin — Masters ──────────────────────────────────────────────────────────

def admin_masters_keyboard(masters: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for m in masters:
        icon = "✅" if m["is_active"] else "❌"
        builder.button(text=f"{icon}  {m['name']}", callback_data=f"admin:master:{m['id']}")
    builder.button(text="+  Добавить мастера", callback_data="admin:add_master")
    builder.button(text="← Назад",             callback_data="admin:panel")
    builder.adjust(1)
    return builder.as_markup()


def admin_master_detail_keyboard(master_id: int, is_active: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="❌  Деактивировать" if is_active else "✅  Активировать",
        callback_data=f"admin:toggle_master:{master_id}"
    )
    builder.button(text="🗑  Удалить мастера", callback_data=f"admin:delete_master:{master_id}")
    builder.button(text="← К мастерам",       callback_data="admin:masters")
    builder.adjust(1)
    return builder.as_markup()


# ── Admin — Services ─────────────────────────────────────────────────────────

def admin_services_keyboard(services: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for s in services:
        icon = "✅" if s["is_active"] else "❌"
        builder.button(text=f"{icon}  {s['name']}  —  {s['price']} ₽",
                       callback_data=f"admin:service:{s['id']}")
    builder.button(text="+  Добавить услугу", callback_data="admin:add_service")
    builder.button(text="← Назад",            callback_data="admin:panel")
    builder.adjust(1)
    return builder.as_markup()


def admin_service_detail_keyboard(service_id: int, is_active: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✏️  Изменить цену", callback_data=f"admin:edit_service_price:{service_id}")
    builder.button(
        text="❌  Деактивировать" if is_active else "✅  Активировать",
        callback_data=f"admin:toggle_service:{service_id}"
    )
    builder.button(text="🗑  Удалить услугу", callback_data=f"admin:delete_service:{service_id}")
    builder.button(text="← К прайсу",        callback_data="admin:services")
    builder.adjust(1)
    return builder.as_markup()


# ── Admin — Reviews ───────────────────────────────────────────────────────────

def admin_reviews_keyboard(reviews: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for r in reviews:
        icon = "👁" if r["is_visible"] else "🙈"
        stars = "⭐" * r["rating"] if r.get("rating") else ""
        preview = r["text"][:25] + ("…" if len(r["text"]) > 25 else "")
        builder.button(text=f"{icon} {stars} {r['user_name']}: {preview}",
                       callback_data=f"admin:review:{r['id']}")
    builder.button(text="← Назад", callback_data="admin:panel")
    builder.adjust(1)
    return builder.as_markup()


def admin_review_detail_keyboard(review_id: int, is_visible: bool) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="🙈  Скрыть" if is_visible else "👁  Показать",
        callback_data=f"admin:toggle_review:{review_id}"
    )
    builder.button(text="🗑  Удалить", callback_data=f"admin:delete_review:{review_id}")
    builder.button(text="← К отзывам", callback_data="admin:reviews")
    builder.adjust(1)
    return builder.as_markup()


# ── Admin — Blacklist ─────────────────────────────────────────────────────────

def admin_blacklist_keyboard(bl: list[dict]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for u in bl:
        builder.button(text=f"🚫  {u['user_name'] or u['user_id']}",
                       callback_data=f"admin:bl_user:{u['user_id']}")
    builder.button(text="← Назад", callback_data="admin:panel")
    builder.adjust(1)
    return builder.as_markup()


def admin_bl_user_keyboard(user_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅  Разблокировать", callback_data=f"admin:bl_remove:{user_id}")
    builder.button(text="← К списку",        callback_data="admin:blacklist")
    builder.adjust(1)
    return builder.as_markup()


# ── Admin — Settings ──────────────────────────────────────────────────────────

SETTINGS_META = [
    ("welcome_text",          "📝 Приветствие"),
    ("about_text",            "🤍 О мастере"),
    ("contact_phone",         "📱 Телефон"),
    ("contact_instagram",     "📸 Instagram"),
    ("contact_telegram",      "💬 Telegram"),
    ("booking_limit_days",    "🗓 Лимит записи (дней)"),
    ("default_times",         "⏰ Время по умолчанию"),
    ("prepayment_enabled",    "💳 Предоплата (0=нет, 1=да)"),
    ("prepayment_method",     "💳 Метод (sbp / stars / both)"),
    ("prepayment_amount",     "💰 Сумма предоплаты ₽"),
    ("sbp_phone",             "📞 Номер СБП"),
    ("sbp_timeout_minutes",   "⏰ Автоотмена СБП (мин, 0=откл)"),
    ("stars_amount",          "⭐ Сумма в Stars"),
    ("reminder_enabled",      "🔔 Напоминания за 2 ч (0/1)"),
    ("backup_enabled",        "💾 Автобэкап (0/1)"),
]


def admin_default_times_keyboard(current_times: list[str]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for t in ALL_SLOT_TIMES:
        selected = t in current_times
        icon = "✅" if selected else "➕"
        builder.button(text=f"{icon} {t}", callback_data=f"admin:toggle_default_time:{t}")
    builder.button(text="← К настройкам", callback_data="admin:settings")
    n = len(ALL_SLOT_TIMES)
    rows = [4] * (n // 4) + ([n % 4] if n % 4 else [])
    builder.adjust(*rows, 1)
    return builder.as_markup()


def admin_settings_keyboard(current: dict) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for key, label in SETTINGS_META:
        val = current.get(key, "")
        # Truncate long values
        display = val[:20] + "…" if len(val) > 20 else val
        builder.button(text=f"{label}: {display}", callback_data=f"admin:edit_setting:{key}")
    builder.button(text="← Назад", callback_data="admin:panel")
    builder.adjust(1)
    return builder.as_markup()
