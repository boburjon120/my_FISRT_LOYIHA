"""Secret gifts. Anonymous senders are never revealed to recipients."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.base import utcnow
from app.database.models import Gift, GiftStatus, GiftType, User
from app.services.achievements import award
from app.utils.text import clean_text
from app.utils.tokens import generate_token

MESSAGE_MAX_LEN = 300
DAILY_GIFT_LIMIT = 30


class GiftError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(slots=True)
class GiftView:
    """What a recipient is allowed to see. Never contains anonymous sender identity."""

    token: str
    gift_type: str
    message: str
    is_anonymous: bool
    sender_name: str | None
    status: str
    created_at: datetime
    opened_at: datetime | None


def recipient_view(gift: Gift) -> GiftView:
    return GiftView(
        token=gift.token,
        gift_type=gift.gift_type,
        message=gift.message,
        is_anonymous=gift.is_anonymous,
        sender_name=None if gift.is_anonymous else gift.sender.name,
        status=gift.status,
        created_at=gift.created_at,
        opened_at=gift.opened_at,
    )


async def create_gift(
    session: AsyncSession,
    sender: User,
    *,
    gift_type: str,
    message: str,
    is_anonymous: bool,
    recipient: User | None = None,
) -> Gift:
    if gift_type not in {g.value for g in GiftType}:
        raise GiftError("invalid_gift_type")
    if recipient is not None and recipient.id == sender.id:
        raise GiftError("own_gift")
    since = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = await session.scalar(
        select(func.count(Gift.id)).where(Gift.sender_id == sender.id, Gift.created_at >= since)
    )
    if (sent_today or 0) >= DAILY_GIFT_LIMIT:
        raise GiftError("gift_limit")
    gift = Gift(
        token=generate_token(),
        sender_id=sender.id,
        recipient_id=recipient.id if recipient else None,
        gift_type=gift_type,
        message=clean_text(message, MESSAGE_MAX_LEN),
        is_anonymous=is_anonymous,
        status=GiftStatus.DELIVERED.value if recipient else GiftStatus.PENDING.value,
    )
    session.add(gift)
    await session.flush()
    await award(session, sender.id, "santa_helper")
    return gift


async def get_by_token(session: AsyncSession, token: str) -> Gift | None:
    return await session.scalar(select(Gift).where(Gift.token == token).options(selectinload(Gift.sender)))


async def claim_gift(session: AsyncSession, gift: Gift, user: User) -> Gift:
    """Bind a link gift to the first eligible user who opens the link."""
    if gift.sender_id == user.id:
        raise GiftError("own_gift")
    if gift.recipient_id is not None:
        if gift.recipient_id != user.id:
            raise GiftError("gift_taken")
        return gift
    # atomic claim: only succeeds if nobody claimed it in the meantime
    result = await session.execute(
        update(Gift)
        .where(Gift.id == gift.id, Gift.recipient_id.is_(None))
        .values(recipient_id=user.id, status=GiftStatus.DELIVERED.value)
    )
    if result.rowcount != 1:
        raise GiftError("gift_taken")
    await session.refresh(gift)
    return gift


async def open_gift(session: AsyncSession, gift: Gift, user: User) -> Gift:
    if gift.recipient_id != user.id:
        raise GiftError("not_your_gift")
    if gift.status != GiftStatus.OPENED.value:
        gift.status = GiftStatus.OPENED.value
        gift.opened_at = utcnow()
        await session.flush()
    return gift


async def received(session: AsyncSession, user: User, limit: int = 30) -> list[Gift]:
    return list(
        await session.scalars(
            select(Gift)
            .where(Gift.recipient_id == user.id)
            .options(selectinload(Gift.sender))
            .order_by(Gift.id.desc())
            .limit(limit)
        )
    )


async def sent(session: AsyncSession, user: User, limit: int = 30) -> list[Gift]:
    return list(
        await session.scalars(
            select(Gift)
            .where(Gift.sender_id == user.id)
            .options(selectinload(Gift.recipient))
            .order_by(Gift.id.desc())
            .limit(limit)
        )
    )
