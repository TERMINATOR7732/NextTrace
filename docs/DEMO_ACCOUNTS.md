# Local Development Demo Accounts

In `development` or `test` environments only, NextTrace provides a safe demo-data provisioning command (`seed-demo`) that creates an organization (`Acme Corporation`, slug `acme-corp`), role-separated demo accounts with randomly generated Argon2id passwords, active time-bounded support grants, tickets, internal notes, SLA policy/calendar, an incident, a problem, and published knowledge articles.

> **Security Note:** Generated passwords are printed **once** at CLI execution time and are never committed to tracked documentation. This command refuses to run in `production` or `staging`.

## Command
```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m app.cli seed-demo --admin-email admin@nexttrace.local
```

## Provisioned Accounts & Scopes

| Role | Email | Account Type | Scope & Permissions |
|---|---|---|---|
| Platform Admin | `admin@nexttrace.local` | `internal` | Global `platform_admin` (`/internal/admin`, `/internal/operations`) |
| Support Manager | `manager@nexttrace.local` | `internal` | Global `support_manager` + active grant on `acme-corp` |
| Product Support Engineer | `pse@nexttrace.local` | `internal` | Global `product_support_engineer` + active grant on `acme-corp` |
| Customer Admin | `customer.admin@acme.local` | `customer` | `customer_admin` membership in `acme-corp` (`/portal`) |
| Customer User | `customer.user@acme.local` | `customer` | `customer_user` membership in `acme-corp` (`/portal`) |
