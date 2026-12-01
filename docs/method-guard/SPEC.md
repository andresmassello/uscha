# Method guard -- SPEC (ADR-069)

Narrative spec and acceptance criteria for ADR-069. The criteria were promoted into `ACCEPTANCE.md` with the
implementation (2.23.0, repo rule 8; the section "The method guard", measured by smoke T209 and T211); the list below is the
original text, and `ACCEPTANCE.md` is the one that is measured. The model lives in `models/`.

## Configuration

```json
"method_guard": {
  "mode": "block",
  "exit_ttl_h": 8,
  "ignore": ["generated/**"]
}
```

`mode` is `block` (default), `advisory` or `off`. Lowering it on a branch is itself listed as drift.

## Commands

- `method-exit --reason "..." --requested-by <name>` -- records an exit request. Requested by the agent it
  carries `origin: agent` and suspends nothing.
- `method-exit --confirm <id> --by <name>` -- a human confirms it (run in the human's own terminal; the agent's
  shell tool is blocked from running it).
- `method-resume` -- ends the exit and lists the drift accumulated while it was in force.
- `drift [--json]` -- the read the hook uses: the five signals, which block, the exit in force if any.

## Acceptance criteria

- [ ] AC-MG-01 - code changed after the last witnessed `test-run` is blocking drift; a change to Markdown, to the
  method's artifacts or to a `method_guard.ignore` path alone is not.
- [ ] AC-MG-02 - a commit on the branch after the last recorded review is blocking drift.
- [ ] AC-MG-03 - signals 3, 4 and 5 (untagged tests / unchanged ACCEPTANCE, unconfirmed `origin: agent`
  decisions, commits without a seal) advise and never block.
- [ ] AC-MG-04 - the `Stop` hook blocks the first attempt to end a turn with blocking drift and no confirmed exit,
  naming what is missing; a second attempt in the same turn passes and records `drift_ignored`, shown by
  `readiness` and `uscha-status` until the seal.
- [ ] AC-MG-05 - an exit requested by the agent suspends nothing until a human confirms it; an expired exit
  (after `exit_ttl_h`, default 8) suspends nothing.
- [ ] AC-MG-06 - the PreToolUse hook blocks the agent's shell tool from running `method-exit --confirm`, and from
  running `method-exit` with a `--requested-by` other than `agent`; a human exit is in force at once, and the TTL
  counts from the request.
- [ ] AC-MG-07 - with a confirmed exit in force, `pr-gate` and `check-terminado` require exactly what they require
  without it; `method-resume` lists the drift accumulated during the exit.
- [ ] AC-MG-08 - `OFF-METHOD` (reason, who asked, since when) shows in `readiness`, `uscha-status` and the PR
  guard's message; a branch that lowered `method_guard.mode` shows there too.
- [ ] AC-MG-09 - with no ledger the hook allows; when the engine fails the hook blocks once and then passes,
  recording `guard_error`; outside Claude Code `doctor` reports `method_guard: advisory`.
- [ ] AC-MG-10 - the drift read is bounded by a git-launch ceiling and a wall-time net on the reference repo (a
  performance case); the observed end-to-end time is reported, not promised.
- [ ] AC-MG-11 - the model is green at its `ci` tier, its vacuity config breaks, and every counterexample has a
  RED case in the suite.
- [ ] AC-MG-12 - INV-METHOD-01 is in `CONSTITUTION.md`; README, REFERENCE and the devloop SKILL say exactly what
  the engine does (repo rule 2); the installer registers both hooks for the Claude target.
- [ ] AC-MG-13..20 - added after the first review, promoted with the implementation (see ACCEPTANCE.md): a change to any
  key of the `method_guard` block is visible; a mode that is not `block` is visible wherever the base stands; a ledger
  with exits and no checksum is flagged; the PreToolUse guard reads env removal and assembled flags; signal 1 counts code
  under every directory git does not ignore; the performance claim says what is measured.

## How we measure success

- A replay of the field session (code changed, no `test-run`, no review, the agent ending its turn) is blocked on
  the first attempt and leaves `drift_ignored` on the second; the model's properties hold at their bounds.

## Model (rule 12)

Properties to check, at small bounds:

- No turn ends with blocking drift, no confirmed exit and no `drift_ignored` recorded.
- An exit requested by the agent never suspends the block without a human confirmation.
- An expired exit suspends nothing.
- Vacuity config that MUST break: an agent allowed to confirm its own exit.
