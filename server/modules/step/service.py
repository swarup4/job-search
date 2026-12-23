import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from beanie import PydanticObjectId
from pymongo import ReturnDocument
from pymongo.asynchronous.collection import AsyncCollection

from config.config import CONFIG
from config.errors import Conflict, DomainError
from modules.step.models import Step, StepChange, StepState

STALE_AFTER = timedelta(minutes=CONFIG["step"]["stale_after_minutes"])

# shortcut: wakes streams in this process only; needs Redis pub/sub once `server` runs several.
_watchers: set[asyncio.Event] = set()


@contextmanager
def watch_steps() -> Iterator[asyncio.Event]:
    """An event set each time any step starts or finishes. Clear it before reading."""
    changed = asyncio.Event()
    _watchers.add(changed)
    try:
        yield changed
    finally:
        _watchers.discard(changed)


class StepConflict(Conflict):
    def __init__(self, path: str, state: str) -> None:
        super().__init__(f"{path} is {state}; that change is not allowed")


async def change_step(
    collection: AsyncCollection[dict[str, Any]],
    owner: dict[str, Any],
    path: str,
    change: StepChange,
    user_id: PydanticObjectId,
    not_found: DomainError,
    also_set: dict[str, Any] | None = None,
) -> Step:
    """Applies one start or finish to the step at `path` on the document `owner` names.
    The allowed states are part of the update's filter, so a late or repeated message
    matches nothing and changes nothing, even when two arrive at once."""
    now = datetime.now(UTC)
    if change.state == StepState.RUNNING:
        allowed: dict[str, Any] = {
            "$or": [
                {f"{path}.state": {"$exists": False}},
                {f"{path}.state": {"$ne": StepState.RUNNING.value}},
                {f"{path}.startedAt": {"$lt": now - STALE_AFTER}},
            ]
        }
        update: dict[str, Any] = {
            "$set": {
                f"{path}.state": StepState.RUNNING.value,
                f"{path}.startedAt": now,
                f"{path}.finishedAt": None,
                f"{path}.error": None,
                f"{path}.note": None,
                f"{path}.runId": change.runId,
                f"{path}.startedBy": user_id,
            },
            "$inc": {f"{path}.attempts": 1},
        }
    else:
        allowed = {f"{path}.state": StepState.RUNNING.value}
        update = {
            "$set": {
                f"{path}.state": change.state,
                f"{path}.finishedAt": now,
                f"{path}.error": change.error,
                f"{path}.note": change.note,
                **(also_set or {}),
            }
        }

    document = await collection.find_one_and_update(
        {**owner, **allowed}, update, return_document=ReturnDocument.AFTER
    )
    if document is None:
        current = await collection.find_one(owner, {path: 1})
        if current is None:
            raise not_found
        raise StepConflict(path, _at(current, path).get("state", StepState.WAITING.value))
    for changed in _watchers:
        changed.set()
    return Step(**_at(document, path))


def _at(document: dict[str, Any], path: str) -> dict[str, Any]:
    for key in path.split("."):
        document = document.get(key) or {}
    return document


def as_reported(step: Step, now: datetime) -> Step:
    """What a reader shows: a step running past `STALE_AFTER` is failed, since nothing
    will ever finish it."""
    if step.state != StepState.RUNNING or step.startedAt is None:
        return step
    started = step.startedAt
    if now - started < STALE_AFTER:
        return step
    return step.model_copy(
        update={
            "state": StepState.FAILED,
            "finishedAt": started + STALE_AFTER,
            "error": "no word from the AI tier",
        }
    )
