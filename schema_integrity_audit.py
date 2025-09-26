#!/usr/bin/env python3
"""
PostgreSQL Schema Integrity Checker
- Validate schema correctness
- Checks:
  * Missing NOT NULL, UNIQUE, CHECK constraints (heuristic-driven)
  * Ensure foreign keys are enforced (FK presence, unvalidated constraints)
  * Verify audit columns (created_at, updated_at, deleted_at)
  * Verify tenant_id + RLS on multitenant tables
- Outputs Markdown report with issues and fixes

Usage:
  python schema_integrity_audit.py --database-url "postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require" --output schema_integrity.md

Environment:
  DATABASE_URL can be used instead of --database-url
Notes:
  - Heuristics are used; validate suggestions before production changes.
  - Exact data profiling (e.g., value distribution) is not performed.
"""

import argparse
import os
import sys
import re
import datetime as dt
from typing import Any, Dict, List, Optional, Tuple, Set, DefaultDict
from collections import defaultdict

import psycopg2
import psycopg2.extras


EXCLUDED_SCHEMAS = ("pg_catalog", "information_schema", "pg_toast")

# Heuristic candidates for constraints
NOT_NULL_CANDIDATE_COLS = {
    "tenant_id", "account_id", "org_id", "organization_id",
    "workspace_id", "project_id", "customer_id", "team_id",
    "company_id", "group_id",
    "email", "username", "external_id",
    "created_at", "updated_at",
}
UNIQUE_CANDIDATE_COLS = {"email", "username", "slug", "external_id"}
CHECK_CANDIDATE_COLS = {"status", "state", "type", "category", "kind"}

TENANT_COL_PATTERNS = [
    "tenant_id", "account_id", "org_id", "organization_id",
    "workspace_id", "project_id", "customer_id", "team_id",
    "company_id", "group_id"
]


def md_table(rows: List[Dict[str, Any]], columns: List[str], headers: Optional[List[str]] = None) -> str:
    if rows is None or len(rows) == 0:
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
                s = s.replace("\n", " ")
                if len(s) > 180:
                    s = s[:177] + "..."
                vals.append(s)
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def gather_overview(cur) -> Dict[str, Any]:
    cur.execute("SELECT current_database() AS database, current_setting('server_version') AS server_version;")
    r = cur.fetchone()
    return {
        "database": r["database"],
        "server_version": r["server_version"],
        "generated_at": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    }


def gather_columns(cur) -> List[Dict[str, Any]]:
    cur.execute("""
        SELECT
          c.table_schema AS schema,
          c.table_name   AS table,
          c.column_name  AS column,
          c.is_nullable  AS is_nullable,
          c.data_type    AS data_type,
          c.udt_name     AS udt_name,
          c.column_default AS column_default,
          c.ordinal_position
        FROM information_schema.columns c
        WHERE c.table_schema NOT IN %s
        ORDER BY c.table_schema, c.table_name, c.ordinal_position;
    """, (EXCLUDED_SCHEMAS,))
    return cur.fetchall()


