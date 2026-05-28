import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeChat, BotCommandScopeDefault, CallbackQuery, Message, PreCheckoutQuery

from config import BOT_TOKEN
from database import (
    init_db, seed_slots,
    set_booking_payment_status, set_booking_sheets_row,
    get_booking_by_payment_payload, get_booking,
    format_date_full,
)
from keyboards import main_menu
from middlewares import AntiSpamMiddleware
from handlers.start import router as start_router
from handlers.booking import router as booking_router
from handlers.portfolio import router as portfolio_router
from handlers.contact import router as contact_router
from handlers.support import router as support_router
from handlers.reviews import router as reviews_router
from handlers.admin import router as admin_router
from services import scheduler as sched

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


async def main():
    init_db()
    seed_slots()
    logger.info("База данных инициализирована")

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    spam = AntiSpamMiddleware()
    dp.message.middleware(spam)
    dp.callback_query.middleware(spam)

    dp.include_router(admin_router)
    dp.include_router(start_router)      # /start всегда очищает FSM и идёт в меню
    dp.include_router(booking_router)
    dp.include_router(reviews_router)
    dp.include_router(portfolio_router)
    dp.include_router(contact_router)
    dp.include_router(support_router)

    # ── Глобальная кнопка "Главное меню" ────────────────────────────────────
    @dp.callback_query(F.data == "menu:main")
    async def back_to_main(callback: CallbackQuery, state: FSMContext):
        await state.clear()
        await callback.message.edit_text("💅 Выберите раздел:", reply_markup=main_menu())

    # ── Telegram Stars: предварительная проверка ─────────────────────────────
    @dp.pre_checkout_query()
    async def pre_checkout(query: PreCheckoutQuery):
        await query.answer(ok=True)

    # ── Telegram Stars: успешная оплата ─────────────────────────────────────
    @dp.message(F.successful_payment)
    async def successful_payment(message: Message):
        payload = message.successful_payment.invoice_payload
        booking = get_booking_by_payment_payload(payload)
        if not booking:
            logger.error(f"Stars: запись не найдена для payload {payload}")
            return

        booking_id = booking["id"]
        set_booking_payment_status(booking_id, "paid")
        tg = booking.get("telegram_username") or "—"

        # Подтверждение клиенту
        success = (
            f"🌸 <b>Оплата прошла — запись подтверждена!</b>\n\n"
            f"<b>{format_date_full(booking['date'])}</b>  ·  <b>{booking['time']}</b>\n"
        )
        if booking.get("master_name"):
            success += f"👩 <b>{booking['master_name']}</b>\n"
        if booking.get("service_name"):
            price_str = f" — {booking['price']} ₽" if booking.get("price") is not None else ""
            success += f"✨ <b>{booking['service_name']}{price_str}</b>\n"
        success += "\nЖдём вас! 🤍"
        await message.answer(success, reply_markup=main_menu(), parse_mode="HTML")

        # Уведомить мастера
        from config import MASTER_CHAT_ID, ADMIN_IDS
        notify = (
            f"💅 <b>Новая запись (оплачена Stars)</b>\n\n"
            f"🤍  {booking['name']}\n"
            f"📱  {booking['phone']}\n"
            f"🗓  {format_date_full(booking['date'])}  ·  {booking['time']}\n"
            f"💬  {tg}"
        )
        if booking.get("master_name"):
            notify += f"\n👩  {booking['master_name']}"
        if booking.get("service_name"):
            price_str = f" — {booking['price']} ₽" if booking.get("price") is not None else ""
            notify += f"\n✨  {booking['service_name']}{price_str}"

        targets = set(ADMIN_IDS)
        if MASTER_CHAT_ID:
            targets.add(MASTER_CHAT_ID)
        for chat_id in targets:
            try:
                await message.bot.send_message(chat_id, notify, parse_mode="HTML")
            except Exception as e:
                logger.error(f"Stars уведомление: {e}")

        # Обновить Google Sheets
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
                set_booking_sheets_row(booking_id, row)
        except Exception as e:
            logger.error(f"Stars Sheets: {e}")

    # ── Запуск планировщика ──────────────────────────────────────────────────
    sched.setup(bot)

    from config import ADMIN_IDS as _admin_ids
    await bot.set_my_commands(
        [BotCommand(command="start", description="Главное меню")],
        scope=BotCommandScopeDefault(),
    )
    admin_commands = [
        BotCommand(command="start", description="Главное меню"),
        BotCommand(command="admin", description="Панель администратора"),
    ]
    for _aid in _admin_ids:
        try:
            await bot.set_my_commands(admin_commands, scope=BotCommandScopeChat(chat_id=_aid))
        except Exception as _e:
            logger.warning(f"set_my_commands для admin {_aid}: {_e}")

    await bot.delete_webhook(drop_pending_updates=True)
    logger.info("Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
