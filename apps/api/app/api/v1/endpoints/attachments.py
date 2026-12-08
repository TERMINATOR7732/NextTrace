"""Customer ticket and internal investigation evidence attachment endpoints."""

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_app_settings, get_db, require_csrf_for_session
from app.api.v1.endpoints.internal_tickets import (
    _record_scope_denial,
    _require_internal_permission,
)
from app.authorization.constants import PermissionMatchMode
from app.authorization.dependencies import require_authenticated_user
from app.core.config import Settings
from app.core.domain_errors import NotFoundError, RoleScopeViolationError
from app.models.ticket import Ticket
from app.schemas.attachment import (
    AttachmentDeleteResponse,
    CustomerAttachmentRead,
    InternalAttachmentRead,
)
from app.security.rate_limit import enforce_authenticated_rate_limit
from app.security.uploads import build_safe_download_headers
from app.services.attachment import (
    delete_internal_attachment,
    get_internal_attachment_detail,
    list_customer_attachments_for_ticket,
    list_internal_attachments_for_evidence,
    list_internal_ticket_customer_attachments,
    prepare_customer_attachment_download,
    prepare_internal_attachment_download,
    upload_customer_ticket_attachment,
    upload_internal_evidence_attachment,
)
from app.services.auth import AuthContext
from app.services.internal_ticket import resolve_ticket_in_authorized_scope
from app.storage.base import StorageObjectNotFoundError, StorageProvider
from app.storage.factory import get_storage_provider
from app.tenancy.context import bind_tenant_context
from app.tenancy.dependencies import require_tenant_permission
from app.tenancy.models import TenantContext

customer_router = APIRouter(
    prefix="/organizations/{organization_id}/tickets/{ticket_id}/attachments",
    tags=["Customer Ticket Attachments"],
)

internal_router = APIRouter(
    prefix="/internal/tickets/{ticket_id}",
    tags=["Internal Evidence Attachments"],
)


def _get_storage(settings: Settings = Depends(get_app_settings)) -> StorageProvider:
    return get_storage_provider(settings)


def _resolve_internal_ticket_scope(
    *,
    ticket_id: uuid.UUID,
    request: Request,
    auth_context: AuthContext,
    db: Session,
    settings: Settings,
) -> tuple[Ticket, TenantContext]:
    try:
        tenant_context, ticket = resolve_ticket_in_authorized_scope(
            db,
            user=auth_context.user,
            ticket_id=ticket_id,
        )
        return ticket, tenant_context
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RoleScopeViolationError as exc:
        _record_scope_denial(
            db,
            request=request,
            auth_context=auth_context,
            settings=settings,
            reason="ticket_outside_authorized_org_grant",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        ) from exc


