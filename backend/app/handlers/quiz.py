"""🎁 Friendship quiz: creation wizard, taking a quiz, results."""
from __future__ import annotations

import random

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database.models import Quiz, User
from app.handlers.common import NOT_MENU, PRIVATE, MenuButton, error_text, name_of, send_main_menu
from app.keyboards.builders import cancel_kb, share_button
from app.keyboards.callbacks import QuizAnswerCb, QuizCb, QuizPickCb
from app.localization import Translator, t
from app.services import quizzes as quiz_service
from app.services.quizzes import DEFAULT_QUESTION_COUNT, QuestionInput, QuizError
from app.utils.notify import safe_send
from app.utils.text import clean_text, esc

router = Router(name="quiz")


class QuizCreate(StatesGroup):
    choosing = State()
    custom_question = State()
    custom_options = State()


def quiz_link(token: str) -> str:
    return get_settings().start_link(f"quiz_{token}")


@router.message(PRIVATE, MenuButton("menu.quiz"))
async def quiz_menu(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    await state.clear()
    kb = InlineKeyboardBuilder()
    kb.button(text=_("quiz.btn_create"), callback_data=QuizCb(action="create"))
    kb.button(text=_("quiz.btn_my"), callback_data=QuizCb(action="my"))
    kb.adjust(1)
    await message.answer(_("quiz.menu"), reply_markup=kb.as_markup())


# --------------------------------------------------------------------------- creation
def _pick_bank_key(lang: str, used: list[str]) -> str | None:
    keys = [q.key for q in quiz_service.load_bank(lang) if q.key not in used]
    return random.choice(keys) if keys else None


def _choice_kb(_: Translator, options: list[str], allow_bank_actions: bool) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for i, option in enumerate(options):
        kb.button(text=option, callback_data=QuizPickCb(idx=i))
    kb.adjust(2)
    if allow_bank_actions:
        kb.row(
            InlineKeyboardButton(text=_("quiz.btn_another"), callback_data=QuizCb(action="another").pack()),
            InlineKeyboardButton(text=_("quiz.btn_custom"), callback_data=QuizCb(action="custom").pack()),
        )
    return kb.as_markup()


async def _ask_next(message: Message, state: FSMContext, user: User, _: Translator) -> None:
    data = await state.get_data()
    questions: list[dict] = data.get("questions", [])
    used: list[str] = data.get("used", [])
    key = _pick_bank_key(user.language, used)
    if key is None:  # bank exhausted: only custom questions possible
        await state.update_data(current=None)
        await state.set_state(QuizCreate.custom_question)
        await message.answer(_("quiz.ask_custom_question"), reply_markup=cancel_kb(user.language))
        return
    bank = quiz_service.bank_question(key, user.language)
    assert bank is not None
    await state.update_data(current={"text": bank.text, "options": bank.options, "bank_key": key}, used=[*used, key])
    await state.set_state(QuizCreate.choosing)
    await message.answer(
        _(
            "quiz.creating_question",
            n=len(questions) + 1,
            total=DEFAULT_QUESTION_COUNT,
            question=esc(bank.text),
        ),
        reply_markup=_choice_kb(_, bank.options, allow_bank_actions=True),
    )


@router.callback_query(QuizCb.filter(F.action == "create"))
async def cb_create(callback: CallbackQuery, state: FSMContext, user: User, _: Translator) -> None:
    await callback.answer()
    await state.clear()
    await state.update_data(questions=[], used=[])
    if isinstance(callback.message, Message):
        await callback.message.answer(_("quiz.menu"), reply_markup=cancel_kb(user.language))
        await _ask_next(callback.message, state, user, _)


@router.callback_query(QuizCreate.choosing, QuizCb.filter(F.action == "another"))
async def cb_another(callback: CallbackQuery, state: FSMContext, user: User, _: Translator) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.delete()
        await _ask_next(callback.message, state, user, _)


@router.callback_query(QuizCreate.choosing, QuizCb.filter(F.action == "custom"))
async def cb_custom(callback: CallbackQuery, state: FSMContext, user: User, _: Translator) -> None:
    await callback.answer()
    await state.set_state(QuizCreate.custom_question)
    if isinstance(callback.message, Message):
        await callback.message.answer(_("quiz.ask_custom_question"), reply_markup=cancel_kb(user.language))


@router.message(QuizCreate.custom_question, F.text, NOT_MENU)
async def custom_question(message: Message, state: FSMContext, _: Translator) -> None:
    text = clean_text(message.text, 256)
    if len(text) < 3:
        await message.answer(error_text(_, "question_too_short"))
        return
    await state.update_data(current={"text": text, "options": [], "bank_key": None})
    await state.set_state(QuizCreate.custom_options)
    await message.answer(_("quiz.ask_custom_options"))


@router.message(QuizCreate.custom_options, F.text, NOT_MENU)
async def custom_options(message: Message, state: FSMContext, _: Translator) -> None:
    options = [clean_text(line, 128) for line in (message.text or "").splitlines()]
    options = [o for o in options if o]
    data = await state.get_data()
    current = dict(data.get("current") or {})
    try:
        quiz_service.validate_question(QuestionInput(text=current.get("text", ""), options=options, correct_index=0))
    except QuizError as exc:
        await message.answer(error_text(_, exc.code))
        return
    current["options"] = options
    await state.update_data(current=current)
    await state.set_state(QuizCreate.choosing)
    await message.answer(
        _("quiz.choose_correct", question=esc(current["text"])),
        reply_markup=_choice_kb(_, options, allow_bank_actions=False),
    )


@router.message(QuizCreate.custom_question, ~F.text)
@router.message(QuizCreate.custom_options, ~F.text)
async def expect_text(message: Message, _: Translator) -> None:
    await message.answer(_("common.text_expected"))


@router.callback_query(QuizCreate.choosing, QuizPickCb.filter())
async def cb_pick_correct(
    callback: CallbackQuery,
    callback_data: QuizPickCb,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    _: Translator,
) -> None:
    data = await state.get_data()
    current = data.get("current")
    if not current or not (0 <= callback_data.idx < len(current["options"])):
        await callback.answer(error_text(_, "correct_required"), show_alert=True)
        return
    questions = [*data.get("questions", []), {**current, "correct": callback_data.idx}]
    await state.update_data(questions=questions, current=None)
    await callback.answer("✅")
    message = callback.message
    if not isinstance(message, Message):
        return
    await message.edit_reply_markup(reply_markup=None)
    if len(questions) < DEFAULT_QUESTION_COUNT:
        await _ask_next(message, state, user, _)
        return
    try:
        quiz = await quiz_service.create_quiz(
            session,
            user,
            title=t("quiz.default_title", user.language, name=user.name),
            language=user.language,
            questions=[
                QuestionInput(text=q["text"], options=q["options"], correct_index=q["correct"], bank_key=q["bank_key"])
                for q in questions
            ],
        )
    except QuizError as exc:
        await message.answer(error_text(_, exc.code))
        return
    await state.clear()
    link = quiz_link(quiz.token)
    await send_main_menu(message, user, _, _("quiz.created", link=link))
    kb = InlineKeyboardBuilder()
    kb.row(share_button(user.language, link, _("quiz.share_text")))
    await message.answer("🎁", reply_markup=kb.as_markup())


# --------------------------------------------------------------------------- my quizzes & results
@router.callback_query(QuizCb.filter(F.action == "my"))
async def cb_my(callback: CallbackQuery, session: AsyncSession, user: User, _: Translator) -> None:
    await callback.answer()
    if not isinstance(callback.message, Message):
        return
    items = await quiz_service.list_owner_quizzes(session, user.id)
    if not items:
        await callback.message.answer(_("quiz.my_empty"))
        return
    lines = [_("quiz.my_title")]
    kb = InlineKeyboardBuilder()
    for n, (quiz, count) in enumerate(items[:10], start=1):
        lines.append(f"{n}. " + _("quiz.my_item", title=esc(quiz.title), count=count, link=quiz_link(quiz.token)))
        kb.button(text=_("quiz.btn_results", n=n), callback_data=QuizCb(action="results", token=quiz.token))
    kb.adjust(2)
    await callback.message.answer("\n\n".join(lines), reply_markup=kb.as_markup(), disable_web_page_preview=True)


@router.callback_query(QuizCb.filter(F.action == "results"))
async def cb_results(callback: CallbackQuery, callback_data: QuizCb, session: AsyncSession, user: User, _: Translator) -> None:
    quiz = await quiz_service.get_by_token(session, callback_data.token)
    if quiz is None or quiz.owner_id != user.id:  # only the owner sees participant results
        await callback.answer(_("common.invalid_link"), show_alert=True)
        return
    await callback.answer()
    results = await quiz_service.ranked_results(session, quiz)
    text = _("quiz.results_title", title=esc(quiz.title), count=len(results))
    if not results:
        text += "\n" + _("quiz.results_empty")
    else:
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        text += "\n".join(
            medals.get(r.rank, "")
            + _("quiz.result_line", rank=r.rank, name=esc(r.name), score=r.score, total=r.total, percent=r.percent)
            for r in results
        )
    if isinstance(callback.message, Message):
        await callback.message.answer(text)


# --------------------------------------------------------------------------- taking a quiz
def _question_kb(quiz: Quiz, question_id: int) -> InlineKeyboardMarkup:
    question = next(q for q in quiz.questions if q.id == question_id)
    kb = InlineKeyboardBuilder()
    for option in question.options:
        kb.button(text=option.text, callback_data=QuizAnswerCb(token=quiz.token, q=question.id, o=option.id))
    kb.adjust(1)
    return kb.as_markup()


def _question_text(_: Translator, quiz: Quiz, question_id: int, answered: int) -> str:
    question = next(q for q in quiz.questions if q.id == question_id)
    return _("quiz.take_question", n=answered + 1, total=len(quiz.questions), question=esc(question.text))


async def begin_attempt(
    message: Message, token: str, state: FSMContext, session: AsyncSession, user: User, _: Translator
) -> None:
    quiz = await quiz_service.get_by_token(session, token)
    if quiz is None:
        await message.answer(_("common.invalid_link"))
        return
    try:
        progress = await quiz_service.start_attempt(session, quiz, user)
    except QuizError as exc:
        await message.answer(error_text(_, exc.code))
        return
    question = quiz_service.next_question(quiz, progress)
    await message.answer(_("quiz.take_intro", name=esc(quiz.owner.name), total=len(quiz.questions)))
    if question is None:
        return
    await message.answer(
        _question_text(_, quiz, question.id, len(progress.answered_ids)), reply_markup=_question_kb(quiz, question.id)
    )


@router.callback_query(QuizAnswerCb.filter())
async def cb_answer(
    callback: CallbackQuery,
    callback_data: QuizAnswerCb,
    session: AsyncSession,
    bot: Bot,
    user: User,
    _: Translator,
) -> None:
    quiz = await quiz_service.get_by_token(session, callback_data.token)
    if quiz is None:
        await callback.answer(_("common.invalid_link"), show_alert=True)
        return
    progress = await quiz_service.get_progress(session, quiz, user)
    if progress is None:
        await callback.answer(_("common.invalid_link"), show_alert=True)
        return
    try:
        correct = await quiz_service.record_answer(session, quiz, progress, callback_data.q, callback_data.o)
    except QuizError as exc:
        await callback.answer(error_text(_, exc.code))
        return
    await callback.answer(_("quiz.answer_correct") if correct else _("quiz.answer_wrong"))
    message = callback.message
    if not isinstance(message, Message):
        return
    question = quiz_service.next_question(quiz, progress)
    if question is not None:
        await message.edit_text(
            _question_text(_, quiz, question.id, len(progress.answered_ids)),
            reply_markup=_question_kb(quiz, question.id),
        )
        return
    attempt = await quiz_service.finish_attempt(session, quiz, progress)
    rank = await quiz_service.rank_of(session, quiz, attempt)
    verdict = (
        _("quiz.verdict_high") if attempt.percent >= 80 else _("quiz.verdict_mid") if attempt.percent >= 50 else _("quiz.verdict_low")
    )
    kb = InlineKeyboardBuilder()
    kb.button(text=_("quiz.btn_own"), callback_data=QuizCb(action="create"))
    await message.edit_text(
        _("quiz.finished", score=attempt.score, total=attempt.total, percent=attempt.percent, rank=rank, verdict=verdict),
        reply_markup=kb.as_markup(),
    )
    owner = quiz.owner
    await safe_send(
        bot,
        owner,
        t("quiz.owner_notify", owner.language, name=name_of(user), score=attempt.score, total=attempt.total, percent=attempt.percent),
    )
