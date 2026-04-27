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
