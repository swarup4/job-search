"""A backup restores every document exactly, and a dry run writes nothing."""

from __future__ import annotations

import zipfile
from pathlib import Path

from httpx import AsyncClient

from backup import backup, restore
from modules.job import Job
from tests.test_search import add_job


async def test_a_backup_restores_every_document(signed_in: AsyncClient, tmp_path: Path) -> None:
    await add_job(signed_in, "r1", "Engineer")
    await add_job(signed_in, "r2", "Analyst")
    db = Job.get_pymongo_collection().database
    before = {
        name: await db[name].find().sort("_id").to_list()
        for name in await db.list_collection_names()
    }

    target = tmp_path / "backup.zip"
    counts = await backup(db, target)
    assert counts["jobs"] == 2
    assert counts["accounts"] == 1
    assert {f"{name}.bson" for name in counts} == set(zipfile.ZipFile(target).namelist())

    await db["jobs"].delete_many({})
    await add_job(signed_in, "r3", "Stray")

    assert await restore(db, target, apply=False) == counts
    assert await db["jobs"].count_documents({}) == 1

    assert await restore(db, target, apply=True) == counts
    for name, documents in before.items():
        assert await db[name].find().sort("_id").to_list() == documents, name
