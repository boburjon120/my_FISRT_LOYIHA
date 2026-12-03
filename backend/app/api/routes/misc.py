"""Greeting cards, predictions, leaderboard, referrals."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.deps import DB, CurrentUser, rate_limited
from app.api.schemas import GreetingCreate, GreetingOut, LeaderboardRowOut, PredictionIn, PredictionOut
from app.database.models import Prediction
from app.services import greetings as greeting_service
from app.services import leaderboard as lb_service
from app.services import media
from app.services import predictions as prediction_service
from app.services.render import CARD_TEMPLATES

router = APIRouter(tags=["fun"])


@router.get("/greetings/templates")
async def templates() -> list[str]:
    return list(CARD_TEMPLATES)


@router.get("/greetings", response_model=list[GreetingOut])
async def my_greetings(db: DB, user: CurrentUser) -> list[GreetingOut]:
    return [
        GreetingOut(
            token=g.token,
            recipient_name=g.recipient_name,
            template=g.template,
            image_url=f"/api/greetings/{g.token}/image",
            created_at=g.created_at,
        )
        for g in await greeting_service.list_sent(db, user)
    ]


@router.post("/greetings", response_model=GreetingOut, dependencies=[Depends(rate_limited)])
async def create_greeting(body: GreetingCreate, db: DB, user: CurrentUser) -> GreetingOut:
    greeting = await greeting_service.create_greeting(
        db, user, recipient_name=body.recipient_name, text=body.text, template=body.template, language=user.language
    )
    return GreetingOut(
        token=greeting.token,
        recipient_name=greeting.recipient_name,
        template=greeting.template,
        image_url=f"/api/greetings/{greeting.token}/image",
        created_at=greeting.created_at,
    )


@router.get("/greetings/{token}/image")
async def greeting_image(token: str, db: DB) -> Response:
    greeting = await greeting_service.get_by_token(db, token)
    if greeting is None:
        raise HTTPException(404, detail={"code": "not_found"})
    await db.refresh(greeting, ["sender"])
    png = await media.greeting_png(greeting, greeting.sender.name)
    return Response(
        png,
        media_type="image/png",
        headers={
            "Cache-Control": "private, max-age=3600",
            "Content-Disposition": f'inline; filename="qorbobo_2027_{token}.png"',
        },
    )


@router.post("/predictions", response_model=PredictionOut, dependencies=[Depends(rate_limited)])
async def predict(body: PredictionIn, db: DB, user: CurrentUser) -> PredictionOut:
    prediction = await prediction_service.random_prediction(db, user, body.category)
    return PredictionOut(
        id=prediction.id,
        category=prediction.category,
        text=prediction.text,
        image_url=f"/api/predictions/{prediction.id}/image",
    )


@router.get("/predictions/{prediction_id}/image")
async def prediction_image(prediction_id: int, db: DB) -> Response:
    prediction = await db.get(Prediction, prediction_id)
    if prediction is None or not prediction.is_active:
        raise HTTPException(404, detail={"code": "not_found"})
    png = await media.prediction_png(prediction)
    return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/leaderboard/{board}", response_model=list[LeaderboardRowOut])
async def leaderboard(board: str, db: DB, user: CurrentUser, period: str = "all") -> list[LeaderboardRowOut]:
    if board not in lb_service.BOARDS or period not in lb_service.PERIODS:
        raise HTTPException(404, detail={"code": "not_found"})
    rows = await lb_service.leaderboard(db, board, period)
    return [LeaderboardRowOut(rank=r.rank, name=r.name, value=r.value, is_me=r.user_id == user.id) for r in rows]
