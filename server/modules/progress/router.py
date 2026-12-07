from fastapi import APIRouter

from modules.account import CurrentUser
from modules.progress import service
from modules.progress.models import ActiveStep

router = APIRouter(tags=["progress"])


@router.get("/active", response_model=list[ActiveStep])
async def active(user_id: CurrentUser) -> list[ActiveStep]:
    """Polled by the sidebar: every 3 s while anything runs, every 30 s otherwise."""
    return await service.active_steps(user_id)
