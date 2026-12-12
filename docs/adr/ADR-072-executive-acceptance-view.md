---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/REFERENCE.md
model: not-needed -- a pure derivation: it reads three files and writes four, holds no state between calls, and decides no gate (origin: agent, confirmed: 2026-12-05)
---
# ADR-072: An executive acceptance view -- `exec-view` derives what a non-engineer reads from the acceptance file, the JUnit report and the ledger

## Status: Accepted and implemented in 2.27.0 -- the owner confirmed every decision below on 2026-12-05 (ADR-044). Amended 2026-12-09 by ADR-074: `exec-status.json` gains `readinessReasons`, `evidenceCurrent` and `evidenceReason` (implemented in 2.29.0).

Measured by `AC-EX-01..07` (T228, sidecar `.exec-view-cases.json`). The criteria are in `ACCEPTANCE.md`; they claim only
what that block runs (repo rule 2).

## Context

ACCEPTANCE.md has hundreds of criteria and the suite writes a JUnit report that says which ones passed. A client, a
manager or a steering group cannot read either: they ask "what does the system promise, and is it measured?". The
answer was being built by a hand-run script that carried this repo's section names inside it, so it could not serve any
other project and rotted as soon as a section was renamed. Two hand-made numbers are the failure the method exists to
prevent; so the view has to be derived by the engine, from the same files the gate reads, and say plainly what it
could not read.

## Decisions

1. **A read-only verb `exec-view --out <dir> [--json]`** writes four small JSON datasets, `exec-acceptance.json`,
   `exec-capabilities.json`, `exec-status.json` and `exec-runs.json`, each `{"rows": [...], "meta": [...]}`. It reads
   the acceptance file, the JUnit report(s) and the ledger **as files**: no lock, no migration, no save, no test run.
   Rendering (a slide, a page, a dashboard) is the consumer's. (origin: agent, confirmed: 2026-12-05)
2. **One row per criterion id, five statuses.** `green` (a passing testcase and no failing one carries the id), `red`
   (any failing or erroring testcase does: a red vetoes, as in the readiness rollup), `unmeasured` (only skipped
   testcases, or no report at all), `not-reported` (listed in the acceptance file, no testcase names it) and `unlisted`
   (a testcase names it, the acceptance file does not). Ids are read with the engine's own grammar
   (`AC-nn` and `AC-FAM-nn`), so `AC-01`, `AC_1` and `ac1` are one id. (origin: agent, confirmed: 2026-12-05)
3. **The grouping is the project's, not the engine's.** `exec_view.capabilities` in `uscha.config.json` is a list of
   `{id, title, promise?, match}`; a section belongs to the first capability whose `match` keyword is a
   case-insensitive substring of the nearest header above the criterion (`##` or deeper; a `#` title is not a section, so
   a criterion under a `###` subsection is matched against the subsection's text, not its parent's). The block is
   validated like every other key (by `init` and by the verb; T228 measures both); a malformed one is refused with the key named and nothing is written. With no block everything is one
   group, `all`. With a block, a section no keyword reaches is `other` and an unlisted id is `unlisted`; both are shown,
   never dropped. (origin: agent, confirmed: 2026-12-05)
4. **A number it cannot read is `null`; a missing input is UNMEASURED, with the reason.** No report file: every row is
   `unmeasured` and the summary says why, never an empty pass. No ledger: the status row is all `null` and the ledger is
   UNMEASURED with the reason; a ledger without a `measured` block, `test_runs` or `release_bumps` leaves the fields read
   from it `null`. A ledger with several repos and no `--repo` leaves the repo-specific fields (phase, loops, the last
   run) `null` and says so; `exec-runs.json` then holds every repo's runs, and a `--repo` the ledger does
   not name reads `null` with no reason line. No acceptance file: exit 2, nothing written. A `--junit` that is not a file,
   or is not valid JUnit, is refused. (origin: agent, confirmed: 2026-12-05)
5. **It does not judge freshness.** The verb reads the report files it is given; it does not apply the witness or the
   staleness rules `readiness` applies. The `Suite run` field carries the report's own `timestamp` so a reader can see
   how old it is. A stale green reads green here and red or UNMEASURED in `readiness`, and the verb does not close
   that gap: it is a view, not a gate. (origin: agent, confirmed: 2026-12-05)
6. **No model.** The verb has no state and no rule over time, so the model question of repo rule 12 is answered
   `not-needed`; the replays that matter (one criterion per status, the refusals, the nulls) are fixtures in T228.
   (origin: agent, confirmed: 2026-12-05)

## Consequences

- One more subcommand (the count in `SYSTEM-FACTS.json` and the published claims moves with it, at the release).
- The verb writes the four files into `--out` and, in a uscha project (a config or a ledger beside the ledger), like every engine call, appends one line to the profiler log
  `.uscha/profile.jsonl` beside the ledger (ADR-067), creating `.uscha/` and its `.gitignore` when they are missing; it changes no other file of the repo, the
  ledger or the config.
- Out of scope: rendering, a threshold on the numbers, applying `readiness`'s freshness rules, reading coverage.

## Amendment (2026-12-09, owner decision, by ADR-074)

`exec-status.json` gains three fields, so a deck can say what the process has not closed and whether the evidence is current, from this verb's datasets alone:

- **`readinessReasons`**: the same reasons `readiness` prints, as plain text.
- **`evidenceCurrent`** (bool) and **`evidenceReason`** (text): whether the evidence comes from the latest witnessed `test-run` over the current code, computed with the freshness rule `readiness` and the floor already use.

Decision 5 ("it does not judge freshness") is narrowed, not reversed: the verb still decides no gate and still shows the report's own `timestamp`; it now also *reports* whether the evidence is current, as data, and blocks nothing. Decision 1 stands: rendering belongs to the consumer, and the renderer ADR-074 adds is a skill, not the engine. Measured by `AC-EX-08` and `AC-EX-09` (implemented in 2.29.0).
