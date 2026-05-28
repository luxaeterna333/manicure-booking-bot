import logging
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import database as db
from keyboards import (
    booking_nav_keyboard, confirm_booking_keyboard, main_menu, back_to_menu,
    masters_keyboard, services_keyboard, sbp_payment_keyboard,
    payment_method_keyboard, cancel_fsm_keyboard,
)
from states import BookingStates
from services.sheets import append_booking

logger = logging.getLogger(__name__)
router = Router()


def _booking_text(date: str, data: dict) -> str:
    lines = [f"💅 <b>Запись на маникюр</b>\n\n<b>{db.format_date_full(date)}</b>"]
    if data.get("master_name"):
        lines.append(f"👩 Мастер: <b>{data['master_name']}</b>")
    if data.get("service_name"):
        price_str = f" — {data['price']} ₽" if data.get("price") is not None else ""
        lines.append(f"✨ Услуга: <b>{data['service_name']}{price_str}</b>")
    lines.append("\nВыберите удобное время:")
    return "\n".join(lines)


@router.callback_query(F.data == "menu:booking")
async def show_booking(callback: CallbackQuery, state: FSMContext):
    if db.is_blacklisted(callback.from_user.id):
        await callback.answer("Запись временно недоступна.", show_alert=True)
        return
    await state.clear()
    masters = db.get_active_masters()
    if masters:
        await state.set_state(BookingStates.choosing_master)
        await callback.message.edit_text(
            "💅 <b>Запись на маникюр</b>\n\nВыберите мастера:",
            reply_markup=masters_keyboard(masters),
            parse_mode="HTML",
        )
        return
    await _proceed_to_services(callback, state, master_id=0, master_name=None)


async def _proceed_to_services(callback, state, master_id: int, master_name):
    await state.update_data(master_id=master_id, master_name=master_name)
    services = db.get_active_services()
    if services:
        await state.set_state(BookingStates.choosing_service)
        text = "💅 <b>Запись на маникюр</b>"
        if master_name:
            text += f"\n\n👩 Мастер: <b>{master_name}</b>"
        text += "\n\nВыберите услугу:"
        await callback.message.edit_text(text, reply_markup=services_keyboard(services), parse_mode="HTML")
        return
    await state.update_data(service_id=None, service_name=None, price=None)
    await _proceed_to_dates(callback, state)


async def _proceed_to_dates(callback, state):
    await state.set_state(None)
    data = await state.get_data()
    master_id = data.get("master_id", 0)
    dates = db.get_available_dates(master_id)
    if not dates:
        await callback.message.edit_text(
            "💅 К сожалению, свободных дат пока нет.\n\nСвяжитесь с мастером для записи.",
            reply_markup=back_to_menu(),
        )
        return
    current = dates[0]
    times = db.get_available_times(current, master_id)
    await callback.message.edit_text(
        _booking_text(current, data),
        reply_markup=booking_nav_keyboard(dates, current, times),
        parse_mode="HTML",
    )


@router.callback_query(BookingStates.choosing_master, F.data.startswith("book:master:"))
async def on_master_selected(callback: CallbackQuery, state: FSMContext):
    master_id = int(callback.data.split(":")[-1])
    master = db.get_master(master_id)
    if not master:
        await callback.answer("Мастер не найден.", show_alert=True)
        return
    await _proceed_to_services(callback, state, master_id, master["name"])


@router.callback_query(BookingStates.choosing_service, F.data.startswith("book:service:"))
async def on_service_selected(callback: CallbackQuery, state: FSMContext):
    service_id = int(callback.data.split(":")[-1])
    service = db.get_service(service_id)
    if not service:
        await callback.answer("Услуга не найдена.", show_alert=True)
        return
    await state.update_data(service_id=service_id, service_name=service["name"], price=service["price"])
    await _proceed_to_dates(callback, state)


