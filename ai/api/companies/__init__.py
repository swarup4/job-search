"""Public interface of the companies module. Nothing outside imports past this file."""

from api.companies.router import router

PREFIX = "companies"

__all__ = ["PREFIX", "router"]
