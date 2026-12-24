from __future__ import annotations

from fastapi import APIRouter

from src.dependencies import AuthServiceDep
from src.schemas.auth import TokenRequest, TokenResponse
from src.schemas.common import api_responses

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/token",
    response_model=TokenResponse,
    operation_id="issueToken",
    summary="Получить токен доступа",
    response_description="Токен выдан",
    responses=api_responses(401, 422),
)
async def issue_token(
    payload: TokenRequest,
    service: AuthServiceDep,
) -> TokenResponse:
    return await service.authenticate(
        username=payload.username,
        password=payload.password,
    )
