"""Achievement badges. Codes are translated via `achievements.<code>` keys."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Achievement

ACHIEVEMENTS = (
    "tree_owner",  # created a Christmas tree
    "decorator",  # decorated a friend's tree
    "quiz_master",  # created a friendship quiz
    "true_friend",  # scored 100% on someone's quiz
    "santa_helper",  # sent a gift
    "card_artist",  # created a greeting card
    "fortune_seeker",  # received a prediction
    "connector",  # invited 3 friends
    "star_host",  # tree received 10 greetings
)


async def award(session: AsyncSession, user_id: int, code: str) -> bool:
    """Grant an achievement once. Returns True if newly granted."""
    if code not in ACHIEVEMENTS:
        raise ValueError(code)
    exists = await session.scalar(
        select(Achievement.id).where(Achievement.user_id == user_id, Achievement.code == code)
    )
    if exists:
        return False
    try:
        async with session.begin_nested():
            session.add(Achievement(user_id=user_id, code=code))
            await session.flush()
    except IntegrityError:
        return False
    return True
