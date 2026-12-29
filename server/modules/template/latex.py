"""Profile data to LaTeX fragments. Pure functions — no I/O, no database, no file paths.

Each builder emits the block that replaces one `{{TOKEN}}`, in the commands
`templates/resume.tex` defines.
"""

import re
from collections.abc import Iterable

from modules.profile import (
    CertificationRead,
    EducationRead,
    ExperienceRead,
    Link,
    ProfileRead,
    SkillRead,
)

_SPECIALS = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    # Typography the profile stores as real characters, so no LaTeX leaks into the DB.
    "\u2014": "---",
    "\u2013": "--",
    "\u2019": "'",
    "\u201c": "``",
    "\u201d": "''",
}
_SPECIAL_RE = re.compile("|".join(re.escape(char) for char in _SPECIALS))

_LINK_ICONS = {
    "linkedin": r"\faLinkedin",
    "github": r"\faGithub",
    "gitlab": r"\faGitlab",
    "portfolio": r"\faGlobe",
    "website": r"\faGlobe",
    "twitter": r"\faTwitter",
    "x": r"\faTwitter",
}


def tex(value: str) -> str:
    """Escape one profile value. A single pass, so an escape's own backslash is
    never re-escaped."""
    return _SPECIAL_RE.sub(lambda match: _SPECIALS[match.group()], value)


# An apostrophe is left as typed: "'" may have been one all along.
_CHARS = {escaped: char for char, escaped in _SPECIALS.items() if escaped != "'"}
_CHAR_RE = re.compile("|".join(re.escape(e) for e in sorted(_CHARS, key=len, reverse=True)))


def untex(value: str) -> str:
    """`tex` undone: a line of the resume, as the profile would hold it."""
    return _CHAR_RE.sub(lambda match: _CHARS[match.group()], value)


_HREF_SPECIALS = {"%": r"\%", "#": r"\#", "\\": r"\%5C", "{": r"\%7B", "}": r"\%7D", " ": r"\%20"}
_HREF_RE = re.compile("|".join(re.escape(char) for char in _HREF_SPECIALS))


def _href(url: str, shown: str) -> str:
    target = url if url.startswith(("http://", "https://", "mailto:")) else f"https://{url}"
    # hyperref reads \# and \% back as # and %, but a bare % comments out the rest of the
    # line once \href sits inside another macro. Braces, backslashes and spaces can't be
    # escaped there at all, so they are percent-encoded, which a browser reads the same.
    target = _HREF_RE.sub(lambda match: _HREF_SPECIALS[match.group()], target)
    return rf"\href{{{target}}}{{{tex(shown)}}}"


def _icon_for(link: Link) -> str:
    return _LINK_ICONS.get(link.label.strip().lower(), r"\faLink")


def _date_range(start: str | None, end: str | None, current: bool = False) -> str:
    finish = "Present" if current else (end or "")
    if start and finish:
        return f"{tex(start)} -- {tex(finish)}"
    return tex(start or finish or "")


def contact_block(personal: ProfileRead, email: str) -> str:
    """The contact line. `email` is passed in because it belongs to the account, not the profile."""
    entries: list[tuple[str, str]] = []
    if personal.phone:
        entries.append((r"\faPhone", tex(personal.phone)))
    entries.append((r"\faEnvelope", _href(f"mailto:{email}", email)))
    if personal.location:
        entries.append((r"\faMapMarker*", tex(personal.location)))
    entries.extend(
        (_icon_for(link), _href(link.value, re.sub(r"^https?://(www\.)?", "", link.value)))
        for link in personal.links
    )

    joiner = "\\enspace\n  "
    return joiner.join(rf"\contactitem{{{icon}}}{{{value}}}" for icon, value in entries)


def skills_rows(groups: Iterable[SkillRead]) -> str:
    """One \\skillrow per group: its name, then its items. An empty group is left out."""
    return "\n".join(
        rf"\skillrow{{{tex(group.name)}}}{{{', '.join(tex(item.strip()) for item in group.items)}}}"
        for group in groups
        if group.items
    )


def _items(bullets: Iterable[str]) -> str:
    return "\n".join(rf"  \item {tex(bullet)}" for bullet in bullets)


def _role(role: ExperienceRead) -> str:
    header = (
        rf"\jobtitle{{{tex(role.title)}}}{{{tex(role.company)}}}"
        rf"{{{_date_range(role.start, role.end, role.current)}}}"
        rf"{{{tex(role.location or '')}}}"
    )
    parts = [header]
    if role.bullets:
        parts.append("\\begin{itemize}\n" + _items(role.bullets) + "\n\\end{itemize}")
    for project in role.projects:
        parts.append(rf"\projectlabel{{{tex(project.name)}}}")
        parts.append("\\begin{itemize}\n" + _items(project.bullets) + "\n\\end{itemize}")
    return "\n".join(parts)


def experience_block(roles: Iterable[ExperienceRead]) -> str:
    return "\n\n".join(_role(role) for role in roles)


def education_block(entries: Iterable[EducationRead]) -> str:
    rows: list[str] = []
    for entry in entries:
        where = ", ".join(part for part in (entry.institution, entry.location) if part)
        rows.append(
            rf"\educrow{{{tex(entry.degree)}}}{{{tex(where)}}}"
            rf"{{{_date_range(entry.start, entry.end)}}}"
        )
    return "\n".join(rows)


def certifications_block(entries: Iterable[CertificationRead]) -> str:
    return "\n".join(
        rf"\certrow{{{tex(entry.name)}}}{{{tex(entry.issuer)}}}{{{tex(entry.year or '')}}}"
        for entry in entries
    )
