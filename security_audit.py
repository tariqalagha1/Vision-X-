#!/usr/bin/env python3
"""
PostgreSQL Security Audit - Roles, Grants, RLS, and PII/PHI
- Lists roles with superuser or dangerous privileges
- Lists tables missing RLS (prioritize multitenant indicators)
- Highlights tables with INSERT/UPDATE/DELETE grants to broad roles
- Identifies PII/PHI candidate fields and checks for encryption/masking signals
- Outputs Markdown report with findings and recommended fixes

Usage:
  python security_audit.py --database-url "postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require" --output security_report.md

Environment:
  DATABASE_URL can be used instead of --database-url
"""

import argparse
import os
import sys
import datetime as dt
import re
from typing import Any, Dict, List, Optional, Tuple, Set

import psycopg2
import psycopg2.extras


EXCLUDED_SCHEMAS = ("pg_catalog", "information_schema", "pg_toast")
TENANT_COL_PATTERNS = [
    "tenant_id", "account_id", "org_id", "organization_id",
    "workspace_id", "project_id", "customer_id", "team_id",
    "company_id", "group_id"
]
SUPABASE_BROAD_ROLES = {"anon", "authenticated", "service_role"}
DANGEROUS_SYSTEM_ROLES = {
    "pg_execute_server_program",
    "pg_write_server_files",
    "pg_read_server_files",
    "pg_signal_backend",
    "pg_logical_replication",
    "pg_monitor",
    "pg_read_all_data",
    "pg_write_all_data",
}

PII_NAME_PATTERNS = [
    r"\bemail\b",
    r"\b(e_)?mail(_address)?\b",
    r"\b(first_)?name\b",
    r"\blast_?name\b",
    r"\bfull_?name\b",
    r"\bfname\b",
    r"\blname\b",
    r"\bphone\b",
    r"\bmobile\b",
    r"\bmsisdn\b",
    r"\baddress(_line\d*)?\b",
    r"\bcity\b",
    r"\bstate\b",
    r"\bcountry\b",
    r"\b(zip|zipcode|postal(_code)?)\b",
    r"\bssn\b",
    r"\bsin\b",
    r"\bnational(_id|ity)?\b",
    r"\btax_?id|tin\b",
    r"\bpassport\b",
    r"\b(driver|driving)_?licen[cs]e\b",
    r"\bdate_?of_?birth\b|\bdob\b|\bbirth(_date)?\b",
    r"\bip(_address)?\b",
    r"\bmac(_address)?\b",
    r"\b(card|cc|credit)_?(number|no)\b",
    r"\bcvv\b|\bcvc\b",
    r"\biban\b|\bswift\b",
    r"\bbank(_account)?_?number\b",
    r"\bgeo(_)?(lat|lon|lng)\b",
    r"\bmedical\b|\bdiagnosis\b|\bpatient\b|\bmrn\b",
    r"\bpassword\b|\bpasshash\b|\bpasswd\b",
]

# Heuristic keywords to detect masking/encryption related functions
MASK_ENCRYPT_FUNC_HINTS = [
    "mask", "redact", "anonym", "scrub", "sanitize",
    "encrypt", "decrypt", "crypt", "pgp_sym_encrypt", "pgp_pub_encrypt", "digest"
]


def md_table(rows: List[Dict[str, Any]], columns: List[str], headers: Optional[List[str]] = None) -> str:
    if not rows:
        return "_No rows._"
    if not headers:
        headers = columns
    lines = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    for r in rows:
        vals = []
        for c in columns:
            v = r.get(c)
            if v is None:
                vals.append("-")
            else:
                s = str(v)
                if len(s) > 180:
                    s = s[:177] + "..."
                s = s.replace("\n", " ")
                vals.append(s)
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def gather_overview(cur) -> Dict[str, Any]:
    cur.execute("""
        SELECT current_database() AS database,
               current_setting('server_version') AS server_version;
    """)
    dbrow = cur.fetchone()

    cur.execute("SELECT 1 FROM pg_extension WHERE extname = 'pgcrypto';")
    pgcrypto = bool(cur.fetchone())

    return {
        "database": dbrow["database"],
        "server_version": dbrow["server_version"],
        "pgcrypto": pgcrypto,
        "generated_at": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    }


