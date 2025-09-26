#!/usr/bin/env python3
"""
PostgreSQL Inventory and Health Auditor
- Collects schemas, tables, sizes, row counts
- Collects indexes and usage stats
- Detects foreign keys without supporting indexes
- Reports table/index bloat candidates and autovacuum issues
- Outputs Markdown report

Usage:
  python audit_db.py --database-url "postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require" --output inventory_report.md

Environment:
  DATABASE_URL can be used instead of --database-url

Notes:
- Row counts are estimates from pg_stat_all_tables/pg_class (fast, approximate).
- Bloat detection uses heuristics (dead tuple ratios, xid age, unused index candidates). For exact bloat, consider pgstattuple extension.
"""

import argparse
import os
import sys
import datetime as dt
from typing import List, Dict, Any, Optional

import psycopg2
import psycopg2.extras


EXCLUDED_SCHEMAS = ("pg_catalog", "information_schema", "pg_toast")


def bytes_to_human(num: Optional[int]) -> str:
    if num is None:
        return "-"
    step_unit = 1024.0
    for x in ["B", "KB", "MB", "GB", "TB", "PB"]:
        if num < step_unit:
            return f"{num:,.0f} {x}" if x == "B" else f"{num:,.2f} {x}"
        num /= step_unit
    return f"{num:.2f} PB"


def md_table(rows: List[Dict[str, Any]], columns: List[str], headers: Optional[List[str]] = None) -> str:
    if not headers:
        headers = columns
    lines = []
    # Header
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    # Rows
    for r in rows:
        line_vals = []
        for c in columns:
            v = r.get(c)
            if isinstance(v, (int, float)):
                line_vals.append(f"{v}")
            elif isinstance(v, (list, tuple)):
                line_vals.append(", ".join([str(x) for x in v]))
            elif v is None:
                line_vals.append("-")
            else:
                s = str(v)
                # keep lines compact
                if len(s) > 200:
                    s = s[:197] + "..."
                line_vals.append(s)
        lines.append("| " + " | ".join(line_vals) + " |")
    return "\n".join(lines)


def q_fetch_all(cur, sql: str, params: Optional[tuple] = None) -> List[Dict[str, Any]]:
    cur.execute(sql, params or ())
    return cur.fetchall()


def gather_db_overview(cur) -> Dict[str, Any]:
    cur.execute("SELECT current_database() AS database, current_setting('server_version') AS server_version;")
    dbrow = cur.fetchone()

    cur.execute("SELECT now() - pg_postmaster_start_time() AS uptime;")
    up = cur.fetchone()

    cur.execute("SELECT pg_is_in_recovery() AS in_recovery;")
    rec = cur.fetchone()

    cur.execute("SELECT stats_reset FROM pg_stat_database WHERE datname = current_database();")
    sr = cur.fetchone()

    return {
        "database": dbrow["database"],
        "server_version": dbrow["server_version"],
        "uptime": str(up["uptime"]) if up and up.get("uptime") is not None else "-",
        "in_recovery": rec["in_recovery"],
        "stats_reset": sr["stats_reset"].isoformat() if sr and sr.get("stats_reset") else "-",
        "generated_at": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    }


def gather_tables(cur) -> List[Dict[str, Any]]:
    sql = """
    SELECT
      n.nspname AS schema,
      c.relname AS table,
      COALESCE(s.n_live_tup, c.reltuples)::bigint AS row_estimate,
      pg_relation_size(c.oid)       AS table_bytes,
      pg_indexes_size(c.oid)        AS index_bytes,
      pg_total_relation_size(c.oid) AS total_bytes
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    LEFT JOIN pg_stat_all_tables s ON s.relid = c.oid
    WHERE c.relkind IN ('r','p')
      AND n.nspname NOT IN %s
    ORDER BY total_bytes DESC;
    """
    return q_fetch_all(cur, sql, (EXCLUDED_SCHEMAS,))


