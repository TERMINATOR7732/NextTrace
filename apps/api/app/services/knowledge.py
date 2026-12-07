"""Services for M10 Knowledge Base & Runbook Management."""

from __future__ import annotations

import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.logging import redact_sensitive_text
from app.models.enums import (
    KnowledgeEventType,
    KnowledgePublicationStatus,
    KnowledgeVisibility,
    RunbookSessionStatus,
    RunbookStepExecutionStatus,
    RunbookStepType,
    TicketStatus,
)
from app.models.incident import Incident, Problem
from app.models.knowledge import (
    KnowledgeArticle,
    KnowledgeArticleEvent,
    KnowledgeArticleFeedback,
    KnowledgeArticleLink,
    KnowledgeArticleRevision,
    Runbook,
    RunbookEvent,
    RunbookExecutionSession,
    RunbookLink,
    RunbookRevision,
    RunbookStep,
    RunbookStepExecution,
)
from app.models.organization import Organization
from app.models.ticket import InvestigationEvidence
from app.models.user import User
from app.schemas.knowledge import (
    ArticleCreateRequest,
    ArticleDetailResponse,
    ArticleDraftFromTicketRequest,
    ArticleDraftUpdateRequest,
    ArticleEventResponse,
    ArticleFeedbackRequest,
    ArticleFeedbackSummaryResponse,
    ArticleLinkRequest,
    ArticleLinkResponse,
    ArticlePublishRequest,
    ArticleReviewDecisionRequest,
    ArticleRevisionResponse,
    ArticleSummaryResponse,
    CustomerArticleDetailResponse,
    CustomerArticleSummaryResponse,
    KnowledgeSuggestionItem,
    RunbookCreateRequest,
    RunbookDetailResponse,
    RunbookDraftUpdateRequest,
    RunbookLinkRequest,
    RunbookRevisionResponse,
    RunbookSessionCancelRequest,
    RunbookSessionCompleteRequest,
    RunbookSessionResponse,
    RunbookSessionStartRequest,
    RunbookStepCompleteRequest,
    RunbookStepExecutionResponse,
    RunbookStepFailRequest,
    RunbookStepInput,
    RunbookStepResponse,
    RunbookStepSkipRequest,
    RunbookStepValidateRequest,
    RunbookSummaryResponse,
    TicketKnowledgeSuggestionsResponse,
)
from app.services.internal_ticket import (
    list_authorized_support_organization_ids,
    resolve_ticket_in_authorized_scope,
)
from app.services.notification import emit_knowledge_review_requested
from app.tenancy.models import TenantContext


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _generate_ref(prefix: str) -> str:
    return f"{prefix}-{_utc_now().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"


def _clean_tags(tags: list[str]) -> list[str]:
    seen: list[str] = []
    for raw in tags:
        cleaned = raw.strip().lower()
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return seen


def _validate_step_orders(steps: list[RunbookStepInput]) -> list[RunbookStepInput]:
    ordered = sorted(steps, key=lambda s: s.step_order)
    expected = list(range(1, len(ordered) + 1))
    if [s.step_order for s in ordered] != expected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Runbook step_order values must be sequential starting at 1.",
        )
    return ordered


def _record_article_event(
    db: Session,
    *,
    article_id: uuid.UUID,
    revision_id: uuid.UUID | None,
    actor_user_id: uuid.UUID | None,
    event_type: KnowledgeEventType,
    summary: str,
    metadata: dict[str, object] | None = None,
) -> None:
    db.add(
        KnowledgeArticleEvent(
            article_id=article_id,
            revision_id=revision_id,
            actor_user_id=actor_user_id,
            event_type=event_type.value,
            summary=summary[:255],
            metadata_json=metadata or {},
        )
    )


def _record_runbook_event(
    db: Session,
    *,
    runbook_id: uuid.UUID,
    revision_id: uuid.UUID | None,
    actor_user_id: uuid.UUID | None,
    event_type: KnowledgeEventType,
    summary: str,
    metadata: dict[str, object] | None = None,
) -> None:
    db.add(
        RunbookEvent(
            runbook_id=runbook_id,
            revision_id=revision_id,
            actor_user_id=actor_user_id,
            event_type=event_type.value,
            summary=summary[:255],
            metadata_json=metadata or {},
        )
    )


def _get_authorized_article(
    db: Session, *, user: User, article_id: uuid.UUID
) -> tuple[KnowledgeArticle, set[uuid.UUID]]:
    article = db.scalar(
        select(KnowledgeArticle)
        .options(
            selectinload(KnowledgeArticle.revisions).selectinload(KnowledgeArticleRevision.author),
            selectinload(KnowledgeArticle.revisions).selectinload(
                KnowledgeArticleRevision.reviewer
            ),
        )
        .where(KnowledgeArticle.id == article_id)
    )
    if article is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found.")
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    if (
        article.visibility == KnowledgeVisibility.ORGANIZATION_RESTRICTED.value
        and article.organization_id not in authorized_orgs
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found.")
    return article, authorized_orgs


def _feedback_summary(db: Session, article_id: uuid.UUID) -> ArticleFeedbackSummaryResponse:
    rows = db.scalars(
        select(KnowledgeArticleFeedback).where(KnowledgeArticleFeedback.article_id == article_id)
    ).all()
    return ArticleFeedbackSummaryResponse(
        helpful_count=sum(1 for r in rows if r.is_helpful),
        not_helpful_count=sum(1 for r in rows if not r.is_helpful),
        outdated_report_count=sum(1 for r in rows if r.is_outdated_report),
        incorrect_report_count=sum(1 for r in rows if r.is_incorrect_report),
    )


def _serialize_article_summary(article: KnowledgeArticle) -> ArticleSummaryResponse:
    revisions = sorted(article.revisions, key=lambda r: r.version_number)
    latest = revisions[-1]
    pub_rev = next(
        (r for r in revisions if r.id == article.current_published_revision_id),
        None,
    )
    now = _utc_now()
    due_at = article.next_review_due_at
    is_overdue = bool(
        due_at is not None
        and due_at.replace(tzinfo=UTC if due_at.tzinfo is None else due_at.tzinfo) < now
    )
    return ArticleSummaryResponse(
        id=article.id,
        reference=article.reference,
        article_type=article.article_type,
        category=article.category,
        product_service=article.product_service,
        visibility=article.visibility,
        organization_id=article.organization_id,
        is_archived=article.is_archived,
        superseded_by_article_id=article.superseded_by_article_id,
        latest_version_number=latest.version_number,
        latest_status=latest.status,
        title=latest.title,
        summary=latest.summary,
        tags=list(latest.tags_json or []),
        published_version_number=pub_rev.version_number if pub_rev else None,
        last_reviewed_at=article.last_reviewed_at,
        next_review_due_at=article.next_review_due_at,
        is_review_overdue=is_overdue,
        updated_at=article.updated_at,
    )


def build_article_detail(
    db: Session, *, article: KnowledgeArticle, authorized_orgs: set[uuid.UUID]
) -> ArticleDetailResponse:
    summary = _serialize_article_summary(article)
    revisions = sorted(article.revisions, key=lambda r: r.version_number, reverse=True)
    events = db.scalars(
        select(KnowledgeArticleEvent)
        .options(selectinload(KnowledgeArticleEvent.actor))
        .where(KnowledgeArticleEvent.article_id == article.id)
        .order_by(KnowledgeArticleEvent.created_at.desc())
    ).all()
    links = db.scalars(
        select(KnowledgeArticleLink)
        .where(
            KnowledgeArticleLink.article_id == article.id,
            or_(
                KnowledgeArticleLink.organization_id.is_(None),
                KnowledgeArticleLink.organization_id.in_(authorized_orgs)
                if authorized_orgs
                else KnowledgeArticleLink.organization_id.is_(None),
            ),
        )
        .order_by(KnowledgeArticleLink.created_at.asc())
    ).all()
    return ArticleDetailResponse(
        **summary.model_dump(),
        current_published_revision_id=article.current_published_revision_id,
        revisions=[
            ArticleRevisionResponse(
                id=rev.id,
                article_id=rev.article_id,
                version_number=rev.version_number,
                title=rev.title,
                summary=rev.summary,
                body=rev.body,
                tags=list(rev.tags_json or []),
                status=KnowledgePublicationStatus(rev.status),
                is_immutable=rev.is_immutable,
                author_user_id=rev.author_user_id,
                author_name=rev.author.display_name if rev.author else None,
                reviewer_user_id=rev.reviewer_user_id,
                reviewer_name=rev.reviewer.display_name if rev.reviewer else None,
                review_notes=rev.review_notes,
                submitted_at=rev.submitted_at,
                reviewed_at=rev.reviewed_at,
                published_at=rev.published_at,
                source_ticket_id=rev.source_ticket_id,
                created_at=rev.created_at,
                updated_at=rev.updated_at,
            )
            for rev in revisions
        ],
        events=[
            ArticleEventResponse(
                id=ev.id,
                article_id=ev.article_id,
                revision_id=ev.revision_id,
                actor_user_id=ev.actor_user_id,
                actor_name=ev.actor.display_name if ev.actor else None,
                event_type=ev.event_type,
                summary=ev.summary,
                metadata_json=ev.metadata_json or {},
                created_at=ev.created_at,
            )
            for ev in events
        ],
        links=[
            ArticleLinkResponse(
                id=lnk.id,
                article_id=lnk.article_id,
                target_type=lnk.target_type,
                target_id=lnk.target_id,
                organization_id=lnk.organization_id,
                relationship_kind=lnk.relationship_kind,
                created_at=lnk.created_at,
            )
            for lnk in links
        ],
        feedback_summary=_feedback_summary(db, article.id),
    )


def create_article(
    db: Session,
    *,
    user: User,
    payload: ArticleCreateRequest,
    source_ticket_id: uuid.UUID | None = None,
) -> ArticleDetailResponse:
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    if payload.visibility == KnowledgeVisibility.ORGANIZATION_RESTRICTED:
        if payload.organization_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="organization_id is required for organization_restricted articles.",
            )
        if payload.organization_id not in authorized_orgs:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found in authorized scope.",
            )
        org = db.get(Organization, payload.organization_id)
        if org is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Organization not found.",
            )
    elif payload.organization_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="organization_id is only permitted for organization_restricted articles.",
        )

    article = KnowledgeArticle(
        reference=_generate_ref("KB"),
        article_type=payload.article_type.value,
        category=payload.category.strip(),
        product_service=payload.product_service.strip() if payload.product_service else None,
        visibility=payload.visibility.value,
        organization_id=payload.organization_id,
        created_by_user_id=user.id,
    )
    db.add(article)
    db.flush()

    rev = KnowledgeArticleRevision(
        article_id=article.id,
        version_number=1,
        title=payload.title.strip(),
        summary=payload.summary.strip(),
        body=payload.body.strip(),
        tags_json=_clean_tags(payload.tags),
        status=KnowledgePublicationStatus.DRAFT.value,
        is_immutable=False,
        author_user_id=user.id,
        source_ticket_id=source_ticket_id,
    )
    db.add(rev)
    db.flush()

    _record_article_event(
        db,
        article_id=article.id,
        revision_id=rev.id,
        actor_user_id=user.id,
        event_type=KnowledgeEventType.CREATED,
        summary=f"Created article {article.reference} v1 (draft)",
    )
    db.commit()
    db.expire_all()
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article.id)
    return build_article_detail(db, article=article, authorized_orgs=authorized_orgs)


