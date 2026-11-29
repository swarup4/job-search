from __future__ import annotations

from typing import Any

from fastapi import APIRouter, status
from pydantic import BaseModel, Field

from api.deps import Caller
from api.tailoring import service

router = APIRouter(tags=["tailoring"])


@router.post("/{job_id}", status_code=status.HTTP_201_CREATED)
async def tailor(job_id: str, _: Caller) -> dict[str, Any]:
    return await service.tailor(job_id)


class Cuts(BaseModel):
    lines: list[str] = Field(min_length=1, max_length=20)


@router.post("/{job_id}/cuts")
async def suggest_cuts(job_id: str, _: Caller) -> list[dict[str, Any]]:
    """The tailored resume's bullets least related to the job, least first."""
    return await service.suggest_cuts(job_id)


@router.post("/{job_id}/cut", status_code=status.HTTP_201_CREATED)
async def apply_cuts(job_id: str, payload: Cuts, _: Caller) -> dict[str, Any]:
    """A new resume version without the bullets the user ticked."""
    return await service.apply_cuts(job_id, payload.lines)
