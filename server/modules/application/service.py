import asyncio
import re
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from statistics import median
from typing import Any, Literal

from beanie import PydanticObjectId
from pymongo.errors import DuplicateKeyError

from config.config import CONFIG
from config.errors import Conflict, NotFound
from modules.application.models import (
    AnswerBank,
    AnswerWrite,
    ApplicantFields,
    ApplicantProfile,
    Application,
    ApplicationFill,
    ApplicationStage,
    ApplicationStatus,
    Badges,
    Board,
    BoardCard,
    BoardColumn,
    BoardCounts,
    FollowUpDraft,
    FollowUpWrite,
    FunnelStep,
    Insights,
    InterviewPrep,
    InterviewPrepWrite,
    QuietApplication,
    ShortlistRow,
    SourceRate,
    StageChange,
    StatusTransition,
    SubmittedRecord,
    Tracker,
    TrackerRow,
)
from modules.job import Job, count_jobs, get_job
from modules.match import gated_job_ids, pending_counts
from modules.step import Step, StepChange, change_step

# Before the user reports a submit. Past these, the row records what was actually sent.
PRE_SUBMIT = (ApplicationStatus.SHORTLISTED, ApplicationStatus.STAGED, ApplicationStatus.WITHDRAWN)


class ApplicationNotFound(NotFound):
    def __init__(self, application_id: PydanticObjectId) -> None:
        super().__init__(f"application {application_id} not found")


class SubmitNotConfirmed(Conflict):
    """FR-5.3 / NFR-7 — nothing may report itself as submitted on its own."""


class NoFollowUp(Conflict):
    """Nothing to follow up on: never submitted, already closed, or no draft waiting."""


class AlreadySubmitted(Conflict):
    """A submitted application leaves the shortlist through its own status, not the bookmark."""


async def get_for_job(user_id: PydanticObjectId, job_id: PydanticObjectId) -> Application | None:
    return await Application.find_one(Application.userId == user_id, Application.jobId == job_id)


async def shortlist(user_id: PydanticObjectId, job_id: PydanticObjectId) -> Application:
    """Starts the user's work on a job. A repeat returns the row as it is; a withdrawn
    row comes back as shortlisted."""
    await get_job(job_id)
    application = await get_for_job(user_id, job_id)
    if application is None:
        application = Application(userId=user_id, jobId=job_id)
        await application.insert()
        return application

    if application.status is ApplicationStatus.WITHDRAWN:
        application.status = ApplicationStatus.SHORTLISTED
        application.shortlistedAt = datetime.now(UTC)
        await application.save()
    return application


async def unshortlist(user_id: PydanticObjectId, job_id: PydanticObjectId) -> Application | None:
    """An untouched row is deleted, so the job goes back to New. Once a resume hangs off
    it the row is kept, withdrawn. None means it was deleted, or never existed."""
    application = await get_for_job(user_id, job_id)
    if application is None:
        return None
    if application.status not in PRE_SUBMIT:
        raise AlreadySubmitted(
            f"job {job_id} was submitted; change the application's status instead"
        )

    if application.status is ApplicationStatus.SHORTLISTED and application.resumeId is None:
        await application.delete()
        return None

    application.status = ApplicationStatus.WITHDRAWN
    application.lastActivityAt = datetime.now(UTC)
    application.lastActivityNote = "Removed from shortlist"
    await application.save()
    return application


async def stage_application(user_id: PydanticObjectId, payload: ApplicationStage) -> Application:
    """A tailored resume stages the user's one row for this job, creating it when the job
    was never shortlisted. Re-tailoring after a submit stores the resume version only:
    the row keeps the .tex that was actually sent."""
    application = await get_for_job(user_id, payload.jobId)
    if application is None:
        application = Application(userId=user_id, jobId=payload.jobId)
    elif application.status not in PRE_SUBMIT:
        return application

    for field, value in payload.model_dump().items():
        setattr(application, field, value)
    application.status = ApplicationStatus.STAGED
    application.stagedAt = datetime.now(UTC)
    await application.save()
    return application


async def get_application(
    user_id: PydanticObjectId, application_id: PydanticObjectId
) -> Application:
    application = await Application.find_one(
        Application.id == application_id, Application.userId == user_id
    )
    if application is None:
        raise ApplicationNotFound(application_id)
    return application


