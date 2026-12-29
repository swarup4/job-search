"""Public interface of the tailored profile module: what each tailored resume says
differently from the profile, as profile data."""

from modules.tailored_profile.models import TailoredProfile
from modules.tailored_profile.router import router
from modules.tailored_profile.service import insert_tailored_profile, read_changes

NAME = "tailored-profile"

__all__ = ["NAME", "TailoredProfile", "insert_tailored_profile", "read_changes", "router"]
