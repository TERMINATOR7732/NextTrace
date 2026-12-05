# Knowledge Base Architecture

NextTrace's Knowledge Base provides version-controlled technical documentation (`KB-YYYYMMDD-XXXXXX`) integrated with customer tickets, investigation evidence, incidents, and problems.

## Core Entities

- **`knowledge_articles`**: Stable article identity, type (`troubleshooting_guide`, `technical_reference`, `known_error`, `faq`, `configuration_guide`, `resolution_guide`, `internal_procedure`), category, product/service, visibility (`internal_only`, `customer_visible`, `organization_restricted`), and `current_published_revision_id`.
- **`knowledge_article_revisions`**: Relational versioned revisions (`version_number`), author/reviewer tracking, publication status, and `is_immutable` flag.
- **`knowledge_article_events`**: Append-only audit trail for creation, edits, submissions, reviews, publications, archival, superseding, links, and feedback.
- **`knowledge_article_links`**: Links articles to `ticket`, `incident`, `problem`, or related `article` records.
- **`knowledge_article_feedback`**: Per-user, per-revision helpfulness votes and outdated/incorrect content reports (`uq_kb_feedback_rev_user`).

## Ticket-to-Knowledge Contribution

Authorized engineers can draft a new KB article from a `resolved` or `closed` ticket (`POST /api/v1/internal/tickets/{ticket_id}/knowledge/draft-article`). Selected `InvestigationEvidence` items are sanitized with `redact_sensitive_text`, internal notes are never copied automatically, and the resulting article remains a `draft` until independent review and publication.
