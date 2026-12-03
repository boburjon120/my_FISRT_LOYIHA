"""🏆 Leaderboards (daily and all-time)."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User
from app.handlers.common import PRIVATE, MenuButton
from app.keyboards.builders import leaderboard_kb
from app.keyboards.callbacks import LeaderboardCb
from app.localization import Translator
from app.services import leaderboard as lb_service
from app.utils.text import esc

router = Router(name="leaderboard")
MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}


@router.message(PRIVATE, MenuButton("menu.leaderboard"))
async def leaderboard_menu(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    await state.clear()
    await message.answer(_("leaderboard.choose"), reply_markup=leaderboard_kb(user.language))


async def render_board(session: AsyncSession, _: Translator, board: str, period: str) -> str:
    rows = await lb_service.leaderboard(session, board, period)
    text = _("leaderboard.title", board=_(f"leaderboard.boards.{board}"), period=_(f"leaderboard.periods.{period}"))
    if not rows:
        return text + "\n" + _("leaderboard.empty")
    return text + "\n" + "\n".join(
        _("leaderboard.line", medal=MEDALS.get(r.rank, f"{r.rank}."), name=esc(r.name), value=r.value) for r in rows
    )


@router.callback_query(LeaderboardCb.filter(F.board.in_(lb_service.BOARDS) & F.period.in_(lb_service.PERIODS)))
async def cb_board(
    callback: CallbackQuery, callback_data: LeaderboardCb, session: AsyncSession, user: User, _: Translator
) -> None:
    await callback.answer()
    text = await render_board(session, _, callback_data.board, callback_data.period)
    if isinstance(callback.message, Message):
        try:
            await callback.message.edit_text(
                text, reply_markup=leaderboard_kb(user.language, callback_data.board, callback_data.period)
            )
        except TelegramBadRequest:  # "message is not modified"
            pass
