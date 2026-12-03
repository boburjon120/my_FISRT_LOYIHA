"""Map domain errors to localized HTTP 400 responses."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.localization import normalize_language, t
from app.services.gifts import GiftError
from app.services.greetings import GreetingError
from app.services.predictions import PredictionError
from app.services.quizzes import QuizError
from app.services.trees import TreeError

DOMAIN_ERRORS = (TreeError, QuizError, GiftError, GreetingError, PredictionError)


class DomainHTTPError(Exception):
    def __init__(self, code: str, lang: str = "en", status_code: int = 400) -> None:
        super().__init__(code)
        self.code, self.lang, self.status_code = code, lang, status_code


def _lang(request: Request) -> str:
    return normalize_language(request.headers.get("x-language") or request.headers.get("accept-language"))


def install_error_handlers(app: FastAPI) -> None:
    async def domain_handler(request: Request, exc: Exception) -> JSONResponse:
        code = getattr(exc, "code", "error")
        lang = _lang(request)
        return JSONResponse(status_code=400, content={"detail": {"code": code, "message": t(f"errors.{code}", lang)}})

    for cls in DOMAIN_ERRORS:
        app.add_exception_handler(cls, domain_handler)

    async def http_domain_handler(request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, DomainHTTPError)
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": {"code": exc.code, "message": t(f"errors.{exc.code}", exc.lang)}},
        )

    app.add_exception_handler(DomainHTTPError, http_domain_handler)
