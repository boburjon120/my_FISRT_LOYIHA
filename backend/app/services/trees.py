"""Personal Christmas trees: creation, visits, greetings, decorations, reactions."""
from __future__ import annotations

import random
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.models import DecorationKind, Tree, TreeDecoration, TreeMessage, TreeReaction, TreeTheme, User
from app.services.achievements import award
from app.utils.text import clean_text
from app.utils.tokens import generate_token

QUESTION_COUNT = 10
DECORATION_SLOTS = 36
MAX_MESSAGES_PER_VISITOR = 3
MESSAGE_MAX_LEN = 300
ANSWER_MAX_LEN = 120
REACTIONS = ("❤️", "🎄", "✨", "🎅", "😍", "🔥")
STAR_HOST_THRESHOLD = 10


class TreeError(Exception):
    """Domain error; `code` maps to a localization key `errors.<code>`."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(slots=True)
class TreeSummary:
    tree: Tree
    messages: int
    decorations: int
    reactions: dict[str, int]


async def get_by_owner(session: AsyncSession, user_id: int) -> Tree | None:
    return await session.scalar(select(Tree).where(Tree.owner_id == user_id))


async def get_by_token(session: AsyncSession, token: str, *, with_details: bool = False) -> Tree | None:
    stmt = select(Tree).where(Tree.token == token)
    if with_details:
        stmt = stmt.options(selectinload(Tree.decorations), selectinload(Tree.owner))
    return await session.scalar(stmt)


async def create_or_update_tree(
    session: AsyncSession, owner: User, *, display_name: str, answers: list[str], theme: str
) -> Tree:
    name = clean_text(display_name, 64)
    if len(name) < 2:
        raise TreeError("name_too_short")
    if theme not in {t.value for t in TreeTheme}:
        raise TreeError("invalid_theme")
    if len(answers) != QUESTION_COUNT:
        raise TreeError("answers_required")
    cleaned = [clean_text(a, ANSWER_MAX_LEN) for a in answers]
    if any(not a for a in cleaned):
        raise TreeError("answers_required")
    answer_map = {f"q{i + 1}": a for i, a in enumerate(cleaned)}

    tree = await get_by_owner(session, owner.id)
    if tree is None:
        tree = Tree(owner_id=owner.id, token=generate_token(), display_name=name, theme=theme, answers=answer_map)
        session.add(tree)
    else:  # keep the token so already shared links stay valid
        tree.display_name = name
        tree.theme = theme
        tree.answers = answer_map
    if not owner.display_name:
        owner.display_name = name
    await session.flush()
    await award(session, owner.id, "tree_owner")
    return tree


async def set_theme(session: AsyncSession, tree: Tree, theme: str) -> None:
    if theme not in {t.value for t in TreeTheme}:
        raise TreeError("invalid_theme")
    tree.theme = theme
    await session.flush()


async def register_visit(session: AsyncSession, tree: Tree, visitor: User) -> None:
    if tree.owner_id != visitor.id:
        tree.views = (tree.views or 0) + 1
        await session.flush()


async def add_message(session: AsyncSession, tree: Tree, author: User, text: str) -> TreeMessage:
    cleaned = clean_text(text, MESSAGE_MAX_LEN)
    if len(cleaned) < 2:
        raise TreeError("message_too_short")
    sent = await session.scalar(
        select(func.count(TreeMessage.id)).where(TreeMessage.tree_id == tree.id, TreeMessage.author_id == author.id)
    )
    if (sent or 0) >= MAX_MESSAGES_PER_VISITOR:
        raise TreeError("message_limit")
    message = TreeMessage(tree_id=tree.id, author_id=author.id, text=cleaned)
    session.add(message)
    await session.flush()
    total = await session.scalar(select(func.count(TreeMessage.id)).where(TreeMessage.tree_id == tree.id))
    if (total or 0) >= STAR_HOST_THRESHOLD:
        await award(session, tree.owner_id, "star_host")
    return message


async def add_decoration(session: AsyncSession, tree: Tree, user: User, kind: str) -> TreeDecoration:
    if kind not in {k.value for k in DecorationKind}:
        raise TreeError("invalid_decoration")
    existing = await session.scalar(
        select(TreeDecoration.id).where(TreeDecoration.tree_id == tree.id, TreeDecoration.user_id == user.id)
    )
    if existing:
        raise TreeError("already_decorated")
    used = set(await session.scalars(select(TreeDecoration.slot).where(TreeDecoration.tree_id == tree.id)))
    free = [s for s in range(DECORATION_SLOTS) if s not in used]
    if not free:
        raise TreeError("tree_full")
    for slot in random.sample(free, k=min(len(free), 5)):
        decoration = TreeDecoration(tree_id=tree.id, user_id=user.id, kind=kind, slot=slot)
        try:
            async with session.begin_nested():
                session.add(decoration)
                await session.flush()
        except IntegrityError:
            # slot taken concurrently, or this user decorated concurrently
            if await session.scalar(
                select(TreeDecoration.id).where(TreeDecoration.tree_id == tree.id, TreeDecoration.user_id == user.id)
            ):
                raise TreeError("already_decorated") from None
            continue
        if user.id != tree.owner_id:
            await award(session, user.id, "decorator")
        return decoration
    raise TreeError("tree_full")


async def set_reaction(session: AsyncSession, tree: Tree, user: User, emoji: str) -> TreeReaction:
    if emoji not in REACTIONS:
        raise TreeError("invalid_reaction")
    reaction = await session.scalar(
        select(TreeReaction).where(TreeReaction.tree_id == tree.id, TreeReaction.user_id == user.id)
    )
    if reaction is None:
        reaction = TreeReaction(tree_id=tree.id, user_id=user.id, emoji=emoji)
        session.add(reaction)
    else:
        reaction.emoji = emoji
    await session.flush()
    return reaction


async def summary(session: AsyncSession, tree: Tree) -> TreeSummary:
    messages = await session.scalar(select(func.count(TreeMessage.id)).where(TreeMessage.tree_id == tree.id))
    decorations = await session.scalar(select(func.count(TreeDecoration.id)).where(TreeDecoration.tree_id == tree.id))
    rows = await session.execute(
        select(TreeReaction.emoji, func.count(TreeReaction.id))
        .where(TreeReaction.tree_id == tree.id)
        .group_by(TreeReaction.emoji)
    )
    return TreeSummary(
        tree=tree,
        messages=int(messages or 0),
        decorations=int(decorations or 0),
        reactions={emoji: int(n) for emoji, n in rows.all()},
    )


async def list_messages(session: AsyncSession, tree: Tree, limit: int = 20, offset: int = 0) -> list[TreeMessage]:
    stmt = (
        select(TreeMessage)
        .where(TreeMessage.tree_id == tree.id)
        .options(selectinload(TreeMessage.author))
        .order_by(TreeMessage.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(await session.scalars(stmt))


async def list_decorations(session: AsyncSession, tree: Tree) -> list[TreeDecoration]:
    return list(await session.scalars(select(TreeDecoration).where(TreeDecoration.tree_id == tree.id)))