@customer_router.post(
    "",
    response_model=CustomerAttachmentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Upload a customer-visible attachment to an authorized ticket",
)
def post_customer_ticket_attachment(
    ticket_id: uuid.UUID,
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    tenant_context: TenantContext = Depends(require_tenant_permission("customer.tickets.create")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    storage: StorageProvider = Depends(_get_storage),
) -> CustomerAttachmentRead:
    enforce_authenticated_rate_limit(
        request,
        db,
        settings,
        route_group="attachment_upload",
        user_id=tenant_context.actor_user_id,
        organization_id=tenant_context.organization_id,
        limit=settings.rate_limit_upload_requests,
        window_seconds=settings.rate_limit_upload_window_seconds,
    )
    response.headers["Cache-Control"] = "no-store"
    try:
        return upload_customer_ticket_attachment(
            db,
            tenant_context=tenant_context,
            ticket_id=ticket_id,
            raw_filename=file.filename,
            declared_content_type=file.content_type,
            file_obj=file.file,
            settings=settings,
            storage=storage,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@customer_router.get(
    "",
    response_model=list[CustomerAttachmentRead],
    status_code=status.HTTP_200_OK,
    summary="List customer-visible attachments for an authorized ticket",
)
def get_customer_ticket_attachments(
    ticket_id: uuid.UUID,
    response: Response,
    tenant_context: TenantContext = Depends(
        require_tenant_permission(
            "customer.tickets.read",
            "support.tickets.read",
            match=PermissionMatchMode.ANY,
        )
    ),
    db: Session = Depends(get_db),
) -> list[CustomerAttachmentRead]:
    response.headers["Cache-Control"] = "no-store"
    try:
        return list_customer_attachments_for_ticket(
            db,
            tenant_context=tenant_context,
            ticket_id=ticket_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@customer_router.get(
    "/{attachment_id}/download",
    status_code=status.HTTP_200_OK,
    summary="Download an authorized customer-visible ticket attachment",
)
def download_customer_ticket_attachment(
    ticket_id: uuid.UUID,
    attachment_id: uuid.UUID,
    tenant_context: TenantContext = Depends(
        require_tenant_permission(
            "customer.tickets.read",
            "support.tickets.read",
            match=PermissionMatchMode.ANY,
        )
    ),
    db: Session = Depends(get_db),
    storage: StorageProvider = Depends(_get_storage),
) -> StreamingResponse:
    try:
        attachment = prepare_customer_attachment_download(
            db,
            tenant_context=tenant_context,
            ticket_id=ticket_id,
            attachment_id=attachment_id,
        )
        stream = storage.open_stream(attachment.object_key)
    except (NotFoundError, StorageObjectNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attachment not found",
        ) from exc

    headers = build_safe_download_headers(
        display_filename=attachment.display_filename,
        content_type=attachment.content_type,
        size_bytes=attachment.size_bytes,
    )
    return StreamingResponse(stream, media_type=attachment.content_type, headers=headers)


@internal_router.get(
    "/attachments",
    response_model=list[InternalAttachmentRead],
    status_code=status.HTTP_200_OK,
    summary="List customer-visible attachments on an authorized internal ticket",
)
def get_internal_ticket_attachments(
    ticket_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[InternalAttachmentRead]:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    ticket, tenant_context = _resolve_internal_ticket_scope(
        ticket_id=ticket_id,
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    bind_tenant_context(tenant_context)
    try:
        return list_internal_ticket_customer_attachments(
            db,
            tenant_context=tenant_context,
            ticket=ticket,
        )
    finally:
        bind_tenant_context(None)


@internal_router.post(
    "/evidence/{evidence_id}/attachments",
    response_model=InternalAttachmentRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Upload an internal-only attachment to an authorized investigation evidence record",
)
def post_internal_evidence_attachment(
    ticket_id: uuid.UUID,
    evidence_id: uuid.UUID,
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    storage: StorageProvider = Depends(_get_storage),
) -> InternalAttachmentRead:
    enforce_authenticated_rate_limit(
        request,
        db,
        settings,
        route_group="attachment_upload",
        user_id=auth_context.user.id,
        limit=settings.rate_limit_upload_requests,
        window_seconds=settings.rate_limit_upload_window_seconds,
    )
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.manage",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    _require_internal_permission(
        "support.internal_notes.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    ticket, tenant_context = _resolve_internal_ticket_scope(
        ticket_id=ticket_id,
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    bind_tenant_context(tenant_context)
    try:
        return upload_internal_evidence_attachment(
            db,
            tenant_context=tenant_context,
            ticket=ticket,
            evidence_id=evidence_id,
            raw_filename=file.filename,
            declared_content_type=file.content_type,
            file_obj=file.file,
            settings=settings,
            storage=storage,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    finally:
        bind_tenant_context(None)


@internal_router.get(
    "/evidence/{evidence_id}/attachments",
    response_model=list[InternalAttachmentRead],
    status_code=status.HTTP_200_OK,
    summary="List internal attachments for an authorized investigation evidence record",
)
def get_internal_evidence_attachments(
    ticket_id: uuid.UUID,
    evidence_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[InternalAttachmentRead]:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.internal_notes.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    ticket, tenant_context = _resolve_internal_ticket_scope(
        ticket_id=ticket_id,
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    bind_tenant_context(tenant_context)
    try:
        return list_internal_attachments_for_evidence(
            db,
            tenant_context=tenant_context,
            ticket=ticket,
            evidence_id=evidence_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    finally:
        bind_tenant_context(None)


@internal_router.get(
    "/attachments/{attachment_id}",
    response_model=InternalAttachmentRead,
    status_code=status.HTTP_200_OK,
    summary="Retrieve metadata for an authorized internal or ticket attachment",
)
def get_internal_attachment(
    ticket_id: uuid.UUID,
    attachment_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> InternalAttachmentRead:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.internal_notes.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    ticket, tenant_context = _resolve_internal_ticket_scope(
        ticket_id=ticket_id,
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    bind_tenant_context(tenant_context)
    try:
        return get_internal_attachment_detail(
            db,
            tenant_context=tenant_context,
            ticket=ticket,
            attachment_id=attachment_id,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    finally:
        bind_tenant_context(None)


@internal_router.get(
    "/attachments/{attachment_id}/download",
    status_code=status.HTTP_200_OK,
    summary="Download an authorized internal or ticket attachment",
)
def download_internal_attachment(
    ticket_id: uuid.UUID,
    attachment_id: uuid.UUID,
    request: Request,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    storage: StorageProvider = Depends(_get_storage),
) -> StreamingResponse:
    _require_internal_permission(
        "support.internal_notes.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    ticket, tenant_context = _resolve_internal_ticket_scope(
        ticket_id=ticket_id,
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    bind_tenant_context(tenant_context)
    try:
        attachment = prepare_internal_attachment_download(
            db,
            tenant_context=tenant_context,
            ticket=ticket,
            attachment_id=attachment_id,
        )
        stream = storage.open_stream(attachment.object_key)
    except (NotFoundError, StorageObjectNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Attachment not found",
        ) from exc
    finally:
        bind_tenant_context(None)

    headers = build_safe_download_headers(
        display_filename=attachment.display_filename,
        content_type=attachment.content_type,
        size_bytes=attachment.size_bytes,
    )
    return StreamingResponse(stream, media_type=attachment.content_type, headers=headers)


@internal_router.delete(
    "/attachments/{attachment_id}",
    response_model=AttachmentDeleteResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf_for_session)],
    summary="Disable/delete an authorized internal attachment",
)
def delete_internal_ticket_attachment(
    ticket_id: uuid.UUID,
    attachment_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    storage: StorageProvider = Depends(_get_storage),
) -> AttachmentDeleteResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        "support.tickets.manage",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    _require_internal_permission(
        "support.internal_notes.read",
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    ticket, tenant_context = _resolve_internal_ticket_scope(
        ticket_id=ticket_id,
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
    )
    bind_tenant_context(tenant_context)
    try:
        return delete_internal_attachment(
            db,
            tenant_context=tenant_context,
            ticket=ticket,
            attachment_id=attachment_id,
            storage=storage,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    finally:
        bind_tenant_context(None)