def search_internal_articles(
    db: Session,
    *,
    user: User,
    q: str | None = None,
    category: str | None = None,
    status_filter: KnowledgePublicationStatus | None = None,
    visibility: KnowledgeVisibility | None = None,
    limit: int = 25,
    offset: int = 0,
) -> list[ArticleSummaryResponse]:
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    stmt = select(KnowledgeArticle).options(selectinload(KnowledgeArticle.revisions))
    if category:
        stmt = stmt.where(KnowledgeArticle.category == category.strip())
    if visibility:
        stmt = stmt.where(KnowledgeArticle.visibility == visibility.value)
    articles = list(db.scalars(stmt.order_by(KnowledgeArticle.updated_at.desc())).all())

    terms = [t.lower() for t in re.split(r"\s+", (q or "").strip()) if t]
    scored: list[tuple[int, KnowledgeArticle]] = []
    for art in articles:
        if (
            art.visibility == KnowledgeVisibility.ORGANIZATION_RESTRICTED.value
            and art.organization_id not in authorized_orgs
        ):
            continue
        revisions = sorted(art.revisions, key=lambda r: r.version_number)
        if not revisions:
            continue
        latest = revisions[-1]
        if status_filter and latest.status != status_filter.value:
            continue
        if not terms:
            scored.append((1, art))
            continue
        score = 0
        ref_l = art.reference.lower()
        title_l = latest.title.lower()
        summary_l = latest.summary.lower()
        body_l = latest.body.lower()
        tags_l = " ".join(latest.tags_json or []).lower()
        prod_l = (art.product_service or "").lower()
        cat_l = art.category.lower()
        for term in terms:
            if term == ref_l or term in ref_l:
                score += 50
            if term in title_l:
                score += 20
            if term in tags_l or term in prod_l or term in cat_l:
                score += 12
            if term in summary_l:
                score += 8
            if term in body_l:
                score += 4
        if score > 0:
            scored.append((score, art))

    scored.sort(key=lambda item: (item[0], item[1].updated_at), reverse=True)
    paged = [item[1] for item in scored[offset : offset + limit]]
    return [_serialize_article_summary(art) for art in paged]


def get_internal_article_detail(
    db: Session, *, user: User, article_id: uuid.UUID
) -> ArticleDetailResponse:
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article_id)
    return build_article_detail(db, article=article, authorized_orgs=authorized_orgs)


def update_article_draft(
    db: Session,
    *,
    user: User,
    article_id: uuid.UUID,
    payload: ArticleDraftUpdateRequest,
) -> ArticleDetailResponse:
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article_id)
    if article.is_archived:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Archived articles cannot be edited.",
        )

    revisions = sorted(article.revisions, key=lambda r: r.version_number)
    latest = revisions[-1]
    if payload.category is not None:
        article.category = payload.category.strip()
    if payload.product_service is not None:
        article.product_service = payload.product_service.strip() or None

    if latest.status == KnowledgePublicationStatus.DRAFT.value:
        if latest.is_immutable:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Immutable revision cannot be modified.",
            )
        latest.status = KnowledgePublicationStatus.DRAFT.value
        if payload.title is not None:
            latest.title = payload.title.strip()
        if payload.summary is not None:
            latest.summary = payload.summary.strip()
        if payload.body is not None:
            latest.body = payload.body.strip()
        if payload.tags is not None:
            latest.tags_json = _clean_tags(payload.tags)
        _record_article_event(
            db,
            article_id=article.id,
            revision_id=latest.id,
            actor_user_id=user.id,
            event_type=KnowledgeEventType.UPDATED,
            summary=f"Updated draft v{latest.version_number}",
        )
    elif latest.status in {
        KnowledgePublicationStatus.PUBLISHED.value,
        KnowledgePublicationStatus.SUPERSEDED.value,
    }:
        new_rev = KnowledgeArticleRevision(
            article_id=article.id,
            version_number=latest.version_number + 1,
            title=payload.title.strip() if payload.title is not None else latest.title,
            summary=payload.summary.strip() if payload.summary is not None else latest.summary,
            body=payload.body.strip() if payload.body is not None else latest.body,
            tags_json=_clean_tags(payload.tags)
            if payload.tags is not None
            else list(latest.tags_json or []),
            status=KnowledgePublicationStatus.DRAFT.value,
            is_immutable=False,
            author_user_id=user.id,
        )
        db.add(new_rev)
        db.flush()
        _record_article_event(
            db,
            article_id=article.id,
            revision_id=new_rev.id,
            actor_user_id=user.id,
            event_type=KnowledgeEventType.REVISION_CREATED,
            summary=f"Created new draft revision v{new_rev.version_number}",
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Revision is currently in review or approved and cannot be edited directly.",
        )

    db.commit()
    db.expire_all()
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article.id)
    return build_article_detail(db, article=article, authorized_orgs=authorized_orgs)


def submit_article_for_review(
    db: Session, *, user: User, article_id: uuid.UUID
) -> ArticleDetailResponse:
    article, _ = _get_authorized_article(db, user=user, article_id=article_id)
    latest = sorted(article.revisions, key=lambda r: r.version_number)[-1]
    if latest.status != KnowledgePublicationStatus.DRAFT.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft revisions can be submitted for review.",
        )
    latest.status = KnowledgePublicationStatus.IN_REVIEW.value
    latest.submitted_at = _utc_now()
    _record_article_event(
        db,
        article_id=article.id,
        revision_id=latest.id,
        actor_user_id=user.id,
        event_type=KnowledgeEventType.SUBMITTED,
        summary=f"Submitted v{latest.version_number} for review",
    )
    emit_knowledge_review_requested(
        db,
        resource_type="knowledge_article",
        resource_id=article.id,
        reference=article.reference,
        organization_id=article.organization_id,
        submitter_id=user.id,
        revision_number=latest.version_number,
    )
    db.commit()
    db.expire_all()
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article.id)
    return build_article_detail(db, article=article, authorized_orgs=authorized_orgs)


