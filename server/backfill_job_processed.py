"""Mark jobs read before `processed` existed as processed, so Process skips them.

    python backfill_job_processed.py            # dry run: report only
    python backfill_job_processed.py --apply    # write

A job counts as read when it has a `techStack`, even an empty one: that is the field
the brief writes. Jobs already marked are left alone, so a re-run changes nothing.
"""

import argparse
import asyncio
import os

from pymongo import AsyncMongoClient

import config  # noqa: F401 — loads server/.env

PENDING = {"techStack": {"$ne": None}, "processed": {"$ne": True}}


async def main(apply: bool) -> None:
    client = AsyncMongoClient(os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017"))
    db = client[os.environ.get("MONGODB_DB_NAME", "jobpilot")]
    print(f"[{'APPLY' if apply else 'DRY RUN'}] database {db.name}")

    pending = await db.jobs.count_documents(PENDING)
    unread = await db.jobs.count_documents({"techStack": None, "processed": {"$ne": True}})
    print(f"{pending} jobs read before `processed` existed; {unread} not read at all")

    if apply and pending:
        result = await db.jobs.update_many(PENDING, {"$set": {"processed": True}})
        print(f"updated {result.modified_count}")
    await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write the changes")
    asyncio.run(main(parser.parse_args().apply))
