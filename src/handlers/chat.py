import logging
from datetime import datetime

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from sqlalchemy import select

from src.database.db import async_session
from src.database.models import User, Match, Message as Msg, Reaction
from src.keyboards.chat import (
    in_chat_keyboard, partner_message_keyboard,
    quick_replies_keyboard, message_actions_keyboard,
    edit_cancel_keyboard, QUICK_REPLIES,
)
from src.keyboards.registration import main_menu_inline_keyboard

logger = logging.getLogger(__name__)
router = Router()


class ChatState(StatesGroup):
    in_chat = State()
    editing = State()


MENU_BUTTONS = {
    "🔍 Искать", "👤 Моя анкета", "❤️ Мои матчи", "💜 Мои лайки",
    "👀 Мои просмотры", "📊 Статистика", "🎁 Пригласить друга",
    "💎 Подписка", "🆘 Техподдержка",
}


def format_last_seen(dt) -> str:
    if not dt:
        return "давно"
    delta = datetime.utcnow() - dt
    seconds = delta.total_seconds()
    if seconds < 60:
        return "только что был(а) в сети"
    if seconds < 3600:
        return f"был(а) {int(seconds // 60)} мин назад"
    if seconds < 86400:
        return f"был(а) {int(seconds // 3600)} ч назад"
    days = int(seconds // 86400)
    if days == 1:
        return "был(а) вчера"
    if days < 7:
        return f"был(а) {days} дн назад"
    return "давно не заходил(а)"


async def get_user_by_tg(tg_id: int) -> User | None:
    async with async_session() as session:
        r = await session.execute(select(User).where(User.tg_id == tg_id))
        return r.scalar_one_or_none()


async def get_match_by_id(match_id: int) -> Match | None:
    async with async_session() as session:
        r = await session.execute(select(Match).where(Match.id == match_id))
        return r.scalar_one_or_none()


async def get_partner(match: Match, my_user_id: int) -> User | None:
    pid = match.user2_id if match.user1_id == my_user_id else match.user1_id
    async with async_session() as session:
        r = await session.execute(select(User).where(User.id == pid))
        return r.scalar_one_or_none()


async def _deliver_text(bot, user: User, partner_tg_id: int, match_id: int,
                       text: str, user_message_id: int | None = None,
                       is_premium: bool = False):
    remaining = 0
    if not is_premium:
        from src.services.limits import check_and_increment
        allowed, remaining = await check_and_increment(user.id, "messages", 50)
        if not allowed:
            return False, None, 0, "limit"

    async with async_session() as session:
        msg = Msg(
            match_id=match_id, from_user_id=user.id,
            text=text[:1000], user_message_id=user_message_id,
        )
        session.add(msg)
        await session.commit()
        msg_id = msg.id

    try:
        sent = await bot.send_message(
            chat_id=partner_tg_id,
            text=f"💬 <b>{user.name}:</b>\n{text}",
            reply_markup=partner_message_keyboard(msg_id, user.tg_id),
        )
        async with async_session() as session:
            m = (await session.execute(select(Msg).where(Msg.id == msg_id))).scalar_one()
            m.partner_message_id = sent.message_id
            await session.commit()
    except Exception as e:
        logger.error(f"Ошибка отправки: {e}")
        return False, msg_id, 0, "network"

    return True, msg_id, remaining, None


@router.callback_query(F.data.startswith("open_match_"))
async def open_match(callback: CallbackQuery, state: FSMContext):
    match_id = int(callback.data.split("_")[-1])
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        await callback.answer("Пользователь не найден", show_alert=True)
        return
    match = await get_match_by_id(match_id)
    if not match:
        await callback.answer("Матч не найден", show_alert=True)
        return
    if user.id not in (match.user1_id, match.user2_id):
        await callback.answer("Это не ваш матч", show_alert=True)
        return
    partner = await get_partner(match, user.id)
    if not partner:
        await callback.answer("Собеседник не найден", show_alert=True)
        return

    await state.update_data(match_id=match_id, partner_tg_id=partner.tg_id)
    await state.set_state(ChatState.in_chat)

    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        f"💬 <b>Чат с {partner.name}</b>\n"
        f"👤 {format_last_seen(partner.last_seen)}\n\n"
        f"Отправь сообщение — я перешлю его собеседнику.\n"
        f"Есть кнопка «⚡ Быстрые ответы».",
        reply_markup=in_chat_keyboard(partner_id=partner.tg_id),
    )
    await callback.answer()


