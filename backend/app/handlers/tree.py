"""🎄 Personal Christmas tree: creation wizard, owner view, friend visits."""
from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database.models import DecorationKind, Tree, TreeTheme, User
from app.handlers.common import NOT_MENU, PRIVATE, MenuButton, error_text, name_of, send_main_menu
from app.keyboards.builders import (
    cancel_kb,
    create_tree_kb,
    decoration_kb,
    own_tree_kb,
    reaction_kb,
    theme_kb,
    visit_tree_kb,
)
from app.keyboards.callbacks import ThemeCb, TreeCb, TreeDecoCb, TreeReactCb
from app.localization import Translator, t, t_list
from app.services import media
from app.services import trees as tree_service
from app.services.trees import ANSWER_MAX_LEN, QUESTION_COUNT, REACTIONS, TreeError
from app.utils.notify import safe_send
from app.utils.text import clean_text, esc

router = Router(name="tree")
router.message.filter(PRIVATE)


class TreeForm(StatesGroup):
    name = State()
    question = State()
    theme = State()


class TreeGreet(StatesGroup):
    text = State()


def tree_link(token: str) -> str:
    return get_settings().start_link(f"tree_{token}")


# --------------------------------------------------------------------------- owner view
@router.message(MenuButton("menu.tree"))
async def my_tree(message: Message, state: FSMContext, session: AsyncSession, user: User, _: Translator) -> None:
    await state.clear()
    await show_own_tree(message, session, user, _)


async def show_own_tree(message: Message, session: AsyncSession, user: User, _: Translator) -> None:
    tree = await tree_service.get_by_owner(session, user.id)
    if tree is None:
        await message.answer(_("tree.no_tree"), reply_markup=create_tree_kb(user.language))
        return
    info = await tree_service.summary(session, tree)
    png = await media.tree_png(session, tree, user.language)
    caption = _(
        "tree.caption",
        name=esc(tree.display_name),
        messages=info.messages,
        decorations=info.decorations,
        reactions=sum(info.reactions.values()),
        views=tree.views,
        link=tree_link(tree.token),
    )
    await message.answer_photo(
        BufferedInputFile(png, filename="qorbobo_tree.png"),
        caption=caption,
        reply_markup=own_tree_kb(user.language, tree_link(tree.token), tree.token),
    )


@router.callback_query(TreeCb.filter(F.action == "show"))
async def cb_show_own(callback: CallbackQuery, session: AsyncSession, user: User, _: Translator) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await show_own_tree(callback.message, session, user, _)


# --------------------------------------------------------------------------- creation wizard
@router.callback_query(TreeCb.filter(F.action == "create"))
async def cb_create(callback: CallbackQuery, state: FSMContext, user: User, _: Translator) -> None:
    await callback.answer()
    await state.set_state(TreeForm.name)
    if isinstance(callback.message, Message):
        await callback.message.answer(_("tree.intro"), reply_markup=cancel_kb(user.language))


