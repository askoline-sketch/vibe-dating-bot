import logging
from datetime import datetime, timedelta

from aiogram import Router, F
from aiogram.filters import CommandStart, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove
from sqlalchemy import select

from src.database.db import async_session
from src.database.models import User, Subscription
from src.keyboards.registration import (
    gender_keyboard,
    looking_for_keyboard,
    skip_keyboard,
    confirm_keyboard,
    main_menu_inline_keyboard,
    main_menu_keyboard,
)

logger = logging.getLogger(__name__)
router = Router()


class Registration(StatesGroup):
    name = State()
    age = State()
    gender = State()
    looking_for = State()
    city = State()
    bio = State()
    confirm = State()


# ========== ОБРАБОТКА /start ==========

@router.message(CommandStart(deep_link=True))
async def cmd_start_deeplink(message: Message, command: CommandObject, state: FSMContext):
    """Обработка /start с параметром. Поддерживает ref_USER_TG_ID и обычные источники."""
    ref = command.args or "direct"
    referred_by = None

    if ref.startswith("ref_"):
        try:
            referred_by = int(ref[4:])
            if referred_by == message.from_user.id:
                referred_by = None
                referral_source = "direct"
            else:
                referral_source = "referral"
        except ValueError:
            referred_by = None
            referral_source = ref[:100]
    else:
        referral_source = ref[:100]

    await _handle_start(message, state, referral_source, referred_by)


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    """Обработка обычного /start без параметра."""
    await _handle_start(message, state, "direct", None)


async def _handle_start(message: Message, state: FSMContext, referral_source: str, referred_by: int | None):
    await state.clear()

    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.tg_id == message.from_user.id)
        )
        user = result.scalar_one_or_none()

    # Существующий пользователь — приветствие + меню
    if user:
        await message.answer(
            f"С возвращением, <b>{user.name}</b>! 💜",
            reply_markup=main_menu_keyboard(),
        )
        await message.answer(
            "Твоя анкета на месте. Что будем делать?",
            reply_markup=main_menu_inline_keyboard(),
        )
        return

    # Новый пользователь — онбординг
    first_name = message.from_user.first_name or "друг"
    await message.answer(
        f"👋 <b>Привет, {first_name}!</b>\n\n"
        f"Добро пожаловать в <b>Vibe</b> — место, где знакомства "
        f"происходят прямо в Telegram.\n\n"
        f"💜 <b>Что умеет бот:</b>\n"
        f"• 🔍 Ищет людей по возрасту, полу и городу\n"
        f"• 📸 Показывает лучшие фото из профиля\n"
        f"• ❤️ Открывает чат при взаимной симпатии\n"
        f"• 🎯 Показывает совместимость по интересам\n\n"
        f"📋 Регистрация займёт <b>1 минуту</b>.\n"
        f"Как тебя зовут?",
        reply_markup=ReplyKeyboardRemove(),
    )
    await state.set_state(Registration.name)
    await state.update_data(
        referral_source=referral_source,
        referred_by=referred_by,
    )

    logger.info(
        f"🆕 Новый пользователь {message.from_user.id} (@{message.from_user.username}) "
        f"из источника: {referral_source}, реферер: {referred_by}"
    )


# ========== ШАГИ РЕГИСТРАЦИИ ==========

@router.message(Registration.name)
async def reg_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2 or len(name) > 30:
        await message.answer("Имя должно быть от 2 до 30 символов. Попробуй ещё раз:")
        return

    await state.update_data(name=name)
    await message.answer(
        f"Приятно познакомиться, <b>{name}</b>!\n\n"
        "Сколько тебе лет? (от 18 до 99)"
    )
    await state.set_state(Registration.age)