@router.callback_query(F.data.startswith("book:dnav:"))
async def navigate_date(callback: CallbackQuery, state: FSMContext):
    date = callback.data.split(":", 2)[2]
    data = await state.get_data()
    master_id = data.get("master_id", 0)
    dates = db.get_available_dates(master_id)
    if date not in dates:
        await callback.answer("Эта дата уже недоступна.", show_alert=True)
        return
    times = db.get_available_times(date, master_id)
    await callback.message.edit_text(
        _booking_text(date, data),
        reply_markup=booking_nav_keyboard(dates, date, times),
        parse_mode="HTML",
    )


@router.callback_query(F.data.startswith("book:time:"))
async def on_time_selected(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split(":", 3)
    date, time = parts[2], parts[3]
    data = await state.get_data()
    master_id = data.get("master_id", 0)

    if time not in db.get_available_times(date, master_id):
        await callback.answer("Это время только что заняли. Выберите другое!", show_alert=True)
        dates = db.get_available_dates(master_id)
        times = db.get_available_times(date, master_id) if date in dates else []
        if times:
            await callback.message.edit_text(
                _booking_text(date, data),
                reply_markup=booking_nav_keyboard(dates, date, times),
                parse_mode="HTML",
            )
        elif dates:
            await _proceed_to_dates(callback, state)
        return

    await state.update_data(date=date, time=time)
    await state.set_state(BookingStates.entering_name)
    text = f"💅 <b>{db.format_date_full(date)}</b>  ·  <b>{time}</b>"
    if data.get("master_name"):
        text += f"\n👩 <b>{data['master_name']}</b>"
    if data.get("service_name"):
        price_str = f" — {data['price']} ₽" if data.get("price") is not None else ""
        text += f"\n✨ <b>{data['service_name']}{price_str}</b>"
    text += "\n\nВведите ваше <b>имя</b>:"
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=cancel_fsm_keyboard("menu:main"))


