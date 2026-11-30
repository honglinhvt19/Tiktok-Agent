# Tech Stack & Engineering Standards (`stack.md`)

## 1. Approved Stack
- **Language & Packaging:** Python 3.11+ (`python -m venv`, PEP 621 `pyproject.toml` using `src/` layout).
- **Backend & API Framework:** FastAPI (synchronous `def` route handlers running in AnyIO's threadpool) + Uvicorn ASGI server. Sync handlers + sync DB sessions avoid async-session/greenlet pitfalls while allowing local `MOCK_HTTP` self-calls to `/mock-tiktok/*` within the same process.
- **Validation & Configuration:** Pydantic v2 + `pydantic-settings` (strict schema validation at API, tool, and `.env` boundaries).
- **Database & Migrations:** PostgreSQL 16 (`postgres:16-alpine` via `docker-compose.yml`), SQLAlchemy 2.0 (sync `Session`), `psycopg[binary]` (psycopg3), and Alembic migrations for the 15-table schema in `docs/spec.md`.
- **Minimal Local Execution UI:** Server-rendered Jinja2 HTML/CSS + vanilla `fetch()` console at `/` plus FastAPI's built-in OpenAPI `/docs`. Zero Node.js or frontend build pipeline.
- **Bounded Single-Agent Runtime:** Custom `LLMClient` port with two adapters: `StubLLMClient` (deterministic offline mode for zero-token local runs/tests) and `OpenAICompatibleLLMClient` (`openai` SDK supporting OpenAI, Gemini OpenAI-compatible endpoints, OpenRouter, Groq, or Ollama via `LLM_BASE_URL`). Zero heavy agent frameworks (no LangChain/LangGraph).
- **Local Outbox & Security Primitives:** Local filesystem atomic JSON writer (`./outbox/` via `tempfile` + `os.replace`) and Python stdlib `hashlib.sha256` + `hmac.compare_digest` for `actors.token_hash`.

## 2. Approved Libraries (Do Not Add Others Without Approval)

### Runtime Dependencies (`dependencies`)
- `fastapi`: REST API routing (`/api/v1/*`, `/mock-tiktok/*`), dependency injection, OpenAPI docs.
- `uvicorn[standard]`: Local ASGI server.
- `pydantic-settings`: Typed `.env` configuration loader (paired with `pydantic` v2 from FastAPI).
- `sqlalchemy>=2.0`: Typed ORM/Core models, `Numeric` -> `Decimal` mapping, `CHECK`/partial index DDL, atomic conditional updates.
- `alembic`: Versioned SQL migrations for PostgreSQL 16.
- `psycopg[binary]`: PostgreSQL driver with native `UUID`, `JSONB`, `TIMESTAMPTZ`, and `Decimal` support.
- `httpx`: HTTP client for `MOCK_HTTP` `FeedConnector` calls and FastAPI `TestClient` transport.
- `openai`: Tool-calling client for `OpenAICompatibleLLMClient`.
- `jinja2`: Minimal local HTML execution surface at `/`.

### Development Dependencies (`[project.optional-dependencies].dev`)
- `pytest`: Unit, contract, concurrency/idempotency, and integration test suite.
- `ruff`: Linter, formatter, and import sorter.
- `mypy`: Static type checker (enforces `Decimal` vs `float` boundaries).

## 3. Directory Structure & Module Boundaries

```text
.
├── .env.example                 # Local environment variable template
├── .gitignore                   # Ignore .venv, .env, __pycache__, outbox artifacts
├── docker-compose.yml           # Local PostgreSQL 16 service
├── pyproject.toml               # Dependencies, ruff, mypy, pytest configuration
├── alembic.ini                  # Alembic migration configuration
├── migrations/                  # Alembic env.py and versioned SQL migrations
├── fixtures/                    # Dirty & clean TikTok Ads/Shop JSON feed fixtures
├── outbox/                      # LocalOutboxSink immutable report JSON artifacts
├── tasks/                       # Detailed implementation plan (tasks/plan.md)
├── docs/
│   ├── spec.md                  # Product, architecture, 15-table DB & API contracts
│   ├── stack.md                 # Approved stack, structure, conventions & commands
│   └── state.md                 # Execution phase, backlog (<100 lines), ADRs
├── src/
│   └── tikplus/
│       ├── __init__.py
│       ├── main.py              # FastAPI app factory, lifespan, routers, error handlers
│       ├── core/                # Settings, DB engine/session/Base, APIError, logging, idempotency, security
│       ├── audit_ledger/        # Leaf module: append-only AuditLog model, writer, ROI query
│       ├── auth_context/        # Actor model, X-Actor-Id/Token verification, RBAC deps
│       ├── ingestion/           # FeedConnector, bounded retry/backoff, TikTok ACL mappers, dead-letters
│       ├── kpi_engine/          # Deterministic Decimal KPI formulas, immutable kpi_snapshots builder
│       ├── reporting_agent/     # LLMClient port/adapters, 3 read-only tools, CitationGrounder
│       ├── governance_dispatch/ # Approve/Reject/Dispatch state machine, LocalOutboxSink
│       ├── mock_tiktok/         # Wire-compatible /mock-tiktok/* endpoints & fault injection
│       ├── api/                 # /api/v1/* FastAPI routers & Pydantic camelCase DTOs
│       └── ui/                  # Minimal Jinja2 HTML/CSS/JS console (/)
└── tests/
    ├── conftest.py              # Test DB/session/TestClient/actor fixtures
    ├── unit/                    # ACL mappers, Decimal math, retry backoff, CitationGrounder
    └── integration/             # Full API, PostgreSQL constraints, idempotency & concurrency races
```

### Acyclic Module Dependency Map (One-Way Only)
Enforce the strict dependency order from `docs/spec.md` §3.1:
1. `core` -> stdlib + third-party infra only (no domain module imports).
2. `audit_ledger` -> `core`.
3. `auth_context` -> `core`, `audit_ledger`.
4. `ingestion` -> `core`, `audit_ledger`.
5. `kpi_engine` -> `core`, `ingestion` (normalized clean models only), `audit_ledger`.
6. `reporting_agent` -> `core`, `kpi_engine`, `audit_ledger`.
7. `governance_dispatch` -> `core`, `reporting_agent`, `kpi_engine`, `audit_ledger`.
8. `mock_tiktok` -> `core`, `fixtures/`.
9. `api` & `ui` -> `core`, `auth_context`, and domain service facades.

Never introduce reverse or cyclic imports (e.g., `kpi_engine` must never import `reporting_agent`; `reporting_agent` must never import `governance_dispatch`; `audit_ledger` must never import any other domain module).

## 4. Coding Conventions & Hard Boundaries

### Financial & KPI Arithmetic
- Always use `decimal.Decimal` in Python and SQLAlchemy `Numeric(precision, scale)` in PostgreSQL. **IEEE 754 `float` is strictly forbidden** in money, count-derived ratio, or KPI paths.
- Quantize outputs with `ROUND_HALF_UP`:
  - Monetary totals (`ad_spend`, `attributed_revenue`, `total_shop_gmv`, `unattributed_shop_gmv`): `Decimal("0.01")` (`NUMERIC(18, 2)`).
  - Unit & ROAS metrics (`roas`, `cpc`, `cpm`, `cpa`, `ad_aov`, `shop_aov`): `Decimal("0.0001")` (`NUMERIC(12, 4)` / `NUMERIC(18, 4)`).
  - Rate metrics (`ctr`, `cvr`): `Decimal("0.000001")` (`NUMERIC(12, 6)`).
- Division by zero returns `None` (JSON `null`) and records an entry in `data_quality_summary.zeroDenominatorWarnings`. Never return `0`, `NaN`, or `Infinity` as a fallback ratio.
- Period-level ratios are computed strictly from summed numerators over summed denominators (never averages of campaign/daily ratios).

### Bounded Single-Agent & Prompt Injection Defense
- LLMs never perform arithmetic. All numbers originate from frozen `kpi_snapshots` / `kpi_campaign_metrics` via the 3 read-only allowlisted tools.
- Enforce `max_steps = 6` and `timeout = 30s` at the agent loop level (`AGENT_BUDGET_EXCEEDED` on breach).
- Persist every tool call to `agent_tool_calls` (`step_index` starting at 1) and run the deterministic `CitationGrounder` before saving `report_drafts`.
- Treat `prompt_text`, `campaign_name`, and feed strings as untrusted data; validate/truncate input bounds at the Pydantic boundary and pass feed strings strictly inside structured JSON tool outputs.

### Concurrency, Idempotency & Two-Phase Outbox
- **No TOCTOU checks:** HTTP `Idempotency-Key` guards must claim rows via atomic `INSERT ... ON CONFLICT DO NOTHING` on `(actor_id, http_method, endpoint_path, idempotency_key)`.
- **Atomic State Transitions:** Approve/reject transitions must execute conditional SQL updates (`WHERE id = :draft_id AND status = 'PENDING_APPROVAL'`) and verify `rowcount == 1` (raise `409 INVALID_STATE_TRANSITION` otherwise).
- **Two-Phase Outbox:** Commit `report_drafts (APPROVED)` + `report_dispatches (PENDING)` in one DB transaction before writing `outbox/report_<dispatchId>.json` via `LocalOutboxSink`. Update to `DISPATCHED` on write success or `FAILED` on sink error.

### Security, Audit Integrity & API Serialization
- Every protected `/api/v1/*` route resolves the caller strictly from `X-Actor-Id` + `X-Actor-Token` against active `actors` (`token_hash`, `is_active = TRUE`) via `hmac.compare_digest`; never trust client-asserted role headers.
- Enforce `decided_by_actor_id != created_by_actor_id` in both service logic and DB `CHECK` constraint.
- `audit_logs` is strictly append-only; never expose `update` or `delete` helpers in `audit_ledger`.
- Never log `LLM_API_KEY`, `X-Actor-Token`, or raw credentials in `audit_logs`, `agent_tool_calls`, structured logs, or `500` responses.
- Python internals use `snake_case`; REST JSON payloads use `camelCase` (`alias_generator=to_camel`, `populate_by_name=True` on Pydantic base schemas) and serialize `Decimal` as fixed-scale strings matching `docs/spec.md` §4.2.
- Raise `APIError` for expected failures so FastAPI emits the canonical error envelope (`code`, `message`, `requestId`, `details`).

### Reference Patterns
```python
from decimal import Decimal, ROUND_HALF_UP

ROAS_SCALE = Decimal("0.0001")


def compute_roas(attributed_revenue: Decimal, ad_spend: Decimal) -> Decimal | None:
    if ad_spend == Decimal("0"):
        return None
    return (attributed_revenue / ad_spend).quantize(ROAS_SCALE, rounding=ROUND_HALF_UP)
```

```python
from sqlalchemy import update
from tikplus.core.errors import APIError

stmt = (
    update(ReportDraft)
    .where(ReportDraft.id == draft_id, ReportDraft.status == "PENDING_APPROVAL")
    .values(status="APPROVED", decided_by_actor_id=leader_id, decided_at=now_utc)
)
result = session.execute(stmt)
if result.rowcount != 1:
    raise APIError(
        code="INVALID_STATE_TRANSITION",
        message="Draft is no longer in PENDING_APPROVAL state",
        status_code=409,
    )
```

## 5. Environment Variables & Commands

### `.env` Keys (see `.env.example`)
- **App & Logging:** `APP_ENV`, `APP_HOST`, `APP_PORT`, `LOG_LEVEL`, `REPORTING_TIMEZONE`
- **Database:** `DATABASE_URL`, `TEST_DATABASE_URL`
- **KPI & Governance Thresholds:** `MIN_SIGNIFICANT_SPEND_USD`, `MIN_SIGNIFICANT_SPEND_VND`, `LOW_VOLUME_MIN_CONVERSIONS`, `MANUAL_REPORT_BASELINE_MINUTES`
- **Agent & LLM:** `LLM_PROVIDER` (`stub` | `openai`), `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `AGENT_MAX_STEPS`, `AGENT_TIMEOUT_SECONDS`
- **Local Paths & Mock Feeds:** `MOCK_TIKTOK_BASE_URL`, `FIXTURES_DIR`, `OUTBOX_DIR`
- **Local Seed Credentials (seed script only):** `SEED_OPERATOR_ID`, `SEED_OPERATOR_TOKEN`, `SEED_LEADER_ID`, `SEED_LEADER_TOKEN`

### Standard Commands
- **Create venv & install dependencies:**
  - Windows (PowerShell): `python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -e ".[dev]"`
  - POSIX: `python -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"`
- **Start PostgreSQL 16:** `docker compose up -d postgres`
- **Run DB migrations:** `alembic upgrade head`
- **Seed local Operator & Leader actors:** `python -m tikplus.core.seed`
- **Run local server (API + minimal UI `/` + Swagger `/docs`):** `uvicorn tikplus.main:app --host 127.0.0.1 --port 8000 --reload`
- **Run unit tests (no DB required):** `pytest tests/unit`
- **Run full test suite (with Postgres running):** `pytest`
- **Lint, format check & typecheck:**
  - `ruff check src tests`
  - `ruff format --check src tests`
  - `mypy src/tikplus`
