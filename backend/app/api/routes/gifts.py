from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response

from app.api.deps import DB, CurrentUser, rate_limited
from app.api.notifier import notify
from app.api.schemas import GiftCreate, GiftCreated, GiftOut, SentGiftOut
from app.config import get_settings
from app.database.models import GiftStatus
from app.keyboards.builders import gift_open_kb
from app.localization import SUPPORTED_LANGUAGES, t
from app.services import gifts as gift_service
from app.services import media
from app.services import users as user_service
from app.utils.text import esc

router = APIRouter(prefix="/gifts", tags=["gifts"])


def _link(token: str) -> str:
    return get_settings().start_link(f"gift_{token}")


def _out(gift, lang: str) -> GiftOut:  # type: ignore[no-untyped-def]
    view = gift_service.recipient_view(gift)
    return GiftOut(
        token=view.token,
        gift_type=view.gift_type,
        message=view.message,
        is_anonymous=view.is_anonymous,
        sender_name=view.sender_name,
        status=view.status,
        created_at=view.created_at,
        opened_at=view.opened_at,
        image_url=f"/api/gifts/{view.token}/image?lang={lang}" if view.status == GiftStatus.OPENED.value else None,
    )


@router.get("/received", response_model=list[GiftOut])
async def received(db: DB, user: CurrentUser) -> list[GiftOut]:
    return [_out(g, user.language) for g in await gift_service.received(db, user)]


@router.get("/sent", response_model=list[SentGiftOut])
async def sent(db: DB, user: CurrentUser) -> list[SentGiftOut]:
    return [
        SentGiftOut(
            token=g.token,
            gift_type=g.gift_type,
            message=g.message,
            is_anonymous=g.is_anonymous,
            recipient_name=g.recipient.name if g.recipient else None,
            status=g.status,
            created_at=g.created_at,
            link=_link(g.token),
        )
        for g in await gift_service.sent(db, user)
    ]


@router.post("", response_model=GiftCreated, dependencies=[Depends(rate_limited)])
async def create(body: GiftCreate, db: DB, user: CurrentUser, tasks: BackgroundTasks) -> GiftCreated:
    recipient = await user_service.get_by_username(db, body.recipient_username) if body.recipient_username else None
    gift = await gift_service.create_gift(
        db, user, gift_type=body.gift_type, message=body.message, is_anonymous=body.is_anonymous, recipient=recipient
    )
    if recipient is not None:
        tasks.add_task(
            notify,
            recipient.telegram_id,
            t("gift.notify_new", recipient.language),
            reply_markup=gift_open_kb(recipient.language, gift.token),
        )
    return GiftCreated(token=gift.token, link=_link(gift.token), delivered_to=recipient.name if recipient else None)


@router.post("/{token}/claim", response_model=GiftOut, dependencies=[Depends(rate_limited)])
async def claim(token: str, db: DB, user: CurrentUser) -> GiftOut:
    gift = await gift_service.get_by_token(db, token)
    if gift is None:
        raise HTTPException(404, detail={"code": "not_found"})
    await gift_service.claim_gift(db, gift, user)
    return _out(gift, user.language)


@router.post("/{token}/open", response_model=GiftOut, dependencies=[Depends(rate_limited)])
async def open_gift(token: str, db: DB, user: CurrentUser, tasks: BackgroundTasks) -> GiftOut:
    gift = await gift_service.get_by_token(db, token)
    if gift is None:
        raise HTTPException(404, detail={"code": "not_found"})
    first_time = gift.status != GiftStatus.OPENED.value
    await gift_service.open_gift(db, gift, user)
    if first_time:
        sender = gift.sender
        tasks.add_task(
            notify,
            sender.telegram_id,
            t(
                "gift.sender_notify_opened",
                sender.language,
                name=esc(user.name),
                gift=t(f"gift.types.{gift.gift_type}", sender.language),
            ),
        )
    return _out(gift, user.language)


@router.get("/{token}/image")
async def gift_image(token: str, db: DB, lang: str = Query(default="uz")) -> Response:
    gift = await gift_service.get_by_token(db, token)
    if gift is None or gift.status != GiftStatus.OPENED.value:
        raise HTTPException(404, detail={"code": "not_found"})
    png = await media.gift_png(gift, lang if lang in SUPPORTED_LANGUAGES else "en")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})
