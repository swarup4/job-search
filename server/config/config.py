"""Server settings kept in git, by category. Secrets and per-machine values stay in server/.env."""

CONFIG = {
    "step": {
        # The AI tier holds no credentials, so it cannot clean up after a restart. A step
        # running this long is treated as failed by readers, and may be started again.
        "stale_after_minutes": 20,
    },
    "progress": {
        # How long the sidebar shows a finished step's tick or error.
        "recent_seconds": 10,
        # A comment sent on a quiet stream, so nothing between it and the browser closes it.
        "keepalive_seconds": 15,
    },
    "application": {
        # An application with no reply this long counts as quiet on the dashboard.
        "quiet_after_days": 10,
    },
    "account": {
        "max_live_api_tokens": 5,
        # lastUsedAt is written at most this often, so a busy client is not a write per call.
        "last_used_resolution_minutes": 1,
    },
    "backup": {
        # Documents read and written per batch by backup.py.
        "batch_size": 500,
    },
}
