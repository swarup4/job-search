"""Public interface of the enrichment module. Nothing outside imports past this file."""

from api.enrichment.router import router
from api.enrichment.service import process

PREFIX = "runs/enrichment"

__all__ = ["PREFIX", "process", "router"]
