# Project Specification (`spec.md`)

## 1. Problem & Goal (Filled in Session 1)
- **Project Name:** TikPlus AI Operations Assistant — Campaign Reporting (MVP v1)
- **Core Problem:** Manual TikTok Ads/Shop campaign reporting is slow and error-prone due to messy source data (duplicates, missing fields, and conflated shop-total vs. ad-attributed revenue). Naively delegating reporting to an unconstrained AI chatbot risks fabricated KPI math and unapproved external actions.
- **Project Goal:** Build a lean, end-to-end local system within a strict **2-day constraint** that proves deterministic TikTok KPI/attribution computation, resilient automation, bounded AI reporting with citations, and Human-in-the-Loop governance—serving as a hands-on learning vehicle and structured architectural walkthrough for verbal interview presentation (no live product demo required).
- **Target Users (Simulated Roles):**
  - **Operations / Marketing Staff (Operator):** Triggers simulated data ingestion, queries weekly/period campaign performance, and generates citation-backed report drafts. Cannot directly dispatch reports.
  - **Team Leader / BOD (Approver):** Reviews report drafts, underlying deterministic KPIs, and data-quality caveats, then approves or rejects final report dispatch.
- **Success Criteria (v1):**
  - End-to-end flow executes from dirty simulated campaign/shop feeds -> deterministic cleaning & KPI computation -> bounded AI draft -> mandatory Leader approval -> idempotent local dispatch + full audit log.
  - Produces concrete operational metrics for interview storytelling (duplicate/missing records caught, retry attempts handled, and estimated manual-vs-automated time saved).

## 2. User Flows & MVP Scope (Filled in Session 1)
- **Core User Flows:**
  1. **Resilient Ingestion & Deterministic KPI Prep:** Operator (or simulated schedule) triggers ingestion from mock ad/shop feeds containing intentional anomalies (duplicate rows, missing fields, separated shop-total vs. ad-attributed revenue, simulated transient errors) -> System retries transient failures with bounded backoff, separates raw vs. normalized records, and computes deterministic KPIs (`GMV`, `Ad Spend`, `Attributed Revenue`, `ROAS`, `CTR`, `CPC`, `CPM`, `CVR`, `CPA`, `AOV`) -> Outputs verified metrics and a data-quality summary.
  2. **Controlled Agent Analysis & Draft Generation:** Operator submits a natural-language reporting request (e.g., *"Summarize this week's campaign performance, identify the lowest-ROAS campaign, and draft a Leader report"*) -> Single Agent resolves timeframe, calls pre-computed KPI tools within a strict step budget, and outputs a structured draft (`pending_approval`) highlighting lowest-ROAS context, data-quality caveats, and explicit data citations -> System persists the draft for review.
  3. **Human-in-the-Loop Approval, Idempotent Dispatch & Audit:** Leader inspects the draft, source metrics, and caveats, then chooses `Approve` or `Reject` (with reason); Operator cannot bypass this gate -> On approval, system dispatches the report to a local simulated outbox using an idempotency key (preventing duplicate dispatches on retries/re-triggers) and records actor, tool calls, decisions, timing, and ROI metrics in the Audit Log.
- **In-Scope (v1 MVP):**
  - [ ] **Simulated Dirty Data Ingestion & Reliability:** Ingest mock campaign/shop feeds with injected duplicates, null/missing values, and transient failure simulation; implement bounded retry/backoff, dead-letter/error tracking, and raw-vs-normalized separation.
  - [ ] **Deterministic KPI & Attribution Engine:** Compute `GMV`, `Ad Spend`, `Attributed Revenue`, `ROAS` (`Attributed Revenue / Ad Spend`, strictly excluding unattributed total shop revenue), `CTR`, `CPC`, `CPM`, `CVR`, `CPA`, and `AOV` via deterministic logic; disallow LLM arithmetic.
  - [ ] **Bounded Single-Agent Analysis & Structured Output:** Constrain tool-calling with step limits and schema validation; generate structured commentary with lowest-ROAS context (volume/conversion scale caveats) and traceable citations.
  - [ ] **2-Role Separation & Approval Gate:** Enforce `Operator` (ingest/query/draft) vs. `Leader` (approve/reject) boundaries; block report dispatch until explicit Leader approval.
  - [ ] **Idempotent Dispatch & Audit/ROI Logging:** Deliver approved reports to a local simulated sink guarded by an idempotency key; persist audit records (actor, tool executions, approval state, latency, estimated time saved vs. manual baseline).
  - [ ] **Minimal Local Execution Surface:** Provide only the bare minimum local interface needed to run, verify, and inspect flows and logs (no visual demo polish).
- **Out-of-Scope (Strictly excluded from v1 — Deferred to v2+):**
  - **KOC/KOL Booking Assistant (Problem 2):** Creator search, engagement ranking, fee/availability checks, and booking invite workflows.
  - **Internal Document RAG & Permission-Aware Search (Problem 3 / Section 8):** Vector databases, chunking, hybrid search, and SOP/Drive Q&A.
  - **Executive Multi-Domain Dashboards & Document Automation (Problems 4 & 5):** Livestream ops, Creative Production tracking, and automated Google Docs proposal generation.
  - **Live External APIs & Real OAuth2:** No live TikTok Business/Shop API, Google Workspace/Sheets, or Lark Bot integration (local mock sources/sinks only).
  - **Multi-Agent Orchestration:** Deferred in favor of deterministic workflow steps + one bounded Single Agent to fit the 2-day scope and avoid unnecessary agent overhead.
  - **Polished Demo UI, Production Auth & Horizontal Scale:** No presentation-grade dashboard styling, full SSO/JWT login flows, CI/CD, or multi-tenant scaling (500+ users).

## 3. System Architecture & Data Model (Filled in Session 2)

