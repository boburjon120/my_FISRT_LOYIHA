from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy import select

from app.api.deps import DB, CurrentUser, rate_limited
from app.api.schemas import DecorationIn, ReactionIn, TreeCreate, TreeMessageIn, TreeMessageOut, TreeOut
from app.config import get_settings
from app.database.models import Tree, TreeDecoration, TreeReaction, TreeTheme, User
from app.api.notifier import notify
from app.localization import SUPPORTED_LANGUAGES, t, t_list
from app.utils.text import esc
from app.services import media
from app.services import trees as tree_service

router = APIRouter(prefix="/trees", tags=["trees"])


async def _tree_out(db: DB, tree: Tree, viewer: User) -> TreeOut:
    info = await tree_service.summary(db, tree)
    owner = await db.get(User, tree.owner_id)
    my_reaction = await db.scalar(
        select(TreeReaction.emoji).where(TreeReaction.tree_id == tree.id, TreeReaction.user_id == viewer.id)
    )
    decorated = await db.scalar(
        select(TreeDecoration.id).where(TreeDecoration.tree_id == tree.id, TreeDecoration.user_id == viewer.id)
    )
    return TreeOut(
        token=tree.token,
        display_name=tree.display_name,
        theme=tree.theme,
        is_owner=tree.owner_id == viewer.id,
        owner_name=owner.name if owner else tree.display_name,
        messages=info.messages,
        decorations=info.decorations,
        reactions=info.reactions,
        views=tree.views,
        link=get_settings().start_link(f"tree_{tree.token}"),
        image_url=f"/api/trees/{tree.token}/image?lang={viewer.language}&v={info.messages}-{info.decorations}-{sum(info.reactions.values())}-{tree.theme}",
        answers=dict(tree.answers or {}),
        my_reaction=my_reaction,
        decorated_by_me=bool(decorated),
    )


async def _get_tree(db: DB, token: str) -> Tree:
    tree = await tree_service.get_by_token(db, token)
    if tree is None:
        raise HTTPException(404, detail={"code": "not_found"})
    return tree


@router.get("/meta")
async def tree_meta(user: CurrentUser) -> dict:
    return {
        "themes": [theme.value for theme in TreeTheme],
        "questions": t_list("tree.questions", user.language),
        "decorations": ["ball", "star", "bell", "candy", "gift", "snowflake", "heart"],
        "reactions": list(tree_service.REACTIONS),
    }


@router.get("/me", response_model=TreeOut | None)
async def my_tree(db: DB, user: CurrentUser) -> TreeOut | None:
    tree = await tree_service.get_by_owner(db, user.id)
    return await _tree_out(db, tree, user) if tree else None


@router.post("", response_model=TreeOut, dependencies=[Depends(rate_limited)])
async def create_tree(body: TreeCreate, db: DB, user: CurrentUser) -> TreeOut:
    tree = await tree_service.create_or_update_tree(
        db, user, display_name=body.display_name, answers=body.answers, theme=body.theme
    )
    return await _tree_out(db, tree, user)


@router.get("/{token}", response_model=TreeOut)
async def get_tree(token: str, db: DB, user: CurrentUser, visit: bool = False) -> TreeOut:
    tree = await _get_tree(db, token)
    if visit:
        await tree_service.register_visit(db, tree, user)
    return await _tree_out(db, tree, user)


@router.get("/{token}/image", responses={200: {"content": {"image/png": {}}}})
async def tree_image(token: str, db: DB, lang: str = Query(default="uz")) -> Response:
    """Public by unguessable token, so it can be used directly in <img src>."""
    tree = await _get_tree(db, token)
    png = await media.tree_png(db, tree, lang if lang in SUPPORTED_LANGUAGES else "en")
    return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=60"})


@router.get("/{token}/messages", response_model=list[TreeMessageOut])
async def tree_messages(token: str, db: DB, user: CurrentUser, offset: int = 0) -> list[TreeMessageOut]:
    tree = await _get_tree(db, token)
    if tree.owner_id != user.id:  # greetings are private to the tree owner
        raise HTTPException(403, detail={"code": "forbidden"})
    messages = await tree_service.list_messages(db, tree, limit=30, offset=max(0, offset))
    return [TreeMessageOut(id=m.id, author=m.author.name, text=m.text, created_at=m.created_at) for m in messages]


@router.post("/{token}/messages", status_code=201, dependencies=[Depends(rate_limited)])
async def add_message(token: str, body: TreeMessageIn, db: DB, user: CurrentUser, tasks: BackgroundTasks) -> dict:
    tree = await _get_tree(db, token)
    message = await tree_service.add_message(db, tree, user, body.text)
    owner = await db.get(User, tree.owner_id)
    if owner and owner.id != user.id:
        tasks.add_task(
            notify,
            owner.telegram_id,
            t("tree.new_message_notify", owner.language, author=esc(user.name), text=esc(message.text)),
        )
    return {"id": message.id}


@router.post("/{token}/decorations", status_code=201, dependencies=[Depends(rate_limited)])
async def add_decoration(token: str, body: DecorationIn, db: DB, user: CurrentUser, tasks: BackgroundTasks) -> dict:
    tree = await _get_tree(db, token)
    decoration = await tree_service.add_decoration(db, tree, user, body.kind)
    owner = await db.get(User, tree.owner_id)
    if owner and owner.id != user.id:
        tasks.add_task(
            notify,
            owner.telegram_id,
            t(
                "tree.new_decoration_notify",
                owner.language,
                author=esc(user.name),
                decoration=t(f"tree.decorations.{decoration.kind}", owner.language),
            ),
        )
    return {"id": decoration.id, "slot": decoration.slot}


@router.post("/{token}/reactions", dependencies=[Depends(rate_limited)])
async def set_reaction(token: str, body: ReactionIn, db: DB, user: CurrentUser) -> dict:
    tree = await _get_tree(db, token)
    reaction = await tree_service.set_reaction(db, tree, user, body.emoji)
    return {"emoji": reaction.emoji}
