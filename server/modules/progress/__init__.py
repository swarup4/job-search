"""Public interface of the progress module: your running and just-finished steps,
gathered from the documents that own them. It owns no collection."""

from modules.progress.router import router

NAME = "progress"

__all__ = ["NAME", "router"]