def gather_indexes(cur) -> List[Dict[str, Any]]:
    sql = """
    SELECT
      n.nspname AS schema,
      t.relname AS table,
      i.relname AS index,
      ix.indisunique AS is_unique,
      ix.indisprimary AS is_primary,
      COALESCE(si.idx_scan, 0) AS idx_scan,
      COALESCE(si.idx_tup_read, 0) AS idx_tup_read,
      COALESCE(si.idx_tup_fetch, 0) AS idx_tup_fetch,
      pg_relation_size(i.oid) AS index_bytes,
      pg_get_indexdef(i.oid) AS index_def
    FROM pg_index ix
    JOIN pg_class i ON i.oid = ix.indexrelid
    JOIN pg_class t ON t.oid = ix.indrelid
    JOIN pg_namespace n ON n.oid = t.relnamespace
    LEFT JOIN pg_stat_all_indexes si ON si.indexrelid = i.oid
    WHERE n.nspname NOT IN %s
    ORDER BY idx_scan ASC, index_bytes DESC;
    """
    return q_fetch_all(cur, sql, (EXCLUDED_SCHEMAS,))


def gather_missing_fk_indexes(cur) -> List[Dict[str, Any]]:
    # Finds FKs whose referencing columns are not supported by an index
    # that has the FK columns as its leftmost columns (in the same order).
    sql = """
    WITH fks AS (
      SELECT
        con.oid AS con_oid,
        n.nspname AS schema,
        cl.relname AS table,
        con.conname AS fk_name,
        con.conrelid AS table_oid,
        con.conkey AS fk_cols,
        pg_get_constraintdef(con.oid) AS definition
      FROM pg_constraint con
      JOIN pg_class cl ON cl.oid = con.conrelid
      JOIN pg_namespace n ON n.oid = cl.relnamespace
      WHERE con.contype = 'f'
        AND n.nspname NOT IN %s
    ),
    fk_cols_named AS (
      SELECT
        f.schema,
        f.table,
        f.fk_name,
        f.table_oid,
        f.definition,
        ARRAY(
          SELECT a.attname
          FROM unnest(f.fk_cols) WITH ORDINALITY AS u(attnum, attpos)
          JOIN pg_attribute a
            ON a.attrelid = f.table_oid AND a.attnum = u.attnum
          ORDER BY attpos
        ) AS fk_columns
      FROM fks f
    )
    SELECT
      fk.schema, fk.table, fk.fk_name, fk.fk_columns, fk.definition
    FROM fk_cols_named fk
    WHERE NOT EXISTS (
      SELECT 1
      FROM pg_index i
      WHERE i.indrelid = fk.table_oid
        AND i.indisvalid
        AND i.indisready
        AND (i.indkey::int[])[1:array_length((SELECT fk_cols FROM fks WHERE con_oid =
              (SELECT con_oid FROM fks WHERE conrelid = fk.table_oid AND conname = fk.fk_name LIMIT 1)
            ), 1)] = (SELECT fk_cols FROM fks WHERE conrelid = fk.table_oid AND conname = fk.fk_name LIMIT 1)
    )
    ORDER BY fk.schema, fk.table, fk.fk_name;
    """
    # The inner subselect ensures we compare the exact fk_cols array for each constraint.
    # This form is verbose to remain compatible across PG versions regarding array handling.
    return q_fetch_all(cur, sql, (EXCLUDED_SCHEMAS,))


def gather_vacuum_health(cur) -> List[Dict[str, Any]]:
    sql = """
    SELECT
      n.nspname AS schema,
      c.relname AS table,
      s.n_live_tup,
      s.n_dead_tup,
      CASE
        WHEN (s.n_live_tup + s.n_dead_tup) > 0
          THEN round((s.n_dead_tup::numeric / NULLIF((s.n_live_tup + s.n_dead_tup),0)) * 100.0, 2)
        ELSE NULL
      END AS dead_pct,
      s.last_autovacuum,
      s.last_vacuum,
      s.autovacuum_count,
      s.vacuum_count,
      age(c.relfrozenxid) AS xid_age
    FROM pg_stat_all_tables s
    JOIN pg_class c ON c.oid = s.relid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname NOT IN %s
    ORDER BY s.n_dead_tup DESC NULLS LAST;
    """
    return q_fetch_all(cur, sql, (EXCLUDED_SCHEMAS,))


