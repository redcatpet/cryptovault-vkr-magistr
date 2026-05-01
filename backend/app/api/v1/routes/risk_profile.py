"""Risk-profile endpoints.

GET  /risk-profile/questions  — public-ish, requires auth, returns the
                                 question bank for the wizard UI.
POST /risk-profile             — submits answers, computes + persists
                                 the user's profile.
GET  /risk-profile             — returns the user's current profile or
                                 404 if not yet completed.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.risk_profile import (
    QuestionRead,
    QuestionsResponse,
    OptionRead,
    RiskProfileRead,
    SubmitRequest,
    SubmitResponse,
)
from app.services import risk_profiling
from app.services.risk_profiling_questions import get_questions_for_api

router = APIRouter(prefix="/risk-profile", tags=["risk-profile"])


@router.get("/questions", response_model=QuestionsResponse)
async def get_questions(
    current_user: User = Depends(get_current_user),
) -> QuestionsResponse:
    raw = get_questions_for_api()
    return QuestionsResponse(
        questions=[
            QuestionRead(
                id=q["id"],
                text=q["text"],
                options=[OptionRead(text=o["text"]) for o in q["options"]],
            )
            for q in raw
        ]
    )


@router.post("", response_model=SubmitResponse)
async def submit_profile(
    payload: SubmitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SubmitResponse:
    rp, result = await risk_profiling.save_or_update(
        db, current_user, payload.answers
    )
    return SubmitResponse(
        profile=RiskProfileRead.model_validate(rp),
        score=result.score,
        max_score=result.max_score,
    )


@router.get("", response_model=RiskProfileRead)
async def get_profile(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RiskProfileRead:
    rp = await risk_profiling.get_profile(db, current_user)
    if rp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Risk profile not yet completed",
        )
    return RiskProfileRead.model_validate(rp)