def review_article_revision(
    db: Session,
    *,
    user: User,
    article_id: uuid.UUID,
    payload: ArticleReviewDecisionRequest,
) -> ArticleDetailResponse:
    article, _ = _get_authorized_article(db, user=user, article_id=article_id)
    latest = sorted(article.revisions, key=lambda r: r.version_number)[-1]
    if latest.status != KnowledgePublicationStatus.IN_REVIEW.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only revisions in review can be approved or rejected.",
        )
    if payload.decision == "approved" and latest.author_user_id == user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authors cannot self-approve their own article revision.",
        )
    latest.status = (
        KnowledgePublicationStatus.APPROVED.value
        if payload.decision == "approved"
        else KnowledgePublicationStatus.DRAFT.value
    )
    latest.reviewer_user_id = user.id
    latest.reviewed_at = _utc_now()
    latest.review_notes = payload.review_notes
    _record_article_event(
        db,
        article_id=article.id,
        revision_id=latest.id,
        actor_user_id=user.id,
        event_type=(
            KnowledgeEventType.APPROVED
            if payload.decision == "approved"
            else KnowledgeEventType.REJECTED
        ),
        summary=f"Revision v{latest.version_number} {payload.decision}",
    )
    db.commit()
    db.expire_all()
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article.id)
    return build_article_detail(db, article=article, authorized_orgs=authorized_orgs)


def publish_article_revision(
    db: Session,
    *,
    user: User,
    article_id: uuid.UUID,
    payload: ArticlePublishRequest,
) -> ArticleDetailResponse:
    article, _ = _get_authorized_article(db, user=user, article_id=article_id)
    revisions = sorted(article.revisions, key=lambda r: r.version_number)
    latest = revisions[-1]
    if latest.status != KnowledgePublicationStatus.APPROVED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Article revision must be approved before publishing.",
        )
    if (
        article.visibility == KnowledgeVisibility.CUSTOMER_VISIBLE.value
        and not payload.confirm_customer_visible
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit customer-visible confirmation is required to publish.",
        )
    now = _utc_now()
    for rev in revisions:
        if rev.id != latest.id and rev.status == KnowledgePublicationStatus.PUBLISHED.value:
            rev.status = KnowledgePublicationStatus.SUPERSEDED.value
            rev.is_immutable = True

    latest.status = KnowledgePublicationStatus.PUBLISHED.value
    latest.is_immutable = True
    latest.published_at = now
    latest.published_by_user_id = user.id
    article.current_published_revision_id = latest.id
    article.last_reviewed_at = now
    article.next_review_due_at = now + timedelta(days=90)

    _record_article_event(
        db,
        article_id=article.id,
        revision_id=latest.id,
        actor_user_id=user.id,
        event_type=KnowledgeEventType.PUBLISHED,
        summary=f"Published v{latest.version_number} ({article.visibility})",
    )
    db.commit()
    db.expire_all()
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article.id)
    return build_article_detail(db, article=article, authorized_orgs=authorized_orgs)


def archive_article(
    db: Session, *, user: User, article_id: uuid.UUID
) -> ArticleDetailResponse:
    article, _ = _get_authorized_article(db, user=user, article_id=article_id)
    article.is_archived = True
    for rev in article.revisions:
        if rev.status == KnowledgePublicationStatus.PUBLISHED.value:
            rev.status = KnowledgePublicationStatus.ARCHIVED.value
            rev.is_immutable = True
    article.current_published_revision_id = None
    _record_article_event(
        db,
        article_id=article.id,
        revision_id=None,
        actor_user_id=user.id,
        event_type=KnowledgeEventType.ARCHIVED,
        summary=f"Archived article {article.reference}",
    )
    db.commit()
    db.expire_all()
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article.id)
    return build_article_detail(db, article=article, authorized_orgs=authorized_orgs)


def supersede_article(
    db: Session,
    *,
    user: User,
    article_id: uuid.UUID,
    superseded_by_article_id: uuid.UUID,
) -> ArticleDetailResponse:
    if article_id == superseded_by_article_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An article cannot supersede itself.",
        )
    article, _ = _get_authorized_article(db, user=user, article_id=article_id)
    replacement, _ = _get_authorized_article(db, user=user, article_id=superseded_by_article_id)
    article.superseded_by_article_id = replacement.id
    for rev in article.revisions:
        if rev.status == KnowledgePublicationStatus.PUBLISHED.value:
            rev.status = KnowledgePublicationStatus.SUPERSEDED.value
            rev.is_immutable = True
    article.current_published_revision_id = None
    _record_article_event(
        db,
        article_id=article.id,
        revision_id=None,
        actor_user_id=user.id,
        event_type=KnowledgeEventType.SUPERSEDED,
        summary=f"Superseded by {replacement.reference}",
        metadata={"superseded_by_article_id": str(replacement.id)},
    )
    db.commit()
    db.expire_all()
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article.id)
    return build_article_detail(db, article=article, authorized_orgs=authorized_orgs)


def link_article_resource(
    db: Session,
    *,
    user: User,
    article_id: uuid.UUID,
    payload: ArticleLinkRequest,
) -> ArticleDetailResponse:
    article, _ = _get_authorized_article(db, user=user, article_id=article_id)
    org_id: uuid.UUID | None = None
    if payload.target_type == "ticket":
        _, ticket = resolve_ticket_in_authorized_scope(
            db, user=user, ticket_id=payload.target_id
        )
        org_id = ticket.organization_id
    elif payload.target_type == "incident":
        if db.get(Incident, payload.target_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    elif payload.target_type == "problem":
        if db.get(Problem, payload.target_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found.")
    elif payload.target_type == "article":
        if payload.target_id == article.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot link an article to itself.",
            )
        _get_authorized_article(db, user=user, article_id=payload.target_id)

    existing = db.scalar(
        select(KnowledgeArticleLink).where(
            KnowledgeArticleLink.article_id == article.id,
            KnowledgeArticleLink.target_type == payload.target_type,
            KnowledgeArticleLink.target_id == payload.target_id,
        )
    )
    if existing is None:
        db.add(
            KnowledgeArticleLink(
                article_id=article.id,
                target_type=payload.target_type,
                target_id=payload.target_id,
                organization_id=org_id,
                relationship_kind=payload.relationship_kind,
                linked_by_user_id=user.id,
            )
        )
        _record_article_event(
            db,
            article_id=article.id,
            revision_id=None,
            actor_user_id=user.id,
            event_type=KnowledgeEventType.LINKED,
            summary=f"Linked {payload.target_type} {payload.target_id}",
        )
        db.commit()
    db.expire_all()
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article.id)
    return build_article_detail(db, article=article, authorized_orgs=authorized_orgs)


def unlink_article_resource(
    db: Session,
    *,
    user: User,
    article_id: uuid.UUID,
    target_type: str,
    target_id: uuid.UUID,
) -> ArticleDetailResponse:
    article, _ = _get_authorized_article(db, user=user, article_id=article_id)
    if target_type == "ticket":
        resolve_ticket_in_authorized_scope(db, user=user, ticket_id=target_id)
    link = db.scalar(
        select(KnowledgeArticleLink).where(
            KnowledgeArticleLink.article_id == article.id,
            KnowledgeArticleLink.target_type == target_type,
            KnowledgeArticleLink.target_id == target_id,
        )
    )
    if link is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link not found.")
    db.delete(link)
    _record_article_event(
        db,
        article_id=article.id,
        revision_id=None,
        actor_user_id=user.id,
        event_type=KnowledgeEventType.UNLINKED,
        summary=f"Unlinked {target_type} {target_id}",
    )
    db.commit()
    db.expire_all()
    article, authorized_orgs = _get_authorized_article(db, user=user, article_id=article.id)
    return build_article_detail(db, article=article, authorized_orgs=authorized_orgs)


