"""The interview prep pack: likely questions, STAR outlines and honest gap answers.

One model call per job, after the job is scored. The model sees the candidate block
scoring uses, the job's title and company, and which requirements the match found
present and missing. What comes back is checked the way matching checks:

| part      | kept when                                                          |
|-----------|--------------------------------------------------------------------|
| story     | its requirement is one the job states, and its quote is in the     |
|           | profile verbatim                                                   |
| gap       | its requirement is one the match reported missing                  |
| question  | always: a question claims nothing about the candidate              |

A story without a real profile line would be the pack inventing experience, so it is
dropped rather than shown.
"""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from pydantic import BaseModel, Field

from agents.evidence import flatten, profile_corpus, slug, verified_span
from agents.inventory import ensure_inventory, render_candidate
from config.llm import DEFAULT, UNTRUSTED_RULE, as_document, generate
from mcp_servers import jobpilot_api
from mcp_servers.jobpilot_api.client import JobPilotApiError

# Bumped when PREP_SYSTEM or the pack's shape changes; stored with every pack.
PREP_VERSION = 1
# The pack's caps add up to more than generate's default reply.
PREP_REPLY_TOKENS = 3_072


class StoryDraft(BaseModel):
    requirement: str = Field(max_length=80)
    situation: str = Field(max_length=200)
    action: str = Field(max_length=300)
    result: str = Field(max_length=200)
    evidence: str = Field(max_length=300)


class GapDraft(BaseModel):
    requirement: str = Field(max_length=80)
    answer: str = Field(max_length=300)


class PrepDraft(BaseModel):
    questions: list[str] = Field(max_length=6)
    stories: list[StoryDraft] = Field(max_length=5)
    gaps: list[GapDraft] = Field(max_length=4)


PREP_SYSTEM = f"""You prepare a candidate for an interview for one job.

{UNTRUSTED_RULE}

You are given: `candidate` (their skill inventory and a short profile), `job` (title and company), `present` (requirements their profile shows) and `missing` (requirements it does not).

- `questions`: at most 6 questions this interview is likely to ask, each about the job's requirements. One sentence each.
- `stories`: at most 5 STAR outlines, one per `present` requirement, most important first. `requirement` is the requirement's label unchanged. `situation`, `action` and `result` are short and in the candidate's voice. `evidence` is a line copied VERBATIM from `candidate` that the story rests on. Never invent a project, employer, figure or outcome the candidate block does not state.
- `gaps`: at most 4, one per `missing` requirement. `answer` is an honest reply: what the candidate has that is nearest, and how they would close the gap. Never claim the missing skill."""


class NotScored(RuntimeError):
    """No match to prepare from: the job has not been scored, or it was set aside."""


async def build_prep(job_id: str) -> dict[str, Any]:
    """Build the pack for one job and store it on the caller's application."""
    job = await jobpilot_api.get_job(job_id)
    try:
        match = await jobpilot_api.get_match(job_id)
    except JobPilotApiError as error:
        if error.status == 404:
            raise NotScored("analyze this job first: the pack is built from its match") from error
        raise
    if match.get("gate"):
        raise NotScored("this job was set aside before scoring, so there is nothing to prepare")

    profile = await jobpilot_api.get_profile()
    inventory = await ensure_inventory(profile)
    present = [item["label"] for item in match.get("present", [])]
    missing = [item["label"] for item in match.get("missing", [])]

    draft = await generate(
        PrepDraft,
        prep_prompt(render_candidate(inventory.skills, profile), job, present, missing),
        system=PREP_SYSTEM,
        max_tokens=PREP_REPLY_TOKENS,
        endpoint=DEFAULT,
        version=PREP_VERSION,
    )
    pack = verified_pack(draft, profile, present, missing)
    return await jobpilot_api.store_prep(
        job_id, {**pack, "modelName": DEFAULT.provenance, "promptVersion": PREP_VERSION}
    )


def prep_prompt(candidate: str, job: dict[str, Any], present: list[str], missing: list[str]) -> str:
    """The candidate block first, so a model server can reuse it across calls."""
    return "\n\n".join(
        [
            as_document("candidate", candidate),
            as_document("job", f"{job.get('title', '')} at {job.get('company', '')}"),
            as_document("present", "\n".join(present) or "(none)"),
            as_document("missing", "\n".join(missing) or "(none)"),
        ]
    )


def verified_pack(
    draft: PrepDraft, profile: dict[str, Any], present: list[str], missing: list[str]
) -> dict[str, Any]:
    corpus = flatten(profile_corpus(profile))
    stated = {slug(label): label for label in [*present, *missing]}
    gaps_allowed = {slug(label): label for label in missing}

    stories: list[dict[str, str]] = []
    told: set[str] = set()
    for story in draft.stories:
        key = slug(story.requirement)
        evidence = verified_span(story.evidence, corpus)
        if key not in stated or key in told or evidence is None:
            continue
        told.add(key)
        stories.append({**story.model_dump(), "requirement": stated[key], "evidence": evidence})

    gaps: list[dict[str, str]] = []
    answered: set[str] = set()
    for gap in draft.gaps:
        key = slug(gap.requirement)
        if key in gaps_allowed and key not in answered and gap.answer.strip():
            answered.add(key)
            gaps.append({"requirement": gaps_allowed[key], "answer": gap.answer.strip()})

    questions = [question.strip() for question in draft.questions if question.strip()]
    return {"questions": questions, "stories": stories, "gaps": gaps}


if __name__ == "__main__":
    # `python -m agents.interview <token> <job id>` builds and stores one pack.
    jobpilot_api.set_token(sys.argv[1])
    print(asyncio.run(build_prep(sys.argv[2])))
