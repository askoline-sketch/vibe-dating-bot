import logging
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy import select, delete as sql_delete

from src.database.db import async_session
from src.database.models import User, Photo
from src.keyboards.profile import (
    profile_actions_keyboard, edit_profile_keyboard,
    cancel_keyboard, delete_confirm_keyboard,
)
from src.keyboards.registration import (
    main_menu_inline_keyboard, main_menu_keyboard, looking_for_keyboard,
)
from src.keyboards.interests import interests_keyboard
from src.services.interests import get_user_interests, INTERESTS, format_interests

logger = logging.getLogger(__name__)
router = Router()

MAX_PHOTOS = 3


class EditProfile(StatesGroup):
    name = State()
    age = State()
    city = State()
    bio = State()
    looking_for = State()


async def get_user_by_tg(tg_id: int) -> User | None:
    async with async_session() as session:
        r = await session.execute(select(User).where(User.tg_id == tg_id))
        return r.scalar_one_or_none()


async def get_user_photos(user_id: int) -> list[Photo]:
    async with async_session() as session:
        r = await session.execute(
            select(Photo).where(Photo.user_id == user_id).order_by(Photo.position)
        )
        return list(r.scalars().all())


def _format_looking_for(value: str) -> str:
    return {"male": "Парней", "female": "Девушек", "any": "Не важно"}.get(value, value)


async def show_profile(message: Message, user: User, photos: list[Photo]):
    text = (
        f"👤 <b>Твоя анкета</b>\n\n"
        f"<b>Имя:</b> {user.name}\n"
        f"<b>Возраст:</b> {user.age}\n"
        f"<b>Пол:</b> {'Парень' if user.gender == 'male' else 'Девушка'}\n"
        f"<b>Ищу:</b> {_format_looking_for(user.looking_for)}\n"
        f"<b>Город:</b> {user.city}\n"
        f"<b>О себе:</b> {user.bio or '—'}\n"
        f"<b>Интересы:</b> {format_interests(user.interests)}\n\n"
        f"📸 Фото: <b>{len(photos)}/{MAX_PHOTOS}</b>"
    )
    await message.answer(text, reply_markup=profile_actions_keyboard(has_photos=len(photos) > 0))
    for photo in photos:
        await message.answer_photo(photo.file_id, caption=f"Фото #{photo.position + 1}")


@router.message(F.text == "👤 Моя анкета")
async def my_profile(message: Message, state: FSMContext = None, user_id: int = None):
    if state:
        await state.clear()
    user_id = user_id or message.from_user.id
    user = await get_user_by_tg(user_id)
    if not user:
        await message.answer("❌ Сначала /start.")
        return
    photos = await get_user_photos(user.id)
    await show_profile(message, user, photos)


@router.callback_query(F.data == "back_to_profile")
async def back_to_profile(callback: CallbackQuery, state: FSMContext = None):
    if state:
        await state.clear()
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        await callback.message.answer("❌ Не найдена.")
        return
    photos = await get_user_photos(user.id)
    await callback.message.edit_reply_markup(reply_markup=None)
    await show_profile(callback.message, user, photos)
    await callback.answer()


@router.callback_query(F.data == "upload_photo")
async def start_upload_photo(callback: CallbackQuery, state: FSMContext = None):
    if state:
        await state.clear()
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        await callback.answer("Не найдена", show_alert=True)
        return
    photos = await get_user_photos(user.id)
    if len(photos) >= MAX_PHOTOS:
        await callback.answer(f"Максимум {MAX_PHOTOS}", show_alert=True)
        return
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f"📸 Отправь фото (осталось мест: {MAX_PHOTOS - len(photos)})."
    )
    await callback.answer()


@router.message(F.photo)
async def handle_photo(message: Message, state: FSMContext = None):
    if state:
        cs = await state.get_state()
        if cs == 'SupportState:waiting':
            return
    user = await get_user_by_tg(message.from_user.id)
    if not user:
        await message.answer("❌ Сначала /start.")
        return
    photos = await get_user_photos(user.id)
    if len(photos) >= MAX_PHOTOS:
        await message.answer(f"❌ Уже {MAX_PHOTOS} фото.")
        return
    async with async_session() as session:
        session.add(Photo(
            user_id=user.id, file_id=message.photo[-1].file_id, position=len(photos),
        ))
        await session.commit()
    await message.answer(f"✅ Добавлено. Теперь {len(photos) + 1}/{MAX_PHOTOS}.")


