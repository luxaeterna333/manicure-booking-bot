from aiogram import Router, F
from aiogram.types import CallbackQuery, InputMediaPhoto

import database as db
from keyboards import portfolio_categories_keyboard, portfolio_nav_keyboard

router = Router()


async def _send_categories(callback: CallbackQuery):
    text = "◆  <b>Портфолио</b>\n\nВыберите категорию:"
    kb = portfolio_categories_keyboard()
    # photo messages don't support edit_text — delete and send fresh
    if callback.message.photo:
        await callback.message.delete()
        await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")
    else:
        try:
            await callback.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
        except Exception:
            await callback.message.answer(text, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "menu:portfolio")
async def show_categories(callback: CallbackQuery):
    await _send_categories(callback)


@router.callback_query(F.data.startswith("port:cat:"))
async def show_category(callback: CallbackQuery):
    category = callback.data.split(":", 2)[2]
    photos = db.get_portfolio_photos(category)

    if not photos:
        await callback.answer("В этой категории пока нет фото.", show_alert=True)
        return

    emoji = next((e for n, e in db.PORTFOLIO_CATEGORIES if n == category), "◆")
    photo = photos[0]
    caption = photo.get("caption") or f"{emoji}  {category}"

    await callback.message.delete()
    await callback.message.answer_photo(
        photo=photo["file_id"],
        caption=f"<b>{caption}</b>\n\n<i>1 / {len(photos)}</i>",
        reply_markup=portfolio_nav_keyboard(category, 0, len(photos)),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("port:nav:"))
async def navigate_portfolio(callback: CallbackQuery):
    parts = callback.data.split(":")
    category = parts[2]
    index = int(parts[3])
    photos = db.get_portfolio_photos(category)

    if not photos or index < 0 or index >= len(photos):
        await callback.answer()
        return

    emoji = next((e for n, e in db.PORTFOLIO_CATEGORIES if n == category), "◆")
    photo = photos[index]
    caption = photo.get("caption") or f"{emoji}  {category}"

    try:
        await callback.message.edit_media(
            media=InputMediaPhoto(
                media=photo["file_id"],
                caption=f"<b>{caption}</b>\n\n<i>{index + 1} / {len(photos)}</i>",
                parse_mode="HTML"
            ),
            reply_markup=portfolio_nav_keyboard(category, index, len(photos))
        )
    except Exception:
        await callback.answer()


@router.callback_query(F.data == "port:noop")
async def portfolio_noop(callback: CallbackQuery):
    await callback.answer()