def record_article_feedback(
    db: Session,
    *,
    user: User,
    article_id: uuid.UUID,
    payload: ArticleFeedbackRequest,
    organization_id: uuid.UUID | None = None,
) -> ArticleFeedbackSummaryResponse:
    article = db.get(KnowledgeArticle, article_id)
    if article is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found.")
    rev_id = article.current_published_revision_id
    if rev_id is None:
        latest = db.scalar(
            select(KnowledgeArticleRevision)
            .where(KnowledgeArticleRevision.article_id == article.id)
            .order_by(KnowledgeArticleRevision.version_number.desc())
        )
        if latest is None or user.account_type != "internal":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found.")
        rev_id = latest.id

    existing = db.scalar(
        select(KnowledgeArticleFeedback).where(
            KnowledgeArticleFeedback.revision_id == rev_id,
            KnowledgeArticleFeedback.user_id == user.id,
        )
    )
    if existing is None:
        db.add(
            KnowledgeArticleFeedback(
                article_id=article.id,
                revision_id=rev_id,
                user_id=user.id,
                organization_id=organization_id,
                is_helpful=payload.is_helpful,
                reason=payload.reason,
                is_outdated_report=payload.is_outdated_report,
                is_incorrect_report=payload.is_incorrect_report,
                report_details=payload.report_details,
            )
        )
    else:
        existing.is_helpful = payload.is_helpful
        existing.reason = payload.reason
        existing.is_outdated_report = payload.is_outdated_report
        existing.is_incorrect_report = payload.is_incorrect_report
        existing.report_details = payload.report_details

    event_type = (
        KnowledgeEventType.OUTDATED_REPORTED
        if (payload.is_outdated_report or payload.is_incorrect_report)
        else KnowledgeEventType.FEEDBACK_RECORDED
    )
    _record_article_event(
        db,
        article_id=article.id,
        revision_id=rev_id,
        actor_user_id=user.id,
        event_type=event_type,
        summary=(
            "Outdated/incorrect content reported"
            if event_type == KnowledgeEventType.OUTDATED_REPORTED
            else f"Feedback recorded (helpful={payload.is_helpful})"
        ),
    )
    db.commit()
    return _feedback_summary(db, article.id)


def create_article_draft_from_ticket(
    db: Session,
    *,
    user: User,
    ticket_id: uuid.UUID,
    payload: ArticleDraftFromTicketRequest,
) -> ArticleDetailResponse:
    _, ticket = resolve_ticket_in_authorized_scope(db, user=user, ticket_id=ticket_id)
    if ticket.status not in {TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Articles can only be drafted from resolved or closed tickets.",
        )

    evidence_blocks: list[str] = []
    for ev_id in dict.fromkeys(payload.evidence_ids):
        ev = db.scalar(
            select(InvestigationEvidence).where(
                InvestigationEvidence.id == ev_id,
                InvestigationEvidence.ticket_id == ticket.id,
                InvestigationEvidence.organization_id == ticket.organization_id,
            )
        )
        if ev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Selected evidence item was not found on this ticket.",
            )
        redacted_content = redact_sensitive_text(ev.content)
        evidence_blocks.append(f"### {redact_sensitive_text(ev.title)}\n{redacted_content}")

    body_parts = [redact_sensitive_text(payload.resolution_summary.strip())]
    if evidence_blocks:
        body_parts.append("## Sanitized Supporting Evidence\n" + "\n\n".join(evidence_blocks))

    org_id = (
        ticket.organization_id
        if payload.visibility == KnowledgeVisibility.ORGANIZATION_RESTRICTED
        else None
    )
    article_req = ArticleCreateRequest(
        title=redact_sensitive_text(payload.title.strip()),
        summary=redact_sensitive_text(payload.summary.strip()),
        body="\n\n".join(body_parts),
        article_type=payload.article_type,
        category=payload.category,
        product_service=ticket.product_service,
        tags=payload.tags,
        visibility=payload.visibility,
        organization_id=org_id,
    )
    detail = create_article(db, user=user, payload=article_req, source_ticket_id=ticket.id)
    db.add(
        KnowledgeArticleLink(
            article_id=detail.id,
            target_type="ticket",
            target_id=ticket.id,
            organization_id=ticket.organization_id,
            relationship_kind="created_from_resolution",
            linked_by_user_id=user.id,
        )
    )
    db.commit()
    return get_internal_article_detail(db, user=user, article_id=detail.id)


# ---------------------------------------------------------------------------
# Customer Knowledge Base (Strictly Published CUSTOMER_VISIBLE Only)
# ---------------------------------------------------------------------------


def search_customer_articles(
    db: Session,
    *,
    tenant_context: TenantContext,
    q: str | None = None,
    category: str | None = None,
    limit: int = 25,
    offset: int = 0,
) -> list[CustomerArticleSummaryResponse]:
    _ = tenant_context  # Verified customer org context enforced by dependency
    stmt = (
        select(KnowledgeArticle)
        .options(selectinload(KnowledgeArticle.revisions))
        .where(
            KnowledgeArticle.visibility == KnowledgeVisibility.CUSTOMER_VISIBLE.value,
            KnowledgeArticle.is_archived.is_(False),
            KnowledgeArticle.current_published_revision_id.is_not(None),
        )
    )
    if category:
        stmt = stmt.where(KnowledgeArticle.category == category.strip())
    articles = list(db.scalars(stmt.order_by(KnowledgeArticle.updated_at.desc())).all())

    terms = [t.lower() for t in re.split(r"\s+", (q or "").strip()) if t]
    matches: list[tuple[int, KnowledgeArticle, KnowledgeArticleRevision]] = []
    for art in articles:
        pub = next(
            (
                r
                for r in art.revisions
                if r.id == art.current_published_revision_id
                and r.status == KnowledgePublicationStatus.PUBLISHED.value
            ),
            None,
        )
        if pub is None:
            continue
        if not terms:
            matches.append((1, art, pub))
            continue
        score = 0
        hay_title = pub.title.lower()
        hay_sum = pub.summary.lower()
        hay_body = pub.body.lower()
        hay_tags = " ".join(pub.tags_json or []).lower()
        for term in terms:
            if term in art.reference.lower():
                score += 50
            if term in hay_title:
                score += 20
            if term in hay_tags or term in art.category.lower():
                score += 12
            if term in hay_sum:
                score += 8
            if term in hay_body:
                score += 4
        if score > 0:
            matches.append((score, art, pub))

    matches.sort(key=lambda item: (item[0], item[1].updated_at), reverse=True)
    return [
        CustomerArticleSummaryResponse(
            id=art.id,
            reference=art.reference,
            article_type=art.article_type,
            category=art.category,
            product_service=art.product_service,
            version_number=pub.version_number,
            revision_id=pub.id,
            title=pub.title,
            summary=pub.summary,
            tags=list(pub.tags_json or []),
            published_at=pub.published_at,
        )
        for _, art, pub in matches[offset : offset + limit]
    ]


def get_customer_article_detail(
    db: Session,
    *,
    tenant_context: TenantContext,
    article_id: uuid.UUID,
) -> CustomerArticleDetailResponse:
    _ = tenant_context
    art = db.scalar(
        select(KnowledgeArticle)
        .options(selectinload(KnowledgeArticle.revisions))
        .where(
            KnowledgeArticle.id == article_id,
            KnowledgeArticle.visibility == KnowledgeVisibility.CUSTOMER_VISIBLE.value,
            KnowledgeArticle.is_archived.is_(False),
            KnowledgeArticle.current_published_revision_id.is_not(None),
        )
    )
    if art is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found.")
    pub = next(
        (
            r
            for r in art.revisions
            if r.id == art.current_published_revision_id
            and r.status == KnowledgePublicationStatus.PUBLISHED.value
        ),
        None,
    )
    if pub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Article not found.")
    fb = _feedback_summary(db, art.id)
    return CustomerArticleDetailResponse(
        id=art.id,
        reference=art.reference,
        article_type=art.article_type,
        category=art.category,
        product_service=art.product_service,
        version_number=pub.version_number,
        revision_id=pub.id,
        title=pub.title,
        summary=pub.summary,
        body=pub.body,
        tags=list(pub.tags_json or []),
        published_at=pub.published_at,
        helpful_count=fb.helpful_count,
        not_helpful_count=fb.not_helpful_count,
    )


# ---------------------------------------------------------------------------
# Runbook Management
# ---------------------------------------------------------------------------


def _get_authorized_runbook(
    db: Session, *, user: User, runbook_id: uuid.UUID
) -> tuple[Runbook, set[uuid.UUID]]:
    rb = db.scalar(
        select(Runbook)
        .options(
            selectinload(Runbook.revisions).selectinload(RunbookRevision.steps),
            selectinload(Runbook.revisions).selectinload(RunbookRevision.author),
            selectinload(Runbook.revisions).selectinload(RunbookRevision.reviewer),
        )
        .where(Runbook.id == runbook_id)
    )
    if rb is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Runbook not found.")
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    if rb.organization_id is not None and rb.organization_id not in authorized_orgs:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Runbook not found.")
    return rb, authorized_orgs


