"""Resume templates: uploaded as a .tex with {{TOKEN}} placeholders, listed for the
picker, edited, previewed, and rendered against the caller's own profile."""

from __future__ import annotations

from pathlib import Path

import pytest
from beanie import PydanticObjectId
from httpx import AsyncClient

import import_templates
from modules.template import service as template_service
from tests.test_multi_account import sign_up

SOURCE = (
    "\\documentclass{article}\n\\begin{document}\n"
    "{{FULL_NAME}} -- {{HEADLINE}}\n\n{{SUMMARY}}\n\\end{document}\n"
)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture(autouse=True)
def previews(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Uploaded previews land in a temp folder, not the repo's `templates/previews`."""
    folder = tmp_path / "previews"
    monkeypatch.setattr(template_service, "previews_dir", lambda: folder)
    return folder


async def upload(
    client: AsyncClient,
    source: str | bytes = SOURCE,
    filename: str = "Ocean_Blue.tex",
    name: str | None = None,
    preview: bytes | None = None,
) -> dict:
    files: dict[str, tuple[str, bytes | str, str]] = {
        "tex": (filename, source, "application/x-tex")
    }
    if preview is not None:
        files["preview"] = ("preview.png", preview, "image/png")
    response = await client.post(
        "/template/upload", files=files, data={"name": name} if name else None
    )
    assert response.status_code == 201, response.text
    return response.json()


async def with_profile(client: AsyncClient, headline: str = "R&D Lead") -> None:
    response = await client.post(
        "/profile/createProfile", json={"headline": headline, "summary": "Builds agents."}
    )
    assert response.status_code == 201, response.text


# --- upload ------------------------------------------------------------------


async def test_upload_names_the_template_from_its_file(signed_in: AsyncClient) -> None:
    created = await upload(signed_in)

    assert created["name"] == "Ocean Blue"
    assert created["tokens"] == ["FULL_NAME", "HEADLINE", "SUMMARY"]
    assert created["hasPreview"] is False
    assert created["status"] is True
    # No \newcommand{\contactitem} in the source, so the contact line is plain.
    assert created["style"]["contact"] == "plain"


async def test_upload_takes_an_explicit_name(signed_in: AsyncClient) -> None:
    created = await upload(signed_in, name="Classic")
    assert created["name"] == "Classic"


async def test_a_directive_line_sets_the_style(signed_in: AsyncClient) -> None:
    created = await upload(signed_in, source="%%! skills=grid location=city columns=3\n" + SOURCE)
    style = created["style"]
    assert (style["skills"], style["location"], style["columns"]) == ("grid", "city", 3)


async def test_upload_stores_a_preview(signed_in: AsyncClient, previews: Path) -> None:
    created = await upload(signed_in, preview=PNG)
    assert created["hasPreview"] is True
    assert (previews / f"{created['id']}.png").read_bytes() == PNG


async def test_a_second_template_with_the_same_name_is_a_conflict(signed_in: AsyncClient) -> None:
    await upload(signed_in)
    response = await signed_in.post(
        "/template/upload", files={"tex": ("Ocean_Blue.tex", SOURCE, "application/x-tex")}
    )
    assert response.status_code == 409


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("\\documentclass{article}\\begin{document}Hi\\end{document}", id="no-tokens"),
        pytest.param("{{FULL_NAME}} {{FAVOURITE_COLOUR}}", id="unknown-token"),
        pytest.param("%%! columns=9\n" + SOURCE, id="bad-directive"),
        pytest.param(b"{{FULL_NAME}} \xff\xfe", id="not-utf8"),
    ],
)
async def test_upload_refuses_what_it_cannot_fill(
    signed_in: AsyncClient, source: str | bytes
) -> None:
    response = await signed_in.post(
        "/template/upload", files={"tex": ("bad.tex", source, "application/x-tex")}
    )
    assert response.status_code == 422, response.text
    assert (await signed_in.get("/template")).json() == []


async def test_upload_needs_a_file_and_a_short_name(signed_in: AsyncClient) -> None:
    assert (await signed_in.post("/template/upload", data={"name": "x"})).status_code == 422
    response = await signed_in.post(
        "/template/upload",
        files={"tex": ("a.tex", SOURCE, "application/x-tex")},
        data={"name": "x" * 61},
    )
    assert response.status_code == 422


async def test_upload_needs_a_token(client: AsyncClient) -> None:
    response = await client.post(
        "/template/upload", files={"tex": ("a.tex", SOURCE, "application/x-tex")}
    )
    assert response.status_code == 401


# --- list and get ------------------------------------------------------------


