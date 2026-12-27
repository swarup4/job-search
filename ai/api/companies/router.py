from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints

from api.companies import service
from api.companies.service import BoardTest
from api.deps import Caller
from sources.detect import Detection

router = APIRouter(tags=["companies"])


class CareersAddress(BaseModel):
    url: str = Field(min_length=1, max_length=2000)


class Board(BaseModel):
    platform: str
    # Placed into the URLs this tier fetches, so held to the server's own rule.
    config: dict[str, Annotated[str, StringConstraints(pattern=r"^[\w.-]+$", max_length=200)]]


@router.post("/detect", response_model=Detection)
async def detect(payload: CareersAddress, _: Caller) -> Detection:
    """The platform and settings behind a careers address. Saves nothing: the caller
    shows it, and stores the company through the API server."""
    return await service.detect(payload.url)


@router.post("/test", response_model=BoardTest)
async def test(payload: Board, _: Caller) -> BoardTest:
    """Read a board once with the caller's Search targets. Stores no job and leaves the
    company's own results alone, so settings can be tried before they are saved."""
    return await service.test(payload.platform, payload.config)
