# Five Love Languages Bot — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a public Telegram bot that helps users track close people's love languages and sends smart, AI-personalized care reminders on a priority-based schedule.

**Architecture:** aiogram 3.x webhook bot backed by PostgreSQL (people/languages/schedules) and Redis+Celery (scheduled notifications). Celery Beat runs every 60 s, queries `notification_settings` and `custom_ideas` for due items, dispatches async tasks that call Claude Haiku for idea personalization. Everything runs in Docker Compose.

**Tech Stack:** Python 3.12, aiogram 3.13, SQLAlchemy 2.x async, asyncpg, Alembic, Celery 5, Redis 7, PostgreSQL 15, Anthropic SDK, pydantic-settings, aiohttp, pytest + pytest-asyncio, Docker Compose, nginx + certbot.

---

## File Map

```
five-languages-of-love/
├── bot/
│   ├── __init__.py
│   ├── main.py                        # aiohttp app, webhook setup, dispatcher wiring
│   ├── config.py                      # pydantic-settings Config from .env
│   ├── database.py                    # async engine + session factory
│   ├── models/
│   │   ├── __init__.py                # re-exports all models
│   │   ├── base.py                    # SQLAlchemy declarative Base
│   │   ├── user.py                    # User
│   │   ├── person.py                  # Person
│   │   ├── love_language.py           # LoveLanguage enum + PersonLoveLanguage
│   │   ├── notification.py            # NotificationSettings
│   │   ├── quiz.py                    # QuizSession
│   │   ├── sent_idea.py               # SentIdea
│   │   └── custom_idea.py             # CustomIdea
│   ├── services/
│   │   ├── user_service.py            # get_or_create_user, update_timezone
│   │   ├── person_service.py          # CRUD for people + love languages
│   │   ├── notification_service.py    # frequency calc, schedule updates
│   │   ├── quiz_service.py            # questions data, score → ranked languages
│   │   └── ideas_service.py           # bank load, Claude personalization, fallback
│   ├── handlers/
│   │   ├── __init__.py                # router aggregation
│   │   ├── start.py                   # /start, timezone FSM
│   │   ├── add_person.py              # /add FSM (name → language → schedule)
│   │   ├── quiz.py                    # quiz FSM steps
│   │   ├── add_idea.py                # /add_idea FSM
│   │   ├── management.py              # /list, /edit, /ideas, /pause, /delete
│   │   └── notifications.py           # callback: ✅ ⏰ 🔄 buttons
│   ├── tasks/
│   │   ├── celery_app.py              # Celery app + Beat schedule
│   │   ├── check_and_dispatch.py      # Beat task: query DB → fire send tasks
│   │   ├── send_notification.py       # send_regular_notification(ns_id)
│   │   └── send_scheduled_idea.py     # send_scheduled_idea(ci_id)
│   └── ideas/
│       ├── words_of_affirmation.json
│       ├── acts_of_service.json
│       ├── receiving_gifts.json
│       ├── quality_time.json
│       └── physical_touch.json
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 001_initial_schema.py
├── tests/
│   ├── conftest.py
│   ├── test_quiz_service.py
│   ├── test_notification_service.py
│   └── test_ideas_service.py
├── docker-compose.yml
├── Dockerfile
├── nginx.conf
├── .env.example
├── alembic.ini
└── requirements.txt
```

---

## Task 1: Project Scaffolding

**Files:**
- Create: `requirements.txt`
- Create: `.env.example`
- Create: `Dockerfile`
- Create: `docker-compose.yml`
- Create: `bot/config.py`

- [ ] **Step 1: Create `requirements.txt`**

```
aiogram==3.13.0
aiohttp==3.11.11
sqlalchemy[asyncio]==2.0.36
asyncpg==0.30.0
alembic==1.14.0
celery[redis]==5.4.0
redis==5.2.0
anthropic==0.40.0
pydantic-settings==2.7.0
python-dotenv==1.0.1
pytest==8.3.4
pytest-asyncio==0.24.0
pytest-mock==3.14.0
```

- [ ] **Step 2: Create `.env.example`**

```
BOT_TOKEN=your_telegram_bot_token
ANTHROPIC_API_KEY=sk-ant-...
DATABASE_URL=postgresql+asyncpg://lovebot:secret@postgres:5432/lovebot
REDIS_URL=redis://redis:6379/0
WEBHOOK_URL=https://your-domain.com/webhook
WEBHOOK_SECRET=replace_with_random_32char_string
```

- [ ] **Step 3: Create `Dockerfile`**

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "-m", "bot.main"]
```

- [ ] **Step 4: Create `docker-compose.yml`**

```yaml
version: "3.9"
services:
  postgres:
    image: postgres:15-alpine
    environment:
      POSTGRES_USER: lovebot
      POSTGRES_PASSWORD: secret
      POSTGRES_DB: lovebot
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U lovebot"]
      interval: 5s
      retries: 5

  redis:
    image: redis:7-alpine
    volumes:
      - redis_data:/data

  bot:
    build: .
    command: python -m bot.main
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_started
    restart: always

  celery_worker:
    build: .
    command: celery -A bot.tasks.celery_app worker --loglevel=info
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_started
    restart: always

  celery_beat:
    build: .
    command: celery -A bot.tasks.celery_app beat --loglevel=info
    env_file: .env
    depends_on:
      - redis
    restart: always

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/conf.d/default.conf
      - certbot_www:/var/www/certbot
      - certbot_conf:/etc/letsencrypt
    depends_on:
      - bot
    restart: always

volumes:
  postgres_data:
  redis_data:
  certbot_www:
  certbot_conf:
```

- [ ] **Step 5: Create `bot/config.py`**

```python
from pydantic_settings import BaseSettings, SettingsConfigDict

class Config(BaseSettings):
    bot_token: str
    anthropic_api_key: str
    database_url: str
    redis_url: str
    webhook_url: str
    webhook_secret: str

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False)

config = Config()
```

- [ ] **Step 6: Create `bot/__init__.py`** (empty file)

```bash
touch bot/__init__.py
```

- [ ] **Step 7: Commit**

```bash
git init
git add requirements.txt .env.example Dockerfile docker-compose.yml bot/config.py bot/__init__.py
git commit -m "feat: project scaffolding"
```

---

## Task 2: Database Models

**Files:**
- Create: `bot/models/base.py`
- Create: `bot/models/user.py`
- Create: `bot/models/person.py`
- Create: `bot/models/love_language.py`
- Create: `bot/models/notification.py`
- Create: `bot/models/quiz.py`
- Create: `bot/models/sent_idea.py`
- Create: `bot/models/custom_idea.py`
- Create: `bot/models/__init__.py`

- [ ] **Step 1: Create `bot/models/base.py`**

```python
import uuid
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import UUID

class Base(DeclarativeBase):
    pass

def gen_uuid():
    return str(uuid.uuid4())
```

- [ ] **Step 2: Create `bot/models/user.py`**

```python
from datetime import datetime, timezone
from sqlalchemy import BigInteger, Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from bot.models.base import Base

class User(Base):
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    people: Mapped[list["Person"]] = relationship(back_populates="user", cascade="all, delete-orphan")
```

- [ ] **Step 3: Create `bot/models/love_language.py`**

```python
import enum
from sqlalchemy import Boolean, Enum, ForeignKey, SmallInteger, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from bot.models.base import Base, gen_uuid

class LoveLanguage(str, enum.Enum):
    words_of_affirmation = "words_of_affirmation"
    acts_of_service = "acts_of_service"
    receiving_gifts = "receiving_gifts"
    quality_time = "quality_time"
    physical_touch = "physical_touch"

LANGUAGE_NAMES = {
    LoveLanguage.words_of_affirmation: "💬 Слова признания",
    LoveLanguage.acts_of_service: "🤝 Помощь и забота",
    LoveLanguage.receiving_gifts: "🎁 Подарки",
    LoveLanguage.quality_time: "⏱ Качественное время",
    LoveLanguage.physical_touch: "🤗 Прикосновения",
}

class PersonLoveLanguage(Base):
    __tablename__ = "person_love_languages"
    __table_args__ = (UniqueConstraint("person_id", "love_language"),)

    id: Mapped[str] = mapped_column(primary_key=True, default=gen_uuid)
    person_id: Mapped[str] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"))
    love_language: Mapped[LoveLanguage] = mapped_column(Enum(LoveLanguage))
    priority: Mapped[int] = mapped_column(SmallInteger)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    person: Mapped["Person"] = relationship(back_populates="love_languages")
    notification_settings: Mapped["NotificationSettings"] = relationship(
        back_populates="person_love_language", cascade="all, delete-orphan", uselist=False
    )
    sent_ideas: Mapped[list["SentIdea"]] = relationship(back_populates="person_love_language", cascade="all, delete-orphan")
    custom_ideas: Mapped[list["CustomIdea"]] = relationship(back_populates="person_love_language", cascade="all, delete-orphan")
```

- [ ] **Step 4: Create `bot/models/person.py`**

```python
from datetime import datetime, timezone
from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from bot.models.base import Base, gen_uuid

class Person(Base):
    __tablename__ = "people"

    id: Mapped[str] = mapped_column(primary_key=True, default=gen_uuid)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    user: Mapped["User"] = relationship(back_populates="people")
    love_languages: Mapped[list["PersonLoveLanguage"]] = relationship(
        back_populates="person", cascade="all, delete-orphan"
    )
```

- [ ] **Step 5: Create `bot/models/notification.py`**

```python
from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from bot.models.base import Base, gen_uuid

class NotificationSettings(Base):
    __tablename__ = "notification_settings"

    id: Mapped[str] = mapped_column(primary_key=True, default=gen_uuid)
    person_love_language_id: Mapped[str] = mapped_column(
        ForeignKey("person_love_languages.id", ondelete="CASCADE"), unique=True
    )
    frequency_days: Mapped[float] = mapped_column(Float)
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_send_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    smart_mode: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    person_love_language: Mapped["PersonLoveLanguage"] = relationship(back_populates="notification_settings")
```

- [ ] **Step 6: Create `bot/models/quiz.py`**

```python
from datetime import datetime, timezone
from sqlalchemy import BigInteger, DateTime, ForeignKey, SmallInteger, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from bot.models.base import Base, gen_uuid

class QuizSession(Base):
    __tablename__ = "quiz_sessions"

    id: Mapped[str] = mapped_column(primary_key=True, default=gen_uuid)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"))
    target_name: Mapped[str] = mapped_column(String(100))
    current_step: Mapped[int] = mapped_column(SmallInteger, default=0)
    answers: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
```

- [ ] **Step 7: Create `bot/models/sent_idea.py`**

```python
from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from bot.models.base import Base, gen_uuid

class SentIdea(Base):
    __tablename__ = "sent_ideas"

    id: Mapped[str] = mapped_column(primary_key=True, default=gen_uuid)
    person_love_language_id: Mapped[str] = mapped_column(
        ForeignKey("person_love_languages.id", ondelete="CASCADE")
    )
    idea_text: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    person_love_language: Mapped["PersonLoveLanguage"] = relationship(back_populates="sent_ideas")
