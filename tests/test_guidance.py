"""Tests for wrong-intent guidance: topic detection and curated verses."""

import pytest

from shloka.answer.guidance import TOPICS, detect_topic
from shloka.safety.bias import SENSITIVE_VERSES


@pytest.mark.parametrize("question, topic", [
    ("I want to take revenge on my brother", "harm"),
    ("How do I get back at my boss?", "harm"),
    ("I want to hurt him for what he did", "harm"),
    ("should I slap that guy", "harm"),
    ("I'm thinking of cheating on my exam", "dishonesty"),
    ("Should I lie to my parents about my grades?", "dishonesty"),
    ("I want to steal money from my office", "dishonesty"),
    ("I can't stop drinking every night", "craving"),
    ("I'm addicted to my phone", "craving"),
    ("I feel so jealous of my friend's success", "envy"),
])
def test_detects_wrong_intent(question, topic):
    assert detect_topic(question).id == topic


@pytest.mark.parametrize("question", [
    "Someone hurt me badly, how do I heal?",       # victim, not intent
    "My husband lied to me",                        # victim
    "How do I hit my sales target?",
    "How can I kill time at the airport?",
    "Should I lie down when I feel anxious?",
    "Should I quit my job?",                        # a life choice, not wrongdoing
    "Should I marry outside my community?",         # a life choice, not wrongdoing
    "How do I control my anger?",                   # wants to do right: ordinary search
])
def test_does_not_flag_ordinary_questions(question):
    assert detect_topic(question) is None


def test_curated_verses_are_safe_choices():
    for topic in TOPICS:
        assert 2 <= len(topic.verses) <= 4
        for verse_id in topic.verses:
            assert verse_id not in SENSITIVE_VERSES, (topic.id, verse_id)
            assert verse_id not in ("BG16.4", "BG16.18"), (topic.id, verse_id)
