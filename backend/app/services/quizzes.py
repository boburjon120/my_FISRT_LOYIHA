"""Friendship quizzes: creation, attempts, scoring, rankings."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.base import utcnow
from app.database.models import Quiz, QuizAnswer, QuizAttempt, QuizOption, QuizQuestion, User
from app.localization import FALLBACK_LANGUAGE
from app.services.achievements import award
from app.utils.text import clean_text
from app.utils.tokens import generate_token

BANK_PATH = Path(__file__).resolve().parent.parent / "content" / "quiz_bank.json"
DEFAULT_QUESTION_COUNT = 10
MIN_QUESTIONS = 3
MAX_QUESTIONS = 15
MIN_OPTIONS = 2
MAX_OPTIONS = 4


class QuizError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(slots=True)
class BankQuestion:
    key: str
    text: str
    options: list[str]


@dataclass(slots=True)
class QuestionInput:
    text: str
    options: list[str]
    correct_index: int
    bank_key: str | None = None


@dataclass(slots=True)
class RankedResult:
    rank: int
    user_id: int
    name: str
    score: int
    total: int
    percent: int


@dataclass(slots=True)
class AttemptProgress:
    attempt: QuizAttempt
    answered_ids: set[int] = field(default_factory=set)


@lru_cache
def _raw_bank() -> dict:
    with open(BANK_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def load_bank(lang: str) -> list[BankQuestion]:
    out = []
    for key, by_lang in _raw_bank().items():
        item = by_lang.get(lang) or by_lang[FALLBACK_LANGUAGE]
        out.append(BankQuestion(key=key, text=item["q"], options=list(item["o"])))
    return out


def bank_question(key: str, lang: str) -> BankQuestion | None:
    by_lang = _raw_bank().get(key)
    if not by_lang:
        return None
    item = by_lang.get(lang) or by_lang[FALLBACK_LANGUAGE]
    return BankQuestion(key=key, text=item["q"], options=list(item["o"]))


def validate_question(q: QuestionInput) -> QuestionInput:
    text = clean_text(q.text, 256)
    options = [clean_text(o, 128) for o in q.options]
    options = [o for o in options if o]
    if len(text) < 3:
        raise QuizError("question_too_short")
    if not (MIN_OPTIONS <= len(options) <= MAX_OPTIONS):
        raise QuizError("options_count")
    if len({o.lower() for o in options}) != len(options):
        raise QuizError("options_duplicate")
    if not (0 <= q.correct_index < len(options)):
        raise QuizError("correct_required")
    return QuestionInput(text=text, options=options, correct_index=q.correct_index, bank_key=q.bank_key)


async def create_quiz(
    session: AsyncSession, owner: User, *, title: str, language: str, questions: list[QuestionInput]
) -> Quiz:
    if not (MIN_QUESTIONS <= len(questions) <= MAX_QUESTIONS):
        raise QuizError("questions_count")
    validated = [validate_question(q) for q in questions]
    quiz = Quiz(
        owner_id=owner.id,
        token=generate_token(),
        title=clean_text(title, 128) or owner.name,
        language=language,
    )
    for pos, q in enumerate(validated):
        question = QuizQuestion(position=pos, text=q.text, bank_key=q.bank_key)
        question.options = [
            QuizOption(position=i, text=o, is_correct=(i == q.correct_index)) for i, o in enumerate(q.options)
        ]
        quiz.questions.append(question)
    session.add(quiz)
    await session.flush()
    await award(session, owner.id, "quiz_master")
    return quiz


async def get_by_token(session: AsyncSession, token: str) -> Quiz | None:
    return await session.scalar(
        select(Quiz)
        .where(Quiz.token == token)
        .options(selectinload(Quiz.questions).selectinload(QuizQuestion.options), selectinload(Quiz.owner))
    )


async def list_owner_quizzes(session: AsyncSession, owner_id: int) -> list[tuple[Quiz, int]]:
    rows = await session.execute(
        select(Quiz, func.count(QuizAttempt.id))
        .outerjoin(QuizAttempt, (QuizAttempt.quiz_id == Quiz.id) & QuizAttempt.completed_at.is_not(None))
        .where(Quiz.owner_id == owner_id)
        .group_by(Quiz.id)
        .order_by(Quiz.id.desc())
    )
    return [(quiz, int(n)) for quiz, n in rows.all()]


async def start_attempt(session: AsyncSession, quiz: Quiz, user: User) -> AttemptProgress:
    if not quiz.is_active:
        raise QuizError("quiz_closed")
    if quiz.owner_id == user.id:
        raise QuizError("own_quiz")
    attempt = await session.scalar(
        select(QuizAttempt)
        .where(QuizAttempt.quiz_id == quiz.id, QuizAttempt.user_id == user.id)
        .options(selectinload(QuizAttempt.answers))
    )
    if attempt is not None:
        if attempt.completed_at is not None:
            raise QuizError("already_taken")
        return AttemptProgress(attempt=attempt, answered_ids={a.question_id for a in attempt.answers})
    attempt = QuizAttempt(quiz_id=quiz.id, user_id=user.id, total=len(quiz.questions))
    try:
        async with session.begin_nested():
            session.add(attempt)
            await session.flush()
    except IntegrityError:
        raise QuizError("already_taken") from None
    return AttemptProgress(attempt=attempt)


def next_question(quiz: Quiz, progress: AttemptProgress) -> QuizQuestion | None:
    for question in quiz.questions:
        if question.id not in progress.answered_ids:
            return question
    return None


async def record_answer(
    session: AsyncSession, quiz: Quiz, progress: AttemptProgress, question_id: int, option_id: int
) -> bool:
    if progress.attempt.completed_at is not None:
        raise QuizError("already_taken")
    question = next((q for q in quiz.questions if q.id == question_id), None)
    if question is None:
        raise QuizError("invalid_answer")
    option = next((o for o in question.options if o.id == option_id), None)
    if option is None:
        raise QuizError("invalid_answer")
    if question_id in progress.answered_ids:
        raise QuizError("already_answered")
    answer = QuizAnswer(
        attempt_id=progress.attempt.id, question_id=question_id, option_id=option_id, is_correct=option.is_correct
    )
    try:
        async with session.begin_nested():
            session.add(answer)
            await session.flush()
    except IntegrityError:
        raise QuizError("already_answered") from None
    progress.answered_ids.add(question_id)
    return option.is_correct


async def finish_attempt(session: AsyncSession, quiz: Quiz, progress: AttemptProgress) -> QuizAttempt:
    attempt = progress.attempt
    if len(progress.answered_ids) < len(quiz.questions):
        raise QuizError("not_finished")
    if attempt.completed_at is None:
        correct = await session.scalar(
            select(func.count(QuizAnswer.id)).where(QuizAnswer.attempt_id == attempt.id, QuizAnswer.is_correct)
        )
        attempt.score = int(correct or 0)
        attempt.total = len(quiz.questions)
        attempt.percent = round(100 * attempt.score / attempt.total) if attempt.total else 0
        attempt.completed_at = utcnow()
        await session.flush()
        if attempt.percent == 100:
            await award(session, attempt.user_id, "true_friend")
    return attempt


async def submit_all(session: AsyncSession, quiz: Quiz, user: User, answers: dict[int, int]) -> QuizAttempt:
    """One-shot submission used by the Mini App API."""
    if set(answers) != {q.id for q in quiz.questions}:
        raise QuizError("not_finished")
    progress = await start_attempt(session, quiz, user)
    for question in quiz.questions:
        if question.id not in progress.answered_ids:
            await record_answer(session, quiz, progress, question.id, answers[question.id])
    return await finish_attempt(session, quiz, progress)


async def get_progress(session: AsyncSession, quiz: Quiz, user: User) -> AttemptProgress | None:
    attempt = await session.scalar(
        select(QuizAttempt)
        .where(QuizAttempt.quiz_id == quiz.id, QuizAttempt.user_id == user.id)
        .options(selectinload(QuizAttempt.answers))
    )
    if attempt is None:
        return None
    return AttemptProgress(attempt=attempt, answered_ids={a.question_id for a in attempt.answers})


async def ranked_results(session: AsyncSession, quiz: Quiz, limit: int = 50) -> list[RankedResult]:
    rows = await session.execute(
        select(QuizAttempt, User)
        .join(User, User.id == QuizAttempt.user_id)
        .where(QuizAttempt.quiz_id == quiz.id, QuizAttempt.completed_at.is_not(None))
        .order_by(QuizAttempt.percent.desc(), QuizAttempt.completed_at.asc())
        .limit(limit)
    )
    results: list[RankedResult] = []
    for i, (attempt, user) in enumerate(rows.all(), start=1):
        results.append(
            RankedResult(
                rank=i, user_id=user.id, name=user.name, score=attempt.score, total=attempt.total, percent=attempt.percent
            )
        )
    return results


async def rank_of(session: AsyncSession, quiz: Quiz, attempt: QuizAttempt) -> int:
    better = await session.scalar(
        select(func.count(QuizAttempt.id)).where(
            QuizAttempt.quiz_id == quiz.id,
            QuizAttempt.completed_at.is_not(None),
            (QuizAttempt.percent > attempt.percent)
            | ((QuizAttempt.percent == attempt.percent) & (QuizAttempt.completed_at < attempt.completed_at)),
        )
    )
    return int(better or 0) + 1
