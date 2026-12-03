"""Helpers shared by handlers."""
from __future__ import annotations

from aiogram import F
from aiogram.filters import Filter
from aiogram.types import Message

from app.database.models import User
from app.keyboards.builders import main_menu, menu_inline
from app.localization import Translator, all_variants
from app.utils.text import esc


class MenuButton(Filter):
    """Matches a reply-keyboard button in any supported language."""

    def __init__(self, key: str) -> None:
        self.variants = all_variants(key)

    async def __call__(self, message: Message) -> bool:
        return bool(message.text) and message.text in self.variants


def is_cancel() -> MenuButton:
    return MenuButton("common.cancel")


PRIVATE = F.chat.type == "private"

_MENU_KEYS = (
    "menu.tree", "menu.quiz", "menu.gift", "menu.card", "menu.prediction",
    "menu.leaderboard", "menu.groups", "menu.profile", "menu.settings", "common.cancel",
)
MENU_TEXTS: frozenset[str] = frozenset().union(*(all_variants(k) for k in _MENU_KEYS))
# Use in FSM text handlers so pressing a menu button always leaves the wizard.
NOT_MENU = ~F.text.in_(MENU_TEXTS)


async def send_main_menu(message: Message, user: User, _: Translator, greeting: str | None = None) -> None:
    text = (greeting + "\n\n" if greeting else "") + _("menu.title")
    await message.answer(text, reply_markup=main_menu(user.language))
    inline = menu_inline(user.language)
    if inline:
        await message.answer("✨", reply_markup=inline)


def error_text(_: Translator, code: str) -> str:
    return _(f"errors.{code}")


def name_of(user: User) -> str:
    return esc(user.name)
