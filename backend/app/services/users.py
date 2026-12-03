"""User registration, profile and personal-data management."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import utcnow
from app.database.models import (
    Achievement,
    Gift,
    GiftStatus,
    Greeting,
    Quiz,
    QuizAttempt,
    Referral,
    Tree,
    TreeMessage,
    User,
)
from app.localization import SUPPORTED_LANGUAGES, normalize_language
from app.utils.text import clean_text
from app.utils.tokens import generate_token


@dataclass(slots=True)
class TelegramIdentity:
    telegram_id: int
    username: str | None
    first_name: str
    language_code: str | None


async def get_by_telegram_id(session: AsyncSession, telegram_id: int) -> User | None:
    return await session.scalar(select(User).where(User.telegram_id == telegram_id))


async def get_by_username(session: AsyncSession, username: str) -> User | None:
    username = username.lstrip("@").strip()
    if not username:
        return None
    return await session.scalar(select(User).where(func.lower(User.username) == username.lower()))


async def get_or_create_user(session: AsyncSession, ident: TelegramIdentity) -> tuple[User, bool]:
    """Return (user, created). Keeps username/first name fresh, updates activity."""
    user = await get_by_telegram_id(session, ident.telegram_id)
    now = utcnow()
    if user is not None:
        if ident.username != user.username:
            user.username = ident.username
        if ident.first_name and ident.first_name[:128] != user.first_name:
            user.first_name = ident.first_name[:128]
        user.last_active_at = now
        return user, False

    user = User(
        telegram_id=ident.telegram_id,
        username=ident.username,
        first_name=(ident.first_name or "")[:128],
        language=normalize_language(ident.language_code),
        referral_code=generate_token(10),
        last_active_at=now,
    )
    try:
        async with session.begin_nested():
            session.add(user)
            await session.flush()
    except IntegrityError:
        # Concurrent first updates from the same user: reuse the winner's row.
        existing = await get_by_telegram_id(session, ident.telegram_id)
        if existing is None:
            raise
        return existing, False
    return user, True


async def set_language(session: AsyncSession, user: User, lang: str) -> None:
    if lang not in SUPPORTED_LANGUAGES:
        raise ValueError("unsupported language")
    user.language = lang
    user.language_selected = True
    await session.flush()


async def set_display_name(session: AsyncSession, user: User, name: str) -> str:
    cleaned = clean_text(name, 64)
    if len(cleaned) < 2:
        raise ValueError("name too short")
    user.display_name = cleaned
    await session.flush()
    return cleaned


@dataclass(slots=True)
class ProfileStats:
    has_tree: bool
    tree_token: str | None
    tree_messages: int
    quizzes_created: int
    quizzes_taken: int
    gifts_received: int
    gifts_sent: int
    greetings_sent: int
    referrals: int
    achievements: list[str]


async def profile_stats(session: AsyncSession, user: User) -> ProfileStats:
    tree = await session.scalar(select(Tree).where(Tree.owner_id == user.id))
    tree_messages = 0
    if tree:
        tree_messages = await session.scalar(
            select(func.count(TreeMessage.id)).where(TreeMessage.tree_id == tree.id)
        ) or 0

    async def count(stmt) -> int:  # type: ignore[no-untyped-def]
        return int(await session.scalar(stmt) or 0)

    achievements = list(
        await session.scalars(select(Achievement.code).where(Achievement.user_id == user.id).order_by(Achievement.id))
    )
    return ProfileStats(
        has_tree=tree is not None,
        tree_token=tree.token if tree else None,
        tree_messages=tree_messages,
        quizzes_created=await count(select(func.count(Quiz.id)).where(Quiz.owner_id == user.id)),
        quizzes_taken=await count(
            select(func.count(QuizAttempt.id)).where(
                QuizAttempt.user_id == user.id, QuizAttempt.completed_at.is_not(None)
            )
        ),
        gifts_received=await count(
            select(func.count(Gift.id)).where(Gift.recipient_id == user.id, Gift.status != GiftStatus.PENDING.value)
        ),
        gifts_sent=await count(select(func.count(Gift.id)).where(Gift.sender_id == user.id)),
        greetings_sent=await count(select(func.count(Greeting.id)).where(Greeting.sender_id == user.id)),
        referrals=await count(select(func.count(Referral.id)).where(Referral.referrer_id == user.id)),
        achievements=achievements,
    )


async def delete_user_data(session: AsyncSession, user: User) -> None:
    """GDPR-style erase: removes the user row; FKs cascade to all owned content."""
    await session.flush()
    await session.execute(delete(User).where(User.id == user.id))
    session.expunge(user)
