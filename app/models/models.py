from datetime import datetime, date, time
from typing import Optional

from sqlalchemy import (
    Column, Integer, BigInteger, String, Time, Boolean, DateTime, Date, Text, ForeignKey,
    Float, JSON,
)
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "app_users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=True, index=True)
    telegram_id = Column(BigInteger, unique=True, nullable=True, index=True)
    # MAX (МАКС): id пользователя мессенджера. Вход — только через мини-приложение
    # бота (подписанный initData), отдельного OAuth у MAX нет.
    max_id = Column(BigInteger, unique=True, nullable=True, index=True)
    google_id = Column(String(255), unique=True, nullable=True, index=True)
    vk_id = Column(String(255), unique=True, nullable=True, index=True)
    yandex_id = Column(String(255), unique=True, nullable=True, index=True)
    hashed_password = Column(String(255), nullable=True)
    name = Column(String(255), nullable=True)
    last_name = Column(String(255), nullable=True)
    username = Column(String(100), unique=True, nullable=True, index=True)
    bio = Column(Text, nullable=True)
    avatar_url = Column(String(500), nullable=True)

    # Настройки "Асаны дня" (используются Telegram-ботом)
    daily_asana_enabled = Column(Boolean, default=True)
    daily_asana_time = Column(Time, default=None)
    timezone = Column(String(50), default="UTC")
    last_daily_asana_date = Column(Date, default=None)

    # Язык интерфейса пользователя (bot/app): "ru" | "en"
    language = Column(String(5), nullable=False, default="ru", server_default="ru")

    # Отдельная ячейка языка для таймер-бота (@timerasana_bot): "ru" | "en"
    timer_language = Column(String(5), nullable=False, default="ru", server_default="ru")

    # Статистика (боти + приложение)
    total_practices = Column(Integer, default=0)
    streak_days = Column(Integer, default=0)
    total_practice_minutes = Column(Integer, default=0)
    total_practice_days = Column(Integer, default=0)
    last_practice_at = Column(DateTime, nullable=True)
    current_streak = Column(Integer, default=0)
    longest_streak = Column(Integer, default=0)

    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    is_banned = Column(Boolean, default=False)
    is_deleted = Column(Boolean, default=False)

    # Ненавязчивая верификация email (письмо со ссылкой, вход не блокирует).
    email_verified = Column(Boolean, default=False, nullable=False)
    email_verify_sent_at = Column(DateTime, nullable=True)
    # Сброс пароля: когда последний раз слали письмо (rate-limit 1/мин).
    password_reset_sent_at = Column(DateTime, nullable=True)

    # Согласие на обработку персональных данных: когда и с какой версией
    # документов пользователь согласился (доказательство по 152-ФЗ).
    consent_at = Column(DateTime, nullable=True)
    consent_version = Column(String(20), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    subscription = relationship("UserSubscription", back_populates="user", uselist=False)
    avatars = relationship("UserAvatar", back_populates="user", cascade="all, delete-orphan")
    favorites = relationship("Favorite", back_populates="user", cascade="all, delete-orphan")
    practice_sessions = relationship("PracticeSession", back_populates="user", cascade="all, delete-orphan")
    sequences = relationship("Sequence", back_populates="user", cascade="all, delete-orphan")
    # Дополнительные почты-«двери» (вход/sброс работают по любой из них).
    extra_emails = relationship("UserEmail", back_populates="user", cascade="all, delete-orphan")


class DailyAsanaLog(Base):
    """Последняя отправленная «Асана дня» (пишет Telegram-бот, читает GET /asanas/day).

    Таблицу в проде создал бот (create_all); миграция API идемпотентна.
    """

    __tablename__ = "daily_asana_logs"

    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True)
    asana_name = Column(String(500), nullable=False)  # Каноническое имя (base_name)
    sent_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class UserAvatar(Base):
    __tablename__ = "app_user_avatars"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_users.id"), nullable=False)
    url = Column(String(500), nullable=False)
    is_primary = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="avatars")


class UserEmail(Base):
    """Дополнительные почты юзера (основная — у User.email).

    Любая такая почта — ещё одна «дверь» для входа и сброса пароля. Вторичная
    почта считается доступной для входа, если она верифицирована; при слиянии
    почты переезжают уже верифицированными (это были реальные аккаунты).
    """

    __tablename__ = "app_user_emails"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_users.id"), nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    email_verified = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="extra_emails")


