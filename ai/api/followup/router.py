from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Request, Response, status

from api.deps import Caller
from api.followup import service
from api.followup.models import FollowUpRun

router = APIRouter(tags=["followup"])


@router.post("/start", response_model=FollowUpRun, status_code=status.HTTP_202_ACCEPTED)
async def start_followup(who: Caller, response: Response) -> FollowUpRun:
    """Draft follow-ups for your overdue applications. 422 when none is due."""
    token, account_id = who
    run, started = await service.start(token, account_id)
    if not started:
        response.status_code = status.HTTP_200_OK
    return run


@router.get("/events")
async def followup_events(
    request: Request,
    who: Caller,
    last_event_id: Annotated[str | None, Header()] = None,
) -> Response:
    """Your latest run: `run_started`, `job_done` per application, then `run_done`. 204
    when you have none."""
    _, account_id = who
    return await service.events(request, account_id, last_event_id)
