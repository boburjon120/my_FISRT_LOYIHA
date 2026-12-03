"""Lets the API send Telegram notifications (owner alerts) without running the dispatcher."""
from __future__ import annotations

import logging
from typing import Any

from aiogram import Bot

from app.config import get_settings

log = logging.getLogger(__name__)
_bot: Bot | None = None


def get_bot() -> Bot | None:
    global _bot
    token = get_settings().bot_token.get_secret_value()
    if not token:
        return None
    if _bot is None:
        from app.bot import create_bot

        _bot = create_bot(token)
    return _bot


async def notify(telegram_id: int, text: str, **kwargs: Any) -> None:
    """Fire-and-forget; used from FastAPI BackgroundTasks."""
    bot = get_bot()
    if bot is None:
        return
    try:
        await bot.send_message(telegram_id, text, **kwargs)
    except Exception as exc:  # noqa: BLE001 - user may have blocked the bot
        log.info("API notification to %s failed: %s", telegram_id, exc)


async def close() -> None:
    global _bot
    if _bot is not None:
        await _bot.session.close()
        _bot = None
