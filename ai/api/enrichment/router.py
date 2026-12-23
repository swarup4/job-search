from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Request, Response, status

from api.deps import Caller
from api.enrichment import service
from api.enrichment.models import EnrichmentRequest, EnrichmentRun

router = APIRouter(tags=["enrichment"])


@router.post("/start", response_model=EnrichmentRun, status_code=status.HTTP_202_ACCEPTED)
async def start_enrichment(
    who: Caller, response: Response, body: EnrichmentRequest | None = None
) -> EnrichmentRun:
    """No body: every unread job. `{"jobIds": [...]}`: just those, queued into your run
    when one is already going."""
    token, account_id = who
    run, started = await service.start(token, account_id, body)
    if not started:
        response.status_code = status.HTTP_200_OK
    return run


@router.post("/stop", response_model=EnrichmentRun)
async def stop_enrichment(who: Caller) -> EnrichmentRun:
    _, account_id = who
    return await service.stop(account_id)


@router.get("/events")
async def enrichment_events(
    request: Request,
    who: Caller,
    last_event_id: Annotated[str | None, Header()] = None,
) -> Response:
    _, account_id = who
    return await service.events(request, account_id, last_event_id)
