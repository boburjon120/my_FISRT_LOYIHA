"""Router registry. Order matters: start (cancel/commands) first, fallback last."""
from __future__ import annotations

from functools import lru_cache

from aiogram import Router

from app.handlers import cards, fallback, gifts, groups, leaderboard, predictions, profile, quiz, start, tree


@lru_cache
def _root() -> Router:
    root = Router(name="root")
    root.include_routers(
        start.router,
        tree.router,
        quiz.router,
        gifts.router,
        cards.router,
        predictions.router,
        leaderboard.router,
        profile.router,
        groups.router,
        fallback.router,
    )
    return root


def build_root_router() -> Router:
    """Routers are module singletons; detach before attaching to a new Dispatcher (tests build several)."""
    root = _root()
    root._parent_router = None  # noqa: SLF001
    return root
