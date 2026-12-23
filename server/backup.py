"""Back up the whole database to one file, or restore it from one.

    python backup.py                              # write backup/<db>-<time>.zip
    python backup.py --restore FILE               # dry run: report what would be replaced
    python backup.py --restore FILE --apply       # replace each collection in the file

One `<collection>.bson` per collection inside the zip, in mongodump's format, so
`mongorestore` reads them too. Restore empties each collection the file holds and
writes its documents back; collections the file does not hold are left alone, and
the indexes stay, so a restore beside a running server keeps every unique rule.
Template previews live on disk, not in the database: `import_templates.py` puts
them back.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import zipfile
from datetime import datetime
from pathlib import Path

from bson import decode_all
from bson.codec_options import CodecOptions
from bson.raw_bson import RawBSONDocument
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

import config  # noqa: F401 — loads server/.env
from config.config import CONFIG

BACKUP_DIR = Path(__file__).resolve().parent.parent / "backup"
RAW = CodecOptions(document_class=RawBSONDocument)
BATCH = CONFIG["backup"]["batch_size"]


async def backup(db: AsyncDatabase, target: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(await db.list_collection_names()):
            if name.startswith("system."):
                continue
            counts[name] = 0
            with archive.open(f"{name}.bson", "w") as entry:
                async for document in db.get_collection(name, codec_options=RAW).find():
                    entry.write(document.raw)
                    counts[name] += 1
    return counts


async def restore(db: AsyncDatabase, source: Path, apply: bool) -> dict[str, int]:
    counts: dict[str, int] = {}
    with zipfile.ZipFile(source) as archive:
        for entry in sorted(archive.namelist()):
            if not entry.endswith(".bson"):
                continue
            name = entry.removesuffix(".bson")
            documents = decode_all(archive.read(entry), RAW)
            counts[name] = len(documents)
            if not apply:
                continue
            collection = db.get_collection(name, codec_options=RAW)
            await collection.delete_many({})
            for start in range(0, len(documents), BATCH):
                await collection.insert_many(documents[start : start + BATCH])
    return counts


async def main(restore_from: Path | None, apply: bool) -> None:
    client = AsyncMongoClient(os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017"))
    db = client[os.environ.get("MONGODB_DB_NAME", "jobpilot")]

    if restore_from is None:
        target = BACKUP_DIR / f"{db.name}-{datetime.now().astimezone():%Y%m%d-%H%M%S}.zip"
        counts = await backup(db, target)
        for name, count in counts.items():
            print(f"  {name:24} {count}")
        print(f"\n{sum(counts.values())} documents in {len(counts)} collections → {target}")
    else:
        counts = await restore(db, restore_from, apply)
        print(f"[{'APPLY' if apply else 'DRY RUN'}] database {db.name} from {restore_from}")
        for name, count in counts.items():
            print(f"  {name:24} {'replaced with' if apply else 'would be replaced with'} {count}")
        if not apply:
            print("\nNothing written. Add --apply to replace these collections.")

    await client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--restore", type=Path, metavar="FILE", help="restore from this backup")
    parser.add_argument("--apply", action="store_true", help="with --restore: write the changes")
    args = parser.parse_args()
    if args.apply and args.restore is None:
        parser.error("--apply only goes with --restore")
    asyncio.run(main(args.restore, args.apply))
