from aiogram import Router, F
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from src.database.db import async_session
from src.database.models import User
from src.keyboards.registration import main_menu_inline_keyboard

router = Router()


async def _send_invite(bot, chat_id: int, tg_id: int):
    async with async_session() as session:
        result = await session.execute(select(User).where(User.tg_id == tg_id))
        user = result.scalar_one_or_none()

    if not user:
        await bot.send_message(chat_id, "❌ Сначала зарегистрируйся через /start.")
        return

    bot_username = (await bot.get_me()).username
    ref_link = f"https://t.me/{bot_username}?start=ref_{tg_id}"

    await bot.send_message(
        chat_id,
        f"🎁 <b>Пригласи друга в Vibe!</b>\n\n"
        f"Твоя ссылка:\n<code>{ref_link}</code>\n\n"
        f"<b>За каждого друга:</b>\n"
        f"• Тебе: <b>+5 суперлайков</b> 💎\n"
        f"• Другу: <b>3 дня Premium</b> бесплатно ⭐\n\n"
        f"У тебя сейчас бонусных суперлайков: <b>{user.bonus_superlikes or 0}</b>",
        reply_markup=main_menu_inline_keyboard(),
    )


@router.message(F.text == "🎁 Пригласить друга")
async def invite_from_button(message: Message):
    await _send_invite(message.bot, message.chat.id, message.from_user.id)


@router.callback_query(F.data == "invite_friend")
async def invite_from_callback(callback: CallbackQuery):
    await callback.message.edit_reply_markup(reply_markup=None)
    await _send_invite(callback.bot, callback.message.chat.id, callback.from_user.id)
    await callback.answer()