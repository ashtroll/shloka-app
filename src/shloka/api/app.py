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
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from shloka.answer.service import AnswerService
from shloka.api.daily import DAILY_VERSES
from shloka.api.ratelimit import RateLimiter

log = logging.getLogger("shloka.api")


class AskRequest(BaseModel):
    question: str


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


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
        return _error(400, "bad_request", "request body must be JSON like {\"question\": \"...\"}")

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
        }

    @app.post("/api/ask")
    def ask(body: AskRequest, request: Request):
        client = request.client.host if request.client else "unknown"
        if not limiter.allow(client):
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

    if static_dir is not None and static_dir.exists():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="web")

    return app
