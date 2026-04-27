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
    assert ranked[1][1] == 4
