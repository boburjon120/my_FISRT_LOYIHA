from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import DB, CurrentUser, rate_limited
from app.api.schemas import ProfileOut, ProfileUpdate
from app.config import get_settings
from app.database.models import Admin
from app.services import users as user_service

router = APIRouter(prefix="/me", tags=["me"])


async def _profile(db: DB, user: CurrentUser) -> ProfileOut:
    stats = await user_service.profile_stats(db, user)
    settings = get_settings()
    is_admin = user.telegram_id in settings.admin_ids or bool(
        await db.scalar(select(Admin.id).where(Admin.telegram_id == user.telegram_id))
    )
    return ProfileOut(
        id=user.id,
        telegram_id=user.telegram_id,
        username=user.username,
        name=user.name,
        display_name=user.display_name,
        language=user.language,
        created_at=user.created_at,
        has_tree=stats.has_tree,
        tree_token=stats.tree_token,
        tree_messages=stats.tree_messages,
        quizzes_created=stats.quizzes_created,
        quizzes_taken=stats.quizzes_taken,
        gifts_received=stats.gifts_received,
        gifts_sent=stats.gifts_sent,
        greetings_sent=stats.greetings_sent,
        referrals=stats.referrals,
        referral_link=settings.start_link(f"ref_{user.referral_code}"),
        achievements=stats.achievements,
        is_admin=is_admin,
        bot_username=settings.bot_username,
    )


@router.get("", response_model=ProfileOut)
async def get_me(db: DB, user: CurrentUser) -> ProfileOut:
    return await _profile(db, user)


@router.patch("", response_model=ProfileOut, dependencies=[Depends(rate_limited)])
async def update_me(body: ProfileUpdate, db: DB, user: CurrentUser) -> ProfileOut:
    if body.language:
        await user_service.set_language(db, user, body.language)
    if body.display_name:
        try:
            await user_service.set_display_name(db, user, body.display_name)
        except ValueError:
            from app.api.errors import DomainHTTPError

            raise DomainHTTPError("name_too_short", user.language) from None
    return await _profile(db, user)


@router.delete("", status_code=204, dependencies=[Depends(rate_limited)])
async def delete_me(db: DB, user: CurrentUser) -> None:
    await user_service.delete_user_data(db, user)