def gather_constraints(cur) -> Dict[str, Any]:
    # Primary keys
    cur.execute("""
        SELECT
          tc.table_schema AS schema,
          tc.table_name   AS table,
          kc.column_name  AS column,
          kc.ordinal_position,
          tc.constraint_name AS name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kc
          ON kc.constraint_name = tc.constraint_name
         AND kc.table_schema = tc.table_schema
         AND kc.table_name = tc.table_name
        WHERE tc.constraint_type = 'PRIMARY KEY'
          AND tc.table_schema NOT IN %s
        ORDER BY schema, table, name, kc.ordinal_position;
    """, (EXCLUDED_SCHEMAS,))
    pk = cur.fetchall()

    # Unique constraints
    cur.execute("""
        SELECT
          tc.table_schema AS schema,
          tc.table_name   AS table,
          tc.constraint_name AS name,
          kc.column_name  AS column,
          kc.ordinal_position
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kc
          ON kc.constraint_name = tc.constraint_name
         AND kc.table_schema = tc.table_schema
         AND kc.table_name = tc.table_name
        WHERE tc.constraint_type = 'UNIQUE'
          AND tc.table_schema NOT IN %s
        ORDER BY schema, table, name, kc.ordinal_position;
    """, (EXCLUDED_SCHEMAS,))
    unique = cur.fetchall()

    # CHECK constraints
    cur.execute("""
        SELECT
          tc.table_schema AS schema,
          tc.table_name   AS table,
          tc.constraint_name AS name,
          cc.check_clause AS check_clause
        FROM information_schema.table_constraints tc
        JOIN information_schema.check_constraints cc
          ON cc.constraint_name = tc.constraint_name
         AND cc.constraint_schema = tc.constraint_schema
        WHERE tc.constraint_type = 'CHECK'
          AND tc.table_schema NOT IN %s
        ORDER BY schema, table, name;
    """, (EXCLUDED_SCHEMAS,))
    checks = cur.fetchall()

    # Foreign keys
    cur.execute("""
        SELECT
          tc.table_schema AS schema,
          tc.table_name   AS table,
          kc.column_name  AS column,
          tc.constraint_name AS name,
          ccu.table_schema AS ref_schema,
          ccu.table_name   AS ref_table,
          ccu.column_name  AS ref_column
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kc
          ON kc.constraint_name = tc.constraint_name
         AND kc.table_schema = tc.table_schema
         AND kc.table_name = tc.table_name
        JOIN information_schema.constraint_column_usage ccu
          ON ccu.constraint_name = tc.constraint_name
         AND ccu.constraint_schema = tc.constraint_schema
        WHERE tc.constraint_type = 'FOREIGN KEY'
          AND tc.table_schema NOT IN %s
        ORDER BY schema, table, name, kc.ordinal_position;
    """, (EXCLUDED_SCHEMAS,))
    fks = cur.fetchall()

    # Unvalidated constraints (not yet validated or invalid)
    cur.execute("""
        SELECT
          n.nspname AS schema,
          c.relname AS table,
          con.conname AS name,
          con.contype AS contype,
          con.convalidated AS validated
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname NOT IN %s
          AND NOT con.convalidated;
    """, (EXCLUDED_SCHEMAS,))
    unvalidated = cur.fetchall()

    return {"pk": pk, "unique": unique, "checks": checks, "fks": fks, "unvalidated": unvalidated}


def gather_rls(cur) -> Dict[str, Any]:
    cur.execute("""
        SELECT n.nspname AS schema,
               c.relname AS table,
               c.relrowsecurity AS rls_enabled,
               c.relforcerowsecurity AS rls_force
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind = 'r'
          AND n.nspname NOT IN %s
        ORDER BY n.nspname, c.relname;
    """, (EXCLUDED_SCHEMAS,))
    rls_tables = cur.fetchall()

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
    cur.execute("""
        SELECT table_schema AS schema, table_name AS table, array_agg(column_name ORDER BY column_name) AS tenant_cols
        FROM information_schema.columns
        WHERE table_schema NOT IN %s
          AND LOWER(column_name) = ANY(%s)
        GROUP BY table_schema, table_name
        ORDER BY table_schema, table_name;
    """, (EXCLUDED_SCHEMAS, [x.lower() for x in TENANT_COL_PATTERNS]))
    tenant_cols = cur.fetchall()

    return {"rls": rls_tables, "policies": policies, "tenant_cols": tenant_cols}


def build_maps(constraints: Dict[str, Any]):
    # Map unique constraints per table to list of column tuples
    unique_map: DefaultDict[Tuple[str, str], DefaultDict[str, List[str]]] = defaultdict(lambda: defaultdict(list))
    for r in constraints["unique"]:
        unique_map[(r["schema"], r["table"])][r["name"]].append(r["column"])
    unique_cols_map: Dict[Tuple[str, str], List[Tuple[str, ...]]] = {}
    for tbl, cons in unique_map.items():
        unique_cols_map[tbl] = [tuple(cols) for _, cols in cons.items()]

    # Map check constraints per table to list of clauses
    checks_map: DefaultDict[Tuple[str, str], List[str]] = defaultdict(list)
    for r in constraints["checks"]:
        checks_map[(r["schema"], r["table"])].append(r["check_clause"] or "")

    # Map FKs per table: set of columns involved for each FK
    fk_map: DefaultDict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    fk_cols_map: DefaultDict[Tuple[str, str], List[Tuple[str, ...]]] = defaultdict(list)
    fk_group: DefaultDict[Tuple[str, str, str], List[str]] = defaultdict(list)
    for r in constraints["fks"]:
        fk_group[(r["schema"], r["table"], r["name"])].append(r["column"])
    for (schema, table, name), cols in fk_group.items():
        fk_cols_map[(schema, table)].append(tuple(cols))

    # Unvalidated
    unvalidated_set = {(r["schema"], r["table"], r["name"]) for r in constraints["unvalidated"]}

    return unique_cols_map, checks_map, fk_cols_map, unvalidated_set


