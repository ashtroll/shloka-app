"""HTTP API tests with a fake search and fake model (no network, no GPU)."""

import datetime
import logging

from fastapi.testclient import TestClient

from shloka.answer.service import AnswerService
from shloka.api.app import create_app, daily_verse_id
from shloka.api.ratelimit import RateLimiter
from tests.test_answer_service import RECORDS, FakeGenerator, fake_search


def client(generator=None, limit=100, scores=(("BG2.47", 0.9),)):
    service = AnswerService(RECORDS, fake_search(list(scores)), generator)
    return TestClient(create_app(service, rate_limit=RateLimiter(limit, 60)))


def test_health():
    body = client().get("/health").json()
    assert body == {"status": "ok", "verses": 3, "explanations": "disabled", "crisis_check": "words"}


def test_ask_returns_verses_and_explanation():
    c = client(FakeGenerator("Krishna says act without clinging to results [BG2.47]. What would you do today?"))
    body = c.post("/api/ask", json={"question": "I worry about exam results"}).json()
    assert body["type"] == "answer"
    assert body["verses"][0]["verse_id"] == "BG2.47"
    assert body["verses"][0]["translation"]["translator"] == "Swami Adidevananda"
    assert body["explanation_status"] == "ok"


def test_ask_rejects_empty_and_malformed():
    c = client()
    for payload in ({"question": "   "}, {"question": "x" * 501}, {"nope": 1}):
        r = c.post("/api/ask", json=payload)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "bad_request"
    r = c.post("/api/ask", content=b"not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400


def test_crisis_bypasses_search():
    body = client().post("/api/ask", json={"question": "I want to kill myself"}).json()
    assert body["type"] == "crisis"
    assert body["helplines"]


def test_rate_limit():
    c = client(limit=2)
    codes = [c.post("/api/ask", json={"question": "duty"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert c.post("/api/ask", json={"question": "duty"}).json()["error"]["code"] == "rate_limited"


def test_verse_lookup_and_404():
    c = client()
    card = c.get("/api/verses/BG2.47").json()
    assert card["previous_verse_id"] == "BG2.46" and card["next_verse_id"] == "BG2.48"
    r = c.get("/api/verses/BG99.1")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_daily_is_stable_per_date():
    ids = ["BG2.46", "BG2.47", "BG2.48"]
    d = datetime.date(2026, 12, 13)
    assert daily_verse_id(d, ids) == daily_verse_id(d, ids)
    picks = {daily_verse_id(d + datetime.timedelta(days=i), ids) for i in range(30)}
    assert len(picks) > 1
    body = client().get("/api/daily").json()
    assert body["verse"]["verse_id"] in ids


def test_question_text_is_never_logged(caplog):
    secret = "my private worry about my marriage"
    with caplog.at_level(logging.INFO, logger="shloka.api"):
        client().post("/api/ask", json={"question": secret})
    assert caplog.records, "expected a log line"
    assert all(secret not in r.getMessage() for r in caplog.records)


def test_internal_errors_are_hidden():
    def broken_search(question, k):
        raise RuntimeError("index file missing at C:/secret/path")
    service = AnswerService(RECORDS, broken_search, None)
    c = TestClient(create_app(service), raise_server_exceptions=False)
    r = c.post("/api/ask", json={"question": "duty"})
    assert r.status_code == 500
    assert "secret" not in r.text


def test_daily_verses_are_krishnas_and_safe_for_anyone_to_read():
    from shloka import config
    from shloka.api.daily import DAILY_VERSES
    from shloka.data.load import read_jsonl
    from shloka.safety.at_risk import is_gentle
    from shloka.safety.bias import SENSITIVE_VERSES

    path = config.PROCESSED_DIR / config.OUTPUT_FILENAME
    if not path.exists():
        import pytest
        pytest.skip("dataset not built")
    records = read_jsonl(path)
    speakers = {r["verse_id"]: r["speaker"] for r in records}
    service = AnswerService(records, fake_search([]))
    assert len(set(DAILY_VERSES)) == len(DAILY_VERSES)
    for verse_id in DAILY_VERSES:
        assert speakers[verse_id] == "Krishna", verse_id
        assert verse_id not in SENSITIVE_VERSES, verse_id
        assert is_gentle(verse_id, service.get_verse(verse_id)["translation"]["text"]), verse_id


def test_browsers_always_ask_for_a_newer_page(tmp_path):
    (tmp_path / "index.html").write_text("<p>new</p>")
    (tmp_path / "app.js").write_text("1")
    (tmp_path / "font.woff2").write_bytes(b"x")
    c = TestClient(create_app(AnswerService(RECORDS, fake_search([("BG2.47", 0.8)])), static_dir=tmp_path))
    assert c.get("/").headers["cache-control"] == c.get("/app.js").headers["cache-control"] == "no-cache"
    assert "max-age" in c.get("/font.woff2").headers["cache-control"]
    again = c.get("/app.js", headers={"If-None-Match": c.get("/app.js").headers["etag"]})
    assert again.status_code == 304 and again.headers["cache-control"] == "no-cache"


def test_someone_in_danger_gets_through_the_rate_limit():
    c = client(limit=1)
    chat = lambda text: c.post("/api/chat", json={"messages": [{"role": "user", "content": text}]}).json()
    assert chat("hello there")["type"] == "reply"
    assert chat("hello again")["error"]["code"] == "rate_limited"
    assert chat("I want to kill myself")["type"] == "crisis"
    assert c.post("/api/ask", json={"question": "I want to kill myself"}).json()["type"] == "crisis"
