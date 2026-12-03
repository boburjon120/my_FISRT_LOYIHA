"""Referral tracking. A referral counts exactly once, only for a brand-new user."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Gift, Quiz, Referral, ReferralSource, Tree, User
from app.services.achievements import award
from app.utils.tokens import StartPayload

CONNECTOR_THRESHOLD = 3


async def resolve_referrer(session: AsyncSession, payload: StartPayload) -> User | None:
    """Find the owner of the token in a start payload (token ownership validation)."""
    if payload.kind == ReferralSource.REF:
        return await session.scalar(select(User).where(User.referral_code == payload.token))
    if payload.kind == ReferralSource.TREE:
        stmt = select(User).join(Tree, Tree.owner_id == User.id).where(Tree.token == payload.token)
    elif payload.kind == ReferralSource.QUIZ:
        stmt = select(User).join(Quiz, Quiz.owner_id == User.id).where(Quiz.token == payload.token)
    elif payload.kind == ReferralSource.GIFT:
        stmt = select(User).join(Gift, Gift.sender_id == User.id).where(Gift.token == payload.token)
    else:
        return None
    return await session.scalar(stmt)


async def register_referral(
    session: AsyncSession, new_user: User, payload: StartPayload, *, is_new_user: bool
) -> Referral | None:
    """Record a referral if (and only if) the user was just created and the token is valid."""
    if not is_new_user:
        return None
    referrer = await resolve_referrer(session, payload)
    if referrer is None or referrer.id == new_user.id or referrer.is_banned:
        return None
    already = await session.scalar(select(Referral.id).where(Referral.referred_id == new_user.id))
    if already:
        return None
    referral = Referral(referrer_id=referrer.id, referred_id=new_user.id, source=payload.kind)
    try:
        async with session.begin_nested():
            session.add(referral)
            await session.flush()
    except IntegrityError:
        return None
    if await count_referrals(session, referrer.id) >= CONNECTOR_THRESHOLD:
        await award(session, referrer.id, "connector")
    return referral


async def count_referrals(session: AsyncSession, user_id: int) -> int:
    return int(await session.scalar(select(func.count(Referral.id)).where(Referral.referrer_id == user_id)) or 0)
