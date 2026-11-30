# Implementation Plan: TikPlus AI Operations Assistant — Campaign Reporting (MVP v1)

Source spec: `docs/spec.md`
Tech stack & standards: `docs/stack.md`

## Overview
Build a local-first Modular Monolith in Python 3.11 + FastAPI + PostgreSQL 16 delivering end-to-end TikTok Ads/Shop dirty data ingestion with bounded retries and dead-letter quarantine, deterministic `Decimal` KPI/attribution computation frozen in immutable snapshots, a bounded single-agent draft generator (`max_steps = 6`, `timeout = 30s`) guarded by a deterministic `CitationGrounder`, mandatory Leader HITL approval with atomic state transitions, and an idempotent two-phase `LocalOutboxSink` with append-only audit and ROI metrics.

## Architecture Decisions
- **Synchronous Modular Monolith (`def` routes + sync SQLAlchemy 2.0):** Eliminates async session/greenlet complexity while allowing `MOCK_HTTP` self-calls to `/mock-tiktok/*` via AnyIO's threadpool.
- **Vertical Slice Migrations & Domain Modules:** Each domain module (`audit_ledger`, `auth_context`, `ingestion`, `kpi_engine`, `reporting_agent`, `governance_dispatch`) enforces one-way acyclic dependencies and delivers testable slices.
- **Deterministic Offline Agent Mode (`StubLLMClient`):** Enables full end-to-end verification and repeatable pytest execution without network access or LLM token spend, alongside `OpenAICompatibleLLMClient` for live runs.
- **Strict `Decimal` & No-TOCTOU Concurrency:** Zero IEEE 754 `float` in monetary/KPI paths; `INSERT ... ON CONFLICT DO NOTHING` for `Idempotency-Key`; conditional SQL `UPDATE` for approval transitions.

## Task List

### Phase 1: Foundation (Core, Auth, Audit, Idempotency)

#### Task T01: Core DB Engine, `APIError` Envelope, Logging & Health
**Description:** Implement SQLAlchemy 2.0 engine/session factory and declarative `Base`, canonical `APIError` exception and FastAPI handler, request-ID JSON logging middleware, and wire `/api/v1/health` in `src/tikplus/main.py`.
**Acceptance criteria:**
- [ ] `APIError` renders `{ "error": { "code", "message", "requestId", "details" } }` for domain errors and unhandled `500 INTERNAL_ERROR` (without leaking secrets).
- [ ] Every HTTP request gets a `requestId` propagated in `X-Request-Id` response header and structured log context.
- [ ] `GET /api/v1/health` returns `200` with `status`, `service`, and UTC ISO `timestamp`.
**Verification:**
- [ ] `pytest tests/unit/test_core_errors.py`
- [ ] `ruff check src tests && mypy src/tikplus`
**Dependencies:** None
**Files likely touched:** `src/tikplus/core/db.py`, `src/tikplus/core/errors.py`, `src/tikplus/core/logging.py`, `src/tikplus/main.py`, `tests/conftest.py`, `tests/unit/test_core_errors.py`
**Estimated scope:** Small (4–5 files)

#### Task T02: `audit_ledger`, `auth_context` Models, RBAC & Actor Seed
**Description:** Define `audit_logs` (append-only) and `actors` SQLAlchemy models, Alembic migration `0001`, SHA-256 `X-Actor-Id`/`X-Actor-Token` auth dependencies (`OPERATOR` / `LEADER`), and `tikplus.core.seed` for local actors.
**Acceptance criteria:**
- [ ] `audit_ledger` exposes only append/read operations (`record_audit_event`); no update/delete methods exist.
- [ ] Missing/invalid actor headers return `401 UNAUTHORIZED`; `OPERATOR` calling `LEADER`-only dependencies returns `403 FORBIDDEN`.
- [ ] `python -m tikplus.core.seed` idempotently seeds `OPERATOR` and `LEADER` rows with hashed tokens.
**Verification:**
- [ ] `alembic upgrade head && python -m tikplus.core.seed`
- [ ] `pytest tests/integration/test_auth_and_audit.py`
**Dependencies:** T01
**Files likely touched:** `src/tikplus/audit_ledger/models.py`, `src/tikplus/audit_ledger/service.py`, `src/tikplus/auth_context/models.py`, `src/tikplus/auth_context/deps.py`, `src/tikplus/core/seed.py`, `migrations/env.py`, `migrations/versions/0001_actors_audit.py`, `tests/integration/test_auth_and_audit.py`
**Estimated scope:** Medium (5–6 code files + 1 migration + test)