def gather_roles_dangerous(cur) -> Dict[str, Any]:
    # Roles with dangerous attributes
    cur.execute("""
        SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls, rolcanlogin, rolconnlimit
        FROM pg_roles
        ORDER BY rolsuper DESC, rolcreaterole DESC, rolcreatedb DESC, rolreplication DESC, rolbypassrls DESC, rolcanlogin DESC, rolname;
    """)
    roles = cur.fetchall()

    # Membership in dangerous system roles
    cur.execute("""
        SELECT mem.rolname AS member, r.rolname AS role
        FROM pg_auth_members am
        JOIN pg_roles mem ON mem.oid = am.member
        JOIN pg_roles r ON r.oid = am.roleid
        WHERE r.rolname = ANY(%s)
        ORDER BY r.rolname, mem.rolname;
    """, (list(DANGEROUS_SYSTEM_ROLES),))
    sys_roles = cur.fetchall()

    # Role membership counts
    cur.execute("""
        SELECT r.rolname AS role, COUNT(am.member) AS member_count
        FROM pg_roles r
        LEFT JOIN pg_auth_members am ON r.oid = am.roleid
        GROUP BY r.rolname
        ORDER BY member_count DESC, r.rolname;
    """)
    counts = cur.fetchall()

    return {"roles": roles, "sys_role_members": sys_roles, "member_counts": counts}


def gather_rls(cur) -> Dict[str, Any]:
    # RLS toggles on tables
    cur.execute("""
        SELECT n.nspname AS schema,
               c.relname  AS table,
               c.relrowsecurity AS rls_enabled,
               c.relforcerowsecurity AS rls_force
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind = 'r'
          AND n.nspname NOT IN %s
        ORDER BY n.nspname, c.relname;
    """, (EXCLUDED_SCHEMAS,))
    rls_tables = cur.fetchall()

    # Policies
    cur.execute("""
        SELECT p.polname,
               n.nspname AS schema,
               c.relname AS table,
               p.polcmd,
               pg_get_expr(p.polqual, p.polrelid) AS using_clause,
               pg_get_expr(p.polwithcheck, p.polrelid) AS with_check,
               ARRAY(SELECT pg_get_userbyid(u) FROM unnest(p.polroles) u) AS roles
        FROM pg_policy p
        JOIN pg_class c ON c.oid = p.polrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname NOT IN %s
        ORDER BY n.nspname, c.relname, p.polname;
    """, (EXCLUDED_SCHEMAS,))
    policies = cur.fetchall()

    # Tables with tenant-like columns (multitenant indicator)
    cur.execute(f"""
        SELECT table_schema AS schema, table_name AS table, array_agg(column_name ORDER BY column_name) AS tenant_cols
        FROM information_schema.columns
        WHERE table_schema NOT IN %s
          AND LOWER(column_name) ~ ANY(%s)
        GROUP BY table_schema, table_name
        ORDER BY table_schema, table_name;
    """, (EXCLUDED_SCHEMAS, [pat for pat in [r".*\b" + re.escape(x) + r"\b.*" for x in TENANT_COL_PATTERNS]],))
    tenant_cols = cur.fetchall()

    return {"rls": rls_tables, "policies": policies, "tenant_cols": tenant_cols}


def gather_broad_table_grants(cur) -> List[Dict[str, Any]]:
    # DML grants to PUBLIC, Supabase broad roles, or roles with many members (we'll compute in Python)
    cur.execute("""
        SELECT table_schema AS schema,
               table_name   AS table,
               grantee,
               privilege_type
        FROM information_schema.table_privileges
        WHERE table_schema NOT IN %s
          AND privilege_type IN ('INSERT','UPDATE','DELETE')
        ORDER BY table_schema, table_name, grantee, privilege_type;
    """, (EXCLUDED_SCHEMAS,))
    return cur.fetchall()


def gather_role_member_counts(cur) -> Dict[str, int]:
    cur.execute("""
        SELECT r.rolname AS role, COUNT(am.member) AS member_count
        FROM pg_roles r
        LEFT JOIN pg_auth_members am ON r.oid = am.roleid
        GROUP BY r.rolname;
    """)
    rows = cur.fetchall()
    return {r["role"]: int(r["member_count"]) for r in rows}


