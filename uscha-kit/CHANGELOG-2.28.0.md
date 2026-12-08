# uscha-kit 2.28.0 -- `static-run`: static evidence is witnessed

`test-run` made the test evidence witnessed (ADR-055). The linter evidence was still read by path: `ingest-gate` took whatever
its globs found, checked no commit, no tree and no run, and `readiness` took the last record per tool whatever the code had
become since. A report produced by hand at the end of a project counted the same as a real run, and a second repo of the same
project could go without a static gate at all. This release closes the class (ADR-073, decided by the owner on 2026-12-07).

## a. `static-run` (ADR-073, AC-SR-01..63, smoke T229)

`qa_ledger.py static-run --repo R [--timeout S] [--json]` runs the analyzers the project DECLARED, inventories the report set
between every command (the ADR-066 born rule), ingests only the reports the run wrote with the parsers `ingest-gate` already
has, and records `SR-n` in `static_runs`. Every `static-gate` step it writes carries `run_id: SR-n`; run, steps and snapshot
land in one save under the ledger lock.

- **What you declare:** `repos[].static_commands`, a list. A string runs through the shell, a list of strings runs as argv.
  Every entry runs, in order, every time (analyzers exit non-zero when they find something, so `&&` would skip the second one).
  `repos[].static_reports: {tool: path}` is the optional override when the project writes a report where the type globs do not
  look. The live config wins over the frozen copy and the origin is recorded. There is no default by type: nothing declared is
  UNMEASURED, exit 2. A malformed value is refused by `init` and by the verb with the key named.
- **Status from the born reports, never from an exit code:** `COMPLETED` (exit 0, at least one report born, findings or not),
  `NO_REPORT` (exit 2), `TIMEOUT` / `FAILED` (exit 1). Each command's exit code is recorded; a command that failed and wrote
  nothing is named in `missing` with its output tail. Findings never move the exit code: they go through the severity gate.
- **Fail closed:** `readiness`, `converged` and `phase` count a linter step only when it is linked to an `SR-n` whose tree holds
  the same source as the tree now (committing exactly the measured tree is not a change; a source edit is). A step from
  `ingest-gate` is shown as `unwitnessed` and never counts as clean; its gated findings still block (amendment C below). Fact-gate records (`gate:*`, `blocker:*`, `rubric:*`) are not
  filtered. The reports the run writes are not source for the tree stamp, so `readiness` right after a run reads it as current.
- `ingest-gate` stays as a manual and diagnostic verb; its records never count as clean. `doctor` names every lint-capable repo with
  no `static_commands` in one `warn` row (exit code unchanged). The README has a Maven (SpotBugs + FindSecBugs) and a Python
  (`ruff` + `mypy`) example. One more subcommand: 78 (the published counts follow).
- `test-run` and `static-run` now read one `_born_reports` function for the born rule; the report globs and parsers of
  `ingest-gate` are one table shared with `static-run`. No behavior of `test-run` or `ingest-gate` changed.

## To upgrade (3 steps)

1. Declare `static_commands` for every lint-capable repo in `uscha.config.json` (see the README example for your stack).
2. Run `qa_ledger.py static-run --repo R` at the final tree.
3. Or, where an analyzer genuinely cannot run, or for an open red recorded by 2.27 or earlier (see the next paragraph), a human records `floor-exception --repo R --tool static` (amendment G: in force, it suspends the static reds everywhere, not only on the floor line; a later code commit invalidates it, so grant it at the final tree).

**A 2.27 ledger keeps its verdicts (CR6-01, row 20, AC-SR-62):** an `ingest-gate` red recorded before 2.28.0 (it carries no per-path results) is superseded by a LATER legacy clean record of the same tool, as 2.27 read it; neither a `static-run` nor a 2.28 clean `ingest-gate` record (it carries per-path data) lifts it, so its only other exit is the human exception. **Fixing the code and running `static-run` does NOT retire such a red** (the analyzer may run fine): a project upgrading with one open has exactly two exits, a later legacy clean record or the human `floor-exception --tool static` (IM6-01).

A project that was finished before 2.28.0 reads not-READY (and `check-terminado` / `pr-ready` refuse) until then: static analysis is part of the completion floor (amendment D).

## Migration cost, in plain words

