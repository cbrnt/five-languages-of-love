import json
import random
from pathlib import Path
from anthropic import AsyncAnthropic
from bot.config import config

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
