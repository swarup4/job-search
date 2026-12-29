from beanie import PydanticObjectId

from config.errors import NotFound
from modules.profile import ExperienceRead, SkillRead, get_user_profile
from modules.tailored_profile.content import changed_skills, changed_work
from modules.tailored_profile.models import TailoredProfile


class TailoredProfileNotFound(NotFound):
    def __init__(self, resume_id: PydanticObjectId) -> None:
        super().__init__(f"no tailored profile for resume {resume_id}")


async def read_changes(
    user_id: PydanticObjectId, tex: str
) -> tuple[list[ExperienceRead], list[SkillRead]]:
    """The profile's roles and skill groups that this `.tex` words differently."""
    profile = await get_user_profile(user_id)
    return changed_work(tex, profile.work), changed_skills(tex, profile.skill)


async def insert_tailored_profile(
    user_id: PydanticObjectId,
    job_id: PydanticObjectId,
    resume_id: PydanticObjectId,
    work: list[ExperienceRead],
    skill: list[SkillRead],
) -> None:
    await TailoredProfile(
        userId=user_id, jobId=job_id, resumeId=resume_id, work=work, skill=skill
    ).insert()


async def get_tailored_profile(
    user_id: PydanticObjectId, resume_id: PydanticObjectId
) -> TailoredProfile:
    tailored = await TailoredProfile.find_one(
        TailoredProfile.userId == user_id, TailoredProfile.resumeId == resume_id
    )
    if tailored is None:
        raise TailoredProfileNotFound(resume_id)
    return tailored