@router.message(BookingStates.entering_name, F.text, ~F.text.startswith("/"))
async def on_name_entered(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("Введите корректное имя (минимум 2 символа).", reply_markup=cancel_fsm_keyboard("menu:main"))
        return
    await state.update_data(name=name)
    await state.set_state(BookingStates.entering_phone)
    await message.answer(
        f"🤍 Имя: <b>{name}</b>\n\nВведите <b>номер телефона</b>:\n<i>Пример: +79001234567</i>",
        parse_mode="HTML",
        reply_markup=cancel_fsm_keyboard("menu:main"),
    )


@router.message(BookingStates.entering_phone, F.text, ~F.text.startswith("/"))
async def on_phone_entered(message: Message, state: FSMContext):
    phone = message.text.strip()
    if len(phone) < 7:
        await message.answer("Введите корректный номер телефона.")
        return
    data = await state.get_data()
    await state.update_data(phone=phone)
    await state.set_state(BookingStates.confirming)

    date_str = data.get("date", "")
    time_str = data.get("time", "")
    text = (
        "💅 <b>Проверьте данные</b>\n\n"
        f"🗓  Дата: <b>{db.format_date_full(date_str) if date_str else '—'}</b>\n"
        f"🕐  Время: <b>{time_str or '—'}</b>\n"
    )
    if data.get("master_name"):
        text += f"👩  Мастер: <b>{data['master_name']}</b>\n"
    if data.get("service_name"):
        price_str = f" — {data['price']} ₽" if data.get("price") is not None else ""
        text += f"✨  Услуга: <b>{data['service_name']}{price_str}</b>\n"
    text += f"🤍  Имя: <b>{data.get('name', '—')}</b>\n📱  Телефон: <b>{phone}</b>"
    await message.answer(text, reply_markup=confirm_booking_keyboard(), parse_mode="HTML")


@router.callback_query(BookingStates.confirming, F.data == "book:confirm")
async def on_confirm(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.clear()

    username = callback.from_user.username
    tg_username = f"@{username}" if username else "—"

    prepayment = db.get_setting("prepayment_enabled") == "1"
    pay_method = db.get_setting("prepayment_method")
    payment_status = "pending" if prepayment else "none"

    booking_id = db.book_slot(
        date=data["date"], time=data["time"],
        user_id=callback.from_user.id, name=data["name"], phone=data["phone"],
        username=tg_username, master_id=data.get("master_id", 0),
        service_id=data.get("service_id"), service_name=data.get("service_name"),
        price=data.get("price"), payment_status=payment_status,
    )
    if booking_id is None:
        await callback.message.edit_text("Это время только что заняли. Выберите другое.", reply_markup=main_menu())
        return

    if prepayment:
        # Calculate 50% of service price; fall back to settings if no price
        if data.get("price") is not None:
            sbp_amount = max(1, int(data["price"] * 0.5))
            stars_amount = max(1, int(int(db.get_setting("stars_amount") or "50") * 0.5))
        else:
            sbp_amount = int(db.get_setting("prepayment_amount") or "500")
            stars_amount = int(db.get_setting("stars_amount") or "50")
        if pay_method == "stars":
            await _send_stars_invoice(callback, booking_id, data, stars_amount)
        elif pay_method == "both":
            await callback.message.edit_text(
                f"💳 <b>Выберите способ оплаты</b>\n\nПредоплата обязательна для подтверждения записи.",
                reply_markup=payment_method_keyboard(booking_id, sbp_amount, stars_amount),
                parse_mode="HTML",
            )
        else:  # sbp
            await _send_sbp_instructions(callback, booking_id, data, sbp_amount)
        return

    await _finish_booking(callback, booking_id, data, tg_username)


async def _finish_booking(callback, booking_id: int, data: dict, tg_username: str):
    from config import MASTER_CHAT_ID
    if MASTER_CHAT_ID:
        notify = (
            f"💅 <b>Новая запись</b>\n\n"
            f"🤍  Клиент: <b>{data['name']}</b>\n"
            f"📱  Телефон: <b>{data['phone']}</b>\n"
            f"🗓  Дата: <b>{db.format_date_full(data['date'])}</b>\n"
            f"🕐  Время: <b>{data['time']}</b>\n"
            f"💬  Telegram: <b>{tg_username}</b>"
        )
        if data.get("master_name"):
            notify += f"\n👩  Мастер: <b>{data['master_name']}</b>"
        if data.get("service_name"):
            price_str = f" — {data['price']} ₽" if data.get("price") is not None else ""
            notify += f"\n✨  Услуга: <b>{data['service_name']}{price_str}</b>"
        try:
            await callback.bot.send_message(MASTER_CHAT_ID, notify, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Notify master error: {e}")

    try:
        row = await append_booking(
            booking_id, data["name"], data["phone"], tg_username,
            data["date"], data["time"],
            master_name=data.get("master_name"),
            service_name=data.get("service_name"),
            price=data.get("price"),
        )
        if row:
            db.set_booking_sheets_row(booking_id, row)
    except Exception as e:
        logger.error(f"Sheets error: {e}")

    success = (
        f"🌸 <b>Запись подтверждена!</b>\n\n"
        f"<b>{db.format_date_full(data['date'])}</b>  ·  <b>{data['time']}</b>\n"
    )
    if data.get("master_name"):
        success += f"👩 <b>{data['master_name']}</b>\n"
    if data.get("service_name"):
        price_str = f" — {data['price']} ₽" if data.get("price") is not None else ""
        success += f"✨ <b>{data['service_name']}{price_str}</b>\n"
    success += "\nЖдём вас! 🤍"
    await callback.message.edit_text(success, reply_markup=main_menu(), parse_mode="HTML")


async def _send_sbp_instructions(callback, booking_id: int, data: dict, amount: int):
    phone = db.get_setting("sbp_phone") or "(номер не указан)"
    text = (
        f"💳 <b>Предоплата по СБП — {amount} ₽</b>\n\n"
        f"Номер для перевода:\n"
        f"<code>{phone}</code>\n\n"
        f"<b>Как перевести:</b>\n"
        f"1. Откройте приложение вашего банка\n"
        f"2. Переводы → По номеру телефона\n"
        f"3. Введите номер выше и сумму <b>{amount} ₽</b>\n"
        f"4. Подтвердите перевод\n\n"
        f"После оплаты нажмите кнопку ниже ↓"
    )
    await callback.message.edit_text(text, reply_markup=sbp_payment_keyboard(booking_id), parse_mode="HTML")


async def _send_stars_invoice(callback, booking_id: int, data: dict, stars: int):
    from aiogram.types import LabeledPrice
    service_label = data.get("service_name") or "Маникюр"
    try:
        await callback.message.delete()
        await callback.bot.send_invoice(
            chat_id=callback.from_user.id,
            title=f"Предоплата — {service_label}",
            description=(
                f"{db.format_date_full(data['date'])} · {data['time']}\n"
                f"Клиент: {data['name']}"
            ),
            payload=f"booking_{booking_id}",
            currency="XTR",
            prices=[LabeledPrice(label="Предоплата", amount=stars)],
        )
    except Exception as e:
        logger.error(f"Stars invoice error: {e}")
        await callback.bot.send_message(
            callback.from_user.id,
            "⚠️ Не удалось создать счёт. Свяжитесь с мастером.",
            reply_markup=main_menu()
        )


# ── Выбор способа оплаты (метод "both") ──────────────────────────────────────

@router.callback_query(F.data.startswith("pay:choose_sbp:"))
async def on_choose_sbp(callback: CallbackQuery):
    parts = callback.data.split(":")
    booking_id, amount = int(parts[2]), int(parts[3])
    booking = db.get_booking(booking_id)
    if not booking:
        await callback.answer("Запись не найдена.", show_alert=True)
        return
    await _send_sbp_instructions(callback, booking_id, {}, amount)


@router.callback_query(F.data.startswith("pay:choose_stars:"))
async def on_choose_stars(callback: CallbackQuery):
    parts = callback.data.split(":")
    booking_id, stars = int(parts[2]), int(parts[3])
    booking = db.get_booking(booking_id)
    if not booking:
        await callback.answer("Запись не найдена.", show_alert=True)
        return
    data = {
        "date": booking["date"],
        "time": booking["time"],
        "name": booking["name"],
        "service_name": booking.get("service_name"),
        "price": booking.get("price"),
    }
    await _send_stars_invoice(callback, booking_id, data, stars)


# ── SBP payment confirmation by client ───────────────────────────────────────

@router.callback_query(F.data.startswith("pay:sbp_done:"))
async def sbp_done(callback: CallbackQuery):
    booking_id = int(callback.data.split(":")[-1])
    booking = db.get_booking(booking_id)
    if not booking:
        await callback.answer("Запись не найдена.", show_alert=True)
        return
    from config import ADMIN_IDS
    notify = (
        f"💳 <b>Ожидает подтверждения оплаты СБП</b>\n\n"
        f"Запись #{booking_id}  ·  {booking['name']}\n"
        f"🗓  {db.format_date_full(booking['date'])}  ·  {booking['time']}\n"
        f"📱  {booking['phone']}\n\n"
        "Проверьте перевод и подтвердите в /admin → Записи."
    )
    db.set_payment_notified(booking_id)
    for admin_id in ADMIN_IDS:
        try:
            await callback.bot.send_message(admin_id, notify, parse_mode="HTML")
        except Exception:
            pass
    text = (
        "✅ Мы получили уведомление об оплате.\n\n"
        "Администратор проверит перевод и подтвердит запись — вы получите сообщение."
    )
    await callback.message.edit_text(text, reply_markup=main_menu())


@router.callback_query(F.data.startswith("pay:cancel:"))
async def pay_cancel(callback: CallbackQuery):
    booking_id = int(callback.data.split(":")[-1])
    db.cancel_booking(booking_id)
    await callback.message.edit_text("❌ Запись отменена.", reply_markup=main_menu())
