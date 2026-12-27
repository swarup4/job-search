from __future__ import annotations

from typing import Any

from fastapi import APIRouter, status

from agents.interview import Round
from api.deps import Caller
from api.interview import service

router = APIRouter(tags=["interview"])


@router.post("/{job_id}", status_code=status.HTTP_201_CREATED)
async def build(job_id: str, round: Round, _: Caller) -> dict[str, Any]:
    """One interview round, such as `?round=technical`. Answers with every round built so far."""
    return await service.build(job_id, round)
