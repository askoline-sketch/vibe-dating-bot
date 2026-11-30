from aiogram import Router, F
from aiogram.types import CallbackQuery

from src.database.db import async_session
from src.database.models import User
from src.keyboards.registration import main_menu_inline_keyboard
from sqlalchemy import select

router = Router()


@router.callback_query(F.data == "invite_friend")
async def invite_friend(callback: CallbackQuery):
    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.tg_id == callback.from_user.id)
        )
        user = result.scalar_one_or_none()

    if not user:
        await callback.answer("Сначала зарегистрируйся", show_alert=True)
        return

    bot_username = (await callback.bot.get_me()).username
    ref_link = f"https://t.me/{bot_username}?start=ref_{callback.from_user.id}"

    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f"🎁 <b>Пригласи друга в Vibe!</b>\n\n"
        f"Твоя ссылка:\n<code>{ref_link}</code>\n\n"
        f"<b>За каждого друга:</b>\n"
        f"• Тебе: <b>+5 суперлайков</b> 💎\n"
        f"• Другу: <b>3 дня Premium</b> бесплатно ⭐\n\n"
        f"У тебя сейчас бонусных суперлайков: <b>{user.bonus_superlikes or 0}</b>",
        reply_markup=main_menu_inline_keyboard(),
    )
    await callback.answer()