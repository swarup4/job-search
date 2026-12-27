"""The Taskiq worker: runs discovery, analysis, scoring, Process (enrichment) and
follow-ups off the Redis queue, apart from the API, so reloading the API leaves a run going.

    cd ai && .venv/bin/taskiq worker worker:broker --workers 1

It does not reload itself; restart it after changing agent code.
"""

from api import analysis, discovery, enrichment, followup, scoring
from config.broker import broker

# Importing a run module registers its task with the broker; these name them.
TASKS = (discovery.process, analysis.process, scoring.process, enrichment.process, followup.process)

__all__ = ["TASKS", "broker"]