async def list_applications(
    user_id: PydanticObjectId, statuses: list[ApplicationStatus] | None = None
) -> list[Application]:
    query: dict[str, object] = {"userId": user_id}
    if statuses:
        query["status"] = {"$in": statuses}
    return (
        await Application.find(query)
        .sort(-Application.stagedAt, -Application.shortlistedAt)
        .to_list()
    )


async def _started_job_ids(user_id: PydanticObjectId) -> list[PydanticObjectId]:
    rows = await Application.find(Application.userId == user_id).to_list()
    return [row.jobId for row in rows]


async def board_counts(user_id: PydanticObjectId) -> BoardCounts:
    rows = await Application.aggregate(
        [{"$match": {"userId": user_id}}, {"$group": {"_id": "$status", "n": {"$sum": 1}}}]
    ).to_list()
    by_status = {row["_id"]: row["n"] for row in rows}
    started, gated = await asyncio.gather(_started_job_ids(user_id), gated_job_ids(user_id))
    return BoardCounts(
        new=await count_jobs(exclude=started + gated),
        setAside=await Job.find(_pool_query("setAside", started, gated)).count(),
        shortlisted=by_status.get(ApplicationStatus.SHORTLISTED, 0),
        staged=by_status.get(ApplicationStatus.STAGED, 0),
        applied=by_status.get(ApplicationStatus.APPLIED, 0)
        + by_status.get(ApplicationStatus.VIEWED, 0)
        + by_status.get(ApplicationStatus.SCREENING, 0),
        interview=by_status.get(ApplicationStatus.INTERVIEW, 0),
    )


# The application columns and the statuses each shows; `applied` folds in `viewed`.
BOARD_COLUMNS: dict[str, list[ApplicationStatus]] = {
    "shortlisted": [ApplicationStatus.SHORTLISTED],
    "staged": [ApplicationStatus.STAGED],
    "applied": [ApplicationStatus.APPLIED, ApplicationStatus.VIEWED, ApplicationStatus.SCREENING],
    "interview": [ApplicationStatus.INTERVIEW],
}


def _your_match(user_id: PydanticObjectId, job_field: str) -> list[dict[str, object]]:
    """Stages joining the caller's match headline onto each row, keyed on `job_field`."""
    return [
        {
            "$lookup": {
                "from": "matches",
                "localField": job_field,
                "foreignField": "jobId",
                "as": "match",
                "pipeline": [
                    {"$match": {"userId": user_id, "score": {"$ne": None}}},
                    {
                        "$project": {
                            "_id": 0,
                            "score": 1,
                            "reviewState": "$review.state",
                            "risk": {"$arrayElemAt": ["$risks.title", 0]},
                            "gate": 1,
                        }
                    },
                ],
            }
        },
        {"$unwind": {"path": "$match", "preserveNullAndEmptyArrays": True}},
    ]


def _card(
    job: dict[str, Any], match: dict[str, Any] | None, application: dict[str, Any] | None
) -> BoardCard:
    application = application or {}
    return BoardCard(
        id=job["_id"],
        title=job["title"],
        company=job["company"],
        location=job["location"],
        source=job["source"],
        discoveredAt=job["discoveredAt"],
        deadlineAt=job.get("deadlineAt"),
        expiredAt=job.get("expiredAt"),
        **(match or {}),
        texPath=application.get("texPath"),
        stagedAt=application.get("stagedAt"),
        lastActivityAt=application.get("lastActivityAt"),
        lastActivityNote=application.get("lastActivityNote"),
    )


async def _new_cards(
    user_id: PydanticObjectId, match: dict[str, object], skip: int, limit: int
) -> list[BoardCard]:
    rows = await Job.aggregate(
        [
            {"$match": match},
            {"$sort": {"discoveredAt": -1}},
            {"$skip": skip},
            {"$limit": limit},
            *_your_match(user_id, "_id"),
        ]
    ).to_list()
    return [_card(row, row.get("match"), None) for row in rows]


