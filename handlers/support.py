import logging
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton

import database as db
from config import ADMIN_IDS
from keyboards import (
    main_menu, support_menu_keyboard, user_tickets_keyboard,
    user_ticket_detail_keyboard, cancel_fsm_keyboard, TICKET_STATUS_ICON,
)
from states import SupportStates

logger = logging.getLogger(__name__)
router = Router()


@router.callback_query(F.data == "menu:support")
async def show_support(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    tickets = db.get_user_tickets(callback.from_user.id)
    await callback.message.edit_text(
        "🕊 <b>Поддержка</b>\n\n"
        "Здесь вы можете задать вопрос мастеру или посмотреть свои обращения.",
        reply_markup=support_menu_keyboard(bool(tickets)),
        parse_mode="HTML"
    )


@router.callback_query(F.data == "support:new")
async def start_new_ticket(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SupportStates.writing_message)
    await callback.message.edit_text(
        "🕊 <b>Новое обращение</b>\n\n"
        "Напишите ваш вопрос — мастер ответит в ближайшее время.\n\n"
        "<i>Введите сообщение:</i>",
        reply_markup=cancel_fsm_keyboard("menu:support"),
        parse_mode="HTML"
    )


@router.message(SupportStates.writing_message, F.text, ~F.text.startswith("/"))
async def receive_support_message(message: Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    username = f"@{user.username}" if user.username else "—"
    text = message.text.strip()

    ticket_id = db.create_ticket(user.id, user.full_name, username, text)

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✍️ Открыть тикет", callback_data=f"admin:ticket:{ticket_id}")
    ]])
    notify_text = (
        f"🕊 <b>Новый тикет #{ticket_id}</b>\n\n"
        f"👤  {user.full_name}  (<code>{user.id}</code>)\n"
        f"✈️  {username}\n\n"
        f"💬  {text}"
    )
    for admin_id in ADMIN_IDS:
        try:
            await message.bot.send_message(admin_id, notify_text, reply_markup=kb, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Support notify error: {e}")

    await message.answer(
        f"🕊 <b>Сообщение отправлено!</b>\n\n"
        f"Тикет <b>#{ticket_id}</b> создан. Мастер ответит вам в ближайшее время. 🤍",
        reply_markup=main_menu(),
        parse_mode="HTML"
    )


@router.callback_query(F.data == "support:my_tickets")
async def show_my_tickets(callback: CallbackQuery):
    tickets = db.get_user_tickets(callback.from_user.id)
    if not tickets:
        await callback.answer("Обращений пока нет.", show_alert=True)
        return
    open_count = sum(1 for t in tickets if t["status"] in ("open", "answered"))
    text = (
        f"📋 <b>Мои обращения</b>  —  {len(tickets)} всего"
        + (f", {open_count} активных" if open_count else "")
        + "\n\n🔴 открыт  🟡 отвечен  ✅ закрыт"
    )
    await callback.message.edit_text(
        text, reply_markup=user_tickets_keyboard(tickets), parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("support:my_ticket:"))
async def show_my_ticket_detail(callback: CallbackQuery):
    ticket_id = int(callback.data.split(":")[-1])
    ticket = db.get_ticket(ticket_id)
    if not ticket or ticket["user_id"] != callback.from_user.id:
        await callback.answer("Тикет не найден.", show_alert=True)
        return

    replies = db.get_ticket_replies(ticket_id)
    icon = TICKET_STATUS_ICON.get(ticket["status"], "⚪")
    status_label = {"open": "открыт", "answered": "отвечен", "closed": "закрыт"}.get(
        ticket["status"], ticket["status"]
    )
    text = (
        f"🕊 <b>Обращение #{ticket_id}</b>  {icon} {status_label}\n"
        f"📅  {ticket['created_at'][:16]}\n\n"
        f"<b>Ваш вопрос:</b>\n{ticket['message']}"
    )
    if replies:
        for r in replies:
            who = "👤 Вы" if r.get("from_user") == "user" else "✍️ Мастер"
            t = r["created_at"][:16]
            if r.get("media_type") == "photo":
                text += f"\n\n{'─'*20}\n{who}  ({t}):\n[📷 Фото] {r.get('text') or ''}"
            elif r.get("media_type") == "video":
                text += f"\n\n{'─'*20}\n{who}  ({t}):\n[🎥 Видео] {r.get('text') or ''}"
            else:
                text += f"\n\n{'─'*20}\n{who}  ({t}):\n{r['text']}"
    elif ticket["status"] == "open":
        text += "\n\n<i>Ответ ещё не получен — ожидайте.</i>"

    await callback.message.edit_text(
        text, reply_markup=user_ticket_detail_keyboard(ticket_id, ticket["status"]), parse_mode="HTML"
    )


# ── Пользователь продолжает диалог в тикете ──────────────────────────────────

@router.callback_query(F.data.startswith("support:reply_ticket:"))
async def user_reply_ticket(callback: CallbackQuery, state: FSMContext):
    ticket_id = int(callback.data.split(":")[-1])
    ticket = db.get_ticket(ticket_id)
    if not ticket or ticket["user_id"] != callback.from_user.id:
        await callback.answer("Тикет не найден.", show_alert=True)
        return
    await state.update_data(ticket_id=ticket_id)
    await state.set_state(SupportStates.replying_to_ticket)
    await callback.message.edit_text(
        f"🕊 <b>Обращение #{ticket_id}</b>\n\nВведите ваше сообщение:",
        reply_markup=cancel_fsm_keyboard(f"support:my_ticket:{ticket_id}"),
        parse_mode="HTML"
    )


@router.message(SupportStates.replying_to_ticket, F.text, ~F.text.startswith("/"))
async def receive_user_ticket_reply(message: Message, state: FSMContext):
    data = await state.get_data()
    ticket_id = data.get("ticket_id")
    await state.clear()
    ticket = db.get_ticket(ticket_id)
    if not ticket:
        await message.answer("Тикет не найден.", reply_markup=main_menu())
        return

    text = message.text.strip()
    db.add_ticket_reply(ticket_id, text, from_user="user")
    db.update_ticket_status(ticket_id, "open")  # переоткрываем тикет

    # Уведомить администраторов
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✍️ Открыть тикет", callback_data=f"admin:ticket:{ticket_id}")
    ]])
    notify = (
        f"🕊 <b>Новое сообщение в тикете #{ticket_id}</b>\n\n"
        f"👤  {ticket['user_name']}  (<code>{ticket['user_id']}</code>)\n\n"
        f"💬  {text}"
    )
    for admin_id in ADMIN_IDS:
        try:
            await message.bot.send_message(admin_id, notify, reply_markup=kb, parse_mode="HTML")
        except Exception as e:
            logger.error(f"User ticket reply notify: {e}")

    await message.answer(
        f"✅ Сообщение в тикет <b>#{ticket_id}</b> отправлено.",
        reply_markup=main_menu(),
        parse_mode="HTML"
    )