def _serialize_runbook_summary(rb: Runbook) -> RunbookSummaryResponse:
    revisions = sorted(rb.revisions, key=lambda r: r.version_number)
    latest = revisions[-1]
    pub = next((r for r in revisions if r.id == rb.current_published_revision_id), None)
    return RunbookSummaryResponse(
        id=rb.id,
        reference=rb.reference,
        category=rb.category,
        product_service=rb.product_service,
        severity_applicability=rb.severity_applicability,
        required_permission=rb.required_permission,
        organization_id=rb.organization_id,
        is_archived=rb.is_archived,
        latest_version_number=latest.version_number,
        latest_status=latest.status,
        title=latest.title,
        description=latest.description,
        published_version_number=pub.version_number if pub else None,
        step_count=len(latest.steps),
        updated_at=rb.updated_at,
    )


def build_runbook_detail(db: Session, *, rb: Runbook) -> RunbookDetailResponse:
    summary = _serialize_runbook_summary(rb)
    revisions = sorted(rb.revisions, key=lambda r: r.version_number, reverse=True)
    events = db.scalars(
        select(RunbookEvent)
        .options(selectinload(RunbookEvent.actor))
        .where(RunbookEvent.runbook_id == rb.id)
        .order_by(RunbookEvent.created_at.desc())
    ).all()
    return RunbookDetailResponse(
        **summary.model_dump(),
        current_published_revision_id=rb.current_published_revision_id,
        revisions=[
            RunbookRevisionResponse(
                id=rev.id,
                runbook_id=rev.runbook_id,
                version_number=rev.version_number,
                title=rev.title,
                description=rev.description,
                preconditions=rev.preconditions,
                safety_warnings=rev.safety_warnings,
                failure_rollback_guidance=rev.failure_rollback_guidance,
                status=KnowledgePublicationStatus(rev.status),
                is_immutable=rev.is_immutable,
                author_user_id=rev.author_user_id,
                author_name=rev.author.display_name if rev.author else None,
                reviewer_user_id=rev.reviewer_user_id,
                reviewer_name=rev.reviewer.display_name if rev.reviewer else None,
                review_notes=rev.review_notes,
                submitted_at=rev.submitted_at,
                reviewed_at=rev.reviewed_at,
                published_at=rev.published_at,
                steps=[
                    RunbookStepResponse(
                        id=step.id,
                        step_order=step.step_order,
                        step_type=RunbookStepType(step.step_type),
                        title=step.title,
                        instructions=step.instructions,
                        expected_result=step.expected_result,
                        validation_instructions=step.validation_instructions,
                        is_mandatory=step.is_mandatory,
                        diagnostic_capability_id=step.diagnostic_capability_id,
                    )
                    for step in sorted(rev.steps, key=lambda s: s.step_order)
                ],
                created_at=rev.created_at,
                updated_at=rev.updated_at,
            )
            for rev in revisions
        ],
        events=[
            ArticleEventResponse(
                id=ev.id,
                article_id=ev.runbook_id,
                revision_id=ev.revision_id,
                actor_user_id=ev.actor_user_id,
                actor_name=ev.actor.display_name if ev.actor else None,
                event_type=ev.event_type,
                summary=ev.summary,
                metadata_json=ev.metadata_json or {},
                created_at=ev.created_at,
            )
            for ev in events
        ],
    )


def create_runbook(
    db: Session, *, user: User, payload: RunbookCreateRequest
) -> RunbookDetailResponse:
    ordered_steps = _validate_step_orders(payload.steps)
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    if payload.organization_id is not None and payload.organization_id not in authorized_orgs:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found in authorized scope.",
        )
    rb = Runbook(
        reference=_generate_ref("RBK"),
        category=payload.category.strip(),
        product_service=payload.product_service.strip() if payload.product_service else None,
        severity_applicability=payload.severity_applicability.strip(),
        required_permission=payload.required_permission,
        organization_id=payload.organization_id,
        created_by_user_id=user.id,
    )
    db.add(rb)
    db.flush()

    rev = RunbookRevision(
        runbook_id=rb.id,
        version_number=1,
        title=payload.title.strip(),
        description=payload.description.strip(),
        preconditions=payload.preconditions,
        safety_warnings=payload.safety_warnings,
        failure_rollback_guidance=payload.failure_rollback_guidance,
        status=KnowledgePublicationStatus.DRAFT.value,
        is_immutable=False,
        author_user_id=user.id,
    )
    db.add(rev)
    db.flush()

    for s in ordered_steps:
        db.add(
            RunbookStep(
                revision_id=rev.id,
                step_order=s.step_order,
                step_type=s.step_type.value,
                title=s.title.strip(),
                instructions=s.instructions.strip(),
                expected_result=s.expected_result,
                validation_instructions=s.validation_instructions,
                is_mandatory=s.is_mandatory,
                diagnostic_capability_id=s.diagnostic_capability_id,
            )
        )

    _record_runbook_event(
        db,
        runbook_id=rb.id,
        revision_id=rev.id,
        actor_user_id=user.id,
        event_type=KnowledgeEventType.CREATED,
        summary=f"Created runbook {rb.reference} v1 (draft)",
    )
    db.commit()
    db.expire_all()
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=rb.id)
    return build_runbook_detail(db, rb=rb)


def list_runbooks(
    db: Session,
    *,
    user: User,
    q: str | None = None,
    category: str | None = None,
) -> list[RunbookSummaryResponse]:
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    stmt = select(Runbook).options(
        selectinload(Runbook.revisions).selectinload(RunbookRevision.steps)
    )
    if category:
        stmt = stmt.where(Runbook.category == category.strip())
    runbooks = list(db.scalars(stmt.order_by(Runbook.updated_at.desc())).all())
    terms = [t.lower() for t in re.split(r"\s+", (q or "").strip()) if t]
    results: list[RunbookSummaryResponse] = []
    for rb in runbooks:
        if rb.organization_id is not None and rb.organization_id not in authorized_orgs:
            continue
        if not rb.revisions:
            continue
        latest = sorted(rb.revisions, key=lambda r: r.version_number)[-1]
        if terms:
            hay = " ".join(
                [
                    rb.reference,
                    rb.category,
                    rb.product_service or "",
                    latest.title,
                    latest.description,
                ]
            ).lower()
            if not all(t in hay for t in terms):
                continue
        results.append(_serialize_runbook_summary(rb))
    return results


def get_runbook_detail(
    db: Session, *, user: User, runbook_id: uuid.UUID
) -> RunbookDetailResponse:
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=runbook_id)
    return build_runbook_detail(db, rb=rb)


