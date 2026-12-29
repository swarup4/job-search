from typing import Annotated

from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Query, status

from modules.account import CurrentUser
from modules.career_source import service
from modules.career_source.models import (
    CareerSource,
    CareerSourceCreate,
    CareerSourceCreated,
    CareerSourceRead,
    CareerSourceUpdate,
    DirectoryAdded,
    Platform,
    RunResult,
)

router = APIRouter(tags=["career-source"])


@router.get("", response_model=list[CareerSourceRead])
async def list_sources(
    _: CurrentUser, enabled: bool | None = None, platform: Platform | None = None
) -> list[CareerSource]:
    return await service.list_sources(enabled, platform)


@router.post("", response_model=CareerSourceCreated, status_code=status.HTTP_201_CREATED)
async def create_source(payload: CareerSourceCreate, _: CurrentUser) -> CareerSourceCreated:
    return await service.create_source(payload)


@router.get("/getByName", response_model=CareerSourceRead)
async def get_by_name(name: str, _: CurrentUser) -> CareerSource:
    """The company a job was stored under, on the list or found by open search."""
    return await service.find_by_name(name)


@router.get("/directory", response_model=list[CareerSourceRead])
async def list_directory(
    _: CurrentUser, limit: Annotated[int, Query(ge=1, le=500)] = 200
) -> list[CareerSource]:
    """Companies open search found, the ones it should search next first. Hidden ones are
    left out."""
    return await service.list_directory(limit)


@router.post("/directory", response_model=DirectoryAdded)
async def add_to_directory(
    companies: Annotated[list[CareerSourceCreate], Body(max_length=100)], _: CurrentUser
) -> DirectoryAdded:
    return await service.add_to_directory(companies)


@router.patch("/{source_id}", response_model=CareerSourceRead)
async def update_source(
    source_id: PydanticObjectId, payload: CareerSourceUpdate, _: CurrentUser
) -> CareerSource:
    return await service.update_source(source_id, payload)


@router.put("/result/{source_id}", response_model=CareerSourceRead)
async def record_result(
    source_id: PydanticObjectId, payload: RunResult, _: CurrentUser
) -> CareerSource:
    return await service.record_result(source_id, payload)