@router.callback_query(F.data == "leave_chat")
async def leave_chat(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        "Ты вышел из чата.",
        reply_markup=main_menu_inline_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data == "back_to_chat")
async def back_to_chat(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    partner_tg_id = data.get("partner_tg_id")
    if not partner_tg_id:
        await callback.answer("Чат потерян, зайди заново", show_alert=True)
        return
    await callback.message.edit_reply_markup(
        reply_markup=in_chat_keyboard(partner_id=partner_tg_id)
    )
    await callback.answer()


@router.callback_query(F.data == "quick_replies")
async def show_quick_replies(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_reply_markup(reply_markup=quick_replies_keyboard())
    await callback.answer()


@router.callback_query(F.data.startswith("qr_"))
async def send_quick_reply(callback: CallbackQuery, state: FSMContext, is_premium: bool = False):
    try:
        idx = int(callback.data.split("_")[1])
    except (ValueError, IndexError):
        await callback.answer("Неизвестная фраза", show_alert=True)
        return
    if idx < 0 or idx >= len(QUICK_REPLIES):
        await callback.answer("Фраза не найдена", show_alert=True)
        return
    text = QUICK_REPLIES[idx]

    data = await state.get_data()
    partner_tg_id = data.get("partner_tg_id")
    match_id = data.get("match_id")
    if not partner_tg_id or not match_id:
        await callback.answer("Чат потерян, зайди заново", show_alert=True)
        return

    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        await callback.answer("Ошибка", show_alert=True)
        return

    success, msg_id, remaining, error = await _deliver_text(
        callback.bot, user, partner_tg_id, match_id, text,
        user_message_id=callback.message.message_id,
        is_premium=is_premium,
    )

    if not success:
        await callback.message.edit_reply_markup(reply_markup=None)
        if error == "limit":
            from src.keyboards.subscription import premium_locked_keyboard
            await callback.message.answer(
                "❌ Лимит <b>50 сообщений в день</b> исчерпан.\n\n"
                "Оформи Premium для безлимитного общения!",
                reply_markup=premium_locked_keyboard(),
            )
        else:
            await callback.message.answer("⚠️ Не удалось доставить.")
        await callback.answer()
        return

    await callback.message.edit_reply_markup(
        reply_markup=in_chat_keyboard(partner_id=partner_tg_id)
    )
    reply_text = f"✅ Отправлено: {text}"
    if not is_premium:
        reply_text += f" (осталось: {remaining})"
    await callback.message.answer(reply_text)
    await callback.answer()


@router.message(ChatState.in_chat, F.text, ~F.text.in_(MENU_BUTTONS))
async def relay_message(message: Message, state: FSMContext, is_premium: bool = False):
    data = await state.get_data()
    partner_tg_id = data.get("partner_tg_id")
    match_id = data.get("match_id")
    if not partner_tg_id or not match_id:
        await message.answer("❌ Ошибка: чат не найден.")
        await state.clear()
        return
    user = await get_user_by_tg(message.from_user.id)
    if not user:
        await message.answer("❌ Ошибка.")
        await state.clear()
        return

    success, msg_id, remaining, error = await _deliver_text(
        message.bot, user, partner_tg_id, match_id, message.text,
        user_message_id=message.message_id, is_premium=is_premium,
    )
    if not success:
        if error == "limit":
            from src.keyboards.subscription import premium_locked_keyboard
            await message.answer(
                "❌ Лимит <b>50 сообщений в день</b> исчерпан.\n\n"
                "Оформи Premium для безлимитного общения!",
                reply_markup=premium_locked_keyboard(),
            )
        else:
            await message.answer("⚠️ Не удалось доставить.")
        return

    text = f"✅ Отправлено (осталось: {remaining})" if not is_premium else "✅ Отправлено"
    await message.answer(text, reply_markup=message_actions_keyboard(msg_id))


async def _relay_media(message: Message, state: FSMContext, media_type: str, file_id: str, caption: str = ""):
    data = await state.get_data()
    partner_tg_id = data.get("partner_tg_id")
    match_id = data.get("match_id")
    if not partner_tg_id or not match_id:
        await message.answer("❌ Ошибка: чат не найден.")
        return
    user = await get_user_by_tg(message.from_user.id)
    if not user:
        return

    async with async_session() as session:
        msg = Msg(
            match_id=match_id, from_user_id=user.id,
            text=caption or f"[{media_type}]",
            media_type=media_type, media_file_id=file_id,
            user_message_id=message.message_id,
        )
        session.add(msg)
        await session.commit()
        msg_id = msg.id

    try:
        kb = partner_message_keyboard(msg_id, user.tg_id)
        if media_type == "photo":
            sent = await message.bot.send_photo(
                partner_tg_id, file_id,
                caption=f"💬 <b>{user.name}:</b> {caption}".strip(),
                reply_markup=kb,
            )
        elif media_type == "voice":
            sent = await message.bot.send_voice(
                partner_tg_id, file_id,
                caption=f"💬 <b>{user.name}</b> отправил(а) голосовое",
                reply_markup=kb,
            )
        elif media_type == "video_note":
            sent = await message.bot.send_video_note(
                partner_tg_id, file_id, reply_markup=kb,
            )
        else:
            return

        async with async_session() as session:
            m = (await session.execute(select(Msg).where(Msg.id == msg_id))).scalar_one()
            m.partner_message_id = sent.message_id
            await session.commit()
    except Exception as e:
        logger.error(f"Ошибка пересылки медиа: {e}")
        await message.answer("⚠️ Не удалось доставить.")
        return

    await message.answer("✅ Отправлено", reply_markup=message_actions_keyboard(msg_id))


@router.message(ChatState.in_chat, F.photo)
async def relay_photo(message: Message, state: FSMContext):
    await _relay_media(message, state, "photo", message.photo[-1].file_id, message.caption or "")


@router.message(ChatState.in_chat, F.voice)
async def relay_voice(message: Message, state: FSMContext):
    await _relay_media(message, state, "voice", message.voice.file_id)


@router.message(ChatState.in_chat, F.video_note)
async def relay_video_note(message: Message, state: FSMContext):
    await _relay_media(message, state, "video_note", message.video_note.file_id)


# ========== РЕАКЦИИ ==========

@router.callback_query(F.data.startswith("rx_"))
async def add_reaction(callback: CallbackQuery, state: FSMContext):
    parts = callback.data.split("_")
    if len(parts) < 3:
        return
    key = parts[1]
    message_id = int(parts[2])
    emojis = {"love": "❤️", "lol": "😂", "ok": "👍"}
    emoji = emojis.get(key)
    if not emoji:
        return

    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return

    async with async_session() as session:
        msg = (await session.execute(select(Msg).where(Msg.id == message_id))).scalar_one_or_none()
        if not msg:
            await callback.answer("Сообщение не найдено", show_alert=True)
            return
        author_id = msg.from_user_id
        if author_id == user.id:
            await callback.answer("Нельзя реагировать на своё", show_alert=True)
            return

        existing = (await session.execute(
            select(Reaction).where(
                Reaction.message_id == message_id,
                Reaction.from_user_id == user.id,
            )
        )).scalar_one_or_none()
        if existing:
            if existing.emoji == emoji:
                await callback.answer("Такая реакция уже стоит")
                return
            existing.emoji = emoji
        else:
            session.add(Reaction(
                message_id=message_id, from_user_id=user.id, emoji=emoji,
            ))
        await session.commit()

        author = (await session.execute(
            select(User).where(User.id == author_id)
        )).scalar_one_or_none()

    await callback.answer(f"Реакция {emoji} добавлена")

    if author:
        try:
            await callback.bot.send_message(
                author.tg_id,
                f"<b>{user.name}</b> отреагировал(а) {emoji} на ваше сообщение",
            )
        except Exception:
            pass


# ========== РЕДАКТИРОВАНИЕ / УДАЛЕНИЕ ==========

@router.callback_query(F.data.startswith("edit_msg_"))
async def edit_message_start(callback: CallbackQuery, state: FSMContext):
    msg_id = int(callback.data.split("_")[-1])
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return

    async with async_session() as session:
        msg = (await session.execute(select(Msg).where(Msg.id == msg_id))).scalar_one_or_none()
    if not msg:
        await callback.answer("Не найдено", show_alert=True)
        return
    if msg.from_user_id != user.id:
        await callback.answer("Это не ваше", show_alert=True)
        return
    if msg.is_deleted:
        await callback.answer("Уже удалено", show_alert=True)
        return
    if not msg.partner_message_id:
        await callback.answer("Старое — нельзя", show_alert=True)
        return

    await state.update_data(edit_msg_id=msg_id)
    await state.set_state(ChatState.editing)
    await callback.message.answer(
        f"✏️ Введи новый текст (было: «{msg.text[:80]}»):",
        reply_markup=edit_cancel_keyboard(),
    )
    await callback.answer()


@router.message(ChatState.editing, F.text, ~F.text.in_(MENU_BUTTONS))
async def edit_message_save(message: Message, state: FSMContext):
    data = await state.get_data()
    msg_id = data.get("edit_msg_id")
    partner_tg_id = data.get("partner_tg_id")
    if not msg_id:
        await state.set_state(ChatState.in_chat)
        return

    new_text = message.text.strip()
    if not new_text or len(new_text) > 1000:
        await message.answer("Пусто или >1000 символов.")
        return

    user = await get_user_by_tg(message.from_user.id)
    if not user:
        return

    async with async_session() as session:
        msg = (await session.execute(select(Msg).where(Msg.id == msg_id))).scalar_one_or_none()
        if not msg or msg.from_user_id != user.id:
            await message.answer("❌ Не найдено")
            await state.set_state(ChatState.in_chat)
            return
        msg.text = new_text
        partner_message_id = msg.partner_message_id
        match_id = msg.match_id
        await session.commit()

    if partner_message_id:
        match = await get_match_by_id(match_id)
        partner = await get_partner(match, user.id) if match else None
        if partner:
            try:
                await message.bot.edit_message_text(
                    chat_id=partner.tg_id,
                    message_id=partner_message_id,
                    text=f"💬 <b>{user.name}:</b>\n{new_text} <i>(изменено)</i>",
                    reply_markup=partner_message_keyboard(msg_id, user.tg_id),
                )
            except Exception as e:
                logger.error(f"Ошибка редактирования: {e}")

    await state.update_data(edit_msg_id=None)
    await state.set_state(ChatState.in_chat)
    await message.answer(
        "✅ Изменено",
        reply_markup=in_chat_keyboard(partner_id=partner_tg_id) if partner_tg_id else None,
    )


@router.callback_query(F.data == "cancel_edit")
async def cancel_edit(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    partner_tg_id = data.get("partner_tg_id")
    await state.update_data(edit_msg_id=None)
    await state.set_state(ChatState.in_chat)
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        "Редактирование отменено.",
        reply_markup=in_chat_keyboard(partner_id=partner_tg_id) if partner_tg_id else None,
    )
    await callback.answer()


@router.callback_query(F.data.startswith("del_msg_"))
async def delete_message(callback: CallbackQuery, state: FSMContext):
    msg_id = int(callback.data.split("_")[-1])
    user = await get_user_by_tg(callback.from_user.id)
    if not user:
        return

    async with async_session() as session:
        msg = (await session.execute(select(Msg).where(Msg.id == msg_id))).scalar_one_or_none()
        if not msg:
            await callback.answer("Не найдено", show_alert=True)
            return
        if msg.from_user_id != user.id:
            await callback.answer("Не ваше", show_alert=True)
            return
        if msg.is_deleted:
            await callback.answer("Уже удалено", show_alert=True)
            return
        msg.is_deleted = True
        msg.text = "[удалено]"
        partner_message_id = msg.partner_message_id
        match_id = msg.match_id
        await session.commit()

    if partner_message_id:
        match = await get_match_by_id(match_id)
        partner = await get_partner(match, user.id) if match else None
        if partner:
            try:
                await callback.bot.delete_message(
                    chat_id=partner.tg_id, message_id=partner_message_id,
                )
            except Exception as e:
                logger.error(f"Ошибка удаления: {e}")

    await callback.message.edit_text("🗑 Сообщение удалено")
    await callback.answer()