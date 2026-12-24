"""Public interface of the job module. Nothing outside imports past this file."""

from modules.job.location import known_country, location_entries, location_targets
from modules.job.models import Job, JobRead, JobUpdate
from modules.job.router import router
from modules.job.service import (
    SearchTargets,
    count_jobs,
    count_processed,
    get_job,
    list_jobs,
    update_job,
)

NAME = "job"

__all__ = [
    "NAME",
    "Job",
    "JobRead",
    "JobUpdate",
    "SearchTargets",
    "count_jobs",
    "count_processed",
    "get_job",
    "known_country",
    "list_jobs",
    "location_entries",
    "location_targets",
    "router",
    "update_job",
]
