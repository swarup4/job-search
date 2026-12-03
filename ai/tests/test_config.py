"""The tier's infrastructure: domain errors to HTTP, where files go, and the error log."""

from __future__ import annotations

import importlib.util
import json
import logging
from pathlib import Path
from types import ModuleType

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from config import error_log
from config.error_log import ErrorLogHandler, append_error
from config.errors import (
    BadGateway,
    Conflict,
    DomainError,
    Invalid,
    Unauthorized,
    Upstream,
    handle_domain_error,
)
from main import create_app

AI_ROOT = Path(__file__).resolve().parents[1]


def fresh_copy(relative: str, name: str) -> ModuleType:
    """A second, independent load of a config module, so its import-time defaults can
    be read under a chosen environment without disturbing the copy everything uses."""
    spec = importlib.util.spec_from_file_location(name, AI_ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- config/errors.py ------------------------------------------------------------


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (DomainError("x"), 400),
        (Unauthorized("x"), 401),
        (Conflict("x"), 409),
        (Invalid("x"), 422),
        (BadGateway("x"), 502),
    ],
    ids=["domain", "unauthorized", "conflict", "invalid", "bad-gateway"],
)
def test_each_domain_error_carries_its_status(error: DomainError, status: int) -> None:
    assert error.status == status


@pytest.mark.parametrize(("given", "status"), [(400, 400), (404, 404), (422, 422), (499, 499)])
def test_an_upstream_refusal_keeps_the_servers_4xx(given: int, status: int) -> None:
    assert Upstream(given, "refused").status == status


@pytest.mark.parametrize("given", [500, 502, 503, 504])
def test_an_upstream_5xx_is_a_bad_gateway(given: int) -> None:
    assert Upstream(given, "broke").status == 502


def test_an_upstream_status_is_per_instance() -> None:
    first, second = Upstream(404, "a"), Upstream(409, "b")
    assert (first.status, second.status, Upstream.status) == (404, 409, 400)


async def test_the_handler_answers_the_status_and_a_plain_detail() -> None:
    response = await handle_domain_error(None, Conflict("a run is already in progress"))  # type: ignore[arg-type]

    assert response.status_code == 409
    assert json.loads(response.body) == {"detail": "a run is already in progress"}
    assert response.media_type == "application/json"


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (Unauthorized("missing bearer token"), 401),
        (Conflict("busy"), 409),
        (Invalid("bad"), 422),
        (BadGateway("down"), 502),
        (Upstream(404, "job not found"), 404),
        (Upstream(500, "server broke"), 502),
    ],
    ids=["401", "409", "422", "502", "upstream-404", "upstream-500"],
)
async def test_a_raised_domain_error_reaches_http_through_the_handler(
    error: DomainError, status: int
) -> None:
    app = FastAPI()
    app.add_exception_handler(DomainError, handle_domain_error)  # type: ignore[arg-type]

    @app.get("/boom")
    async def boom() -> None:
        raise error

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.get("/boom")

    assert response.status_code == status
    assert response.json() == {"detail": str(error)}


async def test_the_real_app_registers_the_handler() -> None:
    app = create_app()
    assert app.exception_handlers[DomainError] is handle_domain_error


# --- config/paths.py ---------------------------------------------------------------


def test_tailored_files_default_to_the_tiers_output_folder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TAILORED_DIR", raising=False)
    paths = fresh_copy("config/paths.py", "paths_default")

    assert paths.TAILORED_DIR == AI_ROOT / "output" / "tailored"
    assert paths.TAILORED_DIR.is_absolute()


def test_tailored_files_follow_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("TAILORED_DIR", str(tmp_path / "elsewhere"))
    paths = fresh_copy("config/paths.py", "paths_overridden")

    assert paths.TAILORED_DIR == tmp_path / "elsewhere"


# --- config/error_log.py ---------------------------------------------------------


