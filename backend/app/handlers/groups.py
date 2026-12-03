"""👥 Group games: trivia, team competitions, challenges, random winner draw, group top."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import ChatMemberUpdatedFilter, Command, JOIN_TRANSITION
from aiogram.types import CallbackQuery, ChatMemberUpdated, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database.models import User
from app.handlers.common import PRIVATE, MenuButton, error_text, name_of
from app.keyboards.callbacks import GroupCb
from app.localization import Translator, t
from app.services import group_games as games
from app.services.group_games import GIVEAWAY, TEAMS, GroupGameError
from app.utils.text import esc

router = Router(name="groups")
GROUP = F.chat.type.in_({"group", "supergroup"})


@router.message(PRIVATE, MenuButton("menu.groups"))
async def groups_info(message: Message, _: Translator) -> None:
    kb = InlineKeyboardBuilder()
    kb.button(text=_("groups.btn_add"), url=f"{get_settings().bot_link}?startgroup=true")
    await message.answer(_("groups.private_info"), reply_markup=kb.as_markup())


@router.my_chat_member(ChatMemberUpdatedFilter(member_status_changed=JOIN_TRANSITION))
async def bot_added(event: ChatMemberUpdated, bot: Bot, user: User | None = None) -> None:
    if event.chat.type in ("group", "supergroup"):
        lang = user.language if user else "uz"
        await bot.send_message(event.chat.id, t("groups.welcome", lang))


@router.message(PRIVATE, Command("trivia", "teams", "challenge", "winner", "top", "teamscore"))
async def group_only(message: Message, _: Translator) -> None:
    await message.answer(_("groups.group_only"))


# --------------------------------------------------------------------------- trivia
@router.message(GROUP, Command("trivia"))
async def cmd_trivia(message: Message, session: AsyncSession, user: User, _: Translator) -> None:
    game, question = await games.start_trivia(session, message.chat.id, user.language, user.telegram_id)
    kb = InlineKeyboardBuilder()
    for i, option in enumerate(question.options):
        kb.button(text=option, callback_data=GroupCb(action="ans", sid=game.id, opt=i))
    kb.adjust(2)
    await message.answer(_("groups.trivia_question", question=esc(question.text)), reply_markup=kb.as_markup())


@router.callback_query(GroupCb.filter(F.action == "ans"))
async def cb_trivia(callback: CallbackQuery, callback_data: GroupCb, session: AsyncSession, user: User, _: Translator) -> None:
    message = callback.message
    if not isinstance(message, Message):
        await callback.answer()
        return
    try:
        outcome = await games.answer_trivia(session, message.chat.id, callback_data.sid, user, callback_data.opt)
    except GroupGameError as exc:
        key = f"groups.{exc.code}" if exc.code.startswith("trivia") else f"errors.{exc.code}"
        await callback.answer(_(key), show_alert=exc.code == "trivia_already")
        return
    if outcome.result == "wrong":
        await callback.answer(_("groups.trivia_wrong"), show_alert=True)
        return
    await callback.answer("🎉")
    text = (message.html_text or "") + "\n\n" + _("groups.trivia_won", name=name_of(user), answer=esc(outcome.answer_text))
    if outcome.team:
        text += " " + ("❄️" if outcome.team == "snow" else "🔥")
    try:
        await message.edit_text(text, reply_markup=None)
    except TelegramBadRequest:
        await message.answer(_("groups.trivia_won", name=name_of(user), answer=esc(outcome.answer_text)))


# --------------------------------------------------------------------------- challenge & top
@router.message(GROUP, Command("challenge"))
async def cmd_challenge(message: Message, user: User, _: Translator) -> None:
    await message.answer(_("groups.challenge", name=name_of(user), challenge=esc(games.random_challenge(user.language))))


@router.message(GROUP, Command("top"))
async def cmd_top(message: Message, session: AsyncSession, _: Translator) -> None:
    rows = await games.top(session, message.chat.id)
    if not rows:
        await message.answer(_("groups.top_empty"))
        return
    medals = {0: "🥇", 1: "🥈", 2: "🥉"}
    lines = [_("groups.top_title")] + [f"{medals.get(i, f'{i + 1}.')} {esc(name)} — <b>{points}</b>" for i, (name, points) in enumerate(rows)]
    await message.answer("\n".join(lines))


# --------------------------------------------------------------------------- giveaway & teams
def _join_kb(_: Translator, game_type: str, sid: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text=_("groups.btn_join"), callback_data=GroupCb(action="join", sid=sid))
    if game_type == GIVEAWAY:
        kb.button(text=_("groups.btn_draw"), callback_data=GroupCb(action="draw", sid=sid))
    else:
        kb.button(text=_("groups.btn_split"), callback_data=GroupCb(action="split", sid=sid))
    kb.adjust(1)
    return kb.as_markup()


def _join_text(_: Translator, game_type: str, count: int) -> str:
    return _("groups.giveaway_start" if game_type == GIVEAWAY else "groups.teams_start", count=count)


@router.message(GROUP, Command("winner"))
@router.message(GROUP, Command("teams"))
async def cmd_joinable(message: Message, session: AsyncSession, user: User, _: Translator) -> None:
    game_type = GIVEAWAY if (message.text or "").lstrip("/").startswith("winner") else TEAMS
    game = await games.start_joinable(session, message.chat.id, game_type, user.telegram_id)
    await message.answer(_join_text(_, game_type, 0), reply_markup=_join_kb(_, game_type, game.id))


async def _game_type(session: AsyncSession, sid: int) -> str | None:
    from app.database.models import GroupSession

    game = await session.get(GroupSession, sid)
    return game.game_type if game else None


@router.callback_query(GroupCb.filter(F.action == "join"))
async def cb_join(callback: CallbackQuery, callback_data: GroupCb, session: AsyncSession, user: User, _: Translator) -> None:
    message = callback.message
    game_type = await _game_type(session, callback_data.sid)
    if not isinstance(message, Message) or game_type not in (GIVEAWAY, TEAMS):
        await callback.answer(_("groups.trivia_closed"))
        return
    try:
        count = await games.join(session, message.chat.id, callback_data.sid, game_type, user)
    except GroupGameError as exc:
        await callback.answer(_(f"groups.{exc.code}"))
        return
    await callback.answer(_("groups.joined"))
    try:
        await message.edit_text(_join_text(_, game_type, count), reply_markup=_join_kb(_, game_type, callback_data.sid))
    except TelegramBadRequest:
        pass


async def _may_manage(bot: Bot, chat_id: int, telegram_id: int, started_by: int | None) -> bool:
    if telegram_id == started_by:
        return True
    try:
        member = await bot.get_chat_member(chat_id, telegram_id)
    except TelegramBadRequest:
        return False
    return member.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR)


@router.callback_query(GroupCb.filter(F.action.in_({"draw", "split"})))
async def cb_manage(
    callback: CallbackQuery, callback_data: GroupCb, session: AsyncSession, bot: Bot, user: User, _: Translator
) -> None:
    from app.database.models import GroupSession

    message = callback.message
    game = await session.get(GroupSession, callback_data.sid)
    if not isinstance(message, Message) or game is None or game.chat_id != message.chat.id:
        await callback.answer(_("groups.trivia_closed"))
        return
    if not await _may_manage(bot, message.chat.id, user.telegram_id, game.started_by):
        await callback.answer(_("groups.draw_forbidden"), show_alert=True)
        return
    try:
        if callback_data.action == "draw":
            winner, count = await games.draw_winner(session, message.chat.id, game.id)
            text = _("groups.winner", name=esc(winner), count=count)
        else:
            snow, fire = await games.split_teams(session, message.chat.id, game.id)
            text = _("groups.teams_split", snow=esc(", ".join(snow)), fire=esc(", ".join(fire)))
    except GroupGameError as exc:
        key = f"groups.{exc.code}"
        await callback.answer(_(key), show_alert=True)
        return
    await callback.answer("🎉")
    await message.edit_text(text, reply_markup=None)


@router.message(GROUP, Command("teamscore"))
async def cmd_teamscore(message: Message, session: AsyncSession, _: Translator) -> None:
    score = await games.team_score(session, message.chat.id)
    if score is None:
        await message.answer(_("groups.no_teams"))
        return
    await message.answer(_("groups.team_score", snow=score["snow"], fire=score["fire"]))


__all__ = ["router", "error_text"]
