"""FastAPI dependencies: DB session, Telegram initData auth, rate limiting, admin guard."""
from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database.models import User
from app.database.session import get_sessionmaker
from app.localization import Translator
from app.services.users import TelegramIdentity, get_or_create_user
from app.utils.rate_limit import RateLimiter
from app.utils.telegram_auth import InitData, InitDataError, validate_init_data

_write_limiter: RateLimiter | None = None


async def get_db() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


DB = Annotated[AsyncSession, Depends(get_db)]


def get_init_data(authorization: Annotated[str | None, Header()] = None) -> InitData:
    """Expects `Authorization: tma <initData>` as recommended by Telegram docs.

    The user identity comes ONLY from validated initData; any user id sent by the
    frontend elsewhere is ignored.
    """
    if not authorization or not authorization.startswith("tma "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"code": "unauthorized"})
    settings = get_settings()
    try:
        return validate_init_data(
            authorization[4:],
            settings.bot_token.get_secret_value(),
            max_age_seconds=settings.init_data_ttl_seconds,
        )
    except InitDataError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"code": "unauthorized", "reason": str(exc)}) from exc


async def get_current_user(db: DB, init: Annotated[InitData, Depends(get_init_data)]) -> User:
    user, _created = await get_or_create_user(
        db,
        TelegramIdentity(
            telegram_id=init.user.id,
            username=init.user.username,
            first_name=init.user.first_name,
            language_code=init.user.language_code,
        ),
    )
    if user.is_banned:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail={"code": "banned"})
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def translator(user: CurrentUser) -> Translator:
    return Translator(user.language)


async def rate_limited(request: Request, user: CurrentUser) -> None:
    """Applied to state-changing endpoints."""
    global _write_limiter
    if _write_limiter is None:
        _write_limiter = RateLimiter(limit=get_settings().rate_limit_per_minute, window_seconds=60)
    if not _write_limiter.hit(f"{user.telegram_id}"):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail={"code": "rate_limited"})


async def require_admin(user: CurrentUser, db: DB) -> User:
    from sqlalchemy import select

    from app.database.models import Admin

    if user.telegram_id in get_settings().admin_ids:
        return user
    admin = await db.scalar(select(Admin).where(Admin.telegram_id == user.telegram_id))
    if admin is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail={"code": "forbidden"})
    return user


AdminUser = Annotated[User, Depends(require_admin)]
