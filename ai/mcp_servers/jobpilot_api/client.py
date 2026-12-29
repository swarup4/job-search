"""An HTTP client for `server`'s REST API — never a database client.

The tier holds no credentials: it acts as whoever is signed in at the UI, which
forwards their JWT through `set_token`. A server error is surfaced with its message
intact, because a swallowed 422 becomes an agent that silently does nothing.
"""

from __future__ import annotations

import os
from contextvars import ContextVar
from typing import Any

import httpx

import config  # noqa: F401 — imported for its .env load

# The AI tier reaches structural data only over HTTP. It holds no database URI.
JOBPILOT_API_URL = os.environ.get("JOBPILOT_API_URL", "http://127.0.0.1:8000/api")

# A ContextVar rather than a module global: two callers must never see each other's
# token, which a shared global cannot promise once anything runs concurrently.
_token: ContextVar[str | None] = ContextVar("jobpilot_token", default=None)


class JobPilotApiError(RuntimeError):
    """A refused call, carrying the server's own message. `status` is 401 when no
    token was supplied, which is the answer the server would have given anyway."""

    def __init__(self, status: int, detail: str) -> None:
        self.status = status
        self.detail = detail
        super().__init__(f"server returned {status}: {detail}")


def set_token(token: str) -> None:
    """The signed-in user's JWT, forwarded from the UI. Every call afterwards in this
    task acts as that user."""
    _token.set(token)


async def _send(method: str, path: str, timeout: float, **kwargs: Any) -> httpx.Response:
    """One round trip as the caller's user, raising on any refusal.

    A 401 is not retried: the tier has nothing to sign in with, and the refresh token
    belongs to whoever forwarded the JWT."""
    token = _token.get()
    if not token:
        raise JobPilotApiError(401, "no JWT — call set_token() with the signed-in user's token")

    async with httpx.AsyncClient(base_url=JOBPILOT_API_URL.rstrip("/"), timeout=timeout) as client:
        response = await client.request(
            method, path, headers={"Authorization": f"Bearer {token}"}, **kwargs
        )

    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise JobPilotApiError(response.status_code, str(detail)[:500])
    return response


async def _request(method: str, path: str, **kwargs: Any) -> Any:
    response = await _send(method, path, 30.0, **kwargs)
    return None if response.status_code == 204 else response.json()


async def _download(path: str) -> tuple[bytes, str | None]:
    """A binary GET: the body, and the filename its Content-Disposition names, if any."""
    # Longer than a JSON call: the server runs pdflatex before it answers.
    response = await _send("GET", path, 60.0)
    disposition = response.headers.get("content-disposition", "")
    _, found, filename = disposition.partition('filename="')
    return response.content, filename.rstrip('"') if found else None


# --- the tool surface --------------------------------------------------------


async def get_job(job_id: str) -> dict[str, Any]:
    return await _request("GET", f"/job/getJob/{job_id}")


async def list_unscored_jobs(limit: int, relevant: bool = False) -> list[dict[str, Any]]:
    """The caller's newest jobs with no match yet — what "Analyze new jobs" takes.
    `relevant` narrows them to the caller's saved roles, skills and locations."""
    return (await unscored_jobs(limit, relevant))["jobs"]


async def unscored_jobs(limit: int, relevant: bool = False) -> dict[str, Any]:
    """`{total, jobs}` — the jobs as above, and how many there are in all."""
    params = {"limit": limit, "relevant": str(relevant).lower()}
    return await _request("GET", "/match/unscored", params=params)


async def unenriched_jobs(limit: int) -> dict[str, Any]:
    """`{total, jobs}` — live jobs whose Process step is not done (`processed` false),
    newest first. Shared across accounts, like the jobs."""
    return await _request("GET", "/job/unenriched", params={"limit": limit})


async def get_job_details(job_id: str) -> dict[str, Any]:
    """The posting as Job details shows it: listing, description and the caller's own
    state on it."""
    return await _request("GET", f"/job/getJobDetails/{job_id}")


async def search_jobs(filters: dict[str, Any]) -> dict[str, Any]:
    """`{indexed, total, jobs}` — one page of the Search screen's results, newest first,
    each with the caller's match and shortlist state."""
    return await _request("POST", "/job/search", json=filters)


async def get_shortlist() -> list[dict[str, Any]]:
    return await _request("GET", "/application/shortlist")


async def get_tracker() -> dict[str, Any]:
    """`{shortlisted, staged, submitted}` — the Applications screen, each newest first."""
    return await _request("GET", "/application/tracker")


async def get_submitted(application_id: str) -> dict[str, Any]:
    """The resume and posting as they were when the user confirmed they submitted."""
    return await _request("GET", f"/application/submitted/{application_id}")


