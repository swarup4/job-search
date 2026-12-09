"""Public interface of the answers module. Nothing outside imports past this file."""

from api.answers.router import router

PREFIX = "answers"

__all__ = ["PREFIX", "router"]
