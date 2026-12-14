"""Server entry point. Run:  uvicorn shloka.api.main:app

Settings (environment variables):
  SHLOKA_SEARCH        search method name (default: semantic-bge)
  SHLOKA_MIN_SCORE     evidence-gate threshold (default: AnswerSettings.min_score)
  SHLOKA_GENERATOR     none | local | openai   (default: none -> verses only, no explanation)
  SHLOKA_MODEL         model name (local: HF id; openai: served model name)
  SHLOKA_4BIT          1 = load the local model in 4-bit (needs bitsandbytes; fits a 6 GB GPU)
  SHLOKA_MAX_NEW_TOKENS reply length limit for the local model (default 320, or 1536 for thinking models)
  SHLOKA_LLM_URL       base URL of OUR self-hosted OpenAI-compatible server (llama.cpp / vLLM / Ollama)
  SHLOKA_RATE_LIMIT    questions per minute per client (default: 20)
  SHLOKA_CORS_ORIGINS  comma-separated allowed origins (default: none; same-origin only)
  SHLOKA_WEB_DIR       folder with the frontend to serve at / (default: web/)
  SHLOKA_FEEDBACK_FILE where answer feedback is appended (default: data/feedback/feedback.jsonl)
  SHLOKA_LOG_REJECTED  1 = log the text of replies the checks reject (development only; never in production)
  SHLOKA_BASE_URL      public site URL for canonical links and the sitemap, e.g. https://example.org

Never point SHLOKA_LLM_URL at a third-party hosted LLM API (project decision D2).
"""

import logging
import os
from pathlib import Path

from shloka import config
from shloka.answer.generator import DEFAULT_LOCAL_MODEL, LocalTransformersGenerator, OpenAICompatibleGenerator
from shloka.answer.service import AnswerService, AnswerSettings
from shloka.api.app import create_app
from shloka.api.feedback import FeedbackLog
from shloka.api.ratelimit import RateLimiter
from shloka.data.library import load_library
from shloka.scriptures import BY_KEY
from shloka.search.factory import DEFAULT_SEARCH, build_scored_search


def build_generator(kind: str):
    if kind == "none":
        return None
    if kind == "local":
        return LocalTransformersGenerator(os.environ.get("SHLOKA_MODEL", DEFAULT_LOCAL_MODEL),
                                          max_new_tokens=int(os.environ.get("SHLOKA_MAX_NEW_TOKENS", "0")) or None,
                                          load_in_4bit=os.environ.get("SHLOKA_4BIT") == "1")
    if kind == "openai":
        return OpenAICompatibleGenerator(os.environ["SHLOKA_LLM_URL"], os.environ["SHLOKA_MODEL"])
    raise ValueError(f"unknown SHLOKA_GENERATOR {kind!r}")


def build_app():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    records = load_library()
    search_name = os.environ.get("SHLOKA_SEARCH", DEFAULT_SEARCH)
    by_default = [r for r in records if BY_KEY[r["scripture"]].searched_by_default]
    on_request = {
        key: build_scored_search([r for r in records if r["scripture"] == key], search_name)
        for key in dict.fromkeys(r["scripture"] for r in records) if not BY_KEY[key].searched_by_default
    }
    settings = AnswerSettings()
    if "SHLOKA_MIN_SCORE" in os.environ:
        settings = AnswerSettings(top_k=settings.top_k, min_score=float(os.environ["SHLOKA_MIN_SCORE"]),
                                  max_question_chars=settings.max_question_chars)
    service = AnswerService(
        records,
        build_scored_search(by_default, search_name),
        build_generator(os.environ.get("SHLOKA_GENERATOR", "none")),
        settings,
        scripture_searches=on_request,
    )
    origins = [o.strip() for o in os.environ.get("SHLOKA_CORS_ORIGINS", "").split(",") if o.strip()]
    web_dir = Path(os.environ.get("SHLOKA_WEB_DIR", config.PROJECT_ROOT / "web"))
    return create_app(
        service,
        rate_limit=RateLimiter(int(os.environ.get("SHLOKA_RATE_LIMIT", "20")), 60),
        cors_origins=origins,
        static_dir=web_dir,
        feedback_log=FeedbackLog(Path(os.environ.get(
            "SHLOKA_FEEDBACK_FILE", config.PROJECT_ROOT / "data" / "feedback" / "feedback.jsonl"))),
        base_url=os.environ.get("SHLOKA_BASE_URL", "").rstrip("/"),
    )


app = build_app()
