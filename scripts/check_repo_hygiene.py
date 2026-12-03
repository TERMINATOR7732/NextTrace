"""Repository hygiene, lockfile, documentation path, and secret-pattern checks."""

from pathlib import Path
import sys

REQUIRED_DOCS = (
    "docs/architecture/SYSTEM_ARCHITECTURE.md",
    "docs/architecture/APPLICATION_BOUNDARIES.md",
    "docs/architecture/DEPLOYMENT_ARCHITECTURE.md",
    "docs/architecture/IDENTITY_ARCHITECTURE.md",
    "docs/architecture/AUTHENTICATION_ARCHITECTURE.md",
    "docs/architecture/AUTHORIZATION_ARCHITECTURE.md",
    "docs/security/SECURITY_MODEL.md",
    "docs/security/TENANT_ISOLATION.md",
    "docs/security/DIAGNOSTIC_SECURITY.md",
    "docs/security/IDENTITY_SECURITY.md",
    "docs/security/AUTHENTICATION_SECURITY.md",
    "docs/database/DATABASE_CONVENTIONS.md",
    "docs/database/IDENTITY_SCHEMA.md",
    "docs/database/AUTHENTICATION_SCHEMA.md",
    "docs/api/API_CONVENTIONS.md",
    "docs/decisions/ADR-001-modular-monolith.md",
    "docs/decisions/ADR-002-shared-postgresql-multi-tenancy.md",
    "docs/decisions/ADR-003-authentication-architecture.md",
    "docs/decisions/ADR-004-python-windows-diagnostic-agent.md",
    "docs/decisions/ADR-005-deployment-strategy.md",
    "docs/decisions/ADR-006-role-scope-and-assignment-strategy.md",
    "docs/decisions/ADR-007-session-and-csrf-design.md",
    "docs/decisions/ADR-008-rbac-enforcement-design.md",
    "docs/decisions/ADR-009-tenant-context-and-internal-support-grants.md",
)

SKIP_SCAN_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    "dist",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "playwright-report",
    "test-results",
    "__pycache__",
}


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    errors: list[str] = []

    env_example = repo_root / ".env.example"
    if not env_example.is_file():
        errors.append("Missing root .env.example")
    else:
        content = env_example.read_text(encoding="utf-8")
        if "USER:PASSWORD@HOST:5432/DATABASE" not in content:
            errors.append(".env.example DATABASE_URL must use placeholder credentials")

    gitignore = repo_root / ".gitignore"
    if not gitignore.is_file():
        errors.append("Missing root .gitignore")
    else:
        gi_lines = {line.strip() for line in gitignore.read_text(encoding="utf-8").splitlines()}
        for required in (".env", ".env.*", "!.env.example"):
            if required not in gi_lines:
                errors.append(f".gitignore missing required entry: {required}")

    for lockfile in ("apps/web/package-lock.json", "apps/api/requirements.lock"):
        if not (repo_root / lockfile).is_file():
            errors.append(f"Missing dependency lockfile: {lockfile}")

    for doc_path in REQUIRED_DOCS:
        if not (repo_root / doc_path).is_file():
            errors.append(f"Missing required documentation file: {doc_path}")

    for path in repo_root.rglob("*"):
        if any(part in SKIP_SCAN_DIRS for part in path.parts):
            continue
        if not path.is_file() or path.resolve() == Path(__file__).resolve():
            continue
        if path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example"):
            errors.append(f"Unexpected environment file present: {path.relative_to(repo_root)}")
            continue
        if path.suffix in {".py", ".ts", ".tsx", ".js", ".yml", ".yaml", ".json", ".md", ".toml"}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            if "PRIVATE KEY-----" in text:
                errors.append(
                    f"Potential private key material detected in {path.relative_to(repo_root)}"
                )

    if errors:
        for err in errors:
            print(f"HYGIENE ERROR: {err}", file=sys.stderr)
        return 1

    print("Repository hygiene checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
