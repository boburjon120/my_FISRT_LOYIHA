from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.api.deps import DB, CurrentUser, rate_limited
from app.api.notifier import notify
from app.api.schemas import (
    BankQuestionOut,
    QuizCreate,
    QuizOptionOut,
    QuizOut,
    QuizQuestionOut,
    QuizResultOut,
    QuizSubmit,
    QuizSummary,
    RankedResultOut,
)
from app.config import get_settings
from app.database.models import Quiz
from app.localization import t
from app.services import quizzes as quiz_service
from app.services.quizzes import QuestionInput
from app.utils.text import esc

router = APIRouter(prefix="/quizzes", tags=["quizzes"])


def _link(token: str) -> str:
    return get_settings().start_link(f"quiz_{token}")


async def _get(db: DB, token: str) -> Quiz:
    quiz = await quiz_service.get_by_token(db, token)
    if quiz is None:
        raise HTTPException(404, detail={"code": "not_found"})
    return quiz


@router.get("/bank", response_model=list[BankQuestionOut])
async def bank(user: CurrentUser) -> list[BankQuestionOut]:
    return [BankQuestionOut(key=q.key, text=q.text, options=q.options) for q in quiz_service.load_bank(user.language)]


@router.get("/mine", response_model=list[QuizSummary])
async def my_quizzes(db: DB, user: CurrentUser) -> list[QuizSummary]:
    items = await quiz_service.list_owner_quizzes(db, user.id)
    return [
        QuizSummary(token=q.token, title=q.title, participants=n, link=_link(q.token), created_at=q.created_at)
        for q, n in items
    ]


@router.post("", response_model=QuizSummary, dependencies=[Depends(rate_limited)])
async def create(body: QuizCreate, db: DB, user: CurrentUser) -> QuizSummary:
    quiz = await quiz_service.create_quiz(
        db,
        user,
        title=body.title or t("quiz.default_title", user.language, name=user.name),
        language=user.language,
        questions=[
            QuestionInput(text=q.text, options=q.options, correct_index=q.correct_index, bank_key=q.bank_key)
            for q in body.questions
        ],
    )
    return QuizSummary(token=quiz.token, title=quiz.title, participants=0, link=_link(quiz.token), created_at=quiz.created_at)


@router.get("/{token}", response_model=QuizOut)
async def get_quiz(token: str, db: DB, user: CurrentUser) -> QuizOut:
    quiz = await _get(db, token)
    progress = await quiz_service.get_progress(db, quiz, user)
    return QuizOut(
        token=quiz.token,
        title=quiz.title,
        owner_name=quiz.owner.name,
        is_owner=quiz.owner_id == user.id,
        # correct answers are never sent to the client
        questions=[
            QuizQuestionOut(id=q.id, text=q.text, options=[QuizOptionOut(id=o.id, text=o.text) for o in q.options])
            for q in quiz.questions
        ],
        already_taken=bool(progress and progress.attempt.completed_at),
        link=_link(quiz.token),
    )


@router.post("/{token}/attempt", response_model=QuizResultOut, dependencies=[Depends(rate_limited)])
async def submit(token: str, body: QuizSubmit, db: DB, user: CurrentUser, tasks: BackgroundTasks) -> QuizResultOut:
    quiz = await _get(db, token)
    attempt = await quiz_service.submit_all(db, quiz, user, body.answers)
    rank = await quiz_service.rank_of(db, quiz, attempt)
    owner = quiz.owner
    tasks.add_task(
        notify,
        owner.telegram_id,
        t("quiz.owner_notify", owner.language, name=esc(user.name), score=attempt.score, total=attempt.total, percent=attempt.percent),
    )
    return QuizResultOut(score=attempt.score, total=attempt.total, percent=attempt.percent, rank=rank)


@router.get("/{token}/results", response_model=list[RankedResultOut])
async def results(token: str, db: DB, user: CurrentUser) -> list[RankedResultOut]:
    quiz = await _get(db, token)
    if quiz.owner_id != user.id:
        raise HTTPException(403, detail={"code": "forbidden"})
    return [
        RankedResultOut(rank=r.rank, name=r.name, score=r.score, total=r.total, percent=r.percent)
        for r in await quiz_service.ranked_results(db, quiz)
    ]
