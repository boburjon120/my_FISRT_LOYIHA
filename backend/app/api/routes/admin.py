"""Admin API (Phase 6 groundwork): read-only statistics, protected by ADMIN_IDS / admins table."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import DB, AdminUser
from app.api.schemas import AdminStats
from app.database.base import utcnow
from app.database.models import (
    Gift,
    GiftStatus,
    Greeting,
    Prediction,
    Quiz,
    QuizAttempt,
    Referral,
    Tree,
    TreeMessage,
    User,
)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/stats", response_model=AdminStats)
async def stats(db: DB, _admin: AdminUser) -> AdminStats:
    async def count(model, *where) -> int:  # type: ignore[no-untyped-def]
        return int(await db.scalar(select(func.count(model.id)).where(*where)) or 0)

    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return AdminStats(
        users_total=await count(User),
        users_new_today=await count(User, User.created_at >= today),
        daily_active=await count(User, User.last_active_at >= utcnow() - timedelta(days=1)),
        referrals_total=await count(Referral),
        trees_total=await count(Tree),
        tree_messages_total=await count(TreeMessage),
        quizzes_total=await count(Quiz),
        quiz_attempts_total=await count(QuizAttempt, QuizAttempt.completed_at.is_not(None)),
        gifts_total=await count(Gift),
        gifts_opened=await count(Gift, Gift.status == GiftStatus.OPENED.value),
        greetings_total=await count(Greeting),
        predictions_total=await count(Prediction),
    )
