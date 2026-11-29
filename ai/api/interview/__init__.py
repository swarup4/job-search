"""Public interface of the interview module. Nothing outside imports past this file."""

from api.interview.router import router

PREFIX = "interview"

__all__ = ["PREFIX", "router"]
