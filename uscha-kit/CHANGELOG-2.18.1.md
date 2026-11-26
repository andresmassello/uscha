# uscha-kit 2.18.1 -- `phase` and the review gates stop spawning one `git` process per file

A performance fix in the engine, found in the field. No new subcommand, no schema change, no change to
any verdict or to any line the engine prints.

## What changed

- **Blob resolution is one `git ls-tree` per commit, cached for the life of the process.** To decide
  whether the source a review saw is the source now, the engine compares the blob of every changed path
  at two commits. `_stamp_blob` asked git for each one with its own `git rev-parse <commit>:<path>`
  process and kept nothing, so one `phase` launched (reviews x paths changed between consecutive reviews
  x 2) of them. On a field project (Java/Maven, ~6.5k tracked files, 783 commits, 366 steps / 230
  reviews) a single `phase --require pr-ready` launched 151,767 `git rev-parse` processes for 70,233
  distinct (commit, path) keys over 56 distinct commits, at ~24 ms each on Windows: about an hour on an
  idle machine, two hours on a loaded one. The engine now reads each commit once with
  `git ls-tree -r -z --full-tree <commit>` and answers every path from that listing; a path the listing
  does not name is `deleted`, exactly what a failed `rev-parse` answered. On that project the same
  command takes 42 s. `_src_moved` (the test-run freshness check) goes through the same cache.
- **The review footprint is walked once per read.** `_review_exclusions` (the ledger, the
  `ISSUES-DEFERRED.md` files and the report set a run ingests) was recomputed for every pair of reviews,
  81 times in that one `phase` call. The witness a read builds now computes it once and hands it to
  every pair. It is scoped to that read, not to the process: a command that writes reports or the ledger
  and then reads again builds a new witness and walks again.
- **The per-pair constants are paid once.** Each pair of reviews also resolved the git toplevel
  (`git rev-parse --show-toplevel`) and diffed its two commits (`git diff --name-only`). The witness
  now hands the toplevel it already computed to every pair, and `_diff_names` keeps the answer for a pair
  of commits for the life of the process, so the run comparison and the review comparison of the same
  pair share one launch. Only a successful answer between two full commit ids is cached (a commit never
  changes; a ref can move, a failure is retried); no working-tree diff or status is ever cached this
  way. The report inventory is computed with the footprint: twice per `phase` call on the fixture, against 8 in 2.18.0. Measured on this repository's
  own history (the same harness as the field profile, first-parent pairs): 10 pairs 246 -> 20 git
  processes (6.5 s -> 1.0 s), 40 pairs 696 -> 75 (19.8 s -> 3.9 s); the processes are exact, the seconds
  are one Windows machine.
- **The listing is a fast path, never the only path.** If `git ls-tree` fails for a commit the engine
  asks per path with `rev-parse`, as 2.18.0 did (fail closed, identical answers).

## Behavior changes on upgrade (read before upgrading)

- None. The output of `phase`, `readiness`, `converged` and every gate is byte-identical to 2.18.0, on a
  clean tree and on a dirty one. T184 (AC-PF-02) runs both engines on the same fixture, with a
  non-ASCII path, a path with a space, a deleted file and a renamed file, and compares stdout, stderr
  and exit code. The only visible difference is the time.

## Why the suite missed it

Every fixture in the suite had a handful of reviews over a handful of files, where one process per path
costs nothing, and nothing counted the processes. T184 (AC-PF-01..08) builds N reviews over M changed
files and counts the `git` processes the engine launches: the blob listings are bounded by the number of
commits, not by N x M. The count assertions are red against the 2.18.0 engine (168 blob launches on the
fixture against a ceiling of 8; the footprint and the report inventory computed 8 times each against a
ceiling of 4; the toplevel resolved 8 times against 3; a pair of commits diffed 3 times for 3 asks
against 1).

## Honest limits

- The comparison itself is still O(reviews x paths) in Python: 151k dictionary lookups on the field
  project, part of the 42 s (not measured on its own). Comparing per path across all pairs, or reusing a pair whose two
  review commits are already seen, would remove them; it is not done here.
- The cache holds one listing per commit in memory for the process (the whole tree of the commit, 6.5k
  entries on the field project) and never expires, which is safe because a commit does not change. A
  one-shot CLI command ends with it.
- Measured on one Windows machine and one project (the 42 s and the ~1 h figures; the 2 h figure was
  taken with a CPU-starved test JVM running beside it). The process counts are exact; the seconds depend
  on how expensive a process spawn is on the host. This repository's own history is a second data point
  (the 10- and 40-pair figures above); the suite time is recorded in the ritual.
- A path that is a directory at a commit is answered `deleted` by the listing where `rev-parse`
  would have answered the tree object: a directory compared against a missing path now reads
  unchanged, and a file replaced by a directory of the same name still reads changed. The paths
  the engine compares come from `git diff --name-only` and `git status`, which name files, so this
  needs a directory where a file name was expected; AC-PF-03 does not exercise it.
- Only a full commit sha is listed and cached; any other stamp value (a ref, a value led by a
  dash) goes per path, as in 2.18.0.
- Still one `git diff --name-only` per DISTINCT pair of commits and one `git ls-tree` per distinct
  commit, and one `status` per read; those are O(reviews), not O(reviews x paths).

## A red that was not this change

A mid-development run of the suite reported AC-RT-03 and AC-RT-04 red (the Python 3.8 round trip read a
mean of 0.498 against 0.815). Run alone, `bench-roundtrip` under Python 3.8 gives 0.815 on both the
2.18.0 and this engine, the command never reaches `_stamp_blob`, `_Witness` or `_diff_names`, and the
final full run of this change is green on both. The reading is load: oracle children that fail to
start or time out (`_judged_env` documents it) collapse the behaviour count. It is a hypothesis; what
else ran on the machine during that partial run is not known.

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