### 3.1 Architecture Pattern & Module Boundaries
- **Architecture Pattern:** **Modular Monolith (Local-First, Port-Adapter / Anti-Corruption Layer)** running as a single local backend process serving REST APIs and a bare-minimum local execution UI/CLI. Chosen to satisfy the strict 2-day MVP constraint without distributed infrastructure overhead while maintaining strict one-way module boundaries suitable for future extraction.
- **Module Capability Map (One-Way Dependencies, Acyclic):**
  - `api` (HTTP Boundary): Request schema validation, `APIError` serialization, `auth_context` enforcement, and atomic HTTP `Idempotency-Key` middleware.
  - `auth_context`: Resolves local actors from `actors` table using `X-Actor-Id` + `X-Actor-Token`, enforces `OPERATOR` vs `LEADER` RBAC, and prevents self-approval.
  - `ingestion` (depends on `audit_ledger`): Pulls TikTok-wire-compatible `ADS_FEED` and `SHOP_FEED` payloads via `FeedConnector` (`FIXTURE` or `MOCK_HTTP` mode), executes bounded retry/backoff on HTTP and TikTok-style application errors (`code != 0`), archives raw payloads, translates feeds via an **Anti-Corruption Layer (`TikTokAdsMapper`, `TikTokShopOrderMapper`)**, deduplicates, quarantines invalid records to dead-letter storage, and writes normalized clean tables.
  - `kpi_engine` (depends on `ingestion` clean tables, `audit_ledger`): Pure deterministic `Decimal` computation (zero LLM math) across all 10 KPIs, strictly separating `total_shop_gmv` from `attributed_revenue`, and freezing immutable `kpi_snapshots` + `kpi_campaign_metrics`.
  - `reporting_agent` (depends on `kpi_engine`, `audit_ledger`): Runs a single bounded LLM agent (`max_steps = 6`, `timeout = 30s`) restricted to 3 read-only tools, enforces structured JSON output, and runs a deterministic **Citation & Grounding Verifier** before creating `report_drafts` (`PENDING_APPROVAL`) pinned to one immutable `kpi_snapshot_id`.
  - `governance_dispatch` (depends on `reporting_agent`, `kpi_engine`, `audit_ledger`): Enforces the Leader-only HITL approval/rejection state machine via atomic conditional updates, claims an idempotent outbox row (`dispatch:v1:{draft_id}`), and writes approved reports to `LocalOutboxSink`.
  - `audit_ledger` (leaf module): Append-only event, tool-call, governance-decision, latency, and ROI ledger.

### 3.2 Data Flows
1. **Flow 1 — Resilient TikTok-Shaped Ingestion & Deterministic KPI Prep:**
   - `Operator` (or simulated schedule trigger) calls `POST /api/v1/ingestions` with `scenarioTag` and `connectorMode` (`MOCK_HTTP` | `FIXTURE`).
   - `ingestion` verifies no concurrent `RUNNING` ingestion exists for the same `scenarioTag`, creates `ingestion_runs (RUNNING)`, and invokes `FeedConnector` against `ADS_FEED` (TikTok Marketing API v1.3 `/open_api/v1.3/report/integrated/get/` envelope) and `SHOP_FEED` (TikTok Shop Partner API `202309` `/order/202309/orders/search` envelope).
   - Transient failures (HTTP `429`/`503`/timeout or HTTP `200` with TikTok non-zero error `code` like `40100`) are retried up to `max_attempts = 3` using exponential backoff (`100ms -> 200ms -> 400ms`) + jitter. If retries exhaust, the batch is recorded in `ingestion_dead_letters (TRANSIENT_EXHAUSTED)`, the run is marked `FAILED`, and processing halts without corrupting normalized tables.
   - On successful fetch, every raw item is hashed (`SHA-256`) and persisted untransformed to `raw_ingestion_records` (recording `external_request_id` and `api_page`).
   - **ACL Validation & Separation:**
     - `DUPLICATE`: Matching `(source_type, business_key)` within batch OR matching `(source_type, business_key, payload_hash)` already ingested previously -> counted in `records_duplicate` and skipped.
     - `QUARANTINED`: Missing/null required keys, unparseable string decimals or timestamps, negative spend/amounts/counts, or `clicks > impressions` -> logged to `ingestion_dead_letters (VALIDATION_ERROR)` and excluded from clean tables.
     - `EXCLUDED_STATUS` (`SHOP_FEED` only): Orders with `UNPAID` or `CANCELLED` status -> persisted in `normalized_shop_orders` with `is_gmv_eligible = FALSE` for auditability, excluded from Shop GMV sums.
     - `VALID`: Upserted into `normalized_campaign_daily_metrics` (`ADS_FEED`) or `normalized_shop_orders` (`SHOP_FEED`), then eligible orders (`is_gmv_eligible = TRUE`) are rolled up deterministically into `normalized_shop_daily_metrics`.
   - If `>= 1` valid record exists and `autoBuildSnapshot = true`, `kpi_engine` materializes an immutable `kpi_snapshots` + `kpi_campaign_metrics` set for the ingested date span, sets run status to `COMPLETED` or `COMPLETED_WITH_WARNINGS`, and logs to `audit_logs`.

2. **Flow 2 — Bounded Single-Agent Analysis & Citation Grounding:**
   - `Operator` submits a natural-language query via `POST /api/v1/reports/drafts`.
   - `reporting_agent` initializes `agent_runs (RUNNING, max_steps = 6, timeout = 30s)` and enters a tool-calling loop restricted to `resolve_reporting_period`, `get_period_kpi_summary`, and `list_campaign_kpis`. Every tool invocation is schema-validated and recorded in `agent_tool_calls`.
   - The LLM produces a strict `ReportDraftOutput` JSON object.
   - Before persisting, the deterministic **Citation & Grounding Verifier** checks: (a) JSON schema conformance, (b) every `citationKey` appeared in observed tool outputs for that `agent_run`, (c) every numeric `claimedValue` matches the frozen snapshot exactly, (d) `lowestRoasAnalysis` explicitly includes statistical volume caveats when `isLowVolume = true`, and (e) `dataQualityCaveats` reflects any duplicates/quarantined/excluded/retry counts.
   - On pass, `report_drafts` is saved as `PENDING_APPROVAL` pinned to `kpi_snapshot_id` and `audit_logs` records latency + estimated time saved. On failure or budget exhaustion, `agent_runs` is marked `VERIFICATION_FAILED` or `BUDGET_EXCEEDED` and no draft is created.

