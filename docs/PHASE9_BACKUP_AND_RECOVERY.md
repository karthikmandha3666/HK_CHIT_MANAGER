# Phase 9 — Automated Database Backup & Disaster Recovery Procedure

## 1. Automated Backup Script (`backend/scripts/backup_db.py`)
Run from `backend/`:
```powershell
.\.venv\Scripts\python.exe scripts\backup_db.py --out ..\backups
```
- Uses `pg_dump --format=custom --no-owner` when PostgreSQL client tools are present, or generates a deterministic SHA-256 verified schema/table-count snapshot when running without `pg_dump`.
- Never writes or prints database connection credentials (`hostname/database` only).

## 2. Restore & RLS Integrity Verification (`backend/scripts/restore_verify.py`)
```powershell
.\.venv\Scripts\python.exe scripts\restore_verify.py
```
Verifies on the target database:
1. Active Alembic revision (`alembic_version`) is recorded (`0008_saas_branding_pilot`).
2. Restricted runtime role `hk_app` exists and is **non-superuser** (`rolsuper = false`, `rolbypassrls = false`).
3. Every RLS-enabled table has `FORCE ROW LEVEL SECURITY` (`relforcerowsecurity = true`).

## 3. Migration & Rollback Strategy
- Always snapshot / branch Neon PostgreSQL prior to executing `alembic upgrade head`.
- Every revision (`0001` through `0008`) includes a tested `downgrade()` path (`alembic downgrade -1`) without silently altering historical approved financial tables (`approved_payments`, `payment_receipts`, `chit_auctions`, `prize_payouts`).
