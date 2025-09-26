#!/usr/bin/env python3
"""
Migration Pack Generator (PostgreSQL)

Input: diff_spec.json (or --spec path) describing required schema/index/constraint changes.
Output:
  - migration.sql   (transactional, idempotent forward migration)
  - rollback.sql    (transactional, idempotent inverse migration)
  - tests.sql       (post-migration validation queries/assertions)

Run:
  python generate_migration.py --spec diff_spec.json \
    --migration migration.sql --rollback rollback.sql --tests tests.sql

diff_spec schema (JSON) — minimal supported operations:
{
  "tables": {
    "add_columns": [
      {"schema":"public","table":"users","name":"created_at","type":"timestamptz","nullable":false,"default":"now()"}
    ],
    "alter_columns": [
      {"schema":"public","table":"users","name":"tenant_id","set_not_null":true},
      {"schema":"public","table":"users","name":"email","set_default":null}  // drop default
    ],
    "constraints": {
      "add_unique": [
        {"schema":"public","table":"users","name":"users_email_uniq","columns":["email"]},
        {"schema":"public","table":"users","name":"users_tenant_email_uniq","columns":["tenant_id","email"]}
      ],
      "drop_unique": [
        {"schema":"public","table":"users","name":"users_email_uniq"}
      ],
      "add_check": [
        {"schema":"public","table":"users","name":"users_status_check","expr":"status IN ('active','inactive')"}
      ],
      "drop_check": [
        {"schema":"public","table":"users","name":"users_status_check"}
      ],
      "add_fk": [
        {"schema":"public","table":"orders","name":"orders_user_id_fk","columns":["user_id"],"ref_schema":"public","ref_table":"users","ref_columns":["id"],"on_delete":"cascade","on_update":"no action"}
      ],
      "drop_fk": [
        {"schema":"public","table":"orders","name":"orders_user_id_fk"}
      ]
    }
  },
  "indexes": {
    "create": [
      {"schema":"public","table":"users","name":"idx_users_email","columns":["email"],"unique":false,"method":"btree","where":null}
    ],
    "drop": [
      {"schema":"public","name":"idx_users_email"}
    ]
  },
  "rls": {
    "enable": [
      {"schema":"public","table":"users","force":false}
    ],
    "policies": {
      "create": [
        {"schema":"public","table":"users","name":"tenant_isolation","cmd":"ALL","using":"tenant_id = current_setting('app.tenant_id')::uuid","with_check":null,"roles":null}
      ],
      "drop": [
        {"schema":"public","table":"users","name":"tenant_isolation"}
      ]
    }
  },
  "grants": {
    "grant": [
      {"schema":"public","table":"users","privileges":["SELECT"],"to_roles":["app_reader"]}
    ],
    "revoke": [
      {"schema":"public","table":"users","privileges":["INSERT","UPDATE","DELETE"],"from_roles":["PUBLIC"]}
    ]
  },
  "audit_columns": {
    "ensure": [
      {"schema":"public","table":"users","created_at":true,"updated_at":true,"deleted_at":true}
    ]
  }
}

Notes:
- All statements are generated idempotently via IF NOT EXISTS / catalog checks inside DO blocks.
- Index creation uses CREATE INDEX IF NOT EXISTS (transactional). Avoid CONCURRENTLY to retain transactionality.
- Policy/constraint additions use catalog checks; PostgreSQL lacks IF NOT EXISTS for these in older versions.
"""

import argparse
import json
from typing import Any, Dict, List, Optional


def q_ident(name: str) -> str:
    # Simple identifier quoting (assumes valid identifier)
    if name is None:
        return ""
    if name.isidentifier() and name.lower() == name and '"' not in name:
        return f'"{name}"'
    # Always quote to be safe
    return '"' + name.replace('"', '""') + '"'


def qual_name(schema: str, table: str) -> str:
    return f'{q_ident(schema)}.{q_ident(table)}'


def comma_join_idents(cols: List[str]) -> str:
    return ", ".join(q_ident(c) for c in cols)


def build_add_column(c: Dict[str, Any]) -> str:
    schema, table, name = c["schema"], c["table"], c["name"]
    typ = c["type"]
    nullable = c.get("nullable", True)
    default = c.get("default", None)

    parts = [f'ALTER TABLE {qual_name(schema, table)} ADD COLUMN IF NOT EXISTS {q_ident(name)} {typ}']
    if default is not None:
        if default == "null" or default is None:
            pass
        else:
            parts.append(f'DEFAULT {default}')
    if not nullable:
        parts.append('NOT NULL')
    return " ".join(parts) + ";"