3. **Flow 3 — Human-in-the-Loop Approval, Idempotent Dispatch & Audit:**
   - `Leader` inspects `report_drafts` alongside its pinned `kpi_snapshot`, `dataQualitySummary`, and `agent_tool_calls`.
   - **Reject Path:** `Leader` calls `POST /api/v1/reports/drafts/{draftId}/reject` with a required `reason`. Atomic conditional update transitions `PENDING_APPROVAL -> REJECTED` and appends `REPORT_REJECTED` to `audit_logs`. No dispatch occurs.
   - **Approve & Idempotent Dispatch Path:** `Leader` calls `POST /api/v1/reports/drafts/{draftId}/approve` with required `Idempotency-Key` header.
     - HTTP idempotency middleware atomically claims `(actor_id, method, path, idempotency_key)` in `idempotency_records`.
     - `auth_context` verifies `LEADER` role and `actor_id != draft.created_by_actor_id`.
     - Single DB transaction atomically updates `report_drafts` (`PENDING_APPROVAL -> APPROVED`) and inserts into `report_dispatches` (`idempotency_key = "dispatch:v1:" + draftId`, `status = PENDING`).
     - Outside the lock, `LocalOutboxSink` writes the immutable report artifact (`outbox/report_<dispatchId>.json`). On success, `report_dispatches` and `report_drafts` update to `DISPATCHED`. On transient sink failure, `report_dispatches` transitions to `FAILED` while `report_drafts` stays `APPROVED` so `POST /dispatch` can safely retry using the exact same `dispatch:v1:{draftId}` key without duplicating delivery.

### 3.3 Deterministic KPI & Attribution Rules
- All monetary values use fixed-point `NUMERIC` / `Decimal` arithmetic; IEEE 754 `float` is forbidden.
- Period-level ratios are always computed from summed numerators and summed denominators (never averages of daily/campaign ratios).
- Zero denominators (`ad_spend == 0`, `impressions == 0`, `clicks == 0`, `conversions == 0`, `total_shop_orders == 0`) evaluate to `NULL` (JSON `null`) and append an entry to `data_quality_summary.zeroDenominatorWarnings`.
- **Canonical Formulas:**
  - `GMV` (`total_shop_gmv`) = `SUM(normalized_shop_daily_metrics.total_shop_gmv)` (strictly from `SHOP_FEED` eligible orders).
  - `Ad Spend` (`total_ad_spend`) = `SUM(normalized_campaign_daily_metrics.ad_spend)`.
  - `Attributed Revenue` (`total_attributed_revenue`) = `SUM(normalized_campaign_daily_metrics.attributed_revenue)` (strictly from `ADS_FEED`).
  - `Unattributed Shop GMV` = `MAX(0, total_shop_gmv - total_attributed_revenue)` (exposed transparently, **never** included in ROAS).
  - `ROAS` = `attributed_revenue / ad_spend` (`NUMERIC(12, 4)`).
  - `CTR` = `clicks / impressions` (`NUMERIC(12, 6)`, decimal ratio).
  - `CPC` = `ad_spend / clicks` (`NUMERIC(18, 4)`).
  - `CPM` = `(ad_spend / impressions) * 1000` (`NUMERIC(18, 4)`).
  - `CVR` = `conversions / clicks` (`NUMERIC(12, 6)`, decimal ratio).
  - `CPA` = `ad_spend / conversions` (`NUMERIC(18, 4)`).
  - `AOV`: Disambiguated into `ad_aov = attributed_revenue / conversions` and `shop_aov = total_shop_gmv / total_shop_orders` (`NUMERIC(18, 4)`).
- **Low-Volume Caveat Flag (`is_low_volume`):** Set `TRUE` deterministically when `conversions < 10` OR `ad_spend < MIN_SIGNIFICANT_SPEND` (configurable per currency, e.g., `100.00 USD` / `2500000.00 VND`).

### 3.4 Database Schema (15 Tables)
*(Standard SQL types below map directly to PostgreSQL or equivalent typed SQLite columns during `stack-setup`.)*

1. **`actors`**:
   - `id (UUID, PK)`, `code (VARCHAR(64), NOT NULL, UNIQUE)`, `display_name (VARCHAR(120), NOT NULL)`, `role (VARCHAR(16), NOT NULL, CHECK (role IN ('OPERATOR', 'LEADER')))`, `token_hash (CHAR(64), NOT NULL)`, `is_active (BOOLEAN, NOT NULL, DEFAULT TRUE)`, `created_at (TIMESTAMPTZ, NOT NULL)`
2. **`idempotency_records`**:
   - `id (UUID, PK)`, `actor_id (UUID, NOT NULL, FK -> actors.id)`, `http_method (VARCHAR(10), NOT NULL)`, `endpoint_path (VARCHAR(255), NOT NULL)`, `idempotency_key (VARCHAR(128), NOT NULL)`, `request_hash (CHAR(64), NOT NULL)`, `state (VARCHAR(16), NOT NULL, CHECK (state IN ('IN_PROGRESS', 'COMPLETED', 'FAILED')))`, `response_status (INTEGER, NULLABLE)`, `response_body (JSONB, NULLABLE)`, `created_at (TIMESTAMPTZ, NOT NULL)`, `expires_at (TIMESTAMPTZ, NOT NULL)`
   - **Constraints:** `UNIQUE (actor_id, http_method, endpoint_path, idempotency_key)`
3. **`ingestion_runs`**:
   - `id (UUID, PK)`, `triggered_by_actor_id (UUID, NOT NULL, FK -> actors.id)`, `trigger_type (VARCHAR(24), NOT NULL, CHECK (trigger_type IN ('MANUAL', 'SIMULATED_SCHEDULE')))`, `connector_mode (VARCHAR(16), NOT NULL, CHECK (connector_mode IN ('FIXTURE', 'MOCK_HTTP')))`, `scenario_tag (VARCHAR(64), NOT NULL, DEFAULT 'default')`, `status (VARCHAR(32), NOT NULL, CHECK (status IN ('RUNNING', 'COMPLETED', 'COMPLETED_WITH_WARNINGS', 'FAILED')))`, `records_fetched (INTEGER, NOT NULL, DEFAULT 0, CHECK >= 0)`, `records_valid (INTEGER, NOT NULL, DEFAULT 0, CHECK >= 0)`, `records_duplicate (INTEGER, NOT NULL, DEFAULT 0, CHECK >= 0)`, `records_excluded_status (INTEGER, NOT NULL, DEFAULT 0, CHECK >= 0)`, `records_quarantined (INTEGER, NOT NULL, DEFAULT 0, CHECK >= 0)`, `retry_attempts (INTEGER, NOT NULL, DEFAULT 0, CHECK >= 0)`, `duration_ms (INTEGER, NULLABLE, CHECK >= 0)`, `error_summary (TEXT, NULLABLE)`, `started_at (TIMESTAMPTZ, NOT NULL)`, `completed_at (TIMESTAMPTZ, NULLABLE)`
   - **Constraint / Partial Index:** At most one active `RUNNING` run per `scenario_tag` (`UNIQUE (scenario_tag) WHERE status = 'RUNNING'`).