# ── Удаление тикета пользователем ────────────────────────────────────────────

@router.callback_query(F.data.startswith("support:delete_ticket:"))
async def user_delete_ticket(callback: CallbackQuery):
    ticket_id = int(callback.data.split(":")[-1])
    ticket = db.get_ticket(ticket_id)
    if not ticket or ticket["user_id"] != callback.from_user.id:
        await callback.answer("Тикет не найден.", show_alert=True)
        return
    db.delete_ticket(ticket_id)
    await callback.answer("Обращение удалено.", show_alert=True)
    tickets = db.get_user_tickets(callback.from_user.id)
    if not tickets:
        await callback.message.edit_text(
            "🕊 <b>Поддержка</b>\n\n"
            "Здесь вы можете задать вопрос мастеру или посмотреть свои обращения.",
            reply_markup=support_menu_keyboard(False),
            parse_mode="HTML"
        )
    else:
        open_count = sum(1 for t in tickets if t["status"] in ("open", "answered"))
        text = (
            f"📋 <b>Мои обращения</b>  —  {len(tickets)} всего"
            + (f", {open_count} активных" if open_count else "")
            + "\n\n🔴 открыт  🟡 отвечен  ✅ закрыт"
        )
        await callback.message.edit_text(
            text, reply_markup=user_tickets_keyboard(tickets), parse_mode="HTML"
        )