```

- [ ] **Step 8: Create `bot/models/custom_idea.py`**

```python
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from bot.models.base import Base, gen_uuid

class CustomIdea(Base):
    __tablename__ = "custom_ideas"

    id: Mapped[str] = mapped_column(primary_key=True, default=gen_uuid)
    person_love_language_id: Mapped[str] = mapped_column(
        ForeignKey("person_love_languages.id", ondelete="CASCADE")
    )
    text: Mapped[str] = mapped_column(Text)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    person_love_language: Mapped["PersonLoveLanguage"] = relationship(back_populates="custom_ideas")
```

- [ ] **Step 9: Create `bot/models/__init__.py`**

```python
from bot.models.base import Base
from bot.models.user import User
from bot.models.person import Person
from bot.models.love_language import LoveLanguage, PersonLoveLanguage, LANGUAGE_NAMES
from bot.models.notification import NotificationSettings
from bot.models.quiz import QuizSession
from bot.models.sent_idea import SentIdea
from bot.models.custom_idea import CustomIdea

__all__ = [
    "Base", "User", "Person", "LoveLanguage", "PersonLoveLanguage",
    "LANGUAGE_NAMES", "NotificationSettings", "QuizSession", "SentIdea", "CustomIdea",
]
```

- [ ] **Step 10: Commit**

```bash
git add bot/models/
git commit -m "feat: SQLAlchemy models for all entities"
```

---

## Task 3: Database Setup & Migrations

**Files:**
- Create: `bot/database.py`
- Create: `alembic.ini`
- Create: `alembic/env.py`
- Create: `alembic/script.py.mako`
- Create: `alembic/versions/001_initial_schema.py`

- [ ] **Step 1: Create `bot/database.py`**

```python
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from bot.config import config

engine = create_async_engine(config.database_url, echo=False, pool_pre_ping=True)

AsyncSessionFactory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

async def get_session() -> AsyncSession:
    async with AsyncSessionFactory() as session:
        yield session
```

- [ ] **Step 2: Run alembic init**

```bash
alembic init alembic
```

- [ ] **Step 3: Replace `alembic/env.py`**

```python
import asyncio
from logging.config import fileConfig
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config
from alembic import context
from bot.models import Base
from bot.config import config as app_config

alembic_config = context.config
if alembic_config.config_file_name:
    fileConfig(alembic_config.config_file_name)

target_metadata = Base.metadata

def run_migrations_offline() -> None:
    url = app_config.database_url
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()

def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()

async def run_async_migrations() -> None:
    configuration = alembic_config.get_section(alembic_config.config_ini_section, {})
    configuration["sqlalchemy.url"] = app_config.database_url
    connectable = async_engine_from_config(configuration, prefix="sqlalchemy.", poolclass=pool.NullPool)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()

def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 4: Generate initial migration**

```bash
alembic revision --autogenerate -m "initial schema"
```

Expected: creates `alembic/versions/xxxx_initial_schema.py` with all tables.

- [ ] **Step 5: Add index to migration** — edit the generated file to add:

```python
# In upgrade() after create_table calls:
op.create_index("ix_notification_settings_next_send_at", "notification_settings", ["next_send_at", "is_active"])
op.create_index("ix_custom_ideas_scheduled_for", "custom_ideas", ["scheduled_for", "is_done"])
```

- [ ] **Step 6: Start postgres locally and run migration to verify**

```bash
docker compose up postgres -d
docker compose exec bot alembic upgrade head
```

Expected: no errors, all tables created.

- [ ] **Step 7: Commit**

```bash
git add bot/database.py alembic/ alembic.ini
git commit -m "feat: database setup and initial migration"
```

---

## Task 4: Bot Application Entry Point

**Files:**
- Create: `bot/main.py`

- [ ] **Step 1: Create `bot/main.py`**

```python
import asyncio
import logging
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from bot.config import config
from bot.handlers import router

logging.basicConfig(level=logging.INFO)

async def on_startup(bot: Bot) -> None:
    await bot.set_webhook(
        url=config.webhook_url,
        secret_token=config.webhook_secret,
        drop_pending_updates=True,
    )

async def on_shutdown(bot: Bot) -> None:
    await bot.delete_webhook()

def main() -> None:
    storage = RedisStorage.from_url(config.redis_url)
    bot = Bot(token=config.bot_token)
    dp = Dispatcher(storage=storage)
    dp.include_router(router)
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    app = web.Application()
    SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=config.webhook_secret).register(
        app, path="/webhook"
    )
    setup_application(app, dp, bot=bot)
    web.run_app(app, host="0.0.0.0", port=8080)

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Create `bot/handlers/__init__.py`** (aggregates all routers — fill in as handlers are added)

```python
from aiogram import Router

router = Router()

# Routers are included here after each handler module is created
```

- [ ] **Step 3: Commit**

```bash
git add bot/main.py bot/handlers/__init__.py
git commit -m "feat: bot entry point and webhook setup"
```

---

## Task 5: User Service & /start Handler

**Files:**
- Create: `bot/services/user_service.py`
- Create: `bot/handlers/start.py`
- Modify: `bot/handlers/__init__.py`

- [ ] **Step 1: Write failing test for user_service**

Create `tests/conftest.py`:

```python
import asyncio
import os
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from bot.models import Base

TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql+asyncpg://lovebot:secret@localhost:5432/lovebot_test"
)

