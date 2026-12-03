"""Group games: trivia, giveaways (random winner), team competitions, challenges.

Session state is stored as JSON on `group_sessions`; rows are locked with
SELECT ... FOR UPDATE (PostgreSQL) so concurrent button presses cannot award
the same trivia question twice.
"""
from __future__ import annotations

import json
import random
import secrets
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.models import GroupScore, GroupSession, User
from app.localization import FALLBACK_LANGUAGE

CONTENT_PATH = Path(__file__).resolve().parent.parent / "content" / "group_games.json"
TRIVIA, GIVEAWAY, TEAMS = "trivia", "giveaway", "teams"
MAX_PARTICIPANTS = 500


class GroupGameError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@lru_cache
def _content() -> dict[str, Any]:
    with open(CONTENT_PATH, encoding="utf-8") as fh:
        return json.load(fh)


@dataclass(slots=True)
class TriviaQuestion:
    text: str
    options: list[str]
    answer: int


def trivia_question(index: int, lang: str) -> TriviaQuestion:
    item = _content()["trivia"][index]
    data = item.get(lang) or item[FALLBACK_LANGUAGE]
    return TriviaQuestion(text=data["q"], options=list(data["o"]), answer=int(data["a"]))


def trivia_count() -> int:
    return len(_content()["trivia"])


def random_challenge(lang: str) -> str:
    items = _content()["challenges"].get(lang) or _content()["challenges"][FALLBACK_LANGUAGE]
    return secrets.choice(items)


async def _locked(session: AsyncSession, session_id: int, chat_id: int, game_type: str) -> GroupSession:
    game = await session.scalar(
        select(GroupSession)
        .where(GroupSession.id == session_id, GroupSession.chat_id == chat_id, GroupSession.game_type == game_type)
        .with_for_update()
    )
    if game is None:
        raise GroupGameError("trivia_closed")
    return game


async def active_session(session: AsyncSession, chat_id: int, game_type: str) -> GroupSession | None:
    return await session.scalar(
        select(GroupSession)
        .where(GroupSession.chat_id == chat_id, GroupSession.game_type == game_type, GroupSession.is_active.is_(True))
        .order_by(GroupSession.id.desc())
        .limit(1)
    )


# --------------------------------------------------------------------------- trivia
async def start_trivia(session: AsyncSession, chat_id: int, lang: str, started_by: int) -> tuple[GroupSession, TriviaQuestion]:
    # avoid repeating the most recent questions in this chat
    recent = list(
        await session.scalars(
            select(GroupSession.state)
            .where(GroupSession.chat_id == chat_id, GroupSession.game_type == TRIVIA)
            .order_by(GroupSession.id.desc())
            .limit(min(5, trivia_count() - 1))
        )
    )
    used = {s.get("q") for s in recent if isinstance(s, dict)}
    pool = [i for i in range(trivia_count()) if i not in used] or list(range(trivia_count()))
    index = random.choice(pool)
    # close any trivia still open in this chat
    for old in await session.scalars(
        select(GroupSession).where(
            GroupSession.chat_id == chat_id, GroupSession.game_type == TRIVIA, GroupSession.is_active.is_(True)
        )
    ):
        old.is_active = False
    game = GroupSession(
        chat_id=chat_id, game_type=TRIVIA, started_by=started_by, state={"q": index, "lang": lang, "tried": []}
    )
    session.add(game)
    await session.flush()
    return game, trivia_question(index, lang)


@dataclass(slots=True)
class TriviaOutcome:
    result: str  # won | wrong
    answer_text: str
    team: str | None = None


async def answer_trivia(
    session: AsyncSession, chat_id: int, session_id: int, user: User, option: int
) -> TriviaOutcome:
    game = await _locked(session, session_id, chat_id, TRIVIA)
    if not game.is_active:
        raise GroupGameError("trivia_closed")
    state = dict(game.state)
    tried = list(state.get("tried", []))
    if user.telegram_id in tried:
        raise GroupGameError("trivia_already")
    question = trivia_question(int(state["q"]), state.get("lang", FALLBACK_LANGUAGE))
    if not (0 <= option < len(question.options)):
        raise GroupGameError("invalid_answer")
    tried.append(user.telegram_id)
    state["tried"] = tried
    if option != question.answer:
        game.state = state
        await session.flush()
        return TriviaOutcome(result="wrong", answer_text=question.options[option])

    state["winner"] = user.telegram_id
    game.state = state
    game.is_active = False
    await _add_points(session, chat_id, user.id, 1)
    team = await _add_team_point(session, chat_id, user.telegram_id)
    await session.flush()
    return TriviaOutcome(result="won", answer_text=question.options[option], team=team)


