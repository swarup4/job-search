"""AI-tier settings kept in git, by category. Secrets and per-machine values stay in ai/.env.

Keep every `parallel_jobs` at or below the model server's parallel slots (Ollama:
OLLAMA_NUM_PARALLEL); past that, calls only queue.
"""

CONFIG = {
    # Process all: unread postings read into their fields.
    "processing": {
        "parallel_jobs": 2,
        # Unread jobs fetched per page, 1 to 100 (the server's largest page).
        "batch_size": 10,
        # How many jobs one click may name. "Every unread job" is the empty body.
        "max_chosen": 50,
    },
    # Analyze: brief, then match score.
    "analysis": {
        "parallel_jobs": 2,
        # A bulk click analyzes at most this many, so each click stays small and visible.
        "max_per_run": 50,
        # A free slot looks this often for a job queued into the run.
        "queue_check_seconds": 1,
    },
    "scoring": {
        # Unscored jobs fetched per page from the server.
        "batch_size": 50,
    },
    "discovery": {
        # Companies are on different hosts, so a few at once costs no site anything; the
        # per-host cap in `Fetcher` still holds inside each one.
        "companies_at_once": 4,
        # Workday answers 400 to anything larger than 20.
        "workday_page_size": 20,
        # Stored-checks go to the local server; a 2,000-listing tenant would otherwise
        # open 2,000 requests at once.
        "stored_checks_at_once": 10,
        # Tries per request on a retryable status, with backoff capped at this.
        "http_attempts": 3,
        "max_backoff_seconds": 30.0,
        # Searching beyond the company list, when the switch is on.
        "open_search": {
            # New jobs one run may take from companies the user never chose.
            "max_new": 50,
            # A run searches this many of the directory's companies, longest unsearched first.
            "companies_per_run": 200,
            "companies_at_once": 10,
            # Common Crawl publishes about monthly, so more often finds nothing new.
            "refresh_days": 30,
        },
    },
    # The sweep that marks postings gone from their career site.
    "expiry": {
        # Per run, so a sweep after discovery adds a bounded number of requests.
        "sweep_limit": 50,
        "stale_days": 3,
    },
    "embedding": {
        # A local model holds a whole batch in memory. An ordinary profile is forty
        # chunks, so this is two requests, and none the model server has to refuse.
        "batch_size": 32,
    },
    # The Redis task queue (config/broker.py).
    "queue": {
        # Redis deletes each part of a run this long after its last write, which is what
        # clears up after a worker that died. It must outlast the longest run: a run's token
        # lasts 8 hours.
        "expire_hours": 12,
        # A worker in a run refreshes its heartbeat this often; a run whose heartbeat has
        # been gone this long (or that no worker picked up) is marked failed, so the next
        # click can start a new one.
        "heartbeat_seconds": 10,
        "dead_after_seconds": 30,
        # A finished run is deleted from Redis this long after it ends (its results are in the
        # database by then). It must outlast the page's reconnect attempts, about 30 seconds,
        # or a page whose stream dropped at the end never hears that the run is over.
        "keep_finished_seconds": 60,
    },
    "api": {
        # A comment line this often keeps an idle progress stream from being closed as
        # dead while a slow model call is in flight.
        "keepalive_seconds": 15,
        # A checked token is trusted this long, to spare the API server a getAccount on
        # every request. A just-expired token can only read progress or start a run,
        # and that run's first call to the API server is refused.
        "token_verified_for_seconds": 60.0,
    },
}
