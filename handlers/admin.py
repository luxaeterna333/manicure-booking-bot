import logging
from datetime import date as _date
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import database as db
from config import ADMIN_IDS
from keyboards import (
    admin_panel_keyboard, admin_bookings_keyboard, admin_booking_detail_keyboard,
    admin_slots_keyboard, admin_select_master_for_slot_keyboard,
    admin_calendar_keyboard, admin_day_slots_keyboard,
    admin_portfolio_keyboard, admin_photo_category_keyboard, admin_photo_delete_keyboard,
    admin_support_keyboard, admin_ticket_keyboard,
    admin_masters_keyboard, admin_master_detail_keyboard,
    admin_services_keyboard, admin_service_detail_keyboard,
    admin_reviews_keyboard, admin_review_detail_keyboard,
    admin_blacklist_keyboard, admin_bl_user_keyboard,
    admin_settings_keyboard, admin_default_times_keyboard, SETTINGS_META,
    TICKET_STATUS_ICON, BOOKING_STATUS_ICON,
)
from states import AdminStates

logger = logging.getLogger(__name__)
router = Router()
router.message.filter(F.from_user.id.in_(ADMIN_IDS))
router.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))


# ── Entry ─────────────────────────────────────────────────────────────────────

@router.message(Command("admin"))
async def cmd_admin(message: Message):
    await message.answer(
        "⚙️ <b>Панель администратора</b>\n\nВыберите раздел:",
        reply_markup=admin_panel_keyboard(), parse_mode="HTML"
    )


@router.callback_query(F.data == "admin:panel")
async def show_admin_panel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "⚙️ <b>Панель администратора</b>\n\nВыберите раздел:",
        reply_markup=admin_panel_keyboard(), parse_mode="HTML"
    )


# ── Bookings ──────────────────────────────────────────────────────────────────

def _bookings_text(bookings):
    confirmed = sum(1 for b in bookings if b["status"] == "confirmed")
    cancelled = sum(1 for b in bookings if b["status"] == "cancelled")
    pending   = sum(1 for b in bookings if b.get("payment_status") == "pending")
    text = (
        f"📋 <b>Все записи</b>  —  "
        f"✅ {confirmed} активных  ❌ {cancelled} отменённых"
    )
    if pending:
        text += f"\n💳 {pending} ожидают оплаты"
    return text + "\n\nВыберите запись:"


