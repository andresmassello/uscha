---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py
  - uscha-kit/.claude/skills/uscha-devloop/SKILL.md
  - uscha-kit/hooks/
  - uscha-kit/install-uscha.py
  - CONSTITUTION.md
model: required
model_manifest: docs/method-guard/models/models.json
---
# ADR-069: A method guard -- drift from the method is measured, a turn cannot end over blocking drift, and leaving the method needs a human

## Status: Accepted and implemented in 2.23.0 — decided by the owner on 2026-11-30 (an `adr-refine` interview, seven questions).

Every decision below was confirmed by the owner in the interview, including the model decision
(`model: required`), so none carries `(origin: agent)`. The narrative SPEC with the acceptance criteria is in
`docs/method-guard/` (repo rule 8, because the model lives there); the criteria are promoted into
`ACCEPTANCE.md` with the implementation.

## Context

In a field session an agent chased an operational pilot and shipped three behavior changes on a branch:
tests first, a witnessed `test-run` and a fresh recorded review, but no acceptance criterion for any of the
three, an agent decision never marked `origin: agent` nor confirmed, no deferred findings recorded, no seal
(`converged`, `readiness`, `check-terminado`) and no orientation markers. It said so only when the owner asked
"where is the uscha method here?". Nothing in the kit measured the exit: the markers are prose, the seal runs
when the agent decides to, and under time pressure those are the first things to go.

Options considered:

- **A) A measured drift detector, a turn-close block, and an exit only a human confirms.** *(chosen)*
- **B) Stronger wording in the skills.** Rejected: the field session already had the wording; prose does not
  survive pressure, a measurement does.
- **C) An LLM judge of each turn.** Rejected: narrated, costly on every turn, and not deterministic.

## Decision

1. **Drift is measured by the engine, comparing the repo with the ledger.** Five signals:

   | Signal | Verdict |
   |---|---|
   | 1. Code changed after the last witnessed `test-run` (its tree stamp) | **blocks** |
   | 2. A commit on the branch after the last recorded review | **blocks** |
   | 3. New tests without an `acNN_` tag, or code changed while `ACCEPTANCE.md` did not | advises |
   | 4. An `origin: agent` decision not confirmed by a human | advises |
   | 5. The branch has gone N commits without a seal (`converged` / `check-terminado`) | advises |

   "Code" for signal 1 is any tracked file, or untracked and not ignored, changed after the stamp, except
   Markdown, the method's own artifacts (ledger, ACCEPTANCE, ADRs, CONSTITUTION) and the paths the project
   lists in `method_guard.ignore`. A turn that only touches docs is not blocked. (Amended by ADR-070, 2.25.0 round 2:
   `uscha.config.json` is code -- it carries the test command -- and the acceptance file is excluded only when it is
   Markdown; the ledger and its `.uscha/` are compared by path, see ADR-070.)
2. **A turn cannot end over blocking drift (Claude Code `Stop` hook).** With blocking drift and no confirmed
   exit, the first attempt to end the turn is blocked and the agent is told what is missing. A second attempt in
   the same turn passes, and the engine records a `drift_ignored` event, shown by `readiness` and `uscha-status`
   until the seal. One block per turn: never an infinite loop, never a silent pass.
3. **Leaving the method is explicit.** `method-exit --reason "..." --requested-by <name>` records an exit.
   - What it suspends: ONLY the turn-close block. `pr-gate` and `check-terminado` require exactly what they
     require without it; leaving the method never makes a PR ready.
   - Visible: `readiness`, `uscha-status` and the PR guard's message show `OFF-METHOD` with the reason, who asked
     and since when; the turn breadcrumb becomes `[uscha · OFF-METHOD · ...]`.
   - An exit requested by the agent carries `origin: agent` and suspends nothing until a human confirms it.
   - The confirmation (`method-exit --confirm <id> --by <name>`) is run by the human in their own terminal: a
     PreToolUse hook blocks the agent from running it through its shell tool. Best-effort, text-based, like the
     other guards (ADR-058), and documented as such.
   - An exit requested by a human (`--requested-by <a name other than agent>`) is in force at once, with no
     separate `--confirm`; the same PreToolUse hook blocks the agent's shell tool from running `method-exit` with a
     `--requested-by` other than `agent`, so a human exit can only come from the human's terminal. *(Confirmed by
     the owner on 2026-12-01, after the model surfaced it as an assumption.)*
   - An exit expires on its own after 8 hours (`method_guard.exit_ttl_h`), counted from the request, not from the
     confirmation, so a late confirmation does not lengthen it. `method-resume` ends it and lists the drift
     accumulated while it was in force, as the work to close before the seal. *(TTL origin confirmed by the owner on
     2026-12-01.)*
