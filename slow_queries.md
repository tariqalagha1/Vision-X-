# Slow Query Analysis (pg_stat_statements)

This file is a skeleton. Run the analyzer to populate all sections with live data from your PostgreSQL database using pg_stat_statements.

How to run
- Ensure Python and dependencies are installed:
  - pip install -r requirements.txt
- Ensure pg_stat_statements is enabled:
  - postgresql.conf: shared_preload_libraries = 'pg_stat_statements'
  - In the target database (superuser): CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
- Provide a valid PostgreSQL connection string (include sslmode if required):
  - Format: postgresql://USER:PASSWORD@HOST:PORT/DB?sslmode=require
- Run the analyzer:
  - Option A (pass URL): python slow_query_analyzer.py --database-url "postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require" --output slow_queries.md --limit 20
  - Option B (use env var):
    - Windows cmd.exe:
      - set DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require
      - python slow_query_analyzer.py --output slow_queries.md --limit 20
    - PowerShell:
      - $env:DATABASE_URL="postgresql://USER:PASSWORD@HOST:5432/DB?sslmode=require"
      - python slow_query_analyzer.py --output slow_queries.md --limit 20
- Security note: Do not commit credentials to git. Prefer environment variables.

Prerequisites and notes
- pg_stat_statements must be installed and enabled prior to running
- Statistics reset clears historical data (e.g., after server restart or manual reset)
- Heuristics identify likely anti-patterns; validate with EXPLAIN (ANALYZE, BUFFERS)
- Role must have permission to read pg_stat_statements

Placeholders below will be overwritten by the analyzer.

---

- Generated At: <pending>
- Database: <pending>
- Server Version: <pending>
- pg_stat_statements enabled: <pending>
- Method: Top 20 by total time and average time

---

## Top Queries by Total Time

Run slow_query_analyzer.py to populate:
- Rank, Total ms, Calls, Avg ms, Rows/Call, BlkRead/Call, Query

---

## Top Queries by Average Time

Run slow_query_analyzer.py to populate:
- Rank, Avg ms, Calls, Total ms, Rows/Call, BlkRead/Call, Query

---

## Analysis and Optimized Variants

For each query (deduplicated by queryid), the analyzer will include:
- Query (normalized)
- Calls, Total ms, Avg ms, Rows/Call, BlkRead/Call
- Main Table (heuristic), WHERE Columns, ORDER BY
- Findings:
  - N+1 lookup pattern suspected (if applicable)
  - Heavy IO per call indicative of sequential scan on large dataset (if applicable)
  - Potential missing index on filter/order columns (if applicable)
- Optimized Approach (Guidance)
- Suggested Supporting Indexes (to validate)

---

## Notes

- Validate each suggestion with EXPLAIN (ANALYZE, BUFFERS) on representative environments.
- Consider CREATE INDEX CONCURRENTLY for large tables to reduce lock impact.
- For LIKE '%...%', pg_trgm (GIN) can drastically improve performance on text search.
- Re-check pg_stat_statements after deployment to confirm impact.

---

Troubleshooting
- ERROR: pg_stat_statements is not enabled:
  - Ensure shared_preload_libraries includes 'pg_stat_statements', restart Postgres, then CREATE EXTENSION in the DB.
- Permission errors:
  - Ensure the connecting role has USAGE on the extension and read access to stats.
- No rows returned:
  - Stats may have been reset or workload is insufficient; run typical workloads and retry.
- SSL errors:
  - Add ?sslmode=require (or appropriate sslmode) to the connection URL.
