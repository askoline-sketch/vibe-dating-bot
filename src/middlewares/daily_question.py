from datetime import date

from aiogram import BaseMiddleware
from aiogram.types import Message
from sqlalchemy import select

from src.database.db import async_session
from src.database.models import User
from src.services.daily_questions import get_random_question


class DailyQuestionMiddleware(BaseMiddleware):
    """
    Раз в день задаёт вопрос при первом сообщении.
    Если вопрос уже задан и ответа нет — сохраняет ответ.
    """

    async def __call__(self, handler, event, data):
        if not isinstance(event, Message):
            return await handler(event, data)

        user = getattr(event, "from_user", None)
        if not user:
            return await handler(event, data)

        # Не мешаем, если пользователь в FSM (регистрация, чат, редактирование)
        raw_state = data.get("raw_state")
        if raw_state:
            return await handler(event, data)

        # Игнорируем команды и кнопки меню
        if event.text and (event.text.startswith("/") or event.text in {
            "🔍 Искать", "👤 Моя анкета", "❤️ Мои матчи", "💜 Мои лайки",
            "👀 Мои просмотры", "📊 Статистика", "💎 Подписка", "🆘 Техподдержка",
        }):
            return await handler(event, data)

        today = date.today()

        async with async_session() as session:
            result = await session.execute(
                select(User).where(User.tg_id == user.id)
            )
            db_user = result.scalar_one_or_none()

            if not db_user or db_user.is_banned:
                return await handler(event, data)

            # Ответ на уже заданный вопрос
            if db_user.daily_question_date == today and db_user.daily_question_answer is None:
                if event.text:
                    db_user.daily_question_answer = event.text[:500]
                    await session.commit()
                    try:
                        await event.answer(
                            "💜 <b>Спасибо за ответ!</b>\n\n"
                            "Твой ответ сохранён в анкете — так тебя увидят с новой стороны."
                        )
                    except Exception:
                        pass
                return await handler(event, data)

            # Ещё не задавали вопрос сегодня
            if db_user.daily_question_date != today:
                db_user.daily_question_date = today
                db_user.daily_question_answer = None
                await session.commit()

                question = get_random_question()
                try:
                    await event.answer(
                        f"❓ <b>Вопрос дня</b>\n\n"
                        f"{question}\n\n"
                        f"Ответь текстом — твой ответ сохранится в анкете.",
                    )
                except Exception:
                    pass

        return await handler(event, data)