4. **Edges.**
   - No `QA-LEDGER.json` up the cwd: the hook allows (not a uscha project).
   - The engine fails or times out: the hook blocks once naming the error; a second attempt passes and records a
     `guard_error` event. It neither opens silently nor traps the agent.
   - Cost: the drift read reuses the existing tree stamp, runs no test and no scanner, and is bounded in the suite by
     a git-launch ceiling and a wall-time net (a performance case); the observed end-to-end time on Windows is
     reported, not promised (see the amendment below).
5. **On by default.** `method_guard.mode` is `block` (default), `advisory` or `off`. A project with drift is
   blocked on its first turn after the upgrade, which is the point. A branch that lowers the mode is itself listed
   as drift in `readiness`, `uscha-status` and the PR guard's message (a visible, named trace, as in ADR-068).
6. **Outside Claude Code** (Codex, pi and the other targets) there is no blocking hook: `uscha-status` and the
   breadcrumb show the drift on every turn, and `doctor` reports `method_guard: advisory`.
7. **Invariant.** INV-METHOD-01 in `CONSTITUTION.md`: the agent does not leave the method without an exit a
   human confirmed; every drift is measured and visible.

## Implementation notes (2.23.0)

Readings the implementation took where the decision left room (REFERENCE, "Method guard", says the same):

- **Code (signal 1)** is measured against the witnessed test-run's tree stamp by content, over the files git lists as
  different from the stamp's commit (tracked, staged, committed since) or untracked and not ignored; the stamp's own
  dirty paths are added. A non-source file already dirty when the run began has no recorded content and reads as
  moved until it is committed or listed in `method_guard.ignore` (fail-closed). Skipped: Markdown, `uscha.config.json`,
  the ledger's files, the run's `.uscha` state, the reports the run wrote (not the engine's shared skip list: code under
  `bin`, `build`, `vendor`... counts, see the amendment).
- **Signal 2** blocks only when the commits changed what the review looked at (the review stamp, as `phase` reads it); a
  branch with reviewable commits and no review at all blocks too.
- **Signal 3** is about the branch against its base (code with no change to `ACCEPTANCE.md`; changed test files with no
  `acNN` tag); **signal 5** counts five commits (a constant) and asks `check-terminado`'s derivation.
- **"Until the seal"** means until the repo reads SEALED; no state is written to close an event.
- The PreToolUse guard lives in `guard-pr-gate.py` (one hook per event, one process per tool call) and the engine also
  refuses the human acts in a known agent shell.

## Reasons

- The field failure was silent, not malicious: a measured block at the end of a turn turns the silent exit into
  a deliberate, visible act.
- Only signals 1 and 2 block because they are facts without ambiguity; a refactor needs no new criterion and a
  small decision may need no ADR, so 3-5 advise.
- One block per turn keeps the agent from being trapped while leaving a ledger trace a human reads.
- The exit suspends nothing on the merge side, so it cannot become the new shortcut to a ready PR.

## Consequences

+ the exit from the method becomes a recorded, human-confirmed act instead of a silent drift.
+ drift is a number in `readiness` and `uscha-status`, not something the owner has to ask about.
- a hook runs at the end of every turn, with a cost budget to keep.
- existing projects with drift are blocked on their first turn after the upgrade.
- the confirmation guard is text-based: a determined agent can still get around it (a script, an indirect
  call); what it cannot do is get around it without a trace in the ledger.

## Out of scope

- Judging the content of the breadcrumbs or the close block.
- An LLM-based drift judge.
- A real block outside Claude Code.
- Deciding whether a change deserved an acceptance criterion: signal 3 advises, a human decides.

## Dependencies

ADR-044 (agent origin markers), ADR-055 / ADR-066 (the witnessed `test-run` and its stamp), ADR-058 (the PR
guard pattern), ADR-059 / ADR-061 (model-check), ADR-065 (the ledger lock).

## Amendment (2026-12-01) -- deviations the owner accepted, and the review's fixes

A fresh review of the 2.23.0 candidate found the points below. The owner accepted the four deviations (a-d) of the
implementation from the decision as written, and approved the fixes (e-i). Dated here because the decision text above is
the 2026-11-30 interview.

