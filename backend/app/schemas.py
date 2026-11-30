from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    p_target: float
    daily_limit: int
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PreferencesIn(BaseModel):
    p_target: float | None = Field(default=None, ge=0.5, le=0.97)
    daily_limit: int | None = Field(default=None, ge=1, le=50)
    name: str | None = Field(default=None, min_length=1, max_length=100)


class QuestionOut(BaseModel):
    id: int
    topic_id: int
    topic_name: str
    prompt: str
    options: list[str]


class AnswerIn(BaseModel):
    question_id: int
    selected_index: int = Field(ge=0)
    response_time_ms: int = Field(ge=0, le=3_600_000)


class ReviewIn(BaseModel):
    answers: list[AnswerIn] = Field(min_length=1, max_length=100)


class AnswerResult(BaseModel):
    question_id: int
    correct: bool
    answer_index: int
    explanation: str


class TopicMemory(BaseModel):
    topic_id: int
    topic_name: str
    subject_id: int
    status: str                    # new | high | due | relearn | ok
    recall_now: float | None
    recall_low: float | None
    half_life_days: float | None
    next_review_at: datetime | None
    priority: float
    correct: int
    wrong: int
    last_review_at: datetime | None


class ReviewOut(BaseModel):
    session_id: str
    score: int
    total: int
    results: list[AnswerResult]
    updated_topics: list[TopicMemory]