4. **`raw_ingestion_records`**:
   - `id (UUID, PK)`, `ingestion_run_id (UUID, NOT NULL, FK -> ingestion_runs.id ON DELETE RESTRICT)`, `source_type (VARCHAR(16), NOT NULL, CHECK (source_type IN ('ADS_FEED', 'SHOP_FEED')))`, `external_request_id (VARCHAR(64), NULLABLE)`, `api_page (INTEGER, NOT NULL, DEFAULT 1, CHECK >= 1)`, `source_row_number (INTEGER, NOT NULL, CHECK >= 1)`, `business_key (VARCHAR(128), NULLABLE)`, `payload_hash (CHAR(64), NOT NULL)`, `raw_payload (JSONB, NOT NULL)`, `validation_status (VARCHAR(24), NOT NULL, CHECK (validation_status IN ('VALID', 'DUPLICATE', 'EXCLUDED_STATUS', 'QUARANTINED')))`, `validation_errors (JSONB, NULLABLE)`, `created_at (TIMESTAMPTZ, NOT NULL)`
   - **Indexes:** `(ingestion_run_id, source_type)`, `(source_type, business_key, payload_hash)`
5. **`ingestion_dead_letters`**:
   - `id (UUID, PK)`, `ingestion_run_id (UUID, NOT NULL, FK -> ingestion_runs.id ON DELETE RESTRICT)`, `raw_record_id (UUID, NULLABLE, FK -> raw_ingestion_records.id ON DELETE RESTRICT)`, `source_type (VARCHAR(16), NOT NULL, CHECK (source_type IN ('ADS_FEED', 'SHOP_FEED')))`, `failure_category (VARCHAR(24), NOT NULL, CHECK (failure_category IN ('TRANSIENT_EXHAUSTED', 'VALIDATION_ERROR')))`, `error_code (VARCHAR(64), NOT NULL)`, `error_message (TEXT, NOT NULL)`, `retry_count (INTEGER, NOT NULL, DEFAULT 0, CHECK >= 0)`, `payload_snapshot (JSONB, NOT NULL)`, `resolved_status (VARCHAR(16), NOT NULL, DEFAULT 'OPEN', CHECK (resolved_status IN ('OPEN', 'REPROCESSED', 'IGNORED')))`, `created_at (TIMESTAMPTZ, NOT NULL)`
6. **`normalized_campaign_daily_metrics`**:
   - `id (UUID, PK)`, `ingestion_run_id (UUID, NOT NULL, FK -> ingestion_runs.id)`, `raw_record_id (UUID, NOT NULL, UNIQUE, FK -> raw_ingestion_records.id)`, `campaign_id (VARCHAR(64), NOT NULL)`, `campaign_name (VARCHAR(255), NOT NULL)`, `stat_date (DATE, NOT NULL)`, `currency (CHAR(3), NOT NULL, DEFAULT 'USD')`, `impressions (BIGINT, NOT NULL, CHECK >= 0)`, `clicks (BIGINT, NOT NULL, CHECK (clicks >= 0 AND clicks <= impressions))`, `ad_spend (NUMERIC(18, 2), NOT NULL, CHECK >= 0)`, `conversions (INTEGER, NOT NULL, CHECK >= 0)`, `attributed_revenue (NUMERIC(18, 2), NOT NULL, CHECK >= 0)`, `updated_at (TIMESTAMPTZ, NOT NULL)`
   - **Constraints:** `UNIQUE (campaign_id, stat_date)`
7. **`normalized_shop_orders`**:
   - `id (UUID, PK)`, `ingestion_run_id (UUID, NOT NULL, FK -> ingestion_runs.id)`, `raw_record_id (UUID, NOT NULL, UNIQUE, FK -> raw_ingestion_records.id)`, `shop_id (VARCHAR(64), NOT NULL)`, `external_order_id (VARCHAR(64), NOT NULL)`, `order_status (VARCHAR(32), NOT NULL)`, `paid_at (TIMESTAMPTZ, NULLABLE)`, `stat_date (DATE, NOT NULL)`, `currency (CHAR(3), NOT NULL, DEFAULT 'USD')`, `total_amount (NUMERIC(18, 2), NOT NULL, CHECK >= 0)`, `is_gmv_eligible (BOOLEAN, NOT NULL)`, `updated_at (TIMESTAMPTZ, NOT NULL)`
   - **Constraints:** `UNIQUE (shop_id, external_order_id)`, `CHECK ((NOT is_gmv_eligible) OR (paid_at IS NOT NULL AND order_status IN ('AWAITING_SHIPMENT', 'AWAITING_COLLECTION', 'IN_TRANSIT', 'DELIVERED', 'COMPLETED')))`
8. **`normalized_shop_daily_metrics`**:
   - `id (UUID, PK)`, `ingestion_run_id (UUID, NOT NULL, FK -> ingestion_runs.id)`, `shop_id (VARCHAR(64), NOT NULL)`, `stat_date (DATE, NOT NULL)`, `currency (CHAR(3), NOT NULL, DEFAULT 'USD')`, `total_shop_gmv (NUMERIC(18, 2), NOT NULL, CHECK >= 0)`, `total_shop_orders (INTEGER, NOT NULL, CHECK >= 0)`, `updated_at (TIMESTAMPTZ, NOT NULL)`
   - **Constraints:** `UNIQUE (shop_id, stat_date)`
9. **`kpi_snapshots`**:
   - `id (UUID, PK)`, `period_start (DATE, NOT NULL)`, `period_end (DATE, NOT NULL, CHECK (period_end >= period_start))`, `currency (CHAR(3), NOT NULL)`, `total_shop_gmv (NUMERIC(18, 2), NOT NULL)`, `total_shop_orders (INTEGER, NOT NULL)`, `total_ad_spend (NUMERIC(18, 2), NOT NULL)`, `total_attributed_revenue (NUMERIC(18, 2), NOT NULL)`, `unattributed_shop_gmv (NUMERIC(18, 2), NOT NULL)`, `total_impressions (BIGINT, NOT NULL)`, `total_clicks (BIGINT, NOT NULL)`, `total_conversions (INTEGER, NOT NULL)`, `roas (NUMERIC(12, 4), NULLABLE)`, `ctr (NUMERIC(12, 6), NULLABLE)`, `cpc (NUMERIC(18, 4), NULLABLE)`, `cpm (NUMERIC(18, 4), NULLABLE)`, `cvr (NUMERIC(12, 6), NULLABLE)`, `cpa (NUMERIC(18, 4), NULLABLE)`, `ad_aov (NUMERIC(18, 4), NULLABLE)`, `shop_aov (NUMERIC(18, 4), NULLABLE)`, `source_ingestion_run_ids (JSONB, NOT NULL)`, `data_quality_summary (JSONB, NOT NULL)`, `created_by_actor_id (UUID, NOT NULL, FK -> actors.id)`, `created_at (TIMESTAMPTZ, NOT NULL)`
