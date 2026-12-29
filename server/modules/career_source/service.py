from datetime import UTC, datetime, timedelta

from beanie import PydanticObjectId

from config.errors import Conflict, Invalid, NotFound
from modules.career_source.models import (
    CareerSource,
    CareerSourceCreate,
    CareerSourceCreated,
    CareerSourceUpdate,
    DirectoryAdded,
    DiscoverySummary,
    Mode,
    Platform,
    RunResult,
    source_problem,
)

# One agent search scrapes a company up to four times. Results closer together than this
# are one try, so a short outage does not look like several failed runs.
SAME_TRY = timedelta(hours=1)
# A directory company is not worth asking again after this many broken runs in a row.
GIVE_UP_AFTER = 3
# `$ne: True` so a company stored before the field existed counts as listed.
LISTED: dict[str, object] = {"directory": {"$ne": True}}


class CareerSourceNotFound(NotFound):
    def __init__(self, source_id: PydanticObjectId) -> None:
        super().__init__(f"career source {source_id} not found")


class CareerSourceExists(Conflict):
    def __init__(self, name: str) -> None:
        super().__init__(f"career source {name!r} already exists")


async def create_source(payload: CareerSourceCreate) -> CareerSourceCreated:
    existing = await CareerSource.find_one(CareerSource.name == payload.name)
    if existing is not None:
        if not existing.directory:
            raise CareerSourceExists(payload.name)
        # Open search found it first; now it joins the list, as described here.
        await existing.set({**payload.model_dump(), "directory": False, "failedRuns": 0})
        return CareerSourceCreated(id=existing.id)

    source = CareerSource(**payload.model_dump())
    await source.insert()
    return CareerSourceCreated(id=source.id)


async def get_source(source_id: PydanticObjectId) -> CareerSource:
    source = await CareerSource.find_one(CareerSource.id == source_id)
    if source is None:
        raise CareerSourceNotFound(source_id)
    return source


async def list_sources(
    enabled: bool | None = None, platform: Platform | None = None
) -> list[CareerSource]:
    query = dict(LISTED)
    if enabled is not None:
        query["enabled"] = enabled
    if platform is not None:
        query["platform"] = platform
    return await CareerSource.find(query).sort(+CareerSource.name).to_list()


async def find_by_name(name: str) -> CareerSource:
    source = await CareerSource.find_one(CareerSource.name == name)
    if source is None:
        raise NotFound(f"no company named {name!r}")
    return source


async def list_directory(limit: int) -> list[CareerSource]:
    """The directory companies to search next: longest unsearched first, so runs that each
    take a few get round to all of them."""
    return (
        await CareerSource.find(
            {"directory": True, "enabled": True, "failedRuns": {"$lt": GIVE_UP_AFTER}}
        )
        .sort(+CareerSource.lastRunAt, +CareerSource.name)
        .limit(limit)
        .to_list()
    )


async def add_to_directory(companies: list[CareerSourceCreate]) -> DirectoryAdded:
    """A company already known is left exactly as it is, so one that was hidden stays hidden."""
    known = await CareerSource.find_all().to_list()
    names = {source.name.casefold() for source in known}
    boards = {_board(source.platform, source.config) for source in known}
    fresh: list[CareerSource] = []
    for company in companies:
        board = _board(company.platform, company.config)
        if company.name.casefold() in names or board in boards:
            continue
        names.add(company.name.casefold())
        boards.add(board)
        fresh.append(CareerSource(**company.model_dump(), directory=True))
    if fresh:
        await CareerSource.insert_many(fresh)
    return DirectoryAdded(added=len(fresh))


def _board(platform: Platform | None, config: dict[str, str]) -> tuple[str, ...]:
    """Whose board it is. A Workday tenant is one company, however many sites it has."""
    if platform is Platform.WORKDAY:
        # A Capture-only company may have a platform and no settings.
        return (platform, config.get("tenant", "").casefold())
    return (platform or "", *(value.casefold() for _, value in sorted(config.items())))


async def update_source(source_id: PydanticObjectId, payload: CareerSourceUpdate) -> CareerSource:
    source = await get_source(source_id)
    changes = payload.model_dump(exclude_none=True)
    if not changes:
        return source

    for field, value in changes.items():
        setattr(source, field, value)
    problem = source_problem(source.mode, source.platform, source.config, source.careersUrl)
    if problem:
        raise Invalid(problem)
    if source.mode is Mode.CAPTURE_ONLY:
        if payload.enabled:
            raise Invalid(f"{source.name} is Capture only, so it cannot be switched on")
        source.enabled = False
    source.updatedAt = datetime.now(UTC)
    await source.save()
    return source


async def record_result(source_id: PydanticObjectId, result: RunResult) -> CareerSource:
    source = await get_source(source_id)
    now = datetime.now(UTC)
    if not result.broken:
        source.failedRuns = 0
    elif not source.failedRuns or source.lastRunAt is None or now - source.lastRunAt >= SAME_TRY:
        source.failedRuns += 1
    source.lastRunAt = now
    source.lastResult = result
    await source.save()
    return source


async def last_run_summary() -> DiscoverySummary:
    sources = await CareerSource.find({**LISTED, "lastResult": {"$ne": None}}).to_list()
    results = [source.lastResult for source in sources if source.lastResult is not None]
    return DiscoverySummary(
        lastRunAt=max((s.lastRunAt for s in sources if s.lastRunAt), default=None),
        companies=len(results),
        ok=sum(1 for r in results if not r.blocked and not r.error and not r.failed),
        failed=sum(1 for r in results if not r.blocked and (r.error or r.failed)),
        blocked=sum(1 for r in results if r.blocked),
        newJobs=sum(r.new for r in results),
    )
