"""FastAPI application (Mini App backend): `uvicorn app.main:app`."""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import notifier
from app.api.errors import install_error_handlers
from app.api.routes import admin, gifts, me, misc, quizzes, trees
from app.config import get_settings
from app.database.session import session_scope
from app.services.predictions import seed_predictions

log = logging.getLogger("qorbobo.api")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        async with session_scope() as session:
            await seed_predictions(session)
    except Exception:  # noqa: BLE001 - API should still start (e.g. migrations pending)
        log.exception("Prediction seeding failed")
    yield
    await notifier.close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="QORBOBO 2027 API", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")
    if settings.api_cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.api_cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type", "X-Language"],
        )
    install_error_handlers(app)

    api = APIRouter(prefix="/api")

    @api.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    for module in (me, trees, quizzes, gifts, misc, admin):
        api.include_router(module.router)
    app.include_router(api)
    return app


app = create_app()
