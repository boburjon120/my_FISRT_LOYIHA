"""Leaderboards computed from source-of-truth tables (no counters that could drift or be gamed).

Referrals are counted from `referrals` (one row per referred user, enforced by a
unique constraint), so fake/duplicate referrals cannot inflate scores.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Select, func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import utcnow
from app.database.models import (
    Gift,
    Greeting,
    Quiz,
    QuizAttempt,
    Referral,
    Tree,
    TreeDecoration,
    TreeMessage,
    TreeReaction,
    User,
)

BOARDS = ("referrals", "trees", "greetings", "quiz", "activity")
PERIODS = ("daily", "all")


@dataclass(slots=True)
class LeaderboardRow:
    rank: int
    user_id: int
    name: str
    value: int


def period_start(period: str) -> datetime | None:
    if period == "daily":
        now = utcnow()
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    return None


def _since(column, since: datetime | None):  # type: ignore[no-untyped-def]
    return column >= since if since is not None else literal(True)


def _board_query(board: str, since: datetime | None) -> Select:
    if board == "referrals":
        return (
            select(Referral.referrer_id.label("user_id"), func.count(Referral.id).label("value"))
            .where(_since(Referral.created_at, since))
            .group_by(Referral.referrer_id)
        )
    if board == "greetings":
        return (
            select(Tree.owner_id.label("user_id"), func.count(TreeMessage.id).label("value"))
            .join(TreeMessage, TreeMessage.tree_id == Tree.id)
            .where(_since(TreeMessage.created_at, since), TreeMessage.author_id != Tree.owner_id)
            .group_by(Tree.owner_id)
        )
    if board == "trees":
        events = union_all(
            select(TreeMessage.tree_id.label("tree_id")).where(_since(TreeMessage.created_at, since)),
            select(TreeDecoration.tree_id.label("tree_id")).where(_since(TreeDecoration.created_at, since)),
            select(TreeReaction.tree_id.label("tree_id")).where(_since(TreeReaction.created_at, since)),
        ).subquery()
        return (
            select(Tree.owner_id.label("user_id"), func.count().label("value"))
            .join(events, events.c.tree_id == Tree.id)
            .group_by(Tree.owner_id)
        )
    if board == "quiz":
        return (
            select(QuizAttempt.user_id.label("user_id"), func.sum(QuizAttempt.score).label("value"))
            .where(QuizAttempt.completed_at.is_not(None), _since(QuizAttempt.completed_at, since))
            .group_by(QuizAttempt.user_id)
        )
    if board == "activity":
        events = union_all(
            select(TreeMessage.author_id.label("uid")).where(_since(TreeMessage.created_at, since)),
            select(TreeDecoration.user_id.label("uid")).where(_since(TreeDecoration.created_at, since)),
            select(TreeReaction.user_id.label("uid")).where(_since(TreeReaction.created_at, since)),
            select(QuizAttempt.user_id.label("uid")).where(
                QuizAttempt.completed_at.is_not(None), _since(QuizAttempt.completed_at, since)
            ),
            select(Quiz.owner_id.label("uid")).where(_since(Quiz.created_at, since)),
            select(Gift.sender_id.label("uid")).where(_since(Gift.created_at, since)),
            select(Greeting.sender_id.label("uid")).where(_since(Greeting.created_at, since)),
        ).subquery()
        return select(events.c.uid.label("user_id"), func.count().label("value")).group_by(events.c.uid)
    raise ValueError(board)


async def leaderboard(session: AsyncSession, board: str, period: str = "all", limit: int = 10) -> list[LeaderboardRow]:
    if board not in BOARDS or period not in PERIODS:
        raise ValueError("invalid board or period")
    sub = _board_query(board, period_start(period)).subquery()
    rows = await session.execute(
        select(User, sub.c.value)
        .join(sub, sub.c.user_id == User.id)
        .where(User.is_banned.is_(False), sub.c.value > 0)
        .order_by(sub.c.value.desc(), User.id.asc())
        .limit(limit)
    )
    return [
        LeaderboardRow(rank=i, user_id=user.id, name=user.name, value=int(value))
        for i, (user, value) in enumerate(rows.all(), start=1)
    ]


async def daily_active_users(session: AsyncSession, days: int = 1) -> int:
    since = utcnow() - timedelta(days=days)
    return int(await session.scalar(select(func.count(User.id)).where(User.last_active_at >= since)) or 0)