@router.callback_query(F.data == "admin:bookings")
async def show_bookings(callback: CallbackQuery):
    bookings = db.get_all_bookings()
    if not bookings:
        await callback.message.edit_text("📋 Записей пока нет.", reply_markup=admin_panel_keyboard())
        return
    await callback.message.edit_text(
        _bookings_text(bookings), reply_markup=admin_bookings_keyboard(bookings), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:booking_detail:"))
async def show_booking_detail(callback: CallbackQuery):
    booking_id = int(callback.data.split(":")[-1])
    b = db.get_booking(booking_id)
    if not b:
        await callback.answer("Запись не найдена.", show_alert=True)
        return
    tg = b.get("telegram_username") or "—"
    status_label = {"confirmed": "✅ активна", "cancelled": "❌ отменена"}.get(b["status"], b["status"])
    pay_icons = {"none": "", "pending": "  💳 ожидает оплаты", "paid": "  ✅ оплачено"}
    text = (
        f"💅 <b>{b['name']}</b>\n\n"
        f"🗓  Дата: <b>{db.format_date_full(b['date'])}</b>\n"
        f"🕐  Время: <b>{b['time']}</b>\n"
    )
    if b.get("master_name"):
        text += f"👩  Мастер: <b>{b['master_name']}</b>\n"
    if b.get("service_name"):
        price_str = f" — {b['price']} ₽" if b.get("price") is not None else ""
        text += f"✨  Услуга: <b>{b['service_name']}{price_str}</b>\n"
    text += (
        f"📱  Телефон: <b>{b['phone']}</b>\n"
        f"💬  Telegram: <b>{tg}</b>\n"
        f"📌  Статус: <b>{status_label}</b>"
        f"{pay_icons.get(b.get('payment_status','none'), '')}"
    )
    await callback.message.edit_text(
        text,
        reply_markup=admin_booking_detail_keyboard(booking_id, b["status"], b.get("payment_status", "none")),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:confirm_payment:"))
async def confirm_payment(callback: CallbackQuery):
    booking_id = int(callback.data.split(":")[-1])
    booking = db.get_booking(booking_id)
    if not booking:
        await callback.answer("Запись не найдена.", show_alert=True)
        return
    db.set_booking_payment_status(booking_id, "paid")
    try:
        await callback.bot.send_message(
            booking["user_id"],
            f"✅ <b>Оплата подтверждена!</b>\n\n"
            f"🗓  {db.format_date_full(booking['date'])}  ·  {booking['time']}\n"
            "Ждём вас! 🤍",
            parse_mode="HTML"
        )
    except Exception as e:
        logger.error(f"Payment confirm notify: {e}")
    # Записываем в Google Sheets при подтверждении оплаты СБП
    tg = booking.get("telegram_username") or "—"
    try:
        from services.sheets import append_booking
        row = await append_booking(
            booking_id, booking["name"], booking["phone"], tg,
            booking["date"], booking["time"],
            master_name=booking.get("master_name"),
            service_name=booking.get("service_name"),
            price=booking.get("price"),
        )
        if row:
            db.set_booking_sheets_row(booking_id, row)
    except Exception as e:
        logger.error(f"Confirm payment Sheets: {e}")
    await callback.answer("Оплата подтверждена, клиент уведомлён.", show_alert=True)
    await show_booking_detail(callback)


@router.callback_query(F.data.startswith("admin:cancel_booking:"))
async def cancel_booking(callback: CallbackQuery):
    booking_id = int(callback.data.split(":")[-1])
    booking = db.get_booking(booking_id)
    if not booking:
        await callback.answer("Запись не найдена.", show_alert=True)
        return
    if booking["status"] == "cancelled":
        await callback.answer("Запись уже отменена.", show_alert=True)
        return
    if not db.cancel_booking(booking_id):
        await callback.answer("Не удалось отменить.", show_alert=True)
        return
    try:
        cancel_msg = (
            f"❌ <b>Ваша запись отменена</b>\n\n"
            f"🗓  <b>{db.format_date_full(booking['date'])}</b>\n"
            f"🕐  <b>{booking['time']}</b>\n"
        )
        if booking.get("master_name"):
            cancel_msg += f"👩  <b>{booking['master_name']}</b>\n"
        cancel_msg += "\nЕсли хотите записаться снова — нажмите /start"
        await callback.bot.send_message(booking["user_id"], cancel_msg, parse_mode="HTML")
    except Exception as e:
        logger.error(f"Cancel notify: {e}")
    if booking.get("sheets_row"):
        try:
            from services.sheets import update_booking_status_in_sheets
            await update_booking_status_in_sheets(booking["sheets_row"], "❌ отменена")
        except Exception as e:
            logger.error(f"Sheets cancel: {e}")
    await callback.answer("Запись отменена. Клиент уведомлён.", show_alert=True)
    bookings = db.get_all_bookings()
    await callback.message.edit_text(
        _bookings_text(bookings), reply_markup=admin_bookings_keyboard(bookings), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:delete_booking:"))
async def delete_booking(callback: CallbackQuery):
    booking_id = int(callback.data.split(":")[-1])
    if db.delete_booking(booking_id):
        await callback.answer("Запись удалена.", show_alert=True)
    else:
        await callback.answer("Не удалось удалить.", show_alert=True)
    bookings = db.get_all_bookings()
    await callback.message.edit_text(
        _bookings_text(bookings), reply_markup=admin_bookings_keyboard(bookings), parse_mode="HTML"
    )


# ── Blacklist from booking ────────────────────────────────────────────────────

@router.callback_query(F.data.startswith("admin:blacklist_from:"))
async def blacklist_from_booking(callback: CallbackQuery, state: FSMContext):
    booking_id = int(callback.data.split(":")[-1])
    await state.update_data(bl_booking_id=booking_id)
    await state.set_state(AdminStates.adding_to_blacklist)
    await callback.message.edit_text(
        "🚫 <b>Чёрный список</b>\n\nВведите причину блокировки (или «-» чтобы пропустить):",
        parse_mode="HTML"
    )


@router.message(AdminStates.adding_to_blacklist, F.text, ~F.text.startswith("/"))
async def receive_blacklist_reason(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    reason = message.text.strip()
    if reason == "-":
        reason = None
    booking = db.get_booking(data["bl_booking_id"])
    if not booking:
        await message.answer("Запись не найдена.")
        return
    db.add_to_blacklist(booking["user_id"], booking["name"], reason)
    await message.answer(
        f"🚫 Пользователь <b>{booking['name']}</b> добавлен в чёрный список.",
        reply_markup=admin_panel_keyboard(), parse_mode="HTML"
    )


# ── Slots / Calendar ──────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin:slots")
async def show_slots_menu(callback: CallbackQuery):
    await callback.message.edit_text(
        "🗓 <b>Управление слотами</b>", reply_markup=admin_slots_keyboard(), parse_mode="HTML"
    )


@router.callback_query(F.data == "admin:calendar")
async def show_calendar(callback: CallbackQuery):
    masters = db.get_active_masters()
    if masters:
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        builder = InlineKeyboardBuilder()
        for m in masters:
            y, mo = _date.today().year, _date.today().month
            builder.button(text=m["name"], callback_data=f"admin:cal_nav:{y}:{mo}:{m['id']}")
        y, mo = _date.today().year, _date.today().month
        builder.button(text="Общий пул", callback_data=f"admin:cal_nav:{y}:{mo}:0")
        builder.button(text="← К слотам", callback_data="admin:slots")
        builder.adjust(1)
        await callback.message.edit_text(
            "📅 <b>Календарь</b>\n\nВыберите мастера:",
            reply_markup=builder.as_markup(), parse_mode="HTML"
        )
    else:
        await _show_calendar(callback, _date.today().year, _date.today().month, 0)


async def _show_calendar(callback, year: int, month: int, master_id: int):
    from database import MONTHS_RU_NOM
    slot_status = db.get_slot_status_for_month(year, month, master_id)
    master_label = ""
    if master_id:
        m = db.get_master(master_id)
        master_label = f"  ·  {m['name']}" if m else ""
    header = f"📅 <b>{MONTHS_RU_NOM[month]} {year}{master_label}</b>\n\n🟢 свободно  🟡 частично  🔴 занято  ⬜ нет слотов"
    await callback.message.edit_text(
        header,
        reply_markup=admin_calendar_keyboard(year, month, slot_status, master_id),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:cal_nav:"))
async def calendar_nav(callback: CallbackQuery):
    parts = callback.data.split(":")
    year, month, master_id = int(parts[2]), int(parts[3]), int(parts[4])
    await _show_calendar(callback, year, month, master_id)


@router.callback_query(F.data.startswith("admin:slot_cal:"))
async def show_day_slots(callback: CallbackQuery):
    parts = callback.data.split(":")
    date_str, master_id = parts[2], int(parts[3])
    slot_map = db.get_day_slots(date_str, master_id)
    d = _date.fromisoformat(date_str)
    from database import WEEKDAYS_FULL, MONTHS_RU
    header = (
        f"📅 <b>{WEEKDAYS_FULL[d.weekday()]}, {d.day} {MONTHS_RU[d.month]} {d.year}</b>\n\n"
        "✅ = убрать слот  ➕ = добавить  🔒 = занят бронированием"
    )
    await callback.message.edit_text(
        header,
        reply_markup=admin_day_slots_keyboard(date_str, master_id, slot_map),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:slot_toggle:"))
async def toggle_slot(callback: CallbackQuery):
    # Callback format: admin:slot_toggle:{date}:{time_dotted}:{master_id}
    # Time uses dots (14.00) so the HH:MM colon doesn't split the field.
    parts = callback.data.split(":")
    date_str = parts[2]
    time_str = parts[3].replace(".", ":")  # "14.00" → "14:00"
    master_id = int(parts[4])
    result = db.toggle_slot(date_str, time_str, master_id)
    if result == "locked":
        await callback.answer("Слот занят бронированием — сначала отмените запись.", show_alert=True)
        return
    action = "добавлен ✅" if result == "added" else "удалён"
    await callback.answer(f"Слот {time_str} {action}")
    slot_map = db.get_day_slots(date_str, master_id)
    d = _date.fromisoformat(date_str)
    from database import WEEKDAYS_FULL, MONTHS_RU
    header = (
        f"📅 <b>{WEEKDAYS_FULL[d.weekday()]}, {d.day} {MONTHS_RU[d.month]} {d.year}</b>\n\n"
        "✅ = убрать слот  ➕ = добавить  🔒 = занят бронированием"
    )
    await callback.message.edit_text(
        header, reply_markup=admin_day_slots_keyboard(date_str, master_id, slot_map), parse_mode="HTML"
    )


@router.callback_query(F.data == "admin:list_slots")
async def list_slots(callback: CallbackQuery):
    slots = db.get_all_slots()
    if not slots:
        await callback.answer("Слотов нет.", show_alert=True)
        return
    lines = []
    for s in slots:
        status = "✅" if s["is_available"] else "❌"
        lines.append(f"{status} {db.format_date(s['date'])} — {s['time']}")
    text = "🗓 <b>Все слоты:</b>\n\n" + "\n".join(lines[:60])
    if len(slots) > 60:
        text += f"\n…и ещё {len(slots) - 60}"
    await callback.message.edit_text(text, reply_markup=admin_slots_keyboard(), parse_mode="HTML")


@router.callback_query(F.data == "admin:add_slot")
async def prompt_add_slot(callback: CallbackQuery, state: FSMContext):
    masters = db.get_active_masters()
    if masters:
        await state.set_state(AdminStates.waiting_slot_master)
        await callback.message.edit_text(
            "🗓 <b>Быстрое добавление</b>\n\nВыберите мастера:",
            reply_markup=admin_select_master_for_slot_keyboard(masters), parse_mode="HTML"
        )
    else:
        await state.update_data(slot_master_id=0)
        await state.set_state(AdminStates.waiting_slot_input)
        await callback.message.edit_text(
            "🗓 <b>Добавление слота</b>\n\n"
            "Введите дату и время:\n<code>ГГГГ-ММ-ДД ЧЧ:ММ</code>\n\n"
            "Пример: <code>2026-06-01 14:00</code>\nМожно несколько строк сразу.",
            parse_mode="HTML"
        )


@router.callback_query(AdminStates.waiting_slot_master, F.data.startswith("admin:slot_master:"))
async def on_slot_master_selected(callback: CallbackQuery, state: FSMContext):
    master_id = int(callback.data.split(":")[-1])
    await state.update_data(slot_master_id=master_id)
    await state.set_state(AdminStates.waiting_slot_input)
    label = "Без мастера" if master_id == 0 else ((db.get_master(master_id) or {}).get("name", "?"))
    await callback.message.edit_text(
        f"🗓 <b>Мастер: {label}</b>\n\n"
        "Введите дату и время:\n<code>ГГГГ-ММ-ДД ЧЧ:ММ</code>\n\n"
        "Пример: <code>2026-06-01 14:00</code>\nМожно несколько строк.",
        parse_mode="HTML"
    )


@router.message(AdminStates.waiting_slot_input, F.text, ~F.text.startswith("/"))
async def receive_slot_input(message: Message, state: FSMContext):
    data = await state.get_data()
    master_id = data.get("slot_master_id", 0)
    await state.clear()
    from datetime import datetime as _dt
    added, errors = [], []
    for line in message.text.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2:
            errors.append(f"{line}  ← нужно два значения: дата и время")
            continue
        d, t = parts
        try:
            _dt.strptime(d, "%Y-%m-%d")
        except ValueError:
            errors.append(f"{line}  ← неверный формат даты, нужно ГГГГ-ММ-ДД (напр. 2026-06-15)")
            continue
        try:
            _dt.strptime(t, "%H:%M")
        except ValueError:
            errors.append(f"{line}  ← неверный формат времени, нужно ЧЧ:ММ (напр. 14:00)")
            continue
        if db.add_slot(d, t, master_id):
            added.append(f"{db.format_date(d)} {t}")
        else:
            errors.append(f"{line}  ← не удалось добавить (возможно, уже существует)")
    result = ""
    if added:
        result += f"✅ Добавлено: {len(added)}\n" + "\n".join(f"  • {s}" for s in added)
    if errors:
        result += ("\n\n" if result else "") + "❌ Ошибки:\n" + "\n".join(f"  • {e}" for e in errors)
    await message.answer(result or "Ничего не добавлено.", reply_markup=admin_slots_keyboard())


# ── Portfolio ─────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin:portfolio")
async def show_portfolio_admin(callback: CallbackQuery):
    await callback.message.edit_text(
        "💅 <b>Управление портфолио</b>", reply_markup=admin_portfolio_keyboard(), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:view_portfolio:"))
async def view_portfolio_category(callback: CallbackQuery):
    category = callback.data.split(":", 2)[2]
    photos = db.get_portfolio_photos(category)
    if not photos:
        await callback.answer("В этой категории нет фото.", show_alert=True)
        return
    photo = photos[0]
    await callback.message.delete()
    await callback.message.answer_photo(
        photo=photo["file_id"],
        caption=f"<b>{category}</b>\nФото #{photo['id']}\n{photo.get('caption') or ''}",
        reply_markup=admin_photo_delete_keyboard(photo["id"], category), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:delete_photo:"))
async def delete_photo(callback: CallbackQuery):
    db.delete_portfolio_photo(int(callback.data.split(":")[-1]))
    await callback.answer("Фото удалено.", show_alert=True)
    await callback.message.delete()
    await callback.message.answer(
        "💅 <b>Управление портфолио</b>", reply_markup=admin_portfolio_keyboard(), parse_mode="HTML"
    )


@router.callback_query(F.data == "admin:add_photo")
async def prompt_add_photo(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.waiting_photo_category)
    await callback.message.edit_text(
        "💅 <b>Выберите категорию:</b>", reply_markup=admin_photo_category_keyboard(), parse_mode="HTML"
    )


@router.callback_query(AdminStates.waiting_photo_category, F.data.startswith("admin:photo_cat:"))
async def on_photo_category_selected(callback: CallbackQuery, state: FSMContext):
    category = callback.data.split(":", 2)[2]
    await state.update_data(photo_category=category)
    await state.set_state(AdminStates.waiting_photo)
    await callback.message.edit_text(
        f"✨ Категория: <b>{category}</b>\n\nОтправьте фото (можно с подписью):", parse_mode="HTML"
    )


@router.message(AdminStates.waiting_photo, F.photo)
async def receive_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    category = data.get("photo_category", "Дизайн")
    db.add_portfolio_photo(message.photo[-1].file_id, category, message.caption or "")
    await message.answer(
        f"✅ Фото добавлено в <b>{category}</b>!", reply_markup=admin_portfolio_keyboard(), parse_mode="HTML"
    )


@router.message(AdminStates.waiting_photo)
async def receive_photo_wrong(message: Message):
    await message.answer("Пожалуйста, отправьте фото (не файл).")


# ── Support ───────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin:support")
async def show_support_tickets(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    tickets = db.get_all_tickets()
    open_count = sum(1 for t in tickets if t["status"] == "open")
    if not tickets:
        await callback.message.edit_text(
            "🕊 <b>Поддержка</b>\n\nОбращений пока нет.", reply_markup=admin_panel_keyboard(), parse_mode="HTML"
        )
        return
    await callback.message.edit_text(
        f"🕊 <b>Поддержка</b>  —  {open_count} открытых / {len(tickets)} всего\n\n"
        "🔴 открыт  🟡 отвечен  ✅ закрыт",
        reply_markup=admin_support_keyboard(tickets), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:ticket:"))
async def show_ticket(callback: CallbackQuery):
    ticket_id = int(callback.data.split(":")[-1])
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        await callback.answer("Тикет не найден.", show_alert=True)
        return
    replies = db.get_ticket_replies(ticket_id)
    icon = TICKET_STATUS_ICON.get(ticket["status"], "⚪")
    text = (
        f"🕊 <b>Тикет #{ticket_id}</b>  {icon}\n\n"
        f"👤  <b>{ticket['user_name']}</b>  ({ticket['username']})\n"
        f"🆔  <code>{ticket['user_id']}</code>\n"
        f"📅  {ticket['created_at'][:16]}\n\n"
        f"💬  <b>Вопрос:</b>\n{ticket['message']}"
    )
    if replies:
        for r in replies:
            who = "👤 Клиент" if r.get("from_user") == "user" else "✍️ Мастер"
            t = r["created_at"][:16]
            if r.get("media_type") == "photo":
                text += f"\n\n{'─'*20}\n{who}  ({t}):\n[📷 Фото] {r.get('text') or ''}"
            elif r.get("media_type") == "video":
                text += f"\n\n{'─'*20}\n{who}  ({t}):\n[🎥 Видео] {r.get('text') or ''}"
            else:
                text += f"\n\n{'─'*20}\n{who}  ({t}):\n{r['text']}"
    await callback.message.edit_text(
        text, reply_markup=admin_ticket_keyboard(ticket_id, ticket["status"]), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:reply_ticket:"))
async def start_ticket_reply(callback: CallbackQuery, state: FSMContext):
    ticket_id = int(callback.data.split(":")[-1])
    await state.update_data(ticket_id=ticket_id)
    await state.set_state(AdminStates.replying_ticket)
    await callback.message.edit_text(
        f"✍️ <b>Ответ на тикет #{ticket_id}</b>\n\n"
        "Отправьте текст, фото или видео (можно с подписью):",
        parse_mode="HTML"
    )


@router.message(AdminStates.replying_ticket, F.text | F.photo | F.video)
async def send_ticket_reply(message: Message, state: FSMContext):
    data = await state.get_data()
    ticket_id = data.get("ticket_id")
    await state.clear()
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        await message.answer("Тикет не найден.")
        return

    header = f"🕊 <b>Ответ на тикет #{ticket_id}</b>"
    try:
        if message.photo:
            file_id = message.photo[-1].file_id
            caption = message.caption or ""
            db.add_ticket_reply(ticket_id, caption, "admin", "photo", file_id)
            db.update_ticket_status(ticket_id, "answered")
            await message.bot.send_photo(
                ticket["user_id"], file_id,
                caption=f"{header}\n\n{caption}" if caption else header,
                parse_mode="HTML",
            )
        elif message.video:
            file_id = message.video.file_id
            caption = message.caption or ""
            db.add_ticket_reply(ticket_id, caption, "admin", "video", file_id)
            db.update_ticket_status(ticket_id, "answered")
            await message.bot.send_video(
                ticket["user_id"], file_id,
                caption=f"{header}\n\n{caption}" if caption else header,
                parse_mode="HTML",
            )
        else:
            reply_text = message.text
            db.add_ticket_reply(ticket_id, reply_text, "admin")
            db.update_ticket_status(ticket_id, "answered")
            await message.bot.send_message(
                ticket["user_id"],
                f"{header}\n\n{reply_text}", parse_mode="HTML"
            )
    except Exception as e:
        logger.error(f"Ticket reply send: {e}")
        await message.answer(f"⚠️ Не удалось отправить клиенту: {e}")
        return

    await message.answer(
        f"✅ Ответ отправлен <b>{ticket['user_name']}</b>.",
        reply_markup=admin_support_keyboard(db.get_all_tickets()), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:close_ticket:"))
async def close_ticket(callback: CallbackQuery):
    ticket_id = int(callback.data.split(":")[-1])
    db.update_ticket_status(ticket_id, "closed")
    await callback.answer("Тикет закрыт.", show_alert=True)
    tickets = db.get_all_tickets()
    open_count = sum(1 for t in tickets if t["status"] == "open")
    await callback.message.edit_text(
        f"🕊 <b>Поддержка</b>  —  {open_count} открытых / {len(tickets)} всего\n\n"
        "🔴 открыт  🟡 отвечен  ✅ закрыт",
        reply_markup=admin_support_keyboard(tickets), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:delete_ticket:"))
async def delete_ticket(callback: CallbackQuery):
    ticket_id = int(callback.data.split(":")[-1])
    db.delete_ticket(ticket_id)
    await callback.answer("Тикет удалён.", show_alert=True)
    tickets = db.get_all_tickets()
    open_count = sum(1 for t in tickets if t["status"] == "open")
    if not tickets:
        await callback.message.edit_text(
            "🕊 <b>Поддержка</b>\n\nОбращений пока нет.",
            reply_markup=admin_panel_keyboard(), parse_mode="HTML"
        )
        return
    await callback.message.edit_text(
        f"🕊 <b>Поддержка</b>  —  {open_count} открытых / {len(tickets)} всего\n\n"
        "🔴 открыт  🟡 отвечен  ✅ закрыт",
        reply_markup=admin_support_keyboard(tickets), parse_mode="HTML"
    )


# ── Masters ───────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin:masters")
async def show_masters(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    masters = db.get_all_masters()
    text = "👩 <b>Мастера</b>" + ("" if masters else "\n\nМастеров пока нет.")
    await callback.message.edit_text(
        text, reply_markup=admin_masters_keyboard(masters), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:master:"))
async def show_master_detail(callback: CallbackQuery):
    master_id = int(callback.data.split(":")[-1])
    master = db.get_master(master_id)
    if not master:
        await callback.answer("Мастер не найден.", show_alert=True)
        return
    status = "✅ активен" if master["is_active"] else "❌ не активен"
    text = f"👩 <b>{master['name']}</b>\n\nСпециализация: {master.get('specialty') or '—'}\nСтатус: {status}"
    await callback.message.edit_text(
        text, reply_markup=admin_master_detail_keyboard(master_id, bool(master["is_active"])), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:toggle_master:"))
async def toggle_master(callback: CallbackQuery):
    master_id = int(callback.data.split(":")[-1])
    db.toggle_master(master_id)
    await show_master_detail(callback)


@router.callback_query(F.data.startswith("admin:delete_master:"))
async def delete_master(callback: CallbackQuery):
    master_id = int(callback.data.split(":")[-1])
    db.delete_master(master_id)
    await callback.answer("Мастер удалён.", show_alert=True)
    masters = db.get_all_masters()
    await callback.message.edit_text(
        "👩 <b>Мастера</b>", reply_markup=admin_masters_keyboard(masters), parse_mode="HTML"
    )


@router.callback_query(F.data == "admin:add_master")
async def prompt_add_master(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.adding_master_name)
    await callback.message.edit_text("👩 <b>Добавление мастера</b>\n\nВведите имя:", parse_mode="HTML")


@router.message(AdminStates.adding_master_name)
async def on_master_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Введите корректное имя (мин. 2 символа).")
        return
    await state.update_data(master_name=name)
    await state.set_state(AdminStates.adding_master_specialty)
    await message.answer(
        f"👩 Имя: <b>{name}</b>\n\nВведите специализацию (или «-» чтобы пропустить):", parse_mode="HTML"
    )


@router.message(AdminStates.adding_master_specialty)
async def on_master_specialty(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    specialty = message.text.strip()
    if specialty == "-":
        specialty = None
    db.add_master(data["master_name"], specialty)
    await message.answer(
        f"✅ Мастер <b>{data['master_name']}</b> добавлен.",
        reply_markup=admin_masters_keyboard(db.get_all_masters()), parse_mode="HTML"
    )


# ── Services ──────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin:services")
async def show_services(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    services = db.get_all_services()
    text = "💰 <b>Прайс-лист</b>" + ("" if services else "\n\nУслуг пока нет.")
    await callback.message.edit_text(
        text, reply_markup=admin_services_keyboard(services), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:service:"))
async def show_service_detail(callback: CallbackQuery):
    service_id = int(callback.data.split(":")[-1])
    s = db.get_service(service_id)
    if not s:
        await callback.answer("Услуга не найдена.", show_alert=True)
        return
    status = "✅ активна" if s["is_active"] else "❌ не активна"
    text = (
        f"✨ <b>{s['name']}</b>\n\n"
        f"Цена: <b>{s['price']} ₽</b>\n"
        f"Длительность: {s.get('duration_min', 60)} мин\n"
        f"Статус: {status}"
    )
    await callback.message.edit_text(
        text, reply_markup=admin_service_detail_keyboard(service_id, bool(s["is_active"])), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:edit_service_price:"))
async def start_edit_service_price(callback: CallbackQuery, state: FSMContext):
    service_id = int(callback.data.split(":")[-1])
    await state.update_data(service_id=service_id)
    await state.set_state(AdminStates.editing_service_price)
    await callback.message.edit_text("💰 Введите новую цену в рублях (число):", parse_mode="HTML")


@router.message(AdminStates.editing_service_price)
async def on_service_price_edit(message: Message, state: FSMContext):
    data = await state.get_data()
    try:
        price = int(message.text.strip())
        if price < 0:
            raise ValueError
    except ValueError:
        await message.answer("Введите число, например: 2000")
        return
    await state.clear()
    db.update_service_price(data["service_id"], price)
    await message.answer("✅ Цена обновлена.", reply_markup=admin_services_keyboard(db.get_all_services()), parse_mode="HTML")


@router.callback_query(F.data.startswith("admin:toggle_service:"))
async def toggle_service(callback: CallbackQuery):
    db.toggle_service(int(callback.data.split(":")[-1]))
    await show_service_detail(callback)


@router.callback_query(F.data.startswith("admin:delete_service:"))
async def delete_service(callback: CallbackQuery):
    db.delete_service(int(callback.data.split(":")[-1]))
    await callback.answer("Услуга удалена.", show_alert=True)
    await callback.message.edit_text(
        "💰 <b>Прайс-лист</b>", reply_markup=admin_services_keyboard(db.get_all_services()), parse_mode="HTML"
    )


@router.callback_query(F.data == "admin:add_service")
async def prompt_add_service(callback: CallbackQuery, state: FSMContext):
    await state.set_state(AdminStates.adding_service_name)
    await callback.message.edit_text("💰 <b>Добавление услуги</b>\n\nВведите название:", parse_mode="HTML")


@router.message(AdminStates.adding_service_name)
async def on_service_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Введите корректное название.")
        return
    await state.update_data(service_name=name)
    await state.set_state(AdminStates.adding_service_price)
    await message.answer(
        f"✨ <b>{name}</b>\n\nЦена в рублях (например: <code>2000</code>):", parse_mode="HTML"
    )


@router.message(AdminStates.adding_service_price)
async def on_service_price(message: Message, state: FSMContext):
    try:
        price = int(message.text.strip())
        if price < 0:
            raise ValueError
    except ValueError:
        await message.answer("Введите число, например: 2000")
        return
    await state.update_data(service_price=price)
    await state.set_state(AdminStates.adding_service_duration)
    await message.answer(
        f"Цена: <b>{price} ₽</b>\n\nДлительность в минутах (или «-» пропустить):", parse_mode="HTML"
    )


@router.message(AdminStates.adding_service_duration)
async def on_service_duration(message: Message, state: FSMContext):
    data = await state.get_data()
    text = message.text.strip()
    duration = 60
    if text != "-":
        try:
            duration = int(text)
            if duration <= 0:
                raise ValueError
        except ValueError:
            await message.answer("Введите число минут, например: 60")
            return
    await state.clear()
    db.add_service(data["service_name"], data["service_price"], duration)
    await message.answer(
        f"✅ Услуга <b>{data['service_name']}</b> добавлена.",
        reply_markup=admin_services_keyboard(db.get_all_services()), parse_mode="HTML"
    )


# ── Reviews ───────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin:reviews")
async def show_reviews_admin(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    reviews = db.get_all_reviews()
    text = f"⭐ <b>Отзывы</b>  —  {len(reviews)} всего"
    if not reviews:
        text += "\n\nОтзывов пока нет."
    await callback.message.edit_text(
        text, reply_markup=admin_reviews_keyboard(reviews), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:review:"))
async def show_review_detail(callback: CallbackQuery):
    review_id = int(callback.data.split(":")[-1])
    reviews = db.get_all_reviews()
    r = next((x for x in reviews if x["id"] == review_id), None)
    if not r:
        await callback.answer("Отзыв не найден.", show_alert=True)
        return
    stars_str = "⭐" * r["rating"] if r.get("rating") else "без оценки"
    text = (
        f"⭐ <b>Отзыв #{r['id']}</b>  {'👁 виден' if r['is_visible'] else '🙈 скрыт'}\n\n"
        f"Клиент: <b>{r['user_name']}</b>\n"
        f"Оценка: {stars_str}\n"
        f"Дата: {r['created_at'][:10]}\n\n"
        f"{r['text']}"
    )
    await callback.message.edit_text(
        text, reply_markup=admin_review_detail_keyboard(review_id, bool(r["is_visible"])), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:toggle_review:"))
async def toggle_review(callback: CallbackQuery):
    review_id = int(callback.data.split(":")[-1])
    db.toggle_review_visibility(review_id)
    await show_review_detail(callback)


@router.callback_query(F.data.startswith("admin:delete_review:"))
async def delete_review(callback: CallbackQuery):
    review_id = int(callback.data.split(":")[-1])
    db.delete_review(review_id)
    await callback.answer("Отзыв удалён.", show_alert=True)
    reviews = db.get_all_reviews()
    await callback.message.edit_text(
        f"⭐ <b>Отзывы</b>  —  {len(reviews)} всего",
        reply_markup=admin_reviews_keyboard(reviews), parse_mode="HTML"
    )


# ── Blacklist ─────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin:blacklist")
async def show_blacklist(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    bl = db.get_blacklist()
    text = f"🚫 <b>Чёрный список</b>  —  {len(bl)} пользователей"
    if not bl:
        text += "\n\nСписок пуст."
    await callback.message.edit_text(
        text, reply_markup=admin_blacklist_keyboard(bl), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:bl_user:"))
async def show_bl_user(callback: CallbackQuery):
    user_id = int(callback.data.split(":")[-1])
    bl = db.get_blacklist()
    u = next((x for x in bl if x["user_id"] == user_id), None)
    if not u:
        await callback.answer("Не найден.", show_alert=True)
        return
    text = (
        f"🚫 <b>{u['user_name'] or 'Без имени'}</b>\n"
        f"ID: <code>{u['user_id']}</code>\n"
        f"Причина: {u.get('reason') or '—'}\n"
        f"Добавлен: {u['created_at'][:10]}"
    )
    await callback.message.edit_text(
        text, reply_markup=admin_bl_user_keyboard(user_id), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:bl_remove:"))
async def bl_remove(callback: CallbackQuery):
    user_id = int(callback.data.split(":")[-1])
    db.remove_from_blacklist(user_id)
    await callback.answer("Пользователь разблокирован.", show_alert=True)
    bl = db.get_blacklist()
    text = f"🚫 <b>Чёрный список</b>  —  {len(bl)} пользователей"
    if not bl:
        text += "\n\nСписок пуст."
    await callback.message.edit_text(
        text, reply_markup=admin_blacklist_keyboard(bl), parse_mode="HTML"
    )


# ── Statistics ────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin:stats")
async def show_stats(callback: CallbackQuery):
    s = db.get_stats()
    cancel_rate = round(s["cancelled"] / s["total"] * 100) if s["total"] else 0
    text = (
        f"📊 <b>Статистика</b>\n\n"
        f"📋  Всего записей: <b>{s['total']}</b>\n"
        f"✅  Активных: <b>{s['confirmed']}</b>\n"
        f"❌  Отменено: <b>{s['cancelled']}</b>  ({cancel_rate}%)\n"
        f"💳  Ожидают оплаты: <b>{s['pending_payments']}</b>\n"
        f"📅  В этом месяце: <b>{s['month_count']}</b>\n"
        f"💰  Выручка (активные): <b>{s['revenue']:,} ₽</b>\n"
    )
    if s["top_services"]:
        text += "\n🏆 <b>Топ услуг:</b>\n"
        medals = ["🥇", "🥈", "🥉", "4.", "5."]
        for i, svc in enumerate(s["top_services"]):
            text += f"{medals[i]}  {svc['service_name']}  —  {svc['cnt']} раз\n"
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="← Назад", callback_data="admin:panel")]
    ])
    await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")


# ── Очистка данных ───────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin:test_sheets")
async def test_sheets(callback: CallbackQuery):
    await callback.answer("Проверяю соединение…")
    from services.sheets import test_connection
    result = await test_connection()
    await callback.bot.send_message(
        callback.from_user.id,
        f"🔗 <b>Тест Google Sheets</b>\n\n{result}",
        parse_mode="HTML",
    )


@router.callback_query(F.data == "admin:clear_data")
async def prompt_clear_data(callback: CallbackQuery):
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⚠️  Да, очистить всё", callback_data="admin:clear_data_confirm")],
        [InlineKeyboardButton(text="← Отмена",            callback_data="admin:panel")],
    ])
    await callback.message.edit_text(
        "⚠️ <b>Очистка данных</b>\n\n"
        "Будут удалены:\n"
        "• Все записи клиентов\n"
        "• Все слоты\n"
        "• Тикеты поддержки\n"
        "• Отзывы\n"
        "• Портфолио\n"
        "• Чёрный список\n\n"
        "<b>Настройки, мастера и услуги сохранятся.</b>\n\n"
        "Это действие <b>необратимо!</b>",
        reply_markup=kb, parse_mode="HTML"
    )


@router.callback_query(F.data == "admin:clear_data_confirm")
async def confirm_clear_data(callback: CallbackQuery):
    db.clear_all_data()
    await callback.answer("✅ Все данные очищены.", show_alert=True)
    await callback.message.edit_text(
        "⚙️ <b>Панель администратора</b>\n\nВыберите раздел:",
        reply_markup=admin_panel_keyboard(), parse_mode="HTML"
    )


# ── Settings ──────────────────────────────────────────────────────────────────

@router.callback_query(F.data == "admin:settings")
async def show_settings(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    current = {key: db.get_setting(key) for key, _ in SETTINGS_META}
    await callback.message.edit_text(
        "⚙️ <b>Настройки бота</b>\n\nНажмите на пункт чтобы изменить:",
        reply_markup=admin_settings_keyboard(current), parse_mode="HTML"
    )


@router.callback_query(F.data == "admin:edit_setting:default_times")
async def edit_default_times(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    current = [t.strip() for t in db.get_setting("default_times").split(",") if t.strip()]
    await callback.message.edit_text(
        "⏰ <b>Время по умолчанию</b>\n\n"
        "Нажмите на время чтобы включить/выключить его.\n"
        "✅ — добавляется в новые слоты  ➕ — не добавляется",
        reply_markup=admin_default_times_keyboard(current),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("admin:toggle_default_time:"))
async def toggle_default_time(callback: CallbackQuery):
    time_str = callback.data[len("admin:toggle_default_time:"):]
    current = [t.strip() for t in db.get_setting("default_times").split(",") if t.strip()]
    if time_str in current:
        current.remove(time_str)
        action = "убрано"
    else:
        current.append(time_str)
        current.sort()
        action = "добавлено"
    db.set_setting("default_times", ",".join(current))
    await callback.answer(f"{time_str} {action}")
    await callback.message.edit_reply_markup(reply_markup=admin_default_times_keyboard(current))


@router.callback_query(F.data.startswith("admin:edit_setting:"))
async def start_edit_setting(callback: CallbackQuery, state: FSMContext):
    key = callback.data[len("admin:edit_setting:"):]
    label = next((lbl for k, lbl in SETTINGS_META if k == key), key)
    current = db.get_setting(key)
    await state.update_data(setting_key=key)
    await state.set_state(AdminStates.editing_setting)
    await callback.message.edit_text(
        f"⚙️ <b>{label}</b>\n\n"
        f"Текущее значение:\n<code>{current or '(пусто)'}</code>\n\n"
        "Введите новое значение:",
        parse_mode="HTML"
    )


@router.message(AdminStates.editing_setting, F.text, ~F.text.startswith("/"))
async def save_setting(message: Message, state: FSMContext):
    data = await state.get_data()
    key = data["setting_key"]
    await state.clear()
    db.set_setting(key, message.text.strip())
    current = {k: db.get_setting(k) for k, _ in SETTINGS_META}
    await message.answer(
        "✅ Сохранено.",
        reply_markup=admin_settings_keyboard(current), parse_mode="HTML"
    )


# ── Noop handler ──────────────────────────────────────────────────────────────

@router.callback_query(F.data == "cal:noop")
async def cal_noop(callback: CallbackQuery):
    await callback.answer()
