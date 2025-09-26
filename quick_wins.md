# Top 10 Quick Wins (DB Lead Planner)

Ranking is based on high impact, low effort, and manageable risk. These actions can typically be executed rapidly with clear rollback plans.

1) Revoke DML from PUBLIC and Broad Roles
- Area: Security
- Finding: Tables grant INSERT/UPDATE/DELETE to PUBLIC or broad roles
- Impact: 4, Effort: 1, Risk: 2
- Why: Immediate reduction in attack surface and accidental writes
- Action: REVOKE INSERT, UPDATE, DELETE ON schema.table FROM PUBLIC; Then grant narrowly to app roles

2) Enable pg_stat_statements
- Area: Observability
- Finding: pg_stat_statements not enabled
- Impact: 3, Effort: 1, Risk: 1
- Why: Foundation for data-driven performance work; tiny effort
- Action: shared_preload_libraries='pg_stat_statements'; CREATE EXTENSION pg_stat_statements;

3) VALIDATE any NOT VALID constraints
- Area: Integrity
- Finding: Constraints present but not validated
- Impact: 3, Effort: 1, Risk: 2
- Why: Enforces guarantees already modeled; simple ALTER TABLE ... VALIDATE CONSTRAINT
- Action: ALTER TABLE schema.table VALIDATE CONSTRAINT name;

4) Create index on users.email
- Area: Performance
- Finding: Frequent lookups on email
- Impact: 4, Effort: 2, Risk: 2
- Why: High ROI on common auth/account queries
- Action: CREATE INDEX IF NOT EXISTS idx_users_email ON public.users (email);

5) Add supporting indexes for foreign key columns (*_id)
- Area: Performance/Integrity
- Finding: FKs without leftmost supporting indexes
- Impact: 4, Effort: 2, Risk: 2
- Why: Faster joins/deletes; reduces lock contention
- Action: For each FK: CREATE INDEX IF NOT EXISTS idx_tbl_fkcol ON tbl (fkcol);

6) Add partial index on orders(status) WHERE status='active'
- Area: Performance
- Finding: Hot subset queries by status
- Impact: 3, Effort: 2, Risk: 2
- Why: Very selective workloads speed up significantly at low cost
- Action: CREATE INDEX IF NOT EXISTS idx_orders_status_active ON public.orders (created_at) WHERE status='active';

7) Add time-based index on orders.created_at
- Area: Performance
- Finding: Range queries by time
- Impact: 4, Effort: 2, Risk: 2
- Why: Speeds dashboards/feeds/reporting windows
- Action: CREATE INDEX IF NOT EXISTS idx_orders_created_at ON public.orders (created_at);

8) Add CHECK on status values
- Area: Integrity
- Finding: Free-form status/state/type columns
- Impact: 3, Effort: 2, Risk: 2
- Why: Prevents invalid enums; improves data quality
- Action: ALTER TABLE schema.table ADD CONSTRAINT table_status_check CHECK (status IN ('active','inactive'));

9) Embed EXPLAIN (ANALYZE, BUFFERS) workflow for top queries
- Area: Observability/Performance
- Finding: Need systematic plan to tune top queries
- Impact: 3, Effort: 1, Risk: 1
- Why: Low effort, high clarity for next steps after enabling pg_stat_statements
- Action: Add playbooks/scripts to run EXPLAIN for Top N, compare plans, iterate

10) Drop unused large indexes (>10MB, 0 scans) after review
- Area: Performance/Maintenance
- Finding: Large unused indexes identified by stats
- Impact: 3, Effort: 2, Risk: 3
- Why: Saves storage/I/O; validate no hidden usage before drop
- Action: DROP INDEX CONCURRENTLY recommended in production; confirm via recent workload windows

Notes
- Multitenant RLS enablement and PII encryption are critical but may exceed “quick win” effort; keep in near-term roadmap with careful planning.
- Use the generated migration pack tooling to script these items idempotently (generate_migration.py + diff_spec.json).
