from datetime import UTC, datetime

from beanie import PydanticObjectId
from pymongo.errors import DuplicateKeyError

from config.errors import Invalid, NotFound
from modules.job import JobRead, SearchTargets, count_jobs, get_job, list_jobs
from modules.match.models import (
    KeywordReview,
    KeywordSelection,
    Match,
    MatchWrite,
    PendingCounts,
    ReviewState,
    SkillGap,
    SkillGaps,
    UnscoredJobs,
)
from modules.preference import get_preference
from modules.step import Step, StepChange, change_step


class MatchNotFound(NotFound):
    def __init__(self, job_id: PydanticObjectId) -> None:
        super().__init__(f"no match for job {job_id}")


class UnknownKeyword(Invalid):
    def __init__(self, keys: list[str]) -> None:
        super().__init__(f"not in this match's missing list: {', '.join(sorted(keys))}")


async def write_match(user_id: PydanticObjectId, payload: MatchWrite) -> Match:
    # Raises JobNotFound for a job that is not yours, so a match never dangles and
    # never attaches to someone else's posting.
    await get_job(payload.jobId)

    match = await Match.find_one(Match.userId == user_id, Match.jobId == payload.jobId)
    if match is None:
        match = Match(**payload.model_dump(), userId=user_id)
    else:
        # A re-score replaces the agent's findings and resets the gate: the user
        # must not inherit an approval given against different keywords.
        for field, value in payload.model_dump(exclude={"jobId"}).items():
            setattr(match, field, value)
        match.review = KeywordReview()
        match.scoredAt = datetime.now(UTC)

    if payload.gate:
        # A gated job was never compared, so it has no keywords to choose. Left pending,
        # it would count as waiting on the user and the review banner would open it.
        match.review = KeywordReview(state=ReviewState.SKIPPED)

    await match.save()
    return match


async def get_match(user_id: PydanticObjectId, job_id: PydanticObjectId) -> Match:
    match = await Match.find_one(Match.userId == user_id, Match.jobId == job_id)
    # A row whose Match step is still running has nothing to read yet.
    if match is None or match.score is None:
        raise MatchNotFound(job_id)
    return match


async def record_selection(
    user_id: PydanticObjectId, job_id: PydanticObjectId, payload: KeywordSelection
) -> Match:
    """The keyword interrupt resolving. Only keys the agent offered may be selected."""
    match = await get_match(user_id, job_id)

    offered = {keyword.key for keyword in match.missing}
    unknown = [key for key in payload.selectedKeys if key not in offered]
    if unknown:
        raise UnknownKeyword(unknown)

    match.review = KeywordReview(
        state=ReviewState.SKIPPED if payload.skip else ReviewState.SELECTED,
        selectedKeys=[] if payload.skip else list(dict.fromkeys(payload.selectedKeys)),
        reviewedAt=datetime.now(UTC),
    )
    await match.save()
    return match


async def gated_job_ids(user_id: PydanticObjectId) -> list[PydanticObjectId]:
    """The jobs this user's search targets set aside before any comparison."""
    rows = await Match.find({"userId": user_id, "gate": {"$ne": None}}).to_list()
    return [row.jobId for row in rows]


async def pending_counts(user_id: PydanticObjectId) -> PendingCounts:
    waiting = Match.find(
        {"userId": user_id, "score": {"$ne": None}, "review.state": ReviewState.PENDING.value}
    )
    oldest = await waiting.clone().sort(+Match.scoredAt).first_or_none()
    return PendingCounts(
        keywordSelections=await waiting.count(),
        nextJobId=oldest.jobId if oldest else None,
    )


async def unscored(user_id: PydanticObjectId, limit: int, relevant: bool = False) -> UnscoredJobs:
    """`relevant` narrows the jobs to the user's saved search targets. The catalogue
    is shared, so without it a scoring run pays for every posting anyone discovered."""
    scored = [
        match.jobId
        for match in await Match.find({"userId": user_id, "score": {"$ne": None}}).to_list()
    ]
    targets = None
    if relevant:
        preference = await get_preference(user_id)
        targets = SearchTargets(
            roles=preference.roles, skills=preference.skills, locations=preference.locations
        )
    jobs = await list_jobs(limit=limit, exclude=scored, targets=targets) if limit else []
    return UnscoredJobs(
        total=await count_jobs(exclude=scored, targets=targets),
        jobs=[JobRead.model_validate(job, from_attributes=True) for job in jobs],
    )


async def skill_gaps(user_id: PydanticObjectId, limit: int) -> SkillGaps:
    """Every Missing keyword across your scored jobs, counted by key. Gated matches are
    left out: they were never compared, so they have no Missing list to count."""
    scored = {"userId": user_id, "score": {"$ne": None}, "gate": None}
    rows = await Match.aggregate(
        [
            {"$match": scored},
            {
                "$lookup": {
                    "from": "applications",
                    "localField": "jobId",
                    "foreignField": "jobId",
                    "as": "application",
                    "pipeline": [
                        {"$match": {"userId": user_id, "status": {"$ne": "withdrawn"}}},
                        {"$project": {"_id": 1}},
                    ],
                }
            },
            {"$unwind": "$missing"},
            {
                "$group": {
                    "_id": "$missing.key",
                    "label": {"$first": "$missing.label"},
                    "jobs": {"$sum": 1},
                    "shortlisted": {
                        "$sum": {"$cond": [{"$gt": [{"$size": "$application"}, 0]}, 1, 0]}
                    },
                    "nearMisses": {
                        "$sum": {"$cond": [{"$ifNull": ["$missing.nearMiss", False]}, 1, 0]}
                    },
                }
            },
            {"$sort": {"jobs": -1, "shortlisted": -1, "_id": 1}},
            {"$limit": limit},
        ]
    ).to_list()
    return SkillGaps(
        scoredJobs=await Match.find(scored).count(),
        gaps=[
            SkillGap(key=row["_id"], **{k: v for k, v in row.items() if k != "_id"}) for row in rows
        ],
    )


async def change_match_step(
    user_id: PydanticObjectId, job_id: PydanticObjectId, change: StepChange
) -> Step:
    """Your Match step. Starting it creates your match row with no score, so the step has
    somewhere to live before the comparison returns."""
    if change.state == "running":
        await get_job(job_id)
        if await Match.find_one(Match.userId == user_id, Match.jobId == job_id) is None:
            try:
                await Match(userId=user_id, jobId=job_id, score=None, scoredAt=None).insert()
            except DuplicateKeyError:
                # Another start won the race; its row serves this one too.
                pass
    return await change_step(
        Match.get_pymongo_collection(),
        {"userId": user_id, "jobId": job_id},
        "steps.match",
        change,
        user_id,
        MatchNotFound(job_id),
    )
