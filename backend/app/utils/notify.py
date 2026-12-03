"""Safe delivery of notifications to other users."""
from __future__ import annotations

import logging
from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from app.database.models import User

log = logging.getLogger(__name__)


async def safe_send(bot: Bot, user: User, text: str, **kwargs: Any) -> bool:
    try:
        await bot.send_message(user.telegram_id, text, **kwargs)
        return True
    except TelegramForbiddenError:
        user.bot_blocked = True
    except TelegramBadRequest as exc:
        log.info("notify failed for user %s: %s", user.id, exc)
    return False
