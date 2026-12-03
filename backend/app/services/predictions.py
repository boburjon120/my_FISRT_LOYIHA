"""Entertainment-only 2027 predictions with no immediate repetition."""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Prediction, PredictionCategory, User
from app.localization import SUPPORTED_LANGUAGES
from app.services.achievements import award

CONTENT_PATH = Path(__file__).resolve().parent.parent / "content" / "predictions.json"
CATEGORIES = tuple(c.value for c in PredictionCategory)


class PredictionError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


async def seed_predictions(session: AsyncSession) -> int:
    """Insert bundled predictions that are not in the DB yet. Idempotent."""
    with open(CONTENT_PATH, encoding="utf-8") as fh:
        content: dict[str, dict[str, list[str]]] = json.load(fh)
    existing = {(lang, text) for lang, text in (await session.execute(select(Prediction.language, Prediction.text))).all()}
    added = 0
    for category, by_lang in content.items():
        for lang, texts in by_lang.items():
            for text in texts:
                if (lang, text) not in existing:
                    session.add(Prediction(category=category, language=lang, text=text))
                    existing.add((lang, text))
                    added += 1
    await session.flush()
    return added


async def random_prediction(session: AsyncSession, user: User, category: str | None = None) -> Prediction:
    if category is not None and category not in CATEGORIES:
        raise PredictionError("invalid_category")
    lang = user.language if user.language in SUPPORTED_LANGUAGES else "en"
    conditions = [Prediction.language == lang, Prediction.is_active.is_(True)]
    if category:
        conditions.append(Prediction.category == category)
    stmt = select(Prediction).where(*conditions)
    if user.last_prediction_id is not None:
        stmt = stmt.where(Prediction.id != user.last_prediction_id)
    prediction = await session.scalar(stmt.order_by(func.random()).limit(1))
    if prediction is None:  # pool has a single item: allow repetition rather than fail
        prediction = await session.scalar(select(Prediction).where(*conditions).limit(1))
    if prediction is None:
        raise PredictionError("no_predictions")
    user.last_prediction_id = prediction.id
    await session.flush()
    await award(session, user.id, "fortune_seeker")
    return prediction
