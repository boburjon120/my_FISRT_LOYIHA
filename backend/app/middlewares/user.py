"""Registers/loads the user, injects `user`, `is_new_user`, `lang` and translator `_`."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, Update
from aiogram.types import User as TgUser

from app.localization import Translator, t
from app.services.users import TelegramIdentity, get_or_create_user


class UserMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TgUser | None = data.get("event_from_user")
        if tg_user is None or tg_user.is_bot:
            data["_"] = Translator("uz")
            return await handler(event, data)
        session = data["session"]
        user, created = await get_or_create_user(
            session,
            TelegramIdentity(
                telegram_id=tg_user.id,
                username=tg_user.username,
                first_name=tg_user.first_name or "",
                language_code=tg_user.language_code,
            ),
        )
        if user.bot_blocked and isinstance(event, Update) and event.message:
            user.bot_blocked = False  # they wrote to us again
        if user.is_banned:
            inner = event.message or event.callback_query if isinstance(event, Update) else None
            if isinstance(inner, Message) and inner.chat.type == "private":
                await inner.answer(t("common.banned", user.language))
            elif isinstance(inner, CallbackQuery):
                await inner.answer(t("common.banned", user.language), show_alert=True)
            return None
        data["user"] = user
        data["is_new_user"] = created
        data["lang"] = user.language
        data["_"] = Translator(user.language)
        return await handler(event, data)