- (a) **Signal 2 is content-aware.** A commit after the last review blocks only when it changed what the review looked
  at (the review's content stamp, as `phase` reads it); a docs-only commit leaves the review current, because the release
  ritual adds evidence commits after the review.
- (b) **Signal 5's N is a constant 5**, not a config key: it is advisory only and never blocks, so a knob would buy
  nothing.
- (c) **An unreadable Stop payload passes** with a stderr note. Without a payload the hook cannot know it is a second
  attempt, so blocking could trap the agent in a turn it cannot end.
- (d) **A human whose terminal inherits CLAUDECODE from Claude Code is refused like the agent.** The marker is an
  environment fact, not an identity. Workaround, documented: confirm from a terminal that was not started from Claude Code.
- (e) **Every key of the `method_guard` block is traced against the base branch**, not only `mode`: an `ignore` of `**`
  silenced signal 1 with no other trace. A key that differs is listed (`config_changed`) wherever a lowered mode is; a
  mode that is not `block` is a visible line wherever the base stands (`mode_notice`), because a lowering committed
  straight onto the base has no comparison to show it; `drift --json` always carries `mode_lowered`. Not listed as a
  change, named in the REFERENCE: a deleted block (stricter), and a block with no base to compare against (listed as
  `base_unknown`). (AC-MG-13, AC-MG-14)
- (j) **What the guard is not watching is always on screen.** Whenever `ignore` is non-empty or `exit_ttl_h` is not the
  default, `config_notice` names the effective values wherever `mode_notice` shows, with or without a base: an `ignore`
  committed straight onto the base branch was the same kill switch by a narrower path. (AC-MG-19)
- (f) **A ledger with `method_exits` or drift events and no `integrity` key is flagged** (`integrity_missing`). The
  checksum is not a secret and the claim that it "catches an edit" was too strong: it catches an accidental edit, not a
  deliberate one. (AC-MG-15)
- (g) **The PreToolUse guard also reads env removal** (`env -u`, `env -i`, `unset`, an assignment of the marker
  variables) **and anything the shell assembles after the verb** (a dollar sign or a backtick in any token), and the limits that remain (a copied engine, `python -c`, `xargs`) are
  documented. (AC-MG-16)
- (h) **Signal 1 does not use the engine's shared skip list**: code under `bin`, `out`, `build`, `vendor`, `generated`,
  `testdata`, `coverage` counts. (AC-MG-17)
- (i) **The performance claim** says what is measured: a git-launch ceiling (16) and a wall net (3000 ms in-process);
  observed about 0.3 s in-process, 0.5 s for the drift process and 0.55 s for the Stop hook on a quiet Windows box, about
  0.8 s end to end as the owner saw it. (AC-MG-10, AC-MG-18)

## Implementation Plan

### Amendment of 2026-12-03 (2.25.3): signal 2 excuses what the floor excuses

The ritual's own commits blocked every turn after a release: the bump commit X changes the six version surfaces the quality floor already
excuses through the RB-n release-bump record (ADR-070), and the X+1 commit carries the ledger. Signal 2 now asks the floor: when the
review's own stamp comparison finds moved paths, the paths the floor (`_qf_moved`, from the review's `floor_tree`) does not call moved
are dropped -- the recorded bump while a path still holds the bytes the ritual wrote, and the ledger's footprint. Anything else still
counts: a recorded path edited after the record, a code edit, a new tracked file. The floor is read only when the review's comparison
already found a difference (a clean turn launches nothing more), and a floor answer that cannot be read keeps the review's (fail closed).
AC-MG-25.

- Affected paths: the engine (drift read, `method-exit` / `method-resume`, the `drift_ignored` and
  `guard_error` events, `readiness`, `pr-gate` message, `doctor`), `uscha-status`, two hooks (`Stop`
  turn-close, PreToolUse confirmation guard), `install-uscha.py`, `uscha.config.json` schema
  (`method_guard.mode`, `exit_ttl_h`, `ignore`), the devloop SKILL, README / REFERENCE, `CONSTITUTION.md`.
- Model first: `docs/method-guard/models/` (exit lifecycle and turn-close semantics), then RED cases.
- Patterns: the `test-run` stamp (ADR-055/066), the PR guard (ADR-058), the ADR-044 origin rule.

## Verification

- [ ] The criteria AC-MG-01..20 in `docs/method-guard/SPEC.md` and `ACCEPTANCE.md` are green in the suite.
- [ ] The model is green at its `ci` tier, its vacuity config breaks, and every counterexample has its RED case.
