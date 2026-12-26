"""Template storage, validation and rendering — and this module's queries.

The `.tex` lives in the row; `import_templates.py` stores it there.
"""

import re
from datetime import UTC, datetime

from beanie import PydanticObjectId

from config.errors import Conflict, Invalid, NotFound
from modules.profile import UserProfile
from modules.template.latex import (
    certifications_block,
    contact_block,
    education_block,
    experience_block,
    skills_rows,
)
from modules.template.latex import (
    tex as escape,
)
from modules.template.loops import BlockError, has_blocks, render_blocks
from modules.template.loops import validate as validate_blocks
from modules.template.models import Template, TemplateUpdate

SUPPORTED_TOKENS = frozenset(
    {
        "FULL_NAME",
        "HEADLINE",
        "CONTACT",
        "SUMMARY",
        "SKILLS",
        "EXPERIENCE",
        "EDUCATION",
        "CERTIFICATIONS",
    }
)

# Uppercase-only, so it cannot collide with the LaTeX braces the builders emit.
_TOKEN_RE = re.compile(r"\{\{[A-Z_]+\}\}")
# Anything of ours still standing after a render: a token, a block, or a field. Spelled
# out rather than a loose `{{...}}`, so a rendered value that lands between LaTeX groups
# is not mistaken for one.
_LEFTOVER_RE = re.compile(r"\{\{(?:[A-Z_]+|[#/?]\.?[A-Za-z_]+|\.[A-Za-z_]*)\}\}")


class TemplateNotFound(NotFound):
    def __init__(self, template_id: PydanticObjectId | str) -> None:
        super().__init__(f"no resume template {template_id}")


class TemplateRejected(Invalid):
    """Not a template this renderer can fill."""


class TemplateExists(Conflict):
    def __init__(self, name: str) -> None:
        super().__init__(f"a template named '{name}' already exists")


def tex_filename(name: str) -> str:
    """A download name, not an identifier — the id is what addresses a template."""
    safe = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") or "resume"
    return f"{safe}.tex"


def validate_source(source: str) -> list[str]:
    """A template with neither tokens nor loop blocks renders as a fixed document —
    almost certainly a finished resume stored by mistake rather than a template."""
    try:
        validate_blocks(source)
    except BlockError as exc:
        raise TemplateRejected(str(exc)) from exc

    found = sorted({token[2:-2] for token in _TOKEN_RE.findall(source)})
    if not found and not has_blocks(source):
        raise TemplateRejected(
            "no {{TOKEN}} placeholders found — supported: " + ", ".join(sorted(SUPPORTED_TOKENS))
        )
    unknown = sorted(set(found) - SUPPORTED_TOKENS)
    if unknown:
        raise TemplateRejected(
            "unknown placeholders "
            + ", ".join("{{" + token + "}}" for token in unknown)
            + " — supported: "
            + ", ".join(sorted(SUPPORTED_TOKENS))
        )
    return found


async def get_template(template_id: PydanticObjectId) -> Template:
    template = await Template.get(template_id)
    if template is None:
        raise TemplateNotFound(template_id)
    return template


async def list_templates(status: bool | None = None) -> list[Template]:
    query = {"status": status} if status is not None else {}
    return await Template.find(query).sort("+name").to_list()


async def update_template(template_id: PydanticObjectId, payload: TemplateUpdate) -> Template:
    template = await get_template(template_id)
    changes = payload.model_dump(exclude_none=True)
    if not changes:
        return template

    name = changes.get("name")
    if (
        name is not None
        and name != template.name
        and await Template.find_one(Template.name == name) is not None
    ):
        raise TemplateExists(name)

    for field, value in changes.items():
        setattr(template, field, value)
    template.updatedAt = datetime.now(UTC)
    await template.save()
    return template


def render(template: Template, resume: UserProfile) -> str:
    personal = resume.profile
    # Loop blocks first: they emit the commands, which the tokens below never touch.
    source = render_blocks(template.tex, resume)
    blocks = {
        "{{FULL_NAME}}": escape(resume.name),
        "{{HEADLINE}}": escape(personal.headline or ""),
        "{{CONTACT}}": contact_block(personal, resume.email),
        "{{SUMMARY}}": escape(personal.summary or ""),
        "{{SKILLS}}": skills_rows(resume.skill),
        "{{EXPERIENCE}}": experience_block(resume.work),
        "{{EDUCATION}}": education_block(resume.education),
        "{{CERTIFICATIONS}}": certifications_block(resume.certification),
    }

    for token, value in blocks.items():
        source = source.replace(token, value)

    leftover = sorted(set(_LEFTOVER_RE.findall(source)))
    if leftover:
        raise TemplateRejected(
            f"{template.name} has placeholders nothing fills: {', '.join(leftover)}"
        )
    return source