@router.message(TreeForm.name, F.text, NOT_MENU)
async def form_name(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    name = clean_text(message.text, 64)
    if len(name) < 2:
        await message.answer(error_text(_, "name_too_short"))
        return
    await state.update_data(name=name, answers=[])
    await state.set_state(TreeForm.question)
    await ask_question(message, 0, user.language)


async def ask_question(message: Message, index: int, lang: str) -> None:
    questions = t_list("tree.questions", lang)
    await message.answer(
        t("tree.ask_question", lang, n=index + 1, total=QUESTION_COUNT, question=esc(questions[index])),
        reply_markup=cancel_kb(lang),
    )


@router.message(TreeForm.question, F.text, NOT_MENU)
async def form_answer(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    raw = message.text or ""
    if len(raw) > ANSWER_MAX_LEN:
        await message.answer(error_text(_, "answer_too_long"))
        return
    answer = clean_text(raw, ANSWER_MAX_LEN)
    if not answer:
        await message.answer(error_text(_, "answers_required"))
        return
    data = await state.get_data()
    answers: list[str] = [*data.get("answers", []), answer]
    await state.update_data(answers=answers)
    if len(answers) < QUESTION_COUNT:
        await ask_question(message, len(answers), user.language)
        return
    await state.set_state(TreeForm.theme)
    await message.answer(_("tree.choose_theme"), reply_markup=theme_kb(user.language, "new"))


@router.message(TreeForm.name, ~F.text)
@router.message(TreeForm.question, ~F.text)
@router.message(TreeGreet.text, ~F.text)
async def form_expect_text(message: Message, _: Translator) -> None:
    await message.answer(_("common.text_expected"))


@router.callback_query(TreeForm.theme, ThemeCb.filter(F.mode == "new"))
async def form_theme(
    callback: CallbackQuery, callback_data: ThemeCb, state: FSMContext, session: AsyncSession, user: User, _: Translator
) -> None:
    data = await state.get_data()
    try:
        tree = await tree_service.create_or_update_tree(
            session, user, display_name=data.get("name", ""), answers=data.get("answers", []), theme=callback_data.theme
        )
    except TreeError as exc:
        await callback.answer(error_text(_, exc.code), show_alert=True)
        return
    await state.clear()
    await callback.answer()
    message = callback.message
    if not isinstance(message, Message):
        return
    await message.edit_text(_("tree.generating"))
    await send_main_menu(message, user, _, _("tree.created", link=tree_link(tree.token)))
    await show_own_tree(message, session, user, _)


@router.callback_query(TreeCb.filter(F.action == "theme"))
async def cb_change_theme(callback: CallbackQuery, user: User, _: Translator) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.answer(_("tree.choose_theme"), reply_markup=theme_kb(user.language, "change"))


@router.callback_query(ThemeCb.filter(F.mode == "change"))
async def cb_theme_changed(
    callback: CallbackQuery, callback_data: ThemeCb, session: AsyncSession, user: User, _: Translator
) -> None:
    tree = await tree_service.get_by_owner(session, user.id)
    if tree is None or callback_data.theme not in {t.value for t in TreeTheme}:
        await callback.answer(error_text(_, "invalid_theme"), show_alert=True)
        return
    await tree_service.set_theme(session, tree, callback_data.theme)
    await callback.answer(_("tree.theme_changed"))
    if isinstance(callback.message, Message):
        await callback.message.delete()
        await show_own_tree(callback.message, session, user, _)


@router.callback_query(TreeCb.filter(F.action == "msgs"))
async def cb_messages(callback: CallbackQuery, session: AsyncSession, user: User, _: Translator) -> None:
    await callback.answer()
    tree = await tree_service.get_by_owner(session, user.id)
    if tree is None or not isinstance(callback.message, Message):
        return
    messages = await tree_service.list_messages(session, tree, limit=20)
    if not messages:
        await callback.message.answer(_("tree.messages_empty"))
        return
    info = await tree_service.summary(session, tree)
    lines = [_("tree.messages_title", count=info.messages)]
    lines += [_("tree.message_line", author=name_of(m.author), text=esc(m.text)) for m in messages]
    await callback.message.answer("\n\n".join(lines))


# --------------------------------------------------------------------------- visiting a friend's tree
async def show_visit(message: Message, token: str, session: AsyncSession, user: User, _: Translator) -> None:
    tree = await tree_service.get_by_token(session, token)
    if tree is None:
        await message.answer(_("common.invalid_link"))
        return
    if tree.owner_id == user.id:
        await message.answer(_("tree.own_tree_visit"))
        await show_own_tree(message, session, user, _)
        return
    await tree_service.register_visit(session, tree, user)
    info = await tree_service.summary(session, tree)
    png = await media.tree_png(session, tree, user.language)
    await message.answer_photo(
        BufferedInputFile(png, filename="qorbobo_tree.png"),
        caption=_(
            "tree.visit_caption",
            name=esc(tree.display_name),
            messages=info.messages,
            decorations=info.decorations,
            reactions=sum(info.reactions.values()),
        ),
        reply_markup=visit_tree_kb(user.language, tree.token),
    )


async def _tree_or_alert(callback: CallbackQuery, session: AsyncSession, token: str, _: Translator) -> Tree | None:
    tree = await tree_service.get_by_token(session, token)
    if tree is None:
        await callback.answer(_("common.invalid_link"), show_alert=True)
    return tree


@router.callback_query(TreeCb.filter(F.action == "about"))
async def cb_about(callback: CallbackQuery, callback_data: TreeCb, session: AsyncSession, user: User, _: Translator) -> None:
    tree = await _tree_or_alert(callback, session, callback_data.token, _)
    if tree is None or not isinstance(callback.message, Message):
        return
    await callback.answer()
    questions = t_list("tree.questions", user.language)
    lines = [_("tree.about_title", name=esc(tree.display_name))]
    for i, question in enumerate(questions):
        answer = (tree.answers or {}).get(f"q{i + 1}")
        if answer:
            lines.append(f"❓ <i>{esc(question)}</i>\n💬 {esc(answer)}")
    await callback.message.answer("\n\n".join(lines))


@router.callback_query(TreeCb.filter(F.action == "greet"))
async def cb_greet(
    callback: CallbackQuery, callback_data: TreeCb, state: FSMContext, session: AsyncSession, user: User, _: Translator
) -> None:
    tree = await _tree_or_alert(callback, session, callback_data.token, _)
    if tree is None or not isinstance(callback.message, Message):
        return
    await callback.answer()
    await state.set_state(TreeGreet.text)
    await state.update_data(tree_token=tree.token)
    await callback.message.answer(
        _("tree.ask_message", name=esc(tree.display_name)), reply_markup=cancel_kb(user.language)
    )


@router.message(TreeGreet.text, F.text, NOT_MENU)
async def greet_text(
    message: Message, state: FSMContext, session: AsyncSession, bot: Bot, user: User, _: Translator
) -> None:
    data = await state.get_data()
    tree = await tree_service.get_by_token(session, data.get("tree_token", ""), with_details=True)
    if tree is None:
        await state.clear()
        await message.answer(_("common.invalid_link"))
        return
    try:
        msg = await tree_service.add_message(session, tree, user, message.text or "")
    except TreeError as exc:
        await message.answer(error_text(_, exc.code))
        if exc.code == "message_limit":
            await state.clear()
            await send_main_menu(message, user, _)
        return
    await state.clear()
    await send_main_menu(message, user, _, _("tree.message_sent"))
    if tree.owner_id != user.id:
        owner = tree.owner
        await safe_send(
            bot,
            owner,
            t("tree.new_message_notify", owner.language, author=name_of(user), text=esc(msg.text)),
        )


@router.callback_query(TreeCb.filter(F.action == "deco"))
async def cb_decorate(callback: CallbackQuery, callback_data: TreeCb, session: AsyncSession, user: User, _: Translator) -> None:
    tree = await _tree_or_alert(callback, session, callback_data.token, _)
    if tree is None or not isinstance(callback.message, Message):
        return
    await callback.answer()
    await callback.message.answer(_("tree.choose_decoration"), reply_markup=decoration_kb(user.language, tree.token))


@router.callback_query(TreeDecoCb.filter(F.kind.in_({k.value for k in DecorationKind})))
async def cb_decoration_chosen(
    callback: CallbackQuery, callback_data: TreeDecoCb, session: AsyncSession, bot: Bot, user: User, _: Translator
) -> None:
    tree = await tree_service.get_by_token(session, callback_data.token, with_details=True)
    if tree is None:
        await callback.answer(_("common.invalid_link"), show_alert=True)
        return
    try:
        await tree_service.add_decoration(session, tree, user, callback_data.kind)
    except TreeError as exc:
        await callback.answer(error_text(_, exc.code), show_alert=True)
        return
    label = _(f"tree.decorations.{callback_data.kind}")
    await callback.answer(_("tree.decoration_added", decoration=label))
    if isinstance(callback.message, Message):
        await callback.message.edit_text(_("tree.decoration_added", decoration=label))
        if tree.owner_id == user.id:
            await show_own_tree(callback.message, session, user, _)
        else:
            await show_visit(callback.message, tree.token, session, user, _)
    if tree.owner_id != user.id:
        owner = tree.owner
        await safe_send(
            bot,
            owner,
            t(
                "tree.new_decoration_notify",
                owner.language,
                author=name_of(user),
                decoration=t(f"tree.decorations.{callback_data.kind}", owner.language),
            ),
        )


@router.callback_query(TreeCb.filter(F.action == "react"))
async def cb_react(callback: CallbackQuery, callback_data: TreeCb, session: AsyncSession, _: Translator) -> None:
    tree = await _tree_or_alert(callback, session, callback_data.token, _)
    if tree is None or not isinstance(callback.message, Message):
        return
    await callback.answer()
    await callback.message.answer(_("tree.choose_reaction"), reply_markup=reaction_kb(tree.token))


@router.callback_query(TreeReactCb.filter())
async def cb_reaction_chosen(
    callback: CallbackQuery, callback_data: TreeReactCb, session: AsyncSession, user: User, _: Translator
) -> None:
    tree = await tree_service.get_by_token(session, callback_data.token)
    if tree is None or not (0 <= callback_data.idx < len(REACTIONS)):
        await callback.answer(_("common.invalid_link"), show_alert=True)
        return
    emoji = REACTIONS[callback_data.idx]
    await tree_service.set_reaction(session, tree, user, emoji)
    await callback.answer(_("tree.reaction_saved", emoji=emoji))
    if isinstance(callback.message, Message):
        await callback.message.edit_text(_("tree.reaction_saved", emoji=emoji))
