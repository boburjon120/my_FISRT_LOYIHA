"""👤 Profile, ⚙️ settings, referral link, personal-data deletion."""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database.models import User
from app.handlers.common import NOT_MENU, PRIVATE, MenuButton, error_text, send_main_menu
from app.keyboards.builders import cancel_kb, delete_confirm_kb, language_kb, profile_kb, settings_kb, share_button
from app.keyboards.callbacks import ProfileCb
from app.localization import Translator, t
from app.services import referrals as referral_service
from app.services import users as user_service
from app.utils.text import esc

router = Router(name="profile")


class ProfileForm(StatesGroup):
    name = State()


def referral_link(user: User) -> str:
    return get_settings().start_link(f"ref_{user.referral_code}")


async def profile_text(session: AsyncSession, user: User, _: Translator) -> str:
    stats = await user_service.profile_stats(session, user)
    achievements = "\n".join(_(f"achievements.{code}") for code in stats.achievements) or _("profile.no_achievements")
    return _(
        "profile.text",
        name=esc(user.name),
        telegram_id=user.telegram_id,
        username=f"@{esc(user.username)}" if user.username else _("profile.no_username"),
        language=_("lang.name"),
        registered=user.created_at.strftime("%Y-%m-%d"),
        tree=_("profile.tree_yes") if stats.has_tree else _("profile.tree_no"),
        tree_messages=stats.tree_messages,
        quizzes_created=stats.quizzes_created,
        quizzes_taken=stats.quizzes_taken,
        gifts_received=stats.gifts_received,
        gifts_sent=stats.gifts_sent,
        greetings_sent=stats.greetings_sent,
        referrals=stats.referrals,
        achievements=achievements,
    )


@router.message(PRIVATE, Command("profile"))
@router.message(PRIVATE, MenuButton("menu.profile"))
async def show_profile(message: Message, state: FSMContext, session: AsyncSession, user: User, _: Translator) -> None:
    await state.clear()
    await message.answer(await profile_text(session, user, _), reply_markup=profile_kb(user.language))


@router.message(PRIVATE, MenuButton("menu.settings"))
async def show_settings(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    await state.clear()
    await message.answer(_("settings.text", language=_("lang.name")), reply_markup=settings_kb(user.language))


@router.callback_query(ProfileCb.filter(F.action == "language"))
async def cb_language(callback: CallbackQuery, user: User) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.answer(t("lang.choose", user.language), reply_markup=language_kb())


@router.callback_query(ProfileCb.filter(F.action == "invite"))
async def cb_invite(callback: CallbackQuery, session: AsyncSession, user: User, _: Translator) -> None:
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    link = referral_link(user)
    count = await referral_service.count_referrals(session, user.id)
    kb = InlineKeyboardBuilder()
    kb.row(share_button(user.language, link, _("referral.share_text")))
    await callback.message.answer(_("referral.text", link=link, count=count), reply_markup=kb.as_markup())


@router.callback_query(ProfileCb.filter(F.action == "name"))
async def cb_name(callback: CallbackQuery, state: FSMContext, user: User, _: Translator) -> None:
    await callback.answer()
    await state.set_state(ProfileForm.name)
    if isinstance(callback.message, Message):
        await callback.message.answer(_("profile.ask_name"), reply_markup=cancel_kb(user.language))


@router.message(ProfileForm.name, F.text, NOT_MENU)
async def form_name(message: Message, state: FSMContext, session: AsyncSession, user: User, _: Translator) -> None:
    try:
        name = await user_service.set_display_name(session, user, message.text or "")
    except ValueError:
        await message.answer(error_text(_, "name_too_short"))
        return
    await state.clear()
    await send_main_menu(message, user, _, _("profile.name_saved", name=esc(name)))


@router.callback_query(ProfileCb.filter(F.action == "delete"))
async def cb_delete(callback: CallbackQuery, user: User, _: Translator) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.answer(_("profile.delete_confirm"), reply_markup=delete_confirm_kb(user.language))


@router.callback_query(ProfileCb.filter(F.action == "delete_yes"))
async def cb_delete_yes(callback: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, _: Translator) -> None:
    await state.clear()
    await user_service.delete_user_data(session, user)
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.edit_text(_("profile.deleted"))
        await callback.message.answer("👋", reply_markup=ReplyKeyboardRemove())
