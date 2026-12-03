"""💌 Greeting card creator."""
from __future__ import annotations

import secrets

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User
from app.handlers.common import NOT_MENU, PRIVATE, MenuButton, error_text, send_main_menu
from app.keyboards.builders import cancel_kb, card_templates_kb
from app.keyboards.callbacks import CardCb
from app.localization import Translator, t_list
from app.services import greetings as greeting_service
from app.services import media
from app.services.greetings import TEXT_MAX_LEN, GreetingError
from app.services.render import CARD_TEMPLATES
from app.utils.text import clean_text, esc

router = Router(name="cards")


class CardForm(StatesGroup):
    recipient = State()
    text = State()
    template = State()


@router.message(PRIVATE, MenuButton("menu.card"))
async def card_start(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    await state.clear()
    await state.set_state(CardForm.recipient)
    await message.answer(_("card.ask_recipient"), reply_markup=cancel_kb(user.language))


@router.message(CardForm.recipient, F.text, NOT_MENU)
async def card_recipient(message: Message, state: FSMContext, _: Translator) -> None:
    name = clean_text(message.text, 40)
    if len(name) < 2:
        await message.answer(error_text(_, "name_too_short"))
        return
    await state.update_data(recipient=name)
    await state.set_state(CardForm.text)
    kb = InlineKeyboardBuilder()
    kb.button(text=_("card.btn_default"), callback_data=CardCb(action="default"))
    await message.answer(_("card.ask_text"), reply_markup=kb.as_markup())


async def _ask_template(message: Message, state: FSMContext, user: User, _: Translator, text: str) -> None:
    await state.update_data(text=text)
    await state.set_state(CardForm.template)
    await message.answer(_("card.choose_template"), reply_markup=card_templates_kb(user.language))


@router.message(CardForm.text, F.text, NOT_MENU)
async def card_text(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    text = clean_text(message.text, TEXT_MAX_LEN)
    if len(text) < 3:
        await message.answer(error_text(_, "message_too_short"))
        return
    await _ask_template(message, state, user, _, text)


@router.callback_query(CardForm.text, CardCb.filter(F.action == "default"))
async def card_default(callback: CallbackQuery, state: FSMContext, user: User, _: Translator) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await _ask_template(callback.message, state, user, _, secrets.choice(t_list("card.default_texts", user.language)))


@router.message(CardForm.recipient, ~F.text)
@router.message(CardForm.text, ~F.text)
async def expect_text(message: Message, _: Translator) -> None:
    await message.answer(_("common.text_expected"))


@router.callback_query(CardForm.template, CardCb.filter(F.action == "tpl"))
async def card_template(
    callback: CallbackQuery, callback_data: CardCb, state: FSMContext, session: AsyncSession, user: User, _: Translator
) -> None:
    if callback_data.value not in CARD_TEMPLATES:
        await callback.answer(error_text(_, "invalid_template"), show_alert=True)
        return
    data = await state.get_data()
    try:
        greeting = await greeting_service.create_greeting(
            session,
            user,
            recipient_name=data.get("recipient", ""),
            text=data.get("text", ""),
            template=callback_data.value,
            language=user.language,
        )
    except GreetingError as exc:
        await callback.answer(error_text(_, exc.code), show_alert=True)
        return
    await state.clear()
    await callback.answer()
    message = callback.message
    if not isinstance(message, Message):
        return
    await message.edit_text(_("card.generating"))
    png = await media.greeting_png(greeting, user.name)
    await message.answer_photo(
        BufferedInputFile(png, filename="qorbobo_card.png"),
        caption=_("card.ready", name=esc(greeting.recipient_name)),
    )
    await send_main_menu(message, user, _)