def build_alter_column(ac: Dict[str, Any]) -> List[str]:
    schema, table, name = ac["schema"], ac["table"], ac["name"]
    stmts: List[str] = []
    if ac.get("set_not_null"):
        stmts.append(f'ALTER TABLE {qual_name(schema, table)} ALTER COLUMN {q_ident(name)} SET NOT NULL;')
    if ac.get("drop_not_null"):
        stmts.append(f'ALTER TABLE {qual_name(schema, table)} ALTER COLUMN {q_ident(name)} DROP NOT NULL;')
    if "set_default" in ac:
        val = ac.get("set_default")
        if val is None:
            stmts.append(f'ALTER TABLE {qual_name(schema, table)} ALTER COLUMN {q_ident(name)} DROP DEFAULT;')
        else:
            stmts.append(f'ALTER TABLE {qual_name(schema, table)} ALTER COLUMN {q_ident(name)} SET DEFAULT {val};')
    if "type" in ac and ac["type"]:
        stmts.append(f'ALTER TABLE {qual_name(schema, table)} ALTER COLUMN {q_ident(name)} TYPE {ac["type"]};')
    return stmts


def do_add_unique(u: Dict[str, Any]) -> str:
    schema, table, name, cols = u["schema"], u["table"], u["name"], u["columns"]
    tbl = qual_name(schema, table)
    col_list = comma_join_idents(cols)
    return f"""DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint c
    JOIN pg_class cl ON cl.oid = c.conrelid
    JOIN pg_namespace n ON n.oid = cl.relnamespace
    WHERE c.contype = 'u'
      AND c.conname = '{name}'
      AND n.nspname = '{schema}' AND cl.relname = '{table}'
  ) THEN
    ALTER TABLE {tbl} ADD CONSTRAINT {q_ident(name)} UNIQUE ({col_list});
  END IF;
END $$;"""


def do_drop_unique(u: Dict[str, Any]) -> str:
    schema, table, name = u["schema"], u["table"], u["name"]
    tbl = qual_name(schema, table)
    return f"""DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM pg_constraint c
    JOIN pg_class cl ON cl.oid = c.conrelid
    JOIN pg_namespace n ON n.oid = cl.relnamespace
    WHERE c.contype = 'u'
      AND c.conname = '{name}'
      AND n.nspname = '{schema}' AND cl.relname = '{table}'
  ) THEN
    ALTER TABLE {tbl} DROP CONSTRAINT {q_ident(name)};
  END IF;
END $$;"""


def do_add_check(ch: Dict[str, Any]) -> str:
    schema, table, name, expr = ch["schema"], ch["table"], ch["name"], ch["expr"]
    tbl = qual_name(schema, table)
    return f"""DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint c
    JOIN pg_class cl ON cl.oid = c.conrelid
    JOIN pg_namespace n ON n.oid = cl.relnamespace
    WHERE c.contype = 'c'
      AND c.conname = '{name}'
      AND n.nspname = '{schema}' AND cl.relname = '{table}'
  ) THEN
    ALTER TABLE {tbl} ADD CONSTRAINT {q_ident(name)} CHECK ({expr});
  END IF;
END $$;"""


def do_drop_check(ch: Dict[str, Any]) -> str:
    schema, table, name = ch["schema"], ch["table"], ch["name"]
    tbl = qual_name(schema, table)
    return f"""DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM pg_constraint c
    JOIN pg_class cl ON cl.oid = c.conrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.contype = 'c'
      AND c.conname = '{name}'
      AND n.nspname = '{schema}' AND cl.relname = '{table}'
  ) THEN
    ALTER TABLE {tbl} DROP CONSTRAINT {q_ident(name)};
  END IF;
END $$;"""


def do_add_fk(fk: Dict[str, Any]) -> str:
    schema, table, name = fk["schema"], fk["table"], fk["name"]
    cols = fk["columns"]
    ref_schema, ref_table, ref_cols = fk["ref_schema"], fk["ref_table"], fk["ref_columns"]
    on_delete = fk.get("on_delete")
    on_update = fk.get("on_update")
    od = f" ON DELETE {on_delete.upper()}" if on_delete else ""
    ou = f" ON UPDATE {on_update.upper()}" if on_update else ""
    return f"""DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint c
    JOIN pg_class cl ON cl.oid = c.conrelid
    JOIN pg_namespace n ON n.oid = cl.relnamespace
    WHERE c.contype = 'f'
      AND c.conname = '{name}'
      AND n.nspname = '{schema}' AND cl.relname = '{table}'
  ) THEN
    ALTER TABLE {qual_name(schema, table)}
      ADD CONSTRAINT {q_ident(name)}
      FOREIGN KEY ({comma_join_idents(cols)}) REFERENCES {qual_name(ref_schema, ref_table)} ({comma_join_idents(ref_cols)}){od}{ou};
  END IF;
END $$;"""


