"""Topic pages (/topics/<slug>), sitemap and answer feedback."""

import json
import re

import pytest
from fastapi.testclient import TestClient

from shloka import config
from shloka.answer.service import AnswerService
from shloka.api.app import create_app
from shloka.api.feedback import FeedbackLog
from shloka.api.ratelimit import RateLimiter
from shloka.api.topics import TOPIC_PAGES, TOPICS_BY_SLUG
from shloka.data.load import read_jsonl
from shloka.safety.bias import SENSITIVE_VERSES
from tests.test_answer_service import RECORDS, fake_search

DATA = config.PROCESSED_DIR / config.OUTPUT_FILENAME


def client(tmp_path=None, base_url=""):
    service = AnswerService(RECORDS, fake_search([("BG2.47", 0.9)]))
    log = FeedbackLog(tmp_path / "feedback.jsonl") if tmp_path else None
    return TestClient(create_app(service, rate_limit=RateLimiter(100, 60), feedback_log=log, base_url=base_url))


def test_topic_lists_avoid_sensitive_verses_and_repeats():
    assert len(TOPICS_BY_SLUG) == len(TOPIC_PAGES)
    for topic in TOPIC_PAGES:
        assert len(set(topic.verses)) == len(topic.verses), topic.slug
        assert not set(topic.verses) & set(SENSITIVE_VERSES), topic.slug


@pytest.mark.skipif(not DATA.exists(), reason="needs the built verse file (scripts/build_dataset.py)")
def test_topic_verses_are_krishnas_and_translated():
    service = AnswerService(read_jsonl(DATA), fake_search([]))
    for topic in TOPIC_PAGES:
        for verse_id in topic.verses:
            card = service.verse_card(verse_id)
            assert card["speaker"] == "Krishna", (topic.slug, verse_id)
            assert card["translation"], (topic.slug, verse_id)


def test_topic_page_renders_verses_as_escaped_html():
    r = client().get("/topics/worry-about-results")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "What the Bhagavad Gita says about worry about results" in r.text
    assert 'id="BG2.47"' in r.text and "spoken by Krishna" in r.text
    assert "<script" not in r.text


def test_unknown_topic_is_404_with_topic_list():
    r = client().get("/topics/nope")
    assert r.status_code == 404 and "/topics/anger" in r.text


def test_sitemap_and_robots_use_base_url():
    c = client(base_url="https://example.org")
    sitemap = c.get("/sitemap.xml").text
    assert "https://example.org/topics/anger" in sitemap
    assert "Sitemap: https://example.org/sitemap.xml" in c.get("/robots.txt").text


def test_feedback_stores_no_question_and_drops_unknown_verses(tmp_path):
    c = client(tmp_path)
    r = c.post("/api/feedback", json={"helpful": True, "verse_ids": ["BG2.47", "<script>"], "guidance_topic": None})
    assert r.status_code == 204
    rows = [json.loads(line) for line in (tmp_path / "feedback.jsonl").read_text().splitlines()]
    assert rows == [{"date": rows[0]["date"], "helpful": True, "answer_type": "answer",
                     "verse_ids": ["BG2.47"], "guidance_topic": None}]


def test_feedback_rejects_bad_body(tmp_path):
    c = client(tmp_path)
    assert c.post("/api/feedback", json={"verse_ids": []}).status_code == 400
    assert c.post("/api/feedback", json={"helpful": True, "verse_ids": ["BG1.1"] * 11}).status_code == 400


def test_pages_load_nothing_from_other_companies():
    """People write about their hardest moments here: opening a page must not tell anyone else about it."""
    web = config.PROJECT_ROOT / "web"
    pages = {p.name: p.read_text(encoding="utf-8") for pattern in ("*.html", "*.css", "*.js") for p in web.glob(pattern)}
    pages["topic page"] = client().get("/topics/anger").text
    assert len(pages) >= 5
    for name, text in pages.items():
        assert not re.search(r"(?:https?:)?//[\w-]+\.[\w.-]+", text), name
    for file in re.findall(r'url\("([^"]+)"\)', pages["fonts.css"]):
        assert (web / file).exists(), file