@router.callback_query(F.data == "delete_photo_menu")
async def delete_photo_menu(callback: CallbackQuery):
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return
    photos = await get_user_photos(user.id)
    if not photos:
        await callback.answer("Нет фото", show_alert=True)
        return
    buttons = [
        [InlineKeyboardButton(
            text=f"Удалить Фото #{p.position + 1}",
            callback_data=f"del_photo_{p.id}",
        )] for p in photos
    ]
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")])
    await callback.message.edit_reply_markup(reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@router.callback_query(F.data.startswith("del_photo_"))
async def delete_photo(callback: CallbackQuery):
    pid = int(callback.data.split("_")[-1])
    async with async_session() as session:
        await session.execute(sql_delete(Photo).where(Photo.id == pid))
        await session.commit()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer("🗑 Фото удалено.")
    user = await get_user_by_tg(callback.from_user.id)
    photos = await get_user_photos(user.id)
    await show_profile(callback.message, user, photos)
    await callback.answer()


@router.callback_query(F.data == "edit_profile")
async def start_edit(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=edit_profile_keyboard())
    await callback.answer()


# ========== КОГО ИЩУ ==========

@router.callback_query(F.data == "edit_looking_for")
async def edit_looking_for(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer("Кого ищешь?", reply_markup=looking_for_keyboard())
    await state.set_state(EditProfile.looking_for)
    await callback.answer()


@router.message(EditProfile.looking_for, F.text.in_({"👨 Парней", "👩 Девушек", "👥 Не важно"}))
async def save_looking_for(message: Message, state: FSMContext):
    if "Парней" in message.text:
        v = "male"
    elif "Девушек" in message.text:
        v = "female"
    else:
        v = "any"
    await update_field(message, state, "looking_for", v)


@router.message(EditProfile.looking_for)
async def save_looking_for_invalid(message: Message):
    await message.answer("Выбери из вариантов:", reply_markup=looking_for_keyboard())


# ========== ИНТЕРЕСЫ ==========

@router.callback_query(F.data == "edit_interests")
async def edit_interests_start(callback: CallbackQuery, state: FSMContext):
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return
    current = get_user_interests(user.interests)
    await state.update_data(interests_selected=current)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f"🎯 Выбрано: <b>{len(current)}/5</b>\n"
        "Нажимай и жми «💾 Сохранить».",
        reply_markup=interests_keyboard(current),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("int_") & ~F.data.in_({"int_save"}))
async def toggle_interest(callback: CallbackQuery, state: FSMContext):
    key = callback.data[4:]
    if key not in INTERESTS:
        await callback.answer("Неизвестно")
        return
    data = await state.get_data()
    sel = data.get("interests_selected", [])
    if key in sel:
        sel.remove(key)
    else:
        if len(sel) >= 5:
            await callback.answer("Максимум 5", show_alert=True)
            return
        sel.append(key)
    await state.update_data(interests_selected=sel)
    await callback.message.edit_reply_markup(reply_markup=interests_keyboard(sel))
    await callback.answer()


@router.callback_query(F.data == "int_save")
async def save_interests(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    sel = data.get("interests_selected", [])
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return
    async with async_session() as session:
        u = (await session.execute(select(User).where(User.id == user.id))).scalar_one()
        u.interests = ",".join(sel) if sel else None
        await session.commit()
    await state.update_data(interests_selected=None)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(f"✅ Сохранено: {len(sel)}/5")

    # Проверка достижений
    from src.services.achievements import check_all
    async with async_session() as s:
        await check_all(callback.bot, user.id, s)

    user = await get_user_by_tg(callback.from_user.id)
    photos = await get_user_photos(user.id)
    await show_profile(callback.message, user, photos)
    await callback.answer()


# ========== ТЕКСТОВЫЕ ПОЛЯ ==========

@router.callback_query(
    F.data.startswith("edit_") & ~F.data.in_({"edit_looking_for", "edit_profile", "edit_interests"})
)
async def edit_field(callback: CallbackQuery, state: FSMContext):
    field = callback.data.split("_")[1]
    prompts = {
        "name": "✏️ Введи новое имя:",
        "age": "✏️ Введи новый возраст (18–99):",
        "city": "✏️ Введи новый город:",
        "bio": "✏️ Расскажи о себе заново:",
    }
    await state.update_data(edit_field=field)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(prompts[field], reply_markup=cancel_keyboard())
    state_map = {
        "name": EditProfile.name, "age": EditProfile.age,
        "city": EditProfile.city, "bio": EditProfile.bio,
    }
    await state.set_state(state_map[field])
    await callback.answer()


@router.message(EditProfile.name)
async def save_name(message: Message, state: FSMContext):
    n = message.text.strip()
    if len(n) < 2:
        await message.answer("Слишком короткое.")
        return
    await update_field(message, state, "name", n)


@router.message(EditProfile.age)
async def save_age(message: Message, state: FSMContext):
    if not message.text.isdigit() or not (18 <= int(message.text) <= 99):
        await message.answer("Число 18–99.")
        return
    await update_field(message, state, "age", int(message.text))


@router.message(EditProfile.city)
async def save_city(message: Message, state: FSMContext):
    c = message.text.strip()
    if len(c) < 2:
        await message.answer("Слишком короткое.")
        return
    await update_field(message, state, "city", c)


@router.message(EditProfile.bio)
async def save_bio(message: Message, state: FSMContext):
    from src.services.profanity import contains_profanity
    b = message.text.strip()[:300]
    if contains_profanity(b):
        await message.answer("⚠️ Без мата:", reply_markup=cancel_keyboard())
        return
    await update_field(message, state, "bio", b)


async def update_field(message: Message, state: FSMContext, field: str, value):
    user = await get_user_by_tg(message.from_user.id)
    if not user:
        await message.answer("❌ Не найдена.")
        await state.clear()
        return
    async with async_session() as session:
        u = (await session.execute(select(User).where(User.id == user.id))).scalar_one()
        setattr(u, field, value)
        await session.commit()
    await state.clear()
    await message.answer("✅ Обновлено!", reply_markup=main_menu_keyboard())
    user = await get_user_by_tg(message.from_user.id)
    photos = await get_user_photos(user.id)
    await show_profile(message, user, photos)


# ========== НАСТРОЙКИ ==========

@router.callback_query(F.data == "settings_menu")
async def settings_menu(callback: CallbackQuery):
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return
    notify_text = "🔔 Уведомления о лайках: ВКЛ" if user.notify_likes else "🔕 Уведомления о лайках: ВЫКЛ"
    theme_text = "🌞 Тема: Светлая" if user.theme == "light" else "🌙 Тема: Тёмная"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=notify_text, callback_data="toggle_likes")],
        [InlineKeyboardButton(text=theme_text, callback_data="toggle_theme")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")],
    ])
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer("⚙️ <b>Настройки</b>", reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data == "toggle_likes")
async def toggle_likes(callback: CallbackQuery):
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return
    async with async_session() as session:
        u = (await session.execute(select(User).where(User.id == user.id))).scalar_one()
        u.notify_likes = not u.notify_likes
        await session.commit()
    await settings_menu(callback)