#### Task T03: HTTP `Idempotency-Key` Guard & Shared API Schemas
**Description:** Create `idempotency_records` model + migration `0002`, atomic `INSERT ... ON CONFLICT DO NOTHING` guard (handling `IN_PROGRESS` `409`, `IDEMPOTENCY_KEY_REUSED` `422`, and replay of cached `COMPLETED` response), and shared camelCase Pydantic DTO base + pagination envelope.
**Acceptance criteria:**
- [ ] Duplicate concurrent `Idempotency-Key` in `IN_PROGRESS` state returns `409 IDEMPOTENCY_IN_PROGRESS`.
- [ ] Reusing an `Idempotency-Key` with a different `request_hash` returns `422 IDEMPOTENCY_KEY_REUSED`.
- [ ] Replaying a `COMPLETED` key returns the exact stored HTTP status and JSON body without re-executing the handler.
**Verification:**
- [ ] `pytest tests/integration/test_idempotency_guard.py`
**Dependencies:** T02
**Files likely touched:** `src/tikplus/core/idempotency.py`, `src/tikplus/api/schemas.py`, `migrations/versions/0002_idempotency_records.py`, `tests/integration/test_idempotency_guard.py`
**Estimated scope:** Small (3–4 files)

#### Checkpoint 1: Foundation Ready
- [ ] `docker compose up -d postgres && alembic upgrade head && python -m tikplus.core.seed` succeeds cleanly.
- [ ] `pytest tests/unit tests/integration/test_auth_and_audit.py tests/integration/test_idempotency_guard.py` passes.

---

### Phase 2: Resilient Ingestion & Mock TikTok Sources (Flow 1 Part A)

#### Task T04: Dirty TikTok Fixtures & Wire-Compatible `/mock-tiktok/*` Endpoints
**Description:** Author deterministic dirty/realworld JSON fixtures (`dirty_realworld` scenario with duplicates, missing fields, `clicks > impressions`, `UNPAID`/`CANCELLED` orders, and a low-volume campaign) and mount `GET /mock-tiktok/open_api/v1.3/report/integrated/get/` + `POST /mock-tiktok/order/202309/orders/search` with configurable transient `503` / TikTok `code: 40100` fault injection.
**Acceptance criteria:**
- [ ] Mock endpoints return exact TikTok Ads v1.3 and TikTok Shop `202309` JSON envelopes including pagination (`page_info`, `next_page_token`).
- [ ] Fault injector triggers requested number of transient HTTP `503` or HTTP `200` + `code: 40100` errors deterministically before succeeding.
**Verification:**
- [ ] `pytest tests/integration/test_mock_tiktok.py`
**Dependencies:** T01
**Files likely touched:** `fixtures/ads_dirty_realworld.json`, `fixtures/shop_dirty_realworld.json`, `src/tikplus/mock_tiktok/router.py`, `src/tikplus/main.py`, `tests/integration/test_mock_tiktok.py`
**Estimated scope:** Medium (4–5 files)

#### Task T05: `FeedConnector` & Bounded Exponential Retry/Backoff
**Description:** Implement `FeedConnector` supporting `FIXTURE` and `MOCK_HTTP` modes (paginating both feeds) with bounded `max_attempts = 3`, exponential backoff (`100ms -> 200ms -> 400ms`) + jitter, injectable sleeper/HTTP transport, and detection of HTTP `429`/`503`/timeout and HTTP `200` with TikTok `code != 0`.
**Acceptance criteria:**
- [ ] Transient `503` or `code != 0` retries up to 3 attempts, counts `retry_attempts`, and succeeds if recovered within budget.
- [ ] Exhausting 3 attempts raises structured `FeedFetchExhaustedError` preserving raw error payload and retry count.
**Verification:**
- [ ] `pytest tests/unit/test_feed_connector.py`
**Dependencies:** T04
**Files likely touched:** `src/tikplus/ingestion/connector.py`, `src/tikplus/ingestion/retry.py`, `tests/unit/test_feed_connector.py`
**Estimated scope:** Small (3 files)