async def _application_cards(
    user_id: PydanticObjectId, statuses: list[ApplicationStatus], skip: int, limit: int
) -> list[BoardCard]:
    rows = await Application.aggregate(
        [
            {"$match": {"userId": user_id, "status": {"$in": [s.value for s in statuses]}}},
            # The order `list_applications` has always used.
            {"$sort": {"stagedAt": -1, "shortlistedAt": -1}},
            {"$skip": skip},
            {"$limit": limit},
            {
                "$lookup": {
                    "from": "jobs",
                    "localField": "jobId",
                    "foreignField": "_id",
                    "as": "job",
                }
            },
            {"$unwind": "$job"},
            *_your_match(user_id, "jobId"),
        ]
    ).to_list()
    return [_card(row["job"], row.get("match"), row) for row in rows]


async def board_column(
    user_id: PydanticObjectId, column: str, skip: int, limit: int
) -> list[BoardCard]:
    """One column's cards after the first `skip` — the Pipeline's "Show more"."""
    if column in ("new", "setAside"):
        started, gated = await asyncio.gather(_started_job_ids(user_id), gated_job_ids(user_id))
        return await _new_cards(user_id, _pool_query(column, started, gated), skip, limit)
    return await _application_cards(user_id, BOARD_COLUMNS[column], skip, limit)


def _pool_query(
    column: str, started: list[PydanticObjectId], gated: list[PydanticObjectId]
) -> dict[str, object]:
    """New and Set aside split the jobs you have not acted on, on whether a gate stopped
    them. A gated job you shortlisted anyway stays in its application column."""
    if column == "setAside":
        acted_on = set(started)
        return {"_id": {"$in": [job for job in gated if job not in acted_on]}, "expiredAt": None}
    return {"_id": {"$nin": started + gated}, "expiredAt": None}


async def board(user_id: PydanticObjectId, limit: int) -> Board:
    """The first `limit` cards of each column, your match joined in. Each column carries
    its own total so "Show more" knows when to stop."""
    started, gated = await asyncio.gather(_started_job_ids(user_id), gated_job_ids(user_id))
    counts, new, set_aside, *columns = await asyncio.gather(
        board_counts(user_id),
        _new_cards(user_id, _pool_query("new", started, gated), 0, limit),
        _new_cards(user_id, _pool_query("setAside", started, gated), 0, limit),
        *(_application_cards(user_id, statuses, 0, limit) for statuses in BOARD_COLUMNS.values()),
    )
    totals = counts.model_dump()
    return Board(
        columns={
            "new": BoardColumn(count=counts.new, cards=new),
            "setAside": BoardColumn(count=counts.setAside, cards=set_aside),
            **{
                key: BoardColumn(count=totals[key], cards=cards)
                for key, cards in zip(BOARD_COLUMNS, columns, strict=True)
            },
        },
    )


async def record_fill(
    user_id: PydanticObjectId, application_id: PydanticObjectId, payload: ApplicationFill
) -> Application:
    """The extension reports what it filled and highlighted. Status does not move —
    only the user pressing Submit moves it."""
    application = await get_application(user_id, application_id)
    application.fieldsFilled = payload.fieldsFilled
    application.screeningAnswers = payload.screeningAnswers
    await application.save()
    return application


async def set_status(
    user_id: PydanticObjectId,
    application_id: PydanticObjectId,
    payload: StatusTransition,
    follow_up_days: int = 5,
) -> Application:
    application = await get_application(user_id, application_id)

    if payload.status is ApplicationStatus.APPLIED and not payload.confirmedByUser:
        raise SubmitNotConfirmed(
            "an application becomes APPLIED only when the user confirms they submitted it"
        )

    now = datetime.now(UTC)
    application.status = payload.status
    application.lastActivityAt = now
    application.lastActivityNote = payload.note
    # Written for where the application stood before this move.
    application.followUpDraft = None
    application.history.append(
        StageChange(status=payload.status, at=now, note=payload.note, round=payload.round)
    )

    if payload.status is ApplicationStatus.APPLIED:
        application.approvedByUser = True
        application.submittedAt = now
        application.followUpDueAt = now + timedelta(days=follow_up_days)
        # Only the first submit is recorded: re-marking it applied must not swap what
        # the record says was sent.
        if application.submittedResumeId is None:
            await _record_submission(application)

    if payload.status in CLOSED:
        application.followUpDueAt = None

    await application.save()
    return application


