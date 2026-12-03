"""Last-resort handlers (registered last)."""
from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery, Message

from app.database.models import User
from app.handlers.common import PRIVATE
from app.keyboards.builders import main_menu
from app.localization import Translator

router = Router(name="fallback")


@router.message(PRIVATE)
async def unknown_message(message: Message, user: User, _: Translator) -> None:
    await message.answer(_("common.unknown"), reply_markup=main_menu(user.language))


@router.callback_query()
async def stale_callback(callback: CallbackQuery, _: Translator) -> None:
    # e.g. buttons from a finished wizard
    await callback.answer(_("common.invalid_link"))
