# Database Migration Runbook: Supabase PostgreSQL → AWS RDS PostgreSQL

This document describes the future migration process for moving Procrastination Bouncer's database from **Supabase-hosted PostgreSQL** (temporary development) to **Amazon RDS for PostgreSQL** (production/hosted target).

> **Note:** Do not provision AWS resources or run these commands during initial local development. This runbook is a reference for when AWS RDS is ready.

---

## 1. Portability Guarantees

Because the application is built on **standard PostgreSQL** via **SQLAlchemy 2.x**, **psycopg 3**, and **Alembic**:
- No Supabase Auth, Edge Functions, client SDKs, or Supabase-specific APIs are used.
- No Supabase-specific extensions or `auth.*` / `storage.*` schemas are referenced.
- Switching databases requires **zero code changes**—only updating `DATABASE_URL` in the backend environment.

---

## 2. Prerequisites

- PostgreSQL client tools (`pg_dump` and `pg_restore`, matching or newer than the server major version).
- Direct PostgreSQL connection string for Supabase (use the **direct** or **session** connection string, not transaction-mode pooler, for `pg_dump`).
- Target AWS RDS PostgreSQL instance (private subnet/security group allowing backend/bastion access, empty target database created).

---

## 3. Step-by-Step Migration (`pg_dump` / `pg_restore`)

### Step 1: Export from Supabase
Export only the `public` schema in custom format (`.dump`), excluding ownership and privileges so Supabase-specific roles are not carried over to RDS:

```bash
pg_dump \
  --format=custom \
  --schema=public \
  --no-owner \
  --no-acl \
  --file=procrastination_bouncer.dump \
  "postgresql://USER:PASSWORD@SUPABASE_HOST:5432/postgres?sslmode=require"
```

### Step 2: Restore to AWS RDS
Restore the dump into the target RDS database:

```bash
pg_restore \
  --no-owner \
  --no-acl \
  --dbname="postgresql://RDS_USER:RDS_PASSWORD@RDS_ENDPOINT:5432/procrastination_bouncer?sslmode=require" \
  procrastination_bouncer.dump
```

*(If restoring into an already-initialized database, add `--clean --if-exists`.)*

### Step 3: Update Backend Environment
Update `DATABASE_URL` in the backend environment (e.g., EC2 environment / AWS Secrets Manager) to use the `psycopg` 3 dialect:

```env
DATABASE_URL=postgresql+psycopg://RDS_USER:RDS_PASSWORD@RDS_ENDPOINT:5432/procrastination_bouncer?sslmode=require
```

---

## 4. Post-Migration Verification

1. **Verify Alembic Migration State:**
   ```bash
   uv run alembic current
   ```
   Confirm the revision matches `head` (`alembic_version` table is included in the `public` schema dump).
2. **Verify Row Counts:**
   Check that `users`, `commitments`, `availability`, `reschedule_proposals`, and `commitment_events` have matching counts between Supabase and RDS.
3. **Verify Application Health:**
   Start the backend and hit `GET /api/health` to confirm SQLAlchemy + `psycopg` 3 connectivity against RDS.
4. **Clean Up Local Dump:**
   Delete `procrastination_bouncer.dump` from local disk once verified so no student/demo data lingers.