def derive_bloat_autovacuum_findings(vstat: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    now = dt.datetime.utcnow()
    high_dead = []
    high_xid_age = []
    stale_autovac = []

    for r in vstat:
        dead = r.get("n_dead_tup") or 0
        live = r.get("n_live_tup") or 0
        dead_pct = float(r.get("dead_pct") or 0.0)
        xid_age = int(r.get("xid_age") or 0)
        last_av = r.get("last_autovacuum")

        # Heuristics thresholds (tunable)
        if dead >= 10000 and dead_pct >= 20.0:
            high_dead.append(r)

        if xid_age >= 200_000_000:  # early warning threshold
            high_xid_age.append(r)

        if dead >= 50000:
            if last_av is None:
                stale_autovac.append(r)
            else:
                # Consider "stale" if older than 24h and lots of dead tuples
                try:
                    if isinstance(last_av, dt.datetime):
                        age_hours = (now - last_av.replace(tzinfo=None)).total_seconds() / 3600.0
                        if age_hours >= 24.0:
                            stale_autovac.append(r)
                except Exception:
                    pass

    return {
        "high_dead": high_dead,
        "high_xid_age": high_xid_age,
        "stale_autovac": stale_autovac,
    }


def derive_unused_index_candidates(indexes: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    unused = []
    low_use = []
    for idx in indexes:
        scans = int(idx.get("idx_scan") or 0)
        size_b = int(idx.get("index_bytes") or 0)
        is_primary = bool(idx.get("is_primary"))
        # Skip primary keys
        if is_primary:
            continue
        # 10 MB threshold for size
        large_enough = size_b >= 10 * 1024 * 1024
        if scans == 0 and large_enough:
            unused.append(idx)
        elif scans <= 50 and large_enough:
            low_use.append(idx)
    return {"unused": unused, "low_use": low_use}


def write_report(
    path: str,
    overview: Dict[str, Any],
    tables: List[Dict[str, Any]],
    indexes: List[Dict[str, Any]],
    missing_fk_idx: List[Dict[str, Any]],
    vac_stat: List[Dict[str, Any]],
):
    bloat = derive_bloat_autovacuum_findings(vac_stat)
    idx_cands = derive_unused_index_candidates(indexes)

    # Prepare summarized/top lists for readability
    top_tables_by_size = sorted(tables, key=lambda r: int(r["total_bytes"]), reverse=True)[:50]
    top_indexes_by_size = sorted(indexes, key=lambda r: int(r["index_bytes"]), reverse=True)[:50]

    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# Database Inventory Report\n\n")
        f.write(f"- Generated At: {overview['generated_at']}\n")
        f.write(f"- Database: {overview['database']}\n")
        f.write(f"- Server Version: {overview['server_version']}\n")
        f.write(f"- Uptime: {overview['uptime']}\n")
        f.write(f"- In Recovery (Replica): {overview['in_recovery']}\n")
        f.write(f"- Stats Reset: {overview['stats_reset']}\n")
        f.write("\n---\n\n")

        # Tables summary
        f.write("## Schemas, Tables, Sizes, Row Counts (Top by Total Size)\n\n")
        tab_rows = []
        for r in top_tables_by_size:
            tab_rows.append({
                "schema": r["schema"],
                "table": r["table"],
                "row_estimate": int(r["row_estimate"] or 0),
                "table_size": bytes_to_human(r["table_bytes"]),
                "index_size": bytes_to_human(r["index_bytes"]),
                "total_size": bytes_to_human(r["total_bytes"]),
            })
        f.write(md_table(
            tab_rows,
            ["schema", "table", "row_estimate", "table_size", "index_size", "total_size"],
            ["Schema", "Table", "Rows (est.)", "Table Size", "Index Size", "Total Size"]
        ))
        f.write("\n\n")

        # Indexes and usage
        f.write("## Indexes and Usage Stats (Top by Size / Low Scans First)\n\n")
        idx_rows = []
        for r in top_indexes_by_size:
            idx_rows.append({
                "schema": r["schema"],
                "table": r["table"],
                "index": r["index"],
                "is_unique": bool(r["is_unique"]),
                "is_primary": bool(r["is_primary"]),
                "idx_scan": int(r["idx_scan"] or 0),
                "index_size": bytes_to_human(r["index_bytes"]),
                "index_def": r["index_def"],
            })
        f.write(md_table(
            idx_rows,
            ["schema", "table", "index", "is_unique", "is_primary", "idx_scan", "index_size", "index_def"],
            ["Schema", "Table", "Index", "Unique", "Primary", "Scans", "Size", "Definition"]
        ))
        f.write("\n\n")

        # Missing FK indexes
        f.write("## Foreign Keys Without Supporting Indexes\n\n")
        if missing_fk_idx:
            fk_rows = []
            for r in missing_fk_idx:
                fk_rows.append({
                    "schema": r["schema"],
                    "table": r["table"],
                    "fk_name": r["fk_name"],
                    "fk_columns": r["fk_columns"],
                    "definition": r["definition"],
                })
            f.write(md_table(
                fk_rows,
                ["schema", "table", "fk_name", "fk_columns", "definition"],
                ["Schema", "Table", "FK Name", "Columns", "Definition"]
            ))
        else:
            f.write("_No missing supporting indexes detected for foreign keys._\n")
        f.write("\n\n")

        # Bloat and autovacuum findings
        f.write("## Bloat and Autovacuum Findings (Heuristics)\n\n")

        f.write("### Tables with High Dead Tuples (dead_pct ≥ 20% and dead ≥ 10k)\n\n")
        if bloat["high_dead"]:
            hd_rows = []
            for r in bloat["high_dead"]:
                hd_rows.append({
                    "schema": r["schema"],
                    "table": r["table"],
                    "n_live_tup": int(r["n_live_tup"] or 0),
                    "n_dead_tup": int(r["n_dead_tup"] or 0),
                    "dead_pct": r["dead_pct"],
                    "last_autovacuum": r["last_autovacuum"],
                    "autovacuum_count": int(r["autovacuum_count"] or 0),
                })
            f.write(md_table(
                hd_rows,
                ["schema", "table", "n_live_tup", "n_dead_tup", "dead_pct", "last_autovacuum", "autovacuum_count"],
                ["Schema", "Table", "Live Tuples", "Dead Tuples", "Dead %", "Last Autovacuum", "Autovac Count"]
            ))
        else:
            f.write("_No high dead tuple tables detected by heuristic._\n")
        f.write("\n\n")

        f.write("### Tables with High XID Age (≥ 200M)\n\n")
        if bloat["high_xid_age"]:
            xa_rows = []
            for r in bloat["high_xid_age"]:
                xa_rows.append({
                    "schema": r["schema"],
                    "table": r["table"],
                    "xid_age": int(r["xid_age"] or 0),
                    "last_autovacuum": r["last_autovacuum"],
                })
            f.write(md_table(
                xa_rows,
                ["schema", "table", "xid_age", "last_autovacuum"],
                ["Schema", "Table", "XID Age", "Last Autovacuum"]
            ))
        else:
            f.write("_No high XID age tables detected by heuristic._\n")
        f.write("\n\n")

        f.write("### Tables with Stale/Absent Autovacuum and Many Dead Tuples\n\n")
        if bloat["stale_autovac"]:
            sa_rows = []
            for r in bloat["stale_autovac"]:
                sa_rows.append({
                    "schema": r["schema"],
                    "table": r["table"],
                    "n_live_tup": int(r["n_live_tup"] or 0),
                    "n_dead_tup": int(r["n_dead_tup"] or 0),
                    "last_autovacuum": r["last_autovacuum"],
                    "autovacuum_count": int(r["autovacuum_count"] or 0),
                })
            f.write(md_table(
                sa_rows,
                ["schema", "table", "n_live_tup", "n_dead_tup", "last_autovacuum", "autovacuum_count"],
                ["Schema", "Table", "Live Tuples", "Dead Tuples", "Last Autovacuum", "Autovac Count"]
            ))
        else:
            f.write("_No stale autovacuum candidates detected by heuristic._\n")
        f.write("\n\n")

        f.write("### Unused/Low-usage Index Candidates (size ≥ 10MB)\n\n")
        if idx_cands["unused"] or idx_cands["low_use"]:
            if idx_cands["unused"]:
                f.write("#### Unused (0 scans)\n\n")
                u_rows = []
                for r in idx_cands["unused"]:
                    u_rows.append({
                        "schema": r["schema"],
                        "table": r["table"],
                        "index": r["index"],
                        "idx_scan": int(r["idx_scan"] or 0),
                        "index_size": bytes_to_human(r["index_bytes"]),
                        "index_def": r["index_def"],
                    })
                f.write(md_table(
                    u_rows,
                    ["schema", "table", "index", "idx_scan", "index_size", "index_def"],
                    ["Schema", "Table", "Index", "Scans", "Size", "Definition"]
                ))
                f.write("\n\n")
            if idx_cands["low_use"]:
                f.write("#### Low Usage (≤ 50 scans)\n\n")
                l_rows = []
                for r in idx_cands["low_use"]:
                    l_rows.append({
                        "schema": r["schema"],
                        "table": r["table"],
                        "index": r["index"],
                        "idx_scan": int(r["idx_scan"] or 0),
                        "index_size": bytes_to_human(r["index_bytes"]),
                        "index_def": r["index_def"],
                    })
                f.write(md_table(
                    l_rows,
                    ["schema", "table", "index", "idx_scan", "index_size", "index_def"],
                    ["Schema", "Table", "Index", "Scans", "Size", "Definition"]
                ))
                f.write("\n\n")
        else:
            f.write("_No unused/low-usage large indexes detected by heuristic._\n")

        f.write("\n---\n\n")
        f.write("## Appendix: Full Vacuum/Analyze Stats\n\n")
        va_rows = []
        for r in vac_stat:
            va_rows.append({
                "schema": r["schema"],
                "table": r["table"],
                "n_live_tup": int(r["n_live_tup"] or 0),
                "n_dead_tup": int(r["n_dead_tup"] or 0),
                "dead_pct": r["dead_pct"],
                "last_autovacuum": r["last_autovacuum"],
                "last_vacuum": r["last_vacuum"],
                "autovacuum_count": int(r["autovacuum_count"] or 0),
                "vacuum_count": int(r["vacuum_count"] or 0),
                "xid_age": int(r["xid_age"] or 0),
            })
        f.write(md_table(
            va_rows,
            ["schema", "table", "n_live_tup", "n_dead_tup", "dead_pct", "last_autovacuum", "last_vacuum", "autovacuum_count", "vacuum_count", "xid_age"],
            ["Schema", "Table", "Live", "Dead", "Dead %", "Last Autovac", "Last Vacuum", "Autovac Cnt", "Vacuum Cnt", "XID Age"]
        ))
        f.write("\n")


def main():
    parser = argparse.ArgumentParser(description="Run PostgreSQL inventory and health audit, output Markdown.")
    parser.add_argument("--database-url", dest="database_url", default=os.getenv("DATABASE_URL"), help="PostgreSQL connection URL (or set DATABASE_URL)")
    parser.add_argument("--output", "-o", dest="output", default="inventory_report.md", help="Output Markdown file path")
    args = parser.parse_args()

    if not args.database_url:
        print("ERROR: No database URL provided. Use --database-url or set DATABASE_URL.", file=sys.stderr)
        sys.exit(2)

    try:
        # Let psycopg2 parse the DSN/URI as provided. If sslmode is needed, include it in the URL.
        conn = psycopg2.connect(args.database_url, application_name="hexstrike-inventory-auditor")
    except Exception as e:
        print(f"ERROR: Failed to connect to database: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        with conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                overview = gather_db_overview(cur)
                tables = gather_tables(cur)
                indexes = gather_indexes(cur)
                missing_fk_idx = gather_missing_fk_indexes(cur)
                vac_stat = gather_vacuum_health(cur)

        write_report(args.output, overview, tables, indexes, missing_fk_idx, vac_stat)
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