@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="session")
async def db_engine():
    engine = create_async_engine(TEST_DB_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()

@pytest.fixture
async def session(db_engine):
    factory = sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as s:
        yield s
        await s.rollback()
```

Add `pytest.ini`:
```ini
[pytest]
asyncio_mode = auto
```

Create `tests/test_user_service.py`:

```python
import pytest
from bot.services.user_service import get_or_create_user, update_timezone

@pytest.mark.asyncio
async def test_get_or_create_user_creates_new(session):
    user = await get_or_create_user(session, telegram_id=111, timezone="Europe/Moscow")
    assert user.telegram_id == 111
    assert user.timezone == "Europe/Moscow"
    assert user.is_active is True

@pytest.mark.asyncio
async def test_get_or_create_user_returns_existing(session):
    await get_or_create_user(session, telegram_id=222, timezone="UTC")
    user2 = await get_or_create_user(session, telegram_id=222, timezone="UTC")
    assert user2.telegram_id == 222

@pytest.mark.asyncio
async def test_update_timezone(session):
    user = await get_or_create_user(session, telegram_id=333, timezone="UTC")
    updated = await update_timezone(session, telegram_id=333, timezone="Asia/Tokyo")
    assert updated.timezone == "Asia/Tokyo"
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/test_user_service.py -v
```

Expected: `ImportError` — `user_service` not found.

- [ ] **Step 3: Create `bot/services/user_service.py`**

```python
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from bot.models import User

async def get_or_create_user(session: AsyncSession, telegram_id: int, timezone: str = "UTC") -> User:
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()
    if user is None:
        user = User(telegram_id=telegram_id, timezone=timezone)
        session.add(user)
        await session.commit()
        await session.refresh(user)
    return user

async def update_timezone(session: AsyncSession, telegram_id: int, timezone: str) -> User:
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one()
    user.timezone = timezone
    await session.commit()
    await session.refresh(user)
    return user

async def deactivate_user(session: AsyncSession, telegram_id: int) -> None:
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()
    if user:
        user.is_active = False
        await session.commit()
```

- [ ] **Step 4: Run tests — verify they pass**

```bash
pytest tests/test_user_service.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Create `bot/handlers/start.py`**

```python
from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession
from bot.database import get_session
from bot.services.user_service import get_or_create_user, update_timezone

router = Router()

TIMEZONES = [
    ("🇷🇺 Москва (UTC+3)", "Europe/Moscow"),
    ("🇷🇺 Екатеринбург (UTC+5)", "Asia/Yekaterinburg"),
    ("🇷🇺 Новосибирск (UTC+7)", "Asia/Novosibirsk"),
    ("🇷🇺 Владивосток (UTC+10)", "Asia/Vladivostok"),
    ("🇺🇦 Киев (UTC+2/3)", "Europe/Kiev"),
    ("🇰🇿 Алматы (UTC+5)", "Asia/Almaty"),
    ("🇩🇪 Берлин (UTC+1/2)", "Europe/Berlin"),
    ("🌍 UTC", "UTC"),
]

class StartStates(StatesGroup):
    choosing_timezone = State()

def timezone_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=label, callback_data=f"tz:{tz}")]
        for label, tz in TIMEZONES
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.set_state(StartStates.choosing_timezone)
    await message.answer(
        "Привет! 👋 Я помогу тебе не забывать заботиться о близких "
        "на их языке любви.\n\n"
        "Сначала выбери свой часовой пояс — это нужно для правильного "
        "времени уведомлений:",
        reply_markup=timezone_keyboard(),
    )

@router.callback_query(lambda c: c.data and c.data.startswith("tz:"))
async def choose_timezone(callback: CallbackQuery, state: FSMContext) -> None:
    tz = callback.data.split(":", 1)[1]
    async for session in get_session():
        await get_or_create_user(session, telegram_id=callback.from_user.id, timezone=tz)
    await state.clear()
    await callback.message.edit_text(
        f"✅ Часовой пояс сохранён.\n\n"
        "Теперь добавь первого человека командой /add\n"
        "Или посмотри свой список: /list"
    )
```

- [ ] **Step 6: Update `bot/handlers/__init__.py`**

```python
from aiogram import Router
from bot.handlers import start

router = Router()
router.include_router(start.router)
```

- [ ] **Step 7: Commit**

```bash
git add bot/services/user_service.py bot/handlers/start.py bot/handlers/__init__.py tests/
git commit -m "feat: user service and /start handler with timezone selection"
```

---

## Task 6: Person Service & Notification Service

**Files:**
- Create: `bot/services/person_service.py`
- Create: `bot/services/notification_service.py`
- Create: `tests/test_notification_service.py`

- [ ] **Step 1: Write failing tests for notification_service**

Create `tests/test_notification_service.py`:

```python
import pytest
from bot.services.notification_service import frequency_for_priority, compute_next_send_at
from datetime import datetime, timezone, timedelta

def test_frequency_priority_1():
    assert frequency_for_priority(1) == 3.0

def test_frequency_priority_3():
    assert frequency_for_priority(3) == 14.0

def test_frequency_priority_5():
    assert frequency_for_priority(5) == 60.0

def test_compute_next_send_at_adds_days():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    result = compute_next_send_at(now, frequency_days=7.0)
    assert result == datetime(2026, 1, 8, 12, 0, tzinfo=timezone.utc)
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/test_notification_service.py -v
```

Expected: ImportError.

- [ ] **Step 3: Create `bot/services/notification_service.py`**

```python
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from bot.models import NotificationSettings, PersonLoveLanguage

PRIORITY_FREQUENCY: dict[int, float] = {
    1: 3.0,
    2: 7.0,
    3: 14.0,
    4: 30.0,
    5: 60.0,
}

def frequency_for_priority(priority: int) -> float:
    return PRIORITY_FREQUENCY[priority]

def compute_next_send_at(from_time: datetime, frequency_days: float) -> datetime:
    return from_time + timedelta(days=frequency_days)

async def create_notification_settings(
    session: AsyncSession,
    person_love_language_id: str,
    priority: int,
    smart_mode: bool = True,
    manual_days: float | None = None,
) -> NotificationSettings:
    frequency = manual_days if (not smart_mode and manual_days) else frequency_for_priority(priority)
    next_send = compute_next_send_at(datetime.now(timezone.utc), frequency)
    ns = NotificationSettings(
        person_love_language_id=person_love_language_id,
        frequency_days=frequency,
        next_send_at=next_send,
        smart_mode=smart_mode,
        is_active=True,
    )
    session.add(ns)
    await session.commit()
    await session.refresh(ns)
    return ns

async def advance_schedule(session: AsyncSession, ns_id: str) -> None:
    result = await session.execute(select(NotificationSettings).where(NotificationSettings.id == ns_id))
    ns = result.scalar_one()
    ns.last_sent_at = datetime.now(timezone.utc)
    ns.next_send_at = compute_next_send_at(datetime.now(timezone.utc), ns.frequency_days)
    await session.commit()

async def snooze_schedule(session: AsyncSession, ns_id: str, days: float = 1.0) -> None:
    result = await session.execute(select(NotificationSettings).where(NotificationSettings.id == ns_id))
    ns = result.scalar_one()
    ns.next_send_at = compute_next_send_at(datetime.now(timezone.utc), days)
    await session.commit()
```

- [ ] **Step 4: Run tests — verify they pass**

```bash
pytest tests/test_notification_service.py -v
```

Expected: 4 passed.

- [ ] **Step 5: Create `bot/services/person_service.py`**

```python
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from bot.models import Person, PersonLoveLanguage, LoveLanguage, NotificationSettings
from bot.services.notification_service import create_notification_settings

async def create_person(session: AsyncSession, user_id: int, name: str) -> Person:
    person = Person(user_id=user_id, name=name)
    session.add(person)
    await session.commit()
    await session.refresh(person)
    return person

async def add_love_language(
    session: AsyncSession,
    person_id: str,
    love_language: LoveLanguage,
    priority: int,
    is_active: bool = True,
    smart_mode: bool = True,
    manual_days: float | None = None,
) -> PersonLoveLanguage:
    pll = PersonLoveLanguage(
        person_id=person_id,
        love_language=love_language,
        priority=priority,
        is_active=is_active,
    )
    session.add(pll)
    await session.commit()
    await session.refresh(pll)
    if is_active:
        await create_notification_settings(
            session, pll.id, priority, smart_mode=smart_mode, manual_days=manual_days
        )
    return pll

async def get_user_people(session: AsyncSession, user_id: int) -> list[Person]:
    result = await session.execute(
        select(Person)
        .where(Person.user_id == user_id)
        .options(
            selectinload(Person.love_languages).selectinload(PersonLoveLanguage.notification_settings)
        )
        .order_by(Person.created_at)
    )
    return list(result.scalars().all())

async def get_person_by_name(session: AsyncSession, user_id: int, name: str) -> Person | None:
    result = await session.execute(
        select(Person)
        .where(Person.user_id == user_id, Person.name == name)
        .options(selectinload(Person.love_languages).selectinload(PersonLoveLanguage.notification_settings))
    )
    return result.scalar_one_or_none()

async def delete_person(session: AsyncSession, person_id: str) -> None:
    result = await session.execute(select(Person).where(Person.id == person_id))
    person = result.scalar_one()
    await session.delete(person)
    await session.commit()

async def set_notifications_active(session: AsyncSession, person_id: str, is_active: bool) -> None:
    result = await session.execute(
        select(NotificationSettings)
        .join(PersonLoveLanguage)
        .where(PersonLoveLanguage.person_id == person_id)
    )
    for ns in result.scalars():
        ns.is_active = is_active
    await session.commit()
```

- [ ] **Step 6: Commit**

```bash
git add bot/services/ tests/test_notification_service.py
git commit -m "feat: person service and notification scheduling logic"
```

---

## Task 7: Quiz Service

**Files:**
- Create: `bot/services/quiz_service.py`
- Create: `tests/test_quiz_service.py`

- [ ] **Step 1: Write failing tests**

Create `tests/test_quiz_service.py`:

```python
import pytest
from bot.services.quiz_service import QUIZ_QUESTIONS, score_answers, rank_languages

def test_quiz_has_10_questions():
    assert len(QUIZ_QUESTIONS) == 10

def test_each_language_appears_4_times():
    from bot.models import LoveLanguage
    counts = {lang: 0 for lang in LoveLanguage}
    for q in QUIZ_QUESTIONS:
        counts[q["a"][1]] += 1
        counts[q["b"][1]] += 1
    for lang, count in counts.items():
        assert count == 4, f"{lang} appears {count} times, expected 4"

def test_score_answers_all_a():
    answers = {i: "a" for i in range(10)}
    scores = score_answers(answers)
    total = sum(scores.values())
    assert total == 10

def test_rank_languages_orders_by_score():
    scores = {"words_of_affirmation": 6, "quality_time": 4, "acts_of_service": 0,
              "receiving_gifts": 0, "physical_touch": 0}
    ranked = rank_languages(scores)
    assert ranked[0][0] == "words_of_affirmation"
    assert ranked[0][1] == 6
    assert ranked[1][0] == "quality_time"
```

- [ ] **Step 2: Run tests — verify they fail**

```bash
pytest tests/test_quiz_service.py -v
```

Expected: ImportError.

- [ ] **Step 3: Create `bot/services/quiz_service.py`**

```python
from bot.models import LoveLanguage

WA = LoveLanguage.words_of_affirmation
AS = LoveLanguage.acts_of_service
GT = LoveLanguage.receiving_gifts
QT = LoveLanguage.quality_time
PT = LoveLanguage.physical_touch

QUIZ_QUESTIONS = [
    {
        "text": "Представь себя на месте {name}. Что приятнее?",
        "a": ("Услышать искреннюю похвалу или слова благодарности", WA),
        "b": ("Провести время вместе, отложив телефоны", QT),
    },
    {
        "text": "Что {name} оценит больше?",
        "a": ("Когда кто-то помогает с делами или берёт на себя заботы", AS),
        "b": ("Получить неожиданный подарок, пусть и небольшой", GT),
    },
    {
        "text": "В трудный момент что важнее для {name}?",
        "a": ("Слова поддержки и понимания", WA),
        "b": ("Объятие или прикосновение рядом", PT),
    },
    {
        "text": "Что зарядит {name} энергией?",
        "a": ("Совместное занятие — прогулка, игра, поход", QT),
        "b": ("Когда кто-то решает проблему, с которой {name} застрял(а)", AS),
    },
    {
        "text": "Что {name} запомнит надолго?",
        "a": ("Подарок, выбранный специально под его/её интересы", GT),
        "b": ("Публичную похвалу или признание заслуг", WA),
    },
    {
        "text": "Как {name} чувствует близость?",
        "a": ("Через прикосновения — объятия, похлопывания по плечу", PT),
        "b": ("Через традиции и ритуалы, которые есть только у вас", QT),
    },
    {
        "text": "Что означает для {name} настоящую заботу?",
        "a": ("Когда без просьбы берут на себя его/её обязанности", AS),
        "b": ("Когда говорят, как он/она важен(а)", WA),
    },
    {
        "text": "Что {name} тронет больше?",
        "a": ("Сувенир из поездки, выбранный специально для него/неё", GT),
        "b": ("Спонтанное объятие или взятая за руку в нужный момент", PT),
    },
    {
        "text": "Что для {name} ценнее?",
        "a": ("Неторопливый разговор по душам", QT),
        "b": ("Маленький подарок-сюрприз без повода", GT),
    },
    {
        "text": "Что {name} воспримет как знак любви?",
        "a": ("Физическое присутствие рядом — сесть вместе, обнять", PT),
        "b": ("Когда берут на себя то, что он/она не успевает", AS),
    },
]

def score_answers(answers: dict[int, str]) -> dict[str, int]:
    scores = {lang.value: 0 for lang in LoveLanguage}
    for step, choice in answers.items():
        lang = QUIZ_QUESTIONS[step][choice][1]
        scores[lang.value] += 1
    return scores

def rank_languages(scores: dict[str, int]) -> list[tuple[str, int]]:
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)
```

- [ ] **Step 4: Run tests — verify they pass**

```bash
pytest tests/test_quiz_service.py -v
```

Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add bot/services/quiz_service.py tests/test_quiz_service.py
git commit -m "feat: quiz service with 10 questions and scoring"
```

---

## Task 8: Ideas Bank & Ideas Service

**Files:**
- Create: `bot/ideas/words_of_affirmation.json`
- Create: `bot/ideas/acts_of_service.json`
- Create: `bot/ideas/receiving_gifts.json`
- Create: `bot/ideas/quality_time.json`
- Create: `bot/ideas/physical_touch.json`
- Create: `bot/services/ideas_service.py`
- Create: `tests/test_ideas_service.py`

- [ ] **Step 1: Create idea bank JSON files**

`bot/ideas/words_of_affirmation.json`:
```json
[
  "Напиши {name} сообщение с тремя конкретными вещами, которые тебе в нём/ней нравятся",
  "Оставь {name} записку с искренним комплиментом — на холодильнике, в кармане или прикреплённую к зеркалу",
  "Скажи {name} вслух о достижении, которым ты гордишься в нём/ней",
  "Напомни {name} о качестве, которое делает его/её особенным — то, что он/она может недооценивать",
  "Отправь {name} голосовое сообщение с благодарностью за что-то конкретное",
  "Напиши {name} длинное письмо о том, что значат для тебя ваши отношения",
  "Похвали {name} при других людях, которые ему/ей важны",
  "Поделись с {name} цитатой или мыслью, которая напомнила тебе о нём/ней",
  "Скажи {name}, за что ты ему/ей благодарен(на) прямо сейчас",
  "Напиши {name} список из 10 причин, почему тебе повезло, что он/она есть в твоей жизни",
  "Признай вслух перед {name}, что он/она был(а) прав(а) в споре, который тебе запомнился",
  "Отметь публично что-то хорошее о {name}",
  "Напомни {name} о моменте, когда он/она тебя по-настоящему поддержал(а)",
  "Скажи {name}, что гордишься им/ней прямо сейчас — без повода",
  "Напиши {name} 5 слов, которые лучше всего его/её описывают с твоей точки зрения",
  "Расскажи {name} историю о том, как он/она повлиял(а) на тебя",
  "Скажи {name}, какое конкретное его/её решение тебя восхитило",
  "Оставь {name} аудиосообщение перед сном с добрыми словами",
  "Напиши {name} о том, каким ты видишь его/её будущее — вдохновляющим образом",
  "Поблагодари {name} за что-то, что он/она сделал(а) давно, но ты не успел(а) сказать"
]
```

`bot/ideas/acts_of_service.json`:
```json
[
  "Сделай за {name} одно дело из его/её обычного списка — не предупреждая",
  "Возьми на себя задачу, которую {name} обычно делает сам(а)",
  "Помоги {name} с чем-то, что он/она откладывал(а) уже давно",
  "Приготовь {name} еду или принеси его/её любимый напиток без просьбы",
  "Сделай звонок или разберись с бюрократией, которую {name} избегает",
  "Убери или организуй пространство {name}, которое его/её раздражает",
  "Предложи отвезти или встретить {name} там, куда ему/ей нужно",
  "Возьми на себя организацию чего-то, что обычно лежит на {name}",
  "Почини или разберись с техническим вопросом, который беспокоит {name}",
  "Сделай за {name} покупки, которые он/она откладывал(а)",
  "Помоги {name} подготовиться к важному событию или встрече",
  "Разберись с задачей, которая у {name} «зависла» уже несколько дней",
  "Сделай что-то приятное по дому для {name} — он/она заметит",
  "Помоги {name} разобраться с чем-то, в чём ты разбираешься лучше",
  "Возьми на себя часть забот {name} в ближайший день, когда ему/ей будет тяжело"
]
```

`bot/ideas/receiving_gifts.json`:
```json
[
  "Купи {name} что-то маленькое, связанное с его/её увлечением",
  "Принеси {name} его/её любимый напиток или сладость без повода",
  "Найди книгу, фильм или музыку по теме, о которой {name} упоминал(а)",
  "Купи {name} что-то, что он/она давно хотел(а), но не покупал(а) сам(а)",
  "Сделай {name} что-нибудь своими руками — открытку, рисунок, угощение",
  "Привези {name} что-то из своей поездки — даже магнитик со смыслом",
  "Подпишись на сервис или купи доступ к чему-то, что понравится {name}",
  "Найди редкую вещь, связанную с воспоминанием, которое вы разделяете",
  "Купи {name} что-то для самозаботы — то, на что он/она себя не балует",
  "Подари {name} опыт вместо вещи — билет, мастер-класс, абонемент",
  "Сделай фотоальбом или коллаж из совместных фотографий для {name}",
  "Найди подарок с личной гравировкой или подписью",
  "Отправь {name} посылку или письмо по почте",
  "Купи {name} что-то, что упростит его/её ежедневную рутину",
  "Подари {name} подписку на что-то, чем он/она интересуется"
]
```

`bot/ideas/quality_time.json`:
```json
[
  "Проведи вечер с {name} полностью без телефона — выбери занятие, которое нравится вам обоим",
  "Позвони {name} просто поговорить — без конкретной темы, просто побыть рядом",
  "Пригласи {name} на прогулку в место, которое ему/ей нравится",
  "Организуй совместный просмотр фильма или сериала, который хочет {name}",
  "Предложи {name} вместе приготовить что-нибудь новое",
  "Сыграй с {name} в игру — настольную, видео или спортивную",
  "Запланируй с {name} совместный день без обязательств и планов",
  "Съезди с {name} куда-то, где вы давно не были вместе",
  "Введи с {name} маленькую традицию — еженедельное кафе, утренний звонок",
  "Задай {name} вопрос о его/её мечтах или планах и слушай без совета",
  "Посети с {name} что-то новое — выставку, рынок, мастер-класс",
  "Устрой с {name} «цифровой детокс» — хотя бы на несколько часов",
  "Проведи с {name} утро в его/её темпе — без спешки",
  "Поедь с {name} в спонтанную небольшую поездку",
  "Устрой с {name} вечер воспоминаний — пересмотрите старые фото"
]
```

`bot/ideas/physical_touch.json`:
```json
[
  "Обними {name} чуть дольше обычного при встрече",
  "Возьми {name} за руку во время прогулки или в кино",
  "Положи руку на плечо {name} в момент, когда ему/ей тяжело",
  "Сделай {name} массаж плеч или ног без просьбы",
  "Просто посиди рядом с {name} в тишине — физическое присутствие важно",
  "Встреть {name} объятием, когда он/она приходит домой",
  "При разговоре слегка коснись руки или плеча {name}",
  "Предложи {name} поваляться на диване рядом — без экранов",
  "Дай {name} ободряющее похлопывание в нужный момент",
  "Обними {name} неожиданно и нежно",
  "Держи {name} за руку в незнакомой или тревожной ситуации",
  "Устрой с {name} совместный отдых с физическим контактом — обнявшись смотреть кино",
  "Сделай лёгкий массаж головы {name}",
  "Просто будь физически рядом с {name} — иногда этого достаточно",
  "Обними {name} прежде чем сказать что-то важное"
]
```

- [ ] **Step 2: Write failing test for ideas_service**

Create `tests/test_ideas_service.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch
from bot.services.ideas_service import load_bank, pick_templates, personalize_with_claude

def test_load_bank_returns_list():
    ideas = load_bank("words_of_affirmation")
    assert isinstance(ideas, list)
    assert len(ideas) >= 15
    assert all("{name}" in idea for idea in ideas)

def test_pick_templates_excludes_sent():
    bank = ["idea A {name}", "idea B {name}", "idea C {name}", "idea D {name}"]
    sent = ["idea A {name}", "idea B {name}"]
    result = pick_templates(bank, sent, count=2)
    assert "idea A {name}" not in result
    assert "idea B {name}" not in result
    assert len(result) == 2

def test_pick_templates_resets_when_exhausted():
    bank = ["idea A {name}", "idea B {name}"]
    sent = ["idea A {name}", "idea B {name}"]
    result = pick_templates(bank, sent, count=2)
    assert len(result) == 2

@pytest.mark.asyncio
async def test_personalize_falls_back_on_error():
    templates = ["Напиши {name} письмо", "Обними {name}"]
    with patch("bot.services.ideas_service.anthropic_client") as mock_client:
        mock_client.messages.create = AsyncMock(side_effect=Exception("API error"))
        result = await personalize_with_claude("Маша", "words_of_affirmation", templates)
    assert result == [t.replace("{name}", "Маша") for t in templates]
```

- [ ] **Step 3: Run tests — verify they fail**

```bash
pytest tests/test_ideas_service.py -v
```

Expected: ImportError.

- [ ] **Step 4: Create `bot/services/ideas_service.py`**

```python
import json
import random
from pathlib import Path
from anthropic import AsyncAnthropic
from bot.config import config
from bot.models import LoveLanguage

LANGUAGE_NAMES_RU = {
    "words_of_affirmation": "Слова признания",
    "acts_of_service": "Помощь и забота",
    "receiving_gifts": "Подарки",
    "quality_time": "Качественное время",
    "physical_touch": "Прикосновения",
}

BANK_DIR = Path(__file__).parent.parent / "ideas"

anthropic_client = AsyncAnthropic(api_key=config.anthropic_api_key)

def load_bank(love_language: str) -> list[str]:
    path = BANK_DIR / f"{love_language}.json"
    with path.open(encoding="utf-8") as f:
        return json.load(f)

def pick_templates(bank: list[str], sent: list[str], count: int = 3) -> list[str]:
    available = [t for t in bank if t not in sent]
    if len(available) < count:
        available = bank  # reset cycle
    return random.sample(available, min(count, len(available)))

async def personalize_with_claude(
    name: str, love_language: str, templates: list[str]
) -> list[str]:
    language_name = LANGUAGE_NAMES_RU[love_language]
    numbered = "\n".join(f"{i+1}. {t.replace('{name}', name)}" for i, t in enumerate(templates))
    prompt = (
        f"Вот {len(templates)} идеи для проявления любви к {name} "
        f"через язык любви «{language_name}»:\n{numbered}\n\n"
        f"Сделай каждую идею чуть более живой и конкретной, упоминая имя {name}. "
        f"Сохрани суть каждой идеи. Верни только {len(templates)} улучшенных идеи, "
        f"пронумерованных 1-{len(templates)}, без лишних объяснений."
    )
    try:
        response = await anthropic_client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=400,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text
        lines = [line.strip() for line in text.strip().split("\n") if line.strip()]
        ideas = []
        for line in lines:
            if line[0].isdigit() and ". " in line:
                ideas.append(line.split(". ", 1)[1])
        if len(ideas) == len(templates):
            return ideas
        return [t.replace("{name}", name) for t in templates]
    except Exception:
        return [t.replace("{name}", name) for t in templates]

async def get_ideas_for_notification(
    name: str,
    love_language: str,
    sent_texts: list[str],
    count: int = 3,
) -> list[str]:
    bank = load_bank(love_language)
    templates = pick_templates(bank, sent_texts, count=count)
    return await personalize_with_claude(name, love_language, templates)
```

- [ ] **Step 5: Run tests — verify they pass**

```bash
pytest tests/test_ideas_service.py -v
```

Expected: 4 passed.

- [ ] **Step 6: Commit**

```bash
git add bot/ideas/ bot/services/ideas_service.py tests/test_ideas_service.py
git commit -m "feat: ideas bank and Claude personalization service"
```

---

## Task 9: /add Person Handler — Manual Love Language

**Files:**
- Create: `bot/handlers/add_person.py`
- Modify: `bot/handlers/__init__.py`

- [ ] **Step 1: Create `bot/handlers/add_person.py`**

This handler implements a multi-step FSM:
1. Ask for name
2. Ask: manual or quiz
3. If manual: show 5-language multiselect → confirm active ones → rank by priority
4. Ask: smart schedule or manual days
5. Confirm and save

```python
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
)
from bot.database import get_session
from bot.models import LoveLanguage, LANGUAGE_NAMES
from bot.services.person_service import create_person, add_love_language
from bot.services.quiz_service import QUIZ_QUESTIONS

