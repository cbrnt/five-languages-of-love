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
        if not isinstance(step, int) or not (0 <= step < len(QUIZ_QUESTIONS)):
            raise ValueError(f"Invalid quiz step: {step}")
        if choice not in ("a", "b"):
            raise ValueError(f"Invalid choice: {choice!r}")
        lang = QUIZ_QUESTIONS[step][choice][1]
        scores[lang.value] += 1
    return scores


def rank_languages(scores: dict[str, int]) -> list[tuple[str, int]]:
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)
