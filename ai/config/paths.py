"""Where the tier writes files."""

import os
from pathlib import Path

import config  # noqa: F401 — imported for its .env load

_TIER_ROOT = Path(__file__).resolve().parent.parent

TAILORED_DIR = Path(os.environ.get("TAILORED_DIR", _TIER_ROOT / "output" / "tailored"))
# Downloaded question lists (agents/question_bank.py); safe to delete, it is fetched again.
QUESTION_BANK_DIR = _TIER_ROOT / "output" / "question_bank"
