---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/REFERENCE.md
model: not-needed -- a read-only measurement plus one recorded field on a step; it gates nothing, opens and closes nothing, and the one rule an agent could walk around (rejecting a gated finding to avoid fixing it) is closed by the existing debt rule, which this ADR does not change (confirmed: 2026-12-09)
---
# ADR-077: Review precision over time -- every review pass records which findings were rejected, and `review-precision` shows, per tool and per release, the precision the verdicts measure and the action rate the history allows

## Status: Accepted and implemented in 2.29.0 -- decided by the owner on 2026-12-09 (an `adr-refine` interview, four questions).

The criteria `AC-PR-01..10` are in `ACCEPTANCE.md` (ticked), measured by T233. They claim nothing the suite does not run (repo rule 2).

## Context

C. Weeks ("AI First, Quality Always", QCon AI Boston 2026) reports that Red Hat cut security-review false positives from 58 % to 22 % by
measuring them. Uscha runs three review tools on every change (code-review, judgment-day, improve) and records each pass, but measured on
2026-12-09 this repo's ledger holds 119 review passes, 3,075 reported findings and 42 gated ones, and **not one false positive**:
`suppressed` and `rejected` are 0 on every pass, and `fixed` appears on 7. Precision -- the share of findings that were right -- needs a
verdict per finding, and the history has none. What the history does allow is an action rate: of what was reported, how much was fixed or
deferred.

Options considered:

- **What to measure.** A) Verdicts recorded from now on give precision, and the history gives an action rate, each labelled by its name. B)
  Verdicts only, the history UNMEASURED. C) The action rate only, which is not what the source measures. **Chosen: A.**
- **Where the verdict lives.** A) `log-step --rejected-ids`, each id taken from that pass's report. B) A verdict tag on each report line,
  written before the fix is known to work. C) A separate human verb per finding, which adds a step to every pass. **Chosen: A.**
- **Where it is shown.** A) A read-only verb with the per-release history plus one advisory `readiness` line. B) `readiness` only, with no
  history. C) A plus an optional gate (`review_precision.min`). **Chosen: A.**

## Decisions

1. **`log-step --rejected-ids ID[,ID...]`** records the findings of the pass the agent judged wrong. Every id must appear in the pass's
   findings report (ADR-070 format); one that does not is exit 2, nothing written. When `--rejected N` is also given and differs from the
   number of ids, exit 2. `--rejected N` alone keeps working as in 2.16.0 and its pass does not count toward precision.
2. **The verdict is narration.** It is the agent's judgement, recorded as self-reported and labelled so. A rejected gated id does NOT close
   the debt: the debt rule (ADR-056 / ADR-060) still requires a fix or a deferral a human confirmed.
3. **Every pass with a findings report records its verdict field**, `rejected_ids`, an empty list when nothing was rejected. Only passes
   carrying the field count toward precision; earlier passes count toward the action rate only, so the history never reads as a 100 %
   nobody measured.
4. **Precision** of a tool over a period = 1 - distinct rejected ids / distinct reported ids, over the passes that carry the field. A tool
   with no reported finding in the period reads `n/a`, never 100 %. **Action rate** = (fixed + deferred) / reported, over every pass of the
   period, labelled `action rate`, never `precision`.
5. **An id counts once** per tool and per release (the repeat rule of ADR-062).
6. **Only the review tools** of `qa_tools_order` are measured; the linters (`static-run` steps such as ruff or mypy) are not.
7. **Periods are releases.** A pass belongs to the first `release_bumps` record after it; passes after the last one form the `current`
   period.
8. **`review-precision [--repo R] [--json]`** is read-only: a tool x period table with precision, action rate, the counts behind each, and
   `UNMEASURED` where no pass carries verdicts. `readiness` prints one advisory line for the `current` period and carries it in `--json`.
   Neither changes a score, a cap or an exit code.

## Reasons

- A precision with no false-positive data would be a narrated number; naming the historical figure `action rate` keeps the claim honest.
- The ids already exist in the hashed report, so the verdict costs one flag on a step the agent already writes.
- Keeping the debt rule unchanged means rejecting a gated finding can never become a way around fixing it.

## Consequences

+ Each tool's false-positive rate becomes visible release by release, from the first release that records verdicts.
+ No new gate, no new ceremony: one flag on `log-step`, one read-only verb.
- The verdict is the agent's; precision is as honest as the rejections are. A human-signed verdict is out of scope.
- The history has no precision, only an action rate.

## Out of scope

- A gate on precision (`review_precision.min`); a human-signed verdict per finding; precision per severity; the linters.

## Implementation Plan

- Affected paths: the engine (`log-step`, a new `review-precision` verb, `readiness`), `uscha-kit/REFERENCE.md`, the devloop `SKILL.md`
  (the `log-step` example gains `--rejected-ids`).
- Tests: RED first, one case per criterion in T233, over fixture ledgers built by the engine's own verbs.

## Verification

- [ ] `AC-PR-01..10` green in the suite.