#### Task T06: Ingestion Tables, TikTok ACL Mappers & Quarantine Rules
**Description:** Define the 6 ingestion SQLAlchemy models (`ingestion_runs` with partial unique index `WHERE status = 'RUNNING'`, `raw_ingestion_records`, `ingestion_dead_letters`, `normalized_campaign_daily_metrics`, `normalized_shop_orders`, `normalized_shop_daily_metrics`) + Alembic migration `0003`, and implement pure `TikTokAdsMapper` & `TikTokShopOrderMapper` parsing string decimals and classifying `VALID`, `DUPLICATE`, `EXCLUDED_STATUS`, and `QUARANTINED`.
**Acceptance criteria:**
- [ ] ACL mappers convert string amounts to `Decimal` and reject `""`/`null`/`NaN`/negative numbers/`clicks > impressions` as `QUARANTINED` without raising unhandled exceptions.
- [ ] `UNPAID` and `CANCELLED` shop orders classify as `EXCLUDED_STATUS` with `is_gmv_eligible = False`.
- [ ] DB constraints enforce `UNIQUE (scenario_tag) WHERE status = 'RUNNING'` and `clicks <= impressions`.
**Verification:**
- [ ] `alembic upgrade head && pytest tests/unit/test_acl_mappers.py`
**Dependencies:** T02
**Files likely touched:** `src/tikplus/ingestion/models.py`, `src/tikplus/ingestion/mappers.py`, `migrations/versions/0003_ingestion_tables.py`, `tests/unit/test_acl_mappers.py`
**Estimated scope:** Medium (4 files)

#### Task T07: Ingestion Orchestrator & `/api/v1/ingestions` Endpoints
**Description:** Implement `IngestionService` (concurrent `RUNNING` guard `409 INGESTION_IN_PROGRESS`, raw SHA-256 archival, cross-batch & in-batch deduplication, eligible shop-order daily rollup, dead-letter persistence for `VALIDATION_ERROR` and `TRANSIENT_EXHAUSTED`, audit logging) and expose `POST/GET /api/v1/ingestions` and `GET /api/v1/ingestions/{runId}/dead-letters`.
**Acceptance criteria:**
- [ ] Dirty feed run produces `COMPLETED_WITH_WARNINGS`, isolates invalid rows into `ingestion_dead_letters`, skips duplicates, and keeps `normalized_shop_daily_metrics` strictly restricted to GMV-eligible paid orders.
- [ ] Exhausted transient failure marks run `FAILED`, records `TRANSIENT_EXHAUSTED` dead-letter, returns `502 FEED_FETCH_EXHAUSTED`, and writes zero corrupted normalized rows.
**Verification:**
- [ ] `pytest tests/integration/test_ingestion_api.py`
**Dependencies:** T03, T05, T06
**Files likely touched:** `src/tikplus/ingestion/service.py`, `src/tikplus/api/ingestions.py`, `src/tikplus/main.py`, `tests/integration/test_ingestion_api.py`
**Estimated scope:** Medium (4 files)

#### Checkpoint 2: Ingestion & Resilience Verified
- [ ] Running `POST /api/v1/ingestions` in `MOCK_HTTP` mode with `simulateTransientFailures=1` succeeds with accurate `recordsValid`, `recordsDuplicate`, `recordsExcludedStatus`, `recordsQuarantined`, and `retryAttempts`.

---

### Phase 3: Deterministic KPI Engine & Bounded Reporting Agent (Flow 1 Part B + Flow 2)

