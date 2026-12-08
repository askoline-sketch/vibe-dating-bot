from datetime import datetime, date
from sqlalchemy import (
    BigInteger, String, Integer, Boolean, DateTime, Date,
    ForeignKey, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.db import Base


class User(Base):
    __tablename__ = 'users'

    id: Mapped[int] = mapped_column(primary_key=True)
    tg_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(64))
    age: Mapped[int] = mapped_column(Integer)
    gender: Mapped[str] = mapped_column(String(10))
    looking_for: Mapped[str] = mapped_column(String(10))
    city: Mapped[str] = mapped_column(String(64))
    bio: Mapped[str] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true')
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False, server_default='false')
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=True)
    referral_source: Mapped[str] = mapped_column(String(100), nullable=True)
    referred_by: Mapped[int] = mapped_column(BigInteger, nullable=True)
    bonus_superlikes: Mapped[int] = mapped_column(Integer, default=0, server_default='0')
    interests: Mapped[str] = mapped_column(String(500), nullable=True)
    daily_question_date: Mapped[date] = mapped_column(Date, nullable=True)
    daily_question_answer: Mapped[str] = mapped_column(Text, nullable=True)
    notify_likes: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true')
    theme: Mapped[str] = mapped_column(String(10), default='light', server_default='light')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    photos = relationship('Photo', back_populates='user', cascade='all, delete-orphan')


class Photo(Base):
    __tablename__ = 'photos'

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    file_id: Mapped[str] = mapped_column(String(255))
    position: Mapped[int] = mapped_column(Integer, default=0)

    user = relationship('User', back_populates='photos')


class Like(Base):
    __tablename__ = 'likes'

    id: Mapped[int] = mapped_column(primary_key=True)
    from_user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    to_user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    is_super: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Match(Base):
    __tablename__ = 'matches'

    id: Mapped[int] = mapped_column(primary_key=True)
    user1_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    user2_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Message(Base):
    __tablename__ = 'messages'

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey('matches.id', ondelete='CASCADE'))
    from_user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    text: Mapped[str] = mapped_column(Text)
    media_type: Mapped[str] = mapped_column(String(20), nullable=True)
    media_file_id: Mapped[str] = mapped_column(String(255), nullable=True)
    user_message_id: Mapped[int] = mapped_column(BigInteger, nullable=True)
    partner_message_id: Mapped[int] = mapped_column(BigInteger, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, server_default='false')
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Subscription(Base):
    __tablename__ = 'subscriptions'

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    plan: Mapped[str] = mapped_column(String(20))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    payment_id: Mapped[str] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class View(Base):
    __tablename__ = 'views'

    id: Mapped[int] = mapped_column(primary_key=True)
    from_user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    to_user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DailyUsage(Base):
    __tablename__ = 'daily_usage'

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    date: Mapped[date] = mapped_column(Date, default=date.today, index=True)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    superlikes: Mapped[int] = mapped_column(Integer, default=0)
    messages: Mapped[int] = mapped_column(Integer, default=0)


class Report(Base):
    __tablename__ = 'reports'

    id: Mapped[int] = mapped_column(primary_key=True)
    from_user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    to_user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    reason: Mapped[str] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Gift(Base):
    __tablename__ = 'gifts'

    id: Mapped[int] = mapped_column(primary_key=True)
    from_user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    to_user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    gift_type: Mapped[str] = mapped_column(String(50))
    stars_amount: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Reaction(Base):
    __tablename__ = 'reactions'
    __table_args__ = (
        UniqueConstraint('message_id', 'from_user_id', name='uniq_reaction_per_msg'),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey('messages.id', ondelete='CASCADE'))
    from_user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    emoji: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Achievement(Base):
    __tablename__ = 'achievements'
    __table_args__ = (
        UniqueConstraint('user_id', 'type', name='uniq_achievement'),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'))
    type: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)