# Nothing left to follow up on.
CLOSED = (
    ApplicationStatus.OFFER,
    ApplicationStatus.REJECTED,
    ApplicationStatus.WITHDRAWN,
    ApplicationStatus.NO_RESPONSE,
)


async def _record_submission(application: Application) -> None:
    """Pins the newest tailored resume and copies the posting's text. Read from their
    collections directly: the resume module imports this one, so importing it back
    would be a cycle."""
    db = Application.get_pymongo_collection().database
    resume = await db.resumes.find_one(
        {"userId": application.userId, "jobId": application.jobId}, sort=[("version", -1)]
    )
    if resume is not None:
        application.submittedResumeId = resume["_id"]
        application.submittedResumeVersion = resume.get("version")
    description = await db.job_descriptions.find_one(
        {"jobId": application.jobId}, projection={"jdText": 1}
    )
    if description is not None:
        application.submittedPostingText = description["jdText"]


async def submitted_record(
    user_id: PydanticObjectId, application_id: PydanticObjectId
) -> SubmittedRecord:
    application = await get_application(user_id, application_id)
    tex = None
    if application.submittedResumeId is not None:
        db = Application.get_pymongo_collection().database
        resume = await db.resumes.find_one(
            {"_id": application.submittedResumeId, "userId": user_id}, projection={"tex": 1}
        )
        tex = resume["tex"] if resume else None
    return SubmittedRecord(
        submittedAt=application.submittedAt,
        resumeVersion=application.submittedResumeVersion,
        resumeTex=tex,
        postingText=application.submittedPostingText,
    )


async def store_follow_up(
    user_id: PydanticObjectId, application_id: PydanticObjectId, payload: FollowUpWrite
) -> FollowUpDraft:
    application = await get_application(user_id, application_id)
    if application.submittedAt is None or application.status in CLOSED:
        raise NoFollowUp(f"application {application_id} is not open for a follow-up")
    application.followUpDraft = FollowUpDraft(**payload.model_dump(), draftedAt=datetime.now(UTC))
    await application.save()
    return application.followUpDraft


async def resolve_follow_up(
    user_id: PydanticObjectId, application_id: PydanticObjectId, sent: bool, next_days: int = 7
) -> Application:
    """The nudge moves on after a discard too, or the next run would draft it again."""
    application = await get_application(user_id, application_id)
    if application.followUpDraft is None:
        raise NoFollowUp(f"application {application_id} has no follow-up draft")
    now = datetime.now(UTC)
    application.followUpDraft = None
    application.followUpDueAt = now + timedelta(days=next_days)
    if sent:
        application.lastActivityAt = now
        application.lastActivityNote = "Follow-up sent"
    await application.save()
    return application


async def store_prep(
    user_id: PydanticObjectId, job_id: PydanticObjectId, payload: InterviewPrepWrite
) -> InterviewPrep:
    application = await _application_for_job(user_id, job_id)
    sent = payload.model_dump(exclude_unset=True)
    stored = application.interviewPrep
    # A pack from before the rounds has none to keep, so it is replaced whole.
    if stored and stored.questionGroups:
        rebuilt = {group.round for group in payload.questionGroups}
        kept = [g.model_dump() for g in stored.questionGroups if g.round not in rebuilt]
        sent = {**stored.model_dump(), **sent, "questionGroups": [*kept, *sent["questionGroups"]]}
    application.interviewPrep = InterviewPrep(**{**sent, "builtAt": datetime.now(UTC)})
    await application.save()
    return application.interviewPrep


async def get_prep(user_id: PydanticObjectId, job_id: PydanticObjectId) -> InterviewPrep:
    prep = (await _application_for_job(user_id, job_id)).interviewPrep
    if prep is None:
        raise NotFound(f"no interview prep for job {job_id} yet")
    return prep


