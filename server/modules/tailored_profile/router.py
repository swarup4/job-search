from beanie import PydanticObjectId
from fastapi import APIRouter

from modules.account import CurrentUser
from modules.tailored_profile import service
from modules.tailored_profile.models import TailoredProfile, TailoredProfileRead

router = APIRouter(tags=["tailored-profile"])


@router.get("/getTailoredProfile/{resume_id}", response_model=TailoredProfileRead)
async def get_tailored_profile(
    resume_id: PydanticObjectId, user_id: CurrentUser
) -> TailoredProfile:
    """The profile entries this resume words differently from the profile."""
    return await service.get_tailored_profile(user_id, resume_id)
