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
    frequency = manual_days if (not smart_mode and manual_days is not None) else frequency_for_priority(priority)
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
