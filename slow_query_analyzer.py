#!/usr/bin/env python3
"""
PostgreSQL Query Performance Analyzer (pg_stat_statements)
- Lists top N queries by total time and average time
- Identifies common anti-patterns (N+1, heavy seq-scan-like IO, potential missing indexes)
- Proposes optimized approaches and supporting indexes (heuristic)
- Outputs Markdown report slow_queries.md

Usage:
  python slow_query_analyzer.py --database-url "postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require" --output slow_queries.md --limit 20

Environment:
  DATABASE_URL can be used instead of --database-url

Requirements:
  - pg_stat_statements extension must be installed and enabled
    * CREATE EXTENSION pg_stat_statements;            (superuser required)
    * shared_preload_libraries = 'pg_stat_statements' (in postgresql.conf)
  - role needs USAGE on the extension and read access to stats

Notes:
  - Times are reported in milliseconds as exposed by pg_stat_statements.
  - Heuristics do not replace EXPLAIN/EXPLAIN ANALYZE; validate before applying.
"""

import argparse
import os
import sys
import math
import datetime as dt
import re
from typing import List, Dict, Any, Optional, Tuple, Set

import psycopg2
import psycopg2.extras


def bytes_h(n: Optional[int]) -> str:
    if n is None:
        return "-"
    s = float(n)
    for u in ["B", "KB", "MB", "GB", "TB"]:
        if s < 1024:
            return f"{s:,.1f} {u}"
        s /= 1024.0
    return f"{s:.1f} PB"


def md_table(rows: List[Dict[str, Any]], columns: List[str], headers: Optional[List[str]] = None) -> str:
    if not headers:
        headers = columns
    lines = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    for r in rows:
        vals = []
        for c in columns:
            v = r.get(c)
            if isinstance(v, float):
                if math.isnan(v) or math.isinf(v):
                    vals.append("-")
                else:
                    vals.append(f"{v:.3f}")
            elif isinstance(v, (int,)):
                vals.append(str(v))
            elif v is None:
                vals.append("-")
            else:
                s = str(v)
                if len(s) > 180:
                    s = s[:177] + "..."
                s = s.replace("\n", " ")
                vals.append(s)
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def get_server_version(cur) -> Tuple[str, int]:
    cur.execute("SELECT current_setting('server_version') AS v, current_setting('server_version_num')::int AS vn;")
    row = cur.fetchone()
    return row["v"], row["vn"]


def ensure_pg_stat_statements(cur) -> bool:
    cur.execute("SELECT 1 FROM pg_extension WHERE extname = 'pg_stat_statements';")
    row = cur.fetchone()
    return bool(row)


def fetch_pg_stat_statements(cur, limit: int) -> List[Dict[str, Any]]:
    # Accommodate both pre-13 and 13+ columns using COALESCE
    sql = f"""
    SELECT
      userid,
      dbid,
      queryid,
      query,
      calls,
      rows,
      COALESCE(total_exec_time, total_time) AS total_time_ms,
      COALESCE(mean_exec_time, mean_time)   AS mean_time_ms,
      COALESCE(min_exec_time, min_time)     AS min_time_ms,
      COALESCE(max_exec_time, max_time)     AS max_time_ms,
      -- IO metrics (blocks)
      COALESCE(shared_blks_hit, 0)      AS shared_blks_hit,
      COALESCE(shared_blks_read, 0)     AS shared_blks_read,
      COALESCE(shared_blks_dirtied, 0)  AS shared_blks_dirtied,
      COALESCE(shared_blks_written, 0)  AS shared_blks_written,
      COALESCE(temp_blks_read, 0)       AS temp_blks_read,
      COALESCE(temp_blks_written, 0)    AS temp_blks_written,
      COALESCE(blk_read_time, 0)        AS blk_read_time_ms,
      COALESCE(blk_write_time, 0)       AS blk_write_time_ms
    FROM pg_stat_statements
    WHERE dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
    ORDER BY COALESCE(total_exec_time, total_time) DESC
    LIMIT %s;
    """
    cur.execute(sql, (limit * 3,))  # fetch more for broader analysis; reporting will trim
    return cur.fetchall()


