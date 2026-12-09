from beanie import PydanticObjectId
from fastapi import APIRouter, Query, status

from modules.account import CurrentUser
from modules.match import service
from modules.match.models import (
    KeywordSelection,
    Match,
    MatchRead,
    MatchWrite,
    SkillGaps,
    UnscoredJobs,
)
from modules.step import Step, StepChange

router = APIRouter(tags=["match"])


@router.get("/unscored", response_model=UnscoredJobs)
async def unscored(
    user_id: CurrentUser,
    limit: int = Query(default=10, ge=0, le=50),
    relevant: bool = False,
) -> UnscoredJobs:
    """`relevant` keeps only jobs inside the caller's saved roles, skills and
    locations: what a scoring run takes, so nobody pays to score the whole shared
    catalogue."""
    return await service.unscored(user_id, limit, relevant)


@router.post("/selection/{job_id}", response_model=MatchRead)
async def record_selection(
    job_id: PydanticObjectId, payload: KeywordSelection, user_id: CurrentUser
) -> Match:
    """Resolves the FR-7.3 keyword interrupt. There is no bulk variant on purpose."""
    return await service.record_selection(user_id, job_id, payload)


@router.post("/writeMatch", response_model=MatchRead, status_code=status.HTTP_201_CREATED)
async def write_match(payload: MatchWrite, user_id: CurrentUser) -> Match:
    return await service.write_match(user_id, payload)


@router.get("/skillGaps", response_model=SkillGaps)
async def skill_gaps(
    user_id: CurrentUser, limit: int = Query(default=30, ge=1, le=100)
) -> SkillGaps:
    """Your missing keywords across every scored job, most asked-for first."""
    return await service.skill_gaps(user_id, limit)


@router.get("/getMatch/{job_id}", response_model=MatchRead)
async def get_match(job_id: PydanticObjectId, user_id: CurrentUser) -> Match:
    return await service.get_match(user_id, job_id)


@router.post("/steps/{job_id}", response_model=Step)
async def change_match_step(
    job_id: PydanticObjectId, change: StepChange, user_id: CurrentUser
) -> Step:
    """Written by the AI tier around the compare call. 409 for a change the step's state
    does not allow."""
    return await service.change_match_step(user_id, job_id, change)