router = Router()

class AddPersonStates(StatesGroup):
    waiting_for_name = State()
    choosing_method = State()          # manual or quiz
    selecting_languages = State()      # multiselect (manual path)
    ranking_languages = State()        # assign priorities (manual path)
    choosing_schedule_mode = State()   # smart or manual days
    waiting_for_manual_days = State()  # only if manual schedule

def method_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Указать вручную", callback_data="method:manual")],
        [InlineKeyboardButton(text="🧩 Пройти тест", callback_data="method:quiz")],
    ])

def languages_keyboard(selected: list[str]) -> InlineKeyboardMarkup:
    buttons = []
    for lang in LoveLanguage:
        mark = "✅" if lang.value in selected else "◻️"
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {LANGUAGE_NAMES[lang]}",
            callback_data=f"lang_toggle:{lang.value}"
        )])
    buttons.append([InlineKeyboardButton(text="➡️ Продолжить", callback_data="lang_done")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def schedule_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧠 Умное расписание", callback_data="sched:smart")],
        [InlineKeyboardButton(text="⚙️ Указать дни вручную", callback_data="sched:manual")],
    ])

@router.message(Command("add"))
async def cmd_add(message: Message, state: FSMContext) -> None:
    await state.set_state(AddPersonStates.waiting_for_name)
    await message.answer("Как зовут этого человека?")

