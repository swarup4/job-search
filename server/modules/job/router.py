from typing import Annotated

from beanie import PydanticObjectId
from fastapi import APIRouter, Query, status

from modules.account import CurrentUser
from modules.job import service
from modules.job.models import (
    CountryCities,
    ExpiryCandidate,
    Job,
    JobCreate,
    JobCreated,
    JobDetailRead,
    JobRead,
    JobSearch,
    JobSearchResult,
    JobStepsRead,
    JobUpdate,
    UnenrichedJobs,
)
from modules.step import Step, StepChange

router = APIRouter(tags=["job"])


@router.get("/locations", response_model=list[str])
async def locations(_: CurrentUser) -> list[str]:
    return await service.locations()


@router.get("/countries", response_model=list[CountryCities])
async def countries(_: CurrentUser) -> list[CountryCities]:
    return await service.countries()


@router.get("/technologies", response_model=list[str])
async def technologies(_: CurrentUser) -> list[str]:
    return await service.technologies()


@router.get("/expiryCheck", response_model=list[ExpiryCandidate])
async def expiry_candidates(
    _: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    stale_days: Annotated[int, Query(alias="staleDays", ge=0, le=90)] = 3,
) -> list[Job]:
    """The jobs the AI tier's expiry sweep should ask their board about next."""
    return await service.expiry_candidates(limit, stale_days)


@router.get("/unenriched", response_model=UnenrichedJobs)
async def unenriched_jobs(
    _: CurrentUser,
    limit: Annotated[int, Query(ge=0, le=100)] = 50,
    skip: Annotated[int, Query(ge=0)] = 0,
) -> UnenrichedJobs:
    """Jobs whose posting the model has not read yet. `limit=0` answers just the count."""
    return await service.unenriched_jobs(limit, skip)


@router.post("/search", response_model=JobSearchResult)
async def search_jobs(filters: JobSearch, user_id: CurrentUser) -> JobSearchResult:
    return await service.search_jobs(user_id, filters)


@router.post("/createJob", response_model=JobCreated, status_code=status.HTTP_201_CREATED)
async def create_job(payload: JobCreate, _: CurrentUser) -> JobCreated:
    return await service.create_job(payload)


@router.get("/getJob/{job_id}", response_model=JobRead)
async def get_job(job_id: PydanticObjectId, _: CurrentUser) -> Job:
    return await service.get_job(job_id)


@router.get("/getJobDetails/{job_id}", response_model=JobDetailRead)
async def get_job_details(job_id: PydanticObjectId, user_id: CurrentUser) -> JobDetailRead:
    return await service.get_job_detail(job_id, user_id)


@router.patch("/updateJob/{job_id}", response_model=JobRead)
async def update_job(job_id: PydanticObjectId, payload: JobUpdate, _: CurrentUser) -> Job:
    return await service.update_job(job_id, payload)


@router.post("/steps/process/{job_id}", response_model=Step)
async def change_process_step(
    job_id: PydanticObjectId, change: StepChange, user_id: CurrentUser
) -> Step:
    """Written by the AI tier around the Process model call. 409 for a change the step's
    state does not allow, such as a second finish."""
    return await service.change_process_step(job_id, user_id, change)


@router.get("/steps/{job_id}", response_model=JobStepsRead)
async def job_steps(job_id: PydanticObjectId, user_id: CurrentUser) -> JobStepsRead:
    """Process, and your Match, Resume tailor and Interview prep, for the job page's tracker."""
    return await service.job_steps(job_id, user_id)