def analyze_schema(
    cols: List[Dict[str, Any]],
    constraints: Dict[str, Any],
    rls_info: Dict[str, Any]
) -> Dict[str, List[Dict[str, Any]]]:
    unique_cols_map, checks_map, fk_cols_map, unvalidated_set = build_maps(constraints)

    # Index columns by table
    table_cols: DefaultDict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    col_lookup: DefaultDict[Tuple[str, str, str], Dict[str, Any]] = defaultdict(dict)
    for r in cols:
        key_tbl = (r["schema"], r["table"])
        table_cols[key_tbl].append(r)
        col_lookup[(r["schema"], r["table"], r["column"])] = r

    # RLS maps
    rls_flags: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for r in rls_info["rls"]:
        rls_flags[(r["schema"], r["table"])] = {"enabled": r["rls_enabled"], "force": r["rls_force"]}
    policy_count: DefaultDict[Tuple[str, str], int] = defaultdict(int)
    for p in rls_info["policies"]:
        policy_count[(p["schema"], p["table"])] += 1
    tenant_tables: Set[Tuple[str, str]] = {(r["schema"], r["table"]) for r in rls_info["tenant_cols"]}

    # Issues containers
    missing_not_null: List[Dict[str, Any]] = []
    missing_unique: List[Dict[str, Any]] = []
    missing_check: List[Dict[str, Any]] = []
    missing_fk: List[Dict[str, Any]] = []
    unvalidated_constraints: List[Dict[str, Any]] = []

    audit_cols_issues: List[Dict[str, Any]] = []
    multitenant_rls_issues: List[Dict[str, Any]] = []

    # Audit columns desired properties
    def has_default_now(default_expr: Optional[str]) -> bool:
        if not default_expr:
            return False
        d = default_expr.lower()
        return ("now()" in d) or ("current_timestamp" in d) or ("timezone(" in d)

    for tbl, tcols in table_cols.items():
        schema, table = tbl
        # Prepare col set
        cols_by_name = {c["column"]: c for c in tcols}
        colnames_lower = {c["column"].lower() for c in tcols}

        # Missing NOT NULL based on heuristics
        for c in tcols:
            cname = c["column"]
            if c["is_nullable"] == "YES" and cname.lower() in NOT_NULL_CANDIDATE_COLS:
                missing_not_null.append({
                    "schema": schema, "table": table, "column": cname,
                    "reason": "Heuristic critical column should be NOT NULL",
                    "fix": f"ALTER TABLE {schema}.{table} ALTER COLUMN {cname} SET NOT NULL;"
                })

        # Missing UNIQUE based on heuristics
        uniq_sets = unique_cols_map.get(tbl, [])
        uniq_flat = {cols[0].lower() for cols in uniq_sets if len(cols) == 1}
        has_tenant = "tenant_id" in colnames_lower
        for col in UNIQUE_CANDIDATE_COLS:
            if col in colnames_lower:
                # single-column unique?
                if col not in uniq_flat:
                    if has_tenant:
                        missing_unique.append({
                            "schema": schema, "table": table, "column": col,
                            "reason": "Natural key candidate should be unique per tenant",
                            "fix": f"ALTER TABLE {schema}.{table} ADD CONSTRAINT {table}_{col}_tenant_uniq UNIQUE (tenant_id, {col});"
                        })
                    else:
                        missing_unique.append({
                            "schema": schema, "table": table, "column": col,
                            "reason": "Natural key candidate should be globally unique",
                            "fix": f"ALTER TABLE {schema}.{table} ADD CONSTRAINT {table}_{col}_uniq UNIQUE ({col});"
                        })

        # Missing CHECK based on heuristics: look for status-like columns without any CHECK mentioning them
        checks = checks_map.get(tbl, [])
        for name in colnames_lower:
            if name in CHECK_CANDIDATE_COLS:
                mentioned = any(re.search(rf"\b{name}\b", (cl or ""), flags=re.IGNORECASE) for cl in checks)
                if not mentioned:
                    missing_check.append({
                        "schema": schema, "table": table, "column": name,
                        "reason": "Status-like column lacks CHECK constraint",
                        "fix": f"-- Example, adjust allowed values:\nALTER TABLE {schema}.{table} ADD CONSTRAINT {table}_{name}_check CHECK ({name} IN ('active','inactive'));"
                    })

        # Missing FK: any *_id column not part of any FK
        fk_sets = fk_cols_map.get(tbl, [])
        fk_flat: Set[str] = set()
        for s in fk_sets:
            for c in s:
                fk_flat.add(c.lower())
        for c in tcols:
            cname = c["column"]
            cl = cname.lower()
            if cl.endswith("_id") and cl not in {"created_at", "updated_at"}:
                if cl not in fk_flat:
                    guessed_ref = cl[:-3]  # strip _id
                    missing_fk.append({
                        "schema": schema, "table": table, "column": cname,
                        "reason": "Foreign key column without FK constraint",
                        "fix": f"-- Guess target, adjust schema/table as needed:\nALTER TABLE {schema}.{table} ADD CONSTRAINT {table}_{cl}_fk FOREIGN KEY ({cname}) REFERENCES {schema}.{guessed_ref}(id);"
                    })

        # Audit columns checks
        c_created = cols_by_name.get("created_at")
        c_updated = cols_by_name.get("updated_at")
        c_deleted = cols_by_name.get("deleted_at")

        issues: List[str] = []
        fixes: List[str] = []

        if c_created is None:
            issues.append("missing created_at")
            fixes.append(f"ALTER TABLE {schema}.{table} ADD COLUMN created_at timestamptz NOT NULL DEFAULT now();")
        else:
            if c_created["is_nullable"] == "YES":
                issues.append("created_at should be NOT NULL")
                fixes.append(f"ALTER TABLE {schema}.{table} ALTER COLUMN created_at SET NOT NULL;")
            if not has_default_now(c_created.get("column_default")):
                issues.append("created_at missing default now()")
                fixes.append(f"ALTER TABLE {schema}.{table} ALTER COLUMN created_at SET DEFAULT now();")

        if c_updated is None:
            issues.append("missing updated_at")
            fixes.append(f"ALTER TABLE {schema}.{table} ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();")
        else:
            if c_updated["is_nullable"] == "YES":
                issues.append("updated_at should be NOT NULL")
                fixes.append(f"ALTER TABLE {schema}.{table} ALTER COLUMN updated_at SET NOT NULL;")
            if not has_default_now(c_updated.get("column_default")):
                issues.append("updated_at missing default now()")
                fixes.append(f"ALTER TABLE {schema}.{table} ALTER COLUMN updated_at SET DEFAULT now();")
            # Note: ensuring update-on-write trigger is not attempted here.

        if c_deleted is None:
            issues.append("missing deleted_at (soft delete)")
            fixes.append(f"ALTER TABLE {schema}.{table} ADD COLUMN deleted_at timestamptz;")
        else:
            # deleted_at should be nullable (soft delete)
            if c_deleted["is_nullable"] != "YES":
                issues.append("deleted_at should be NULLABLE")
                fixes.append(f"ALTER TABLE {schema}.{table} ALTER COLUMN deleted_at DROP NOT NULL;")

        if issues:
            audit_cols_issues.append({
                "schema": schema, "table": table,
                "issues": ", ".join(issues),
                "fix_example": " ".join(fixes)
            })

        # Multitenant RLS checks
        if (schema, table) in tenant_tables:
            flags = rls_flags.get((schema, table), {"enabled": False, "force": False})
            pcount = policy_count.get((schema, table), 0)
            if not flags.get("enabled") or pcount == 0:
                multitenant_rls_issues.append({
                    "schema": schema, "table": table,
                    "tenant_cols": ", ".join(sorted([c for c in colnames_lower if c in set(TENANT_COL_PATTERNS)])) or "tenant_id",
                    "rls_enabled": flags.get("enabled"),
                    "policy_count": pcount,
                    "fix": (
                        f"ALTER TABLE {schema}.{table} ENABLE ROW LEVEL SECURITY; "
                        f"CREATE POLICY tenant_isolation ON {schema}.{table} USING (tenant_id = current_setting('app.tenant_id')::uuid);"
                    )
                })

    # Unvalidated constraints
    for r in constraints["unvalidated"]:
        unvalidated_constraints.append({
            "schema": r["schema"], "table": r["table"], "constraint": r["name"], "type": r["contype"],
            "fix": f"ALTER TABLE {r['schema']}.{r['table']} VALIDATE CONSTRAINT {r['name']};"
        })

    return {
        "missing_not_null": missing_not_null,
        "missing_unique": missing_unique,
        "missing_check": missing_check,
        "missing_fk": missing_fk,
        "unvalidated_constraints": unvalidated_constraints,
        "audit_cols_issues": audit_cols_issues,
        "multitenant_rls_issues": multitenant_rls_issues,
    }


