"""Store `templates/resume.tex` as the one live resume template.

    python import_templates.py

Safe to re-run: it updates the stored copy after you edit the file. Every other live
template is archived, not deleted, because resumes already built from one still name it.
"""

import asyncio
from datetime import UTC, datetime
from pathlib import Path

from config.database import connect, disconnect
from modules.template.models import Template
from modules.template.service import infer_style, validate_source

SOURCE = Path(__file__).resolve().parent.parent / "templates" / "resume.tex"
# Also the download's file name: Resume.tex, Resume.pdf.
NAME = "Resume"


async def store() -> int:
    """Returns how many other templates it archived."""
    source = SOURCE.read_text()
    template = await Template.find_one(Template.name == NAME) or Template(name=NAME, tex=source)
    template.tex = source
    template.tokens = validate_source(source)
    template.style = infer_style(source)
    template.status = True
    template.updatedAt = datetime.now(UTC)
    await template.save()

    others = await Template.find({"status": True, "_id": {"$ne": template.id}}).to_list()
    for other in others:
        other.status = False
        await other.save()
    return len(others)


async def main() -> None:
    await connect()
    archived = await store()
    print(f"stored '{NAME}', archived {archived} other template(s)")
    await disconnect()


if __name__ == "__main__":
    asyncio.run(main())
