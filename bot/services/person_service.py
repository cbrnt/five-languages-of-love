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