def do_drop_fk(fk: Dict[str, Any]) -> str:
    schema, table, name = fk["schema"], fk["table"], fk["name"]
    return f"""DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM pg_constraint c
    JOIN pg_class cl ON cl.oid = c.conrelid
    JOIN pg_namespace n ON n.oid = cl.relnamespace
    WHERE c.contype = 'f'
      AND c.conname = '{name}'
      AND n.nspname = '{schema}' AND cl.relname = '{table}'
  ) THEN
    ALTER TABLE {qual_name(schema, table)} DROP CONSTRAINT {q_ident(name)};
  END IF;
END $$;"""


def create_index(ix: Dict[str, Any]) -> str:
    schema = ix["schema"]
    name = ix["name"]
    table = ix.get("table")
    cols = ix.get("columns", [])
    unique = ix.get("unique", False)
    method = ix.get("method", "btree")
    where = ix.get("where", None)
    uniq = "UNIQUE " if unique else ""
    tbl = qual_name(schema, table) if table else None
    base = f"CREATE {uniq}INDEX IF NOT EXISTS {q_ident(name)}"
    if tbl:
        base += f" ON {tbl} USING {method} ({comma_join_idents(cols)})"
    if where:
        base += f" WHERE {where}"
    return base + ";"


def drop_index(ix: Dict[str, Any]) -> str:
    schema = ix.get("schema")  # may be optional
    name = ix["name"]
    if schema:
        return f"DROP INDEX IF EXISTS {q_ident(schema)}.{q_ident(name)};"
    return f"DROP INDEX IF EXISTS {q_ident(name)};"


def rls_enable(item: Dict[str, Any]) -> str:
    schema, table = item["schema"], item["table"]
    force = item.get("force", False)
    cmds = [
        f"ALTER TABLE {qual_name(schema, table)} ENABLE ROW LEVEL SECURITY;"
    ]
    if force:
        cmds.append(f"ALTER TABLE {qual_name(schema, table)} FORCE ROW LEVEL SECURITY;")
    return "\n".join(cmds)


def policy_create(pol: Dict[str, Any]) -> str:
    schema, table, name = pol["schema"], pol["table"], pol["name"]
    cmd = (pol.get("cmd") or "ALL").upper()
    using = pol.get("using")
    with_check = pol.get("with_check")
    roles = pol.get("roles")  # list or null
    roles_clause = f" TO {', '.join(roles)}" if roles else ""
    using_clause = f" USING ({using})" if using else ""
    with_check_clause = f" WITH CHECK ({with_check})" if with_check else ""
    return f"""DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = '{schema}' AND tablename = '{table}' AND policyname = '{name}'
  ) THEN
    CREATE POLICY {q_ident(name)} ON {qual_name(schema, table)} FOR {cmd}{roles_clause}{using_clause}{with_check_clause};
  END IF;
END $$;"""


def policy_drop(pol: Dict[str, Any]) -> str:
    schema, table, name = pol["schema"], pol["table"], pol["name"]
    return f"""DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = '{schema}' AND tablename = '{table}' AND policyname = '{name}'
  ) THEN
    DROP POLICY {q_ident(name)} ON {qual_name(schema, table)};
  END IF;
END $$;"""


def grant_stmt(g: Dict[str, Any]) -> str:
    schema, table = g["schema"], g["table"]
    privs = ", ".join(g["privileges"])
    roles = ", ".join(g["to_roles"])
    return f"GRANT {privs} ON {qual_name(schema, table)} TO {roles};"


def revoke_stmt(g: Dict[str, Any]) -> str:
    schema, table = g["schema"], g["table"]
    privs = ", ".join(g["privileges"])
    roles = ", ".join(g["from_roles"])
    return f"REVOKE {privs} ON {qual_name(schema, table)} FROM {roles};"


def ensure_audit_cols(item: Dict[str, Any]) -> List[str]:
    schema, table = item["schema"], item["table"]
    out: List[str] = []
    if item.get("created_at"):
        out.append(f'ALTER TABLE {qual_name(schema, table)} ADD COLUMN IF NOT EXISTS "created_at" timestamptz NOT NULL DEFAULT now();')
    if item.get("updated_at"):
        out.append(f'ALTER TABLE {qual_name(schema, table)} ADD COLUMN IF NOT EXISTS "updated_at" timestamptz NOT NULL DEFAULT now();')
    if item.get("deleted_at"):
        out.append(f'ALTER TABLE {qual_name(schema, table)} ADD COLUMN IF NOT EXISTS "deleted_at" timestamptz;')
    return out


