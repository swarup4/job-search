from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from agents.answers import MAX_QUESTIONS, Suggestion
from api.answers import service
from api.deps import Caller

router = APIRouter(tags=["answers"])


class Questions(BaseModel):
    questions: list[str] = Field(min_length=1, max_length=MAX_QUESTIONS)


class Suggestions(BaseModel):
    suggestions: list[Suggestion]


@router.post("/suggest", response_model=Suggestions)
async def suggest(payload: Questions, _: Caller) -> Suggestions:
    """For the extension's unanswered questions: the stored answer that fits each, if
    one does. A suggestion only — the extension fills nothing until the user accepts."""
    return Suggestions(suggestions=await service.suggest(payload.questions))
