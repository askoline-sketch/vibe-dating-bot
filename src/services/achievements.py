import logging
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.db import async_session
from src.database.models import User, Like, Match, Achievement, Photo

logger = logging.getLogger(__name__)

ACHIEVEMENTS = {
    "first_match": ("🎯", "Первый матч", "Получил первый взаимный лайк"),
    "ten_likes": ("❤️", "10 лайков", "Отправил 10 лайков другим"),
    "complete_profile": ("🌟", "Полный профиль", "Фото + описание + интересы"),
    "three_referrals": ("👥", "3 друга", "Пригласил 3 друга в Vibe"),
}


async def _already_has(session: AsyncSession, user_id: int, atype: str) -> bool:
    result = await session.execute(
        select(Achievement).where(
            Achievement.user_id == user_id, Achievement.type == atype
        )
    )
    return result.scalar_one_or_none() is not None


async def _grant(session: AsyncSession, user_id: int, atype: str):
    if await _already_has(session, user_id, atype):
        return False
    session.add(Achievement(user_id=user_id, type=atype))
    await session.commit()
    return True


async def check_all(bot, user_id: int, session: AsyncSession) -> list[str]:
    """
    Проверяет достижения пользователя, начисляет новые, отправляет уведомления.
    Возвращает список новых типов.
    """
    new = []

    # 1. Первый матч
    match_count = (await session.execute(
        select(func.count(Match.id)).where(
            (Match.user1_id == user_id) | (Match.user2_id == user_id)
        )
    )).scalar() or 0
    if match_count >= 1:
        if await _grant(session, user_id, "first_match"):
            new.append("first_match")

    # 2. 10 лайков
    likes_count = (await session.execute(
        select(func.count(Like.id)).where(Like.from_user_id == user_id)
    )).scalar() or 0
    if likes_count >= 10:
        if await _grant(session, user_id, "ten_likes"):
            new.append("ten_likes")

    # 3. Полный профиль
    user = (await session.execute(
        select(User).where(User.id == user_id)
    )).scalar_one_or_none()
    if user:
        photos_count = (await session.execute(
            select(func.count(Photo.id)).where(Photo.user_id == user_id)
        )).scalar() or 0
        if photos_count >= 1 and (user.bio or "") and (user.interests or ""):
            if await _grant(session, user_id, "complete_profile"):
                new.append("complete_profile")

        # 4. 3 реферала
        ref_count = (await session.execute(
            select(func.count(User.id)).where(User.referred_by == user.tg_id)
        )).scalar() or 0
        if ref_count >= 3:
            if await _grant(session, user_id, "three_referrals"):
                new.append("three_referrals")

    # Отправка уведомлений
    if new and bot:
        async with async_session() as s2:
            u = (await s2.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if u:
            for atype in new:
                icon, title, desc = ACHIEVEMENTS[atype]
                try:
                    await bot.send_message(
                        u.tg_id,
                        f"{icon} <b>Новое достижение!</b>\n\n"
                        f"<b>{title}</b>\n{desc}",
                    )
                except Exception:
                    pass

    return new


async def get_user_achievements(session: AsyncSession, user_id: int) -> list[dict]:
    result = await session.execute(
        select(Achievement).where(Achievement.user_id == user_id)
        .order_by(Achievement.created_at)
    )
    items = result.scalars().all()
    return [
        {
            "type": a.type,
            "icon": ACHIEVEMENTS.get(a.type, ("🏅", "?", ""))[0],
            "title": ACHIEVEMENTS.get(a.type, ("", a.type, ""))[1],
            "desc": ACHIEVEMENTS.get(a.type, ("", "", ""))[2],
            "date": a.created_at.strftime("%d.%m.%Y"),
        }
        for a in items
    ]