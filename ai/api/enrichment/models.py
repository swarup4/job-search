from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from agents.analysis import AnalysisOutcome
from config.config import CONFIG

MAX_CHOSEN = CONFIG["processing"]["max_chosen"]


class EnrichmentRequest(BaseModel):
    jobIds: list[str] | None = Field(default=None, min_length=1, max_length=MAX_CHOSEN)


class EnrichmentRun(BaseModel):
    id: str
    status: Literal["running", "done", "stopped", "failed"]
    # `all`: every unread job. `chosen`: only `jobIds` and what is queued after them.
    mode: Literal["all", "chosen"] = "all"
    jobIds: list[str] = Field(default_factory=list)
    # Jobs read side by side, so the progress bar can estimate time left.
    atOnce: int = 1
    # Jobs this run has finished plus those still waiting, as of its last listing.
    total: int = 0
    enriched: int = 0
    failed: int = 0
    # Still unread when the run ended: stopped early, failed, or found mid-run.
    remaining: int = 0
    results: list[AnalysisOutcome] = Field(default_factory=list)
    error: str | None = None
    startedAt: datetime
    finishedAt: datetime | None = None
