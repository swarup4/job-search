from beanie import PydanticObjectId
from fastapi import APIRouter, status

from modules.account import service
from modules.account.models import (
    Account,
    AccountRead,
    AccountUpdate,
    ApiToken,
    ApiTokenCreate,
    ApiTokenCreated,
    ApiTokenRead,
    Login,
    LoginResult,
    Refresh,
    RunToken,
    SignUp,
)
from modules.account.security import CurrentUser, SessionUser

router = APIRouter(tags=["account"])

# Signup, login and refresh are the only routes with no token requirement — they
# are how you get one. Every other route in the API asks for `CurrentUser`.


@router.post("/signup", response_model=LoginResult, status_code=status.HTTP_201_CREATED)
async def sign_up(payload: SignUp) -> LoginResult:
    return await service.sign_up(payload)


@router.post("/login", response_model=LoginResult)
async def login(payload: Login) -> LoginResult:
    return await service.login(payload)


@router.post("/refresh", response_model=LoginResult)
async def refresh(payload: Refresh) -> LoginResult:
    return await service.refresh(payload)


# A session token only, so a run token cannot extend itself.
@router.post("/run-token", response_model=RunToken, status_code=status.HTTP_201_CREATED)
async def create_run_token(user_id: SessionUser) -> RunToken:
    return service.create_run_token(user_id)


@router.get("/getAccount", response_model=AccountRead)
async def get_account(user_id: CurrentUser) -> Account:
    return await service.get_account(user_id)


@router.patch("/updateAccount", response_model=AccountRead)
async def update_account(payload: AccountUpdate, user_id: CurrentUser) -> Account:
    return await service.update_account(user_id, payload)


@router.post("/token", response_model=ApiTokenCreated, status_code=status.HTTP_201_CREATED)
async def create_api_token(payload: ApiTokenCreate, user_id: SessionUser) -> ApiTokenCreated:
    return await service.create_api_token(user_id, payload)


@router.get("/token", response_model=list[ApiTokenRead])
async def list_api_tokens(user_id: SessionUser) -> list[ApiToken]:
    return await service.list_api_tokens(user_id)


@router.delete("/token/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_token(token_id: PydanticObjectId, user_id: SessionUser) -> None:
    await service.revoke_api_token(user_id, token_id)