def entries(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_the_log_defaults_to_the_repos_shared_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """The server reads the same file, so both tiers must resolve the same path."""
    monkeypatch.delenv("ERROR_LOG_PATH", raising=False)
    copy = fresh_copy("config/error_log.py", "error_log_default")

    assert copy.ERROR_LOG_PATH == AI_ROOT.parent / "logs" / "errors.jsonl"


def test_the_log_path_follows_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("ERROR_LOG_PATH", str(tmp_path / "x.jsonl"))
    copy = fresh_copy("config/error_log.py", "error_log_overridden")

    assert copy.ERROR_LOG_PATH == tmp_path / "x.jsonl"


def test_an_entry_is_one_json_line_in_the_shared_format(log_file: Path) -> None:
    append_error("ai", "scoring broke", detail="Traceback ...", context={"jobId": "j1"})

    [entry] = entries(log_file)
    assert set(entry) == {"id", "at", "source", "level", "message", "detail", "context"}
    assert (entry["source"], entry["level"], entry["message"]) == ("ai", "error", "scoring broke")
    assert entry["detail"] == "Traceback ..."
    assert entry["context"] == {"jobId": "j1"}
    assert len(str(entry["id"])) == 12
    assert str(entry["at"]).endswith("+00:00")


def test_entries_are_appended_and_each_has_its_own_id(log_file: Path) -> None:
    append_error("ai", "one")
    append_error("ai", "two", level="warning")

    logged = entries(log_file)
    assert [entry["message"] for entry in logged] == ["one", "two"]
    assert logged[1]["level"] == "warning"
    assert logged[0]["id"] != logged[1]["id"]
    assert logged[0]["context"] == {} and logged[0]["detail"] is None


def test_the_log_folder_is_made_when_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "not" / "yet" / "errors.jsonl"
    monkeypatch.setattr(error_log, "ERROR_LOG_PATH", path)

    append_error("ai", "first")

    assert entries(path)[0]["message"] == "first"


def test_a_value_json_cannot_encode_is_written_as_text(log_file: Path) -> None:
    append_error("ai", "odd context", context={"path": Path("/tmp/x")})

    assert entries(log_file)[0]["context"] == {"path": "/tmp/x"}


def logger_with_handler(name: str) -> tuple[logging.Logger, ErrorLogHandler]:
    logger = logging.getLogger(name)
    logger.propagate = False
    handler = ErrorLogHandler("ai")
    logger.addHandler(handler)
    return logger, handler


def test_the_handler_logs_errors_with_their_traceback(log_file: Path) -> None:
    logger, handler = logger_with_handler("tests.error_log.traceback")
    try:
        try:
            raise ValueError("the model returned nonsense")
        except ValueError:
            logger.exception("scoring job %s failed", "j1")
    finally:
        logger.removeHandler(handler)

    [entry] = entries(log_file)
    assert entry["message"] == "scoring job j1 failed"
    assert entry["level"] == "error"
    assert "ValueError: the model returned nonsense" in str(entry["detail"])
    assert entry["context"] == {"logger": "tests.error_log.traceback"}


def test_the_handler_ignores_anything_below_error(log_file: Path) -> None:
    logger, handler = logger_with_handler("tests.error_log.levels")
    logger.setLevel(logging.DEBUG)
    try:
        logger.info("fine")
        logger.warning("hmm")
        logger.critical("down")
    finally:
        logger.removeHandler(handler)

    assert [(entry["level"], entry["message"]) for entry in entries(log_file)] == [
        ("critical", "down")
    ]


def test_a_handler_that_cannot_write_does_not_raise_into_the_caller(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    failures: list[logging.LogRecord] = []

    def unwritable(*args: object, **kwargs: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(error_log, "append_error", unwritable)
    handler = ErrorLogHandler("ai")
    monkeypatch.setattr(handler, "handleError", failures.append)

    record = logging.LogRecord("x", logging.ERROR, __file__, 1, "boom", None, None)
    handler.emit(record)

    assert failures == [record]


def test_the_app_attaches_one_handler_however_often_it_is_built() -> None:
    create_app()
    create_app()

    for name in ("", "uvicorn.error"):
        handlers = logging.getLogger(name or None).handlers
        assert sum(isinstance(handler, ErrorLogHandler) for handler in handlers) == 1
