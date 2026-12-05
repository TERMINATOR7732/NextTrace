"""Internal and customer-facing endpoints for M10 Knowledge Base & Runbooks."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import (
    extract_client_ip,
    get_app_settings,
    get_db,
    require_csrf_for_session,
)
from app.authorization.dependencies import require_authenticated_user
from app.authorization.service import build_authorization_subject, record_authorization_denial
from app.core.config import Settings
from app.models.enums import (
    AccountType,
    KnowledgePublicationStatus,
    KnowledgeVisibility,
)
from app.schemas.knowledge import (
    ArticleCreateRequest,
    ArticleDetailResponse,
    ArticleDraftFromTicketRequest,
    ArticleDraftUpdateRequest,
    ArticleFeedbackRequest,
    ArticleFeedbackSummaryResponse,
    ArticleLinkRequest,
    ArticlePublishRequest,
    ArticleReviewDecisionRequest,
    ArticleSummaryResponse,
    ArticleSupersedeRequest,
    CustomerArticleDetailResponse,
    CustomerArticleSummaryResponse,
    RunbookCreateRequest,
    RunbookDetailResponse,
    RunbookDraftUpdateRequest,
    RunbookLinkRequest,
    RunbookSessionCancelRequest,
    RunbookSessionCompleteRequest,
    RunbookSessionResponse,
    RunbookSessionStartRequest,
    RunbookStepCompleteRequest,
    RunbookStepFailRequest,
    RunbookStepSkipRequest,
    RunbookStepValidateRequest,
    RunbookSummaryResponse,
    TicketKnowledgeSuggestionsResponse,
)
from app.security.tokens import hash_client_ip
from app.services.auth import AuthContext
from app.services.knowledge import (
    archive_article,
    archive_runbook,
    cancel_runbook_session,
    complete_runbook_session,
    complete_runbook_step,
    create_article,
    create_article_draft_from_ticket,
    create_runbook,
    fail_runbook_step,
    get_customer_article_detail,
    get_internal_article_detail,
    get_runbook_detail,
    get_runbook_session,
    get_ticket_knowledge_suggestions,
    link_article_resource,
    link_runbook_resource,
    list_runbook_sessions,
    list_runbooks,
    publish_article_revision,
    publish_runbook_revision,
    record_article_feedback,
    review_article_revision,
    review_runbook_revision,
    search_customer_articles,
    search_internal_articles,
    skip_runbook_step,
    start_runbook_session,
    submit_article_for_review,
    submit_runbook_for_review,
    supersede_article,
    unlink_article_resource,
    update_article_draft,
    update_runbook_draft,
    validate_runbook_step,
)
from app.tenancy.dependencies import require_tenant_permission
from app.tenancy.models import TenantContext

router = APIRouter(prefix="/internal", tags=["Internal Knowledge & Runbooks"])
customer_router = APIRouter(
    prefix="/organizations/{organization_id}/knowledge",
    tags=["Customer Knowledge Base"],
)


def _require_internal_permission(
    *,
    request: Request,
    auth_context: AuthContext,
    db: Session,
    settings: Settings,
    permission: str,
) -> None:
    if auth_context.user.account_type != AccountType.INTERNAL.value:
        ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
        record_authorization_denial(
            db,
            user_id=auth_context.user.id,
            session_id=auth_context.session.id,
            reason="internal_knowledge_requires_internal_account",
            client_ip_hash=ip_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )
    subject = build_authorization_subject(db, user=auth_context.user)
    if permission not in subject.global_permissions:
        ip_hash = hash_client_ip(extract_client_ip(request, settings), settings)
        record_authorization_denial(
            db,
            user_id=auth_context.user.id,
            session_id=auth_context.session.id,
            reason=f"missing_{permission}",
            client_ip_hash=ip_hash,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )


# ---------------------------------------------------------------------------
# Internal Knowledge Articles
# ---------------------------------------------------------------------------


@router.get("/knowledge/articles", response_model=list[ArticleSummaryResponse])
def get_internal_articles(
    request: Request,
    response: Response,
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    status_filter: KnowledgePublicationStatus | None = Query(default=None, alias="status"),
    visibility: KnowledgeVisibility | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[ArticleSummaryResponse]:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.read",
    )
    return search_internal_articles(
        db,
        user=auth_context.user,
        q=q,
        category=category,
        status_filter=status_filter,
        visibility=visibility,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/knowledge/articles",
    response_model=ArticleDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_article(
    payload: ArticleCreateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.manage",
    )
    return create_article(db, user=auth_context.user, payload=payload)


@router.get("/knowledge/articles/{article_id}", response_model=ArticleDetailResponse)
def get_internal_article(
    article_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.read",
    )
    return get_internal_article_detail(db, user=auth_context.user, article_id=article_id)


@router.patch(
    "/knowledge/articles/{article_id}",
    response_model=ArticleDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def patch_internal_article(
    article_id: uuid.UUID,
    payload: ArticleDraftUpdateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.manage",
    )
    return update_article_draft(
        db, user=auth_context.user, article_id=article_id, payload=payload
    )


@router.post(
    "/knowledge/articles/{article_id}/submit",
    response_model=ArticleDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_article_submit(
    article_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.manage",
    )
    return submit_article_for_review(db, user=auth_context.user, article_id=article_id)


@router.post(
    "/knowledge/articles/{article_id}/review",
    response_model=ArticleDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_article_review(
    article_id: uuid.UUID,
    payload: ArticleReviewDecisionRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.review",
    )
    return review_article_revision(
        db, user=auth_context.user, article_id=article_id, payload=payload
    )


@router.post(
    "/knowledge/articles/{article_id}/publish",
    response_model=ArticleDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_article_publish(
    article_id: uuid.UUID,
    payload: ArticlePublishRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.publish",
    )
    return publish_article_revision(
        db, user=auth_context.user, article_id=article_id, payload=payload
    )


@router.post(
    "/knowledge/articles/{article_id}/archive",
    response_model=ArticleDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_article_archive(
    article_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.publish",
    )
    return archive_article(db, user=auth_context.user, article_id=article_id)


@router.post(
    "/knowledge/articles/{article_id}/supersede",
    response_model=ArticleDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_article_supersede(
    article_id: uuid.UUID,
    payload: ArticleSupersedeRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.publish",
    )
    return supersede_article(
        db,
        user=auth_context.user,
        article_id=article_id,
        superseded_by_article_id=payload.superseded_by_article_id,
    )


@router.post(
    "/knowledge/articles/{article_id}/links",
    response_model=ArticleDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_article_link(
    article_id: uuid.UUID,
    payload: ArticleLinkRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.manage",
    )
    return link_article_resource(
        db, user=auth_context.user, article_id=article_id, payload=payload
    )


@router.delete(
    "/knowledge/articles/{article_id}/links/{target_type}/{target_id}",
    response_model=ArticleDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def delete_internal_article_link(
    article_id: uuid.UUID,
    target_type: str,
    target_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.manage",
    )
    return unlink_article_resource(
        db,
        user=auth_context.user,
        article_id=article_id,
        target_type=target_type,
        target_id=target_id,
    )


@router.post(
    "/knowledge/articles/{article_id}/feedback",
    response_model=ArticleFeedbackSummaryResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_article_feedback(
    article_id: uuid.UUID,
    payload: ArticleFeedbackRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleFeedbackSummaryResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.read",
    )
    return record_article_feedback(
        db, user=auth_context.user, article_id=article_id, payload=payload
    )


# ---------------------------------------------------------------------------
# Ticket Workspace Knowledge Integration
# ---------------------------------------------------------------------------


@router.get("/tickets/{ticket_id}/knowledge", response_model=TicketKnowledgeSuggestionsResponse)
def get_ticket_knowledge(
    ticket_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TicketKnowledgeSuggestionsResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.read",
    )
    return get_ticket_knowledge_suggestions(db, user=auth_context.user, ticket_id=ticket_id)


@router.post(
    "/tickets/{ticket_id}/knowledge/draft-article",
    response_model=ArticleDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_ticket_draft_article(
    ticket_id: uuid.UUID,
    payload: ArticleDraftFromTicketRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.knowledge.manage",
    )
    return create_article_draft_from_ticket(
        db, user=auth_context.user, ticket_id=ticket_id, payload=payload
    )


# ---------------------------------------------------------------------------
# Internal Runbooks & Execution Sessions
# ---------------------------------------------------------------------------


@router.get("/runbooks", response_model=list[RunbookSummaryResponse])
def get_internal_runbooks(
    request: Request,
    response: Response,
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[RunbookSummaryResponse]:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.read",
    )
    return list_runbooks(db, user=auth_context.user, q=q, category=category)


@router.post(
    "/runbooks",
    response_model=RunbookDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_runbook(
    payload: RunbookCreateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.manage",
    )
    return create_runbook(db, user=auth_context.user, payload=payload)


@router.get("/runbooks/{runbook_id}", response_model=RunbookDetailResponse)
def get_internal_runbook(
    runbook_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.read",
    )
    return get_runbook_detail(db, user=auth_context.user, runbook_id=runbook_id)


@router.patch(
    "/runbooks/{runbook_id}",
    response_model=RunbookDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def patch_internal_runbook(
    runbook_id: uuid.UUID,
    payload: RunbookDraftUpdateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.manage",
    )
    return update_runbook_draft(
        db, user=auth_context.user, runbook_id=runbook_id, payload=payload
    )


@router.post(
    "/runbooks/{runbook_id}/submit",
    response_model=RunbookDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_runbook_submit(
    runbook_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.manage",
    )
    return submit_runbook_for_review(db, user=auth_context.user, runbook_id=runbook_id)


@router.post(
    "/runbooks/{runbook_id}/review",
    response_model=RunbookDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_runbook_review(
    runbook_id: uuid.UUID,
    payload: ArticleReviewDecisionRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.review",
    )
    return review_runbook_revision(
        db, user=auth_context.user, runbook_id=runbook_id, payload=payload
    )


@router.post(
    "/runbooks/{runbook_id}/publish",
    response_model=RunbookDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_runbook_publish(
    runbook_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.review",
    )
    return publish_runbook_revision(db, user=auth_context.user, runbook_id=runbook_id)


@router.post(
    "/runbooks/{runbook_id}/archive",
    response_model=RunbookDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_runbook_archive(
    runbook_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.manage",
    )
    return archive_runbook(db, user=auth_context.user, runbook_id=runbook_id)


@router.post(
    "/runbooks/{runbook_id}/links",
    response_model=RunbookDetailResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_runbook_link(
    runbook_id: uuid.UUID,
    payload: RunbookLinkRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.manage",
    )
    return link_runbook_resource(
        db, user=auth_context.user, runbook_id=runbook_id, payload=payload
    )


@router.get("/runbooks/{runbook_id}/sessions", response_model=list[RunbookSessionResponse])
def get_internal_runbook_sessions(
    runbook_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[RunbookSessionResponse]:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.read",
    )
    return list_runbook_sessions(db, user=auth_context.user, runbook_id=runbook_id)


@router.post(
    "/runbooks/{runbook_id}/sessions",
    response_model=RunbookSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_internal_runbook_session_start(
    runbook_id: uuid.UUID,
    payload: RunbookSessionStartRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.execute",
    )
    return start_runbook_session(
        db, user=auth_context.user, runbook_id=runbook_id, payload=payload
    )


@router.get("/runbook-sessions/{session_id}", response_model=RunbookSessionResponse)
def get_internal_runbook_session(
    session_id: uuid.UUID,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.read",
    )
    return get_runbook_session(db, user=auth_context.user, session_id=session_id)


@router.post(
    "/runbook-sessions/{session_id}/steps/{step_order}/complete",
    response_model=RunbookSessionResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_runbook_step_complete(
    session_id: uuid.UUID,
    step_order: int,
    payload: RunbookStepCompleteRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.execute",
    )
    return complete_runbook_step(
        db,
        user=auth_context.user,
        session_id=session_id,
        step_order=step_order,
        payload=payload,
    )


@router.post(
    "/runbook-sessions/{session_id}/steps/{step_order}/validate",
    response_model=RunbookSessionResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_runbook_step_validate(
    session_id: uuid.UUID,
    step_order: int,
    payload: RunbookStepValidateRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.execute",
    )
    return validate_runbook_step(
        db,
        user=auth_context.user,
        session_id=session_id,
        step_order=step_order,
        payload=payload,
    )


@router.post(
    "/runbook-sessions/{session_id}/steps/{step_order}/skip",
    response_model=RunbookSessionResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_runbook_step_skip(
    session_id: uuid.UUID,
    step_order: int,
    payload: RunbookStepSkipRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.execute",
    )
    return skip_runbook_step(
        db,
        user=auth_context.user,
        session_id=session_id,
        step_order=step_order,
        payload=payload,
    )


@router.post(
    "/runbook-sessions/{session_id}/steps/{step_order}/fail",
    response_model=RunbookSessionResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_runbook_step_fail(
    session_id: uuid.UUID,
    step_order: int,
    payload: RunbookStepFailRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.execute",
    )
    return fail_runbook_step(
        db,
        user=auth_context.user,
        session_id=session_id,
        step_order=step_order,
        payload=payload,
    )


@router.post(
    "/runbook-sessions/{session_id}/cancel",
    response_model=RunbookSessionResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_runbook_session_cancel(
    session_id: uuid.UUID,
    payload: RunbookSessionCancelRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.execute",
    )
    return cancel_runbook_session(
        db, user=auth_context.user, session_id=session_id, payload=payload
    )


@router.post(
    "/runbook-sessions/{session_id}/complete",
    response_model=RunbookSessionResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_runbook_session_complete(
    session_id: uuid.UUID,
    payload: RunbookSessionCompleteRequest,
    request: Request,
    response: Response,
    auth_context: AuthContext = Depends(require_authenticated_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RunbookSessionResponse:
    response.headers["Cache-Control"] = "no-store"
    _require_internal_permission(
        request=request,
        auth_context=auth_context,
        db=db,
        settings=settings,
        permission="support.runbooks.execute",
    )
    return complete_runbook_session(
        db, user=auth_context.user, session_id=session_id, payload=payload
    )


# ---------------------------------------------------------------------------
# Customer Knowledge Base (Published CUSTOMER_VISIBLE Only)
# ---------------------------------------------------------------------------


@customer_router.get("/articles", response_model=list[CustomerArticleSummaryResponse])
def get_customer_articles(
    response: Response,
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    tenant_context: TenantContext = Depends(require_tenant_permission("customer.knowledge.read")),
    db: Session = Depends(get_db),
) -> list[CustomerArticleSummaryResponse]:
    response.headers["Cache-Control"] = "no-store"
    return search_customer_articles(
        db, tenant_context=tenant_context, q=q, category=category, limit=limit, offset=offset
    )


@customer_router.get("/articles/{article_id}", response_model=CustomerArticleDetailResponse)
def get_customer_article(
    article_id: uuid.UUID,
    response: Response,
    tenant_context: TenantContext = Depends(require_tenant_permission("customer.knowledge.read")),
    db: Session = Depends(get_db),
) -> CustomerArticleDetailResponse:
    response.headers["Cache-Control"] = "no-store"
    return get_customer_article_detail(
        db, tenant_context=tenant_context, article_id=article_id
    )


@customer_router.post(
    "/articles/{article_id}/feedback",
    response_model=ArticleFeedbackSummaryResponse,
    dependencies=[Depends(require_csrf_for_session)],
)
def post_customer_article_feedback(
    article_id: uuid.UUID,
    payload: ArticleFeedbackRequest,
    response: Response,
    tenant_context: TenantContext = Depends(require_tenant_permission("customer.knowledge.read")),
    db: Session = Depends(get_db),
) -> ArticleFeedbackSummaryResponse:
    response.headers["Cache-Control"] = "no-store"
    get_customer_article_detail(db, tenant_context=tenant_context, article_id=article_id)
    user = db.get(
        # Fetch actor ORM user for feedback persistence
        __import__("app.models.user", fromlist=["User"]).User,
        tenant_context.actor_user_id,
    )
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return record_article_feedback(
        db,
        user=user,
        article_id=article_id,
        payload=payload,
        organization_id=tenant_context.organization_id,
    )
