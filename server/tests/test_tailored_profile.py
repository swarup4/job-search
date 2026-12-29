"""Each tailored resume also stores what it says differently, as profile data, in
`tailored_profiles`; the profile itself never changes."""

from __future__ import annotations

from beanie import PydanticObjectId
from httpx import AsyncClient

from modules.profile import ExperienceRead, SkillRead
from modules.tailored_profile import TailoredProfile
from modules.tailored_profile.content import changed_skills, changed_work
from modules.template.latex import experience_block, skills_rows, tex, untex
from tests.test_no_fabrication import make_job, make_match, resume

ID = "65f000000000000000000001"
ROLE = {
    "title": "R&D Engineer",
    "company": "Acme",
    "start": "2020",
    "current": True,
    "bullets": ["Cut costs 30% — using C#", "Ran the on-call rota"],
    "projects": [{"name": "Search", "bullets": ["Built an API", "Wrote docs"]}],
}
SKILLS = {"name": "Cloud & Ops", "items": ["AWS (S3, EC2)", "Docker, Compose"]}


def role(**fields: object) -> ExperienceRead:
    return ExperienceRead(id=ID, userId=ID, **{**ROLE, **fields})


def skills(**fields: object) -> SkillRead:
    return SkillRead(id=ID, userId=ID, **{**SKILLS, **fields})


def source(work: list[ExperienceRead], groups: list[SkillRead]) -> str:
    return (
        f"\\section{{Skills}}\n{skills_rows(groups)}\n\\section{{Experience}}\n"
        f"{experience_block(work)}\n\\section{{Education}}\n  \\item Not a job bullet\n"
    )


def test_a_resume_that_says_what_the_profile_says_has_no_changes() -> None:
    work = [role(), role(start="2015", current=False, bullets=["First\nspell"], projects=[])]
    text = source(work, [skills()])

    assert changed_work(text, work) == []
    assert changed_skills(text, [skills()]) == []


def test_only_the_changed_entries_come_back_whole_and_without_latex() -> None:
    other = role(company="Globex")
    text = source([role(), other], [skills()])
    text = text.replace(tex("using C#"), tex("using C# and Kubernetes"), 1)
    text = text.replace("Compose}", "Compose, CI/CD, R\\&D}")

    [work] = changed_work(text, [role(), other])
    [group] = changed_skills(text, [skills()])

    assert work == role(bullets=["Cut costs 30% — using C# and Kubernetes", "Ran the on-call rota"])
    assert group.items == ["AWS (S3, EC2)", "Docker, Compose", "CI/CD", "R&D"]


def test_a_cut_bullet_is_gone_from_the_stored_entry() -> None:
    text = source([role()], []).replace("  \\item Wrote docs\n", "")

    [work] = changed_work(text, [role()])

    assert work.bullets == ROLE["bullets"]
    assert work.projects[0].bullets == ["Built an API"]


def test_untex_undoes_tex() -> None:
    text = "C:\\x & 5% of $9 #1 a_b {c} ~d ^e — f – g “h”"
    assert untex(tex(text)) == text


async def test_every_stored_resume_inserts_a_row_and_leaves_the_profile_alone(
    signed_in: AsyncClient,
) -> None:
    for path, body in (("addExperience", ROLE), ("addSkill", SKILLS)):
        added = await signed_in.post(f"/profile/{path}", json=body)
        assert added.status_code == 201, added.text
    before = (await signed_in.get("/profile/getProfile")).json()
    job_id = await make_job(signed_in)
    await make_match(signed_in, job_id)
    await signed_in.post(
        f"/match/selection/{job_id}", json={"selectedKeys": ["kubernetes"], "skip": False}
    )

    text = source([role()], [skills()]).replace("Compose}", "Compose, Kubernetes}")
    first = await signed_in.post(
        "/resume/storeResume", json=resume(job_id, ["Kubernetes"], tex=text)
    )
    cut = text.replace("  \\item Ran the on-call rota\n", "")
    await signed_in.post("/resume/storeResume", json=resume(job_id, ["Kubernetes"], tex=cut))

    one, two = await TailoredProfile.find_all().sort("createdAt").to_list()
    assert (str(one.jobId), str(one.userId)) == (job_id, before["id"])
    assert str(one.resumeId) == first.json()["id"]
    assert one.work == []
    assert one.skill[0].items == [*SKILLS["items"], "Kubernetes"]
    assert str(one.skill[0].id) == before["skill"][0]["id"]
    assert two.work[0].bullets == ["Cut costs 30% — using C#"]
    read = (await signed_in.get(f"/tailored-profile/getTailoredProfile/{two.resumeId}")).json()
    assert read["id"] == str(two.id)
    assert "version" not in read
    assert read["work"][0]["id"] == before["work"][0]["id"]
    assert (await signed_in.get("/profile/getProfile")).json() == before


async def test_a_refused_resume_stores_no_row(signed_in: AsyncClient) -> None:
    job_id = await make_job(signed_in)
    await make_match(signed_in, job_id)

    refused = await signed_in.post("/resume/storeResume", json=resume(job_id, []))

    assert refused.status_code == 409
    assert await TailoredProfile.count() == 0


async def test_a_resume_without_a_row_is_a_404_not_an_older_resumes_row(
    signed_in: AsyncClient,
) -> None:
    job_id = await make_job(signed_in)
    await make_match(signed_in, job_id)
    await signed_in.post(
        f"/match/selection/{job_id}", json={"selectedKeys": ["kubernetes"], "skip": False}
    )
    for _ in range(2):
        stored = await signed_in.post("/resume/storeResume", json=resume(job_id, ["Kubernetes"]))
        assert stored.status_code == 201, stored.text
    newest = (await signed_in.get(f"/resume/getResume/{job_id}")).json()["id"]
    await TailoredProfile.find_one({"resumeId": PydanticObjectId(newest)}).delete()

    assert (
        await signed_in.get(f"/tailored-profile/getTailoredProfile/{newest}")
    ).status_code == 404