class Favorite(Base):
    __tablename__ = "app_favorites"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_users.id"), nullable=False)
    asana_name = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="favorites")


class PracticeSession(Base):
    __tablename__ = "app_practice_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_users.id"), nullable=False)
    sequence_id = Column(Integer, ForeignKey("app_sequences.id"), nullable=True)

    status = Column(String(20), default="active")  # active, completed, cancelled
    practice_type = Column(String(16), nullable=False, default="asana", server_default="asana")  # asana, meditation, pranayama
    asanas_practiced = Column(JSON, default=list)
    total_duration_seconds = Column(Integer, default=0)
    asana_durations = Column(JSON, default=dict)  # {asana_name: seconds}
    rest_seconds = Column(Integer, default=15)
    cycles = Column(Integer, default=0)  # количество циклов/упражнений (таймер-боты)

    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="practice_sessions")


class Sequence(Base):
    __tablename__ = "app_sequences"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_users.id"), nullable=False)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    asanas = Column(JSON, nullable=False, default=list)  # [{name, duration_seconds, rest_seconds}]
    is_public = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="sequences")


class Video(Base):
    __tablename__ = "app_videos"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    filepath = Column(String(500), nullable=False)  # e.g. catalog/tree_pose.mp4
    video_type = Column(String(20), nullable=False)  # "asana" or "sequence"
    is_premium = Column(Boolean, default=False)
    asana_id = Column(Integer, nullable=True)  # FK to asana if type=asana
    asana_name = Column(String(255), nullable=True)  # denormalized for quick lookup
    sequence_name = Column(String(255), nullable=True)  # for type=sequence
    description = Column(Text, nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    thumbnail_path = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class UserSubscription(Base):
    __tablename__ = "app_user_subscriptions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_users.id"), unique=True, nullable=False)

    is_premium = Column(Boolean, default=False)
    subscription_type = Column(String(20), default=None)
    subscription_status = Column(String(20), default=None)

    subscription_start = Column(DateTime, default=None)
    subscription_end = Column(DateTime, default=None)
    trial_used = Column(Boolean, default=False)
    trial_start = Column(DateTime, default=None)
    trial_end = Column(DateTime, default=None)

    daily_generations_used = Column(Integer, default=0)
    last_generation_date = Column(Date, default=None)

    payment_id = Column(String(100), default=None)
    payment_provider = Column(String(50), default=None)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="subscription")


class PendingTelegramAuth(Base):
    __tablename__ = "app_pending_telegram_auth"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(10), unique=True, nullable=False, index=True)
    telegram_id = Column(BigInteger, nullable=False)
    telegram_name = Column(String(255), nullable=True)
    telegram_username = Column(String(100), nullable=True)
    user_id = Column(Integer, nullable=True)  # filled when user confirmed
    created_at = Column(DateTime, default=datetime.utcnow)
    confirmed = Column(Boolean, default=False)


class PendingMaxAuth(Base):
    """Сессия входа через мини-приложение MAX.

    Поток: сайт/приложение создаёт сессию → открывает
    ``https://max.ru/<botName>?startapp=login_<session_id>`` → мини-приложение
    присылает подписанный initData на ``/auth/max/confirm`` → исходный клиент
    забирает JWT поллингом ``/auth/max/session/<session_id>``.

    Код в чат не отправляется: MAX запрещает авторизационные сообщения через
    API (п. 1.5 Требований к содержанию и функциональности Приложений).
    """

    __tablename__ = "app_pending_max_auth"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(64), unique=True, nullable=False, index=True)
    status = Column(String(20), nullable=False, default="pending")  # pending | confirmed | consumed
    # Заполнен, когда MAX привязывают к уже открытой сессии (не вход, а линковка).
    user_id = Column(Integer, nullable=True)
    max_id = Column(BigInteger, nullable=True)
    max_name = Column(String(255), nullable=True)
    max_username = Column(String(100), nullable=True)
    max_avatar_url = Column(String(500), nullable=True)
    max_language = Column(String(10), nullable=True)
    # Согласие, зафиксированное в момент создания сессии (доказательство по 152-ФЗ).
    consent_version = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    confirmed_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=False)


