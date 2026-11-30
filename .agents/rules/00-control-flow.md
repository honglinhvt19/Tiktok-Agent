---
description: Core multi-session control flow, scope boundaries, and state handoff rules
alwaysApply: true
---

# Control Flow & Multi-Session Rules

1. **Single Source of Truth:**
   - Product requirements, architecture, DB schema, and API contracts live in `docs/spec.md`.
   - Approved tech stack, libraries, folder structure, and CLI commands live in `docs/stack.md`.
   - Current execution state, completed tasks, and active blockers live in `docs/state.md`.

2. **Strict Session Scope (Small, Focused Agents):**
   - Execute ONLY the task assigned in the current chat session.
   - Never implement features listed under `Out-of-Scope` in `docs/spec.md`.
   - Never install new dependencies or switch libraries outside `docs/stack.md` without explicit human approval.

3. **Conflict Resolution & Human-in-the-Loop:**
   - If a request conflicts with `docs/spec.md` or `docs/stack.md`, STOP immediately, explain the conflict, and propose updating the `.md` spec before modifying code.
   - Pause and ask for confirmation before making destructive DB changes or altering core API contracts.

4. **Stateless Session Handoff:**
   - Before ending a session or finishing a milestone, update `docs/state.md` concisely (`Current Task`, `Done`, `Next Step`, and any `ADR`).