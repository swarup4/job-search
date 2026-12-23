"""Everything about authentication: hashing passwords, making and reading tokens,
and the one guard the routers hang off."""

import hashlib
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from beanie import PydanticObjectId
from fastapi import Depends, Header, Request
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError

from config.config import CONFIG
from config.errors import Forbidden, Unauthorized
from modules.account.models import ApiToken

# Written into the token and checked when it comes back, so a refresh token cannot
# be used in place of an access token.
ACCESS = "access"
REFRESH = "refresh"
# Held by the AI tier for one background run, which can outlast the access token.
RUN = "run"

ALGORITHM = "HS256"

# HS256 needs a key at least as long as its hash (RFC 7518 §3.2). A missing or short
# secret stops the server at startup rather than signing tokens anyone could forge.
MIN_SECRET_BYTES = 32


def _secret() -> str:
    secret = os.environ.get("JWT_SECRET", "")
    if len(secret.encode()) < MIN_SECRET_BYTES:
        raise RuntimeError(
            f"JWT_SECRET in server/.env must be at least {MIN_SECRET_BYTES} bytes. Generate "
            'one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )
    return secret


# Read once at import; `config/__init__.py` has already loaded server/.env by then.
SECRET = _secret()
ACCESS_TTL = timedelta(minutes=int(os.environ.get("JWT_TTL_MINUTES", "60")))
REFRESH_TTL = timedelta(days=int(os.environ.get("JWT_REFRESH_TTL_DAYS", "30")))
RUN_TTL = timedelta(hours=int(os.environ.get("JWT_RUN_TTL_HOURS", "8")))

_passwords = PasswordHash.recommended()

BEARER = "Bearer "

# A personal access token is told apart from a JWT by this prefix alone.
API_TOKEN_PREFIX = "jp_pat_"
MAX_LIVE_API_TOKENS = CONFIG["account"]["max_live_api_tokens"]
READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# POST routes that only read. A read token is refused on every other POST.
READ_POSTS = frozenset(
    {"/api/job/search", "/api/resume-chunk/search", "/api/resume-chunk/search-many"}
)
LAST_USED_RESOLUTION = timedelta(minutes=CONFIG["account"]["last_used_resolution_minutes"])


def hash_password(password: str) -> str:
    return _passwords.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _passwords.verify(password, password_hash)
    except PwdlibError:
        # pwdlib raises on a hash it cannot read. That is a failed login, not a 500.
        return False


def create_token(account_id: str, kind: str) -> str:
    ttl = {ACCESS: ACCESS_TTL, REFRESH: REFRESH_TTL, RUN: RUN_TTL}[kind]
    payload = {"sub": account_id, "kind": kind, "exp": datetime.now(UTC) + ttl}
    return jwt.encode(payload, SECRET, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    """Checks the signature and the expiry, then hands back what is inside."""
    try:
        return jwt.decode(token, SECRET, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise Unauthorized("token is invalid or has expired") from None


def new_api_token() -> tuple[str, str]:
    """A fresh secret and the hash that is stored in its place."""
    secret = API_TOKEN_PREFIX + secrets.token_urlsafe(32)
    return secret, hash_api_token(secret)


def hash_api_token(secret: str) -> str:
    # SHA-256, not argon2: the secret is 256 random bits, so there is nothing to
    # slow-hash against, and it is looked up by hash on every request.
    return hashlib.sha256(secret.encode()).hexdigest()


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith(BEARER):
        raise Unauthorized("sign in first")
    return authorization.removeprefix(BEARER).strip()


def _session_user(token: str, kinds: frozenset[str] = frozenset({ACCESS})) -> PydanticObjectId:
    payload = decode_token(token)
    if payload["kind"] not in kinds:
        raise Unauthorized("token is invalid or has expired")
    return PydanticObjectId(payload["sub"])


async def _api_token_user(secret: str, request: Request) -> PydanticObjectId:
    stored = await ApiToken.find_one(
        ApiToken.tokenHash == hash_api_token(secret), ApiToken.revokedAt == None
    )
    if stored is None:
        raise Unauthorized("token is invalid or has been revoked")

    if request.method not in READ_METHODS and request.url.path not in READ_POSTS:
        raise Forbidden("a read token cannot change anything")

    now = datetime.now(UTC)
    last = stored.lastUsedAt
    if last is None or now - last.replace(tzinfo=UTC) > LAST_USED_RESOLUTION:
        await stored.set({ApiToken.lastUsedAt: now})
    return stored.userId


async def verify_token(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> PydanticObjectId:
    """The id of the caller, from `Authorization: Bearer <token>` — a session or run
    JWT, or a personal access token limited to reads."""
    token = _bearer(authorization)
    if token.startswith(API_TOKEN_PREFIX):
        return await _api_token_user(token, request)
    return _session_user(token, frozenset({ACCESS, RUN}))


async def verify_session(
    authorization: Annotated[str | None, Header()] = None,
) -> PydanticObjectId:
    """Like `verify_token`, but a session JWT only. Guards the token routes, so a
    leaked personal or run token cannot mint more or revoke the owner's."""
    token = _bearer(authorization)
    if token.startswith(API_TOKEN_PREFIX):
        raise Forbidden("manage tokens from a signed-in session")
    return _session_user(token)


# A route that works on your own data writes `user_id: CurrentUser` and gets the id.
# A router whose routes only need a signed-in caller writes `Depends(verify_token)`
# instead, which runs the same check but discards the id.
CurrentUser = Annotated[PydanticObjectId, Depends(verify_token)]
SessionUser = Annotated[PydanticObjectId, Depends(verify_session)]