def generate(spec: Dict[str, Any]) -> Dict[str, str]:
    mig: List[str] = ["BEGIN;"]
    rbk: List[str] = ["BEGIN;"]
    test: List[str] = ["-- Validation tests; each SELECT should return expected rows"]

    # Tables: add columns
    for c in spec.get("tables", {}).get("add_columns", []):
        mig.append(build_add_column(c))
        # rollback: drop column (safe if exists)
        rbk.append(f'ALTER TABLE {qual_name(c["schema"], c["table"])} DROP COLUMN IF EXISTS {q_ident(c["name"])};')
        test.append(f"-- Check column exists")
        test.append(f"""SELECT 1 AS has_col
FROM information_schema.columns
WHERE table_schema='{c["schema"]}' AND table_name='{c["table"]}' AND column_name='{c["name"]}';""")

    # Tables: alter columns
    for ac in spec.get("tables", {}).get("alter_columns", []):
        for s in build_alter_column(ac):
            mig.append(s)
        # rollback heuristics (best-effort)
        if ac.get("set_not_null"):
            rbk.append(f'ALTER TABLE {qual_name(ac["schema"], ac["table"])} ALTER COLUMN {q_ident(ac["name"])} DROP NOT NULL;')
        if ac.get("drop_not_null"):
            rbk.append(f'ALTER TABLE {qual_name(ac["schema"], ac["table"])} ALTER COLUMN {q_ident(ac["name"])} SET NOT NULL;')
        if "set_default" in ac:
            val = ac.get("set_default")
            if val is None:
                rbk.append(f'-- rollback default is unknown prior value; no-op for {qual_name(ac["schema"], ac["table"])}.{q_ident(ac["name"])}')
            else:
                rbk.append(f'ALTER TABLE {qual_name(ac["schema"], ac["table"])} ALTER COLUMN {q_ident(ac["name"])} DROP DEFAULT;')
        if "type" in ac and ac["type"]:
            rbk.append(f'-- rollback of TYPE change requires explicit prior type; manual action needed for {qual_name(ac["schema"], ac["table"])}.{q_ident(ac["name"])}')

    cons = spec.get("tables", {}).get("constraints", {})

    # Unique
    for u in cons.get("add_unique", []):
        mig.append(do_add_unique(u))
        rbk.append(do_drop_unique(u))
        test.append(f"-- Check unique constraint")
        test.append(f"""SELECT 1 AS has_unique
FROM pg_constraint c
JOIN pg_class cl ON cl.oid = c.conrelid
JOIN pg_namespace n ON n.oid = cl.relnamespace
WHERE c.contype='u' AND c.conname='{u["name"]}' AND n.nspname='{u["schema"]}' AND cl.relname='{u["table"]}';""")

    for u in cons.get("drop_unique", []):
        mig.append(do_drop_unique(u))
        rbk.append(do_add_unique(u))

    # Check
    for ch in cons.get("add_check", []):
        mig.append(do_add_check(ch))
        rbk.append(do_drop_check(ch))
        test.append(f"-- Check CHECK constraint exists")
        test.append(f"""SELECT 1 AS has_check
FROM pg_constraint c
JOIN pg_class cl ON cl.oid = c.conrelid
JOIN pg_namespace n ON n.oid = cl.relnamespace
WHERE c.contype='c' AND c.conname='{ch["name"]}' AND n.nspname='{ch["schema"]}' AND cl.relname='{ch["table"]}';""")

    for ch in cons.get("drop_check", []):
        mig.append(do_drop_check(ch))
        rbk.append(do_add_check(ch))

    # Foreign Keys
    for fk in cons.get("add_fk", []):
        mig.append(do_add_fk(fk))
        rbk.append(do_drop_fk(fk))
        test.append(f"-- Check FK exists")
        test.append(f"""SELECT 1 AS has_fk
FROM pg_constraint c
JOIN pg_class cl ON cl.oid = c.conrelid
JOIN pg_namespace n ON n.oid = cl.relnamespace
WHERE c.contype='f' AND c.conname='{fk["name"]}' AND n.nspname='{fk["schema"]}' AND cl.relname='{fk["table"]}';""")

    for fk in cons.get("drop_fk", []):
        mig.append(do_drop_fk(fk))
        rbk.append(do_add_fk(fk))

    # Indexes
    for ix in spec.get("indexes", {}).get("create", []):
        mig.append(create_index(ix))
        rbk.append(drop_index(ix))
        test.append(f"-- Check index exists")
        if ix.get("schema"):
            test.append(f"""SELECT 1 AS has_index FROM pg_indexes WHERE schemaname='{ix["schema"]}' AND indexname='{ix["name"]}';""")
        else:
            test.append(f"""SELECT 1 AS has_index FROM pg_indexes WHERE indexname='{ix["name"]}';""")

    for ix in spec.get("indexes", {}).get("drop", []):
        mig.append(drop_index(ix))
        rbk.append(create_index(ix))

    # RLS
    for item in spec.get("rls", {}).get("enable", []):
        mig.append(rls_enable(item))
        # rollback: disabling RLS cannot be transactional per table state? It's transactional; do reverse:
        rbk.append(f"ALTER TABLE {qual_name(item['schema'], item['table'])} DISABLE ROW LEVEL SECURITY;")
        if item.get("force"):
            rbk.append(f"ALTER TABLE {qual_name(item['schema'], item['table'])} NO FORCE ROW LEVEL SECURITY;")
        test.append(f"""-- Check RLS enabled
SELECT relrowsecurity, relforcerowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='{item["schema"]}' AND c.relname='{item["table"]}';""")

    for pol in spec.get("rls", {}).get("policies", {}).get("create", []):
        mig.append(policy_create(pol))
        rbk.append(policy_drop(pol))
        test.append(f"""-- Check policy exists
SELECT 1 FROM pg_policies WHERE schemaname='{pol["schema"]}' AND tablename='{pol["table"]}' AND policyname='{pol["name"]}';""")

    for pol in spec.get("rls", {}).get("policies", {}).get("drop", []):
        mig.append(policy_drop(pol))
        rbk.append(policy_create(pol))

    # Grants
    for g in spec.get("grants", {}).get("grant", []):
        mig.append(grant_stmt(g))
        # rollback: revoke
        rbk.append(revoke_stmt({"schema": g["schema"], "table": g["table"], "privileges": g["privileges"], "from_roles": g["to_roles"]}))
    for g in spec.get("grants", {}).get("revoke", []):
        mig.append(revoke_stmt(g))
        # rollback: grant
        rbk.append(grant_stmt({"schema": g["schema"], "table": g["table"], "privileges": g["privileges"], "to_roles": g["from_roles"]}))

    # Audit columns
    for item in spec.get("audit_columns", {}).get("ensure", []):
        for s in ensure_audit_cols(item):
            mig.append(s)
            # rollback drops added columns (best-effort; if pre-existed, dropping may be destructive)
            colname = s.split("ADD COLUMN IF NOT EXISTS ")[1].split(" ")[0]
            rbk.append(f'ALTER TABLE {qual_name(item["schema"], item["table"])} DROP COLUMN IF EXISTS {colname};')

    mig.append("COMMIT;")
    rbk.append("COMMIT;")

    # Final simple aggregate tests
    test.append("-- Summary counts (non-zero expected if operations applied)")
    test.append("SELECT 'constraints' AS category, COUNT(*) AS cnt FROM pg_constraint;")
    test.append("SELECT 'indexes' AS category, COUNT(*) AS cnt FROM pg_indexes;")
    tests_sql = "\n".join(test) + "\n"

    return {"migration": "\n".join(mig) + "\n", "rollback": "\n".join(rbk) + "\n", "tests": tests_sql}


def main():
    ap = argparse.ArgumentParser(description="Generate migration, rollback and tests SQL from diff_spec JSON")
    ap.add_argument("--spec", default="diff_spec.json", help="Path to diff_spec JSON file")
    ap.add_argument("--migration", default="migration.sql", help="Output migration SQL path")
    ap.add_argument("--rollback", default="rollback.sql", help="Output rollback SQL path")
    ap.add_argument("--tests", default="tests.sql", help="Output tests SQL path")
    args = ap.parse_args()

    with open(args.spec, "r", encoding="utf-8") as f:
        spec = json.load(f)

    out = generate(spec)
    with open(args.migration, "w", encoding="utf-8") as f:
        f.write("-- Generated by generate_migration.py (forward migration)\n")
        f.write(out["migration"])
    with open(args.rollback, "w", encoding="utf-8") as f:
        f.write("-- Generated by generate_migration.py (rollback)\n")
        f.write(out["rollback"])
    with open(args.tests, "w", encoding="utf-8") as f:
        f.write("-- Generated by generate_migration.py (validation tests)\n")
        f.write(out["tests"])

    print(f"Wrote {args.migration}, {args.rollback}, {args.tests}")


if __name__ == "__main__":
    main()