@router.message(Registration.age)
async def reg_age(message: Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Введи возраст числом, например: 25")
        return

    age = int(message.text)
    if age < 18 or age > 99:
        await message.answer("Возраст должен быть от 18 до 99. Попробуй ещё раз:")
        return

    await state.update_data(age=age)
    await message.answer(
        "Твой пол?",
        reply_markup=gender_keyboard(),
    )
    await state.set_state(Registration.gender)


@router.message(Registration.gender, F.text.in_({"👨 Парень", "👩 Девушка"}))
async def reg_gender(message: Message, state: FSMContext):
    gender = "male" if "Парень" in message.text else "female"
    await state.update_data(gender=gender)

    await message.answer(
        "Кого ищешь?",
        reply_markup=looking_for_keyboard(),
    )
    await state.set_state(Registration.looking_for)


@router.message(Registration.gender)
async def reg_gender_invalid(message: Message):
    await message.answer(
        "Пожалуйста, выбери один из вариантов ниже:",
        reply_markup=gender_keyboard(),
    )


@router.message(Registration.looking_for, F.text.in_({"👨 Парней", "👩 Девушек", "👥 Не важно"}))
async def reg_looking_for(message: Message, state: FSMContext):
    if "Парней" in message.text:
        looking = "male"
    elif "Девушек" in message.text:
        looking = "female"
    else:
        looking = "any"

    await state.update_data(looking_for=looking)
    await message.answer("Из какого ты города?")
    await state.set_state(Registration.city)


@router.message(Registration.looking_for)
async def reg_looking_for_invalid(message: Message):
    await message.answer(
        "Пожалуйста, выбери один из вариантов ниже:",
        reply_markup=looking_for_keyboard(),
    )


@router.message(Registration.city)
async def reg_city(message: Message, state: FSMContext):
    city = message.text.strip()
    if len(city) < 2:
        await message.answer("Название города слишком короткое. Попробуй ещё раз:")
        return

    await state.update_data(city=city)
    await message.answer(
        "Расскажи о себе в 1–2 предложениях (или нажми «Пропустить»).\n\n"
        "💡 Совет: упомяни интересы — это повышает шанс на матч.",
        reply_markup=skip_keyboard(),
    )
    await state.set_state(Registration.bio)


@router.message(Registration.bio)
async def reg_bio(message: Message, state: FSMContext):
    from src.services.profanity import contains_profanity

    bio = "" if "Пропустить" in message.text else message.text.strip()[:300]

    if bio and contains_profanity(bio):
        await message.answer(
            "⚠️ В описании обнаружена нецензурная лексика.\n"
            "Пожалуйста, переформулируй (без мата):"
        )
        return

    await state.update_data(bio=bio)

    data = await state.get_data()
    text = (
        "📋 <b>Проверь свою анкету:</b>\n\n"
        f"<b>Имя:</b> {data['name']}\n"
        f"<b>Возраст:</b> {data['age']}\n"
        f"<b>Пол:</b> {'Парень' if data['gender'] == 'male' else 'Девушка'}\n"
        f"<b>Ищу:</b> {'Парней' if data['looking_for'] == 'male' else 'Девушек' if data['looking_for'] == 'female' else 'Не важно'}\n"
        f"<b>Город:</b> {data['city']}\n"
        f"<b>О себе:</b> {data['bio'] or '—'}\n\n"
        "Всё верно?"
    )
    await message.answer(text, reply_markup=confirm_keyboard())
    await state.set_state(Registration.confirm)


# ========== ПОДТВЕРЖДЕНИЕ ==========

@router.callback_query(F.data == "restart_profile")
async def restart_profile(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        "Хорошо, начнём заново. Как тебя зовут?",
        reply_markup=ReplyKeyboardRemove(),
    )
    await state.set_state(Registration.name)
    await callback.answer()


@router.callback_query(F.data == "confirm_profile")
async def confirm_profile(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    referred_by = data.get("referred_by")

    async with async_session() as session:
        user = User(
            tg_id=callback.from_user.id,
            username=callback.from_user.username,
            name=data['name'],
            age=data['age'],
            gender=data['gender'],
            looking_for=data['looking_for'],
            city=data['city'],
            bio=data.get('bio', ''),
            referral_source=data.get('referral_source', 'direct'),
            referred_by=referred_by,
        )
        session.add(user)
        await session.commit()
        new_user_id = user.id

        # Проверка достижений (регистрация)
        from src.services.achievements import check_all
        async with async_session() as s:
            u = (await s.execute(select(User).where(User.tg_id == callback.from_user.id))).scalar_one_or_none()
            if u:
                await check_all(callback.bot, u.id, s)

        # Начисление бонусов рефереру
        if referred_by:
            referrer_result = await session.execute(
                select(User).where(User.tg_id == referred_by)
            )
            referrer = referrer_result.scalar_one_or_none()

            if referrer:
                referrer.bonus_superlikes = (referrer.bonus_superlikes or 0) + 5

                new_sub = Subscription(
                    user_id=new_user_id,
                    plan="referral_bonus",
                    expires_at=datetime.utcnow() + timedelta(days=3),
                )
                session.add(new_sub)
                await session.commit()

                try:
                    await callback.bot.send_message(
                        referrer.tg_id,
                        f"🎉 <b>По твоей ссылке пришёл новый пользователь!</b>\n\n"
                        f"Тебе начислено <b>+5 суперлайков</b> 💎",
                    )
                except Exception:
                    pass

    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        "✅ <b>Анкета создана!</b>\n\n"
        "Теперь ты можешь искать людей, лайкать их и общаться. Удачи! 🍀\n\n"
        "💡 <b>Совет:</b> загрузи 1–3 фото — анкеты с фото смотрят в 5 раз чаще.",
        reply_markup=main_menu_keyboard(),
    )
    await callback.message.answer(
        "🏠 <b>Главное меню:</b>",
        reply_markup=main_menu_inline_keyboard(),
    )
    await state.clear()
    await callback.answer("Анкета сохранена!")