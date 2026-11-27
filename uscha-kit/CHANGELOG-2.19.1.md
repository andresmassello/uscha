# uscha-kit 2.19.1 -- the report trees are walked once per command, and not the third-party ones

A performance release in the engine, with ONE behavior change: reports below third-party trees
(`node_modules`, `vendor`, `.venv`...) are no longer discovered (see "Behavior changes on upgrade").
No new subcommand and no schema change; for a project with no report in such a tree, no verdict and no
printed line changes.

## What changed

- **Maven lists each directory once; gradle uses the same walk.** The JUnit reports of a maven repo
  were found with one recursive glob per pattern (`target/surefire-reports`,
  `target/failsafe-reports`): two full walks of the tree. Both patterns, and gradle's
  `build/test-results/**`, are now found in ONE walk that returns the set the globs returned (minus the
  pruned trees below), spelled the way glob spells it: directories that start with `.` are not entered,
  symlinked directories are, the literal components (`target`, `surefire-reports`) are checked with
  `lexists` as glob does, the file names are matched with `fnmatch` (case-insensitive on Windows, as
  before), a repo path that itself contains glob magic is still handed to glob, and a missing or
  non-directory root gives an empty list.
- **A directory that cannot be listed is not trusted.** If a directory cannot be opened or its read breaks
  part-way (`_Listing.failed`), the walker does not infer `target`/`build` from the names it got: it asks
  `lexists` for the literal components, as glob does. On Windows the same fallback applies to a
  listing that holds any non-ASCII name, because NTFS case folding may differ from `str.lower()`.
  AC-PF-23 injects both failures (32 cases); the first walker of this release diverged from glob in 5 of
  84 such cases and was fixed before release.
- **Reports below third-party trees are no longer discovered (owner-approved).** The walks do not enter the
  trees `_REPORT_SKIP` names: `.git`, `node_modules`, `vendor`, `.venv`, `venv`, `__pycache__`,
  `.gradle`, `.mvn`, `.tox`. `target` and `build` are still walked: reports live there. Changed to match:
  the maven and gradle JUnit walk, `maven_test_count` and `gradle_test_count`, and the coverage readings
  of maven, gradle and the lcov readers (flutter, node). Left as they were on purpose: ant (it already
  skipped these trees), the fixed `reports/` paths, the static-analysis report globs and a repo path
  that contains glob magic. Measured as directories a recursive star enters: a local workspace of several
  node projects 56,292 -> 28,583 (-49%); this repository 488 -> 484 (-0.8%). Test counts and coverage
  still walk the whole tree once per call (they filter after glob), so the saving is in the JUnit walk.
- **`phase`, `readiness`, `dashboard` and `converged` keep their report walks for the length of the
  command.** They reuse the per-command scope introduced in 2.18.2: while it is open, the JUnit report
  list, the report inventory (every report hashed and stat-ed), the review footprint
  (`_review_exclusions`) and the coverage reading (`coverage()`; maven and gradle walk the tree for it) are
  computed once per repo and handed out as copies. Before, each gate and each review comparison asked
  again. Counted at `os.scandir` on the fixture of T189 (a 30-package dependency tree inside `app/`), a
  maven repo with a recorded test-run, a snapshot and one review step per QA tool:
  maven (275 directories under `app/`): `phase` 2759 -> 830 listings, `readiness --json` 4412 -> 832,
  `dashboard --json` 6068 -> 834, `converged` 2759 -> 830 (about 10 / 16 / 22 / 10 tree walks -> 3);
  gradle: 1950 / 3336 / 4452 / 1950 -> 834 / 836 / 838 / 834. The three walks that remain are the JUnit
  walk and the two coverage globs.
- **`test-run` never uses the memo.** It observes the report set before and after the command it runs,
  and a report counts as born of the run by its own bytes, file id or mtime (ADR-066). Those two reads call
  `_witness_inventory(..., fresh=True)`, which reads the disk and keeps nothing even if a scope were open
  (it is not: `test-run` never opens one). `_save` still empties the scope, and the memo lives only inside
  the four read-only commands.

## Behavior changes on upgrade (read before upgrading)