async def complete_prep(user_id: PydanticObjectId, job_id: PydanticObjectId) -> None:
    """The step goes back to waiting with it, so the job can be prepared for again."""
    result = await Application.get_pymongo_collection().update_one(
        {"userId": user_id, "jobId": job_id, "interviewPrep": {"$ne": None}},
        {"$set": {"interviewPrep": None, "steps.interviewPrep": Step().model_dump()}},
    )
    if not result.matched_count:
        raise NotFound(f"no interview prep for job {job_id} yet")


async def change_application_step(
    user_id: PydanticObjectId,
    job_id: PydanticObjectId,
    step: Literal["tailor", "interviewPrep"],
    change: StepChange,
) -> Step:
    """Your Resume tailor or Interview prep step. Tailoring a job never shortlisted
    creates its application, as the finished resume would; interview prep needs one."""
    if change.state == "running" and step == "tailor":
        await get_job(job_id)
        if await get_for_job(user_id, job_id) is None:
            try:
                await Application(userId=user_id, jobId=job_id).insert()
            except DuplicateKeyError:
                # Another start won the race; its row serves this one too.
                pass
    return await change_step(
        Application.get_pymongo_collection(),
        {"userId": user_id, "jobId": job_id},
        f"steps.{step}",
        change,
        user_id,
        NotFound(f"you have no application for job {job_id}"),
    )


async def _application_for_job(user_id: PydanticObjectId, job_id: PydanticObjectId) -> Application:
    application = await get_for_job(user_id, job_id)
    if application is None:
        raise NotFound(f"you have no application for job {job_id}")
    return application


async def list_answer_bank(user_id: PydanticObjectId) -> list[AnswerBank]:
    return await AnswerBank.find(AnswerBank.userId == user_id).sort(-AnswerBank.usedCount).to_list()


def _answer_key(question: str) -> str:
    """One entry per question, however its case or punctuation differs between forms."""
    return re.sub(r"[^a-z0-9]+", "_", question.lower()).strip("_")[:120]


async def save_answers(user_id: PydanticObjectId, answers: list[AnswerWrite]) -> list[AnswerBank]:
    """Store each answer under its question, replacing the one given last time."""
    saved: list[AnswerBank] = []
    for item in answers:
        key = _answer_key(item.question)
        if not key:
            continue
        entry = await AnswerBank.find_one(AnswerBank.userId == user_id, AnswerBank.key == key)
        if entry is None:
            entry = AnswerBank(userId=user_id, key=key, question=item.question, answer=item.answer)
        else:
            entry.question, entry.answer = item.question, item.answer
            entry.updatedAt = datetime.now(UTC)
        await entry.save()
        saved.append(entry)
    return saved


async def get_applicant(user_id: PydanticObjectId) -> ApplicantProfile:
    """An unsaved profile reads back empty rather than 404. Nothing is saved until
    the user fills the form in, and the extension asks for this on every fill —
    "you have not filled this in yet" is the normal first answer, not an error."""
    stored = await ApplicantProfile.find_one(ApplicantProfile.userId == user_id)
    return stored or ApplicantProfile(userId=user_id)


async def save_applicant(user_id: PydanticObjectId, payload: ApplicantFields) -> ApplicantProfile:
    """Upsert, and a full replace: one per user, and the Settings form posts the
    whole thing, so an omitted field means the user cleared it."""
    stored = await ApplicantProfile.find_one(ApplicantProfile.userId == user_id)

    if stored is None:
        stored = ApplicantProfile(**payload.model_dump(), userId=user_id)
        await stored.insert()
        return stored

    for field, value in payload.model_dump().items():
        setattr(stored, field, value)
    stored.updatedAt = datetime.now(UTC)
    await stored.save()
    return stored


async def badges(user_id: PydanticObjectId) -> Badges:
    waiting = await pending_counts(user_id)
    return Badges(
        keywordSelections=waiting.keywordSelections,
        nextJobId=waiting.nextJobId,
        staged=await Application.find(
            Application.userId == user_id, Application.status == ApplicationStatus.STAGED
        ).count(),
        shortlisted=await Application.find(
            Application.userId == user_id, Application.status == ApplicationStatus.SHORTLISTED
        ).count(),
    )


