"""Keyboard builders. All labels come from localization files."""
from __future__ import annotations

from urllib.parse import quote, urlencode

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.config import get_settings
from app.database.models import DecorationKind, GiftType, PredictionCategory, TreeTheme
from app.keyboards.callbacks import (
    CardCb,
    GiftCb,
    LangCb,
    LeaderboardCb,
    PredictionCb,
    ProfileCb,
    ThemeCb,
    TreeCb,
    TreeDecoCb,
    TreeReactCb,
)
from app.localization import SUPPORTED_LANGUAGES, t
from app.services.leaderboard import BOARDS
from app.services.render import CARD_TEMPLATES
from app.services.trees import REACTIONS

MENU_LAYOUT = (
    ("menu.tree", "menu.quiz"),
    ("menu.gift", "menu.card"),
    ("menu.prediction", "menu.leaderboard"),
    ("menu.groups", "menu.profile"),
    ("menu.settings",),
)


def main_menu(lang: str) -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text=t(key, lang)) for key in row] for row in MENU_LAYOUT]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)


def cancel_kb(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t("common.cancel", lang))]], resize_keyboard=True)


def webapp_button(lang: str, query: dict[str, str] | None = None) -> InlineKeyboardButton | None:
    base = get_settings().webapp_url
    if not base:
        return None
    url = base + (("&" if "?" in base else "?") + urlencode(query) if query else "")
    return InlineKeyboardButton(text=t("menu.open_app", lang), web_app=WebAppInfo(url=url))


def menu_inline(lang: str) -> InlineKeyboardMarkup | None:
    button = webapp_button(lang)
    return InlineKeyboardMarkup(inline_keyboard=[[button]]) if button else None


def share_url(link: str, text: str) -> str:
    return f"https://t.me/share/url?url={quote(link, safe='')}&text={quote(text, safe='')}"


def share_button(lang: str, link: str, text: str, label_key: str = "common.share") -> InlineKeyboardButton:
    return InlineKeyboardButton(text=t(label_key, lang), url=share_url(link, text))


def language_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for code in SUPPORTED_LANGUAGES:
        kb.button(text=t("lang.name", code), callback_data=LangCb(code=code))
    kb.adjust(1)
    return kb.as_markup()


