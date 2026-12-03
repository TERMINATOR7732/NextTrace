"""API v1 root router."""

from fastapi import APIRouter

from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.internal_tickets import router as internal_tickets_router
from app.api.v1.endpoints.tickets import router as tickets_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(tickets_router)
api_v1_router.include_router(internal_tickets_router)
