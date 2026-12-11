"""API v1 root router."""

from fastapi import APIRouter

from app.api.v1.endpoints.agent import router as agent_router
from app.api.v1.endpoints.attachments import (
    customer_router as customer_attachments_router,
)
from app.api.v1.endpoints.attachments import (
    internal_router as internal_attachments_router,
)
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.internal_admin import router as internal_admin_router
from app.api.v1.endpoints.internal_agents import router as internal_agents_router
from app.api.v1.endpoints.internal_diagnostics import router as internal_diagnostics_router
from app.api.v1.endpoints.internal_incidents import (
    customer_router as customer_incidents_router,
)
from app.api.v1.endpoints.internal_incidents import (
    router as internal_incidents_router,
)
from app.api.v1.endpoints.internal_knowledge import (
    customer_router as customer_knowledge_router,
)
from app.api.v1.endpoints.internal_knowledge import (
    router as internal_knowledge_router,
)
from app.api.v1.endpoints.internal_operations import router as internal_operations_router
from app.api.v1.endpoints.internal_sla import router as internal_sla_router
from app.api.v1.endpoints.internal_tickets import router as internal_tickets_router
from app.api.v1.endpoints.notifications import (
    internal_notifications_router,
    notifications_router,
)
from app.api.v1.endpoints.tickets import router as tickets_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(tickets_router)
api_v1_router.include_router(customer_attachments_router)
api_v1_router.include_router(customer_incidents_router)
api_v1_router.include_router(customer_knowledge_router)
api_v1_router.include_router(internal_tickets_router)
api_v1_router.include_router(internal_attachments_router)
api_v1_router.include_router(internal_agents_router)
api_v1_router.include_router(internal_diagnostics_router)
api_v1_router.include_router(internal_sla_router)
api_v1_router.include_router(internal_incidents_router)
api_v1_router.include_router(internal_knowledge_router)
api_v1_router.include_router(internal_notifications_router)
api_v1_router.include_router(internal_operations_router)
api_v1_router.include_router(internal_admin_router)
api_v1_router.include_router(agent_router)