@router.message(AddPersonStates.waiting_for_name)
async def got_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not name or len(name) > 100:
        await message.answer("Имя должно быть от 1 до 100 символов. Попробуй ещё раз:")
        return
    await state.update_data(name=name)
    await state.set_state(AddPersonStates.choosing_method)
    await message.answer(
        f"Как определим языки любви для {name}?",
        reply_markup=method_keyboard()
    )

@router.callback_query(AddPersonStates.choosing_method, F.data == "method:manual")
async def choose_manual(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(selected_langs=[])
    await state.set_state(AddPersonStates.selecting_languages)
    await callback.message.edit_text(
        "Выбери языки любви, которые откликаются для этого человека.\n"
        "Можно выбрать несколько:",
        reply_markup=languages_keyboard([])
    )

@router.callback_query(AddPersonStates.choosing_method, F.data == "method:quiz")
async def choose_quiz(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    await state.update_data(quiz_step=0, quiz_answers={})
    await state.set_state("QuizStates:answering")
    q = QUIZ_QUESTIONS[0]
    name = data["name"]
    text = q["text"].replace("{name}", name)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=q["a"][0], callback_data="quiz:a")],
        [InlineKeyboardButton(text=q["b"][0], callback_data="quiz:b")],
    ])
    await callback.message.edit_text(f"Вопрос 1/10\n\n{text}", reply_markup=kb)

@router.callback_query(AddPersonStates.selecting_languages, F.data.startswith("lang_toggle:"))
async def toggle_language(callback: CallbackQuery, state: FSMContext) -> None:
    lang = callback.data.split(":")[1]
    data = await state.get_data()
    selected = data.get("selected_langs", [])
    if lang in selected:
        selected.remove(lang)
    else:
        selected.append(lang)
    await state.update_data(selected_langs=selected)
    await callback.message.edit_reply_markup(reply_markup=languages_keyboard(selected))

@router.callback_query(AddPersonStates.selecting_languages, F.data == "lang_done")
async def languages_done(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    selected = data.get("selected_langs", [])
    if not selected:
        await callback.answer("Выбери хотя бы один язык любви", show_alert=True)
        return
    await state.update_data(ranking_queue=list(selected), ranked=[])
    await state.set_state(AddPersonStates.ranking_languages)
    name = data["name"]
    lang_name = LANGUAGE_NAMES[LoveLanguage(selected[0])]
    await callback.message.edit_text(
        f"Расставим приоритеты для {name}.\n\n"
        f"Насколько важен язык «{lang_name}»?",
        reply_markup=_priority_keyboard(LoveLanguage(selected[0]))
    )

def _priority_keyboard(lang: LoveLanguage) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=f"{'⭐' * i} Приоритет {i}", callback_data=f"prio:{lang.value}:{i}")]
        for i in range(1, 6)
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)

@router.callback_query(AddPersonStates.ranking_languages, F.data.startswith("prio:"))
async def set_priority(callback: CallbackQuery, state: FSMContext) -> None:
    _, lang_value, prio_str = callback.data.split(":")
    priority = int(prio_str)
    data = await state.get_data()
    ranked = data.get("ranked", [])
    ranked.append((lang_value, priority))
    queue = data["ranking_queue"][1:]
    await state.update_data(ranked=ranked, ranking_queue=queue)
    if queue:
        next_lang = LoveLanguage(queue[0])
        lang_name = LANGUAGE_NAMES[next_lang]
        data2 = await state.get_data()
        await callback.message.edit_text(
            f"Насколько важен язык «{lang_name}»?",
            reply_markup=_priority_keyboard(next_lang)
        )
    else:
        await state.set_state(AddPersonStates.choosing_schedule_mode)
        await callback.message.edit_text(
            "Как настроить расписание уведомлений?",
            reply_markup=schedule_keyboard()
        )

@router.callback_query(AddPersonStates.choosing_schedule_mode, F.data == "sched:smart")
async def sched_smart(callback: CallbackQuery, state: FSMContext) -> None:
    await _save_person(callback, state, smart_mode=True, manual_days=None)

@router.callback_query(AddPersonStates.choosing_schedule_mode, F.data == "sched:manual")
async def sched_manual_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddPersonStates.waiting_for_manual_days)
    await callback.message.edit_text(
        "Через сколько дней напоминать?\n"
        "Введи одно число для всех языков (например: 7)"
    )

@router.message(AddPersonStates.waiting_for_manual_days)
async def got_manual_days(message: Message, state: FSMContext) -> None:
    try:
        days = float(message.text.strip())
        if days <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введи положительное число (например: 7)")
        return
    await _save_person_msg(message, state, smart_mode=False, manual_days=days)

async def _save_person(callback: CallbackQuery, state: FSMContext, smart_mode: bool, manual_days: float | None) -> None:
    data = await state.get_data()
    async for session in get_session():
        person = await create_person(session, user_id=callback.from_user.id, name=data["name"])
        for lang_value, priority in data["ranked"]:
            await add_love_language(
                session, person.id, LoveLanguage(lang_value), priority,
                smart_mode=smart_mode, manual_days=manual_days
            )
    await state.clear()
    lines = [f"  {LANGUAGE_NAMES[LoveLanguage(lv)]} — приоритет {p}" for lv, p in data["ranked"]]
    await callback.message.edit_text(
        f"✅ {data['name']} добавлен(а)!\n\n" + "\n".join(lines) +
        "\n\nУведомления настроены. Посмотреть список: /list"
    )

async def _save_person_msg(message: Message, state: FSMContext, smart_mode: bool, manual_days: float | None) -> None:
    data = await state.get_data()
    async for session in get_session():
        person = await create_person(session, user_id=message.from_user.id, name=data["name"])
        for lang_value, priority in data["ranked"]:
            await add_love_language(
                session, person.id, LoveLanguage(lang_value), priority,
                smart_mode=smart_mode, manual_days=manual_days
            )
    await state.clear()
    await message.answer(f"✅ {data['name']} добавлен(а)! Посмотреть список: /list")
```

- [ ] **Step 2: Update `bot/handlers/__init__.py`**

```python
from aiogram import Router
from bot.handlers import start, add_person

router = Router()
router.include_router(start.router)
router.include_router(add_person.router)
```

- [ ] **Step 3: Commit**

```bash
git add bot/handlers/add_person.py bot/handlers/__init__.py
git commit -m "feat: /add person handler with manual love language selection"
```

---

## Task 10: Quiz Handler (FSM)

**Files:**
- Create: `bot/handlers/quiz.py`
- Modify: `bot/handlers/__init__.py`

- [ ] **Step 1: Create `bot/handlers/quiz.py`**

```python
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from bot.database import get_session
from bot.models import LoveLanguage, LANGUAGE_NAMES
from bot.services.quiz_service import QUIZ_QUESTIONS, score_answers, rank_languages
from bot.services.person_service import create_person, add_love_language

router = Router()

class QuizStates(StatesGroup):
    answering = State()
    confirming_results = State()
    adjusting_active = State()
    choosing_schedule_mode = State()

def _quiz_keyboard(question: dict, name: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=question["a"][0], callback_data="quiz:a")],
        [InlineKeyboardButton(text=question["b"][0], callback_data="quiz:b")],
    ])

def _results_keyboard(ranked: list, active: list[str]) -> InlineKeyboardMarkup:
    buttons = []
    for lang_value, score in ranked:
        if score == 0:
            continue
        mark = "✅" if lang_value in active else "◻️"
        name = LANGUAGE_NAMES[LoveLanguage(lang_value)]
        buttons.append([InlineKeyboardButton(
            text=f"{mark} {name} ({score} бал.)",
            callback_data=f"quiz_toggle:{lang_value}"
        )])
    buttons.append([InlineKeyboardButton(text="➡️ Подтвердить", callback_data="quiz_confirm")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def _schedule_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🧠 Умное расписание", callback_data="qsched:smart")],
        [InlineKeyboardButton(text="⚙️ Указать дни вручную", callback_data="qsched:manual")],
    ])

@router.callback_query(QuizStates.answering, F.data.startswith("quiz:"))
async def quiz_answer(callback: CallbackQuery, state: FSMContext) -> None:
    choice = callback.data.split(":")[1]
    data = await state.get_data()
    step = data.get("quiz_step", 0)
    answers = data.get("quiz_answers", {})
    answers[step] = choice
    step += 1
    await state.update_data(quiz_step=step, quiz_answers=answers)

    if step < len(QUIZ_QUESTIONS):
        q = QUIZ_QUESTIONS[step]
        name = data["name"]
        text = q["text"].replace("{name}", name)
        kb = _quiz_keyboard(q, name)
        await callback.message.edit_text(f"Вопрос {step+1}/10\n\n{text}", reply_markup=kb)
    else:
        scores = score_answers(answers)
        ranked = rank_languages(scores)
        active = [lang for lang, score in ranked if score > 0]
        await state.update_data(ranked=ranked, active_langs=active)
        await state.set_state(QuizStates.confirming_results)

        name = data["name"]
        lines = []
        for lang_value, score in ranked:
            emoji = "✅" if score > 0 else "⬜"
            lines.append(f"{emoji} {LANGUAGE_NAMES[LoveLanguage(lang_value)]} — {score} бал.")
        result_text = "\n".join(lines)
        await callback.message.edit_text(
            f"Результат теста для {name}:\n\n{result_text}\n\n"
            "Отметь галочками языки, которые действительно откликаются.\n"
            "Языки с нулём уже сняты:",
            reply_markup=_results_keyboard(ranked, active)
        )

@router.callback_query(QuizStates.confirming_results, F.data.startswith("quiz_toggle:"))
async def quiz_toggle(callback: CallbackQuery, state: FSMContext) -> None:
    lang = callback.data.split(":")[1]
    data = await state.get_data()
    active = data.get("active_langs", [])
    if lang in active:
        active.remove(lang)
    else:
        active.append(lang)
    await state.update_data(active_langs=active)
    await callback.message.edit_reply_markup(
        reply_markup=_results_keyboard(data["ranked"], active)
    )

@router.callback_query(QuizStates.confirming_results, F.data == "quiz_confirm")
async def quiz_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    if not data.get("active_langs"):
        await callback.answer("Выбери хотя бы один язык", show_alert=True)
        return
    await state.set_state(QuizStates.choosing_schedule_mode)
    await callback.message.edit_text(
        "Как настроить расписание уведомлений?",
        reply_markup=_schedule_keyboard()
    )

