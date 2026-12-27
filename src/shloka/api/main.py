"""Server entry point. Run:  uvicorn shloka.api.main:app

Settings (environment variables):
  SHLOKA_SEARCH        search method name (default: semantic-bge)
  SHLOKA_MIN_SCORE     evidence-gate threshold (default: AnswerSettings.min_score)
  SHLOKA_GENERATOR     none | local | openai   (default: none -> verses only, no explanation)
  SHLOKA_MODEL         model name (local: HF id; openai: served model name)
  SHLOKA_4BIT          1 = load the local model in 4-bit (needs bitsandbytes; fits a 6 GB GPU)
  SHLOKA_MAX_NEW_TOKENS reply length limit (default 320; for a thinking model 1536 if local, none on a server)
  SHLOKA_TEMPERATURE   0 = greedy (default); above 0 samples, for varied training conversations
  SHLOKA_ADAPTER       folder of a LoRA adapter from scripts/train_lora.py, applied to the local model
  SHLOKA_RERANK        0 = the answer model doesn't choose among the search results. Choosing means re-sorting them and,
                       in a conversation, leaving out verses that don't fit; about 3 s on a laptop GPU (a thinking
                       model never does it: it would take far longer)
  SHLOKA_CHAT_EXAMPLE  0 = leave the worked example out of the chat prompt (for a fine-tuned guide)
  SHLOKA_QUOTE_VERSES  1 = in a conversation the guide quotes a verse's own words and never retells it (being tested)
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
from shloka.answer.generator import generator_from_env, reasons_first
from shloka.answer.service import AnswerService, AnswerSettings
from shloka.api.app import create_app
from shloka.api.feedback import FeedbackLog
from shloka.api.ratelimit import RateLimiter
from shloka.data.library import load_library
from shloka.safety.crisis import ModelCrisisCheck
from shloka.search.factory import DEFAULT_SEARCH, build_library_searches
from shloka.search.rerank import ModelFitCheck, ModelReranker


def build_app():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    records = load_library()
    main_search, on_request = build_library_searches(records, os.environ.get("SHLOKA_SEARCH", DEFAULT_SEARCH))
    settings = AnswerSettings()
    if "SHLOKA_MIN_SCORE" in os.environ:
        settings = AnswerSettings(top_k=settings.top_k, min_score=float(os.environ["SHLOKA_MIN_SCORE"]),
                                  max_question_chars=settings.max_question_chars)
    if os.environ.get("SHLOKA_CHAT_EXAMPLE") == "0":
        settings = AnswerSettings(top_k=settings.top_k, min_score=settings.min_score,
                                  max_question_chars=settings.max_question_chars, chat_example=False)
    settings.quote_only = os.environ.get("SHLOKA_QUOTE_VERSES") == "1"
    generator = generator_from_env(os.environ.get("SHLOKA_GENERATOR", "none"))
    answers_at_once = generator is not None and not reasons_first(generator.name)
    chooses_verses = answers_at_once and os.environ.get("SHLOKA_RERANK") != "0"
    if not answers_at_once:
        logging.getLogger("shloka.api").warning(
            "crisis check: word patterns only, which miss most hints. It needs a guide model that answers directly.")
    service = AnswerService(
        records,
        main_search,
        generator,
        settings,
        scripture_searches=on_request,
        reranker=ModelReranker(generator) if chooses_verses else None,
        fit_check=ModelFitCheck(generator) if chooses_verses else None,
        crisis_check=ModelCrisisCheck(generator) if answers_at_once else None,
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
