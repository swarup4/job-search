"""Public interface of the discovery module. Nothing outside imports past this file."""

from api.discovery.router import router
from api.discovery.service import process

PREFIX = "runs/discovery"

__all__ = ["PREFIX", "process", "router"]