async def test_the_list_is_sorted_by_name_and_filters_on_status(signed_in: AsyncClient) -> None:
    zulu = await upload(signed_in, name="Zulu")
    alpha = await upload(signed_in, name="Alpha")
    await signed_in.patch(f"/template/updateTemplate/{zulu['id']}", json={"status": False})

    everything = (await signed_in.get("/template")).json()
    assert [row["name"] for row in everything] == ["Alpha", "Zulu"]
    assert "tex" not in everything[0]

    live = (await signed_in.get("/template", params={"status": "true"})).json()
    assert [row["id"] for row in live] == [alpha["id"]]
    archived = (await signed_in.get("/template", params={"status": "false"})).json()
    assert [row["id"] for row in archived] == [zulu["id"]]


async def test_the_list_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get("/template")).status_code == 401


async def test_get_template_returns_the_raw_source(signed_in: AsyncClient) -> None:
    created = await upload(signed_in)

    response = await signed_in.get(f"/template/getTemplate/{created['id']}")
    assert response.status_code == 200, response.text
    assert response.json()["tex"] == SOURCE
    assert response.json()["name"] == "Ocean Blue"


async def test_get_template_not_found_bad_id_and_no_token(
    signed_in: AsyncClient,
) -> None:
    assert (await signed_in.get(f"/template/getTemplate/{PydanticObjectId()}")).status_code == 404
    assert (await signed_in.get("/template/getTemplate/not-an-id")).status_code == 422

    del signed_in.headers["Authorization"]
    assert (await signed_in.get(f"/template/getTemplate/{PydanticObjectId()}")).status_code == 401


# --- update ------------------------------------------------------------------


async def test_update_renames_archives_and_restyles(signed_in: AsyncClient) -> None:
    created = await upload(signed_in)

    response = await signed_in.patch(
        f"/template/updateTemplate/{created['id']}",
        json={"name": "Renamed", "status": False, "style": {"skills": "grid", "columns": 2}},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["name"], body["status"]) == ("Renamed", False)
    assert (body["style"]["skills"], body["style"]["columns"]) == ("grid", 2)

    stored = (await signed_in.get(f"/template/getTemplate/{created['id']}")).json()
    assert stored["name"] == "Renamed" and stored["tex"] == SOURCE


async def test_an_empty_update_changes_nothing(signed_in: AsyncClient) -> None:
    created = await upload(signed_in)
    # Compared against a read, not the upload response: Mongo keeps milliseconds only.
    before = (await signed_in.get(f"/template/getTemplate/{created['id']}")).json()

    response = await signed_in.patch(f"/template/updateTemplate/{created['id']}", json={})
    assert response.status_code == 200, response.text
    assert response.json()["updatedAt"] == before["updatedAt"]
    assert response.json()["name"] == before["name"]


async def test_update_rejects_bad_values(signed_in: AsyncClient) -> None:
    created = await upload(signed_in)
    path = f"/template/updateTemplate/{created['id']}"

    assert (await signed_in.patch(path, json={"name": ""})).status_code == 422
    assert (await signed_in.patch(path, json={"name": "x" * 61})).status_code == 422
    assert (await signed_in.patch(path, json={"style": {"columns": 7}})).status_code == 422
    assert (await signed_in.patch(path, json={"style": {"skills": "table"}})).status_code == 422
    assert (
        await signed_in.patch("/template/updateTemplate/not-an-id", json={"status": False})
    ).status_code == 422


async def test_update_of_an_unknown_template_is_a_404(signed_in: AsyncClient) -> None:
    response = await signed_in.patch(
        f"/template/updateTemplate/{PydanticObjectId()}", json={"status": False}
    )
    assert response.status_code == 404


async def test_update_needs_a_token(client: AsyncClient) -> None:
    response = await client.patch(
        f"/template/updateTemplate/{PydanticObjectId()}", json={"status": False}
    )
    assert response.status_code == 401


async def test_renaming_onto_a_taken_name_is_a_conflict(signed_in: AsyncClient) -> None:
    await upload(signed_in, name="Taken")
    other = await upload(signed_in, name="Other")

    response = await signed_in.patch(
        f"/template/updateTemplate/{other['id']}", json={"name": "Taken"}
    )
    assert response.status_code == 409
    assert (await signed_in.get(f"/template/getTemplate/{other['id']}")).json()["name"] == "Other"


async def test_renaming_to_its_own_name_is_not_a_conflict(signed_in: AsyncClient) -> None:
    created = await upload(signed_in, name="Same")

    response = await signed_in.patch(
        f"/template/updateTemplate/{created['id']}", json={"name": "Same"}
    )
    assert response.status_code == 200, response.text


