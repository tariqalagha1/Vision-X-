# Schema Integrity Report

This file is a skeleton. Run the schema integrity audit tool to populate all sections with live data from your PostgreSQL database.

How to run
- Ensure Python and dependencies are installed:
  - pip install -r requirements.txt
- Provide a valid PostgreSQL connection string (include sslmode if required):
  - Format: postgresql://USER:PASSWORD@HOST:PORT/DB?sslmode=require
- Run the audit:
  - Option A (pass URL): python schema_integrity_audit.py --database-url "postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require" --output schema_integrity.md
  - Option B (use env var):
    - Windows cmd.exe:
      - set DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require
      - python schema_integrity_audit.py --output schema_integrity.md
    - PowerShell:
      - $env:DATABASE_URL="postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require"
      - python schema_integrity_audit.py --output schema_integrity.md
- Permissions required:
  - Read access to information_schema (columns, constraints), pg_class, pg_namespace, pg_constraint, pg_policy.

Placeholders below will be overwritten by the audit tool.

---

- Generated At: <pending>
- Database: <pending>
- Server Version: <pending>

---

## Missing NOT NULL (Heuristic)

Run schema_integrity_audit.py to populate. Targets may include:
- tenant_id, account_id, org_id, email, username, created_at, updated_at

---

## Missing UNIQUE (Heuristic)

Run schema_integrity_audit.py to populate. Targets may include:
- email, username, slug, external_id
- For multitenant tables: (tenant_id, natural_key) UNIQUE

---

## Missing CHECK Constraints (Heuristic)

Run schema_integrity_audit.py to populate. Targets may include:
- status/state/type/category with enumerated allowed values

---

## Foreign Keys Missing or Unvalidated

### Columns Likely Missing FK Constraints
Run schema_integrity_audit.py to populate. Targets:
- *_id columns should reference parent table ids

### Constraints Present but Not Validated
Run schema_integrity_audit.py to populate.
- Validate with: ALTER TABLE schema.table VALIDATE CONSTRAINT constraint_name;

---

## Audit Columns (created_at, updated_at, deleted_at)

Run schema_integrity_audit.py to populate. Checks:
- created_at, updated_at: NOT NULL + DEFAULT now()
- deleted_at: nullable (soft delete)

---

## Multitenant Tables: tenant_id + RLS

Run schema_integrity_audit.py to populate. Verifies:
- tenant_id (or similar) present
- RLS enabled and tenant isolation policies defined

---

## Summary Recommendations

- Enforce NOT NULL on critical identifiers and audit timestamps.
- Ensure natural keys (email/username/slug/external_id) have UNIQUE constraints, per-tenant when applicable.
- Add CHECK constraints for status-like columns to restrict allowed values.
- Ensure foreign keys exist and are VALIDATEd for all *_id relationships.
- Enable RLS and create tenant isolation policies on all multitenant tables.
- Add triggers/processes to maintain updated_at on writes as needed.

---

Troubleshooting
- Permission denied on catalogs: connect with a role that can read system catalogs.
- SSL errors: add ?sslmode=require (or appropriate sslmode) to the connection URL.
