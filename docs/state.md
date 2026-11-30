# Execution State (`state.md`)

- **Current Phase:** `stack-setup`
- **Active Git Branch:** `master`
- **Current Task:** Session 3 — Select and lock approved tech stack, directory layout, coding conventions, and local commands in `docs/stack.md`

## Done
- [x] Initialized `.agents/` rules, skills, and `docs/` structure
- [x] Completed Ideation & scope alignment (2-day build constraint, 2-role Flow 1 MVP v1, verbal interview walkthrough goal)
- [x] Documented Sections 1 & 2 in `docs/spec.md` (Problem & Goal, User Flows, In-Scope MVP v1, Out-of-Scope)
- [x] Completed System Architecture, Data Flows, 15-table DB Schema, API/Tool Contracts, and Edge Cases/Security in `docs/spec.md` (Sections 3–5)

## Next Step
- [ ] Select and lock approved tech stack, libraries, folder structure, and commands in `docs/stack.md`
- [ ] Transition to implementation planning (`tasks/plan.md` & `tasks/todo.md`) after stack lock

## Open Issues / Compacted Errors
- None

## ADR (Approved Architecture Decisions)
- **ADR-001 (MVP Scope Lock):** Scope v1 exclusively to Automated Campaign Reporting & KPI Insights (2 roles: Operator + Leader) over simulated dirty local data/dispatch for a 2-day build and verbal interview walkthrough; defer KOC Booking, RAG, Multi-Agent, live APIs, and polished UI.
- **ADR-002 (Control & Reliability First):** Enforce deterministic KPI/attribution calculation (never LLM math), bounded Single-Agent tool calling with structured citations, mandatory Leader approval before dispatch, and idempotent local dispatch with full audit logging.
- **ADR-003 (Modular Monolith + Wire-Compatible TikTok ACL & Pinned Snapshots):** Build a local Modular Monolith with an Anti-Corruption Layer mirroring TikTok Marketing API v1.3 (`report/integrated/get/`) and TikTok Shop Partner API `202309` (`orders/search`) envelopes via local mock sources (`MOCK_HTTP`/`FIXTURE`), order-level deduplication (`normalized_shop_orders`), immutable `kpi_snapshots` pinned to drafts, and two-phase transactional outbox (`report_dispatches`).