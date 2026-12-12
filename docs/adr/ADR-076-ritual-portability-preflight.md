---
governs:
  - tools/release.py
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/tests/blocks/t229_1.py
  - docs/quality-floor/models/deep-shipped-wide.cfg
  - docs/quality-floor/models/models.json
model: not-needed -- each decision adds a check that refuses, a filter or a bound to an existing flow; the ritual gains no state that opens and closes, and the one model change (StaticHolds in deep-shipped-wide) is ADR-073's model, measured by its own deep run (confirmed: 2026-12-09)
---
# ADR-076: The release ritual measures what broke the 2.28.0 tag -- a py3.8 suite and the model-check ci tier in preflight, a static step, and the 2.28.x known limits closed

## Status: Accepted and implemented in 2.29.0 -- decided by the owner on 2026-12-09 (scope: all six 2.28.x known limits; the pre-ritual checklist is a refusing preflight; the py3.8 run is the full suite).

The criteria `AC-KL-01..10` are in `ACCEPTANCE.md` (ticked), measured by T232. They claim nothing the suite does not run (repo rule 2).

## Context

The v2.28.0 tag went red on two things the release ritual did not measure: a Python 3.8 standard-library difference inside the engine
(`os.walk` recursion, AC-SR-22) and a model over the 60 s ci budget (ci-shipped at 60.9 s). v2.28.1 then lost its windows py3.8 cell to the
35-minute limit. The 2.28.0, 2.28.1 and 2.28.2 changelogs list six known limits left for a later release:

1. T229 is the slowest block on the windows py3.8 cell, the cause of the cancelled cell.
2. `tools/release.py` runs `test-run` but not `static-run`, so this repo (which declares `ruff`) is not sealed by the ritual alone; 2.28.0 and
   2.28.2 ran it by hand before step 6.
3. `release.py --wait-ci` polls 45 minutes, `publish.yml` 55.
4. `deep-shipped-wide.cfg` explores the static variables but does not list `INVARIANT StaticHolds`, so StaticHolds is checked only up to
   `MaxCode = 2`.
5. `model-check --run` runs every manifest of a tier; re-measuring one config means running them all.
6. The checks that would have caught the 2.28.0 tag (py3.8, the ci tier) live in a memory note, not in the ritual.

On limit 6 the options were a refusing preflight (A), an advisory preflight (B) or a written checklist (C); the owner chose A. On its py3.8
scope the options were the full suite, the blocks changed since the last tag, or those plus the blocks mapped to changed verbs; the owner
chose the full suite, because the 2.28.0 failure was in the engine, which changes in nearly every release, and a changed-blocks run would not
have caught it.

## Decisions

1. **T229 gets cheaper, nothing it asserts is dropped.** Its fixtures are shared and its engine calls reduced; every `AC-SR` id it asserts at
   2.28.2 is still asserted, with the same assertion. Cost is counted deterministically (engine subprocess invocations), not by a clock: the
   count must drop by at least 30 % from the 2.28.2 count, and both counts are written in the changelog.
2. **A static step in the ritual (I10).** In step 5, right after the suite's `test-run` is recorded, `release.py` runs
   `qa_ledger.py static-run --repo <R>` for every repo that declares `static_commands`; a run that is not `COMPLETED` or that leaves a gated
   finding is a refusal naming I10. Its record lands in X+1 with the rest of the evidence. A repo that declares no `static_commands` is named
   and skipped.
3. **`--wait-ci` polls 55 minutes**, the same as `publish.yml`.
4. **StaticHolds in the wide config.** `deep-shipped-wide.cfg` lists `INVARIANT StaticHolds`; the deep run is re-measured by hand and
   recorded in `models.json` (`measured`, with the inputs' sha256).
5. **`model-check --manifest PATH`** (repeatable) limits `check` and `--run` to the named manifests; a path that is not a declared manifest is
   exit 2 naming it. Without the flag nothing changes.
6. **A portability preflight that refuses (I11, I12).** Before X is committed, `release.py`:
   - runs the full suite under the interpreter named by `USCHA_PY38` (`PYTHON` pointed at it, the ritual's own environment otherwise), and
     refuses on a non-zero exit (I11). `USCHA_PY38` unset or not a Python 3.8 interpreter is a refusal naming how to set it;
   - runs `tools/model-check.py run --tier ci` with the engine's jar lookup (`--jar`, `model_check.jar`, then ADR-075's default path), and
     refuses on red, on a config over its limit, or when Java or the jar is missing, naming `model-check --fetch-tlc` (I12).
   - Each check is skipped only by its own explicit flag with a reason (`--skip-py38 "<why>"`, `--skip-models "<why>"`), and the reason is
     printed and written into the release state file. Nothing is skipped by default.
   This run records nothing in the ledger; the evidence is still the step-4 suite at X.

## Reasons

- The ritual is the last gate before a tag the owner cannot take back; what broke a tag once belongs in it, measured, not in a note.
- Full suite over changed blocks: the failure class is a standard-library difference anywhere the suite reaches, and the engine is the part
  that changes most.
- A deterministic invocation count, not wall time, because the cell's time varies between runs on the same content (29 and 35+ minutes).

## Consequences

+ A py3.8 or model-budget break is caught before X exists, not after the tag.
+ The seal no longer depends on remembering a hand-run `static-run`.
- Every ritual costs a second full suite (about 10-15 minutes) and needs a local Python 3.8 and Java.
- The two skip flags are a way around the checks; their reasons are printed and kept, not judged.

## Out of scope

- A bash 3.2 or macOS run (unsupported since ADR-071).
- Running the deep tier in the ritual.
- Making the CI matrix faster beyond T229.

## Implementation Plan

- Affected paths: `tools/release.py` (I10-I12, `--skip-py38`, `--skip-models`, 55 minutes), the engine's `model-check` (`--manifest`),
  `uscha-kit/tests/blocks/t229_1.py`, `docs/quality-floor/models/deep-shipped-wide.cfg` and `models.json`, `CLAUDE.md` rule 9 and the
  docstring of `tools/release.py` (I10-I12).
- Tests: RED first, one case per criterion in T232; `release.py`'s refusals are driven with a fake interpreter and a fake model-check so the
  block never runs a nested suite or TLC.

## Verification

- [ ] `AC-KL-01..10` green in the suite.
- [ ] The wide config's deep run recorded in `models.json`.