async def _add_points(session: AsyncSession, chat_id: int, user_id: int, points: int) -> None:
    score = await session.scalar(
        select(GroupScore).where(GroupScore.chat_id == chat_id, GroupScore.user_id == user_id).with_for_update()
    )
    if score is None:
        session.add(GroupScore(chat_id=chat_id, user_id=user_id, points=points))
    else:
        score.points += points


async def top(session: AsyncSession, chat_id: int, limit: int = 10) -> list[tuple[str, int]]:
    rows = await session.scalars(
        select(GroupScore)
        .where(GroupScore.chat_id == chat_id, GroupScore.points > 0)
        .options(selectinload(GroupScore.user))
        .order_by(GroupScore.points.desc(), GroupScore.id.asc())
        .limit(limit)
    )
    return [(row.user.name, row.points) for row in rows]


# --------------------------------------------------------------------------- giveaway & teams (join-based)
async def start_joinable(session: AsyncSession, chat_id: int, game_type: str, started_by: int) -> GroupSession:
    if game_type not in (GIVEAWAY, TEAMS):
        raise ValueError(game_type)
    for old in await session.scalars(
        select(GroupSession).where(
            GroupSession.chat_id == chat_id, GroupSession.game_type == game_type, GroupSession.is_active.is_(True)
        )
    ):
        old.is_active = False
    game = GroupSession(chat_id=chat_id, game_type=game_type, started_by=started_by, state={"participants": {}})
    session.add(game)
    await session.flush()
    return game


async def join(session: AsyncSession, chat_id: int, session_id: int, game_type: str, user: User) -> int:
    game = await _locked(session, session_id, chat_id, game_type)
    state = dict(game.state)
    if not game.is_active or state.get("split"):
        raise GroupGameError("trivia_closed")
    participants = dict(state.get("participants", {}))
    key = str(user.telegram_id)
    if key in participants:
        raise GroupGameError("already_joined")
    if len(participants) >= MAX_PARTICIPANTS:
        raise GroupGameError("trivia_closed")
    participants[key] = user.name
    state["participants"] = participants
    game.state = state
    await session.flush()
    return len(participants)


async def draw_winner(session: AsyncSession, chat_id: int, session_id: int) -> tuple[str, int]:
    game = await _locked(session, session_id, chat_id, GIVEAWAY)
    if not game.is_active:
        raise GroupGameError("trivia_closed")
    participants: dict[str, str] = dict(game.state.get("participants", {}))
    if not participants:
        raise GroupGameError("draw_empty")
    winner_id = secrets.choice(sorted(participants))  # cryptographically fair pick
    game.state = {**game.state, "winner": winner_id}
    game.is_active = False
    await session.flush()
    return participants[winner_id], len(participants)


async def split_teams(session: AsyncSession, chat_id: int, session_id: int) -> tuple[list[str], list[str]]:
    game = await _locked(session, session_id, chat_id, TEAMS)
    state = dict(game.state)
    if not game.is_active or state.get("split"):
        raise GroupGameError("trivia_closed")
    participants: dict[str, str] = dict(state.get("participants", {}))
    if len(participants) < 2:
        raise GroupGameError("teams_need_two")
    ids = list(participants)
    secrets.SystemRandom().shuffle(ids)
    half = (len(ids) + 1) // 2
    state.update(split=True, snow=ids[:half], fire=ids[half:], score={"snow": 0, "fire": 0})
    game.state = state
    await session.flush()
    return [participants[i] for i in ids[:half]], [participants[i] for i in ids[half:]]


async def _add_team_point(session: AsyncSession, chat_id: int, telegram_id: int) -> str | None:
    game = await session.scalar(
        select(GroupSession)
        .where(GroupSession.chat_id == chat_id, GroupSession.game_type == TEAMS, GroupSession.is_active.is_(True))
        .order_by(GroupSession.id.desc())
        .limit(1)
        .with_for_update()
    )
    if game is None or not game.state.get("split"):
        return None
    key = str(telegram_id)
    team = "snow" if key in game.state.get("snow", []) else "fire" if key in game.state.get("fire", []) else None
    if team is None:
        return None
    score = dict(game.state.get("score", {"snow": 0, "fire": 0}))
    score[team] = int(score.get(team, 0)) + 1
    game.state = {**game.state, "score": score}
    return team


async def team_score(session: AsyncSession, chat_id: int) -> dict[str, int] | None:
    game = await active_session(session, chat_id, TEAMS)
    if game is None or not game.state.get("split"):
        return None
    score = game.state.get("score", {})
    return {"snow": int(score.get("snow", 0)), "fire": int(score.get("fire", 0))}