#### Task T08: Deterministic `Decimal` KPI Engine & Immutable Snapshots
**Description:** Implement pure `Decimal` formulas for all 10 KPIs + `unattributed_shop_gmv`, zero-denominator `NULL` + `zeroDenominatorWarnings`, `is_low_volume` caveat flagging, `kpi_snapshots` + `kpi_campaign_metrics` models + Alembic migration `0004`, `POST /api/v1/kpis/snapshots` + `GET /api/v1/kpis/snapshots/{id}`, and hook `autoBuildSnapshot` into `IngestionService`.
**Acceptance criteria:**
- [ ] `ROAS` uses strictly `total_attributed_revenue / total_ad_spend` (never `total_shop_gmv`), and period ratios sum numerators/denominators rather than averaging campaign ratios.
- [ ] Zero denominators return `None` (`null` in JSON) with warning entries; periods with zero valid metrics raise `422 NO_VALID_METRICS_IN_PERIOD`.
- [ ] Campaigns with `conversions < 10` or spend below currency threshold set `is_low_volume = True` with `volume_caveat_reason`.
**Verification:**
- [ ] `alembic upgrade head && pytest tests/unit/test_kpi_formulas.py tests/integration/test_kpi_snapshots.py`
**Dependencies:** T07
**Files likely touched:** `src/tikplus/kpi_engine/formulas.py`, `src/tikplus/kpi_engine/models.py`, `src/tikplus/kpi_engine/service.py`, `src/tikplus/api/kpis.py`, `src/tikplus/ingestion/service.py`, `migrations/versions/0004_kpi_snapshots.py`, `tests/unit/test_kpi_formulas.py`, `tests/integration/test_kpi_snapshots.py`
**Estimated scope:** Medium (5 code files + 1 migration + tests)

#### Task T09: Agent Read-Only Tools, `LLMClient` Adapters & `CitationGrounder`
**Description:** Build `ReportDraftOutput` strict schema, the 3 read-only allowlisted tools (`resolve_reporting_period`, `get_period_kpi_summary`, `list_campaign_kpis`), `LLMClient` port (`StubLLMClient` + `OpenAICompatibleLLMClient`), and deterministic `CitationGrounder` verifier.
**Acceptance criteria:**
- [ ] `CitationGrounder` rejects fabricated numbers, unknown `citationKey`s, missing low-volume statistical caveats when `is_low_volume = True`, or omitted data-quality caveats when warnings exist.
- [ ] Allowlist rejects any undeclared tool name; `StubLLMClient` executes a deterministic multi-step tool call sequence offline.
**Verification:**
- [ ] `pytest tests/unit/test_citation_grounder.py tests/unit/test_agent_tools.py`
**Dependencies:** T08
**Files likely touched:** `src/tikplus/reporting_agent/schemas.py`, `src/tikplus/reporting_agent/tools.py`, `src/tikplus/reporting_agent/llm_client.py`, `src/tikplus/reporting_agent/grounder.py`, `tests/unit/test_citation_grounder.py`, `tests/unit/test_agent_tools.py`
**Estimated scope:** Medium (4 code files + 2 test files)

#### Task T10: Bounded Agent Runner & `/api/v1/reports/drafts` Endpoints
**Description:** Define `agent_runs`, `agent_tool_calls`, and `report_drafts` models + Alembic migration `0005`, implement bounded agent loop (`max_steps = 6`, `timeout = 30s`, step telemetry, ROI audit logging), and expose `POST /api/v1/reports/drafts`, `GET /api/v1/reports/drafts`, and `GET /api/v1/reports/drafts/{draftId}`.
**Acceptance criteria:**
- [ ] Valid run persists `agent_runs (COMPLETED)`, `agent_tool_calls`, `report_drafts (PENDING_APPROVAL)` pinned to `kpi_snapshot_id`, and `audit_logs` with `estimated_time_saved_minutes`.
- [ ] Step > 6 or elapsed > 30s marks `agent_runs (BUDGET_EXCEEDED)` and returns `422 AGENT_BUDGET_EXCEEDED` with zero draft created; grounding failure returns `422 CITATION_VERIFICATION_FAILED`.
**Verification:**
- [ ] `alembic upgrade head && pytest tests/integration/test_reporting_agent_api.py`
**Dependencies:** T03, T09
**Files likely touched:** `src/tikplus/reporting_agent/models.py`, `src/tikplus/reporting_agent/service.py`, `src/tikplus/api/reports.py`, `src/tikplus/main.py`, `migrations/versions/0005_agent_and_drafts.py`, `tests/integration/test_reporting_agent_api.py`
**Estimated scope:** Medium (5 files + migration)

#### Checkpoint 3: KPI & Grounded Draft Pipeline Ready
- [ ] End-to-end test in `StubLLMClient` mode ingests dirty fixtures, freezes an immutable KPI snapshot, and generates a citation-verified `PENDING_APPROVAL` draft.

---

### Phase 4: HITL Governance, Idempotent Dispatch, Audit/ROI & Minimal UI (Flow 3)

