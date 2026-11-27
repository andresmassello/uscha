# uscha-kit 2.20.1 -- more commands share the per-command read memo, the review scans are linear, a held README write is retried

A performance and robustness patch in the engine. No new subcommand, no schema change, no printed line
changes.

## What changed

- **`check-terminado`, `pr-gate`, `summary` and `top` join the per-command memo scope.** The scope of
  2.18.2 / 2.19.1 (git reads, report walks, coverage, review footprint kept for the length of one command)
  was opened only for `phase`, `converged`, `dashboard` and `readiness` without `--record`. These four
  never write the ledger and never take its lock: none of them reaches `_save` or `_ledger_lock` through any
  function it can call (T192 derives that from the engine source, AC-PF-30), and none is in
  `_SHORT_WRITERS` or `_LONG_WRITERS`. The scope is opened in `_main_run` and closed in its `finally`, so a
  writer that follows never sees one. Counted on a maven fixture with a recorded test-run, a snapshot and one
  clean review per QA tool (a 12-package dependency tree under `app/`), against the same engine with the 2.20.0
  scope switched back in-process (AC-PF-31):

  | command | git processes clean / dirty | directory listings |
  |---|---|---|
  | `check-terminado --json` | 6 -> 3 / 8 -> 5 | 0 -> 0 |
  | `pr-gate` | 10 -> 5 / 13 -> 7 | 473 -> 235 |
  | `top --json` | 13 -> 6 / 12 -> 7 | 7 -> 7 |
  | `summary --json` | 0 -> 0 | 0 -> 0 |

  `summary` reads neither git nor the tree: it is in the scope for consistency and gains nothing today.
- **Review convergence stops comparing every review with every path.** In `_tier_verdicts` (the SameTool
  rule: a file changed after a tool's clean review must be reviewed clean again by that tool) each clean
  review was compared with the tree once per changed path and per later clean review. It now compares each
  clean review with the tree once and finds, per file, the last review that re-reviewed it clean. On 60
  reviews over 200 paths: 204 comparisons with the tree -> 46 (one per clean review). In `_review_verdicts`
  the debt scan located each step with `list.index` for every pair of steps; it now builds the positions once:
  24,780 step comparisons -> 0 on the same 60 reviews. The verdicts are the same: 120 random ledgers give the
  same text as the nested scan (an oracle written in the test, AC-PF-34) and the same reasons and info as the
  v2.20.0 engine (AC-PF-35).
- **`facts --write` retries a write that a file watcher blocks.** `_write_claims` wrote the rewritten README
  with a bare `open(..., "w")`; on Windows a watcher that holds a gated file for a moment made it fail with
  EINVAL (errno 22) or EACCES (13). The WRITE is now retried up to 5 times with 0.05 s increasing sleeps
  (at most 0.75 s in total), then the last error is raised exactly as before. Reading the file is not retried;
  any other errno is raised at the first attempt (AC-PF-36).

## Behavior changes on upgrade

None expected. The stdout, stderr and exit code of the four commands are byte-identical with the scope on and off
(AC-PF-32, a clock field masked) and to the v2.20.0 engine in a child process, clean and dirty (AC-PF-33).
As with the four commands of 2.19.1, inside one command the git state and the report set are a single
snapshot read once.

## Honest limits

- Counts, not seconds: they say how many git processes and listings a command makes, not how long a large project
  waits. The `top` listings did not move (7 -> 7), and `check-terminado` lists nothing, so for those the saving is
  in git processes only.
- The quadratic cost was found by reading the loops, and it is measured on synthetic ledgers (60 reviews, 200
  paths). A real ledger usually holds a few reviews per tool; the saving there is small, and `wit.between` was
  already memoised per pair (what remained was building its key and walking the list). `_path_tier` (paths x
  globs) was not touched: its cost is paths times the declared globs, not reviews times paths.
- `_review_verdicts` now keys a step by identity instead of by equality; the two differ only for two equal step
  dictionaries, which a ledger never holds (every step carries its own number).
- The write retry is deterministic-tested with an injected failure; no real watcher was used. A file held longer
  than the 0.75 s window still fails as it did.
- `readiness --record`, `snapshot`, `test-run` and every other writer are unchanged and still ask per call.

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
