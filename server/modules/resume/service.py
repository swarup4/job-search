import asyncio
from datetime import UTC, datetime

from beanie import PydanticObjectId

from config.errors import Conflict, Invalid, NotFound
from modules.application import ApplicationStage, stage_application
from modules.match import Match, ReviewState, get_match
from modules.profile import get_user_profile
from modules.resume.compile import to_pdf
from modules.resume.layout import analyse, page_texts
from modules.resume.models import (
    BaseResume,
    BaseResumeStore,
    LayoutReport,
    ResumeStore,
    TailoredResume,
)
from modules.tailored_profile import insert_tailored_profile, read_changes
from modules.template import get_template


class ResumeNotFound(NotFound):
    def __init__(self, job_id: PydanticObjectId) -> None:
        super().__init__(f"no tailored resume for job {job_id}")


class BaseResumeNotFound(NotFound):
    def __init__(self, user_id: PydanticObjectId) -> None:
        super().__init__(f"no default resume for user {user_id}")


class SelectionGateNotPassed(Conflict):
    """FR-7.3 — tailoring before the user answered the interrupt."""


class Fabrication(Invalid):
    """NFR-8 — a keyword in the .tex that the user never checked."""

    def __init__(self, keywords: list[str]) -> None:
        super().__init__(
            "incorporated keywords the user did not select: " + ", ".join(sorted(keywords))
        )


async def store_resume(user_id: PydanticObjectId, payload: ResumeStore) -> TailoredResume:
    match = await get_match(user_id, payload.jobId)

    if match.review.state is not ReviewState.SELECTED:
        raise SelectionGateNotPassed(
            f"job {payload.jobId} is {match.review.state}, not a completed keyword selection"
        )

    # The load-bearing check. The agent may incorporate fewer keywords than the
    # user chose — a selection with no honest place is left out — but never more.
    labels = {keyword.key: keyword.label for keyword in match.missing}
    allowed = {labels[key] for key in match.review.selectedKeys if key in labels}
    invented = [keyword for keyword in payload.incorporated if keyword not in allowed]
    if invented:
        raise Fabrication(invented)

    # Read before anything is stored, so a failure here leaves no half-recorded version.
    work, skill = await read_changes(user_id, payload.tex)

    latest = await _latest(user_id, payload.jobId)
    resume = TailoredResume(
        **payload.model_dump(),
        userId=user_id,
        matchId=match.id,
        selectedKeys=list(match.review.selectedKeys),
        version=1 if latest is None else latest.version + 1,
    )
    await resume.insert()
    await insert_tailored_profile(user_id, resume.jobId, resume.id, work, skill)

    await stage_application(
        user_id,
        ApplicationStage(jobId=payload.jobId, resumeId=resume.id, texPath=resume.filePath),
    )
    return resume


async def get_resume(user_id: PydanticObjectId, job_id: PydanticObjectId) -> TailoredResume:
    resume = await _latest(user_id, job_id)
    if resume is None:
        raise ResumeNotFound(job_id)
    return resume


async def _latest(user_id: PydanticObjectId, job_id: PydanticObjectId) -> TailoredResume | None:
    return (
        await TailoredResume.find(TailoredResume.userId == user_id, TailoredResume.jobId == job_id)
        .sort(-TailoredResume.version)
        .first_or_none()
    )


# --- the default resume ------------------------------------------------------


async def get_base_resume(user_id: PydanticObjectId) -> BaseResume:
    resume = await BaseResume.find_one(BaseResume.userId == user_id)
    if resume is None:
        raise BaseResumeNotFound(user_id)
    return resume


async def has_base_resume(user_id: PydanticObjectId) -> bool:
    return await BaseResume.find_one(BaseResume.userId == user_id) is not None


async def save_base_resume(user_id: PydanticObjectId, payload: BaseResumeStore) -> BaseResume:
    """Upsert: there is one default resume per user, so submitting again replaces it.

    The .tex is stored exactly as posted. `get_template` runs only to reject a
    template id that does not exist and to record the name alongside the id, so the
    picker can show what was chosen without a second read.
    """
    template = await get_template(payload.templateId)

    resume = await BaseResume.find_one(BaseResume.userId == user_id)
    if resume is None:
        resume = BaseResume(
            userId=user_id,
            templateId=template.id,
            templateName=template.name,
            tex=payload.tex,
        )
        await resume.insert()
        return resume

    resume.templateId = template.id
    resume.templateName = template.name
    resume.tex = payload.tex
    resume.updatedAt = datetime.now(UTC)
    await resume.save()
    return resume


async def layout(user_id: PydanticObjectId, job_id: PydanticObjectId) -> LayoutReport:
    """Compiles the tailored resume, and the base one for its page count, side by side."""
    tailored = await get_resume(user_id, job_id)
    base = await BaseResume.find_one(BaseResume.userId == user_id)
    contacts, keywords = await _expected_text(user_id, tailored)
    if base is None:
        pages = page_texts(await to_pdf(tailored.tex))
        return analyse(pages, None, contacts, keywords)
    tailored_pdf, base_pdf = await asyncio.gather(to_pdf(tailored.tex), to_pdf(base.tex))
    return analyse(page_texts(tailored_pdf), len(page_texts(base_pdf)), contacts, keywords)


async def _expected_text(
    user_id: PydanticObjectId, tailored: TailoredResume
) -> tuple[list[str], list[str]]:
    """What the PDF must still say: the contact line a template renders, and each selected
    keyword by the label the user ticked. Location is left out: a template may print only
    the city."""
    user = await get_user_profile(user_id)
    contacts = [user.name, str(user.email)]
    if user.profile is not None:
        contacts += [user.profile.phone] if user.profile.phone else []
        contacts += [link.value for link in user.profile.links]
    match = await Match.get(tailored.matchId)
    labels = {keyword.key: keyword.label for keyword in match.missing} if match else {}
    return contacts, [labels.get(key, key) for key in tailored.selectedKeys]