10. **`kpi_campaign_metrics`**:
    - `id (UUID, PK)`, `kpi_snapshot_id (UUID, NOT NULL, FK -> kpi_snapshots.id ON DELETE CASCADE)`, `campaign_id (VARCHAR(64), NOT NULL)`, `campaign_name (VARCHAR(255), NOT NULL)`, `impressions (BIGINT, NOT NULL)`, `clicks (BIGINT, NOT NULL)`, `ad_spend (NUMERIC(18, 2), NOT NULL)`, `conversions (INTEGER, NOT NULL)`, `attributed_revenue (NUMERIC(18, 2), NOT NULL)`, `roas (NUMERIC(12, 4), NULLABLE)`, `ctr (NUMERIC(12, 6), NULLABLE)`, `cpc (NUMERIC(18, 4), NULLABLE)`, `cpm (NUMERIC(18, 4), NULLABLE)`, `cvr (NUMERIC(12, 6), NULLABLE)`, `cpa (NUMERIC(18, 4), NULLABLE)`, `ad_aov (NUMERIC(18, 4), NULLABLE)`, `is_low_volume (BOOLEAN, NOT NULL)`, `volume_caveat_reason (VARCHAR(255), NULLABLE)`, `citation_key (VARCHAR(128), NOT NULL)`
    - **Constraints:** `UNIQUE (kpi_snapshot_id, campaign_id)`
11. **`agent_runs`**:
    - `id (UUID, PK)`, `requested_by_actor_id (UUID, NOT NULL, FK -> actors.id)`, `kpi_snapshot_id (UUID, NULLABLE, FK -> kpi_snapshots.id)`, `prompt_text (TEXT, NOT NULL)`, `status (VARCHAR(24), NOT NULL, CHECK (status IN ('RUNNING', 'COMPLETED', 'FAILED', 'BUDGET_EXCEEDED', 'VERIFICATION_FAILED')))`, `step_count (INTEGER, NOT NULL, DEFAULT 0, CHECK >= 0)`, `max_steps (INTEGER, NOT NULL, DEFAULT 6, CHECK > 0)`, `model_name (VARCHAR(64), NOT NULL)`, `duration_ms (INTEGER, NULLABLE, CHECK >= 0)`, `error_code (VARCHAR(64), NULLABLE)`, `error_message (TEXT, NULLABLE)`, `started_at (TIMESTAMPTZ, NOT NULL)`, `completed_at (TIMESTAMPTZ, NULLABLE)`
12. **`agent_tool_calls`**:
    - `id (UUID, PK)`, `agent_run_id (UUID, NOT NULL, FK -> agent_runs.id ON DELETE CASCADE)`, `step_index (INTEGER, NOT NULL, CHECK >= 1)`, `tool_name (VARCHAR(64), NOT NULL)`, `tool_input (JSONB, NOT NULL)`, `tool_output_summary (JSONB, NOT NULL)`, `status (VARCHAR(16), NOT NULL, CHECK (status IN ('SUCCESS', 'ERROR', 'REJECTED')))`, `duration_ms (INTEGER, NOT NULL, CHECK >= 0)`, `created_at (TIMESTAMPTZ, NOT NULL)`
    - **Constraints:** `UNIQUE (agent_run_id, step_index)`
13. **`report_drafts`**:
    - `id (UUID, PK)`, `agent_run_id (UUID, NOT NULL, UNIQUE, FK -> agent_runs.id)`, `kpi_snapshot_id (UUID, NOT NULL, FK -> kpi_snapshots.id)`, `created_by_actor_id (UUID, NOT NULL, FK -> actors.id)`, `title (VARCHAR(255), NOT NULL)`, `period_start (DATE, NOT NULL)`, `period_end (DATE, NOT NULL)`, `status (VARCHAR(24), NOT NULL, CHECK (status IN ('PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'DISPATCHED')))`, `structured_content (JSONB, NOT NULL)`, `citations (JSONB, NOT NULL)`, `decided_by_actor_id (UUID, NULLABLE, FK -> actors.id)`, `decided_at (TIMESTAMPTZ, NULLABLE)`, `rejection_reason (TEXT, NULLABLE)`, `created_at (TIMESTAMPTZ, NOT NULL)`, `updated_at (TIMESTAMPTZ, NOT NULL)`
    - **Constraints:** `CHECK (decided_by_actor_id IS NULL OR decided_by_actor_id <> created_by_actor_id)`, `CHECK (status <> 'REJECTED' OR (rejection_reason IS NOT NULL AND length(trim(rejection_reason)) > 0))`
14. **`report_dispatches`**:
    - `id (UUID, PK)`, `report_draft_id (UUID, NOT NULL, UNIQUE, FK -> report_drafts.id ON DELETE RESTRICT)`, `approved_by_actor_id (UUID, NOT NULL, FK -> actors.id)`, `idempotency_key (VARCHAR(128), NOT NULL, UNIQUE)`, `sink_channel (VARCHAR(32), NOT NULL, DEFAULT 'LOCAL_OUTBOX')`, `sink_reference (VARCHAR(255), NULLABLE)`, `payload_snapshot (JSONB, NOT NULL)`, `status (VARCHAR(24), NOT NULL, CHECK (status IN ('PENDING', 'DISPATCHED', 'FAILED')))`, `attempt_count (INTEGER, NOT NULL, DEFAULT 0, CHECK >= 0)`, `last_error (TEXT, NULLABLE)`, `created_at (TIMESTAMPTZ, NOT NULL)`, `dispatched_at (TIMESTAMPTZ, NULLABLE)`
