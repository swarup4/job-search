"""Public interface of the enrichment module. Nothing outside imports past this file."""

from api.enrichment.router import router

PREFIX = "runs/enrichment"

__all__ = ["PREFIX", "router"]
