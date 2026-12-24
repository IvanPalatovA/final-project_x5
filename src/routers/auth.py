from __future__ import annotations

from fastapi import APIRouter

from src.dependencies import AuthServiceDep
from src.schemas.auth import TokenRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/token", response_model=TokenResponse)
async def issue_token(
    payload: TokenRequest,
    service: AuthServiceDep,
) -> TokenResponse:
    return await service.authenticate(
        username=payload.username,
        password=payload.password,
    )