15. **`audit_logs`** (Append-only; no application `UPDATE` or `DELETE`):
    - `id (UUID, PK)`, `actor_id (UUID, NULLABLE, FK -> actors.id)`, `actor_role (VARCHAR(16), NULLABLE)`, `event_type (VARCHAR(48), NOT NULL)`, `entity_type (VARCHAR(32), NOT NULL)`, `entity_id (UUID, NULLABLE)`, `status (VARCHAR(16), NOT NULL, CHECK (status IN ('SUCCESS', 'FAILURE', 'DENIED')))`, `latency_ms (INTEGER, NULLABLE, CHECK >= 0)`, `estimated_manual_minutes (NUMERIC(8, 2), NULLABLE)`, `estimated_time_saved_minutes (NUMERIC(8, 2), NULLABLE)`, `metadata (JSONB, NOT NULL, DEFAULT '{}')`, `created_at (TIMESTAMPTZ, NOT NULL)`
    - **Indexes:** `(created_at DESC)`, `(entity_type, entity_id)`, `(event_type)`

## 4. API / Interface Contracts (Filled in Session 2)

### 4.1 Common API Conventions
- **Base Path:** `/api/v1` (plus `/mock-tiktok/...` local simulated feed endpoints).
- **Auth Headers (Required except `/api/v1/health` and `/mock-tiktok/...`):** `X-Actor-Id` and `X-Actor-Token`. Server validates against `actors` and never trusts client-asserted role headers.
- **Standard Error Envelope (`APIError`):**
  ```json
  {
    "error": {
      "code": "FORBIDDEN",
      "message": "Operator role is not permitted to approve report drafts",
      "requestId": "8f2b1c90-4a12-4d30-9f1a-0e321a901122",
      "details": { "requiredRole": "LEADER", "actualRole": "OPERATOR" }
    }
  }
  ```
- **Standard Pagination Envelope:** Query `?page=1&pageSize=20&sortBy=createdAt&sortOrder=desc` returns `{ "data": [...], "pagination": { "page": 1, "pageSize": 20, "totalItems": 42, "totalPages": 3 } }`.
- **Canonical HTTP Status & Error Codes:** `400` (`VALIDATION_ERROR`, `MISSING_IDEMPOTENCY_KEY`), `401` (`UNAUTHORIZED`), `403` (`FORBIDDEN`), `404` (`NOT_FOUND`), `409` (`INVALID_STATE_TRANSITION`, `IDEMPOTENCY_IN_PROGRESS`, `INGESTION_IN_PROGRESS`), `422` (`IDEMPOTENCY_KEY_REUSED`, `CITATION_VERIFICATION_FAILED`, `AGENT_BUDGET_EXCEEDED`, `NO_VALID_METRICS_IN_PERIOD`), `502` (`DISPATCH_SINK_ERROR`, `FEED_FETCH_EXHAUSTED`), `500` (`INTERNAL_ERROR`).

### 4.2 REST Endpoints
- **`GET /api/v1/health`** (Public)
  - **Response (200):** `{"status": "ok", "service": "tikplus-ops-mvp", "timestamp": "2026-11-30T08:00:00Z"}`
- **`POST /api/v1/ingestions`** (Role: `OPERATOR`, Optional `Idempotency-Key`)
  - **Request:** `{"triggerType": "MANUAL", "connectorMode": "MOCK_HTTP", "scenarioTag": "dirty_realworld", "simulateTransientFailures": 1, "autoBuildSnapshot": true}`
  - **Response (201):**
    ```json
    {
      "ingestionRunId": "a1111111-1111-4111-8111-111111111111",
      "status": "COMPLETED_WITH_WARNINGS",
      "connectorMode": "MOCK_HTTP",
      "scenarioTag": "dirty_realworld",
      "metrics": {
        "recordsFetched": 52,
        "recordsValid": 40,
        "recordsDuplicate": 5,
        "recordsExcludedStatus": 4,
        "recordsQuarantined": 3,
        "retryAttempts": 1,
        "durationMs": 485
      },
      "kpiSnapshotId": "b2222222-2222-4222-8222-222222222222",
      "completedAt": "2026-11-30T08:00:01Z"
    }
    ```
  - **Error Codes:** `400`, `401`, `403`, `409` (`INGESTION_IN_PROGRESS`), `422` (`IDEMPOTENCY_KEY_REUSED`), `502` (`FEED_FETCH_EXHAUSTED`)
- **`GET /api/v1/ingestions`**, **`GET /api/v1/ingestions/{runId}`**, **`GET /api/v1/ingestions/{runId}/dead-letters`** (Roles: `OPERATOR`, `LEADER`)
  - Paginated ingestion history, run telemetry, and quarantined/exhausted dead-letter rows (`failureCategory`, `errorCode`, `retryCount`, `payloadSnapshot`).
  - **Error Codes:** `401`, `404`
- **`POST /api/v1/kpis/snapshots`** (Role: `OPERATOR`)
  - **Request:** `{"periodStart": "2026-11-23", "periodEnd": "2026-11-29", "currency": "USD"}`
  - **Response (201):**
    ```json
    {
      "kpiSnapshotId": "b2222222-2222-4222-8222-222222222222",
      "periodStart": "2026-11-23",
      "periodEnd": "2026-11-29",
      "currency": "USD",
      "summary": {
        "totalShopGmv": "18500.00",
        "totalShopOrders": 420,
        "totalAdSpend": "2000.00",
        "totalAttributedRevenue": "7000.00",
        "unattributedShopGmv": "11500.00",
        "roas": "3.5000",
        "ctr": "0.024500",
        "cpc": "0.1000",
        "cpm": "2.4500",
        "cvr": "0.032000",
        "cpa": "3.1250",
        "adAov": "10.9375",
        "shopAov": "44.0476"
      },
      "dataQualitySummary": {
        "duplicatesCaught": 5,
        "excludedStatusOrders": 4,
        "quarantinedCaught": 3,
        "retryAttemptsHandled": 1,
        "deadLetterCount": 3,
        "zeroDenominatorWarnings": []
      }
    }
    ```
  - **Error Codes:** `400`, `401`, `403`, `422` (`NO_VALID_METRICS_IN_PERIOD`)
- **`GET /api/v1/kpis/snapshots/{snapshotId}`** (Roles: `OPERATOR`, `LEADER`)
  - **Response (200):** Full `summary`, `dataQualitySummary`, and per-campaign `campaigns[]` array including `isLowVolume`, `volumeCaveatReason`, and `citationKey`.
  - **Error Codes:** `401`, `404`