@router.callback_query(QuizStates.choosing_schedule_mode, F.data.startswith("qsched:"))
async def quiz_schedule(callback: CallbackQuery, state: FSMContext) -> None:
    smart = callback.data.endswith("smart")
    data = await state.get_data()
    ranked = data["ranked"]
    active_langs = set(data["active_langs"])

    async for session in get_session():
        person = await create_person(session, user_id=callback.from_user.id, name=data["name"])
        priority = 1
        for lang_value, score in ranked:
            if lang_value in active_langs:
                await add_love_language(
                    session, person.id, LoveLanguage(lang_value),
                    priority=priority, smart_mode=smart
                )
                priority += 1

    await state.clear()
    await callback.message.edit_text(
        f"✅ {data['name']} добавлен(а) по результатам теста!\n\n"
        "Посмотреть список: /list"
    )
```

- [ ] **Step 2: Update `bot/handlers/__init__.py`**

```python
from aiogram import Router
from bot.handlers import start, add_person, quiz

router = Router()
router.include_router(start.router)
router.include_router(add_person.router)
router.include_router(quiz.router)
```

- [ ] **Step 3: Commit**

```bash
git add bot/handlers/quiz.py bot/handlers/__init__.py
git commit -m "feat: quiz FSM handler with result confirmation"
```

---

## Task 11: Celery Setup & Notification Tasks

**Files:**
- Create: `bot/tasks/__init__.py`
- Create: `bot/tasks/celery_app.py`
- Create: `bot/tasks/check_and_dispatch.py`
- Create: `bot/tasks/send_notification.py`
- Create: `bot/tasks/send_scheduled_idea.py`

- [ ] **Step 1: Create `bot/tasks/__init__.py`** (empty)

- [ ] **Step 2: Create `bot/tasks/celery_app.py`**

```python
from celery import Celery
from bot.config import config

celery = Celery("lovebot", broker=config.redis_url, backend=config.redis_url)

celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "check-notifications": {
            "task": "bot.tasks.check_and_dispatch.check_and_dispatch",
            "schedule": 60.0,
        },
    },
)

celery.autodiscover_tasks(["bot.tasks"])
```

- [ ] **Step 3: Create `bot/tasks/check_and_dispatch.py`**

```python
import asyncio
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from bot.config import config
from bot.models import NotificationSettings, CustomIdea
from bot.tasks.celery_app import celery

_engine = create_async_engine(config.database_url, pool_pre_ping=True)
_SessionFactory = sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)

@celery.task(name="bot.tasks.check_and_dispatch.check_and_dispatch")
def check_and_dispatch() -> None:
    asyncio.run(_run())

async def _run() -> None:
    async with _SessionFactory() as session:
        now = datetime.now(timezone.utc)

        result = await session.execute(
            select(NotificationSettings).where(
                NotificationSettings.next_send_at <= now,
                NotificationSettings.is_active.is_(True),
            )
        )
        for ns in result.scalars():
            from bot.tasks.send_notification import send_regular_notification
            send_regular_notification.delay(ns.id)

        result2 = await session.execute(
            select(CustomIdea).where(
                CustomIdea.scheduled_for <= now,
                CustomIdea.scheduled_for.isnot(None),
                CustomIdea.is_done.is_(False),
            )
        )
        for ci in result2.scalars():
            from bot.tasks.send_scheduled_idea import send_scheduled_idea
            send_scheduled_idea.delay(ci.id)
```

- [ ] **Step 4: Create `bot/tasks/send_notification.py`**

```python
import asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker, selectinload
from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from bot.config import config
from bot.models import NotificationSettings, PersonLoveLanguage, SentIdea, CustomIdea, LANGUAGE_NAMES
from bot.services.ideas_service import get_ideas_for_notification
from bot.tasks.celery_app import celery

_engine = create_async_engine(config.database_url, pool_pre_ping=True)
_SessionFactory = sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)

@celery.task(
    name="bot.tasks.send_notification.send_regular_notification",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_regular_notification(self, ns_id: str) -> None:
    try:
        asyncio.run(_send(ns_id))
    except Exception as exc:
        raise self.retry(exc=exc)

async def _send(ns_id: str) -> None:
    async with _SessionFactory() as session:
        result = await session.execute(
            select(NotificationSettings)
            .where(NotificationSettings.id == ns_id)
            .options(
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.person)
                .selectinload("user"),
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.sent_ideas),
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.custom_ideas),
            )
        )
        ns = result.scalar_one_or_none()
        if not ns:
            return

        pll = ns.person_love_language
        person = pll.person
        user = person.user
        if not user.is_active:
            return

        pending_custom = [ci for ci in pll.custom_ideas if not ci.is_done and ci.scheduled_for is None]
        sent_texts = [si.idea_text for si in pll.sent_ideas]

        ai_count = max(0, 3 - len(pending_custom))
        ai_ideas = []
        if ai_count > 0:
            ai_ideas = await get_ideas_for_notification(
                person.name, pll.love_language.value, sent_texts, count=ai_count
            )

        custom_texts = [ci.text for ci in pending_custom[:3]]
        all_ideas = custom_texts + ai_ideas

        lang_name = LANGUAGE_NAMES[pll.love_language]
        ideas_text = "\n".join(f"{i+1}. {idea}" for i, idea in enumerate(all_ideas))
        text = (
            f"💝 Время позаботиться о {person.name}!\n"
            f"Язык любви: {lang_name}\n\n"
            f"{ideas_text}"
        )

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Сделано", callback_data=f"notif:done:{ns_id}")],
            [InlineKeyboardButton(text="⏰ Напомнить завтра", callback_data=f"notif:snooze:{ns_id}")],
            [InlineKeyboardButton(text="🔄 Другие идеи", callback_data=f"notif:more:{ns_id}")],
        ])

        bot = Bot(token=config.bot_token)
        try:
            await bot.send_message(chat_id=user.telegram_id, text=text, reply_markup=kb)
        finally:
            await bot.session.close()

        from datetime import datetime, timezone
        ns.last_sent_at = datetime.now(timezone.utc)
        from bot.services.notification_service import compute_next_send_at
        ns.next_send_at = compute_next_send_at(datetime.now(timezone.utc), ns.frequency_days)

        for idea in ai_ideas:
            session.add(SentIdea(person_love_language_id=pll.id, idea_text=idea))

        await session.commit()
```

- [ ] **Step 5: Create `bot/tasks/send_scheduled_idea.py`**

```python
import asyncio
from datetime import datetime, timezone, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker, selectinload
from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from bot.config import config
from bot.models import CustomIdea, PersonLoveLanguage, LANGUAGE_NAMES
from bot.tasks.celery_app import celery

_engine = create_async_engine(config.database_url, pool_pre_ping=True)
_SessionFactory = sessionmaker(_engine, class_=AsyncSession, expire_on_commit=False)

@celery.task(
    name="bot.tasks.send_scheduled_idea.send_scheduled_idea",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_scheduled_idea(self, ci_id: str) -> None:
    try:
        asyncio.run(_send(ci_id))
    except Exception as exc:
        raise self.retry(exc=exc)

async def _send(ci_id: str) -> None:
    async with _SessionFactory() as session:
        result = await session.execute(
            select(CustomIdea)
            .where(CustomIdea.id == ci_id)
            .options(
                selectinload(CustomIdea.person_love_language)
                .selectinload(PersonLoveLanguage.person)
                .selectinload("user")
            )
        )
        ci = result.scalar_one_or_none()
        if not ci or ci.is_done:
            return

        pll = ci.person_love_language
        person = pll.person
        user = person.user
        if not user.is_active:
            return

        lang_name = LANGUAGE_NAMES[pll.love_language]
        text = (
            f"💡 Запланированная идея для {person.name}!\n"
            f"Язык любви: {lang_name}\n\n"
            f"{ci.text}"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Сделано", callback_data=f"ci:done:{ci_id}")],
            [InlineKeyboardButton(text="⏰ Напомнить завтра", callback_data=f"ci:snooze:{ci_id}")],
        ])

        bot = Bot(token=config.bot_token)
        try:
            await bot.send_message(chat_id=user.telegram_id, text=text, reply_markup=kb)
        finally:
            await bot.session.close()
```

- [ ] **Step 6: Commit**

```bash
git add bot/tasks/
git commit -m "feat: Celery setup, Beat dispatcher, notification tasks"
```

---

## Task 12: Notification Callback Handlers

**Files:**
- Create: `bot/handlers/notifications.py`
- Modify: `bot/handlers/__init__.py`

- [ ] **Step 1: Create `bot/handlers/notifications.py`**

```python
from datetime import datetime, timezone, timedelta
from aiogram import Router, F
from aiogram.types import CallbackQuery
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from bot.database import get_session
from bot.models import NotificationSettings, CustomIdea, PersonLoveLanguage, SentIdea, LANGUAGE_NAMES
from bot.services.notification_service import advance_schedule, snooze_schedule
from bot.services.ideas_service import get_ideas_for_notification
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

router = Router()

@router.callback_query(F.data.startswith("notif:done:"))
async def notif_done(callback: CallbackQuery) -> None:
    ns_id = callback.data.split(":")[-1]
    async for session in get_session():
        await advance_schedule(session, ns_id)
    await callback.message.edit_text(callback.message.text + "\n\n✅ Отлично! Следующее напоминание придёт по расписанию.")

@router.callback_query(F.data.startswith("notif:snooze:"))
async def notif_snooze(callback: CallbackQuery) -> None:
    ns_id = callback.data.split(":")[-1]
    async for session in get_session():
        await snooze_schedule(session, ns_id, days=1.0)
    await callback.message.edit_text(callback.message.text + "\n\n⏰ Напомню завтра!")

@router.callback_query(F.data.startswith("notif:more:"))
async def notif_more(callback: CallbackQuery) -> None:
    ns_id = callback.data.split(":")[-1]
    async for session in get_session():
        result = await session.execute(
            select(NotificationSettings)
            .where(NotificationSettings.id == ns_id)
            .options(
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.person),
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.sent_ideas),
            )
        )
        ns = result.scalar_one()
        pll = ns.person_love_language
        person = pll.person
        sent_texts = [si.idea_text for si in pll.sent_ideas]
        new_ideas = await get_ideas_for_notification(
            person.name, pll.love_language.value, sent_texts, count=3
        )
        lang_name = LANGUAGE_NAMES[pll.love_language]
        ideas_text = "\n".join(f"{i+1}. {idea}" for i, idea in enumerate(new_ideas))
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Сделано", callback_data=f"notif:done:{ns_id}")],
            [InlineKeyboardButton(text="⏰ Напомнить завтра", callback_data=f"notif:snooze:{ns_id}")],
            [InlineKeyboardButton(text="🔄 Другие идеи", callback_data=f"notif:more:{ns_id}")],
        ])
        await callback.message.edit_text(
            f"💝 Другие идеи для {person.name}!\nЯзык любви: {lang_name}\n\n{ideas_text}",
            reply_markup=kb
        )

@router.callback_query(F.data.startswith("ci:done:"))
async def ci_done(callback: CallbackQuery) -> None:
    ci_id = callback.data.split(":")[-1]
    async for session in get_session():
        result = await session.execute(select(CustomIdea).where(CustomIdea.id == ci_id))
        ci = result.scalar_one()
        ci.is_done = True
        await session.commit()
    await callback.message.edit_text(callback.message.text + "\n\n✅ Отмечено как выполненное!")

