import logging
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import database as db
from config import ADMIN_IDS
from keyboards import (
    reviews_menu_keyboard, reviews_nav_keyboard, review_rating_keyboard,
    main_menu, cancel_fsm_keyboard,
)
from states import ReviewStates

logger = logging.getLogger(__name__)
router = Router()

STARS = {0: "", 1: "⭐", 2: "⭐⭐", 3: "⭐⭐⭐", 4: "⭐⭐⭐⭐", 5: "⭐⭐⭐⭐⭐"}


@router.callback_query(F.data == "menu:reviews")
async def show_reviews_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    has_booking = db.user_has_booking(callback.from_user.id)
    reviews = db.get_visible_reviews()
    count = len(reviews)
    text = f"⭐ <b>Отзывы</b>  —  {count} отзывов\n\nЗдесь клиенты делятся впечатлениями."
    await callback.message.edit_text(
        text,
        reply_markup=reviews_menu_keyboard(has_booking),
        parse_mode="HTML"
    )


@router.callback_query(F.data == "review:write")
async def start_review(callback: CallbackQuery, state: FSMContext):
    if db.is_blacklisted(callback.from_user.id):
        await callback.answer("Оставить отзыв недоступно.", show_alert=True)
        return
    if not db.user_has_booking(callback.from_user.id):
        await callback.answer("Оставить отзыв могут только клиенты, которые были на записи.", show_alert=True)
        return
    await state.set_state(ReviewStates.writing_text)
    await callback.message.edit_text(
        "✍️ <b>Ваш отзыв</b>\n\nНапишите ваше впечатление — это видят все посетители:",
        reply_markup=cancel_fsm_keyboard("menu:reviews"),
        parse_mode="HTML"
    )


@router.message(ReviewStates.writing_text, F.text, ~F.text.startswith("/"))
async def on_review_text(message: Message, state: FSMContext):
    text = message.text.strip()
    if len(text) < 10:
        await message.answer(
            "Пожалуйста, напишите чуть подробнее (минимум 10 символов).",
            reply_markup=cancel_fsm_keyboard("menu:reviews"),
        )
        return
    await state.update_data(review_text=text)
    await state.set_state(ReviewStates.choosing_rating)
    await message.answer(
        "Оцените работу мастера (или пропустите):",
        reply_markup=review_rating_keyboard()
    )


@router.callback_query(ReviewStates.choosing_rating, F.data.startswith("review:rate:"))
async def on_review_rating(callback: CallbackQuery, state: FSMContext):
    rating = int(callback.data.split(":")[-1])
    data = await state.get_data()
    await state.clear()

    user = callback.from_user
    user_name = user.full_name or user.username or str(user.id)
    db.add_review(
        user_id=user.id,
        user_name=user_name,
        text=data["review_text"],
        rating=rating if rating > 0 else None,
    )

    stars_str = STARS.get(rating, "")
    await callback.message.edit_text(
        f"🌸 <b>Спасибо за отзыв!</b>\n\n"
        f"{(stars_str + chr(10)) if stars_str else ''}"
        f"{data['review_text']}\n\n"
        "Отзыв опубликован и виден всем.",
        reply_markup=main_menu(),
        parse_mode="HTML"
    )

    # Уведомить администраторов о новом отзыве
    notify = (
        f"⭐ <b>Новый отзыв</b>\n\n"
        f"👤 {user_name}"
        + (f"\n{stars_str}" if stars_str else "")
        + f"\n\n{data['review_text'][:300]}"
    )
    for admin_id in ADMIN_IDS:
        try:
            await callback.bot.send_message(admin_id, notify, parse_mode="HTML")
        except Exception as e:
            logger.warning(f"Review notify admin {admin_id}: {e}")


@router.callback_query(F.data.startswith("review:read:"))
async def read_reviews(callback: CallbackQuery):
    reviews = db.get_visible_reviews()
    if not reviews:
        await callback.answer("Отзывов пока нет.", show_alert=True)
        return
    idx = int(callback.data.split(":")[-1])
    idx = max(0, min(idx, len(reviews) - 1))
    r = reviews[idx]
    stars_str = STARS.get(r.get("rating") or 0, "")
    date_str = r["created_at"][:10]
    header = f"<b>{r['user_name']}</b>  ·  {date_str}"
    if stars_str:
        header = f"{stars_str}  {header}"
    text = (
        f"⭐ <b>Отзыв {idx + 1} из {len(reviews)}</b>\n\n"
        f"{header}\n\n"
        f"{r['text']}"
    )
    await callback.message.edit_text(
        text,
        reply_markup=reviews_nav_keyboard(idx, len(reviews)),
        parse_mode="HTML"
    )


@router.callback_query(F.data == "review:noop")
async def noop(callback: CallbackQuery):
    await callback.answer()
