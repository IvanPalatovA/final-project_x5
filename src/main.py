from __future__ import annotations

from fastapi import APIRouter, FastAPI

from src.exceptions import register_exception_handlers
from src.lifespan import lifespan
from src.routers import auth, bookings, equipment, resources, system

OPENAPI_TAGS = [
    {"name": "auth", "description": "Получение токена"},
    {"name": "resources", "description": "Переговорки"},
    {"name": "bookings", "description": "Брони"},
    {"name": "system", "description": "Служебные операции"},
    {
        "name": "equipment",
        "description": "Оборудование переговорок (индивидуальное расширение)",
    },
]

app = FastAPI(
    title="Meeting Room Booking API",
    version="1.0.0",
    description="Сервис бронирования переговорок с индивидуальным расширением «Оборудование переговорок».",
    openapi_tags=OPENAPI_TAGS,
    lifespan=lifespan,
)

register_exception_handlers(app)

api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(auth.router)
api_v1.include_router(resources.router)
api_v1.include_router(bookings.router)
api_v1.include_router(equipment.router)
api_v1.include_router(system.router)
app.include_router(api_v1)