def write_report(path: str, overview: Dict[str, Any], issues: Dict[str, List[Dict[str, Any]]]):
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Schema Integrity Report\n\n")
        f.write(f"- Generated At: {overview['generated_at']}\n")
        f.write(f"- Database: {overview['database']}\n")
        f.write(f"- Server Version: {overview['server_version']}\n")
        f.write("\n---\n\n")

        # Missing NOT NULL
        f.write("## Missing NOT NULL (Heuristic)\n\n")
        f.write(md_table(
            issues["missing_not_null"],
            ["schema", "table", "column", "reason", "fix"],
            ["Schema", "Table", "Column", "Reason", "Recommended Fix"]
        ))
        f.write("\n\n")

        # Missing UNIQUE
        f.write("## Missing UNIQUE (Heuristic)\n\n")
        f.write(md_table(
            issues["missing_unique"],
            ["schema", "table", "column", "reason", "fix"],
            ["Schema", "Table", "Column", "Reason", "Recommended Fix"]
        ))
        f.write("\n\n")

        # Missing CHECK
        f.write("## Missing CHECK Constraints (Heuristic)\n\n")
        f.write(md_table(
            issues["missing_check"],
            ["schema", "table", "column", "reason", "fix"],
            ["Schema", "Table", "Column", "Reason", "Recommended Fix"]
        ))
        f.write("\n\n")

        # Missing or unenforced FKs
        f.write("## Foreign Keys Missing or Unvalidated\n\n")
        f.write("### Columns Likely Missing FK Constraints\n\n")
        f.write(md_table(
            issues["missing_fk"],
            ["schema", "table", "column", "reason", "fix"],
            ["Schema", "Table", "Column", "Reason", "Recommended Fix"]
        ))
        f.write("\n\n")

        f.write("### Constraints Present but Not Validated\n\n")
        f.write(md_table(
            issues["unvalidated_constraints"],
            ["schema", "table", "constraint", "type", "fix"],
            ["Schema", "Table", "Constraint", "Type", "Recommended Fix"]
        ))
        f.write("\n\n")

        # Audit columns status
        f.write("## Audit Columns (created_at, updated_at, deleted_at)\n\n")
        f.write(md_table(
            issues["audit_cols_issues"],
            ["schema", "table", "issues", "fix_example"],
            ["Schema", "Table", "Issues", "Fix Example"]
        ))
        f.write("\n\n")

        # Multitenant + RLS
        f.write("## Multitenant Tables: tenant_id + RLS\n\n")
        f.write(md_table(
            issues["multitenant_rls_issues"],
            ["schema", "table", "tenant_cols", "rls_enabled", "policy_count", "fix"],
            ["Schema", "Table", "Tenant Cols", "RLS Enabled", "Policy Count", "Recommended Fix"]
        ))
        f.write("\n\n")

        # Summary recommendations
        f.write("## Summary Recommendations\n\n")
        f.write("- Enforce NOT NULL on critical identifiers and audit timestamps.\n")
        f.write("- Ensure natural keys (email/username/slug/external_id) have UNIQUE constraints (per tenant if multitenant).\n")
        f.write("- Add CHECK constraints for status-like columns to constrain allowed values.\n")
        f.write("- Add and VALIDATE foreign key constraints for all *_id columns referencing parent tables.\n")
        f.write("- Enable RLS and create tenant isolation policies on all multitenant tables.\n")
        f.write("- Establish or verify triggers/processes to maintain updated_at on writes as needed.\n")


def main():
    parser = argparse.ArgumentParser(description="Validate schema correctness and generate schema_integrity.md")
    parser.add_argument("--database-url", dest="database_url", default=os.getenv("DATABASE_URL"), help="PostgreSQL connection URL (or set DATABASE_URL)")
    parser.add_argument("--output", "-o", dest="output", default="schema_integrity.md", help="Output Markdown file path")
    args = parser.parse_args()

    if not args.database_url:
        print("ERROR: No database URL provided. Use --database-url or set DATABASE_URL.", file=sys.stderr)
        sys.exit(2)

    try:
        conn = psycopg2.connect(args.database_url, application_name="hexstrike-schema-integrity")
    except Exception as e:
        print(f"ERROR: Failed to connect to database: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        with conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                overview = gather_overview(cur)
                cols = gather_columns(cur)
                constraints = gather_constraints(cur)
                rls_info = gather_rls(cur)

        issues = analyze_schema(cols, constraints, rls_info)
        write_report(args.output, overview, issues)
        print(f"Wrote report to {args.output}")
    except Exception as e:
        print(f"ERROR: Schema integrity check failed: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        try:
            conn.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
