"""Shared fixtures.

By default tests run on a throwaway SQLite file. Set TEST_DATABASE_URL to a
PostgreSQL URL (e.g. postgresql+asyncpg://qorbobo:qorbobo@localhost/qorbobo_test)
to run the same suite against PostgreSQL.
"""
from __future__ import annotations

import os
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

os.environ.setdefault("BOT_TOKEN", "123456:TEST-TOKEN-not-real")
os.environ.setdefault("BOT_USERNAME", "Qorbobo2027Bot")
os.environ.setdefault("ADMIN_IDS", "900001")
os.environ["WEBAPP_URL"] = ""

from sqlalchemy import event  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database import Base  # noqa: E402
from app.database import session as db_session  # noqa: E402
from app.database.models import User  # noqa: E402
from app.services.users import TelegramIdentity, get_or_create_user  # noqa: E402

get_settings.cache_clear()


@pytest_asyncio.fixture
async def engine(tmp_path) -> AsyncIterator:  # type: ignore[no-untyped-def]
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    db_session.configure(url)
    eng = db_session.get_engine()
    if url.startswith("sqlite"):

        @event.listens_for(eng.sync_engine, "connect")
        def _fk_on(dbapi_conn, _record):  # type: ignore[no-untyped-def]
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def session(engine) -> AsyncIterator[AsyncSession]:  # type: ignore[no-untyped-def]
    async with db_session.get_sessionmaker()() as s:
        yield s
        await s.rollback()


@pytest.fixture
def make_user(session: AsyncSession):  # type: ignore[no-untyped-def]
    async def _make(telegram_id: int, name: str = "User", username: str | None = None, lang: str = "en") -> User:
        user, _ = await get_or_create_user(
            session, TelegramIdentity(telegram_id=telegram_id, username=username, first_name=name, language_code=lang)
        )
        user.language_selected = True
        await session.flush()
        return user

    return _make
