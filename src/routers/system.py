from __future__ import annotations

from fastapi import APIRouter

from src.schemas.common import HealthResponse

router = APIRouter(tags=["system"])


@router.get(
    "/health",
    response_model=HealthResponse,
    operation_id="healthCheck",
    summary="Проверка живости сервиса",
    response_description="Сервис отвечает",
)
async def health_check() -> HealthResponse:
    return HealthResponse(status="ok")
