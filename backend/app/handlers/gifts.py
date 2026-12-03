"""🎅 Secret gifts: send (link / @username, anonymous / named), claim, open, history."""
from __future__ import annotations

import asyncio

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database.models import Gift, GiftType, User
from app.handlers.common import NOT_MENU, PRIVATE, MenuButton, error_text, name_of, send_main_menu
from app.keyboards.builders import cancel_kb, gift_menu_kb, gift_open_kb, gift_types_kb, share_button, two_buttons
from app.keyboards.callbacks import GiftCb
from app.localization import Translator, t
from app.services import gifts as gift_service
from app.services import media
from app.services import users as user_service
from app.services.gifts import GiftError
from app.utils.notify import safe_send
from app.utils.text import esc

router = Router(name="gifts")


class GiftForm(StatesGroup):
    gift_type = State()
    message = State()
    mode = State()
    delivery = State()
    username = State()


def gift_link(token: str) -> str:
    return get_settings().start_link(f"gift_{token}")


@router.message(PRIVATE, MenuButton("menu.gift"))
async def gift_menu(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    await state.clear()
    await message.answer(_("gift.menu"), reply_markup=gift_menu_kb(user.language))


# --------------------------------------------------------------------------- sending
@router.callback_query(GiftCb.filter(F.action == "send"))
async def cb_send(callback: CallbackQuery, state: FSMContext, user: User, _: Translator) -> None:
    await callback.answer()
    await state.clear()
    await state.set_state(GiftForm.gift_type)
    if isinstance(callback.message, Message):
        await callback.message.answer(_("gift.choose_type"), reply_markup=gift_types_kb(user.language))


@router.callback_query(GiftForm.gift_type, GiftCb.filter(F.action == "type"))
async def cb_type(callback: CallbackQuery, callback_data: GiftCb, state: FSMContext, user: User, _: Translator) -> None:
    if callback_data.value not in {g.value for g in GiftType}:
        await callback.answer(error_text(_, "invalid_gift_type"), show_alert=True)
        return
    await callback.answer()
    await state.update_data(gift_type=callback_data.value)
    await state.set_state(GiftForm.message)
    if isinstance(callback.message, Message):
        await callback.message.edit_text(_(f"gift.types.{callback_data.value}"))
        kb = InlineKeyboardBuilder()
        kb.button(text=_("common.skip"), callback_data=GiftCb(action="skip"))
        await callback.message.answer(_("gift.ask_message"), reply_markup=kb.as_markup())


async def _ask_mode(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    await state.set_state(GiftForm.mode)
    await message.answer(
        _("gift.choose_mode"),
        reply_markup=two_buttons(
            user.language,
            ("gift.btn_anonymous", GiftCb(action="anon")),
            ("gift.btn_named", GiftCb(action="named")),
        ),
    )


@router.message(GiftForm.message, F.text, NOT_MENU)
async def form_message(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    await state.update_data(message=(message.text or "")[: gift_service.MESSAGE_MAX_LEN])
    await _ask_mode(message, state, user, _)


@router.callback_query(GiftForm.message, GiftCb.filter(F.action == "skip"))
async def cb_skip(callback: CallbackQuery, state: FSMContext, user: User, _: Translator) -> None:
    await callback.answer()
    await state.update_data(message="")
    if isinstance(callback.message, Message):
        await _ask_mode(callback.message, state, user, _)


@router.callback_query(GiftForm.mode, GiftCb.filter(F.action.in_({"anon", "named"})))
async def cb_mode(callback: CallbackQuery, callback_data: GiftCb, state: FSMContext, user: User, _: Translator) -> None:
    await callback.answer()
    await state.update_data(anonymous=callback_data.action == "anon")
    await state.set_state(GiftForm.delivery)
    if isinstance(callback.message, Message):
        await callback.message.edit_text(_("gift.choose_delivery"))
        await callback.message.edit_reply_markup(
            reply_markup=two_buttons(
                user.language,
                ("gift.btn_link", GiftCb(action="link")),
                ("gift.btn_username", GiftCb(action="username")),
            )
        )


async def _create_and_report(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    bot: Bot,
    user: User,
    _: Translator,
    recipient: User | None,
) -> None:
    data = await state.get_data()
    try:
        gift = await gift_service.create_gift(
            session,
            user,
            gift_type=data.get("gift_type", ""),
            message=data.get("message", ""),
            is_anonymous=bool(data.get("anonymous")),
            recipient=recipient,
        )
    except GiftError as exc:
        await message.answer(error_text(_, exc.code))
        return
    await state.clear()
    if recipient is not None:
        await send_main_menu(message, user, _, _("gift.delivered", name=name_of(recipient)))
        await safe_send(
            bot,
            recipient,
            t("gift.notify_new", recipient.language),
            reply_markup=gift_open_kb(recipient.language, gift.token),
        )
        return
    link = gift_link(gift.token)
    await send_main_menu(message, user, _, _("gift.created_link", link=link))
    kb = InlineKeyboardBuilder()
    kb.row(share_button(user.language, link, _("gift.share_text")))
    await message.answer("🎁", reply_markup=kb.as_markup())


@router.callback_query(GiftForm.delivery, GiftCb.filter(F.action == "link"))
async def cb_link(
    callback: CallbackQuery, state: FSMContext, session: AsyncSession, bot: Bot, user: User, _: Translator
) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await _create_and_report(callback.message, state, session, bot, user, _, recipient=None)


@router.callback_query(GiftForm.delivery, GiftCb.filter(F.action == "username"))
async def cb_username(callback: CallbackQuery, state: FSMContext, user: User, _: Translator) -> None:
    await callback.answer()
    await state.set_state(GiftForm.username)
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=None)
        await callback.message.answer(_("gift.ask_username"), reply_markup=cancel_kb(user.language))


@router.message(GiftForm.username, F.text, NOT_MENU)
async def form_username(
    message: Message, state: FSMContext, session: AsyncSession, bot: Bot, user: User, _: Translator
) -> None:
    username = (message.text or "").strip().lstrip("@")
    if not username or len(username) > 64 or " " in username:
        await message.answer(error_text(_, "user_not_found"))
        return
    recipient = await user_service.get_by_username(session, username)
    if recipient is not None and recipient.id == user.id:
        await message.answer(error_text(_, "own_gift"))
        return
    if recipient is None:
        await message.answer(_("gift.user_not_registered"))
    await _create_and_report(message, state, session, bot, user, _, recipient=recipient)


@router.message(GiftForm.message, ~F.text)
@router.message(GiftForm.username, ~F.text)
async def expect_text(message: Message, _: Translator) -> None:
    await message.answer(_("common.text_expected"))


# --------------------------------------------------------------------------- receiving
async def claim_from_link(
    message: Message, token: str, session: AsyncSession, bot: Bot, user: User, _: Translator
) -> None:
    gift = await gift_service.get_by_token(session, token)
    if gift is None:
        await message.answer(_("common.invalid_link"))
        return
    try:
        await gift_service.claim_gift(session, gift, user)
    except GiftError as exc:
        await message.answer(error_text(_, exc.code))
        return
    await message.answer(_("gift.notify_new"), reply_markup=gift_open_kb(user.language, gift.token))


async def _send_opened(message: Message, gift: Gift, lang: str, _: Translator) -> None:
    sender = _("gift.from_anonymous") if gift.is_anonymous else _("gift.from_named", name=name_of(gift.sender))
    png = await media.gift_png(gift, lang)
    await message.answer_photo(
        BufferedInputFile(png, filename="qorbobo_gift.png"),
        caption=_("gift.opened_caption", gift=_(f"gift.types.{gift.gift_type}"), sender=sender, message=esc(gift.message)),
    )


@router.callback_query(GiftCb.filter(F.action == "open"))
async def cb_open(
    callback: CallbackQuery, callback_data: GiftCb, session: AsyncSession, bot: Bot, user: User, _: Translator
) -> None:
    gift = await gift_service.get_by_token(session, callback_data.value)
    if gift is None:
        await callback.answer(_("common.invalid_link"), show_alert=True)
        return
    try:
        was_opened = gift.status == "opened"
        await gift_service.open_gift(session, gift, user)
    except GiftError as exc:
        await callback.answer(error_text(_, exc.code), show_alert=True)
        return
    await callback.answer()
    message = callback.message
    if not isinstance(message, Message):
        return
    if not was_opened:  # short unwrapping animation
        for key in ("gift.opening_1", "gift.opening_2", "gift.opening_3"):
            await message.edit_text(_(key))
            await asyncio.sleep(0.6)
    await _send_opened(message, gift, user.language, _)
    if not was_opened:
        sender = gift.sender
        await safe_send(
            bot,
            sender,
            t(
                "gift.sender_notify_opened",
                sender.language,
                name=name_of(user),
                gift=t(f"gift.types.{gift.gift_type}", sender.language),
            ),
        )


@router.callback_query(GiftCb.filter(F.action.in_({"received", "sent"})))
async def cb_history(callback: CallbackQuery, callback_data: GiftCb, session: AsyncSession, user: User, _: Translator) -> None:
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    lines: list[str] = []
    kb = InlineKeyboardBuilder()
    if callback_data.action == "received":
        gifts = await gift_service.received(session, user)
        if not gifts:
            await callback.message.answer(_("gift.received_empty"))
            return
        lines.append(_("gift.received_title"))
        for gift in gifts:
            view = gift_service.recipient_view(gift)  # never exposes anonymous senders
            who = _("gift.from_anonymous") if view.is_anonymous else _("gift.from_named", name=esc(view.sender_name))
            lines.append(_("gift.list_line", gift=_(f"gift.types.{view.gift_type}"), who=who, status=_(f"gift.status.{view.status}")))
            if view.status != "opened":
                kb.button(text=f"{_('gift.btn_open')} · {_(f'gift.types.{view.gift_type}')}", callback_data=GiftCb(action="open", value=view.token))
    else:
        gifts = await gift_service.sent(session, user)
        if not gifts:
            await callback.message.answer(_("gift.sent_empty"))
            return
        lines.append(_("gift.sent_title"))
        for gift in gifts:
            who = name_of(gift.recipient) if gift.recipient else _("gift.to_link")
            lines.append(_("gift.list_line", gift=_(f"gift.types.{gift.gift_type}"), who=who, status=_(f"gift.status.{gift.status}")))
    kb.adjust(1)
    await callback.message.answer("\n".join(lines), reply_markup=kb.as_markup() if list(kb.buttons) else None)
