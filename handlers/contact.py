from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import database as db
from config import MASTER_USERNAME

router = Router()


@router.callback_query(F.data == "menu:contact")
async def show_contact(callback: CallbackQuery):
    about = db.get_setting("about_text")
    phone = db.get_setting("contact_phone")
    instagram = db.get_setting("contact_instagram")
    tg = db.get_setting("contact_telegram") or MASTER_USERNAME

    text = f"🤍 <b>О мастере</b>\n\n{about}"

    masters = db.get_active_masters()
    if masters:
        text += "\n\n👩 <b>Наши мастера:</b>"
        for m in masters:
            text += f"\n• <b>{m['name']}</b>"
            if m.get("specialty"):
                text += f"  —  {m['specialty']}"

    if phone:
        text += f"\n\n📱 Телефон: <b>{phone}</b>"
    if instagram:
        text += f"\n📸 Instagram: <b>{instagram}</b>"
    if tg:
        text += f"\n💬 Telegram: <b>{tg}</b>"

    buttons = []
    if tg:
        username = tg.lstrip("@")
        buttons.append([InlineKeyboardButton(
            text="💬  Написать мастеру",
            url=f"https://t.me/{username}"
        )])
    buttons.append([InlineKeyboardButton(text="← Главное меню", callback_data="menu:main")])

    await callback.message.edit_text(
        text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), parse_mode="HTML"
    )
