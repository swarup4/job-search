from typing import Literal

from beanie import PydanticObjectId
from fastapi import APIRouter, Query, status

from modules.account import CurrentUser
from modules.application import service
from modules.application.models import (
    AnswerBank,
    AnswersWrite,
    ApplicantFields,
    ApplicantProfile,
    ApplicantRead,
    Application,
    ApplicationFill,
    ApplicationRead,
    ApplicationStatus,
    Board,
    BoardCard,
    FollowUpDraft,
    FollowUpResolve,
    FollowUpWrite,
    Insights,
    InterviewPrep,
    InterviewPrepWrite,
    ShortlistRow,
    StatusTransition,
    SubmittedRecord,
    Tracker,
)
from modules.step import Step, StepChange

router = APIRouter(tags=["application"])


# --- the applicant's standing answers ----------------------------------------


@router.get("/applicant", response_model=ApplicantRead)
async def get_applicant(user_id: CurrentUser) -> ApplicantProfile:
    return await service.get_applicant(user_id)


@router.put("/applicant", response_model=ApplicantRead)
async def save_applicant(payload: ApplicantFields, user_id: CurrentUser) -> ApplicantProfile:
    return await service.save_applicant(user_id, payload)


@router.get("/answer-bank", response_model=list[AnswerBank])
async def answer_bank(user_id: CurrentUser) -> list[AnswerBank]:
    """Read by the extension's background worker for screening questions."""
    return await service.list_answer_bank(user_id)


@router.post("/saveAnswers", response_model=list[AnswerBank])
async def save_answers(payload: AnswersWrite, user_id: CurrentUser) -> list[AnswerBank]:
    """Written by the extension when the user answers a question in its panel."""
    return await service.save_answers(user_id, payload.answers)


@router.get("/tracker", response_model=Tracker)
async def tracker(user_id: CurrentUser) -> Tracker:
    """The Applications screen in one call: staged and submitted, with each job joined."""
    return await service.tracker(user_id)


BoardColumnKey = Literal["new", "setAside", "shortlisted", "staged", "applied", "interview"]


@router.get("/board", response_model=Board)
async def board(user_id: CurrentUser, limit: int = Query(default=5, ge=1, le=50)) -> Board:
    return await service.board(user_id, limit)


@router.get("/board/{column}", response_model=list[BoardCard])
async def board_column(
    column: BoardColumnKey,
    user_id: CurrentUser,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=5, ge=1, le=50),
) -> list[BoardCard]:
    return await service.board_column(user_id, column, skip, limit)


@router.get("/shortlist", response_model=list[ShortlistRow])
async def shortlisted_jobs(user_id: CurrentUser) -> list[ShortlistRow]:
    return await service.shortlisted_jobs(user_id)


@router.post("/shortlist/{job_id}", response_model=ApplicationRead)
async def shortlist(job_id: PydanticObjectId, user_id: CurrentUser) -> Application:
    return await service.shortlist(user_id, job_id)


@router.delete("/shortlist/{job_id}", response_model=ApplicationRead | None)
async def unshortlist(job_id: PydanticObjectId, user_id: CurrentUser) -> Application | None:
    return await service.unshortlist(user_id, job_id)


@router.post("/fill/{application_id}", response_model=ApplicationRead)
async def record_fill(
    application_id: PydanticObjectId, payload: ApplicationFill, user_id: CurrentUser
) -> Application:
    return await service.record_fill(user_id, application_id, payload)


@router.put("/prep/{job_id}", response_model=InterviewPrep)
async def store_prep(
    job_id: PydanticObjectId, payload: InterviewPrepWrite, user_id: CurrentUser
) -> InterviewPrep:
    """Written by the AI tier: the interview prep pack for your application to a job."""
    return await service.store_prep(user_id, job_id, payload)


@router.get("/prep/{job_id}", response_model=InterviewPrep)
async def get_prep(job_id: PydanticObjectId, user_id: CurrentUser) -> InterviewPrep:
    return await service.get_prep(user_id, job_id)


@router.delete("/prep/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def complete_prep(job_id: PydanticObjectId, user_id: CurrentUser) -> None:
    """You are done with this prep: its questions, answers and stories are deleted."""
    await service.complete_prep(user_id, job_id)


@router.get("/insights", response_model=Insights)
async def insights(user_id: CurrentUser) -> Insights:
    """Your funnel, response rate by source, days per stage and quiet applications."""
    return await service.insights(user_id)


@router.get("/submitted/{application_id}", response_model=SubmittedRecord)
async def submitted_record(
    application_id: PydanticObjectId, user_id: CurrentUser
) -> SubmittedRecord:
    """The resume and posting as they were when you confirmed you submitted."""
    return await service.submitted_record(user_id, application_id)


@router.put("/storeFollowUp/{application_id}", response_model=FollowUpDraft)
async def store_follow_up(
    application_id: PydanticObjectId, payload: FollowUpWrite, user_id: CurrentUser
) -> FollowUpDraft:
    """Written by the AI tier: a drafted follow-up. 409 unless the application was
    submitted and is still open."""
    return await service.store_follow_up(user_id, application_id, payload)


@router.post("/resolveFollowUp/{application_id}", response_model=ApplicationRead)
async def resolve_follow_up(
    application_id: PydanticObjectId, payload: FollowUpResolve, user_id: CurrentUser
) -> Application:
    """You sent the draft yourself, or discarded it. Either way the next nudge is set."""
    return await service.resolve_follow_up(user_id, application_id, payload.sent)


@router.patch("/status/{application_id}", response_model=ApplicationRead)
async def set_status(
    application_id: PydanticObjectId, payload: StatusTransition, user_id: CurrentUser
) -> Application:
    return await service.set_status(user_id, application_id, payload)


@router.get("", response_model=list[ApplicationRead])
async def list_applications(
    user_id: CurrentUser,
    statuses: list[ApplicationStatus] | None = Query(default=None, alias="status"),
) -> list[Application]:
    return await service.list_applications(user_id, statuses)


@router.post("/steps/{step}/{job_id}", response_model=Step)
async def change_application_step(
    job_id: PydanticObjectId,
    step: Literal["tailor", "interviewPrep"],
    change: StepChange,
    user_id: CurrentUser,
) -> Step:
    """Written by the AI tier around tailoring and interview prep. 409 for a change the
    step's state does not allow."""
    return await service.change_application_step(user_id, job_id, step, change)
