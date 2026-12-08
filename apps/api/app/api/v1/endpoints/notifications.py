"""Notification inbox, preference, and delivery-health API endpoints for M12."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_app_settings, get_db, require_csrf_for_session
from app.authorization.constants import PermissionMatchMode
from app.authorization.dependencies import require_authenticated_user, require_global_role
from app.core.config import Settings
from app.core.domain_errors import DomainValidationError, NotFoundError
from app.models.enums import RoleKey
from app.schemas.notification import (
    NotificationDeliveryHealthResponse,
    NotificationListResponse,
    NotificationMarkAllReadResponse,
    NotificationPreferenceListResponse,
    NotificationPreferenceUpdateRequest,
    NotificationRead,
    NotificationUnreadCountResponse,
)
from app.security.rate_limit import enforce_authenticated_rate_limit
from app.services.auth import AuthContext
from app.services.notification import (
    get_notification_delivery_health,
    get_unread_notification_count,
    get_user_notification_preferences,
    list_user_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    update_user_notification_preferences,
)

notifications_router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)

internal_notifications_router = APIRouter(
    prefix="/internal/notifications",
    tags=["Internal Notifications"],
)


@notifications_router.get(
    "",
    response_model=NotificationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated user notifications",
)
def get_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> NotificationListResponse:
    return list_user_notifications(
        db,
        user=auth.user,
        unread_only=unread_only,
        limit=limit,
        offset=offset,
    )


@notifications_router.get(
    "/unread-count",
    response_model=NotificationUnreadCountResponse,
    status_code=status.HTTP_200_OK,
    summary="Get unread notification count",
)
def get_notifications_unread_count(
    auth: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
) -> NotificationUnreadCountResponse:
    return get_unread_notification_count(db, user=auth.user)


@notifications_router.post(
    "/{notification_id}/read",
    response_model=NotificationRead,
    status_code=status.HTTP_200_OK,
    summary="Mark a notification as read",
)
def post_mark_notification_read(
    notification_id: uuid.UUID,
    request: Request,
    _: AuthContext = Depends(require_csrf_for_session),
    auth: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> NotificationRead:
    enforce_authenticated_rate_limit(
        request,
        db,
        settings,
        route_group="notifications_write",
        user_id=auth.user.id,
        limit=settings.rate_limit_notification_requests,
        window_seconds=settings.rate_limit_notification_window_seconds,
    )
    try:
        return mark_notification_read(db, user=auth.user, notification_id=notification_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@notifications_router.post(
    "/read-all",
    response_model=NotificationMarkAllReadResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark all unread notifications as read",
)
def post_mark_all_notifications_read(
    request: Request,
    _: AuthContext = Depends(require_csrf_for_session),
    auth: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> NotificationMarkAllReadResponse:
    enforce_authenticated_rate_limit(
        request,
        db,
        settings,
        route_group="notifications_write",
        user_id=auth.user.id,
        limit=settings.rate_limit_notification_requests,
        window_seconds=settings.rate_limit_notification_window_seconds,
    )
    return mark_all_notifications_read(db, user=auth.user)


@notifications_router.get(
    "/preferences",
    response_model=NotificationPreferenceListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get notification preferences for the current user",
)
def get_notification_preferences(
    auth: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> NotificationPreferenceListResponse:
    return get_user_notification_preferences(db, user=auth.user, settings=settings)


@notifications_router.put(
    "/preferences",
    response_model=NotificationPreferenceListResponse,
    status_code=status.HTTP_200_OK,
    summary="Update notification preferences for the current user",
)
def put_notification_preferences(
    payload: NotificationPreferenceUpdateRequest,
    request: Request,
    _: AuthContext = Depends(require_csrf_for_session),
    auth: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> NotificationPreferenceListResponse:
    enforce_authenticated_rate_limit(
        request,
        db,
        settings,
        route_group="notifications_write",
        user_id=auth.user.id,
        limit=settings.rate_limit_notification_requests,
        window_seconds=settings.rate_limit_notification_window_seconds,
    )
    try:
        return update_user_notification_preferences(
            db,
            user=auth.user,
            payload=payload,
            settings=settings,
        )
    except DomainValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@internal_notifications_router.get(
    "/health",
    response_model=NotificationDeliveryHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Inspect notification outbox delivery health (internal admin/manager)",
)
def get_internal_notification_health(
    _: object = Depends(
        require_global_role(
            RoleKey.PLATFORM_ADMIN,
            RoleKey.SUPPORT_MANAGER,
            match=PermissionMatchMode.ANY,
        )
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> NotificationDeliveryHealthResponse:
    return get_notification_delivery_health(db, settings=settings)
