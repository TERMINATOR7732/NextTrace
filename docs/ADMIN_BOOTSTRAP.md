# Platform Admin (Super Admin) Bootstrap Guide

NextTrace provisions its initial `platform_admin` account through the backend CLI (`apps/api/app/cli.py`), reusing Argon2id password hashing, RBAC role catalog seeding, and authentication audit logging.

## 1. Local Development Provisioning
Generate a cryptographically random password (displayed once in terminal output, never committed to Git):
```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m app.cli bootstrap-admin `
  --email admin@nexttrace.local `
  --display-name "Platform Administrator" `
  --generate-password
```

## 2. Production / Staging Provisioning
Production and staging deployments **refuse** `--generate-password` and require an explicit password via `--password`, `NEXTTRACE_ADMIN_PASSWORD`, or interactive TTY prompt:
```bash
python -m app.cli bootstrap-admin --email admin@company.com
```

## 3. Security Guarantees
- **Duplicate Bootstrap Prevention:** Refuses to run if any user already holds the `platform_admin` global role.
- **Argon2id Hashing:** Uses `app.security.passwords.hash_password` with configured memory/time cost.
- **Audit Trail:** Records `platform_admin_bootstrapped` in `auth_audit_events`.
- **Recovery:** If an administrator is locked out or loses credentials, an operator with database/host access must perform an explicit out-of-band credential rotation rather than re-running bootstrap.
