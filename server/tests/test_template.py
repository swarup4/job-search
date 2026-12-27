"""Resume templates: a .tex with {{TOKEN}} placeholders, stored by `import_templates.py`,
listed, and rendered against the caller's own profile."""

from __future__ import annotations

import pytest
from beanie import PydanticObjectId
from httpx import AsyncClient

import import_templates
from modules.template import Template
from modules.template import service as template_service
from tests.test_multi_account import sign_up

SOURCE = (
    "\\documentclass{article}\n\\begin{document}\n"
    "{{FULL_NAME}} -- {{HEADLINE}}\n\n{{SUMMARY}}\n\\end{document}\n"
)


async def add_template(name: str = "Ocean Blue", status: bool = True) -> dict[str, str]:
    tokens = template_service.validate_source(SOURCE)
    template = Template(name=name, tex=SOURCE, tokens=tokens, status=status)
    await template.insert()
    return {"id": str(template.id)}


async def with_profile(client: AsyncClient, headline: str = "R&D Lead") -> None:
    response = await client.post(
        "/profile/createProfile", json={"headline": headline, "summary": "Builds agents."}
    )
    assert response.status_code == 201, response.text


# --- validation --------------------------------------------------------------


def test_the_tokens_are_read_off_the_source() -> None:
    assert template_service.validate_source(SOURCE) == ["FULL_NAME", "HEADLINE", "SUMMARY"]


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("\\documentclass{article}\\begin{document}Hi\\end{document}", id="no-tokens"),
        pytest.param("{{FULL_NAME}} {{FAVOURITE_COLOUR}}", id="unknown-token"),
    ],
)
def test_a_source_it_cannot_fill_is_refused(source: str) -> None:
    with pytest.raises(template_service.TemplateRejected):
        template_service.validate_source(source)


# --- list --------------------------------------------------------------------


async def test_the_list_is_sorted_by_name_and_filters_on_status(signed_in: AsyncClient) -> None:
    zulu = await add_template("Zulu", status=False)
    alpha = await add_template("Alpha")

    everything = (await signed_in.get("/template")).json()
    assert [row["name"] for row in everything] == ["Alpha", "Zulu"]
    assert "tex" not in everything[0]

    live = (await signed_in.get("/template", params={"status": "true"})).json()
    assert [row["id"] for row in live] == [alpha["id"]]
    archived = (await signed_in.get("/template", params={"status": "false"})).json()
    assert [row["id"] for row in archived] == [zulu["id"]]


async def test_the_list_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get("/template")).status_code == 401


# --- render ------------------------------------------------------------------


async def test_render_fills_the_callers_profile_in(signed_in: AsyncClient) -> None:
    created = await add_template()
    await with_profile(signed_in)

    response = await signed_in.get(f"/template/render/{created['id']}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["filename"] == "Ocean_Blue.tex"
    assert "Test User -- R\\&D Lead" in body["tex"]
    assert "Builds agents." in body["tex"]
    assert "{{" not in body["tex"]


async def test_render_uses_only_the_callers_own_profile(client: AsyncClient) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")
    client.headers.update(one)
    created = await add_template()
    await with_profile(client, headline="First Headline")
    del client.headers["Authorization"]

    # Templates are shared; profiles are not. Two has none yet, so there is nothing to fill.
    assert (await client.get(f"/template/render/{created['id']}", headers=two)).status_code == 404

    await client.post("/profile/createProfile", json={"headline": "Second"}, headers=two)
    theirs = (await client.get(f"/template/render/{created['id']}", headers=two)).json()["tex"]
    assert "Two -- Second" in theirs and "First Headline" not in theirs


async def test_render_without_a_profile_is_a_404(signed_in: AsyncClient) -> None:
    created = await add_template()
    assert (await signed_in.get(f"/template/render/{created['id']}")).status_code == 404


async def test_render_of_an_unknown_template_is_a_404(signed_in: AsyncClient) -> None:
    await with_profile(signed_in)
    assert (await signed_in.get(f"/template/render/{PydanticObjectId()}")).status_code == 404
    assert (await signed_in.get("/template/render/not-an-id")).status_code == 422


async def test_render_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get(f"/template/render/{PydanticObjectId()}")).status_code == 401


def test_a_link_cannot_break_out_of_href() -> None:
    from modules.template.latex import _href

    assert _href("example.com/a b#top?q=100%{x}\\", "site") == (
        r"\href{https://example.com/a\%20b\#top?q=100\%\%7Bx\%7D\%5C}{site}"
    )


# --- the one template ----------------------------------------------------------


async def test_the_import_leaves_one_live_template_and_renders(signed_in: AsyncClient) -> None:
    old = await add_template("Old design")
    await signed_in.post(
        "/profile/createProfile",
        json={
            "headline": "Lead",
            "summary": "Builds agents.",
            "links": [{"label": "GitHub", "value": "https://github.com/test"}],
        },
    )

    assert await import_templates.store() == 1
    assert await import_templates.store() == 0  # Re-running updates it, never adds a second.

    [live] = (await signed_in.get("/template", params={"status": "true"})).json()
    assert live["name"] == "Resume"
    archived = (await signed_in.get("/template", params={"status": "false"})).json()
    assert [row["id"] for row in archived] == [old["id"]]

    rendered = (await signed_in.get(f"/template/render/{live['id']}")).json()["tex"]
    assert "\\MakeUppercase{Test User}" in rendered
    # The address in full, shown without its scheme.
    assert "\\href{https://github.com/test}{github.com/test}" in rendered


async def test_each_skill_group_is_a_row_with_its_name_and_items(signed_in: AsyncClient) -> None:
    await with_profile(signed_in)
    for name, items in (("R&D", ["C#", "Nest.js ", "Go"]), ("Empty", [])):
        await signed_in.post("/profile/addSkill", json={"name": name, "items": items})
    await import_templates.store()
    [live] = (await signed_in.get("/template", params={"status": "true"})).json()

    rendered = (await signed_in.get(f"/template/render/{live['id']}")).json()["tex"]

    assert r"\skillrow{R\&D}{C\#, Nest.js, Go}" in rendered
    assert r"\skillrow{Empty}" not in rendered