def update_runbook_draft(
    db: Session,
    *,
    user: User,
    runbook_id: uuid.UUID,
    payload: RunbookDraftUpdateRequest,
) -> RunbookDetailResponse:
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=runbook_id)
    if rb.is_archived:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Archived runbooks cannot be edited.",
        )
    latest = sorted(rb.revisions, key=lambda r: r.version_number)[-1]
    ordered_steps = _validate_step_orders(payload.steps) if payload.steps is not None else None

    if latest.status == KnowledgePublicationStatus.DRAFT.value:
        latest.status = KnowledgePublicationStatus.DRAFT.value
        if payload.title is not None:
            latest.title = payload.title.strip()
        if payload.description is not None:
            latest.description = payload.description.strip()
        if payload.preconditions is not None:
            latest.preconditions = payload.preconditions
        if payload.safety_warnings is not None:
            latest.safety_warnings = payload.safety_warnings
        if payload.failure_rollback_guidance is not None:
            latest.failure_rollback_guidance = payload.failure_rollback_guidance
        if ordered_steps is not None:
            for existing_step in list(latest.steps):
                db.delete(existing_step)
            db.flush()
            for s in ordered_steps:
                db.add(
                    RunbookStep(
                        revision_id=latest.id,
                        step_order=s.step_order,
                        step_type=s.step_type.value,
                        title=s.title.strip(),
                        instructions=s.instructions.strip(),
                        expected_result=s.expected_result,
                        validation_instructions=s.validation_instructions,
                        is_mandatory=s.is_mandatory,
                        diagnostic_capability_id=s.diagnostic_capability_id,
                    )
                )
        _record_runbook_event(
            db,
            runbook_id=rb.id,
            revision_id=latest.id,
            actor_user_id=user.id,
            event_type=KnowledgeEventType.UPDATED,
            summary=f"Updated draft v{latest.version_number}",
        )
    elif latest.status in {
        KnowledgePublicationStatus.PUBLISHED.value,
        KnowledgePublicationStatus.SUPERSEDED.value,
    }:
        new_rev = RunbookRevision(
            runbook_id=rb.id,
            version_number=latest.version_number + 1,
            title=payload.title.strip() if payload.title is not None else latest.title,
            description=(
                payload.description.strip()
                if payload.description is not None
                else latest.description
            ),
            preconditions=(
                payload.preconditions
                if payload.preconditions is not None
                else latest.preconditions
            ),
            safety_warnings=(
                payload.safety_warnings
                if payload.safety_warnings is not None
                else latest.safety_warnings
            ),
            failure_rollback_guidance=(
                payload.failure_rollback_guidance
                if payload.failure_rollback_guidance is not None
                else latest.failure_rollback_guidance
            ),
            status=KnowledgePublicationStatus.DRAFT.value,
            is_immutable=False,
            author_user_id=user.id,
        )
        db.add(new_rev)
        db.flush()
        if ordered_steps is not None:
            for s in ordered_steps:
                db.add(
                    RunbookStep(
                        revision_id=new_rev.id,
                        step_order=s.step_order,
                        step_type=s.step_type.value,
                        title=s.title.strip(),
                        instructions=s.instructions.strip(),
                        expected_result=s.expected_result,
                        validation_instructions=s.validation_instructions,
                        is_mandatory=s.is_mandatory,
                        diagnostic_capability_id=s.diagnostic_capability_id,
                    )
                )
        else:
            for old_s in sorted(latest.steps, key=lambda x: x.step_order):
                db.add(
                    RunbookStep(
                        revision_id=new_rev.id,
                        step_order=old_s.step_order,
                        step_type=old_s.step_type,
                        title=old_s.title,
                        instructions=old_s.instructions,
                        expected_result=old_s.expected_result,
                        validation_instructions=old_s.validation_instructions,
                        is_mandatory=old_s.is_mandatory,
                        diagnostic_capability_id=old_s.diagnostic_capability_id,
                    )
                )
        _record_runbook_event(
            db,
            runbook_id=rb.id,
            revision_id=new_rev.id,
            actor_user_id=user.id,
            event_type=KnowledgeEventType.REVISION_CREATED,
            summary=f"Created new draft revision v{new_rev.version_number}",
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Runbook revision is currently in review or approved.",
        )

    db.commit()
    db.expire_all()
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=rb.id)
    return build_runbook_detail(db, rb=rb)


def submit_runbook_for_review(
    db: Session, *, user: User, runbook_id: uuid.UUID
) -> RunbookDetailResponse:
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=runbook_id)
    latest = sorted(rb.revisions, key=lambda r: r.version_number)[-1]
    if latest.status != KnowledgePublicationStatus.DRAFT.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft revisions can be submitted for review.",
        )
    latest.status = KnowledgePublicationStatus.IN_REVIEW.value
    latest.submitted_at = _utc_now()
    _record_runbook_event(
        db,
        runbook_id=rb.id,
        revision_id=latest.id,
        actor_user_id=user.id,
        event_type=KnowledgeEventType.SUBMITTED,
        summary=f"Submitted v{latest.version_number} for review",
    )
    emit_knowledge_review_requested(
        db,
        resource_type="runbook",
        resource_id=rb.id,
        reference=rb.reference,
        organization_id=rb.organization_id,
        submitter_id=user.id,
        revision_number=latest.version_number,
    )
    db.commit()
    db.expire_all()
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=rb.id)
    return build_runbook_detail(db, rb=rb)


def review_runbook_revision(
    db: Session,
    *,
    user: User,
    runbook_id: uuid.UUID,
    payload: ArticleReviewDecisionRequest,
) -> RunbookDetailResponse:
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=runbook_id)
    latest = sorted(rb.revisions, key=lambda r: r.version_number)[-1]
    if latest.status != KnowledgePublicationStatus.IN_REVIEW.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only revisions in review can be approved or rejected.",
        )
    if payload.decision == "approved" and latest.author_user_id == user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authors cannot self-approve their own runbook revision.",
        )
    latest.status = (
        KnowledgePublicationStatus.APPROVED.value
        if payload.decision == "approved"
        else KnowledgePublicationStatus.DRAFT.value
    )
    latest.reviewer_user_id = user.id
    latest.reviewed_at = _utc_now()
    latest.review_notes = payload.review_notes
    _record_runbook_event(
        db,
        runbook_id=rb.id,
        revision_id=latest.id,
        actor_user_id=user.id,
        event_type=(
            KnowledgeEventType.APPROVED
            if payload.decision == "approved"
            else KnowledgeEventType.REJECTED
        ),
        summary=f"Runbook v{latest.version_number} {payload.decision}",
    )
    db.commit()
    db.expire_all()
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=rb.id)
    return build_runbook_detail(db, rb=rb)


def publish_runbook_revision(
    db: Session, *, user: User, runbook_id: uuid.UUID
) -> RunbookDetailResponse:
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=runbook_id)
    revisions = sorted(rb.revisions, key=lambda r: r.version_number)
    latest = revisions[-1]
    if latest.status != KnowledgePublicationStatus.APPROVED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Runbook revision must be approved before publishing.",
        )
    now = _utc_now()
    for rev in revisions:
        if rev.id != latest.id and rev.status == KnowledgePublicationStatus.PUBLISHED.value:
            rev.status = KnowledgePublicationStatus.SUPERSEDED.value
            rev.is_immutable = True

    latest.status = KnowledgePublicationStatus.PUBLISHED.value
    latest.is_immutable = True
    latest.published_at = now
    latest.published_by_user_id = user.id
    rb.current_published_revision_id = latest.id
    rb.last_reviewed_at = now
    rb.next_review_due_at = now + timedelta(days=90)
    _record_runbook_event(
        db,
        runbook_id=rb.id,
        revision_id=latest.id,
        actor_user_id=user.id,
        event_type=KnowledgeEventType.PUBLISHED,
        summary=f"Published runbook v{latest.version_number}",
    )
    db.commit()
    db.expire_all()
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=rb.id)
    return build_runbook_detail(db, rb=rb)


def archive_runbook(
    db: Session, *, user: User, runbook_id: uuid.UUID
) -> RunbookDetailResponse:
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=runbook_id)
    rb.is_archived = True
    for rev in rb.revisions:
        if rev.status == KnowledgePublicationStatus.PUBLISHED.value:
            rev.status = KnowledgePublicationStatus.ARCHIVED.value
            rev.is_immutable = True
    rb.current_published_revision_id = None
    _record_runbook_event(
        db,
        runbook_id=rb.id,
        revision_id=None,
        actor_user_id=user.id,
        event_type=KnowledgeEventType.ARCHIVED,
        summary=f"Archived runbook {rb.reference}",
    )
    db.commit()
    db.expire_all()
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=rb.id)
    return build_runbook_detail(db, rb=rb)


