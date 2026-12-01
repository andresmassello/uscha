# uscha-kit 2.23.0 -- a method guard: drift from the method is measured, a turn cannot end over blocking drift, and leaving the method needs a human

One owner decision (ADR-069, criteria AC-MG-01..20, smoke T209 and T211, INV-METHOD-01). In a field session an agent shipped
three behavior changes with tests and a review but no acceptance criterion, no seal and no marker, and said so only when
asked "where is the uscha method here?". Nothing in the kit measured the exit. Four new subcommands (`drift`,
`method-exit`, `method-resume`, `drift-record`, 74 in all), one new hook, and a model written before the code.

## What changed

- **`drift [--json]` measures five signals** (AC-MG-01..03). Code changed after the last witnessed `test-run` (by
  content against the run's tree stamp: committing exactly the tested tree is not a change) and a commit after the last
  recorded review that changed what it looked at BLOCK; untagged tests / an unchanged `ACCEPTANCE.md`, an unconfirmed
  `origin: agent` decision and five commits without a seal ADVISE. Markdown, the method's artifacts, the run's own state
  and `method_guard.ignore` are not code; code under `bin`, `build`, `vendor`, `generated`... counts (AC-MG-17). A pure
  reader: git only, no test, no scanner. AC-MG-10 bounds it by a git-launch ceiling (16) and an in-process wall net
  (3000 ms); observed about 0.3 s in-process, about 0.5 s as a process and 0.55 s for the Stop hook on a quiet Windows box, about
  0.8 s end to end as the owner saw it.
- **The `Stop` hook** (`hooks/stop-method-guard.py`, Claude Code, AC-MG-04, AC-MG-09): the first attempt to end a turn
  over blocking drift is blocked and names what is missing; the second passes and the engine records `drift_ignored`,
  shown by `readiness` until the repo is sealed. No ledger allows; an engine failure blocks once, then passes recording
  `guard_error`. It relies on `stop_hook_active` in the Stop payload (documented in the hook).
- **`method-exit` / `method-resume`** (AC-MG-05..08): an exit the agent requests (`--requested-by agent`) suspends
  nothing until a human confirms it (`--confirm ID --by NAME`, in their own terminal); one a human requests is in force at
  once; it expires 8 hours (`method_guard.exit_ttl_h`) after the request; it suspends only the turn-close block, so
  `pr-gate` and `check-terminado` ask for exactly what they asked; `OFF-METHOD` shows in `readiness`, `drift`, `pr-gate`
  and the PR guard's message; `method-resume` lists the drift accumulated meanwhile.
- **The agent cannot confirm its own exit** (AC-MG-06): `guard-pr-gate.py` (PreToolUse) blocks a shell command running
  `method-exit --confirm` or a `--requested-by` other than `agent`, and the engine refuses the same acts in a known
  agent shell. Text-based and best-effort, like the other guards.
- **`method_guard.mode`** is `block` (default), `advisory` or `off`; a change to ANY key of the block against the base
  branch (`ignore`, `exit_ttl_h`, `mode`) is listed in `readiness`, `drift` (`config_changed`), `pr-gate` and the PR
  guard's message (AC-MG-13), and a mode that is not `block` is a visible line wherever the base stands, a lowering
  committed straight onto the base included (`mode_notice`, AC-MG-14); `drift --json` always carries `mode_lowered`. Outside Claude Code `doctor` reports `method_guard: advisory` (the JSON key is
  present only then, so a healthy Claude target's shape is unchanged) and `uscha-status` shows the drift.
- **The installer** copies and registers the Stop hook (`hooks.json` too), `doctor` checks it and runs it, and uninstall
  removes it; the doctor probe of the Stop hook has no side effects.
- **The model** (AC-MG-11): the three teeth of `docs/method-guard/models/` moved into the manifest with the AC case that
  replays each (AC-MG-04, AC-MG-05, AC-MG-06). `python tools/model-check.py check` stays at 0 findings; the teeth were not run
  under TLC in the session that wrote the cases, and the CI `models` job is the gate.

- **Review fixes** (a fresh review of the first cut; AC-MG-13..20): the ignore list is no longer an invisible kill
  switch; a ledger with method exits or drift events and no `integrity` key is shown as unverifiable (`integrity_missing`,
  AC-MG-15; the checksum is not a secret and the REFERENCE says what it does not catch); the PreToolUse guard also reads
  `env -u` / `env -i` / `unset` and flags the shell assembles (AC-MG-16), with the remaining best-effort limits written
  down; the performance claim now says what is measured (AC-MG-18). ADR-069 carries the four owner-accepted deviations as a
  dated amendment (2026-12-01).

## What did not change

`pr-gate`, `check-terminado` and `phase` decide exactly as before; a project that never leaves the method and never lowers
the mode, never edits the `method_guard` block against its base, keeps the default `mode`, `ignore` and `exit_ttl_h` and never loses its ledger's
`integrity` key sees the same `readiness` and `pr-gate` payloads (the `method_guard` key and the readiness lines are
present only when there is something to show). A project with drift is blocked on its first turn after the upgrade, which is the point.

## Limits

Claude Code only for the block. The guards read text and the tree: a script, a copied engine or an indirect call gets
through, leaving the trace the exit always leaves. A hand-edited ledger leaves none: the integrity checksum is not a
secret (it can be recomputed or deleted), and the new `integrity_missing` warning covers only the deletion. A
`method_guard.ignore` or `exit_ttl_h` that is not the default is always shown (`config_notice`), with or without a base
branch; a deleted block lists nothing (it is stricter) and no base branch is listed as `base_unknown`. A non-source file already dirty when a test-run began reads as moved until it is committed or
listed in `method_guard.ignore`.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