def gather_pii_columns(cur) -> List[Dict[str, Any]]:
    # PII candidates by column name pattern and common types
    # Also capture default expressions to detect hashing/encryption
    cur.execute("""
        WITH cols AS (
          SELECT
            c.table_schema AS schema,
            c.table_name   AS table,
            c.column_name  AS column,
            c.data_type    AS data_type,
            c.is_nullable  AS is_nullable,
            c.column_default AS column_default
          FROM information_schema.columns c
          WHERE c.table_schema NOT IN %s
        ),
        defs AS (
          SELECT
            n.nspname AS schema,
            cls.relname AS table,
            att.attname AS column,
            pg_get_expr(def.adbin, def.adrelid) AS default_expr
          FROM pg_attribute att
          JOIN pg_class cls ON cls.oid = att.attrelid
          JOIN pg_namespace n ON n.oid = cls.relnamespace
          JOIN pg_attrdef def ON def.adrelid = att.attrelid AND def.adnum = att.attnum
          WHERE n.nspname NOT IN %s
            AND att.attnum > 0
            AND NOT att.attisdropped
        )
        SELECT
          cols.schema,
          cols.table,
          cols.column,
          cols.data_type,
          cols.is_nullable,
          cols.column_default,
          defs.default_expr
        FROM cols
        LEFT JOIN defs
        ON defs.schema = cols.schema AND defs.table = cols.table AND defs.column = cols.column
        ORDER BY cols.schema, cols.table, cols.column;
    """, (EXCLUDED_SCHEMAS, EXCLUDED_SCHEMAS))
    rows = cur.fetchall()

    # Triggers that might imply masking/encryption
    cur.execute("""
        SELECT n.nspname AS schema,
               c.relname AS table,
               t.tgname  AS trigger,
               p.proname AS function
        FROM pg_trigger t
        JOIN pg_class c ON c.oid = t.tgrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_proc p ON p.oid = t.tgfoid
        WHERE NOT t.tgisinternal
          AND n.nspname NOT IN %s
        ORDER BY n.nspname, c.relname, t.tgname;
    """, (EXCLUDED_SCHEMAS,))
    triggers = cur.fetchall()

    trig_map: Dict[Tuple[str, str], List[str]] = {}
    for tr in triggers:
        key = (tr["schema"], tr["table"])
        trig_map.setdefault(key, []).append(tr["function"])

    # Heuristic classify rows as PII if name matches patterns
    pii_rows: List[Dict[str, Any]] = []
    compiled = [re.compile(p, flags=re.IGNORECASE) for p in PII_NAME_PATTERNS]

    for r in rows:
        colname = r["column"]
        if any(p.search(colname) for p in compiled):
            funcs = trig_map.get((r["schema"], r["table"]), [])
            func_hits = [f for f in funcs if any(h in f.lower() for h in MASK_ENCRYPT_FUNC_HINTS)]
            default_expr = (r.get("default_expr") or r.get("column_default") or "") or ""
            default_expr_l = default_expr.lower()
            has_pgcrypto_call = any(h in default_expr_l for h in ["pgp_sym_encrypt", "pgp_pub_encrypt", "crypt(", "digest("])

            pii_rows.append({
                "schema": r["schema"],
                "table": r["table"],
                "column": r["column"],
                "data_type": r["data_type"],
                "nullable": r["is_nullable"],
                "default_expr": default_expr if default_expr else None,
                "masking_triggers": ", ".join(funcs) if funcs else None,
                "mask_encrypt_hint": ", ".join(func_hits) if func_hits else None,
                "pgcrypto_expr_detected": has_pgcrypto_call,
            })

    return pii_rows


def is_broad_role(role: str, member_counts: Dict[str, int]) -> bool:
    if role.upper() == "PUBLIC":
        return True
    if role in SUPABASE_BROAD_ROLES:
        return True
    if member_counts.get(role, 0) >= 5:
        return True
    return False