async def shortlisted_jobs(user_id: PydanticObjectId) -> list[ShortlistRow]:
    """Your shortlisted jobs, newest first, each with its listing and your match counts —
    one query for the Shortlist screen instead of one request per job."""
    rows = await Application.aggregate(
        [
            {"$match": {"userId": user_id, "status": ApplicationStatus.SHORTLISTED.value}},
            {"$sort": {"shortlistedAt": -1}},
            {
                "$lookup": {
                    "from": "jobs",
                    "localField": "jobId",
                    "foreignField": "_id",
                    "as": "job",
                }
            },
            {"$unwind": "$job"},
            {
                "$lookup": {
                    "from": "matches",
                    "localField": "jobId",
                    "foreignField": "jobId",
                    "as": "match",
                    "pipeline": [
                        {"$match": {"userId": user_id, "score": {"$ne": None}}},
                        {
                            "$project": {
                                "_id": 0,
                                "score": 1,
                                "riskCount": {"$size": "$risks"},
                                "presentCount": {"$size": "$present"},
                                "missingCount": {"$size": "$missing"},
                                "gate": 1,
                                "risk": {"$arrayElemAt": ["$risks.title", 0]},
                            }
                        },
                    ],
                }
            },
            {"$unwind": {"path": "$match", "preserveNullAndEmptyArrays": True}},
        ]
    ).to_list()

    return [
        ShortlistRow(
            **{key: row["job"].get(key) for key in _SHORTLIST_JOB_FIELDS},
            id=row["job"]["_id"],
            shortlistedAt=row.get("shortlistedAt"),
            **row.get("match", {}),
        )
        for row in rows
    ]


_SHORTLIST_JOB_FIELDS = (
    "title",
    "company",
    "location",
    "source",
    "jobType",
    "workMode",
    "salaryText",
    "postedAt",
    "discoveredAt",
    "deadlineAt",
    "expiredAt",
)


async def tracker(user_id: PydanticObjectId) -> Tracker:
    """Shortlisted, staged and submitted applications, each with its job's title, company
    and location from one `$lookup`. A row withdrawn before it was ever submitted is an
    undone shortlist, not an application, and is left out."""
    rows = await Application.aggregate(
        [
            {"$match": {"userId": user_id}},
            {
                "$lookup": {
                    "from": "jobs",
                    "localField": "jobId",
                    "foreignField": "_id",
                    "as": "job",
                }
            },
            {"$unwind": "$job"},
        ]
    ).to_list()

    shortlisted: list[TrackerRow] = []
    staged: list[TrackerRow] = []
    submitted: list[TrackerRow] = []
    for row in rows:
        entry = _tracker_row(row)
        if entry.status is ApplicationStatus.SHORTLISTED:
            shortlisted.append(entry)
        elif entry.status is ApplicationStatus.STAGED:
            staged.append(entry)
        elif entry.submittedAt is not None:
            submitted.append(entry)

    shortlisted.sort(key=lambda entry: _utc(entry.shortlistedAt), reverse=True)
    staged.sort(key=lambda entry: _utc(entry.stagedAt), reverse=True)
    submitted.sort(key=lambda entry: _utc(entry.lastActivityAt or entry.submittedAt), reverse=True)
    return Tracker(shortlisted=shortlisted, staged=staged, submitted=submitted)


_STORED = (
    "jobId",
    "status",
    "ats",
    "applyUrl",
    "texPath",
    "shortlistedAt",
    "stagedAt",
    "submittedAt",
    "lastActivityAt",
    "lastActivityNote",
    "followUpDueAt",
    "followUpDraft",
    "history",
    "submittedResumeVersion",
)


def _tracker_row(row: dict[str, Any]) -> TrackerRow:
    job = row["job"]
    return TrackerRow(
        # The stored fields that carry over as they are; the rest are joined or counted.
        **{key: row[key] for key in _STORED if key in row},
        id=row["_id"],
        title=job["title"],
        company=job["company"],
        location=job["location"],
        listingUrl=job.get("listingUrl"),
        fieldsFilled=len(row.get("fieldsFilled", [])),
        needsAnswer=sum(
            1 for answer in row.get("screeningAnswers", []) if not answer.get("answer")
        ),
    )


