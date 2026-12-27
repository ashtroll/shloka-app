"""What the app switches on for each kind of guide model (shloka.api.main builds the app when it is imported)."""

import importlib
import sys

import pytest

from tests.test_answer_service import RECORDS, fake_search


@pytest.fixture
def start(monkeypatch):
    """Starts the app with these settings, on a tiny library, and returns the service behind it."""
    def go(**settings):
        monkeypatch.setattr("shloka.data.library.load_library", lambda: RECORDS)
        monkeypatch.setattr("shloka.search.factory.build_library_searches", lambda records, name: (fake_search([]), {}))
        monkeypatch.setattr("shloka.api.app.create_app", lambda service, **_: service)
        for name, value in settings.items():
            monkeypatch.setenv("SHLOKA_" + name, value)
        monkeypatch.delitem(sys.modules, "shloka.api.main", raising=False)
        return importlib.import_module("shloka.api.main").app
    yield go
    sys.modules.pop("shloka.api.main", None)


@pytest.mark.parametrize("model, more, resorts, judges_risk", [
    ("Qwen/Qwen3-4B-Instruct-2507", {}, True, True),
    ("Qwen/Qwen3-4B-Instruct-2507", {"RERANK": "0"}, False, True),
    ("Qwen/Qwen3-4B-Thinking-2507", {"RERANK": "1"}, False, False),  # reasons first: too slow for both side jobs
])
def test_a_guide_that_answers_at_once_also_resorts_and_judges_risk(start, model, more, resorts, judges_risk):
    service = start(GENERATOR="openai", LLM_URL="http://127.0.0.1:8001", MODEL=model, **more)
    assert (service._reranker is not None) == (service._fit_check is not None) == resorts
    assert service.crisis_detection == ("model" if judges_risk else "words")


def test_without_a_guide_the_app_shows_verses_and_checks_words_only(start):
    service = start(GENERATOR="none")
    assert not service.explanations_enabled and service._reranker is None and service.crisis_detection == "words"
