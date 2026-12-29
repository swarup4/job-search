"""A tailored `.tex` read back as profile entries: the ones it words differently.

Read from the finished file, not from what the agent says it changed, so the stored data
and the resume cannot disagree, whether a bullet was reworded or cut.
"""

import re
from collections.abc import Iterable

from modules.profile import ExperienceRead, SkillRead
from modules.template import tex, untex

_ITEM = re.compile(r"\s*\\item\s+(.*)")
_LABEL = re.compile(r"\\projectlabel\{(.*)\}\s*$")
# A comma inside brackets belongs to the item: "AWS (S3, EC2)".
_COMMA = re.compile(r",\s*(?![^()]*\))")


def changed_work(source: str, work: Iterable[ExperienceRead]) -> list[ExperienceRead]:
    blocks = _job_blocks(source)
    changed: list[ExperienceRead] = []
    for role in work:
        header = rf"\jobtitle{{{tex(role.title)}}}{{{tex(role.company)}}}"
        block = next((block for block in blocks if block[0].startswith(header)), None)
        if block is None:
            continue
        # Two spells in the same job at the same company are two blocks.
        blocks.remove(block)
        shown = _as_shown(role, block[1:])
        if shown != role:
            changed.append(shown)
    return changed


def changed_skills(source: str, groups: Iterable[SkillRead]) -> list[SkillRead]:
    lines = source.splitlines()
    changed: list[SkillRead] = []
    for group in groups:
        start = rf"\skillrow{{{tex(group.name)}}}{{"
        row = next((line.rstrip() for line in lines if line.startswith(start)), None)
        if row is None:
            continue
        shown = row[len(start) :].removesuffix("}")
        own = ", ".join(tex(item.strip()) for item in group.items)
        if shown == own:
            continue
        # The profile's items are kept as they are: one may hold a comma of its own.
        kept = list(group.items) if own and shown.startswith(f"{own}, ") else []
        rest = shown[len(own) + 2 :] if kept else shown
        items = kept + [untex(item.strip()) for item in _COMMA.split(rest) if item.strip()]
        changed.append(group.model_copy(update={"items": items}))
    return changed


def _job_blocks(source: str) -> list[list[str]]:
    """Each job's lines, its `\\jobtitle` first, up to the next job or section."""
    blocks: list[list[str]] = []
    inside = False
    for line in source.splitlines():
        if line.startswith(r"\jobtitle{"):
            blocks.append([])
            inside = True
        elif line.startswith((r"\section", r"\end{document}")):
            inside = False
        if inside:
            blocks[-1].append(line)
    return blocks


def _as_shown(role: ExperienceRead, lines: list[str]) -> ExperienceRead:
    projects = {tex(project.name): project for project in role.projects}
    known = {
        " ".join(tex(bullet).split()): bullet
        for owner in (role, *role.projects)
        for bullet in owner.bullets
    }
    own: list[str] = []
    shown = []
    bullets = own
    for line in lines:
        if label := _LABEL.match(line):
            bullets = []
            shown.append((label[1], bullets))
        elif item := _ITEM.match(line):
            bullets.append(item[1])
        elif bullets and line.strip() and not line.lstrip().startswith("\\"):
            bullets[-1] += f" {line}"

    def plain(found: list[str]) -> list[str]:
        flat = [" ".join(text.split()) for text in found]
        # An untouched bullet comes back exactly as the profile holds it.
        return [known.get(text) or untex(text) for text in flat]

    return role.model_copy(
        update={
            "bullets": plain(own),
            "projects": [
                projects[name].model_copy(update={"bullets": plain(found)})
                for name, found in shown
                if name in projects
            ],
        }
    )
