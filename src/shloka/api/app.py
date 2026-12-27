"""HTTP API (contract: docs/api.md).

create_app() takes a ready AnswerService so tests can pass a fake one;
shloka.api.main builds the real one from environment settings.
"""

import datetime
import hashlib
import logging
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from shloka.answer.service import AnswerService
from shloka.api.daily import DAILY_VERSES
from shloka.api.feedback import FeedbackLog, FeedbackRequest
from shloka.api.ratelimit import RateLimiter
from shloka.api.topics import TOPICS_BY_SLUG, render_sitemap, render_topic, render_topic_index
from shloka.safety.crisis import is_crisis

log = logging.getLogger("shloka.api")


class AskRequest(BaseModel):
    question: str


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


class WebFiles(StaticFiles):
    """The page's files. Browsers ask for a newer version every time (a cheap question when nothing
    changed), so a returning visitor never keeps an old page after a fix. Fonts don't change."""

    def file_response(self, full_path, *args, **kwargs):
        response = super().file_response(full_path, *args, **kwargs)
        fonts = str(full_path).endswith(".woff2")
        response.headers["Cache-Control"] = "public, max-age=2592000" if fonts else "no-cache"
        return response


def daily_verse_id(date: datetime.date, candidates: list[str]) -> str:
    """Same verse for everyone on a date: a stable hash of the date picks from the candidates."""
    digest = hashlib.sha256(date.isoformat().encode()).digest()
    return candidates[int.from_bytes(digest[:8], "big") % len(candidates)]


def create_app(
    service: AnswerService,
    *,
    rate_limit: RateLimiter | None = None,
    cors_origins: list[str] | None = None,
    static_dir: Path | None = None,
    daily_candidates: list[str] | None = None,
    feedback_log: FeedbackLog | None = None,
    base_url: str = "",
) -> FastAPI:
    app = FastAPI(title="Shloka API", docs_url="/api/docs", openapi_url="/api/openapi.json")
    limiter = rate_limit or RateLimiter(max_requests=20, window_seconds=60)
    known = set(service.verse_ids)
    candidates = daily_candidates or [v for v in DAILY_VERSES if v in known] or [
        v for v in service.verse_ids if service.speaker_of(v) == "Krishna"
    ]

    if cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=cors_origins, allow_methods=["GET", "POST"],
                           allow_headers=["Content-Type"])

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "error")
        return _error(exc.status_code, code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return _error(400, "bad_request", "request body is not valid JSON for this endpoint (see docs/api.md)")

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        log.exception("unhandled error on %s", request.url.path)
        return _error(500, "internal", "something went wrong")

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "verses": len(service.verse_ids),
            "explanations": "enabled" if service.explanations_enabled else "disabled",
            "crisis_check": service.crisis_detection,
        }

    def too_many(request: Request, message: str) -> bool:
        """The visitor is over the limit. Someone who says they are in danger always gets through:
        that reply is a fixed page, so it costs nothing."""
        client = request.client.host if request.client else "unknown"
        return not limiter.allow(client) and not is_crisis(message)

    @app.post("/api/ask")
    def ask(body: AskRequest, request: Request):
        if too_many(request, body.question):
            return _error(429, "rate_limited", "too many questions; please wait a minute")
        started = time.perf_counter()
        try:
            result = service.answer(body.question)
        except ValueError as exc:
            return _error(400, "bad_request", str(exc))
        # Privacy: never log the question text.
        log.info("ask type=%s chars=%d explanation=%s ms=%d", result["type"], len(body.question),
                 result.get("explanation_status"), (time.perf_counter() - started) * 1000)
        return result

    @app.post("/api/chat")
    def chat(body: ChatRequest, request: Request):
        if too_many(request, body.messages[-1].content if body.messages else ""):
            return _error(429, "rate_limited", "too many messages; please wait a minute")
        started = time.perf_counter()
        try:
            result = service.chat([m.model_dump() for m in body.messages])
        except ValueError as exc:
            return _error(400, "bad_request", str(exc))
        # Privacy: never log what was said.
        log.info("chat type=%s turns=%d reply=%s ms=%d", result["type"], len(body.messages),
                 result.get("reply_status"), (time.perf_counter() - started) * 1000)
        return result

    @app.get("/api/verses/{verse_id}")
    def verse(verse_id: str):
        card = service.get_verse(verse_id)
        if card is None:
            return _error(404, "not_found", f"no verse {verse_id!r}")
        return card

    @app.get("/api/daily")
    def daily():
        today = datetime.datetime.now(datetime.UTC).date()
        return {"date": today.isoformat(), "verse": service.verse_card(daily_verse_id(today, candidates))}

    @app.post("/api/feedback", status_code=204)
    def feedback(body: FeedbackRequest, request: Request):
        client = request.client.host if request.client else "unknown"
        if not limiter.allow(client):
            return _error(429, "rate_limited", "too many requests; please wait a minute")
        if feedback_log is not None:
            feedback_log.record(body, known)
        return Response(status_code=204)

    @app.get("/topics/", response_class=HTMLResponse)
    def topic_index():
        return render_topic_index(base_url)

    @app.get("/topics/{slug}", response_class=HTMLResponse)
    def topic(slug: str):
        page = TOPICS_BY_SLUG.get(slug)
        if page is None:
            return HTMLResponse(render_topic_index(base_url), status_code=404)
        return render_topic(page, [service.verse_card(v) for v in page.verses if v in known], base_url)

    @app.get("/sitemap.xml")
    def sitemap():
        return Response(render_sitemap(base_url), media_type="application/xml")

    @app.get("/robots.txt")
    def robots():
        lines = ["User-agent: *", "Disallow: /api/"] + ([f"Sitemap: {base_url}/sitemap.xml"] if base_url else [])
        return Response("\n".join(lines) + "\n", media_type="text/plain")

    if static_dir is not None and static_dir.exists():
        app.mount("/", WebFiles(directory=static_dir, html=True), name="web")

    return app