def link_runbook_resource(
    db: Session,
    *,
    user: User,
    runbook_id: uuid.UUID,
    payload: RunbookLinkRequest,
) -> RunbookDetailResponse:
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=runbook_id)
    org_id: uuid.UUID | None = None
    if payload.target_type == "ticket":
        _, ticket = resolve_ticket_in_authorized_scope(
            db, user=user, ticket_id=payload.target_id
        )
        org_id = ticket.organization_id
    elif payload.target_type == "incident" and db.get(Incident, payload.target_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    elif payload.target_type == "problem" and db.get(Problem, payload.target_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Problem not found.")
    elif payload.target_type == "article":
        _get_authorized_article(db, user=user, article_id=payload.target_id)

    existing = db.scalar(
        select(RunbookLink).where(
            RunbookLink.runbook_id == rb.id,
            RunbookLink.target_type == payload.target_type,
            RunbookLink.target_id == payload.target_id,
        )
    )
    if existing is None:
        db.add(
            RunbookLink(
                runbook_id=rb.id,
                target_type=payload.target_type,
                target_id=payload.target_id,
                organization_id=org_id,
                linked_by_user_id=user.id,
            )
        )
        _record_runbook_event(
            db,
            runbook_id=rb.id,
            revision_id=None,
            actor_user_id=user.id,
            event_type=KnowledgeEventType.LINKED,
            summary=f"Linked {payload.target_type} {payload.target_id}",
        )
        db.commit()
    db.expire_all()
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=rb.id)
    return build_runbook_detail(db, rb=rb)


# ---------------------------------------------------------------------------
# Runbook Execution Sessions (Pinned to Published Snapshot)
# ---------------------------------------------------------------------------


def _serialize_session(session: RunbookExecutionSession) -> RunbookSessionResponse:
    return RunbookSessionResponse(
        id=session.id,
        runbook_id=session.runbook_id,
        runbook_reference=session.runbook.reference,
        runbook_title=session.revision.title,
        runbook_revision_id=session.runbook_revision_id,
        runbook_version_number=session.revision.version_number,
        ticket_id=session.ticket_id,
        incident_id=session.incident_id,
        organization_id=session.organization_id,
        executed_by_user_id=session.executed_by_user_id,
        executor_name=session.executor.display_name if session.executor else None,
        status=RunbookSessionStatus(session.status),
        current_step_order=session.current_step_order,
        outcome_summary=session.outcome_summary,
        cancellation_reason=session.cancellation_reason,
        started_at=session.started_at,
        completed_at=session.completed_at,
        steps=[
            RunbookStepExecutionResponse(
                id=se.id,
                runbook_step_id=se.runbook_step_id,
                step_order=se.step_order,
                step_type=se.step.step_type,
                title=se.step.title,
                instructions=se.step.instructions,
                expected_result=se.step.expected_result,
                validation_instructions=se.step.validation_instructions,
                is_mandatory=se.step.is_mandatory,
                diagnostic_capability_id=se.step.diagnostic_capability_id,
                status=RunbookStepExecutionStatus(se.status),
                notes=se.notes,
                skip_reason=se.skip_reason,
                failure_reason=se.failure_reason,
                user_confirmed_at=se.user_confirmed_at,
                validation_result=se.validation_result,
                validation_source=se.validation_source,
                validated_at=se.validated_at,
            )
            for se in sorted(session.step_executions, key=lambda x: x.step_order)
        ],
    )


def _get_authorized_session(
    db: Session, *, user: User, session_id: uuid.UUID
) -> RunbookExecutionSession:
    session = db.scalar(
        select(RunbookExecutionSession)
        .options(
            selectinload(RunbookExecutionSession.runbook),
            selectinload(RunbookExecutionSession.revision),
            selectinload(RunbookExecutionSession.executor),
            selectinload(RunbookExecutionSession.step_executions).selectinload(
                RunbookStepExecution.step
            ),
        )
        .where(RunbookExecutionSession.id == session_id)
    )
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    if session.organization_id is not None and session.organization_id not in authorized_orgs:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    return session


def start_runbook_session(
    db: Session,
    *,
    user: User,
    runbook_id: uuid.UUID,
    payload: RunbookSessionStartRequest,
) -> RunbookSessionResponse:
    rb, _ = _get_authorized_runbook(db, user=user, runbook_id=runbook_id)
    if rb.is_archived or rb.current_published_revision_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only active, published runbooks can be executed.",
        )
    rev = next(
        (r for r in rb.revisions if r.id == rb.current_published_revision_id),
        None,
    )
    if rev is None or rev.status != KnowledgePublicationStatus.PUBLISHED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Published runbook revision not found.",
        )

    org_id = rb.organization_id
    if payload.ticket_id is not None:
        _, ticket = resolve_ticket_in_authorized_scope(
            db, user=user, ticket_id=payload.ticket_id
        )
        org_id = ticket.organization_id
    if payload.incident_id is not None and db.get(Incident, payload.incident_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")

    session = RunbookExecutionSession(
        runbook_id=rb.id,
        runbook_revision_id=rev.id,
        ticket_id=payload.ticket_id,
        incident_id=payload.incident_id,
        organization_id=org_id,
        executed_by_user_id=user.id,
        status=RunbookSessionStatus.IN_PROGRESS.value,
        current_step_order=1,
        started_at=_utc_now(),
    )
    db.add(session)
    db.flush()

    for step in sorted(rev.steps, key=lambda s: s.step_order):
        db.add(
            RunbookStepExecution(
                session_id=session.id,
                runbook_step_id=step.id,
                step_order=step.step_order,
                status=RunbookStepExecutionStatus.PENDING.value,
                validation_source="none",
            )
        )

    if payload.ticket_id is not None:
        existing_link = db.scalar(
            select(RunbookLink).where(
                RunbookLink.runbook_id == rb.id,
                RunbookLink.target_type == "ticket",
                RunbookLink.target_id == payload.ticket_id,
            )
        )
        if existing_link is None:
            db.add(
                RunbookLink(
                    runbook_id=rb.id,
                    target_type="ticket",
                    target_id=payload.ticket_id,
                    organization_id=org_id,
                    linked_by_user_id=user.id,
                )
            )

    db.commit()
    return _serialize_session(_get_authorized_session(db, user=user, session_id=session.id))


def get_runbook_session(
    db: Session, *, user: User, session_id: uuid.UUID
) -> RunbookSessionResponse:
    return _serialize_session(_get_authorized_session(db, user=user, session_id=session_id))


def list_runbook_sessions(
    db: Session, *, user: User, runbook_id: uuid.UUID
) -> list[RunbookSessionResponse]:
    rb, authorized_orgs = _get_authorized_runbook(db, user=user, runbook_id=runbook_id)
    sessions = db.scalars(
        select(RunbookExecutionSession)
        .options(
            selectinload(RunbookExecutionSession.runbook),
            selectinload(RunbookExecutionSession.revision),
            selectinload(RunbookExecutionSession.executor),
            selectinload(RunbookExecutionSession.step_executions).selectinload(
                RunbookStepExecution.step
            ),
        )
        .where(RunbookExecutionSession.runbook_id == rb.id)
        .order_by(RunbookExecutionSession.started_at.desc())
    ).all()
    return [
        _serialize_session(s)
        for s in sessions
        if s.organization_id is None or s.organization_id in authorized_orgs
    ]


def _require_in_progress_step(
    session: RunbookExecutionSession, step_order: int
) -> RunbookStepExecution:
    if session.status != RunbookSessionStatus.IN_PROGRESS.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Runbook session is no longer in progress.",
        )
    for se in session.step_executions:
        if isinstance(se, RunbookStepExecution) and se.step_order == step_order:
            return se
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Step not found.")


def complete_runbook_step(
    db: Session,
    *,
    user: User,
    session_id: uuid.UUID,
    step_order: int,
    payload: RunbookStepCompleteRequest,
) -> RunbookSessionResponse:
    session = _get_authorized_session(db, user=user, session_id=session_id)
    step_exec = _require_in_progress_step(session, step_order)
    now = _utc_now()
    step_exec.status = RunbookStepExecutionStatus.COMPLETED.value
    step_exec.notes = payload.notes
    step_exec.user_confirmed_at = now
    if step_exec.validation_source == "none":
        step_exec.validation_source = "user_confirmed"
    step_exec.completed_by_user_id = user.id
    session.current_step_order = min(step_order + 1, len(session.step_executions))
    db.commit()
    return _serialize_session(_get_authorized_session(db, user=user, session_id=session.id))


def validate_runbook_step(
    db: Session,
    *,
    user: User,
    session_id: uuid.UUID,
    step_order: int,
    payload: RunbookStepValidateRequest,
) -> RunbookSessionResponse:
    session = _get_authorized_session(db, user=user, session_id=session_id)
    step_exec = _require_in_progress_step(session, step_order)
    now = _utc_now()
    step_exec.status = RunbookStepExecutionStatus.VALIDATED.value
    step_exec.validation_result = payload.validation_result.strip()
    step_exec.validation_source = payload.validation_source
    step_exec.validated_at = now
    step_exec.completed_by_user_id = user.id
    session.current_step_order = min(step_order + 1, len(session.step_executions))
    db.commit()
    return _serialize_session(_get_authorized_session(db, user=user, session_id=session.id))


def skip_runbook_step(
    db: Session,
    *,
    user: User,
    session_id: uuid.UUID,
    step_order: int,
    payload: RunbookStepSkipRequest,
) -> RunbookSessionResponse:
    session = _get_authorized_session(db, user=user, session_id=session_id)
    step_exec = _require_in_progress_step(session, step_order)
    if step_exec.step.is_mandatory:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mandatory step cannot be skipped.",
        )
    step_exec.status = RunbookStepExecutionStatus.SKIPPED.value
    step_exec.skip_reason = payload.reason.strip()
    step_exec.completed_by_user_id = user.id
    session.current_step_order = min(step_order + 1, len(session.step_executions))
    db.commit()
    return _serialize_session(_get_authorized_session(db, user=user, session_id=session.id))


