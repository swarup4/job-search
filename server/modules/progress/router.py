from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from modules.account import CurrentUser
from modules.progress import service
from modules.progress.models import ActiveStep

router = APIRouter(tags=["progress"])


@router.get("/active", response_model=list[ActiveStep])
async def active(user_id: CurrentUser) -> list[ActiveStep]:
    """One read of what `streamActive` pushes."""
    return await service.active_steps(user_id)


@router.get("/streamActive", response_class=StreamingResponse)
async def stream_active(user_id: CurrentUser) -> StreamingResponse:
    """The active steps as server-sent events, sent again whenever any step changes."""
    return StreamingResponse(
        service.stream_active(user_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
