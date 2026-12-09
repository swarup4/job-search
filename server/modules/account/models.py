from datetime import UTC, datetime
from typing import Annotated, Literal

import pymongo
from beanie import Document, PydanticObjectId
from pydantic import AfterValidator, BaseModel, EmailStr, Field

# EmailStr lowercases only the domain; the whole address is the login key, so
# "Alex@" and "alex@" must be one account.
LoginEmail = Annotated[EmailStr, AfterValidator(str.lower)]


class Account(Document):
    name: str
    email: EmailStr
    passwordHash: str
    role: str = ""
    profilePicture: str | None = None
    active: bool = True
    createdAt: datetime = Field(default_factory=lambda: datetime.now(UTC))

    class Settings:
        name = "accounts"
        indexes = [pymongo.IndexModel([("email", pymongo.ASCENDING)], unique=True)]


class SignUp(BaseModel):
    """Three fields and no more. Role and picture are set later from My Details,
    through `AccountUpdate` — asking for them at signup only adds a field nobody
    fills in."""

    name: str
    email: LoginEmail
    password: str = Field(min_length=8)


class Login(BaseModel):
    email: LoginEmail
    password: str


class AccountRead(BaseModel):
    id: PydanticObjectId
    name: str
    email: EmailStr
    role: str
    profilePicture: str | None


class AccountUpdate(BaseModel):
    """What the profile page may change. Email and password are deliberately absent:
    one is the login key and the other needs hashing, so both need their own flow."""

    name: str | None = None
    role: str | None = None
    profilePicture: str | None = None


class Refresh(BaseModel):
    refreshToken: str


class LoginResult(BaseModel):
    """Every way of becoming signed in — signup, login, refresh — answers with this,
    so the client stores the result the same way whichever call produced it."""

    accessToken: str
    refreshToken: str
    account: AccountRead


class RunToken(BaseModel):
    """A JWT for one background run on the AI tier, longer-lived than an access token."""

    token: str


TokenScope = Literal["read"]


class ApiToken(Document):
    """A personal access token for a client with no dashboard to forward a JWT, such
    as the MCP server. Only the SHA-256 of the secret is stored."""

    userId: PydanticObjectId
    name: str
    tokenHash: str
    scope: TokenScope = "read"
    createdAt: datetime = Field(default_factory=lambda: datetime.now(UTC))
    lastUsedAt: datetime | None = None
    revokedAt: datetime | None = None

    class Settings:
        name = "api_tokens"
        indexes = [
            pymongo.IndexModel([("tokenHash", pymongo.ASCENDING)], unique=True),
            pymongo.IndexModel([("userId", pymongo.ASCENDING)]),
        ]


class ApiTokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class ApiTokenRead(BaseModel):
    """Never carries the secret."""

    id: PydanticObjectId
    name: str
    scope: TokenScope
    createdAt: datetime
    lastUsedAt: datetime | None


class ApiTokenCreated(BaseModel):
    """The only response that carries the secret, and only once."""

    id: PydanticObjectId
    name: str
    scope: TokenScope
    createdAt: datetime
    lastUsedAt: datetime | None
    token: str
