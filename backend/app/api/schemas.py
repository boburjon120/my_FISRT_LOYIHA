"""Pydantic request/response models for the Mini App API."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ProfileOut(BaseModel):
    id: int
    telegram_id: int
    username: str | None
    name: str
    display_name: str | None
    language: str
    created_at: datetime
    has_tree: bool
    tree_token: str | None
    tree_messages: int
    quizzes_created: int
    quizzes_taken: int
    gifts_received: int
    gifts_sent: int
    greetings_sent: int
    referrals: int
    referral_link: str
    achievements: list[str]
    is_admin: bool
    bot_username: str


class ProfileUpdate(BaseModel):
    language: str | None = Field(default=None, pattern="^(uz|ru|en)$")
    display_name: str | None = Field(default=None, min_length=2, max_length=64)


class TreeCreate(BaseModel):
    display_name: str = Field(min_length=2, max_length=64)
    answers: list[str] = Field(min_length=10, max_length=10)
    theme: str


class TreeOut(BaseModel):
    token: str
    display_name: str
    theme: str
    is_owner: bool
    owner_name: str
    messages: int
    decorations: int
    reactions: dict[str, int]
    views: int
    link: str
    image_url: str
    answers: dict[str, str]
    my_reaction: str | None = None
    decorated_by_me: bool = False


class TreeMessageIn(BaseModel):
    text: str = Field(min_length=2, max_length=300)


class TreeMessageOut(BaseModel):
    id: int
    author: str
    text: str
    created_at: datetime


class DecorationIn(BaseModel):
    kind: str


class ReactionIn(BaseModel):
    emoji: str


class QuizQuestionIn(BaseModel):
    text: str = Field(min_length=3, max_length=256)
    options: list[str] = Field(min_length=2, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    bank_key: str | None = None


class QuizCreate(BaseModel):
    title: str | None = Field(default=None, max_length=128)
    questions: list[QuizQuestionIn] = Field(min_length=3, max_length=15)


class QuizOptionOut(BaseModel):
    id: int
    text: str


class QuizQuestionOut(BaseModel):
    id: int
    text: str
    options: list[QuizOptionOut]


class QuizOut(BaseModel):
    token: str
    title: str
    owner_name: str
    is_owner: bool
    questions: list[QuizQuestionOut]
    already_taken: bool
    link: str


class QuizSummary(BaseModel):
    token: str
    title: str
    participants: int
    link: str
    created_at: datetime


class QuizSubmit(BaseModel):
    answers: dict[int, int]


class QuizResultOut(BaseModel):
    score: int
    total: int
    percent: int
    rank: int


class RankedResultOut(BaseModel):
    rank: int
    name: str
    score: int
    total: int
    percent: int


class BankQuestionOut(BaseModel):
    key: str
    text: str
    options: list[str]


class GiftCreate(BaseModel):
    gift_type: str
    message: str = Field(default="", max_length=300)
    is_anonymous: bool = False
    recipient_username: str | None = Field(default=None, max_length=64)


class GiftOut(BaseModel):
    token: str
    gift_type: str
    message: str
    is_anonymous: bool
    sender_name: str | None
    status: str
    created_at: datetime
    opened_at: datetime | None
    image_url: str | None = None


class SentGiftOut(BaseModel):
    token: str
    gift_type: str
    message: str
    is_anonymous: bool
    recipient_name: str | None
    status: str
    created_at: datetime
    link: str


class GiftCreated(BaseModel):
    token: str
    link: str
    delivered_to: str | None


class GreetingCreate(BaseModel):
    recipient_name: str = Field(min_length=2, max_length=40)
    text: str = Field(min_length=3, max_length=400)
    template: str


class GreetingOut(BaseModel):
    token: str
    recipient_name: str
    template: str
    image_url: str
    created_at: datetime


class PredictionIn(BaseModel):
    category: str | None = None


class PredictionOut(BaseModel):
    id: int
    category: str
    text: str
    image_url: str


class LeaderboardRowOut(BaseModel):
    rank: int
    name: str
    value: int
    is_me: bool


class AdminStats(BaseModel):
    users_total: int
    users_new_today: int
    daily_active: int
    referrals_total: int
    trees_total: int
    tree_messages_total: int
    quizzes_total: int
    quiz_attempts_total: int
    gifts_total: int
    gifts_opened: int
    greetings_total: int
    predictions_total: int
