"""Pydantic schemas for the risk-profiling endpoints."""

from datetime import datetime
from typing import Mapping

from pydantic import BaseModel, ConfigDict, Field

from app.models.risk_profile import RiskProfileType


class OptionRead(BaseModel):
    text: str


class QuestionRead(BaseModel):
    id: str
    text: str
    options: list[OptionRead]


class QuestionsResponse(BaseModel):
    questions: list[QuestionRead]


class SubmitRequest(BaseModel):
    # answers maps question_id → chosen option index (0-based)
    answers: dict[str, int] = Field(min_length=1)


class RiskProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    profile_type: RiskProfileType
    score: int
    answers: dict[str, int]
    completed_at: datetime


class SubmitResponse(BaseModel):
    profile: RiskProfileRead
    score: int
    max_score: int
