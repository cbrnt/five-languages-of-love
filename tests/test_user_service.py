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
