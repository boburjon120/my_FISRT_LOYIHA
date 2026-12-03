"""Per-user anti-spam limiter for messages and button presses."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.localization import t
from app.utils.rate_limit import RateLimiter


class ThrottlingMiddleware(BaseMiddleware):
    def __init__(self, limit: int = 20, window_seconds: float = 10.0) -> None:
        self.limiter = RateLimiter(limit, window_seconds)
        self._warned: RateLimiter = RateLimiter(1, window_seconds)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        if tg_user is None:
            return await handler(event, data)
        if self.limiter.hit(str(tg_user.id)):
            return await handler(event, data)
        lang = getattr(data.get("user"), "language", "uz")
        if isinstance(event, CallbackQuery):
            await event.answer(t("common.rate_limited", lang))
        elif isinstance(event, Message) and event.chat.type == "private" and self._warned.hit(str(tg_user.id)):
            await event.answer(t("common.rate_limited", lang))
        return None