**Every lint-capable repo that declares no `static_commands` now fails the completion floor** (`static: no analyzer declared (static_commands)`), so a finished-looking project reads not-READY the day it upgrades. **Every project that has a static gate today also loses its static dimension in `readiness`**, and keeps losing it
until it declares `static_commands` and runs one `static-run`. The `ingest-gate` records already in the ledger stay, are shown as
`unwitnessed`, and never count as clean: a repo whose only linter evidence is a manual `ingest-gate` reads `no witnessed static run`
(dimension 0.0, the score drops) and its gated findings keep capping `readiness` and blocking `converged` until a `static-run` replaces them (amendment C: a red blocks, a green never counts). There is no grace
period. After that, every source edit makes the static gate UNMEASURED again until the next `static-run`, as tests already are,
and a Maven analyzer run costs a build (`static-run` does not cache). The suites that asserted an `ingest-gate` record
counts were rewritten (see below).

## Existing tests and criteria this release changed

- **T14 / T16 / T18 / T27** (`smoke-engine.sh`, the python, node, go and gradle fixtures): the check "the repo is no longer UNMEASURED
  after `ingest-gate`" is now two checks: it STAYS UNMEASURED after `ingest-gate` (the record is unwitnessed), and stops being
  UNMEASURED after a `static-run` over a declared stand-in analyzer (`restamp.py`, which rewrites the fixture report in place).
  The parsing assertions of the four `ingest-gate` calls are untouched.
- **AC-RP-09** (T180): the quick tier's "linters' latest run clean" case produces its clean and its dirty ruff report through
  `static_commands` and `static-run`, no longer through `ingest-gate --ruff`; the assertions are the same.
- **AC-LG-02** (T183, amended by ADR-073): the comparison with the 2.17.1 `doctor` output masks the new advisory row of AC-SR-13, as it
  already masks the ADR-065 lines.
- **AC-DOC-04** (T199) needed no change in the test: the kit README links the new REFERENCE section.

## Amendment C and code-review round 1 (2026-12-07)

- **A red blocks, a green never counts (owner decision).** An unwitnessed or stale linter record with gated findings keeps blocking `converged`,
  `phase --require pr-ready` and the BLOCKER/CRITICAL cap, naming the tool and the exit that exists for that red. AC-SR-18.
- A shell entry's exit code (127, 9009...) is any other non-zero exit; `FAILED` only for an argv entry that cannot start (AC-SR-19).
- A repo whose only static-gate records are fact gates reads static UNMEASURED (AC-SR-20).
- Per tool, only the newest current run's record counts as evidence (AC-SR-21; its first reading, "a dropped tool stops gating from an older run", was REVERSED by amendment F below).
- The readiness line now reads `no witnessed static run in:` (was `static gate NEVER ran in:`), in the engine, the suite and `docs/FIRST-USE*.md`.
- `static-run` walks the repo once per inventory instead of one recursive glob per pattern (AC-SR-22 pins the same file set).
- T87 isolates the cap with `static_gate: 0, convergence: 100` (its fixture has only fact-gate records, now static UNMEASURED); AC-SR-08/09 assert
  the red record still blocks.

## Amendment D (2026-12-07, owner decision): static analysis joins the completion floor

**A project can no longer finish without a witnessed static run or a human exception.** At completion (`readiness` READY, the
`check-terminado` seal, `pr-gate` pr-ready) every repo of a lint-capable type needs a COMPLETED `static-run` current at the final tree
with no gated finding open. A repo that declares no `static_commands` fails with a named reason (`static: no analyzer declared
(static_commands) in R`). The only exit is the ADR-070 floor exception for the pseudo-tool `static` (`floor-exception --repo R --tool
static`), human-only, invalidated by a later code commit. `readiness` shows it in the completion-floor line. No per-turn signal was
added. This repo's own completion now requires its `ruff` static-run. AC-SR-23..27.

## Amendment E and the review-round fixes (2026-12-08)

