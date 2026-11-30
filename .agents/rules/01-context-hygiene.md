---
description: Context window discipline, error compaction, and Elephant/Goldfish review protocol
alwaysApply: true
---

# Context Hygiene & Review Protocol

1. **Selective Context Loading:**
   - Read only the files required for the current phase. Do not scan unrelated directories unless explicitly asked.
   - Keep `docs/state.md` under 100 lines. Summarize completed work into concise bullet points; never paste raw terminal logs into `docs/`.

2. **Error Compaction (Stop Fix-Loops):**
   - If a bug or test failure is not resolved after 2 attempts, STOP guessing.
   - Write a compact summary under `Open Issues / Compacted Errors` in `docs/state.md` (Symptom, Root Cause Eliminated, Next Hypothesis) and instruct the user to start a fresh session.

3. **Elephant vs. Goldfish Modes:**
   - **Elephant Mode (Design & Planning):** Maintain holistic awareness across `docs/spec.md`, `docs/stack.md`, and system boundaries.
   - **Goldfish Mode (Review & Audit):** When asked to review or audit code, ignore prior assumptions and inspect ONLY `docs/spec.md`, `docs/stack.md`, and the target code/diff objectively.