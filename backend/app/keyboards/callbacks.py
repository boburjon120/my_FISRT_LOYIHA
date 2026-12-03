"""Typed callback-data factories (each packed value stays well under Telegram's 64-byte limit)."""
from __future__ import annotations

from aiogram.filters.callback_data import CallbackData


class LangCb(CallbackData, prefix="lang"):
    code: str


class TreeCb(CallbackData, prefix="tr"):
    action: str  # greet | deco | react | about | msgs | theme | recreate | create | show
    token: str = ""


class TreeDecoCb(CallbackData, prefix="td"):
    token: str
    kind: str


class TreeReactCb(CallbackData, prefix="tx"):
    token: str
    idx: int


class ThemeCb(CallbackData, prefix="th"):
    theme: str
    mode: str  # new | change


class QuizCb(CallbackData, prefix="qz"):
    action: str  # create | my | another | custom | results
    token: str = ""


class QuizPickCb(CallbackData, prefix="qp"):
    idx: int


class QuizAnswerCb(CallbackData, prefix="qa"):
    token: str
    q: int
    o: int


class GiftCb(CallbackData, prefix="gf"):
    action: str  # send | received | sent | type | anon | named | link | username | skip | open
    value: str = ""


class CardCb(CallbackData, prefix="cd"):
    action: str  # default | tpl
    value: str = ""


class PredictionCb(CallbackData, prefix="pr"):
    category: str  # category value or "random"


class LeaderboardCb(CallbackData, prefix="lb"):
    board: str
    period: str


class ProfileCb(CallbackData, prefix="pf"):
    action: str  # name | invite | delete | delete_yes | language


class GroupCb(CallbackData, prefix="gg"):
    action: str  # ans | join | draw | split
    sid: int
    opt: int = 0