#### Task T11: Leader Approval/Reject State Machine & Two-Phase `LocalOutboxSink`
**Description:** Add `report_dispatches` model + Alembic migration `0006`, implement atomic `LocalOutboxSink` (`outbox/report_<dispatchId>.json`), `GovernanceDispatchService` (Leader-only RBAC, self-approval forbidden, atomic conditional `PENDING_APPROVAL -> APPROVED/REJECTED`, two-phase outbox with `dispatch:v1:{draftId}`), and `/approve`, `/reject`, `/dispatch`, `GET /dispatches` routes.
**Acceptance criteria:**
- [ ] `OPERATOR` or draft author calling `/approve` or `/reject` receives `403 FORBIDDEN`.
- [ ] Concurrent approve/reject yields exactly one winner and `409 INVALID_STATE_TRANSITION` for the loser; replaying `/approve` or `/dispatch` never duplicates the outbox file (`alreadyDispatched: true`).
- [ ] `simulateSinkFailure=true` leaves draft `APPROVED` and dispatch `FAILED` (`502 DISPATCH_SINK_ERROR`), recoverable via `POST /dispatch` with identical `dispatch:v1:{draftId}` key.
**Verification:**
- [ ] `alembic upgrade head && pytest tests/integration/test_governance_dispatch.py`
**Dependencies:** T10
**Files likely touched:** `src/tikplus/governance_dispatch/models.py`, `src/tikplus/governance_dispatch/outbox.py`, `src/tikplus/governance_dispatch/service.py`, `src/tikplus/api/governance.py`, `src/tikplus/main.py`, `migrations/versions/0006_report_dispatches.py`, `tests/integration/test_governance_dispatch.py`
**Estimated scope:** Medium (5 code files + migration + test)

#### Task T12: Audit/ROI Endpoints, Minimal Local Console (`/`) & Full E2E Test
**Description:** Expose `GET /api/v1/audit-logs` and `GET /api/v1/metrics/roi` in `audit_ledger`/`api`, build minimal Jinja2/HTML execution console at `/` (role toggle, trigger ingestion, inspect snapshot/dead-letters, draft report, Leader approve/reject/dispatch, view audit/ROI), and write full Flow 1->2->3 E2E test.
**Acceptance criteria:**
- [ ] `GET /api/v1/metrics/roi` accurately aggregates `duplicatesCaught`, `excludedStatusOrders`, `quarantinedCaught`, `retryAttemptsHandled`, `duplicateDispatchesPrevented`, and `totalEstimatedTimeSavedMinutes`.
- [ ] `GET /` renders a working minimal HTML console that exercises ingestion -> agent draft -> Leader approval -> outbox dispatch -> audit log inspection.
**Verification:**
- [ ] `pytest`
- [ ] `ruff check src tests && ruff format --check src tests && mypy src/tikplus`
**Dependencies:** T11
**Files likely touched:** `src/tikplus/audit_ledger/service.py`, `src/tikplus/api/audit.py`, `src/tikplus/ui/router.py`, `src/tikplus/ui/templates/index.html`, `src/tikplus/main.py`, `tests/integration/test_e2e_mvp_flow.py`
**Estimated scope:** Medium (5 files + test)

#### Checkpoint 4: MVP Complete & Interview-Ready
- [ ] All unit and integration tests pass (`pytest`).
- [ ] `ruff check src tests`, `ruff format --check src tests`, and `mypy src/tikplus` pass with zero errors.
- [ ] Live local E2E walkthrough works via `uvicorn tikplus.main:app` (`/` UI and `/docs`).

## Risks and Mitigations
| Risk | Impact | Mitigation |
|---|---|---|
| PostgreSQL not started locally before integration tests | Med | Provide `docker compose up -d postgres` and keep `tests/unit/` DB-free so core math/ACL/grounder tests always run fast. |
| LLM API unavailable or non-deterministic during interview/tests | High | Default `LLM_PROVIDER=stub` with deterministic tool sequence; verify `CitationGrounder` with adversarial unit tests. |
| Float precision leakage in JSON/SQL | High | Enforce `Decimal` + SQL `Numeric` + `mypy --strict` + unit tests verifying string-formatted fixed-scale outputs. |
| Self-call deadlock on `/mock-tiktok/*` in single process | Med | Keep FastAPI handlers synchronous (`def`) so AnyIO runs requests on worker threads while event loop serves `/mock-tiktok/*`, plus injectable `httpx.BaseTransport` for tests. |
