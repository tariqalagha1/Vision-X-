# Database Security Report

This file is a skeleton. Run the security audit tool to populate all sections with live data from your PostgreSQL database.

How to run
- Ensure Python and dependencies are installed:
  - pip install -r requirements.txt
- Provide a valid PostgreSQL connection string (include sslmode if required):
  - Format: postgresql://USER:PASSWORD@HOST:PORT/DB?sslmode=require
- Run the audit:
  - Option A (pass URL): python security_audit.py --database-url "postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require" --output security_report.md
  - Option B (use env var):
    - Windows cmd.exe:
      - set DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require
      - python security_audit.py --output security_report.md
    - PowerShell:
      - $env:DATABASE_URL="postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require"
      - python security_audit.py --output security_report.md
- Permissions required:
  - Read access to pg_roles, pg_auth_members, pg_class, pg_namespace, pg_policy, information_schema, and pg_trigger/pg_proc metadata.
  - Supabase: use a service role or a role with catalog read permissions.

Placeholders below will be overwritten by the audit tool.

---

- Generated At: <pending>
- Database: <pending>
- Server Version: <pending>
- pgcrypto installed: <pending>

---

## Roles with Superuser or Dangerous Privileges

This section lists roles where any of the following flags are true:
- Superuser, CreateRole, CreateDB, Replication, Bypass RLS

Run security_audit.py to populate.

---

### Membership in Dangerous System Roles

Targets include:
- pg_execute_server_program, pg_write_server_files, pg_read_server_files, pg_signal_backend,
- pg_logical_replication, pg_monitor, pg_read_all_data, pg_write_all_data

Run security_audit.py to populate.

---

## Row-Level Security (RLS)

### Tables and RLS Flags

All base tables with:
- RLS Enabled
- Force RLS

Run security_audit.py to populate.

### Tables with Tenant-like Columns (Multitenant Indicators)

Heuristic column names: tenant_id, account_id, org_id, organization_id, workspace_id, project_id, customer_id, team_id, company_id, group_id.

Run security_audit.py to populate.

### Tables Missing RLS (Prioritize if Multitenant)

Run security_audit.py to populate.

---

## DML Grants to Broad Roles

Highlights tables with INSERT/UPDATE/DELETE granted to:
- PUBLIC, Supabase roles (anon, authenticated, service_role), or roles with many members.

Run security_audit.py to populate.

---

## PII/PHI Fields and Encryption/Masking Signals (Heuristic)

Heuristics detect columns with names matching email, name, phone, address, ssn, tax_id, passport, dob, ip, credit_card, bank, geo, medical, password, etc.
- Checks default expressions for pgcrypto usage.
- Scans triggers/functions for masking/encryption/redaction hints.

Run security_audit.py to populate.

---

## Recommended Fixes

- Roles and Privileges:
  - Revoke superuser and bypass RLS where not strictly necessary; enforce least privilege.
  - Remove membership in dangerous system roles unless required and controlled.
  - Use narrowly scoped application roles with only the minimal required grants.

- Row-Level Security (RLS):
  - Enable RLS on all multitenant tables:
    - ALTER TABLE schema.table ENABLE ROW LEVEL SECURITY;
  - Define restrictive policies using tenant identifiers:
    - CREATE POLICY tenant_isolation ON schema.table USING (tenant_id = current_setting('app.tenant_id')::uuid);
  - Consider FORCE RLS for critical tables:
    - ALTER TABLE schema.table FORCE ROW LEVEL SECURITY;

- Grants:
  - Revoke DML from PUBLIC and broad/shared roles; grant only to dedicated app roles.
  - Example: REVOKE INSERT, UPDATE, DELETE ON schema.table FROM PUBLIC;

- PII/PHI Protection:
  - Use pgcrypto for sensitive fields at rest (pgp_sym_encrypt, pgp_pub_encrypt; digest/crypt for passwords).
  - Apply masking at the view layer or via triggers for non-privileged readers.
  - Consider storing hashes or searchable tokens to support indexing on protected fields.

---

Troubleshooting
- Permission denied on catalogs: connect with a role that can read system catalogs and pg_stat views.
- SSL errors: add ?sslmode=require (or appropriate sslmode) to the connection URL.
- Supabase: use a service role or ensure your role has required catalog access.
