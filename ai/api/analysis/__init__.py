"""Public interface of the analysis module. Nothing outside imports past this file."""

from api.analysis.router import router
from api.analysis.service import process

PREFIX = "runs/analysis"

__all__ = ["PREFIX", "process", "router"]