# --------------------------------------------------------------------------- trees
def theme_kb(lang: str, mode: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for theme in TreeTheme:
        kb.button(text=t(f"tree.themes.{theme.value}", lang), callback_data=ThemeCb(theme=theme.value, mode=mode))
    kb.adjust(2)
    return kb.as_markup()


def own_tree_kb(lang: str, link: str, token: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.row(share_button(lang, link, t("tree.share_text", lang), "tree.btn_share"))
    kb.row(
        InlineKeyboardButton(text=t("tree.btn_messages", lang), callback_data=TreeCb(action="msgs", token=token).pack()),
        InlineKeyboardButton(text=t("tree.btn_decorate_self", lang), callback_data=TreeCb(action="deco", token=token).pack()),
    )
    kb.row(
        InlineKeyboardButton(text=t("tree.btn_theme", lang), callback_data=TreeCb(action="theme").pack()),
        InlineKeyboardButton(text=t("tree.btn_recreate", lang), callback_data=TreeCb(action="create").pack()),
    )
    app = webapp_button(lang, {"tree": token})
    if app:
        kb.row(app)
    return kb.as_markup()


def visit_tree_kb(lang: str, token: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("tree.btn_greet", lang), callback_data=TreeCb(action="greet", token=token))
    kb.button(text=t("tree.btn_decorate", lang), callback_data=TreeCb(action="deco", token=token))
    kb.button(text=t("tree.btn_react", lang), callback_data=TreeCb(action="react", token=token))
    kb.button(text=t("tree.btn_about", lang), callback_data=TreeCb(action="about", token=token))
    kb.button(text=t("tree.btn_own", lang), callback_data=TreeCb(action="show"))
    kb.adjust(1, 2, 1, 1)
    app = webapp_button(lang, {"tree": token})
    if app:
        kb.row(app)
    return kb.as_markup()


def create_tree_kb(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("tree.btn_create", lang), callback_data=TreeCb(action="create"))
    return kb.as_markup()


def decoration_kb(lang: str, token: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for kind in DecorationKind:
        kb.button(text=t(f"tree.decorations.{kind.value}", lang), callback_data=TreeDecoCb(token=token, kind=kind.value))
    kb.adjust(2)
    return kb.as_markup()


def reaction_kb(token: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, emoji in enumerate(REACTIONS):
        kb.button(text=emoji, callback_data=TreeReactCb(token=token, idx=i))
    kb.adjust(6)
    return kb.as_markup()


# --------------------------------------------------------------------------- gifts / cards / predictions
def gift_menu_kb(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("gift.btn_send", lang), callback_data=GiftCb(action="send"))
    kb.button(text=t("gift.btn_received", lang), callback_data=GiftCb(action="received"))
    kb.button(text=t("gift.btn_sent", lang), callback_data=GiftCb(action="sent"))
    kb.adjust(1, 2)
    return kb.as_markup()


def gift_types_kb(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for gift in GiftType:
        kb.button(text=t(f"gift.types.{gift.value}", lang), callback_data=GiftCb(action="type", value=gift.value))
    kb.adjust(1)
    return kb.as_markup()


def gift_open_kb(lang: str, token: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("gift.btn_open", lang), callback_data=GiftCb(action="open", value=token))
    return kb.as_markup()


def two_buttons(lang: str, a: tuple[str, GiftCb | CardCb], b: tuple[str, GiftCb | CardCb]) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t(a[0], lang), callback_data=a[1])
    kb.button(text=t(b[0], lang), callback_data=b[1])
    kb.adjust(1)
    return kb.as_markup()


def card_templates_kb(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for name in CARD_TEMPLATES:
        kb.button(text=t(f"card.templates.{name}", lang), callback_data=CardCb(action="tpl", value=name))
    kb.adjust(2)
    return kb.as_markup()


def prediction_kb(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for category in PredictionCategory:
        kb.button(text=t(f"prediction.categories.{category.value}", lang), callback_data=PredictionCb(category=category.value))
    kb.button(text=t("prediction.btn_random", lang), callback_data=PredictionCb(category="random"))
    kb.adjust(2)
    return kb.as_markup()


def prediction_again_kb(lang: str, category: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("prediction.btn_again", lang), callback_data=PredictionCb(category=category))
    kb.button(text=t("prediction.btn_random", lang), callback_data=PredictionCb(category="random"))
    kb.adjust(2)
    return kb.as_markup()


# --------------------------------------------------------------------------- leaderboard / profile
def leaderboard_kb(lang: str, current_board: str | None = None, period: str = "all") -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for board in BOARDS:
        label = t(f"leaderboard.boards.{board}", lang)
        if board == current_board:
            label = f"• {label} •"
        kb.button(text=label, callback_data=LeaderboardCb(board=board, period=period))
    kb.adjust(1)
    if current_board:
        other = "daily" if period == "all" else "all"
        kb.row(
            InlineKeyboardButton(
                text=t(f"leaderboard.periods.{other}", lang),
                callback_data=LeaderboardCb(board=current_board, period=other).pack(),
            )
        )
    return kb.as_markup()


def profile_kb(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("profile.btn_name", lang), callback_data=ProfileCb(action="name"))
    kb.button(text=t("profile.btn_invite", lang), callback_data=ProfileCb(action="invite"))
    kb.button(text=t("profile.btn_delete", lang), callback_data=ProfileCb(action="delete"))
    kb.adjust(2, 1)
    app = webapp_button(lang)
    if app:
        kb.row(app)
    return kb.as_markup()


def settings_kb(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("settings.btn_language", lang), callback_data=ProfileCb(action="language"))
    kb.button(text=t("profile.btn_name", lang), callback_data=ProfileCb(action="name"))
    kb.button(text=t("profile.btn_delete", lang), callback_data=ProfileCb(action="delete"))
    kb.adjust(1)
    return kb.as_markup()


def delete_confirm_kb(lang: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=t("profile.btn_delete_confirm", lang), callback_data=ProfileCb(action="delete_yes"))
    return kb.as_markup()
