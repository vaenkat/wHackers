# Security & Database Isolation Architecture

## Current MVP Database Role & RLS Limitations

- **Active Database Role:** During MVP development, FastAPI and Alembic connect to PostgreSQL using the `postgres` role.
- **`BYPASSRLS` Privilege:** The `postgres` role has `rolbypassrls = True` (`BYPASSRLS`). Although Row Level Security (RLS) is enabled on all `public` tables (`users`, `commitments`, `availability`, `reschedule_proposals`, `commitment_events`, `alembic_version`), **no RLS policies are defined**, and the `postgres` role bypasses RLS completely.
- **Application-Level Filtering Only:** User scoping in the MVP is enforced **only at the application layer** (every query in the shared service layer scopes records by the server-derived `user_id`, and arbitrary `user_id` values from AI clients are never trusted). This is **not** database-enforced tenant isolation.

---

## Application-Level Filtering vs. Database-Enforced Tenant Isolation

| Layer | Mechanism | MVP Status |
| :--- | :--- | :--- |
| **Application-Level Filtering** | FastAPI / MCP resolve the active user server-side and filter all SQLAlchemy queries by `user_id`. | **Active in MVP** (single seeded demo user). |
| **Database-Enforced Tenant Isolation** | Dedicated non-superuser application role (`NOBYPASSRLS`) + explicit PostgreSQL RLS policies per table + per-session tenant context. | **Not active in MVP** (`postgres` role bypasses RLS). |

---

## Pre-Deployment Requirements (Production / Multi-User)

Before deploying to production or supporting multiple real students:
1. **Dedicated Least-Privilege Database Role:** Create a non-superuser application role with `NOBYPASSRLS` (separate from the migration/admin role used by Alembic).
2. **Database-Enforced RLS Policies:** Define explicit `SELECT` / `INSERT` / `UPDATE` / `DELETE` RLS policies on `commitments`, `availability`, `reschedule_proposals`, and `commitment_events` scoped to the authenticated user.
3. **JWT / Session Authentication:** Replace the seeded demo-user mechanism with JWT-based authentication and server-side user isolation.
4. **Transport & Network Security:** Keep `sslmode=require` on all hosted PostgreSQL connections, keep Amazon RDS in a private subnet, and store secrets in environment variables or AWS Secrets Manager.
