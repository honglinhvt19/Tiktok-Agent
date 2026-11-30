# Execution State (`state.md`)

- **Current Phase:** `coding`
- **Active Git Branch:** `main`
- **Current Task:** `T02` — Implement `audit_ledger` (`audit_logs`), `auth_context` (`actors`, RBAC) & `core.seed` + migration `0001`

## Done
- [x] Initialized `.agents/` rules, skills, and `docs/` structure
- [x] Completed Ideation & scope lock (2-day constraint, 2-role MVP v1, verbal interview walkthrough goal)
- [x] Documented Architecture, Data Flows, 15-table DB Schema, API/Tool Contracts & Security in `docs/spec.md`
- [x] Approved & locked minimal tech stack, acyclic module boundaries, conventions & CLI commands in `docs/stack.md`
- [x] Scaffolded `src/tikplus/` packages, `tests/`, `migrations/`, `fixtures/`, `outbox/`, `.env.example`, `pyproject.toml`, `docker-compose.yml`, `alembic.ini`
- [x] Broke down MVP v1 into 12 single-session vertical tasks & 4 checkpoints in `tasks/plan.md`
- [x] **T01 (S):** Implemented `core.db` (`Base`, engine/sessionmaker, `get_db`), `core.errors` (`APIError` + validation/HTTP/500 handlers), `core.logging` (`RequestIdMiddleware` + JSON formatter), `/api/v1/health`, and `tests/unit/test_core_errors.py` (19 passed, `ruff` & `mypy` clean)

## Next Step / Task Backlog
*(Full acceptance criteria, files, and verification commands live in `tasks/plan.md`.)*

### Phase 1: Foundation
- [x] **T01 (S):** Core DB session/Base, `APIError` handler, request-ID JSON logging & `/api/v1/health` (Deps: None)
- [ ] **T02 (M):** `audit_ledger` (`audit_logs`), `auth_context` (`actors`, `X-Actor-Id`/`Token` RBAC) & `core.seed` + migration `0001` (Deps: T01)
- [ ] **T03 (S):** Atomic HTTP `Idempotency-Key` guard (`idempotency_records`, migration `0002`) & camelCase DTO/pagination base (Deps: T02)
- [ ] **Checkpoint 1:** Postgres up, `alembic upgrade head`, seed & Phase 1 tests pass

### Phase 2: Resilient Ingestion & Mock TikTok Sources
- [ ] **T04 (M):** Dirty TikTok Ads/Shop fixtures & `/mock-tiktok/*` endpoints with transient fault injection (Deps: T01)
- [ ] **T05 (S):** `FeedConnector` (`FIXTURE` / `MOCK_HTTP`) with bounded 3-attempt exponential backoff + jitter (Deps: T04)
- [ ] **T06 (M):** 6 ingestion tables (migration `0003`) & strict `Decimal` TikTok ACL mappers + quarantine rules (Deps: T02)
- [ ] **T07 (M):** `IngestionService` (concurrent guard, dedupe, order rollup, dead-letters) & `/api/v1/ingestions` API (Deps: T03, T05, T06)
- [ ] **Checkpoint 2:** Flow 1 dirty ingestion + transient retry + quarantine verified end-to-end

### Phase 3: Deterministic KPI Engine & Bounded Agent
- [ ] **T08 (M):** Deterministic `Decimal` KPI formulas, `kpi_snapshots`/`kpi_campaign_metrics` (migration `0004`) & `/api/v1/kpis/snapshots` (Deps: T07)
- [ ] **T09 (M):** 3 read-only agent tools, `LLMClient` (`StubLLMClient` + `OpenAICompatibleLLMClient`) & `CitationGrounder` (Deps: T08)
- [ ] **T10 (M):** Bounded agent runner (`max_steps=6`, `timeout=30s`), `agent_runs`/`agent_tool_calls`/`report_drafts` (migration `0005`) & `/api/v1/reports/drafts` (Deps: T03, T09)
- [ ] **Checkpoint 3:** Dirty feed -> immutable KPI snapshot -> grounded `PENDING_APPROVAL` draft verified

### Phase 4: HITL Governance, Outbox Dispatch, Audit/ROI & UI
- [ ] **T11 (M):** `report_dispatches` (migration `0006`), Leader `/approve`/`/reject`/`/dispatch` atomic transitions & two-phase `LocalOutboxSink` (Deps: T10)
- [ ] **T12 (S):** `GET /api/v1/audit-logs`, `GET /api/v1/metrics/roi`, minimal Jinja2 `/` console & full Flow 1->2->3 E2E test (Deps: T11)
- [ ] **Checkpoint 4:** Full `pytest`, `ruff check`, `ruff format --check`, `mypy src/tikplus` & local E2E walkthrough pass

## Open Issues / Compacted Errors
- None

## ADR (Approved Architecture Decisions)
- **ADR-001 (MVP Scope Lock):** Scope v1 exclusively to Automated Campaign Reporting & KPI Insights (2 roles: Operator + Leader) over simulated dirty local data/dispatch for a 2-day build and verbal interview walkthrough; defer KOC Booking, RAG, Multi-Agent, live APIs, and polished UI.
- **ADR-002 (Control & Reliability First):** Enforce deterministic KPI/attribution calculation (never LLM math), bounded Single-Agent tool calling with structured citations, mandatory Leader approval before dispatch, and idempotent local dispatch with full audit logging.
- **ADR-003 (Modular Monolith + Wire-Compatible TikTok ACL & Pinned Snapshots):** Build a local Modular Monolith with an Anti-Corruption Layer mirroring TikTok Marketing API v1.3 (`report/integrated/get/`) and TikTok Shop Partner API `202309` (`orders/search`) envelopes via local mock sources (`MOCK_HTTP`/`FIXTURE`), order-level deduplication (`normalized_shop_orders`), immutable `kpi_snapshots` pinned to drafts, and two-phase transactional outbox (`report_dispatches`).
- **ADR-004 (Minimal Python Stack Lock):** Use Python 3.11, FastAPI (sync `def` handlers), SQLAlchemy 2.0 + Alembic + PostgreSQL 16, `openai` SDK behind `LLMClient` (with offline `StubLLMClient`), and Jinja2 minimal `/` UI (zero Node.js, zero LangChain/LangGraph).
