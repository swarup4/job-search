from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from api.companies import service
from api.deps import Caller
from sources.detect import Detection

router = APIRouter(tags=["companies"])


class CareersAddress(BaseModel):
    url: str = Field(min_length=1, max_length=2000)


@router.post("/detect", response_model=Detection)
async def detect(payload: CareersAddress, _: Caller) -> Detection:
    """The platform and settings behind a careers address. Saves nothing: the caller
    shows it, and stores the company through the API server."""
    return await service.detect(payload.url)