@router.callback_query(F.data == "toggle_theme")
async def toggle_theme(callback: CallbackQuery):
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return
    async with async_session() as session:
        u = (await session.execute(select(User).where(User.id == user.id))).scalar_one()
        u.theme = "dark" if u.theme == "light" else "light"
        await session.commit()
    await settings_menu(callback)


# ========== ПОДЕЛИТЬСЯ ==========

@router.callback_query(F.data == "share_bot")
async def share_bot(callback: CallbackQuery):
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return
    bot_username = (await callback.bot.get_me()).username
    ref_link = f"https://t.me/{bot_username}?start=ref_{callback.from_user.id}"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="📤 Поделиться",
            url=f"https://t.me/share/url?url={ref_link}&text=Присоединяйся%20к%20Vibe%20%E2%80%94%20знакомства%20в%20Telegram%21",
        )],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_profile")],
    ])
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f"💌 <b>Открытка для друга</b>\n\n"
        f"Скопируй текст или нажми «Поделиться»:\n\n"
        f"<i>«Привет! Нашёл классный бот для знакомств в Telegram. "
        f"Реальные люди, удобный поиск и чат. Попробуй — вдруг найдёшь свою вторую половинку! "
        f"Ссылка: {ref_link}»</i>",
        reply_markup=kb,
    )
    await callback.answer()


# ========== ДОСТИЖЕНИЯ ==========

@router.callback_query(F.data == "show_achievements")
async def show_achievements(callback: CallbackQuery):
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return
    from src.services.achievements import get_user_achievements, ACHIEVEMENTS
    async with async_session() as session:
        items = await get_user_achievements(session, user.id)

    if not items:
        text = (
            "🏆 <b>Достижения</b>\n\n"
            "Пока пусто. Вот что можно получить:\n\n"
        )
        for icon, title, desc in ACHIEVEMENTS.values():
            text += f"{icon} <b>{title}</b> — {desc}\n"
    else:
        text = f"🏆 <b>Твои достижения ({len(items)}):</b>\n\n"
        for it in items:
            text += f"{it['icon']} <b>{it['title']}</b> — {it['date']}\n"

    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(text, reply_markup=profile_actions_keyboard())
    await callback.answer()


# ========== УДАЛЕНИЕ АНКЕТЫ ==========

@router.callback_query(F.data == "delete_profile")
async def ask_delete(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=delete_confirm_keyboard())
    await callback.answer()


@router.callback_query(F.data == "confirm_delete_profile")
async def confirm_delete(callback: CallbackQuery):
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        await callback.answer("Не найдена", show_alert=True)
        return
    async with async_session() as session:
        await session.execute(sql_delete(Photo).where(Photo.user_id == user.id))
        await session.execute(sql_delete(User).where(User.id == user.id))
        await session.commit()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        "🗑 Анкета удалена. Напиши /start для новой.",
        reply_markup=main_menu_keyboard(),
    )
    await callback.answer("Удалено")