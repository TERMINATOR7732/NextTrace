# Shared Contracts Package (Deferred — Beyond M00)

This directory is reserved for shared API, event, and diagnostic operation schemas exchanged across the NextTrace web client, FastAPI backend, and PSE diagnostic agent.

## Scope in M00

No cross-package code generation or runtime contracts are implemented in M00. During M00, API request/response contracts are defined explicitly in Pydantic (`apps/api/app/schemas/`) and TypeScript (`apps/web/src/lib/`), and documented in [API_CONVENTIONS.md](../../docs/api/API_CONVENTIONS.md).

## Future Scope (M01+)

- Versioned JSON Schema / OpenAPI contract artifacts
- Diagnostic operation manifest definitions shared between backend and `agent/pse-agent`
- TypeScript client type generation from FastAPI OpenAPI specifications
