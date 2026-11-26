# uscha-kit 2.18.2 -- a read-only command reads the working tree once, not once per gate

A performance fix in the engine. No new subcommand, no schema change, no change to any verdict or to
any line the engine prints.

## What changed

- **`phase`, `readiness`, `dashboard` and `converged` keep their working-tree reads for the length of
  the command.** Each of them asks git the same four questions -- the toplevel (`rev-parse
  --show-toplevel`), HEAD (`rev-parse HEAD`), `status --porcelain -uall -- .` and the diff from the
  last snapshot's commit to HEAD -- once per witness, once per gate and once per helper
  (`_content_state`, `_tree_stamp`, `_review_stamp`, `_evidence_live`, `_sum_ac_tags`). The number of
  `git` processes therefore grew with the gates a repo carries, and `dashboard` (which runs the
  whole `readiness` inside it) paid for it twice. `main` now opens a per-command scope for exactly
  those commands and closes it in a `finally`; while it is open a SUCCESSFUL answer is kept per
  (repo path, argv), and the two tree stamps are kept per repo.
  Counted at `subprocess.run` on the two-repo fixture of T185: `phase` 10 -> 5, `readiness` 28 -> 8,
  `dashboard` 46 -> 8; on this repository's own clean tree `phase` 6 -> 5, `readiness` 11 -> 5,
  `dashboard` 16 -> 5. The count per command is now bounded by the number of repos, not by the number
  of gates; a dirty tree adds the `git hash-object` of its changed files, once per stamp.
- **The scope is one command, never the process.** It is opened only for `phase`, `readiness`
  (without `--record`), `dashboard` and `converged`: the commands that write nothing. Every other
  command -- `test-run`, `snapshot`, `log-step`, `review-start`, `readiness --record`, anything that
  writes reports or the ledger, or reads again after a write -- runs with no scope and asks git every
  time, as 2.18.1 did. `_save` also empties the scope, and a failed git read or any argv outside the
  four state reads is never kept (fail closed: it is computed as before). The stamps a read hands out
  are copies, so a caller cannot change what the next caller sees.

## Behavior changes on upgrade (read before upgrading)

- None. The stdout, stderr and exit code of `phase`, `readiness --json`, `dashboard --json` and
  `converged` are byte-identical to 2.18.1 on a clean tree, a dirty one, and one with an untracked
  non-ASCII file and a deleted tracked file. The one exception is the dashboard's `generated` field,
  which is a clock (the second it was produced) and is masked in the comparison. T185 (AC-PF-13) runs
  both engines on the same fixture.
- One consequence of reading once: a command now sees ONE snapshot of the tree. If a file changes
  while `dashboard` is running, 2.18.1 could read two different trees inside one command and 2.18.2
  reads the first one throughout.

## Why the suite missed it

T184 counted the processes of ONE command on a one-repo fixture with no snapshot, so the per-gate
repeats (which only exist once a repo has a snapshot, a recorded test-run and review steps) were never
on the path it measured. T185 (AC-PF-09..15) builds two repos, each with a recorded test-run, a snapshot
and one clean review step per QA tool, and counts the processes of `phase`, `readiness` and
`dashboard` clean and dirty. The count assertions are red against the 2.18.1 engine (10 / 28 / 46 clean
against ceilings of 6 / 9 / 9; `status` launched 3 / 10 / 16 times against one per repo; the scope
boundary case reads no scope at all).

## Honest limits

- The per-command scope covers `phase`, `readiness`, `dashboard` and `converged`. Other read-only
  commands (`check-terminado`, `pr-gate`, `summary`, `top`) still ask git per call; they are not
  measured here and were left alone on purpose, because each would need its own proof that nothing in
  it writes before it reads again.
- What is still proportional: one `git diff --name-only` per distinct pair of commits and one `git ls-tree`
  per distinct commit (2.18.1), and one tree stamp per distinct repo path. A repo that is reached by two
  different path strings is read twice.
- The process counts are exact at `subprocess.run`, measured in-process by wrapping it; they are not a
  count of OS-level processes (on Windows a `git.exe` can spawn helpers that the wrapper does not see).
  The seconds are narrated from one machine: on this repository's clean tree `phase` 0.64 s -> 0.60 s,
  `readiness` 0.98 s -> 0.77 s, `dashboard` 1.20 s -> 0.85 s, single runs including interpreter start
  and the ledger load. The gain grows with the number of gates and repos, not with the size of the tree.
- Inside one scoped command the tree is a single snapshot by design. None of the four commands writes
  while it runs, and a future write that bypasses `_save` would not clear the scope. AC-PF-14 therefore
  claims only that the scope does not survive a command: a read after a write in a LATER command sees
  the new state; it does not test freshness inside one command.
- The scope does not defend against a writer added later to one of the four commands: `_save` clears
  it, but a new write path that does not go through `_save` would not. AC-PF-15 pins which commands open
  the scope; a new writer behind one of them is a review finding.

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