# The funnel's stages, in order. Viewed counts as screening: both are the employer's
# first sign of life. An application counts at every stage up to the furthest it reached.
FUNNEL = ("shortlisted", "staged", "applied", "screening", "interview", "offer")
_STAGE_OF = {"viewed": "screening"}
RESPONSES = {
    ApplicationStatus.VIEWED,
    ApplicationStatus.SCREENING,
    ApplicationStatus.INTERVIEW,
    ApplicationStatus.OFFER,
    ApplicationStatus.REJECTED,
}
QUIET_AFTER_DAYS = CONFIG["application"]["quiet_after_days"]


async def insights(
    user_id: PydanticObjectId, now: datetime | None = None, quiet_after: int = QUIET_AFTER_DAYS
) -> Insights:
    """The funnel, response rate by source, median days per stage and the applications
    gone quiet, from one read of your applications joined to their jobs."""
    moment = now or datetime.now(UTC)
    rows = await Application.aggregate(
        [
            {"$match": {"userId": user_id}},
            {
                "$lookup": {
                    "from": "jobs",
                    "localField": "jobId",
                    "foreignField": "_id",
                    "as": "job",
                    "pipeline": [{"$project": {"title": 1, "company": 1, "source": 1}}],
                }
            },
            {"$unwind": "$job"},
        ]
    ).to_list()

    reached = dict.fromkeys(FUNNEL, 0)
    by_source: dict[str, list[int]] = {}
    days: dict[str, list[float]] = {stage: [] for stage in FUNNEL}
    quiet: list[QuietApplication] = []

    for row in rows:
        timeline = _timeline(row)
        furthest = max(
            (FUNNEL.index(stage) for stage, _ in timeline if stage in FUNNEL), default=-1
        )
        for stage in FUNNEL[: furthest + 1]:
            reached[stage] += 1
        for (stage, start), (_, end) in pairwise(timeline):
            if stage in days:
                days[stage].append((end - start).total_seconds() / 86_400)

        if row.get("submittedAt") is None:
            continue
        responded = any(
            ApplicationStatus(entry["status"]) in RESPONSES for entry in row.get("history", [])
        )
        counts = by_source.setdefault(row["job"]["source"], [0, 0])
        counts[0] += 1
        counts[1] += int(responded)

        status = ApplicationStatus(row["status"])
        last = _utc(row.get("lastActivityAt") or row["submittedAt"])
        idle = (moment - last).days
        if status not in CLOSED and idle >= quiet_after:
            quiet.append(
                QuietApplication(
                    id=row["_id"],
                    jobId=row["jobId"],
                    title=row["job"]["title"],
                    company=row["job"]["company"],
                    status=status,
                    daysQuiet=idle,
                )
            )

    return Insights(
        funnel=[FunnelStep(stage=stage, count=reached[stage]) for stage in FUNNEL],
        responseBySource=[
            SourceRate(
                source=source,
                submitted=submitted,
                responded=responded,
                rate=round(responded / submitted, 3) if submitted else None,
            )
            for source, (submitted, responded) in sorted(by_source.items())
        ],
        medianDays={
            stage: round(median(spans), 1) if spans else None for stage, spans in days.items()
        },
        quiet=sorted(quiet, key=lambda row: row.daysQuiet, reverse=True),
        quietAfterDays=quiet_after,
    )


def _timeline(row: dict[str, Any]) -> list[tuple[str, datetime]]:
    """(stage, when it began), oldest first, from the row's dates and its history."""
    events = [("shortlisted", _utc(row.get("shortlistedAt")))]
    if row.get("stagedAt"):
        events.append(("staged", _utc(row["stagedAt"])))
    history = row.get("history", [])
    # A row submitted before history existed has its submit date and nothing else.
    if row.get("submittedAt") and not any(entry["status"] == "applied" for entry in history):
        events.append(("applied", _utc(row["submittedAt"])))
    events.extend(
        (_STAGE_OF.get(entry["status"], entry["status"]), _utc(entry["at"])) for entry in history
    )
    return sorted(events, key=lambda event: event[1])


def _utc(moment: datetime | None) -> datetime:
    """Mongo hands back naive UTC datetimes; sorting them beside aware ones needs one
    convention. A missing date sorts last."""
    if moment is None:
        return datetime.min.replace(tzinfo=UTC)
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment
