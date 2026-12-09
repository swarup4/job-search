"""Start a labelled set: chosen postings and your profile, with every label empty. (P10-02)

    cd ai
    JOBPILOT_PAT=jp_pat_… uv run python -m eval.export --jobs <id>,<id>,… \\
        --out eval/data/set.json

Each posting is written as the pipeline reads it, with no requirements, null details
and empty verdicts for the profile, so a person fills them in from the text. Nothing
from the model is copied in: that would measure the model against itself. The profile
loses its name, email, phone, links and picture. An existing file is never overwritten,
since it may already hold labels.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import Any

from eval.dataset import LabelledPosting, LabelledProfile, LabelledSet, LabelledVerdicts
from mcp_servers import jobpilot_api as client
from mcp_servers.jobpilot_api.server import TOKEN_PREFIX

# Server bookkeeping, not part of what a profile says.
_BOOKKEEPING = {"id", "userId", "createdAt", "updatedAt"}


def _without_bookkeeping(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: _without_bookkeeping(item)
            for key, item in value.items()
            if key not in _BOOKKEEPING
        }
    if isinstance(value, list):
        return [_without_bookkeeping(item) for item in value]
    return value


def anonymise(profile: dict[str, Any], name: str) -> dict[str, Any]:
    kept = {
        key: value
        for key, value in profile.items()
        if key not in {"email", "profilePicture", "name"}
    }
    if kept.get("profile"):
        kept["profile"] = {
            key: value for key, value in kept["profile"].items() if key not in {"phone", "links"}
        }
    return {"name": name, **_without_bookkeeping(kept)}


async def build(job_ids: list[str], profile_id: str, token: str) -> LabelledSet:
    client.set_token(token)
    postings: list[LabelledPosting] = []
    unreadable: list[str] = []
    for job_id in job_ids:
        job = await client.get_job(job_id)
        description = await client.get_description_for_job(job_id)
        text = (description or {}).get("jdText", "").strip()
        if not text:
            unreadable.append(job_id)
            continue
        postings.append(
            LabelledPosting(
                id=job_id,
                title=job["title"],
                company=job["company"],
                location=job["location"],
                jdText=text,
                requirements=[],
                verdicts={profile_id: LabelledVerdicts()},
            )
        )
    if unreadable:
        raise ValueError(f"no job description is stored for: {', '.join(unreadable)}")

    profile = anonymise(await client.get_profile(), "Candidate")
    return LabelledSet(
        postings=postings, profiles=[LabelledProfile(id=profile_id, profile=profile)]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--jobs", required=True, help="job ids, comma-separated")
    parser.add_argument("--profile-id", default="me", help="the profile's id in the set")
    parser.add_argument("--out", type=Path, required=True, help="the new labelled-set file")
    args = parser.parse_args(argv)

    token = os.environ.get("JOBPILOT_PAT", "").strip()
    if not token.startswith(TOKEN_PREFIX):
        sys.exit("JOBPILOT_PAT is missing or not a personal access token (Settings → API tokens).")
    job_ids = list(dict.fromkeys(item.strip() for item in args.jobs.split(",") if item.strip()))
    if not job_ids:
        sys.exit("--jobs names no job")
    if args.out.exists():
        sys.exit(f"{args.out} exists and may hold labels; choose another file")

    try:
        labelled = asyncio.run(build(job_ids, args.profile_id, token))
    except (ValueError, client.JobPilotApiError) as error:
        sys.exit(str(error))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(labelled.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(f"{len(labelled.postings)} postings and 1 profile written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
