"""Public interface of the scoring module. Nothing outside imports past this file."""

from api.scoring.router import router
from api.scoring.service import process

PREFIX = "runs/scoring"

__all__ = ["PREFIX", "process", "router"]
