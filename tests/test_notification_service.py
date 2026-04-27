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