- **A report inside a pruned tree is no longer discovered.** If a project really keeps its JUnit or
  coverage reports under `node_modules`, `vendor`, `.venv`, `venv`, `__pycache__`, `.gradle`, `.mvn`,
  `.tox` or `.git`, they stop counting after the upgrade: tests read as none and coverage as unmeasured.
  The engine has no option to name another path for these walks; move the reports out of those trees
  (the test command can write them to `target/surefire-reports`, `build/test-results` or, for
  python, `reports/`). Nothing else about discovery changes.
- **Review footprint.** A report inside a pruned tree is also no longer part of the review footprint
  (`_review_exclusions` is built from the same inventory). If `test-run` rewrites one that is not
  gitignored, it can read as review drift.
- **Mixed verdicts are possible.** The static-analysis report globs (ruff, eslint, sarif, clippy...) stay
  unpruned, so a project can have its test reports ignored and its lint reports read from the same tree.
- Otherwise none. The stdout, stderr and exit code of `phase`, `readiness --json`, `dashboard --json` and
  `converged` are byte-identical to 2.19.0 on a maven and a gradle project with no report inside a pruned
  tree, clean and dirty (T189, AC-PF-27; the dashboard `generated` second is a clock and is masked). The JUnit selection is compared
  with the 2.19.0 globs themselves, minus the pruned trees, over a tree built to be awkward (AC-PF-23),
  and AC-PF-29 shows the one difference against the 2.19.0 engine.
- One consequence of reading once, already true of the git reads since 2.18.2: inside one of the four
  commands the report set is a single snapshot. A report rewritten while `dashboard` is running is seen as
  it was at the first read.

## Why the suite missed it

No test counted directory listings. The 2.18.x perf work counted `git` processes (T184, T185) and compile
events (T186), and the report inventory was only bounded by number of calls (AC-PF-05, AC-PF-08: a
ceiling of 4 per read), never by what a call costs on a tree with big untracked directories. T189
(AC-PF-23..29) counts `os.scandir` calls, which glob and `os.walk` both go through, so the number does not
depend on the machine. AC-PF-24, 25, 26 and 28 are red against the 2.19.0 engine (and AC-PF-28 and 29 against the unpruned walker) (maven listed
377 times against a ceiling of 195 on the T189 tree; `phase` listed 2759 times against 885; the inventory
was computed again on every call inside a scope); AC-PF-27 is a guard that is green on 2.19.0 by construction.

## Honest limits

- The seconds in the field report (`_review_exclusions` about 3 s and `_junit_files_for` about 1.6 s per call
  on a large maven/gradle project) are the owner's measurement, not reproduced here: the gates measure
  listings, and a listing costs what the file system makes it cost.
- A command still walks the tree three times on maven and gradle (one JUnit walk, two coverage globs). The
  coverage globs were not touched: their result is a list in `os.scandir` order that reaches printed output,
  so merging them needs its own proof of order. The single-walk helper does not cover them.
- Every other command asks per call, as before: `check-terminado`, `pr-gate`, `summary`, `top`,
  `readiness --record`, `snapshot`, and `test-run`, which reads the inventory twice by design (before and
  after the run).
- The pruning is by directory NAME, at any depth, as ant already did. A real maven or gradle module
  called `vendor` or `venv` now reads tests=0 and coverage unmeasured, SILENTLY: the engine prints no
  warning. A repo ROOT that itself sits under such a name (`.../node_modules/proj`) is not affected: only
  directories below the root are tested.
- The Windows non-ASCII fallback exists for NTFS case folding; no name that tells folding from `str.lower()`
  was created, so that branch is exercised only with sibling names such as `t` + a-umlaut and a dotless
  i (equal to glob, not proven to distinguish the two). UNMEASURED beyond that.
- Symlink cycles are not covered by a check; a plain symlinked directory is (where the host lets the test
  create one). A case-insensitive file system is reasoned about, not measured, on this Windows machine
  beyond the `Target`/`Build` cases in the tree of T189; the macOS and Linux cells measure the rest.
- `os.scandir` counts are exact for the walks they cover; they say nothing about the `git` processes, the
  hashing of the reports or the per-file `stat`, which were not changed.

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