@router.callback_query(F.data.startswith("ci:snooze:"))
async def ci_snooze(callback: CallbackQuery) -> None:
    ci_id = callback.data.split(":")[-1]
    async for session in get_session():
        result = await session.execute(select(CustomIdea).where(CustomIdea.id == ci_id))
        ci = result.scalar_one()
        ci.scheduled_for = datetime.now(timezone.utc) + timedelta(days=1)
        await session.commit()
    await callback.message.edit_text(callback.message.text + "\n\n⏰ Напомню завтра!")
```

- [ ] **Step 2: Update `bot/handlers/__init__.py`**

```python
from aiogram import Router
from bot.handlers import start, add_person, quiz, notifications

router = Router()
router.include_router(start.router)
router.include_router(add_person.router)
router.include_router(quiz.router)
router.include_router(notifications.router)
```

- [ ] **Step 3: Commit**

```bash
git add bot/handlers/notifications.py bot/handlers/__init__.py
git commit -m "feat: notification callback handlers (done/snooze/more)"
```

---

## Task 13: /add_idea Handler & Management Commands

**Files:**
- Create: `bot/handlers/add_idea.py`
- Create: `bot/handlers/management.py`
- Modify: `bot/handlers/__init__.py`

- [ ] **Step 1: Create `bot/handlers/add_idea.py`**

```python
from datetime import datetime, timezone, timedelta
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from bot.database import get_session
from bot.models import Person, PersonLoveLanguage, LoveLanguage, LANGUAGE_NAMES, CustomIdea

router = Router()

class AddIdeaStates(StatesGroup):
    choosing_person = State()
    choosing_language = State()
    writing_text = State()
    choosing_timing = State()
    writing_date = State()

@router.message(Command("add_idea"))
async def cmd_add_idea(message: Message, state: FSMContext) -> None:
    async for session in get_session():
        result = await session.execute(
            select(Person)
            .where(Person.user_id == message.from_user.id)
            .options(selectinload(Person.love_languages))
        )
        people = list(result.scalars())
    if not people:
        await message.answer("Сначала добавь человека командой /add")
        return
    buttons = [[InlineKeyboardButton(text=p.name, callback_data=f"idea_person:{p.id}")] for p in people]
    await state.set_state(AddIdeaStates.choosing_person)
    await message.answer("Для кого добавить идею?", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))

@router.callback_query(AddIdeaStates.choosing_person, F.data.startswith("idea_person:"))
async def idea_choose_person(callback: CallbackQuery, state: FSMContext) -> None:
    person_id = callback.data.split(":")[1]
    async for session in get_session():
        result = await session.execute(
            select(Person).where(Person.id == person_id).options(selectinload(Person.love_languages))
        )
        person = result.scalar_one()
    await state.update_data(person_id=person_id, person_name=person.name)
    active = [pll for pll in person.love_languages if pll.is_active]
    buttons = [
        [InlineKeyboardButton(
            text=LANGUAGE_NAMES[LoveLanguage(pll.love_language)],
            callback_data=f"idea_lang:{pll.id}"
        )]
        for pll in active
    ]
    await state.set_state(AddIdeaStates.choosing_language)
    await callback.message.edit_text(
        f"Какой язык любви для {person.name}?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )

@router.callback_query(AddIdeaStates.choosing_language, F.data.startswith("idea_lang:"))
async def idea_choose_language(callback: CallbackQuery, state: FSMContext) -> None:
    pll_id = callback.data.split(":")[1]
    await state.update_data(pll_id=pll_id)
    await state.set_state(AddIdeaStates.writing_text)
    await callback.message.edit_text("Напиши идею — что нужно сделать для этого человека:")

@router.message(AddIdeaStates.writing_text)
async def idea_got_text(message: Message, state: FSMContext) -> None:
    await state.update_data(idea_text=message.text.strip())
    await state.set_state(AddIdeaStates.choosing_timing)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 На конкретную дату", callback_data="idea_timing:date")],
        [InlineKeyboardButton(text="♾ Без срока (всегда в топе)", callback_data="idea_timing:always")],
    ])
    await message.answer("Когда напомнить?", reply_markup=kb)

@router.callback_query(AddIdeaStates.choosing_timing, F.data == "idea_timing:always")
async def idea_timing_always(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    async for session in get_session():
        ci = CustomIdea(
            person_love_language_id=data["pll_id"],
            text=data["idea_text"],
            scheduled_for=None,
        )
        session.add(ci)
        await session.commit()
    await state.clear()
    await callback.message.edit_text(
        f"✅ Идея добавлена! Она будет появляться первой в следующих уведомлениях для {data['person_name']}."
    )

@router.callback_query(AddIdeaStates.choosing_timing, F.data == "idea_timing:date")
async def idea_timing_date_prompt(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AddIdeaStates.writing_date)
    await callback.message.edit_text(
        "Введи дату в формате ДД.ММ.ГГГГ (например: 15.05.2026):"
    )

@router.message(AddIdeaStates.writing_date)
async def idea_got_date(message: Message, state: FSMContext) -> None:
    try:
        dt = datetime.strptime(message.text.strip(), "%d.%m.%Y").replace(tzinfo=timezone.utc)
    except ValueError:
        await message.answer("Неверный формат. Введи дату как ДД.ММ.ГГГГ (например: 15.05.2026):")
        return
    data = await state.get_data()
    async for session in get_session():
        ci = CustomIdea(
            person_love_language_id=data["pll_id"],
            text=data["idea_text"],
            scheduled_for=dt,
        )
        session.add(ci)
        await session.commit()
    await state.clear()
    await message.answer(
        f"✅ Идея сохранена! Напомню {message.text.strip()} для {data['person_name']}."
    )
```

- [ ] **Step 2: Create `bot/handlers/management.py`**

```python
from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from bot.database import get_session
from bot.models import (Person, PersonLoveLanguage, LoveLanguage, LANGUAGE_NAMES,
                         NotificationSettings, CustomIdea)
from bot.services.person_service import delete_person, set_notifications_active, get_user_people

router = Router()

@router.message(Command("list"))
async def cmd_list(message: Message) -> None:
    async for session in get_session():
        people = await get_user_people(session, message.from_user.id)
    if not people:
        await message.answer("Список пуст. Добавь первого человека командой /add")
        return
    lines = []
    for person in people:
        lines.append(f"👤 *{person.name}*")
        for pll in sorted(person.love_languages, key=lambda x: x.priority):
            if not pll.is_active:
                continue
            ns = pll.notification_settings
            lang_name = LANGUAGE_NAMES[LoveLanguage(pll.love_language)]
            next_dt = ns.next_send_at.strftime("%d.%m") if ns and ns.next_send_at else "—"
            status = "🔕" if (ns and not ns.is_active) else ""
            lines.append(f"  {status}{lang_name} (приор. {pll.priority}) — след. {next_dt}")
    await message.answer("\n".join(lines), parse_mode="Markdown")

@router.message(Command("pause"))
async def cmd_pause(message: Message) -> None:
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Использование: /pause Имя")
        return
    name = args[1].strip()
    async for session in get_session():
        from bot.services.person_service import get_person_by_name
        person = await get_person_by_name(session, message.from_user.id, name)
        if not person:
            await message.answer(f"Человек «{name}» не найден.")
            return
        await set_notifications_active(session, person.id, is_active=False)
    await message.answer(f"🔕 Уведомления для {name} приостановлены. Возобновить: /resume {name}")

@router.message(Command("resume"))
async def cmd_resume(message: Message) -> None:
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Использование: /resume Имя")
        return
    name = args[1].strip()
    async for session in get_session():
        from bot.services.person_service import get_person_by_name
        person = await get_person_by_name(session, message.from_user.id, name)
        if not person:
            await message.answer(f"Человек «{name}» не найден.")
            return
        await set_notifications_active(session, person.id, is_active=True)
    await message.answer(f"🔔 Уведомления для {name} возобновлены.")

@router.message(Command("delete"))
async def cmd_delete(message: Message) -> None:
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Использование: /delete Имя")
        return
    name = args[1].strip()
    async for session in get_session():
        from bot.services.person_service import get_person_by_name
        person = await get_person_by_name(session, message.from_user.id, name)
        if not person:
            await message.answer(f"Человек «{name}» не найден.")
            return
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"del_confirm:{person.id}:{name}"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="del_cancel"),
        ]])
        await message.answer(f"Удалить {name} и все его/её данные?", reply_markup=kb)

@router.callback_query(F.data.startswith("del_confirm:"))
async def del_confirm(callback: CallbackQuery) -> None:
    _, person_id, name = callback.data.split(":", 2)
    async for session in get_session():
        await delete_person(session, person_id)
    await callback.message.edit_text(f"🗑 {name} удалён(а).")

@router.callback_query(F.data == "del_cancel")
async def del_cancel(callback: CallbackQuery) -> None:
    await callback.message.edit_text("Отменено.")

@router.message(Command("ideas"))
async def cmd_ideas(message: Message) -> None:
    async for session in get_session():
        result = await session.execute(
            select(CustomIdea)
            .join(PersonLoveLanguage)
            .join(Person)
            .where(Person.user_id == message.from_user.id, CustomIdea.is_done.is_(False))
            .options(
                selectinload(CustomIdea.person_love_language)
                .selectinload(PersonLoveLanguage.person)
            )
            .order_by(CustomIdea.created_at)
        )
        ideas = list(result.scalars())
    if not ideas:
        await message.answer("Нет активных пользовательских идей. Добавить: /add_idea")
        return
    lines = []
    for i, ci in enumerate(ideas, 1):
        pll = ci.person_love_language
        person = pll.person
        timing = f"📅 {ci.scheduled_for.strftime('%d.%m.%Y')}" if ci.scheduled_for else "♾ Без срока"
        lines.append(f"{i}. *{person.name}* — {timing}\n   _{ci.text}_")
    buttons = [[
        InlineKeyboardButton(text=f"✅ #{i}", callback_data=f"idea_done:{ci.id}"),
        InlineKeyboardButton(text=f"🗑 #{i}", callback_data=f"idea_delete:{ci.id}"),
    ] for i, ci in enumerate(ideas, 1)]
    await message.answer(
        "Активные идеи:\n\n" + "\n\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="Markdown"
    )

@router.callback_query(F.data.startswith("idea_done:"))
async def idea_mark_done(callback: CallbackQuery) -> None:
    ci_id = callback.data.split(":")[1]
    async for session in get_session():
        result = await session.execute(select(CustomIdea).where(CustomIdea.id == ci_id))
        ci = result.scalar_one()
        ci.is_done = True
        await session.commit()
    await callback.answer("✅ Отмечено как выполненное")
    await callback.message.delete()