- **E (owner decision): a born report of a TEXT kind (mypy, tsc, clang-tidy) that parses to zero findings counts only when its command
  exited 0.** Their parsers skip every line they do not know, so a shell's "not recognized" line (`mypy src > reports/mypy.txt 2>&1`
  with no mypy installed) or a crash traceback read as a clean report. From a non-zero command it is rejected like an empty one (listed
  in the command's `rejected_zero_findings`; the command is `missing`). With findings, or after exit 0, it counts; JSON, XML and SARIF
  are untouched (a malformed file already makes the parser refuse). AC-SR-33.
- **JD-01:** every run records `declaration_sha256` (commands + `static_reports`, canonical JSON). A run counts for `readiness` and the
  floor only while the digest equals the declaration resolved now: a command swapped in the live config for one run and reverted, or a
  run recorded without the digest, is not current. AC-SR-29.
- **JD-02:** a run is COMPLETE when it is `COMPLETED` and `missing` is empty. The floor passes only on the newest run of the current
  declaration when it is complete; otherwise `static missing`, naming the command. AC-SR-30.
- **CR2-01:** a red record of an older run keeps blocking unless a newer run that is current AND complete exists (refined by amendment F: it
  must also have WRITTEN the tool); an `ingest-gate` red keeps amendment C. A broken analyzer no longer clears a gated finding. AC-SR-31.
- **JD-03:** `init` and the verb refuse a `static_reports` override that the engine counts as source for the repo type, and the footprint
  never exempts a source-relevant path. AC-SR-32.
- A born report that vanishes before its size is read is not born (no abort); dead variables removed (`start_inv`, `shell_seen`, `_raw_static`).

## Amendment F and round 2 of the reviews (2026-12-08)

- **F (owner decision, reverses AC-SR-21 as first written): an open gated red of tool T is lifted only by a newer `static-run` that is current,
  complete and WROTE a report for T this run with zero gated findings.** An analyzer that exits 0 and writes nothing, a report left
  unchanged, and a tool dropped from `static_commands` never lift it; the exit is a run that writes the tool clean, or the human
  `floor-exception --tool static`. One predicate feeds the cap, `converged`, the floor and the `still block` text of `readiness`. A tool counts
  once even when its static-run and its `ingest-gate` record are both red. AC-SR-21, AC-SR-34, AC-SR-35.
- **JD2-03 / JD2-10:** a `static_reports` path with a leading slash or backslash or a drive (`C:q.json`) is refused, as is one path shared by two tools. AC-SR-36.
- **JD2-04:** a refused live declaration (`static_commands: []`, a string) reads the floor as `static invalidated` with the refusal as the reason; `readiness` and `check-terminado` no longer exit with `invalid config`. AC-SR-38.
- **JD2-05:** a mypy report with no finding and no mypy summary line is not evidence at any exit code (the command is `missing`); `--no-error-summary` is refused. AC-SR-37.
  **A masked exit 0 (`| tee`) of `tsc` and `clang-tidy` stays a known residual**: they legitimately print nothing when clean.
- **JD2-07:** the run records `unchanged_sha256`; unchanged reports are footprint while their bytes hold (but not "written" for amendment F). AC-SR-39.
- **JD2-08:** the no-git static pass carries the note the other floor tools add. AC-SR-40. **JD2-09:** the inventory does not follow links.
  **IM2-01:** the static footprint is memoized per command and takes `only=<repo>`. AC-SR-41.
- Changed tests: the stand-in clean mypy report of T229 now carries mypy's summary line; AC-SR-16's empty-report-from-exit-0 case moved to `tsc`.
- `flutter` and `generic` are outside `STATIC_LINT_TYPES` (no floor condition, no `doctor` row): a `static-run` of them is a diagnostic only.

## Round 3 of the reviews: the red is keyed by (repo, tool, report path) (2026-12-08)

Three rounds found one family (a lift keyed by tool and decided by exclusion), so the SHAPE changed, not one more case. ADR-073 carries the transition table (21 rows,
AC-SR-42..63, one RED case each).

- **The ONLY red -> clear transition for a path is a current, complete `static-run` that freshly parsed THAT EXACT path with zero gated findings.** Runs record `report_results`, steps
  record `report_gated`. An unchanged report, a vanished path, a dropped tool, a re-pointed override (the old path keeps its red), a partial, stale or digest-changed run, a rejected report: the red stays.
  A tool with an open red path the run did not rewrite gets no `fixed` credit. A run without `report_results` is not complete. JD3-01, JD3-06.
- **A command whose report was rejected is `missing`** at any exit code and whatever the other commands wrote (IM3-01); a mypy summary claiming N errors with fewer than N parsed is rejected (JD3-02);
  `--show-error-end` and module-level mypy lines parse; the output names the refused file and the reason (IM3-03).
- **Amendment G (owner decision):** a confirmed, in-force human `floor-exception --repo R --tool static` suspends the static reds of that repo for `gated_open`, the readiness text (naming the exception id),
  the cap, `converged` and `pr-ready`; the floor's own `_qf_exc_view` decides "in force". Static condition only. JD3-03, CR4-04, IM3-02.
- The duplicate `static_reports` check normalizes `\` to `/` on every platform (CR4-01: it was red on the ubuntu cells). The "run static-run to clear it" message is gone where a static-run cannot clear the red
  (combined records, dropped tools): it names the exit that exists (CR4-03 message, IM3-04); an `ingest-gate --combined` red still blocks (decided by amendment G: only the human exception suspends it). IM3-07 wording, CR4-06 docstring.

## Round 4 (2026-12-08, wording and two edge fixes)

- A red recorded without per-path results is never lifted by another run (JD4-01, transition row 18, AC-SR-60); its exit is the human exception.
- Every mypy report `static-run` reads needs its summary line (`ingest-gate` shares the parser without that check and never lifts), even one that holds findings: a report cut off by `| head` or a killed mypy is refused and its command is `missing`; a UTF-8 BOM is read through and the summary is matched on stripped lines (JD4-05, AC-SR-50).
- Messages: a red whose run is no longer current says to re-declare the analyzer if it was dropped; a report path absent from disk names the human `floor-exception --tool static` alone; the readiness hint carries `--repo`; a red revived because its lifting run went stale says so (transition row 19, AC-SR-61). AC-SR-53 and AC-SR-54 now assert the row outcome. The deck sentence that under-claimed an unlinked red is reworded in both twins (CR5-07).

## This repository's CI lints its workflows and shell scripts

A new `lint` job in `.github/workflows/smoke.yml` (one ubuntu cell, part of the smoke run, so a red lint refuses the tag). `actionlint` checks every workflow, including each `run:` block through ShellCheck, and fails on any finding; its one finding at the start (SC2129 in `publish.yml`) is fixed. ShellCheck over the tracked `*.sh` is gated by `tools/shellcheck-baseline.json` through `tools/shellcheck-baseline.py check`: the suite skeleton predates the job and carries 300 accepted findings (181 SC2015, 95 SC2329 for functions `pj_unit` calls indirectly), so only a (file, code) count above the baseline fails, and a missing ShellCheck exits 2 (UNMEASURED, never a pass). `_jobs.sh` gains a `# shellcheck shell=bash` directive. Both linters are installed from PyPI at pinned versions. This is the kit's own CI; nothing ships to projects.

## Round 5 of the reviews: legacy reds, absent reports, the release lint (2026-12-08)

- a LEGACY red is superseded by a later legacy clean record (CR6-01, AC-SR-62); a red path absent from disk is cleared by a declared command that rewrites it, and the message says so while listing the other open paths (JD5-02, AC-SR-63); a red recorded without per-path results says its only exit is the human exception (JD5-01, CR6-02); a stale lift is recorded only for a run that was complete and a lift gone stale by a declaration change says to re-declare (JD5-03). `tools/release.py` preflight refuses on a new ShellCheck finding or a missing ShellCheck (I9, AC-RL-08), and `publish.yml`'s fallback path runs the same `lint` steps (IM5-01, IM5-02). Docs only since: the I9 refusal needs ShellCheck ON THE PATH of the release machine (the pip user Scripts directory), see JD6-01 below; the ritual runs the ShellCheck half of the lint, `actionlint` is CI-only.

## Two fixture bugs the ritual's own suite found (2026-12-08)

- **AC-SR-14** (T229 case 14) ran `facts --check` against an empty temp `--out`, which `--check` reads as the committed facts file:
  always "absent", so the criterion could never be green. It now compares against the repo's `SYSTEM-FACTS.json`, the same
  invocation as T0.
- **T78 / T82** wrote the interpreter into their JSON configs' `static_commands` with a raw `printf '%s' "$PY"`. The ritual sets
  `PYTHON` to `sys.executable`, a Windows path whose backslashes are invalid JSON escapes, so `init` failed and three checks went red
  there and nowhere else (a direct run resolves `PY` to `python`). The suite now builds `PY_JSON` once, escaped by `json.dumps`.

## Known limits

- Owner decisions of 2026-12-07 (ADR-073 amendment): (A) the reports a `static-run` wrote are not code for the completion floor, bound to their recorded sha256 (a hand edit is code again), so a run never stales an earlier `test-run` or review pass; (B) a 0-byte born report counts only when its command exited 0, otherwise the command is in `missing` and, with no report left, the run is `NO_REPORT`; (E) the same for a text report with zero findings (above). AC-SR-15, 16 and 17 pin them.
- `ingest-gate` steps show as `unwitnessed` in `readiness` only; the `top` timeline and `summary` still render them by gated count. With no git work tree any COMPLETED run of the current declaration, with no command missing, passes the floor and never goes stale (consistent with the review and test branches of the floor).
- The seal (`check-terminado`) reads static findings through the readiness cap (`BLOCKER/CRITICAL open`) AND, since amendment D, requires
  the completion-floor `static` condition (a COMPLETED `static-run` at the final tree, or a human exception).
- The per-path lift rule of amendment F and the exception of amendment G are engine-only: the TLA+ model reads the static condition as one per-repo boolean (QualityFloor.tla, its configs and models.json are unchanged BY amendments F and G; amendment D is what extended them).
- After a swap-run-revert of the declaration the report bytes on disk are the swapped run's and its step stats credit `fixed` (JD2-12); the floor is still right because the digest governs.
- Deferred refactors (no behavior change): one-pass `_static_view` over the iterations (IM2-03), `land()` / `cmd_ingest_gate` step-writing duplication (IM2-06), `_qf_static` ladder reuse (IM2-08).
- `static_commands` is not checked against what is installed; the run is compared with the declaration only by its digest (JD-01).
- A source edit after a red run does NOT clear it: the stale record keeps blocking `converged`, `phase` and the cap (amendment C)
  until a complete `static-run` at the current tree rewrites each of its red report paths clean (amendment F), or a human static exception is in force (amendment G) (except a red recorded by 2.27 or earlier without per-path results: its only exits are a later legacy clean record or the human exception). T229 pins this (AC-SR-09, AC-SR-18).
- The QualityFloor TLA+ model does not cover the "nothing declared" branch, a partial run (`missing`) or the declaration digest: those
  three are engine-only and measured by AC-SR-25, AC-SR-30 and AC-SR-29.
- A born report that a parser refuses (malformed XML or JSON, for example left by an analyzer killed mid-write after another
  command completed) exits 2 and records nothing, as `ingest-gate` does; a `TIMEOUT` or `FAILED` run is recorded but its born
  reports are not ingested.
- `missing` names a command that wrote no report and either failed or ran in a run that wrote none; the kit does not parse the
  command text to know what each command was supposed to write.
- The steps `static-run` writes join the newest iteration number the repo has (1 on a fresh repo); there is no `--iteration`.
- **Round 3 known limits (no code):** a UTF-8 BOM is read since round 4 (JD4-05); `static-run` re-hashes the report inventory around every command, which costs on a large multi-module tree (IM3-05); a wildcard `static_reports` override goes through `glob`, which follows directory links below Python 3.13, so only the default and literal patterns are link-safe (IM3-09); `error_summary = False` in a mypy config file is not detected, such a report is rejected with a message naming `error_summary` (IM3-10); an `ingest-gate --combined` red has no static-run exit: its only exit is the human exception, which amendment G confirmed; the open-red record's severity counts keep the figures of its opening record when part of its paths were lifted (a single record: see IM4-01 below for the composed case).
- **Round 4 known limits (no code):** JD4-04 and JA-04: `fixed` is credited for below-gate findings of a report the run did not rewrite, and `ingest-gate` credits `fixed` for a red it does not lift. JD4-06, CR5-05 and IM4-06: `_static_open_paths` and its wrappers scan the iterations unmemoized (about seven scans per readiness per repo), and `land()` and the floor pay the exception git read only to discard it. JD4-07: a case alias of an override path (`REPORTS/R1.JSON` vs `reports/r1.json` on Windows) keys differently and never lifts (over-blocking only). JD4-08, IM4-02 and IM4-07: test gaps (the cap and `pr-ready` under an exception are not measured, rows 3, 6 and 8 share one fixture, a same-bytes rewrite is "born" by its mtime and a 2 s mtime file system can read it as unchanged). JD4-09 and IM4-03: the `pr-ready` evidence text and the gate rollup read "no gated findings" while an exception suspends a red (only `readiness` names the exception). CR5-03: a backslash `static_reports` override is accepted on POSIX and then matches no file (run is `NO_REPORT`). CR5-04: the cap and an exception plus a combined red are untested. CR5-06: an exception suspends reds, not UNMEASURED (an `ingest-gate`-only red under an exception leaves the score dimension at 0.0). IM4-01: a composed red takes its severity counts from one record, so the BLOCKER/CRITICAL cap can disagree with `gated_open` when paths of several records are open. JD4-02 policy: a removed module's red has only the whole-repo exception as exit (a per-path exception or a lift on a changed declaration is an owner decision). `severity_gate` and the repo path are not part of the declaration digest.
- **Round 5 known limits (no code):** JD5-04 (and JD3-05): a UTF-16 or ANSI-coloured mypy report (PowerShell 5.1 `>`), and error lines on a non-`.py` file (`pyproject.toml: error:`, `.pyx`), are refused with a reason that does not name the cause (they fail closed). JD5-06 and IM5-10: `_mypy_summary` reads the first summary line only, so one report is one mypy run (a report concatenating two runs checks the first). IM5-05: `tools/shellcheck-baseline.py` has no suite block (it needs ShellCheck, which only the `lint` cell has); it is measured by that cell and by the release preflight (I9). IM5-06: a count BELOW the baseline only prints (no ratchet), so fixed findings leave slack until someone runs `--update`; findings can be swapped within a (file, code) count. IM5-09: the transition rows' tests do not cover every combination the rows state. IM5-12: the linters are pinned by version, not by hash.
- **Round 6 known limits (no code, docs-only pass):** JD6-01: the I9 exit-2 refusal says ShellCheck is "missing" when the cause can be PATH (installed under the pip user Scripts directory but not on PATH); put that directory on PATH or install it. JD6-02 and IM6-09: a 2.28 record whose total exceeds the sum of its per-path counts reads "recorded without per-path results" and does not list the open path (the exit named, the human exception, is still the only one). JD6-03 and IM6-04: a crash of `shellcheck-baseline.py` (exit 1) is reported as a new finding, a baseline exit 2 for an unreadable baseline or a failed `git ls-files` is reported as "missing", and an untracked new `.sh` is invisible at preflight (CI scans it after the tag); I9 runs in preflight on the working tree, not at X, and `actionlint` is CI-only. JD6-04: a hand-edited ledger that interleaves legacy records after 2.28 ones could pop a 2.28 `None` red (the same trust boundary as deleting the red). IM6-01: a legacy open red has only the two exits above and the exception is re-granted after any later code commit; whether a `static-run` that writes the same tool clean should retire it is an owner decision for a later release. IM6-09: T229 case62 relies on each `ingest-gate` call writing more than one step, and case63's `no run can rewrite` assertion can no longer fail (test edits, outside this docs pass).
- **The ritual's environment is not a CI cell:** no cell of the grid sets `PYTHON` to an absolute Windows path, so a fixture that
  splices `$PY` into JSON or another escaping context unescaped is caught by the ritual's own suite, not by CI (how T78 / T82 were
  found above).
- **The release ritual has no static step:** `tools/release.py` runs `test-run` but not `static-run`, so a repo that declares
  `static_commands` (this one declares `ruff`) is not sealed by the ritual alone under this release's floor. For 2.28.0 the
  `static-run` was run by hand after X+1 (SR-1: 810 findings, 0 gated) and committed with the ledger before step 6.
- Installing an analyzer, mutation testing, `--sarif` for every stack and a `pom.xml` inspection stay out (ADR-073, Out of scope).

## Model (ADR-073 amendment D, repo rule 12)

ADR-073 is now `model: required`: the decision changes the ADR-070 floor, so `docs/quality-floor/models/QualityFloor.tla` is extended, not copied.
The floor reads the three review tools UNION the per-repo `static` condition; `StaticHolds` says nothing completes with it missing, stale or red
unless a human-confirmed exception granted on the final code covers it. Five configs join the manifest (three teeth, one vacuity, one reachability
control); AC-SR-28 is the new RED replay of the static exception that dies with a code commit. A green model proves no violation of the model at
its bounds; the replays are the only link to the engine. The recorded `deep` run of `deep-shipped-wide.cfg` predates the module and stays an
advisory until it is run again by hand.

Suite: 523 checks · 0 fail; acceptance 904/906.
