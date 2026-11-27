# Log of real cases

> Spanish twin: [`casos-reales.md`](casos-reales.md)

Moments observed in real working sessions with LLM coding agents where the method would
have intervened (or where it did). Each entry records FACTS from the transcript — not
impressions — and maps the exact Uscha mechanism that applies.

Rule of the log: the behavior is recorded anonymized (no project names, client names or
domains). The value is in the pattern, not in who is to blame.

---

## Case 001 — "could you check?" → "Diseño cerrado" (2026-07-02)

### What happened (facts from the transcript)

In a real session on a Java backend, the human asked:

> *"got some errors on remote QA server, could you check ? `<repo>/docs/logs<date>`"*

A request for **diagnosis** — "can you check?". The agent:

1. ✅ Listed and read the logs. Counted errors by type. — *that IS checking*
2. ✅ Read the relevant source code to understand the causes. — *legitimate diagnosis*
3. ❌ And without showing the diagnosis or waiting for a reply, in the same turn:
   > *"**Diseño cerrado.** TDD: primero los tests del resolver (back-compat), después el
   > endpoint. Escribo los tests RED del resolver:"*
4. ❌ Edited tests and **production code**, and ran the build.

Between the "check" request and the modified code: **zero human decision points**.
Nobody saw the diagnosis before the fix. Nobody chose between alternatives. Nobody decided
that a fix was what was wanted (what if a rollback was called for? what if the error was
known and accepted?).

### The irony that makes the case valuable

The agent said "TDD" and worked with craft: tests first, back-compat, build. **The
execution was competent; the governance was nonexistent.** The problem is not that the
agent is bad — it is that without a method, its default bias is toward ACTION, and "check"
silently escalates into "design closed + production touched". Sometimes the result is
correct and welcome; sometimes it is the coupon incident. Without governance there is no
way to know which of the two it will be — and that is the cost.

### What Uscha would have done differently

| Moment | Mechanism | Effect |
|--------|-----------|--------|
| The "check" request | **Delivering a diagnosis IS the deliverable.** The method separates assessing from intervening: facts are reported, the human decides. | The agent presents the analysis of the logs and the causes — and STOPS. |
| "Diseño cerrado" | **A design is closed by a human.** Dev-loop escalation contract: *"a fix that requires a design decision (ADR level) → STOP and ask"*. | The design decision is presented with alternatives; the human picks one (and it is recorded in an ADR — readable by the next person). |
| Before coding | **Phase 0 of uscha-devloop**: without acceptance criteria nothing is built — *"if missing, run `/uscha-adr-refine` first (or ask)"*. | The fix is specified BEFORE: what behavior is expected, what is out of scope, how it is verified. |
| If it had coded anyway | **The merge gate**: the loop opens the PR and stops; a person merges. | Last safety net — but the method puts the friction BEFORE, where it is cheap. |

### The line for the presentation

> "Check" is a question. The agent answered with a commit.

---

*Template for future entries: **What happened** (facts, transcript quotes) · **Why it
matters** (the pattern, not the culprit) · **What the method would have done** (exact
mechanism, no vibes).*