class Payment(Base):
    """Ручной платёж (наличные/банковский перевод) с чеком об оплате."""
    __tablename__ = "app_payments"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("app_users.id"), nullable=True)
    telegram_id = Column(BigInteger, nullable=True)  # заполняется при оплате через бота
    user_name = Column(String(255), nullable=True)
    contact = Column(String(500), nullable=True)  # email или tg

    source = Column(String(20), default="app")  # app | bot
    payment_method = Column(String(100), nullable=True)  # выбранная карта/банк
    amount = Column(Float, nullable=True)

    receipt_url = Column(String(500), nullable=True)  # /uploads/receipts/...
    status = Column(String(20), default="pending")  # pending | confirmed | rejected
    premium_days = Column(Integer, default=30)

    reviewed_by = Column(Integer, nullable=True)  # admin user_id
    reviewed_at = Column(DateTime, nullable=True)
    notified = Column(Boolean, default=False)  # клиент уведомлён через бота
    admin_sent = Column(Boolean, default=False)  # чек доставлен админу в бот (фото+кнопки)
    client_seen = Column(Boolean, default=False)  # клиент видел уведомление в приложении

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class BroadcastMessage(Base):
    """Рассылка админа (текст + настройки аудитории/каналов)."""
    __tablename__ = "app_broadcast_messages"

    id = Column(Integer, primary_key=True, index=True)
    message = Column(Text, nullable=False)
    media_url = Column(String(500), nullable=True)      # вложение (изображение/чек)
    audience_free = Column(Boolean, default=False)      # кому: бесплатные
    audience_premium = Column(Boolean, default=False)   # кому: платные
    channel_telegram = Column(Boolean, default=False)   # куда: телеграм
    channel_app = Column(Boolean, default=False)        # куда: приложение
    author_id = Column(Integer, nullable=True)          # admin user_id
    total_recipients = Column(Integer, default=0)

    telegram_pending = Column(Integer, default=0)
    telegram_sent = Column(Integer, default=0)
    telegram_failed = Column(Integer, default=0)
    app_pending = Column(Integer, default=0)
    app_read = Column(Integer, default=0)

    created_at = Column(DateTime, default=datetime.utcnow)


class BroadcastDelivery(Base):
    """Одна строка доставки рассылки конкретному пользователю по каналу."""
    __tablename__ = "app_broadcast_deliveries"

    id = Column(Integer, primary_key=True, index=True)
    message_id = Column(Integer, ForeignKey("app_broadcast_messages.id"), nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    telegram_id = Column(BigInteger, nullable=True)  # только для канала telegram
    channel = Column(String(20), nullable=False)  # telegram | app

    # telegram: pending -> sent | failed
    # app:      pending -> read
    status = Column(String(20), default="pending")
    error = Column(String(500), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    sent_at = Column(DateTime, nullable=True)


class ReadySequence(Base):
    """Готовые комплексы (контент Telegram-бота, единая БД)."""
    __tablename__ = "ready_sequences"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    video_path = Column(String(500))
    video_url = Column(String(500))
    thumbnail_path = Column(String(500))
    duration = Column(Integer, default=30)
    difficulty_level = Column(Integer, default=1)
    focus_areas = Column(String(500))
    category = Column(String(100))
    instructor_name = Column(String(255), default="Йога инструктор")
    is_premium = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True)
    views_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AsanaVideo(Base):
    """Видео для асан (контент Telegram-бота, единая БД)."""
    __tablename__ = "asana_videos"

    id = Column(Integer, primary_key=True, index=True)
    asana_name = Column(String(200), nullable=False, index=True)
    video_path = Column(String(500), nullable=False)
    video_url = Column(String(500))
    thumbnail_path = Column(String(500))

    duration = Column(Integer)
    file_size = Column(Integer)
    resolution = Column(String(20))
    format = Column(String(10))

    description = Column(Text)
    instructor_name = Column(String(100))
    difficulty_level = Column(Integer)
    focus_points = Column(String(500))

    is_premium = Column(Boolean, default=True)
    is_active = Column(Boolean, default=True)
    views_count = Column(Integer, default=0)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
