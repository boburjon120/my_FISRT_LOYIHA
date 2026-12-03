"""Greeting cards: persisted metadata + Pillow rendering (see services/render.py)."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import utcnow
from app.database.models import Greeting, User
from app.services.achievements import award
from app.services.render import CARD_TEMPLATES
from app.utils.text import clean_text
from app.utils.tokens import generate_token

TEXT_MAX_LEN = 400
DAILY_LIMIT = 40


class GreetingError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


async def create_greeting(
    session: AsyncSession, sender: User, *, recipient_name: str, text: str, template: str, language: str
) -> Greeting:
    name = clean_text(recipient_name, 40)
    body = clean_text(text, TEXT_MAX_LEN)
    if len(name) < 2:
        raise GreetingError("name_too_short")
    if len(body) < 3:
        raise GreetingError("message_too_short")
    if template not in CARD_TEMPLATES:
        raise GreetingError("invalid_template")
    since = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today = await session.scalar(
        select(func.count(Greeting.id)).where(Greeting.sender_id == sender.id, Greeting.created_at >= since)
    )
    if (today or 0) >= DAILY_LIMIT:
        raise GreetingError("greeting_limit")
    greeting = Greeting(
        token=generate_token(),
        sender_id=sender.id,
        recipient_name=name,
        text=body,
        template=template,
        language=language,
    )
    session.add(greeting)
    await session.flush()
    await award(session, sender.id, "card_artist")
    return greeting


async def get_by_token(session: AsyncSession, token: str) -> Greeting | None:
    return await session.scalar(select(Greeting).where(Greeting.token == token))


async def list_sent(session: AsyncSession, user: User, limit: int = 20) -> list[Greeting]:
    return list(
        await session.scalars(
            select(Greeting).where(Greeting.sender_id == user.id).order_by(Greeting.id.desc()).limit(limit)
        )
    )
