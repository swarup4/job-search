"""The applicant's standing answers and the screening answer bank — what the
extension reads when it fills a form."""

from __future__ import annotations

from beanie import PydanticObjectId
from httpx import AsyncClient

from modules.application import AnswerBank
from tests.test_board import user_id
from tests.test_multi_account import sign_up

APPLICANT = {
    "address": {"line1": "1 MG Road", "city": "Bengaluru", "postalCode": "560001"},
    "demographics": {"gender": "Prefer not to say"},
    "totalExperienceYears": 6.5,
    "noticePeriod": "30 days",
    "expectedSalary": "40 LPA",
    "requiresSponsorship": False,
    "willingToRelocate": True,
}


# --- applicant ---------------------------------------------------------------


async def test_an_unsaved_applicant_reads_back_empty(signed_in: AsyncClient) -> None:
    response = await signed_in.get("/application/applicant")
    assert response.status_code == 200, response.text

    body = response.json()
    assert "id" not in body and "userId" not in body
    assert body["noticePeriod"] is None
    assert body["requiresSponsorship"] is None
    assert set(body["address"].values()) == {None}
    assert set(body["demographics"].values()) == {None}


async def test_a_saved_applicant_reads_back(signed_in: AsyncClient) -> None:
    saved = await signed_in.put("/application/applicant", json=APPLICANT)
    assert saved.status_code == 200, saved.text

    body = (await signed_in.get("/application/applicant")).json()
    assert body["address"]["city"] == "Bengaluru"
    assert body["address"]["country"] is None
    assert body["totalExperienceYears"] == 6.5
    assert body["requiresSponsorship"] is False
    assert body["willingToRelocate"] is True


async def test_a_second_save_replaces_the_whole_record(signed_in: AsyncClient) -> None:
    await signed_in.put("/application/applicant", json=APPLICANT)

    response = await signed_in.put("/application/applicant", json={"noticePeriod": "60 days"})
    assert response.status_code == 200, response.text

    body = (await signed_in.get("/application/applicant")).json()
    assert body["noticePeriod"] == "60 days"
    # The Settings form posts everything, so an omitted field is a cleared one.
    assert body["expectedSalary"] is None
    assert body["address"]["city"] is None


async def test_applicant_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get("/application/applicant")).status_code == 401
    assert (await client.put("/application/applicant", json=APPLICANT)).status_code == 401


async def test_experience_years_are_bounded(signed_in: AsyncClient) -> None:
    for years in (-1, 71):
        response = await signed_in.put(
            "/application/applicant", json={"totalExperienceYears": years}
        )
        assert response.status_code == 422, years
    assert (await signed_in.get("/application/applicant")).json()["totalExperienceYears"] is None


async def test_a_wrong_type_is_refused(signed_in: AsyncClient) -> None:
    response = await signed_in.put("/application/applicant", json={"requiresSponsorship": "maybe"})
    assert response.status_code == 422
    assert (
        await signed_in.put("/application/applicant", json={"address": "Bengaluru"})
    ).status_code == 422


async def test_one_accounts_answers_are_not_anothers(client: AsyncClient) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")
    await client.put("/application/applicant", json=APPLICANT, headers=one)

    theirs = (await client.get("/application/applicant", headers=two)).json()
    assert theirs["noticePeriod"] is None

    await client.put("/application/applicant", json={"noticePeriod": "90 days"}, headers=two)
    mine = (await client.get("/application/applicant", headers=one)).json()
    assert mine["noticePeriod"] == "30 days"


async def test_a_read_token_reads_but_cannot_save(signed_in: AsyncClient) -> None:
    await signed_in.put("/application/applicant", json=APPLICANT)
    token = (await signed_in.post("/account/token", json={"name": "ext"})).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    read = await signed_in.get("/application/applicant", headers=headers)
    assert read.status_code == 200 and read.json()["noticePeriod"] == "30 days"
    assert (
        await signed_in.put("/application/applicant", json={}, headers=headers)
    ).status_code == 403


# --- answer bank -------------------------------------------------------------


async def test_the_answer_bank_starts_empty(signed_in: AsyncClient) -> None:
    response = await signed_in.get("/application/answer-bank")
    assert response.status_code == 200, response.text
    assert response.json() == []


async def test_the_answer_bank_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get("/application/answer-bank")).status_code == 401


async def test_the_answer_bank_lists_the_most_used_first(signed_in: AsyncClient) -> None:
    owner = await user_id(signed_in)
    for key, used in (("notice_period", 1), ("relocate", 7), ("visa", 3)):
        await AnswerBank(
            userId=owner, key=key, question=f"{key}?", answer="yes", usedCount=used
        ).insert()

    rows = (await signed_in.get("/application/answer-bank")).json()
    assert [row["key"] for row in rows] == ["relocate", "visa", "notice_period"]
    assert rows[0]["question"] == "relocate?"


async def test_the_answer_bank_is_per_account(client: AsyncClient) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")
    owner = PydanticObjectId((await client.get("/account/getAccount", headers=one)).json()["id"])
    await AnswerBank(userId=owner, key="visa", question="Visa?", answer="No").insert()

    assert [
        row["key"] for row in (await client.get("/application/answer-bank", headers=one)).json()
    ] == ["visa"]
    assert (await client.get("/application/answer-bank", headers=two)).json() == []


async def test_saved_answers_are_kept_one_per_question(signed_in: AsyncClient) -> None:
    first = await signed_in.post(
        "/application/saveAnswers",
        json={"answers": [{"question": "Why do you want to work here?", "answer": "Mission"}]},
    )
    assert first.status_code == 200, first.text
    assert first.json()[0]["key"] == "why_do_you_want_to_work_here"

    # The same question as another form words it: replaced, not added.
    await signed_in.post(
        "/application/saveAnswers",
        json={"answers": [{"question": "WHY do you want to work here", "answer": "The team"}]},
    )

    rows = (await signed_in.get("/application/answer-bank")).json()
    assert [(row["question"], row["answer"]) for row in rows] == [
        ("WHY do you want to work here", "The team")
    ]


async def test_saved_answers_are_per_account(client: AsyncClient) -> None:
    one, two = await sign_up(client, "One"), await sign_up(client, "Two")
    await client.post(
        "/application/saveAnswers",
        json={"answers": [{"question": "Visa?", "answer": "No"}]},
        headers=one,
    )

    assert (await client.get("/application/answer-bank", headers=two)).json() == []


async def test_a_read_token_cannot_save_answers(signed_in: AsyncClient) -> None:
    token = (await signed_in.post("/account/token", json={"name": "ext"})).json()["token"]
    response = await signed_in.post(
        "/application/saveAnswers",
        json={"answers": [{"question": "Visa?", "answer": "No"}]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


async def test_an_empty_answer_is_refused(signed_in: AsyncClient) -> None:
    response = await signed_in.post(
        "/application/saveAnswers", json={"answers": [{"question": "Visa?", "answer": ""}]}
    )
    assert response.status_code == 422