- **`POST /api/v1/reports/drafts`** (Role: `OPERATOR`, Optional `Idempotency-Key`)
  - **Request:** `{"prompt": "Summarize this week's campaign performance, identify the lowest-ROAS campaign, and draft a Leader report", "periodStart": "2026-11-23", "periodEnd": "2026-11-29"}`
  - **Response (201):**
    ```json
    {
      "draftId": "c3333333-3333-4333-8333-333333333333",
      "agentRunId": "d4444444-4444-4444-8444-444444444444",
      "kpiSnapshotId": "b2222222-2222-4222-8222-222222222222",
      "status": "PENDING_APPROVAL",
      "title": "Weekly TikTok Ads & Shop Performance Report (2026-11-23 to 2026-11-29)",
      "structuredContent": {
        "executiveSummary": "...",
        "kpiHighlights": [
          {"metric": "ROAS", "value": "3.5000", "citationKey": "snap:b2222222-2222-4222-8222-222222222222:period:roas"}
        ],
        "lowestRoasAnalysis": {
          "campaignId": "1748920192831004",
          "campaignName": "Flash_Sale_Broad_Test",
          "roas": "0.8500",
          "adSpend": "50.00",
          "conversions": 3,
          "isLowVolume": true,
          "caveatExplanation": "Low sample volume (3 conversions, $50.00 spend); collect more signal before pausing.",
          "citationKey": "snap:b2222222-2222-4222-8222-222222222222:camp:1748920192831004"
        },
        "dataQualityCaveats": {
          "hasWarnings": true,
          "duplicatesCaught": 5,
          "excludedStatusOrders": 4,
          "quarantinedCaught": 3,
          "retryAttemptsHandled": 1,
          "narrative": "Excluded 5 duplicates, 4 UNPAID/CANCELLED shop orders, and quarantined 3 invalid records."
        },
        "recommendedActions": [
          {"priority": "MEDIUM", "action": "Monitor campaign 1748920192831004 until 10 conversions", "citationKeys": ["snap:b2222222-2222-4222-8222-222222222222:camp:1748920192831004"]}
        ]
      },
      "citations": [
        {"citationKey": "snap:b2222222-2222-4222-8222-222222222222:camp:1748920192831004", "metricName": "roas", "claimedValue": "0.8500"}
      ],
      "agentTelemetry": {"stepCount": 3, "maxSteps": 6, "durationMs": 1420},
      "createdAt": "2026-11-30T08:01:10Z"
    }
    ```
  - **Error Codes:** `400`, `401`, `403`, `422` (`CITATION_VERIFICATION_FAILED`, `AGENT_BUDGET_EXCEEDED`, `NO_VALID_METRICS_IN_PERIOD`)
- **`GET /api/v1/reports/drafts`** & **`GET /api/v1/reports/drafts/{draftId}`** (Roles: `OPERATOR`, `LEADER`)
  - Paginated draft listing (`?status=PENDING_APPROVAL`) and full draft inspection with pinned `kpiSnapshot`, `agentToolCalls`, and `dispatch`.
- **`POST /api/v1/reports/drafts/{draftId}/approve`** (Role: `LEADER`, `actorId != createdByActorId`, **Required `Idempotency-Key`**)
  - *Note:* Dedicated transition endpoints (`/approve`, `/reject`, `/dispatch`) enforce distinct role rules, payload validation, and outbox side effects cleanly.
  - **Request:** `{"approvalNote": "Verified ROAS math and caveats.", "simulateSinkFailure": false}`
  - **Response (200):**
    ```json
    {
      "draftId": "c3333333-3333-4333-8333-333333333333",
      "draftStatus": "DISPATCHED",
      "decidedByActorId": "00000000-0000-4000-8000-000000000002",
      "decidedAt": "2026-11-30T08:03:00Z",
      "dispatch": {
        "dispatchId": "e5555555-5555-4555-8555-555555555555",
        "idempotencyKey": "dispatch:v1:c3333333-3333-4333-8333-333333333333",
        "status": "DISPATCHED",
        "sinkChannel": "LOCAL_OUTBOX",
        "sinkReference": "outbox/report_e5555555-5555-4555-8555-555555555555.json",
        "attemptCount": 1,
        "alreadyDispatched": false,
        "dispatchedAt": "2026-11-30T08:03:00Z"
      }
    }
    ```
  - **Error Codes:** `400` (`MISSING_IDEMPOTENCY_KEY`), `401`, `403`, `404`, `409` (`INVALID_STATE_TRANSITION`, `IDEMPOTENCY_IN_PROGRESS`), `422` (`IDEMPOTENCY_KEY_REUSED`), `502` (`DISPATCH_SINK_ERROR`)
- **`POST /api/v1/reports/drafts/{draftId}/reject`** (Role: `LEADER`, `actorId != createdByActorId`, Optional `Idempotency-Key`)
  - **Request:** `{"reason": "Need breakdown of flash sale campaign before executive dispatch."}`
  - **Response (200):** `{"draftId": "...", "draftStatus": "REJECTED", "decidedByActorId": "...", "rejectionReason": "...", "decidedAt": "..."}`
  - **Error Codes:** `400`, `401`, `403`, `404`, `409` (`INVALID_STATE_TRANSITION`)
- **`POST /api/v1/reports/drafts/{draftId}/dispatch`** (Role: `LEADER`, **Required `Idempotency-Key`**)
  - Retries an `APPROVED` draft whose prior sink write failed, or idempotently returns `200 OK` (`"alreadyDispatched": true`) if already `DISPATCHED`.
  - **Error Codes:** `400`, `401`, `403`, `404`, `409` (`INVALID_STATE_TRANSITION`, `IDEMPOTENCY_IN_PROGRESS`), `422` (`IDEMPOTENCY_KEY_REUSED`), `502` (`DISPATCH_SINK_ERROR`)
- **`GET /api/v1/dispatches`** & **`GET /api/v1/audit-logs`** (Roles: `OPERATOR`, `LEADER`)
  - Paginated outbox delivery history and append-only audit log query (`?entityType=&entityId=&eventType=`).
- **`GET /api/v1/metrics/roi`** (Roles: `OPERATOR`, `LEADER`)
  - **Response (200):** Operational interview metrics (`totalIngestions`, `duplicatesCaught`, `excludedStatusOrders`, `quarantinedCaught`, `retryAttemptsHandled`, `deadLettersOpen`, `reportsApproved`, `reportsRejected`, `duplicateDispatchesPrevented`, `avgPipelineLatencyMs`, `manualBaselineMinutesPerReport`, `totalEstimatedTimeSavedMinutes`).