def top_by_total(queries: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    return sorted(queries, key=lambda r: float(r["total_time_ms"] or 0.0), reverse=True)[:limit]


def top_by_mean(queries: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    return sorted(queries, key=lambda r: float(r["mean_time_ms"] or 0.0), reverse=True)[:limit]


def rows_per_call(q: Dict[str, Any]) -> float:
    calls = int(q.get("calls") or 0)
    rows = int(q.get("rows") or 0)
    return (rows / calls) if calls > 0 else 0.0


def blk_read_per_call(q: Dict[str, Any]) -> float:
    calls = int(q.get("calls") or 0)
    br = int(q.get("shared_blks_read") or 0)
    return (br / calls) if calls > 0 else 0.0


def is_select_query(sql: str) -> bool:
    return bool(re.match(r"^\s*select\b", sql, flags=re.IGNORECASE))


def extract_main_table(sql: str) -> Optional[str]:
    # crude extraction of first table after FROM
    m = re.search(r"\bfrom\s+([a-zA-Z0-9_\.\"`]+)", sql, flags=re.IGNORECASE)
    if m:
        name = m.group(1).strip().strip('"`')
        return name
    return None


def extract_where_columns(sql: str) -> List[Tuple[Optional[str], str, str]]:
    """
    Returns list of (table, column, operator) heuristically parsed from WHERE clause.
    """
    cols = []
    wm = re.search(r"\bwhere\s+(.+?)(\border\s+by\b|\bgroup\s+by\b|limit\b|$)", sql, flags=re.IGNORECASE | re.DOTALL)
    if not wm:
        return cols
    where = wm.group(1)
    # match "table.col = $1" or "col = $1" or "col IN (...)" or LIKE patterns
    for mm in re.finditer(r"(?:(?P<table>[a-zA-Z_][a-zA-Z0-9_\.]*?)\s*\.\s*)?(?P<col>[a-zA-Z_][a-zA-Z0-9_]*)\s*(?P<op>=|IN|LIKE|ILIKE|>=|<=|>|<)\s", where, flags=re.IGNORECASE):
        tbl = mm.group("table")
        col = mm.group("col")
        op = mm.group("op").upper()
        if tbl:
            tbl = tbl.strip().strip('"')
        cols.append((tbl, col, op))
    return cols


def extract_order_by(sql: str) -> List[Tuple[Optional[str], str, str]]:
    ob_cols = []
    obm = re.search(r"\border\s+by\s+(.+?)(limit\b|$)", sql, flags=re.IGNORECASE | re.DOTALL)
    if not obm:
        return ob_cols
    ob = obm.group(1)
    for mm in re.finditer(r"(?:(?P<table>[a-zA-Z_][a-zA-Z0-9_\.]*?)\s*\.\s*)?(?P<col>[a-zA-Z_][a-zA-Z0-9_]*)\s*(?P<dir>ASC|DESC)?", ob, flags=re.IGNORECASE):
        tbl = mm.group("table")
        col = mm.group("col")
        direc = (mm.group("dir") or "").upper()
        if tbl:
            tbl = tbl.strip().strip('"')
        if col:
            ob_cols.append((tbl, col, direc or "ASC"))
    return ob_cols


def detect_n_plus_one(q: Dict[str, Any]) -> bool:
    # Heuristic: many calls, tiny rows per call, simple SELECT with equality, often LIMIT 1
    calls = int(q.get("calls") or 0)
    rpc = rows_per_call(q)
    sql = q.get("query") or ""
    if not is_select_query(sql):
        return False
    if calls >= 1000 and rpc <= 2.0:
        if re.search(r"\blimit\s+1\b", sql, flags=re.IGNORECASE) or re.search(r"=\s*\$[0-9]+", sql):
            return True
    return False


def detect_seqscan_like(q: Dict[str, Any]) -> bool:
    # Heuristic: high shared blocks read per call + rows per call large
    brpc = blk_read_per_call(q)  # 8KB blocks per call
    rpc = rows_per_call(q)
    # thresholds: > 100 blocks (800KB) per call and rows per call > 1000
    return brpc >= 100 and rpc >= 1000


def detect_missing_index_candidate(q: Dict[str, Any]) -> bool:
    # Heuristic: WHERE present with equality/in/like, blocks read per call > 0
    sql = q.get("query") or ""
    if not re.search(r"\bwhere\b", sql, flags=re.IGNORECASE):
        return False
    return blk_read_per_call(q) > 0


def propose_indexes(sql: str, main_table: Optional[str], where_cols: List[Tuple[Optional[str], str, str]], order_cols: List[Tuple[Optional[str], str, str]]) -> List[str]:
    suggestions: List[str] = []
    seen: Set[str] = set()

    # Equality/in columns -> btree index
    for (tbl, col, op) in where_cols:
        t = tbl or main_table
        if not t or not col:
            continue
        iname = f"idx_{t.replace('.', '_')}_{col.lower()}"
        # skip duplicates
        if iname in seen:
            continue
        seen.add(iname)
        if op in ("=", "IN"):
            suggestions.append(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {iname} ON {t} ({col});")
        elif op in ("LIKE", "ILIKE"):
            # Recommend trigram or text_pattern_ops depending on pattern
            if re.search(r"'\%.*\%'", sql):  # contains %...%
                suggestions.append(f"-- Consider pg_trgm: CREATE EXTENSION IF NOT EXISTS pg_trgm;")
                suggestions.append(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {iname}_trgm ON {t} USING gin ({col} gin_trgm_ops);")
            else:
                suggestions.append(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {iname}_text ON {t} ({col} text_pattern_ops);")
        else:
            # range operators often benefit from btree on the column
            suggestions.append(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {iname}_bt ON {t} ({col});")

    # Order by optimization (covering or ordering index)
    if order_cols:
        # take first order-by column for a simple composite
        (tbl, col, direc) = order_cols[0]
        t = tbl or main_table
        if t and col:
            iname = f"idx_{t.replace('.', '_')}_{col.lower()}_order"
            if iname not in seen:
                seen.add(iname)
                suggestions.append(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {iname} ON {t} ({col} {direc});")

    # LIMIT 1 lookups -> ensure index supports WHERE and ORDER if any
    if re.search(r"\blimit\s+1\b", sql, flags=re.IGNORECASE) and where_cols and main_table:
        wc = ", ".join([c for (_, c, _) in where_cols[:2]])  # first two cols
        iname = f"idx_{main_table.replace('.', '_')}_{'_'.join([c.lower() for (_, c, _) in where_cols[:2]])}_lim1"
        if iname not in seen and wc:
            suggestions.append(f"-- LIMIT 1 pattern: create composite index to satisfy WHERE quickly")
            suggestions.append(f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {iname} ON {main_table} ({wc});")

    return suggestions


def rewrite_guidance_n_plus_one(sql: str, main_table: Optional[str]) -> List[str]:
    return [
        "- Replace per-row lookups with a single JOIN that retrieves related rows in one query.",
        "- If the application iterates over parent rows and fetches children one-by-one, use IN (...) to batch, or preload via JOIN/LATERAL.",
        f"- Example: SELECT ... FROM parents p JOIN {main_table or 'child_table'} c ON c.parent_id = p.id WHERE p.id IN (...);",
    ]


def rewrite_guidance_seqscan(sql: str) -> List[str]:
    return [
        "- Add appropriate predicates and indexes to reduce scanned data.",
        "- Consider partial indexes for highly selective conditions (e.g., WHERE status = 'active').",
        "- Use covering indexes to enable index-only scans where applicable.",
    ]


def rewrite_guidance_missing_index(sql: str) -> List[str]:
    return [
        "- Ensure equality/join/filter columns are indexed (btree).",
        "- Align ORDER BY with index order to avoid sort operations.",
        "- For LIKE '%...%' searches, consider pg_trgm GIN indexes.",
    ]


def build_rewrite_template(sql: str, main_table: Optional[str], where_cols: List[Tuple[Optional[str], str, str]], order_cols: List[Tuple[Optional[str], str, str]]) -> Optional[str]:
    """
    Produce a best-effort rewritten SQL template to address common issues:
    - Consolidate N+1 into a single query pattern
    - Align WHERE and ORDER BY for index usage
    Note: This is a heuristic template, not a guaranteed drop-in replacement.
    """
    try:
        if not main_table and not where_cols:
            return None
        t = main_table or (where_cols[0][0] if where_cols and where_cols[0][0] else None)
        if not t:
            return None

        # WHERE clause from detected columns, use $1..$n placeholders (PostgreSQL style)
        wh_parts: List[str] = []
        for i, (tbl, col, op) in enumerate(where_cols, start=1):
            qualifier = (tbl or t)
            op_txt = op
            param = f"${i}"
            wh_parts.append(f"{qualifier}.{col} {op_txt} {param}")
        where_sql = ("WHERE " + " AND ".join(wh_parts)) if wh_parts else ""

        # ORDER BY (first column only, if present)
        ob_sql = ""
        if order_cols:
            (otbl, ocol, odir) = order_cols[0]
            oq = (otbl or t)
            ob_sql = f"ORDER BY {oq}.{ocol} {odir}"

        # LIMIT 1 if original had it
        lim_sql = "LIMIT 1" if re.search(r"\blimit\s+1\b", sql, flags=re.IGNORECASE) else ""

        template = f"""SELECT /* optimized template */ *
FROM {t}
{where_sql}
{ob_sql}
{lim_sql};"""
        # Normalize extra blank lines
        template = re.sub(r"\n\n+", "\n", template).strip()
        return template
    except Exception:
        return None


def analyze_query(q: Dict[str, Any]) -> Dict[str, Any]:
    sql = q.get("query") or ""
    main_table = extract_main_table(sql)
    where_cols = extract_where_columns(sql)
    order_cols = extract_order_by(sql)

    issues: List[str] = []
    suggestions: List[str] = []
    rewrites: List[str] = []

    if detect_n_plus_one(q):
        issues.append("N+1 lookup pattern suspected")
        rewrites += rewrite_guidance_n_plus_one(sql, main_table)
        suggestions += propose_indexes(sql, main_table, where_cols, order_cols)

    if detect_seqscan_like(q):
        issues.append("Heavy IO per call indicative of sequential scan on large dataset")
        rewrites += rewrite_guidance_seqscan(sql)
        suggestions += propose_indexes(sql, main_table, where_cols, order_cols)

    if detect_missing_index_candidate(q):
        issues.append("Potential missing index on filter/order columns")
        rewrites += rewrite_guidance_missing_index(sql)
        suggestions += propose_indexes(sql, main_table, where_cols, order_cols)

    # Deduplicate suggestions while preserving order
    seen: Set[str] = set()
    dedup_suggestions: List[str] = []
    for s in suggestions:
        if s not in seen:
            dedup_suggestions.append(s)
            seen.add(s)

    rewrite_sql = build_rewrite_template(sql, main_table, where_cols, order_cols)

    return {
        "main_table": main_table,
        "where_cols": where_cols,
        "order_cols": order_cols,
        "issues": issues,
        "rewrites": rewrites,
        "index_suggestions": dedup_suggestions,
        "rewrite_sql": rewrite_sql,
    }


def write_report(
    path: str,
    overview: Dict[str, Any],
    top_total: List[Dict[str, Any]],
    top_mean: List[Dict[str, Any]],
    analyses: Dict[int, Dict[str, Any]],
):
    now = dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Slow Query Analysis (pg_stat_statements)\n\n")
        f.write(f"- Generated At: {now}\n")
        f.write(f"- Database: {overview['database']}\n")
        f.write(f"- Server Version: {overview['server_version']}\n")
        f.write(f"- pg_stat_statements enabled: {overview['pgss_enabled']}\n")
        f.write(f"- Method: Top {overview['limit']} by total time and average time\n")
        f.write("\n---\n\n")

        f.write("## Top Queries by Total Time\n\n")
        rows = []
        for i, q in enumerate(top_total, start=1):
            rpc = rows_per_call(q)
            brpc = blk_read_per_call(q)
            rows.append({
                "#": i,
                "total_ms": round(float(q["total_time_ms"]), 3),
                "calls": int(q["calls"]),
                "avg_ms": round(float(q["mean_time_ms"]), 3),
                "rows/call": round(rpc, 3),
                "blk_read/call": round(brpc, 3),
                "query": q["query"].strip().replace("\n", " "),
            })
        f.write(md_table(rows, ["#", "total_ms", "calls", "avg_ms", "rows/call", "blk_read/call", "query"],
                         ["#", "Total ms", "Calls", "Avg ms", "Rows/Call", "BlkRead/Call", "Query (normalized)"]))
        f.write("\n\n")

        f.write("## Top Queries by Average Time\n\n")
        rows = []
        for i, q in enumerate(top_mean, start=1):
            rpc = rows_per_call(q)
            brpc = blk_read_per_call(q)
            rows.append({
                "#": i,
                "avg_ms": round(float(q["mean_time_ms"]), 3),
                "calls": int(q["calls"]),
                "total_ms": round(float(q["total_time_ms"]), 3),
                "rows/call": round(rpc, 3),
                "blk_read/call": round(brpc, 3),
                "query": q["query"].strip().replace("\n", " "),
            })
        f.write(md_table(rows, ["#", "avg_ms", "calls", "total_ms", "rows/call", "blk_read/call", "query"],
                         ["#", "Avg ms", "Calls", "Total ms", "Rows/Call", "BlkRead/Call", "Query (normalized)"]))
        f.write("\n\n")

        f.write("## Analysis and Optimized Variants\n\n")
        # Union of queries in both lists by queryid to avoid duplicates
        seen_qids: Set[int] = set()
        ordered = top_total + top_mean
        for q in ordered:
            qid = q.get("queryid")
            if qid in seen_qids:
                continue
            seen_qids.add(qid)
            analysis = analyses.get(qid, {})
            f.write(f"### QueryID {qid}\n\n")
            f.write("Query\n\n")
            f.write("```sql\n" + (q["query"] or "").strip() + "\n```\n\n")
            f.write(f"- Calls: {int(q['calls'])}, Total: {round(float(q['total_time_ms']), 3)} ms, Avg: {round(float(q['mean_time_ms']), 3)} ms, Rows/Call: {round(rows_per_call(q), 3)}, BlkRead/Call: {round(blk_read_per_call(q), 3)}\n")
            if analysis.get("main_table"):
                f.write(f"- Main Table (heuristic): {analysis['main_table']}\n")
            if analysis.get("where_cols"):
                wcols = ", ".join([f"{t+'.' if t else ''}{c}({op})" for (t, c, op) in analysis["where_cols"]])
                f.write(f"- WHERE Columns: {wcols}\n")
            if analysis.get("order_cols"):
                ocols = ", ".join([f"{t+'.' if t else ''}{c} {d}" for (t, c, d) in analysis["order_cols"]])
                f.write(f"- ORDER BY: {ocols}\n")

            issues = analysis.get("issues", [])
            if issues:
                f.write("\nFindings\n\n")
                for iss in issues:
                    f.write(f"- {iss}\n")
            else:
                f.write("\nFindings\n\n- No explicit anti-pattern detected heuristically. Validate with EXPLAIN.\n")

            rewrites = analysis.get("rewrites", [])
            if rewrites:
                f.write("\nOptimized Approach (Guidance)\n\n")
                for r in rewrites:
                    f.write(f"- {r}\n")

            rsql = analysis.get("rewrite_sql")
            if rsql:
                f.write("\nRewritten SQL Template (Heuristic)\n\n")
                f.write("```sql\n" + rsql + "\n```\n")

            idx = analysis.get("index_suggestions", [])
            if idx:
                f.write("\nSuggested Supporting Indexes (to validate)\n\n")
                f.write("```sql\n")
                for s in idx:
                    f.write(s + "\n")
                f.write("```\n")

            f.write("\n---\n\n")

        f.write("## Notes\n\n")
        f.write("- Validate each suggestion with EXPLAIN (ANALYZE, BUFFERS) on representative environments.\n")
        f.write("- Consider CREATE INDEX CONCURRENTLY for large tables to reduce lock impact.\n")
        f.write("- For LIKE '%%...%%', pg_trgm (GIN) can drastically improve performance on text search.\n")
        f.write("- Re-check pg_stat_statements after deployment to confirm impact.\n")


def gather_overview(cur, limit: int, pgss_enabled: bool) -> Dict[str, Any]:
    cur.execute("SELECT current_database() AS database;")
    db = cur.fetchone()["database"]
    vtxt, vnum = get_server_version(cur)
    return {
        "database": db,
        "server_version": vtxt,
        "server_version_num": vnum,
        "pgss_enabled": pgss_enabled,
        "limit": limit,
    }


def main():
    parser = argparse.ArgumentParser(description="Analyze pg_stat_statements and generate slow_queries.md")
    parser.add_argument("--database-url", dest="database_url", default=os.getenv("DATABASE_URL"), help="PostgreSQL connection URL (or set DATABASE_URL)")
    parser.add_argument("--output", "-o", dest="output", default="slow_queries.md", help="Output Markdown file path")
    parser.add_argument("--limit", "-n", dest="limit", type=int, default=20, help="Top N queries for ranking sections")
    args = parser.parse_args()

    if not args.database_url:
        print("ERROR: No database URL provided. Use --database-url or set DATABASE_URL.", file=sys.stderr)
        sys.exit(2)

    try:
        conn = psycopg2.connect(args.database_url, application_name="hexstrike-slow-query-analyzer")
    except Exception as e:
        print(f"ERROR: Failed to connect to database: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        with conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                pgss_ok = ensure_pg_stat_statements(cur)
                if not pgss_ok:
                    print("ERROR: pg_stat_statements is not enabled. Enable the extension and shared_preload_libraries, then retry.", file=sys.stderr)
                    sys.exit(3)

                overview = gather_overview(cur, args.limit, pgss_ok)
                allq = fetch_pg_stat_statements(cur, args.limit)
                if not allq:
                    print("WARN: pg_stat_statements returned no rows for this database. Ensure stats are not recently reset and workload exists.", file=sys.stderr)

                ttotal = top_by_total(allq, args.limit)
                tmean = top_by_mean(allq, args.limit)

                analyses: Dict[int, Dict[str, Any]] = {}
                for q in (ttotal + tmean):
                    qid = q.get("queryid")
                    if qid is None or qid in analyses:
                        continue
                    analyses[qid] = analyze_query(q)

                write_report(args.output, overview, ttotal, tmean, analyses)
                print(f"Wrote report to {args.output}")
    except SystemExit:
        raise
    except Exception as e:
        print(f"ERROR: Analysis failed: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        try:
            conn.close()
        except Exception:
            pass


if __name__ == "__main__":
    main()
