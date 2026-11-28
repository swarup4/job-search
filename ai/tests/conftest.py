from __future__ import annotations

import os
from pathlib import Path

import pytest

from config import error_log

# Hypothesis resolves this lazily on its first write, so setting it here keeps .hypothesis/ out of the repo.
os.environ.setdefault("HYPOTHESIS_STORAGE_DIRECTORY", str(Path.home() / ".cache" / "hypothesis"))


@pytest.fixture(autouse=True)
def log_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Failures the suite provokes on purpose stay out of the real `logs/errors.jsonl`."""
    path = tmp_path / "errors.jsonl"
    monkeypatch.setattr(error_log, "ERROR_LOG_PATH", path)
    return path