def write_report(
    path: str,
    overview: Dict[str, Any],
    roles_info: Dict[str, Any],
    rls_info: Dict[str, Any],
    dml_grants: List[Dict[str, Any]],
    member_counts: Dict[str, int],
    pii_rows: List[Dict[str, Any]],
):
    now = overview["generated_at"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Database Security Report\n\n")
        f.write(f"- Generated At: {now}\n")
        f.write(f"- Database: {overview['database']}\n")
        f.write(f"- Server Version: {overview['server_version']}\n")
        f.write(f"- pgcrypto installed: {overview['pgcrypto']}\n")
        f.write("\n---\n\n")

        # Roles with dangerous privileges
        f.write("## Roles with Superuser or Dangerous Privileges\n\n")
        role_rows = []
        for r in roles_info["roles"]:
            if r["rolsuper"] or r["rolcreaterole"] or r["rolcreatedb"] or r["rolreplication"] or r["rolbypassrls"]:
                role_rows.append({
                    "role": r["rolname"],
                    "superuser": r["rolsuper"],
                    "create_role": r["rolcreaterole"],
                    "create_db": r["rolcreatedb"],
                    "replication": r["rolreplication"],
                    "bypass_rls": r["rolbypassrls"],
                    "can_login": r["rolcanlogin"],
                })
        f.write(md_table(role_rows, ["role", "superuser", "create_role", "create_db", "replication", "bypass_rls", "can_login"],
                         ["Role", "Superuser", "CreateRole", "CreateDB", "Replication", "Bypass RLS", "Login"]))
        f.write("\n\n")

        # Dangerous system roles membership
        f.write("### Membership in Dangerous System Roles\n\n")
        sys_rows = []
        for m in roles_info["sys_role_members"]:
            sys_rows.append({"role": m["role"], "member": m["member"]})
        f.write(md_table(sys_rows, ["role", "member"], ["System Role", "Member"]))
        f.write("\n\n")

        # RLS summary
        f.write("## Row-Level Security (RLS)\n\n")
        rls_rows = []
        missing_rls = []
        for t in rls_info["rls"]:
            r = {
                "schema": t["schema"],
                "table": t["table"],
                "rls_enabled": t["rls_enabled"],
                "rls_force": t["rls_force"]
            }
            rls_rows.append(r)
            if not t["rls_enabled"]:
                missing_rls.append(r)
        f.write("### Tables and RLS Flags\n\n")
        f.write(md_table(rls_rows, ["schema", "table", "rls_enabled", "rls_force"], ["Schema", "Table", "RLS Enabled", "Force RLS"]))
        f.write("\n\n")

        # Multitenant indicator
        f.write("### Tables with Tenant-like Columns (Multitenant Indicators)\n\n")
        trows = []
        tset = set()
        for tc in rls_info["tenant_cols"]:
            trows.append({"schema": tc["schema"], "table": tc["table"], "tenant_cols": ", ".join(tc["tenant_cols"])})
            tset.add((tc["schema"], tc["table"]))
        f.write(md_table(trows, ["schema", "table", "tenant_cols"], ["Schema", "Table", "Tenant Columns"]))
        f.write("\n\n")

        f.write("### Tables Missing RLS (Prioritize if Multitenant)\n\n")
        mrows = []
        for m in missing_rls:
            is_multi = (m["schema"], m["table"]) in tset
            mrows.append({"schema": m["schema"], "table": m["table"], "multitenant_indicator": is_multi})
        f.write(md_table(mrows, ["schema", "table", "multitenant_indicator"], ["Schema", "Table", "Multitenant?"]))
        f.write("\n\n")

        # DML grants to broad roles
        f.write("## DML Grants to Broad Roles\n\n")
        brows = []
        for g in dml_grants:
            gr = g["grantee"]
            if is_broad_role(gr, member_counts):
                brows.append({"schema": g["schema"], "table": g["table"], "grantee": gr, "privilege": g["privilege_type"]})
        f.write(md_table(brows, ["schema", "table", "grantee", "privilege"], ["Schema", "Table", "Grantee", "Privilege"]))
        f.write("\n\n")

        # PII detection
        f.write("## PII/PHI Fields and Encryption/Masking Signals (Heuristic)\n\n")
        prows = []
        for p in pii_rows:
            prows.append({
                "schema": p["schema"],
                "table": p["table"],
                "column": p["column"],
                "data_type": p["data_type"],
                "nullable": p["nullable"],
                "pgcrypto_expr": p["pgcrypto_expr_detected"],
                "default_expr": p["default_expr"] or "-",
                "mask_triggers": p["masking_triggers"] or "-",
                "mask_hint_funcs": p["mask_encrypt_hint"] or "-",
            })
        f.write(md_table(
            prows,
            ["schema", "table", "column", "data_type", "nullable", "pgcrypto_expr", "default_expr", "mask_triggers", "mask_hint_funcs"],
            ["Schema", "Table", "Column", "Type", "Nullable", "pgcrypto Expr", "Default Expr", "Masking Triggers", "Mask/Encrypt Hints"]
        ))
        f.write("\n\n")

        # Recommended fixes
        f.write("## Recommended Fixes\n\n")
        f.write("- Roles and Privileges:\n")
        f.write("  - Revoke superuser and bypass RLS where not strictly necessary; use least-privilege roles.\n")
        f.write("  - Avoid membership in dangerous system roles (pg_execute_server_program, pg_write_server_files, etc.).\n")
        f.write("  - For application access, create narrowly scoped roles with only required privileges.\n\n")

        f.write("- Row-Level Security (RLS):\n")
        f.write("  - Enable RLS on all multitenant tables: ALTER TABLE schema.table ENABLE ROW LEVEL SECURITY;\n")
        f.write("  - Define restrictive policies using tenant identifiers, e.g.:\n")
        f.write("    CREATE POLICY tenant_isolation ON schema.table\n")
        f.write("      USING (tenant_id = current_setting('app.tenant_id')::uuid);\n")
        f.write("  - Consider FORCE RLS for critical tables: ALTER TABLE schema.table FORCE ROW LEVEL SECURITY;\n\n")

        f.write("- Grants:\n")
        f.write("  - Revoke DML from PUBLIC and broad/shared roles; grant only to dedicated app roles.\n")
        f.write("  - Example: REVOKE INSERT, UPDATE, DELETE ON schema.table FROM PUBLIC;\n\n")

        f.write("- PII/PHI Protection:\n")
        f.write("  - Use pgcrypto for sensitive fields at rest (e.g., pgp_sym_encrypt for text; digest/crypt for passwords).\n")
        f.write("  - Apply masking at the view layer or via triggers for non-privileged readers.\n")
        f.write("  - Consider partial/functional indexes on encrypted columns if needed (store hashes for lookups).\n\n")

        f.write("Notes:\n")
        f.write("- This report uses heuristics; validate and adjust to your data model and compliance requirements.\n")
        f.write("- Supabase environments: ensure RLS policies align with auth.uid() or JWT claims as appropriate.\n")


def main():
    parser = argparse.ArgumentParser(description="Audit roles, grants, RLS, and PII/PHI; output Markdown.")
    parser.add_argument("--database-url", dest="database_url", default=os.getenv("DATABASE_URL"), help="PostgreSQL connection URL (or set DATABASE_URL)")
    parser.add_argument("--output", "-o", dest="output", default="security_report.md", help="Output Markdown file path")
    args = parser.parse_args()

    if not args.database_url:
        print("ERROR: No database URL provided. Use --database-url or set DATABASE_URL.", file=sys.stderr)
        sys.exit(2)

    try:
        conn = psycopg2.connect(args.database_url, application_name="hexstrike-security-audit")
    except Exception as e:
        print(f"ERROR: Failed to connect to database: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        with conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                overview = gather_overview(cur)
                roles_info = gather_roles_dangerous(cur)
                rls_info = gather_rls(cur)
                dml_grants = gather_broad_table_grants(cur)
                member_counts = gather_role_member_counts(cur)
                pii_rows = gather_pii_columns(cur)

        write_report(args.output, overview, roles_info, rls_info, dml_grants, member_counts, pii_rows)
        print(f"Wrote report to {args.output}")
    except Exception as e:
        print(f"ERROR: Audit failed: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        try:
            conn.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
