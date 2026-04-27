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
