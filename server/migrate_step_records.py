"""One-shot backfill of step records from the data already stored.

    python migrate_step_records.py            # dry run: report only
    python migrate_step_records.py --apply    # write

A job with a tech stack has Process done, a scored match has Match done, an
application with a resume has Resume tailor done and one with interview prep has
Interview prep done. Start and finish times stay empty: nothing recorded them.

Safe to run twice, and beside a live AI tier: only a step with no record, or one
still waiting, is written, so a step that has started since is never overwritten.
"""

import argparse
import asyncio
import os
from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

import config  # noqa: F401 — loads server/.env
from modules.step import Step, StepState

# collection -> [(step path, what shows the step already ran)]
BACKFILLS: dict[str, list[tuple[str, dict[str, Any]]]] = {
    "jobs": [("steps.process", {"techStack": {"$ne": None}})],
    "matches": [("steps.match", {"score": {"$ne": None}})],
    "applications": [
        ("steps.tailor", {"resumeId": {"$ne": None}}),
        ("steps.interviewPrep", {"interviewPrep": {"$ne": None}}),
    ],
}


async def migrate(db: AsyncDatabase[dict[str, Any]], apply: bool) -> dict[str, int]:
    """How many documents each step was (or would be) written on, keyed `collection.path`."""
    done = Step(state=StepState.DONE).model_dump(mode="python")
    counts: dict[str, int] = {}
    for name, steps in BACKFILLS.items():
        for path, ran in steps:
            never_started = [{path: {"$exists": False}}, {f"{path}.state": StepState.WAITING}]
            query = {**ran, "$or": never_started}
            if apply:
                result = await db[name].update_many(query, {"$set": {path: done}})
                counts[f"{name}.{path}"] = result.modified_count
            else:
                counts[f"{name}.{path}"] = await db[name].count_documents(query)
    return counts


async def main(apply: bool) -> None:
    client: AsyncMongoClient[dict[str, Any]] = AsyncMongoClient(
        os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017")
    )
    db = client[os.environ.get("MONGODB_DB_NAME", "jobpilot")]
    print(f"[{'APPLY' if apply else 'DRY RUN'}] database {db.name}")
    for key, count in (await migrate(db, apply)).items():
        print(f"  {key}: {count} {'written' if apply else 'to write'}")
    await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write the changes")
    asyncio.run(main(parser.parse_args().apply))
