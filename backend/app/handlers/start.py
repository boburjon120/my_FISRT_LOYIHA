"""/start (with deep links), language selection, /menu, /help, /cancel, /language."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User
from app.handlers import gifts as gift_handlers
from app.handlers import quiz as quiz_handlers
from app.handlers import tree as tree_handlers
from app.handlers.common import PRIVATE, MenuButton, is_cancel, name_of, send_main_menu
from app.keyboards.builders import language_kb
from app.keyboards.callbacks import LangCb
from app.localization import SUPPORTED_LANGUAGES, Translator, t
from app.services import referrals as referral_service
from app.services import users as user_service
from app.utils.notify import safe_send
from app.utils.tokens import StartPayload, parse_start_payload

router = Router(name="start")
router.message.filter(PRIVATE)


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    session: AsyncSession,
    bot: Bot,
    user: User,
    is_new_user: bool,
    _: Translator,
) -> None:
    await state.clear()
    payload = parse_start_payload(command.args)
    invited_by: str | None = None
    if payload is not None and is_new_user:
        referral = await referral_service.register_referral(session, user, payload, is_new_user=True)
        if referral is not None:
            referrer = await session.get(User, referral.referrer_id)
            if referrer is not None:
                invited_by = name_of(referrer)
                await safe_send(bot, referrer, t("referral.new_friend_notify", referrer.language, name=name_of(user)))
    elif command.args and payload is None:
        await message.answer(_("common.invalid_link"))

    if not user.language_selected:
        await state.update_data(pending_start=(payload.kind, payload.token) if payload else None, invited_by=invited_by)
        await message.answer(_("start.welcome"))
        await message.answer(t("lang.choose", user.language), reply_markup=language_kb())
        return

    greeting = _("start.welcome_back", name=name_of(user))
    if invited_by:
        greeting += "\n" + _("start.invited_by", name=invited_by)
    await send_main_menu(message, user, _, greeting)
    if payload is not None:
        await dispatch_payload(message, payload, state, session, bot, user, _)


async def dispatch_payload(
    message: Message,
    payload: StartPayload,
    state: FSMContext,
    session: AsyncSession,
    bot: Bot,
    user: User,
    _: Translator,
) -> None:
    if payload.kind == "tree":
        await tree_handlers.show_visit(message, payload.token, session, user, _)
    elif payload.kind == "quiz":
        await quiz_handlers.begin_attempt(message, payload.token, state, session, user, _)
    elif payload.kind == "gift":
        await gift_handlers.claim_from_link(message, payload.token, session, bot, user, _)


@router.callback_query(LangCb.filter(F.code.in_(SUPPORTED_LANGUAGES)))
async def choose_language(
    callback: CallbackQuery,
    callback_data: LangCb,
    state: FSMContext,
    session: AsyncSession,
    bot: Bot,
    user: User,
) -> None:
    first_time = not user.language_selected
    await user_service.set_language(session, user, callback_data.code)
    _ = Translator(user.language)
    await callback.answer(_("lang.changed"))
    message = callback.message
    if not isinstance(message, Message):
        return
    await message.edit_text(_("lang.changed"))
    data = await state.get_data()
    pending = data.get("pending_start")
    invited_by = data.get("invited_by")
    await state.clear()
    greeting = _("start.invited_by", name=invited_by) if (first_time and invited_by) else None
    await send_main_menu(message, user, _, greeting)
    if first_time and pending:
        await dispatch_payload(message, StartPayload(kind=pending[0], token=pending[1]), state, session, bot, user, _)


@router.message(Command("language"))
async def cmd_language(message: Message, user: User) -> None:
    await message.answer(t("lang.choose", user.language), reply_markup=language_kb())


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    await state.clear()
    await send_main_menu(message, user, _)


@router.message(Command("help"))
async def cmd_help(message: Message, _: Translator) -> None:
    await message.answer(_("help.text"))


@router.message(Command("cancel"))
@router.message(is_cancel())
async def cmd_cancel(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    current = await state.get_state()
    await state.clear()
    if current is None and message.text and message.text.startswith("/"):
        await message.answer(_("common.nothing_to_cancel"))
    await send_main_menu(message, user, _, _("common.cancelled") if current else None)


__all__ = ["router", "MenuButton"]