def fail_runbook_step(
    db: Session,
    *,
    user: User,
    session_id: uuid.UUID,
    step_order: int,
    payload: RunbookStepFailRequest,
) -> RunbookSessionResponse:
    session = _get_authorized_session(db, user=user, session_id=session_id)
    step_exec = _require_in_progress_step(session, step_order)
    step_exec.status = RunbookStepExecutionStatus.FAILED.value
    step_exec.failure_reason = payload.failure_reason.strip()
    step_exec.notes = payload.notes
    step_exec.completed_by_user_id = user.id
    session.status = RunbookSessionStatus.FAILED.value
    session.completed_at = _utc_now()
    db.commit()
    return _serialize_session(_get_authorized_session(db, user=user, session_id=session.id))


def cancel_runbook_session(
    db: Session,
    *,
    user: User,
    session_id: uuid.UUID,
    payload: RunbookSessionCancelRequest,
) -> RunbookSessionResponse:
    session = _get_authorized_session(db, user=user, session_id=session_id)
    if session.status != RunbookSessionStatus.IN_PROGRESS.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only in-progress sessions can be cancelled.",
        )
    session.status = RunbookSessionStatus.CANCELLED.value
    session.cancellation_reason = payload.reason.strip()
    session.completed_at = _utc_now()
    db.commit()
    return _serialize_session(_get_authorized_session(db, user=user, session_id=session.id))


def complete_runbook_session(
    db: Session,
    *,
    user: User,
    session_id: uuid.UUID,
    payload: RunbookSessionCompleteRequest,
) -> RunbookSessionResponse:
    session = _get_authorized_session(db, user=user, session_id=session_id)
    if session.status != RunbookSessionStatus.IN_PROGRESS.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only in-progress sessions can be completed.",
        )
    for se in session.step_executions:
        if se.step.is_mandatory and se.status not in {
            RunbookStepExecutionStatus.COMPLETED.value,
            RunbookStepExecutionStatus.VALIDATED.value,
        }:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Mandatory step {se.step_order} must be completed before finishing.",
            )
    session.status = RunbookSessionStatus.COMPLETED.value
    session.outcome_summary = payload.outcome_summary.strip()
    session.completed_at = _utc_now()
    db.commit()
    return _serialize_session(_get_authorized_session(db, user=user, session_id=session.id))


# ---------------------------------------------------------------------------
# Deterministic Ticket Knowledge Suggestions
# ---------------------------------------------------------------------------


def get_ticket_knowledge_suggestions(
    db: Session, *, user: User, ticket_id: uuid.UUID
) -> TicketKnowledgeSuggestionsResponse:
    _, ticket = resolve_ticket_in_authorized_scope(db, user=user, ticket_id=ticket_id)
    authorized_orgs = set(list_authorized_support_organization_ids(db, user=user))
    keywords = {
        w.lower()
        for w in re.split(r"[^a-zA-Z0-9]+", f"{ticket.title} {ticket.description}")
        if len(w) >= 3
    }

    pub_articles = db.scalars(
        select(KnowledgeArticle)
        .options(selectinload(KnowledgeArticle.revisions))
        .where(
            KnowledgeArticle.is_archived.is_(False),
            KnowledgeArticle.current_published_revision_id.is_not(None),
        )
    ).all()
    art_suggestions: list[tuple[int, KnowledgeSuggestionItem]] = []
    for art in pub_articles:
        if (
            art.visibility == KnowledgeVisibility.ORGANIZATION_RESTRICTED.value
            and art.organization_id != ticket.organization_id
        ):
            continue
        pub = next((r for r in art.revisions if r.id == art.current_published_revision_id), None)
        if pub is None:
            continue
        score = 0
        reasons: list[str] = []
        if art.product_service and art.product_service.lower() == ticket.product_service.lower():
            score += 30
            reasons.append(f"Product match: {art.product_service}")
        if art.category.lower() == ticket.category.lower():
            score += 15
            reasons.append(f"Category match: {art.category}")
        matched_tags = [t for t in (pub.tags_json or []) if t.lower() in keywords]
        if matched_tags:
            score += 10 * len(matched_tags)
            reasons.append(f"Tag match: {', '.join(matched_tags)}")
        title_hits = [w for w in keywords if w in pub.title.lower()]
        if title_hits:
            score += 5 * len(title_hits)
            reasons.append(f"Keyword match: {', '.join(sorted(title_hits)[:3])}")
        if score > 0:
            art_suggestions.append(
                (
                    score,
                    KnowledgeSuggestionItem(
                        resource_type="article",
                        id=art.id,
                        reference=art.reference,
                        title=pub.title,
                        summary=pub.summary,
                        category=art.category,
                        product_service=art.product_service,
                        match_reasons=reasons,
                    ),
                )
            )
    art_suggestions.sort(key=lambda item: item[0], reverse=True)

    pub_runbooks = db.scalars(
        select(Runbook)
        .options(selectinload(Runbook.revisions).selectinload(RunbookRevision.steps))
        .where(
            Runbook.is_archived.is_(False),
            Runbook.current_published_revision_id.is_not(None),
        )
    ).all()
    rb_suggestions: list[tuple[int, KnowledgeSuggestionItem]] = []
    for rb in pub_runbooks:
        if rb.organization_id is not None and rb.organization_id != ticket.organization_id:
            continue
        pub_rb = next((r for r in rb.revisions if r.id == rb.current_published_revision_id), None)
        if pub_rb is None:
            continue
        score = 0
        reasons = []
        if rb.product_service and rb.product_service.lower() == ticket.product_service.lower():
            score += 30
            reasons.append(f"Product match: {rb.product_service}")
        if rb.category.lower() == ticket.category.lower():
            score += 15
            reasons.append(f"Category match: {rb.category}")
        title_hits = [w for w in keywords if w in pub_rb.title.lower()]
        if title_hits:
            score += 5 * len(title_hits)
            reasons.append(f"Keyword match: {', '.join(sorted(title_hits)[:3])}")
        if score > 0:
            rb_suggestions.append(
                (
                    score,
                    KnowledgeSuggestionItem(
                        resource_type="runbook",
                        id=rb.id,
                        reference=rb.reference,
                        title=pub_rb.title,
                        summary=pub_rb.description[:240],
                        category=rb.category,
                        product_service=rb.product_service,
                        match_reasons=reasons,
                    ),
                )
            )
    rb_suggestions.sort(key=lambda item: item[0], reverse=True)

    linked_article_ids = list(
        db.scalars(
            select(KnowledgeArticleLink.article_id).where(
                KnowledgeArticleLink.target_type == "ticket",
                KnowledgeArticleLink.target_id == ticket.id,
            )
        ).all()
    )
    linked_articles = [
        _serialize_article_summary(art)
        for art in db.scalars(
            select(KnowledgeArticle)
            .options(selectinload(KnowledgeArticle.revisions))
            .where(KnowledgeArticle.id.in_(linked_article_ids))
        ).all()
        if art.visibility != KnowledgeVisibility.ORGANIZATION_RESTRICTED.value
        or art.organization_id in authorized_orgs
    ]

    linked_rb_ids = list(
        db.scalars(
            select(RunbookLink.runbook_id).where(
                RunbookLink.target_type == "ticket",
                RunbookLink.target_id == ticket.id,
            )
        ).all()
    )
    linked_runbooks = [
        _serialize_runbook_summary(rb)
        for rb in db.scalars(
            select(Runbook)
            .options(selectinload(Runbook.revisions).selectinload(RunbookRevision.steps))
            .where(Runbook.id.in_(linked_rb_ids))
        ).all()
        if rb.organization_id is None or rb.organization_id in authorized_orgs
    ]

    sessions = db.scalars(
        select(RunbookExecutionSession)
        .options(
            selectinload(RunbookExecutionSession.runbook),
            selectinload(RunbookExecutionSession.revision),
            selectinload(RunbookExecutionSession.executor),
            selectinload(RunbookExecutionSession.step_executions).selectinload(
                RunbookStepExecution.step
            ),
        )
        .where(RunbookExecutionSession.ticket_id == ticket.id)
        .order_by(RunbookExecutionSession.started_at.desc())
    ).all()

    return TicketKnowledgeSuggestionsResponse(
        ticket_id=ticket.id,
        suggested_articles=[item for _, item in art_suggestions[:5]],
        suggested_runbooks=[item for _, item in rb_suggestions[:5]],
        linked_articles=linked_articles,
        linked_runbooks=linked_runbooks,
        execution_sessions=[_serialize_session(s) for s in sessions],
    )
