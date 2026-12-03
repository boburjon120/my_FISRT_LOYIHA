"""End-to-end bot tests: real Dispatcher + handlers + DB, with a fake Telegram transport."""
from __future__ import annotations

import itertools
from datetime import datetime, timezone
from typing import Any

import pytest_asyncio
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, TelegramMethod
from aiogram.methods.base import TelegramType
from aiogram.types import CallbackQuery, Chat, Message, Update, User
from sqlalchemy import select

from app.bot import create_bot, create_dispatcher
from app.database.models import Quiz, QuizAttempt, Referral, Tree, TreeMessage
from app.database.models import User as DbUser
from app.database.session import get_sessionmaker
from app.services.trees import QUESTION_COUNT

_ids = itertools.count(1)


class FakeSession(BaseSession):
    """Records every Bot API call and returns a plausible response."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[TelegramMethod[Any]] = []

    async def make_request(self, bot: Bot, method: TelegramMethod[TelegramType], timeout: int | None = None) -> Any:
        self.calls.append(method)
        if isinstance(method, AnswerCallbackQuery):
            return True
        chat_id = getattr(method, "chat_id", None)
        if chat_id is not None or hasattr(method, "message_id"):
            return Message(
                message_id=next(_ids),
                date=datetime.now(timezone.utc),
                chat=Chat(id=chat_id or 1, type="private"),
                text=getattr(method, "text", None) or "ok",
            )
        return True

    async def close(self) -> None:  # pragma: no cover
        pass

    async def stream_content(self, *args: Any, **kwargs: Any):  # type: ignore[no-untyped-def]  # pragma: no cover
        yield b""

    # helpers ---------------------------------------------------------------
    def texts(self, chat_id: int | None = None) -> list[str]:
        out = []
        for call in self.calls:
            if chat_id is not None and getattr(call, "chat_id", None) != chat_id:
                continue
            text = getattr(call, "text", None) or getattr(call, "caption", None)
            if text:
                out.append(text)
        return out

    def last_markup(self, chat_id: int):  # type: ignore[no-untyped-def]
        for call in reversed(self.calls):
            if getattr(call, "chat_id", None) == chat_id and getattr(call, "reply_markup", None) is not None:
                markup = call.reply_markup
                if hasattr(markup, "inline_keyboard"):
                    return markup
        raise AssertionError("no inline markup")

    def methods(self) -> list[str]:
        return [type(c).__name__ for c in self.calls]


class Harness:
    def __init__(self) -> None:
        self.fake = FakeSession()
        self.bot = create_bot("123456:TEST-TOKEN-not-real")
        self.bot.session = self.fake
        self.dp = create_dispatcher()
        self.update_ids = itertools.count(1)

    def _user(self, uid: int, name: str, lang: str = "en") -> User:
        return User(id=uid, is_bot=False, first_name=name, language_code=lang, username=f"user{uid}")

    async def send(self, uid: int, text: str, name: str = "User", lang: str = "en") -> None:
        msg = Message(
            message_id=next(_ids),
            date=datetime.now(timezone.utc),
            chat=Chat(id=uid, type="private"),
            from_user=self._user(uid, name, lang),
            text=text,
            entities=[{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}] if text.startswith("/") else None,
        )
        await self.dp.feed_update(self.bot, Update(update_id=next(self.update_ids), message=msg))

    async def press(self, uid: int, data: str, name: str = "User", chat_type: str = "private", chat_id: int | None = None) -> None:
        message = Message(
            message_id=next(_ids),
            date=datetime.now(timezone.utc),
            chat=Chat(id=chat_id or uid, type=chat_type),
            text="button",
        )
        cb = CallbackQuery(id=str(next(_ids)), from_user=self._user(uid, name), chat_instance="ci", data=data, message=message)
        await self.dp.feed_update(self.bot, Update(update_id=next(self.update_ids), callback_query=cb))

    def button_data(self, chat_id: int, predicate) -> str:  # type: ignore[no-untyped-def]
        markup = self.fake.last_markup(chat_id)
        for row in markup.inline_keyboard:
            for button in row:
                if button.callback_data and predicate(button):
                    return button.callback_data
        raise AssertionError("button not found")


@pytest_asyncio.fixture
async def h(engine):  # type: ignore[no-untyped-def]
    from app.database.session import session_scope
    from app.services.predictions import seed_predictions

    async with session_scope() as s:  # done by the bot's on_startup in production
        await seed_predictions(s)
    return Harness()


async def db_scalar(stmt):  # type: ignore[no-untyped-def]
    async with get_sessionmaker()() as s:
        return await s.scalar(stmt)


async def test_start_language_and_menu(h):
    await h.send(1, "/start", "Ali", "ru")
    assert any("Добро пожаловать" in t for t in h.fake.texts(1))
    await h.press(1, "lang:uz")
    assert any("Asosiy menyu" in t for t in h.fake.texts(1))
    user = await db_scalar(select(DbUser).where(DbUser.telegram_id == 1))
    assert user.language == "uz" and user.language_selected
    await h.send(1, "🏆 Reyting")
    assert "Reytingni tanlang" in h.fake.texts(1)[-1]
    await h.send(1, "/help")
    assert "yordam" in h.fake.texts(1)[-1]
    await h.send(1, "random text")
    assert "Tushunmadim" in h.fake.texts(1)[-1]


async def test_tree_wizard_visit_greeting_and_referral(h):
    await h.send(1, "/start", "Owner")
    await h.press(1, "lang:en")
    await h.send(1, "🎄 My tree")
    assert "don't have a tree" in h.fake.texts(1)[-1]
    await h.press(1, "tr:create:")
    await h.send(1, "Owner Tree")
    for i in range(QUESTION_COUNT):
        await h.send(1, f"answer number {i}")
    assert "Choose a theme" in h.fake.texts(1)[-1]
    await h.press(1, "th:emerald:new")
    tree = await db_scalar(select(Tree))
    assert tree is not None and tree.theme == "emerald" and len(tree.answers) == 10
    assert "SendPhoto" in h.fake.methods()

    # a brand-new friend opens the share link
    await h.send(2, f"/start tree_{tree.token}", "Friend")
    await h.press(2, "lang:en")  # pending deep link is processed after language choice
    assert any("You are visiting" in t for t in h.fake.texts(2))
    assert any("joined QORBOBO 2027 via your link" in t for t in h.fake.texts(1))
    assert await db_scalar(select(Referral.id)) is not None

    await h.press(2, f"tr:greet:{tree.token}")
    await h.send(2, "🎁 Friendship test")  # menu button escapes the wizard instead of being saved
    assert await db_scalar(select(TreeMessage.id)) is None
    await h.press(2, f"tr:greet:{tree.token}")
    await h.send(2, "Happy New Year, friend!")
    assert await db_scalar(select(TreeMessage.text)) == "Happy New Year, friend!"
    assert any("New greeting on your tree" in t for t in h.fake.texts(1))

    await h.press(2, f"td:{tree.token}:star")
    assert any("now hangs on the tree" in t for t in h.fake.texts(2))

    # second /start by same friend does not create another referral
    await h.send(2, f"/start tree_{tree.token}", "Friend")
    async with get_sessionmaker()() as s:
        assert len((await s.scalars(select(Referral))).all()) == 1


async def test_quiz_create_and_take(h):
    await h.send(1, "/start", "Owner")
    await h.press(1, "lang:en")
    await h.press(1, "qz:create:")
    # one custom question, the rest from the bank
    await h.press(1, "qz:custom:")
    await h.send(1, "My favourite city?")
    await h.send(1, "Tashkent\nSamarkand\nBukhara")
    await h.press(1, "qp:1")
    for _ in range(9):
        await h.press(1, "qp:0")
    quiz = await db_scalar(select(Quiz))
    assert quiz is not None
    assert any("Your test is ready" in t for t in h.fake.texts(1))

    await h.send(2, f"/start quiz_{quiz.token}", "Friend")
    await h.press(2, "lang:en")
    for _ in range(10):
        data = h.button_data(2, lambda b: b.callback_data.startswith("qa:"))
        await h.press(2, data)
    attempt = await db_scalar(select(QuizAttempt))
    assert attempt.completed_at is not None and attempt.total == 10
    assert any("took your test" in t for t in h.fake.texts(1))


async def test_gift_prediction_card_profile(h):
    await h.send(1, "/start", "Santa")
    await h.press(1, "lang:en")
    await h.press(1, "gf:send:")
    await h.press(1, "gf:type:winter_surprise")
    await h.send(1, "For you!")
    await h.press(1, "gf:anon:")
    await h.press(1, "gf:link:")
    link = next(t for t in h.fake.texts(1) if "gift_" in t)
    token = link.split("gift_")[1].split()[0]

    await h.send(2, f"/start gift_{token}", "Lucky")
    await h.press(2, "lang:en")
    await h.press(2, f"gf:open:{token}")
    captions = h.fake.texts(2)
    assert any("Secret Santa" in t for t in captions) and not any("Santa</b>" in t for t in captions)
    assert any("opened your gift" in t for t in h.fake.texts(1))

    await h.press(1, "pr:love")
    assert any("Love" in t and "entertainment" in t for t in h.fake.texts(1))

    await h.send(1, "💌 Greeting card")
    await h.send(1, "Aziza")
    await h.press(1, "cd:default:")
    await h.press(1, "cd:tpl:northern_lights")
    assert any("card is ready" in t for t in h.fake.texts(1))

    await h.send(1, "/profile")
    profile = h.fake.texts(1)[-1]
    assert "Gifts sent: 1" in profile and "Cards created: 1" in profile


async def test_group_trivia(h):
    group = -100500
    await h.send(1, "/start", "A")  # register
    await h.dp.feed_update(
        h.bot,
        Update(
            update_id=next(h.update_ids),
            message=Message(
                message_id=next(_ids),
                date=datetime.now(timezone.utc),
                chat=Chat(id=group, type="supergroup"),
                from_user=h._user(1, "A"),
                text="/trivia",
                entities=[{"type": "bot_command", "offset": 0, "length": 7}],
            ),
        ),
    )
    assert "Christmas quiz" in h.fake.texts(group)[-1] or "viktorina" in h.fake.texts(group)[-1]
    from app.database.models import GroupSession
    from app.services.group_games import trivia_question

    game = await db_scalar(select(GroupSession))
    answer = trivia_question(game.state["q"], game.state["lang"]).answer
    await h.press(1, f"gg:ans:{game.id}:{answer}", chat_type="supergroup", chat_id=group)
    game = await db_scalar(select(GroupSession))
    assert game.is_active is False and game.state["winner"] == 1
