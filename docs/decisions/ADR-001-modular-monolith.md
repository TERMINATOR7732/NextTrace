# ADR-001: Modular Monolith Backend Architecture

- **Status:** Approved
- **Date:** 2026-12-03
- **Milestone:** M00

## 1. Context

NextTrace requires a wide set of tightly interconnected enterprise workflows: multi-tenant identity, customer support intake, PSE technical investigations, SLA/escalation rules, incident/problem tracking, diagnostic job orchestration, knowledge management, and operational analytics. Building these capabilities early as independent microservices introduces distributed failure modes, duplicated schema management, network latency, and operational overhead before domain boundaries have stabilized.

## 2. Decision

**Approved decision:** Implement `apps/api` as a **modular monolith** in Python using FastAPI, SQLAlchemy 2.x, and a single PostgreSQL database, organizing future domain capabilities under explicit module boundaries (`app/modules/<domain>`).

## 3. Alternatives Considered

1. **Microservices from Day One:** Rejected because cross-service transactions, distributed tracing, service discovery, and independent database migrations add high complexity with zero immediate scaling justification.
2. **Unstructured Layered App (Single Global Models/Routes Folder):** Rejected because without domain module boundaries, ticket, SLA, diagnostic, and tenant logic would couple tightly and become difficult to maintain or extract later.

## 4. Consequences

- **Positive:** Single deployment artifact, ACID transactions across domain workflows, simpler local development, fast refactoring, and unified Alembic migration history.
- **Negative:** Requires discipline during code reviews to prevent modules from reaching directly into another module's internal ORM tables instead of calling service interfaces.

## 5. Unresolved Considerations (Requires Ongoing Evaluation)

- **Asynchronous Background Jobs:** As SLA timers and diagnostic ingestion grow in M02–M04, evaluate whether PostgreSQL-backed task scheduling or an external lightweight queue is warranted. (Recommendation pending load evidence; not introduced in M00.)
- **Future Extraction Boundary:** If diagnostic artifact processing later needs independent scaling, `diagnostics` is the primary candidate for extraction.