### 4.3 Local Wire-Compatible Mock TikTok Endpoints (Simulated Data Sources Only)
- **`GET /mock-tiktok/open_api/v1.3/report/integrated/get/`**: Mirrors TikTok Marketing API v1.3 (`code`, `message`, `request_id`, `data.list[{dimensions, metrics}]` with string-encoded numbers and `page_info`). Supports injected transient errors (`HTTP 503` or `HTTP 200` with `code: 40100`).
- **`POST /mock-tiktok/order/202309/orders/search`**: Mirrors TikTok Shop Partner API `202309` (`code`, `message`, `request_id`, `data.orders[{id, order_status, create_time, paid_time, currency, payment, line_items}]`, `next_page_token`).

### 4.4 Internal Bounded Agent Tool Contracts (Read-Only Allowlist)
1. `resolve_reporting_period(queryText: string, referenceDate: date) -> { periodStart, periodEnd, resolutionRule }`
2. `get_period_kpi_summary(periodStart: date, periodEnd: date) -> { kpiSnapshotId, summary, dataQualitySummary }`
3. `list_campaign_kpis(kpiSnapshotId: uuid, sortBy: 'roas'|'adSpend'|'attributedRevenue', sortOrder: 'asc'|'desc', limit: int) -> { kpiSnapshotId, campaigns[] }`

## 5. Edge Cases & Security Constraints (Filled in Session 2)

### 5.1 Race Conditions & Concurrency
- **Concurrent Approve / Reject on Same Draft:** Atomic conditional update (`WHERE id = :draftId AND status = 'PENDING_APPROVAL'`) within a DB transaction ensures only one decision wins; the losing caller receives `409 INVALID_STATE_TRANSITION`.
- **HTTP & Outbox Idempotency Races (No TOCTOU):** Clients must not use a `SELECT`-then-`INSERT` check. `idempotency_records` performs an atomic `INSERT` guarded by `UNIQUE (actor_id, http_method, endpoint_path, idempotency_key)`. Concurrent in-flight duplicates receive `409 IDEMPOTENCY_IN_PROGRESS`. Outbox writes are additionally guarded by `UNIQUE (report_draft_id)` and `UNIQUE (idempotency_key)` on `report_dispatches`.
- **Snapshot Drift Between Analysis and Approval:** `report_drafts` pins an immutable `kpi_snapshot_id`. Subsequent ingestions never mutate prior snapshots or draft citations.
- **Concurrent Ingestion & Overlapping Pagination/Sync Windows:** Partial unique guard prevents concurrent `RUNNING` ingestions on the same `scenario_tag` (`409 INGESTION_IN_PROGRESS`). Cross-page/cross-run duplicate shop orders or campaign daily rows are deduplicated deterministically via `UNIQUE (shop_id, external_order_id)` and `UNIQUE (campaign_id, stat_date)`.

### 5.2 Data Validation, TikTok Wire Quirks & Deterministic Math
- **TikTok Wire Quirks:** ACL parsers strictly parse string-encoded decimals (`"145.50"` -> `Decimal`), reject `""`/`null`/`NaN` into quarantine, convert `stat_time_day` and Unix epoch `paid_time` using canonical reporting timezone, and treat HTTP `200` with TikTok `code != 0` (`40100`, `50000`) as retryable upstream failures.
- **Shop-Total GMV vs. Ad-Attributed Revenue Separation:** Shop orders lack ad `campaign_id` and aggregate exclusively into `normalized_shop_daily_metrics.total_shop_gmv`. `ROAS` uses only `attributed_revenue / ad_spend`.
- **Order Status Filtering:** `UNPAID` and `CANCELLED` shop orders are saved in `normalized_shop_orders` with `is_gmv_eligible = FALSE` and never included in `total_shop_gmv`.
- **Zero Denominators & Ratio Aggregation:** Division by zero evaluates to `NULL` + `zeroDenominatorWarnings` (never `Infinity`, `NaN`, or fake `0`). Period metrics sum numerators/denominators rather than averaging ratios. Periods with zero valid records return `422 NO_VALID_METRICS_IN_PERIOD`.
- **Low-Volume Lowest-ROAS Trap:** Campaigns with `conversions < 10` or spend below threshold carry `is_low_volume = TRUE`; `CitationGrounder` rejects drafts omitting statistical volume context.

### 5.3 Idempotency & Partial Failure Handling
- **Payload Mismatch Guard:** Reusing an `Idempotency-Key` with a different `request_hash` fails loudly with `422 IDEMPOTENCY_KEY_REUSED`.
- **Retention Window:** `idempotency_records` retains keys for 30 days (exceeding local retry paths); `report_dispatches.idempotency_key` is permanent per draft.
- **Two-Phase Outbox Partial Failure:** DB commits `APPROVED` + `report_dispatches (PENDING)` before `LocalOutboxSink` I/O. Sink failures mark `report_dispatches (FAILED)` and return `502 DISPATCH_SINK_ERROR` while keeping `report_drafts` in `APPROVED` for safe retry via `/dispatch` with the same `dispatch:v1:{draftId}` key.
- **Bounded Retry Exhaustion:** `FeedConnector` caps retries at 3 attempts with exponential backoff + jitter; exhausted runs transition to `FAILED` and write `TRANSIENT_EXHAUSTED` dead letters.

### 5.4 Security Constraints & AI Guardrails
- **2-Role RBAC & Non-Spoofable Identity:** Every protected endpoint validates `X-Actor-Id` + `X-Actor-Token` against `actors` (`token_hash`, `is_active = TRUE`). `OPERATOR` receives `403 FORBIDDEN` on `/approve`, `/reject`, `/dispatch`. DB check constraint enforces `decided_by_actor_id <> created_by_actor_id`.
- **Indirect Prompt Injection Defense:** Dirty `campaign_name` strings and Operator `prompt_text` are untrusted data. Input length is bounded at API boundary; the Single Agent has zero write, SQL, shell, or dispatch tools; feed data enters as delimited JSON fields; and `CitationGrounder` deterministically blocks fabricated numbers or invalid citations.
- **Bounded Agent Execution:** Hard-enforced `max_steps = 6`, `timeout = 30s`, and static read-only tool allowlist (`BUDGET_EXCEEDED` on breach).
- **Audit Integrity & Secrets Hygiene:** `audit_logs` is strictly append-only. Local actor tokens and LLM API keys reside in `.env` only, never logged in `audit_logs`, `agent_tool_calls`, or `500` error responses.