# --- preview -----------------------------------------------------------------


async def test_preview_serves_the_png(signed_in: AsyncClient) -> None:
    created = await upload(signed_in, preview=PNG)

    response = await signed_in.get(f"/template/preview/{created['id']}")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG") and response.content == PNG


async def test_a_template_without_a_preview_has_none_to_serve(signed_in: AsyncClient) -> None:
    created = await upload(signed_in)
    assert (await signed_in.get(f"/template/preview/{created['id']}")).status_code == 404


async def test_a_preview_missing_from_disk_is_a_404(signed_in: AsyncClient, previews: Path) -> None:
    created = await upload(signed_in, preview=PNG)
    (previews / f"{created['id']}.png").unlink()

    assert (await signed_in.get(f"/template/preview/{created['id']}")).status_code == 404


async def test_preview_not_found_bad_id_and_no_token(signed_in: AsyncClient) -> None:
    assert (await signed_in.get(f"/template/preview/{PydanticObjectId()}")).status_code == 404
    assert (await signed_in.get("/template/preview/not-an-id")).status_code == 422

    del signed_in.headers["Authorization"]
    assert (await signed_in.get(f"/template/preview/{PydanticObjectId()}")).status_code == 401


# --- render and download -----------------------------------------------------


async def test_render_fills_the_callers_profile_in(signed_in: AsyncClient) -> None:
    created = await upload(signed_in)
    await with_profile(signed_in)

    response = await signed_in.get(f"/template/render/{created['id']}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["filename"] == "Ocean_Blue.tex"
    assert "Test User -- R\\&D Lead" in body["tex"]
    assert "Builds agents." in body["tex"]
    assert "{{" not in body["tex"]


async def test_download_hands_over_the_same_render_as_tex(signed_in: AsyncClient) -> None:
    created = await upload(signed_in)
    await with_profile(signed_in)
    rendered = (await signed_in.get(f"/template/render/{created['id']}")).json()["tex"]

    response = await signed_in.get(f"/template/download/{created['id']}")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/x-tex")
    assert 'filename="Ocean_Blue.tex"' in response.headers["content-disposition"]
    assert response.text == rendered
    assert response.text.startswith("\\documentclass")


async def test_render_uses_only_the_callers_own_profile(client: AsyncClient) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")
    client.headers.update(one)
    created = await upload(client)
    await with_profile(client, headline="First Headline")
    del client.headers["Authorization"]

    # Templates are shared; profiles are not. Two has none yet, so there is nothing to fill.
    assert (await client.get(f"/template/render/{created['id']}", headers=two)).status_code == 404
    assert (await client.get(f"/template/download/{created['id']}", headers=two)).status_code == 404

    await client.post("/profile/createProfile", json={"headline": "Second"}, headers=two)
    theirs = (await client.get(f"/template/render/{created['id']}", headers=two)).json()["tex"]
    assert "Two -- Second" in theirs and "First Headline" not in theirs


@pytest.mark.parametrize("route", ["render", "download"])
async def test_render_without_a_profile_is_a_404(signed_in: AsyncClient, route: str) -> None:
    created = await upload(signed_in)
    assert (await signed_in.get(f"/template/{route}/{created['id']}")).status_code == 404


@pytest.mark.parametrize("route", ["render", "download"])
async def test_render_of_an_unknown_template_is_a_404(signed_in: AsyncClient, route: str) -> None:
    await with_profile(signed_in)
    assert (await signed_in.get(f"/template/{route}/{PydanticObjectId()}")).status_code == 404
    assert (await signed_in.get(f"/template/{route}/not-an-id")).status_code == 422


@pytest.mark.parametrize("route", ["render", "download"])
async def test_render_needs_a_token(client: AsyncClient, route: str) -> None:
    assert (await client.get(f"/template/{route}/{PydanticObjectId()}")).status_code == 401


def test_a_link_cannot_break_out_of_href() -> None:
    from modules.template.latex import _href

    assert _href("example.com/a b#top?q=100%{x}\\", "site") == (
        r"\href{https://example.com/a\%20b\#top?q=100\%\%7Bx\%7D\%5C}{site}"
    )


# --- the one template ----------------------------------------------------------


async def test_the_import_leaves_one_live_template_and_renders(signed_in: AsyncClient) -> None:
    old = await upload(signed_in, name="Old design")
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
    assert (live["name"], live["style"]["skills"]) == ("Resume", "rows")
    assert (await signed_in.get(f"/template/getTemplate/{old['id']}")).json()["status"] is False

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