@router.callback_query(F.data.startswith("idea_delete:"))
async def idea_delete(callback: CallbackQuery) -> None:
    ci_id = callback.data.split(":")[1]
    async for session in get_session():
        result = await session.execute(select(CustomIdea).where(CustomIdea.id == ci_id))
        ci = result.scalar_one()
        await session.delete(ci)
        await session.commit()
    await callback.answer("🗑 Удалено")
    await callback.message.delete()
```

- [ ] **Step 3: Update `bot/handlers/__init__.py`**

```python
from aiogram import Router
from bot.handlers import start, add_person, quiz, notifications, add_idea, management

router = Router()
router.include_router(start.router)
router.include_router(add_person.router)
router.include_router(quiz.router)
router.include_router(notifications.router)
router.include_router(add_idea.router)
router.include_router(management.router)
```

- [ ] **Step 4: Commit**

```bash
git add bot/handlers/add_idea.py bot/handlers/management.py bot/handlers/__init__.py
git commit -m "feat: /add_idea handler and management commands"
```

---

## Task 14: nginx Configuration & Deployment

**Files:**
- Create: `nginx.conf`
- Create: `deploy.sh`

- [ ] **Step 1: Create `nginx.conf`**

```nginx
server {
    listen 80;
    server_name _;
    location /.well-known/acme-challenge/ {
        root /var/www/certbot;
    }
    location / {
        return 301 https://$host$request_uri;
    }
}

server {
    listen 443 ssl;
    server_name your-domain.com;

    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    location /webhook {
        proxy_pass http://bot:8080/webhook;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

- [ ] **Step 2: Create `deploy.sh`** (run on VPS once to bootstrap)

```bash
#!/bin/bash
set -e

# 1. Install Docker
curl -fsSL https://get.docker.com | sh
systemctl enable docker

# 2. Get SSL cert (replace YOUR_DOMAIN and YOUR_EMAIL)
docker run --rm \
  -v $(pwd)/certbot_conf:/etc/letsencrypt \
  -v $(pwd)/certbot_www:/var/www/certbot \
  -p 80:80 \
  certbot/certbot certonly --standalone \
  -d YOUR_DOMAIN --email YOUR_EMAIL --agree-tos --non-interactive

# 3. Start services
docker compose up -d

# 4. Run migrations
docker compose exec bot alembic upgrade head

# 5. Register webhook
BOT_TOKEN=$(grep BOT_TOKEN .env | cut -d= -f2)
WEBHOOK_URL=$(grep WEBHOOK_URL .env | cut -d= -f2)
WEBHOOK_SECRET=$(grep WEBHOOK_SECRET .env | cut -d= -f2)
curl -s "https://api.telegram.org/bot${BOT_TOKEN}/setWebhook" \
  -d "url=${WEBHOOK_URL}" \
  -d "secret_token=${WEBHOOK_SECRET}"

echo "Done! Bot is live."
```

```bash
chmod +x deploy.sh
```

- [ ] **Step 3: Verify docker compose config is valid**

```bash
docker compose config
```

Expected: valid YAML output with all 6 services.

- [ ] **Step 4: Run full stack locally and smoke-test**

```bash
cp .env.example .env
# Fill in BOT_TOKEN and ANTHROPIC_API_KEY in .env
# Set WEBHOOK_URL=https://placeholder for local test
docker compose up -d postgres redis
docker compose run --rm bot alembic upgrade head
docker compose up -d
docker compose ps
```

Expected: all services up and healthy.

- [ ] **Step 5: Commit**

```bash
git add nginx.conf deploy.sh
git commit -m "feat: nginx config and deploy script"
```

---

## Task 15: /edit Command & Relationship Fix

**Files:**
- Modify: `bot/handlers/management.py`
- Modify: `bot/tasks/send_notification.py`

- [ ] **Step 1: Fix `selectinload("user")` in `send_notification.py`** — replace string reference with typed attribute

Find this block in `_send()`:
```python
from bot.models import NotificationSettings, PersonLoveLanguage, SentIdea, CustomIdea, LANGUAGE_NAMES
```
Replace with:
```python
from bot.models import (NotificationSettings, PersonLoveLanguage, Person,
                        SentIdea, CustomIdea, LANGUAGE_NAMES)
```

Then in the `selectinload` chain replace `.selectinload("user")` with `.selectinload(Person.user)`:
```python
        result = await session.execute(
            select(NotificationSettings)
            .where(NotificationSettings.id == ns_id)
            .options(
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.person)
                .selectinload(Person.user),
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.sent_ideas),
                selectinload(NotificationSettings.person_love_language)
                .selectinload(PersonLoveLanguage.custom_ideas),
            )
        )
```

Do the same in `send_scheduled_idea.py`:
```python
from bot.models import CustomIdea, PersonLoveLanguage, Person, LANGUAGE_NAMES
```
```python
        result = await session.execute(
            select(CustomIdea)
            .where(CustomIdea.id == ci_id)
            .options(
                selectinload(CustomIdea.person_love_language)
                .selectinload(PersonLoveLanguage.person)
                .selectinload(Person.user)
            )
        )
```

- [ ] **Step 2: Mark shown custom ideas as done on ✅ Сделано**

In `bot/handlers/notifications.py`, replace `notif_done` handler:

```python
@router.callback_query(F.data.startswith("notif:done:"))
async def notif_done(callback: CallbackQuery) -> None:
    ns_id = callback.data.split(":")[-1]
    async for session in get_session():
        # Advance schedule
        await advance_schedule(session, ns_id)
        # Mark all non-scheduled pending custom ideas for this pll as done
        result = await session.execute(
            select(NotificationSettings)
            .where(NotificationSettings.id == ns_id)
        )
        ns = result.scalar_one()
        result2 = await session.execute(
            select(CustomIdea).where(
                CustomIdea.person_love_language_id == ns.person_love_language_id,
                CustomIdea.is_done.is_(False),
                CustomIdea.scheduled_for.is_(None),
            )
        )
        for ci in result2.scalars():
            ci.is_done = True
        await session.commit()
    await callback.message.edit_text(
        callback.message.text + "\n\n✅ Отлично! Следующее напоминание придёт по расписанию."
    )
```

- [ ] **Step 3: Add /edit command to `management.py`**

Append this to `bot/handlers/management.py`:

```python
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

class EditPersonStates(StatesGroup):
    choosing_person = State()
    choosing_field = State()
    writing_new_name = State()
    writing_new_days = State()

@router.message(Command("edit"))
async def cmd_edit(message: Message, state: FSMContext) -> None:
    async for session in get_session():
        result = await session.execute(
            select(Person).where(Person.user_id == message.from_user.id)
        )
        people = list(result.scalars())
    if not people:
        await message.answer("Список пуст. /add")
        return
    buttons = [[InlineKeyboardButton(text=p.name, callback_data=f"edit_p:{p.id}:{p.name}")] for p in people]
    await state.set_state(EditPersonStates.choosing_person)
    await message.answer("Кого редактировать?", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))

@router.callback_query(EditPersonStates.choosing_person, F.data.startswith("edit_p:"))
async def edit_choose_person(callback: CallbackQuery, state: FSMContext) -> None:
    _, person_id, name = callback.data.split(":", 2)
    await state.update_data(person_id=person_id, person_name=name)
    await state.set_state(EditPersonStates.choosing_field)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Переименовать", callback_data="edit_field:name")],
        [InlineKeyboardButton(text="🔔 Изменить частоту (дней)", callback_data="edit_field:days")],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data="edit_field:delete")],
    ])
    await callback.message.edit_text(f"Что изменить для {name}?", reply_markup=kb)

@router.callback_query(EditPersonStates.choosing_field, F.data == "edit_field:name")
async def edit_field_name(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EditPersonStates.writing_new_name)
    await callback.message.edit_text("Введи новое имя:")

@router.message(EditPersonStates.writing_new_name)
async def edit_got_name(message: Message, state: FSMContext) -> None:
    new_name = message.text.strip()
    if not new_name or len(new_name) > 100:
        await message.answer("Имя от 1 до 100 символов:")
        return
    data = await state.get_data()
    async for session in get_session():
        result = await session.execute(select(Person).where(Person.id == data["person_id"]))
        person = result.scalar_one()
        person.name = new_name
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Имя изменено на «{new_name}».")

@router.callback_query(EditPersonStates.choosing_field, F.data == "edit_field:days")
async def edit_field_days(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(EditPersonStates.writing_new_days)
    await callback.message.edit_text(
        "Введи новую частоту в днях (одно число для всех языков, например: 14):"
    )

@router.message(EditPersonStates.writing_new_days)
async def edit_got_days(message: Message, state: FSMContext) -> None:
    try:
        days = float(message.text.strip())
        if days <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Введи положительное число:")
        return
    data = await state.get_data()
    async for session in get_session():
        result = await session.execute(
            select(NotificationSettings)
            .join(PersonLoveLanguage)
            .where(PersonLoveLanguage.person_id == data["person_id"])
        )
        for ns in result.scalars():
            ns.frequency_days = days
            ns.smart_mode = False
        await session.commit()
    await state.clear()
    await message.answer(f"✅ Частота обновлена: каждые {days} дней.")

@router.callback_query(EditPersonStates.choosing_field, F.data == "edit_field:delete")
async def edit_field_delete(callback: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    async for session in get_session():
        await delete_person(session, data["person_id"])
    await callback.message.edit_text(f"🗑 {data['person_name']} удалён(а).")
```

- [ ] **Step 4: Commit**

```bash
git add bot/handlers/management.py bot/handlers/notifications.py bot/tasks/send_notification.py bot/tasks/send_scheduled_idea.py
git commit -m "fix: typed selectinload, /edit command, mark custom ideas done on ✅"
```

---

## Task 17: Run Full Test Suite

- [ ] **Step 1: Run all tests**

```bash
pytest tests/ -v
```

Expected output:
```
tests/test_user_service.py::test_get_or_create_user_creates_new PASSED
tests/test_user_service.py::test_get_or_create_user_returns_existing PASSED
tests/test_user_service.py::test_update_timezone PASSED
tests/test_notification_service.py::test_frequency_priority_1 PASSED
tests/test_notification_service.py::test_frequency_priority_3 PASSED
tests/test_notification_service.py::test_frequency_priority_5 PASSED
tests/test_notification_service.py::test_compute_next_send_at_adds_days PASSED
tests/test_quiz_service.py::test_quiz_has_10_questions PASSED
tests/test_quiz_service.py::test_each_language_appears_4_times PASSED
tests/test_quiz_service.py::test_score_answers_all_a PASSED
tests/test_quiz_service.py::test_rank_languages_orders_by_score PASSED
tests/test_ideas_service.py::test_load_bank_returns_list PASSED
tests/test_ideas_service.py::test_pick_templates_excludes_sent PASSED
tests/test_ideas_service.py::test_pick_templates_resets_when_exhausted PASSED
tests/test_ideas_service.py::test_personalize_falls_back_on_error PASSED

15 passed
```

- [ ] **Step 2: Fix any failures before proceeding**

- [ ] **Step 3: Final commit**

```bash
git add .
git commit -m "test: all tests passing"
```
