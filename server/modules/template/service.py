"""Template storage, validation and rendering — and this module's queries.

The `.tex` lives in the row; `import_templates.py` stores it there.
"""

import re

from beanie import PydanticObjectId

from config.errors import Invalid, NotFound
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
from modules.template.models import Template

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


class TemplateNotFound(NotFound):
    def __init__(self, template_id: PydanticObjectId | str) -> None:
        super().__init__(f"no resume template {template_id}")


class TemplateRejected(Invalid):
    """Not a template this renderer can fill."""


def tex_filename(name: str) -> str:
    """A download name, not an identifier — the id is what addresses a template."""
    safe = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") or "resume"
    return f"{safe}.tex"


def validate_source(source: str) -> list[str]:
    """A template with no tokens renders as a fixed document —
    almost certainly a finished resume stored by mistake rather than a template."""
    found = sorted({token[2:-2] for token in _TOKEN_RE.findall(source)})
    if not found:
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


def render(template: Template, resume: UserProfile) -> str:
    personal = resume.profile
    source = template.tex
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

    leftover = sorted(set(_TOKEN_RE.findall(source)))
    if leftover:
        raise TemplateRejected(
            f"{template.name} has placeholders nothing fills: {', '.join(leftover)}"
        )
    return source
