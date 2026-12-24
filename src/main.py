from __future__ import annotations

from fastapi import APIRouter, FastAPI

from src.exceptions import register_exception_handlers
from src.lifespan import lifespan
from src.routers import auth, bookings, equipment, resources, system

app = FastAPI(
    title="Meeting Room Booking API",
    version="1.0.0",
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