async def store_follow_up(application_id: str, draft: dict[str, Any]) -> dict[str, Any]:
    """A drafted message for the user to send. 409 once the application is closed."""
    return await _request("PUT", f"/application/storeFollowUp/{application_id}", json=draft)


async def get_status() -> dict[str, Any]:
    """Every count the dashboard shows, in one read."""
    return await _request("GET", "/status")


async def expiry_candidates(limit: int = 50, stale_days: int = 3) -> list[dict[str, Any]]:
    """`[{id, listingUrl}]` — live Workday jobs the sweep should ask their board about."""
    return await _request(
        "GET", "/job/expiryCheck", params={"limit": limit, "staleDays": stale_days}
    )


async def update_job(job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """A partial update — only the fields sent change."""
    return await _request("PATCH", f"/job/updateJob/{job_id}", json=payload)


async def create_job(payload: dict[str, Any]) -> dict[str, Any]:
    """`{id, duplicate}` — a repeat posting comes back as the row already stored."""
    return await _request("POST", "/job/createJob", json=payload)


async def get_description_for_job(job_id: str) -> dict[str, Any] | None:
    return await _request("GET", f"/job-description/for-job/{job_id}")


async def get_description(description_id: str) -> dict[str, Any]:
    return await _request("GET", f"/job-description/{description_id}")


async def description_stored(url: str) -> bool:
    """Whether a description for this exact URL is stored and linked to its job — how
    a re-run skips a posting without fetching it from the board again. An unlinked one
    is fetched again, so the run can link it."""
    rows = await _request("GET", "/job-description", params={"url": url, "limit": 1})
    return bool(rows) and rows[0].get("jobId") is not None


async def store_brief(description_id: str, brief: dict[str, Any]) -> dict[str, Any]:
    """The posting read into requirements and constraints, stored on its description —
    which every later read of that description then carries as `brief`."""
    return await _request("PUT", f"/job-description/storeBrief/{description_id}", json=brief)


async def use_run_token() -> None:
    """Swap the forwarded JWT for a run token, so a background run outlives the
    60-minute access token it started with."""
    set_token((await _request("POST", "/account/run-token"))["token"])


async def get_account() -> dict[str, Any]:
    """The signed-in account. Doubles as the check that a forwarded token is real."""
    return await _request("GET", "/account/getAccount")


async def create_description(payload: dict[str, Any]) -> dict[str, Any]:
    """`{id, duplicate}` — the same url and text twice comes back as the row stored."""
    return await _request("POST", "/job-description", json=payload)


async def link_description(description_id: str, job_id: str) -> dict[str, Any]:
    return await _request("POST", f"/job-description/link/{description_id}/{job_id}")


async def set_description_status(description_id: str, status: str) -> dict[str, Any]:
    return await _request(
        "PATCH", f"/job-description/status/{description_id}", params={"new_status": status}
    )


async def get_answer_bank() -> list[dict[str, Any]]:
    return await _request("GET", "/application/answer-bank")


async def get_preferences() -> dict[str, Any]:
    """The account's saved Search targets — titles, locations, page cap. An account
    that never saved any gets the server's defaults, never a 404."""
    return await _request("GET", "/preference")


async def list_career_sources(enabled: bool | None = None) -> list[dict[str, Any]]:
    params = {} if enabled is None else {"enabled": str(enabled).lower()}
    return await _request("GET", "/career-source", params=params)


async def list_directory(limit: int) -> list[dict[str, Any]]:
    """Companies open search found, the ones to search next first."""
    return await _request("GET", "/career-source/directory", params={"limit": limit})


async def add_to_directory(companies: list[dict[str, Any]]) -> dict[str, Any]:
    """`{added}` — a company already known is left as it is."""
    return await _request("POST", "/career-source/directory", json=companies)


async def record_source_result(source_id: str, result: dict[str, Any]) -> dict[str, Any]:
    return await _request("PUT", f"/career-source/result/{source_id}", json=result)


async def get_profile() -> dict[str, Any]:
    return await _request("GET", "/profile/getProfile")


async def reindex_profile() -> dict[str, Any]:
    """Re-cut My Details into chunks. Returns the index stats. Text only — the server
    never embeds anything, which is why this leaves chunks pending."""
    return await _request("POST", "/profile/reindex")


async def get_skill_inventory() -> dict[str, Any] | None:
    """The profile read into skills, or None before the first one is built."""
    try:
        return await _request("GET", "/skill-inventory/getInventory")
    except JobPilotApiError as error:
        if error.status == 404:
            return None
        raise


async def replace_skill_inventory(inventory: dict[str, Any]) -> dict[str, Any]:
    return await _request("PUT", "/skill-inventory/replaceInventory", json=inventory)


async def list_pending_chunks(limit: int = 200, model: str | None = None) -> list[dict[str, Any]]:
    """Everything this tier still owes the index: chunks with no vector yet, and with
    `model`, chunks whose vector came from a different embedding model."""
    params: dict[str, Any] = {"limit": limit}
    if model:
        params["model"] = model
    return await _request("GET", "/resume-chunk/pending", params=params)


async def store_chunk_embeddings(
    embeddings: list[dict[str, Any]], model: str | None = None
) -> dict[str, Any]:
    """One request for a batch of vectors, and the model that produced them. Refused
    outright if any chunk id is not the caller's or no longer exists, rather than partly
    applied."""
    return await _request(
        "PUT", "/resume-chunk/embeddings", json={"embeddings": embeddings, "model": model}
    )


async def search_chunks_many(
    vectors: list[list[float]], limit: int = 1, model: str | None = None
) -> list[list[dict[str, Any]]]:
    """The caller's own chunks nearest to each vector, by exact cosine: one list of
    hits per vector, in the order sent. The vectors are embedded here and the server
    runs the search, because this tier has no database address. With `model`, only
    chunks that model embedded are searched."""
    if not vectors:
        return []
    body = await _request(
        "POST",
        "/resume-chunk/search-many",
        json={"vectors": vectors, "limit": limit, "model": model},
    )
    return body["results"]


async def chunk_stats() -> dict[str, Any]:
    return await _request("GET", "/resume-chunk/stats")


async def get_match(job_id: str) -> dict[str, Any]:
    return await _request("GET", f"/match/getMatch/{job_id}")


async def write_match(payload: dict[str, Any]) -> dict[str, Any]:
    return await _request("POST", "/match/writeMatch", json=payload)


async def change_process_step(job_id: str, change: dict[str, Any]) -> dict[str, Any]:
    """`{state, runId?, error?, note?}`: `running` starts the job's shared Process step,
    any other state finishes it. A change the step's state does not allow is a 409."""
    return await _request("POST", f"/job/steps/process/{job_id}", json=change)


async def change_match_step(job_id: str, change: dict[str, Any]) -> dict[str, Any]:
    """Starting creates the caller's match row with no score."""
    return await _request("POST", f"/match/steps/{job_id}", json=change)


async def change_application_step(job_id: str, step: str, change: dict[str, Any]) -> dict[str, Any]:
    """`step` is `tailor` or `interviewPrep`."""
    return await _request("POST", f"/application/steps/{step}/{job_id}", json=change)


async def store_prep(job_id: str, pack: dict[str, Any]) -> dict[str, Any]:
    """The interview prep pack, stored on the caller's application to the job."""
    return await _request("PUT", f"/application/prep/{job_id}", json=pack)


async def get_base_resume() -> dict[str, Any]:
    return await _request("GET", "/resume/base")


async def get_resume(job_id: str) -> dict[str, Any]:
    """The newest tailored resume for a job: its `.tex`, and the keywords it took in."""
    return await _request("GET", f"/resume/getResume/{job_id}")


async def list_templates() -> list[dict[str, Any]]:
    """The live resume templates; the Resume screen uses the first. No `.tex` in a listing."""
    return await _request("GET", "/template", params={"status": "true"})


async def render_template(template_id: str) -> dict[str, Any]:
    """`{id, name, filename, tex}` — the caller's profile rendered into one template."""
    return await _request("GET", f"/template/render/{template_id}")


async def resume_pdf(job_id: str | None = None) -> tuple[bytes, str | None]:
    """The stored `.tex` compiled by the server: the tailored resume for `job_id`, or
    the base resume without one. A failed compile is a 422 carrying pdflatex's first
    error line."""
    return await _download(f"/resume/pdf/{job_id}" if job_id else "/resume/base/pdf")


async def store_resume(payload: dict[str, Any]) -> dict[str, Any]:
    """Rejected with a 422 if it names a keyword the user did not tick, and with a
    409 before the keyword gate has resolved. Both checks live on the server."""
    return await _request("POST", "/resume/storeResume", json=payload)


async def record_usage(
    run_kind: str, run_id: str | None, calls: list[dict[str, Any]]
) -> dict[str, Any]:
    """Every model call of one run, appended to the caller's usage log."""
    return await _request(
        "POST", "/llm-usage", json={"runKind": run_kind, "runId": run_id, "calls": calls}
    )


async def usage_summary(run_id: str) -> dict[str, Any]:
    """Totals per step, model and prompt version for one run."""
    return await _request("GET", "/llm-usage/summary", params={"runId": run_id})
