"""Glue between domain objects and the renderer (runs Pillow in a worker thread)."""
from __future__ import annotations

import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Gift, Greeting, Prediction, Tree
from app.localization import t
from app.services import render
from app.services import trees as tree_service


async def tree_png(session: AsyncSession, tree: Tree, lang: str) -> bytes:
    info = await tree_service.summary(session, tree)
    decorations = [(d.kind, d.slot) for d in await tree_service.list_decorations(session, tree)]
    return await asyncio.to_thread(
        render.render_tree,
        theme=tree.theme,
        seed=tree.token,
        title=t("tree.image_title", lang, name=tree.display_name),
        subtitle=t(
            "tree.image_stats",
            lang,
            messages=info.messages,
            decorations=info.decorations,
            reactions=sum(info.reactions.values()),
        ),
        footer=t("tree.image_footer", lang),
        decorations=decorations,
    )


async def greeting_png(greeting: Greeting, sender_name: str) -> bytes:
    lang = greeting.language
    return await asyncio.to_thread(
        render.render_greeting_card,
        template=greeting.template,
        seed=greeting.token,
        headline=t("card.headline", lang),
        salutation=t("card.salutation", lang, name=greeting.recipient_name),
        body=greeting.text,
        signature=t("card.signature", lang, name=sender_name),
    )


async def prediction_png(prediction: Prediction) -> bytes:
    lang = prediction.language
    return await asyncio.to_thread(
        render.render_prediction_card,
        category=prediction.category,
        category_label=t(f"prediction.categories.{prediction.category}", lang),
        text=prediction.text,
        disclaimer=t("prediction.disclaimer", lang),
        seed=str(prediction.id),
    )


async def gift_png(gift: Gift, lang: str) -> bytes:
    sender = t("gift.from_anonymous", lang) if gift.is_anonymous else t("gift.from_named", lang, name=gift.sender.name)
    return await asyncio.to_thread(
        render.render_gift_card,
        gift_type=gift.gift_type,
        title=t(f"gift.types.{gift.gift_type}", lang),
        message=gift.message,
        sender_line=sender,
        seed=gift.token,
    )
