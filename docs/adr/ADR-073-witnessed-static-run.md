---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/REFERENCE.md
  - README.md
model: required
model_manifest: docs/quality-floor/models/models.json
---
# ADR-073: Static evidence is WITNESSED -- `static-run` runs the project's declared analyzers and the gate honors only the reports that run wrote

## Status: Accepted -- decided by the owner on 2026-12-07 (an `adr-refine` interview, eight questions); implemented in 2.28.2.

The criteria `AC-SR-01..63` are in `ACCEPTANCE.md`, measured by T229 (sidecar `.static-run-cases.json`). Each states what the
block runs; the list under Verification below is the decision's own wording.

## Context

ADR-055 made test evidence witnessed: `test-run` runs the declared test command and honors only the JUnit and coverage
reports that run wrote. Its Out of scope named the rest of the class as "same class, next". Static-analysis evidence is
still in that class, and nothing witnesses it:

- `ingest-gate` reads whatever its globs find (`**/target/{checkstyle-result,pmd,spotbugsXml}.xml`, `reports/ruff.json`,
  ...). It checks no commit, no tree, no run and no hash; the `static-gate` step it writes carries none of them.
- `readiness` takes the last `static-gate` step per tool ("last wins") and never weighs its age against later code.
- Nothing in the kit produces the reports. The parsers exist (SpotBugs + FindSecBugs, PMD, Checkstyle, ruff, mypy,
  ESLint, tsc, golangci, clippy, clang-tidy, detekt, swiftlint, SARIF for dotnet), but the operator has to wire the
  analyzer into the build and run it by hand.

Field evidence (a legacy-to-Java migration, December 2026): the operator added the SpotBugs plugin to the parent POM by
hand, ran `mvn compile spotbugs:spotbugs` by hand, and ingested the XML with `ingest-gate` in the last steps of the
project. A report from any earlier build would have been read the same way. A second Maven repo of the same project
never got a static gate, and the C++ repo (about 95k lines) was never measured statically at all.

Options considered:

- **A) A new verb `static-run --repo R`** that runs a declared list of analyzer commands, inventories the report set
  before and after, and ingests only the reports that run wrote.
- **B) Extend `test-run`** to run the analyzers in the same call. Rejected: two things that fail independently would
  share one status, and `test-run`'s exit codes are built around JUnit (`NO_REPORT`).
- **C) Keep `ingest-gate` without an executor and add a freshness check** (report mtime against the commit). Rejected:
  a clock does not prove the bytes came from this tree; ADR-041 and ADR-066 already ruled the clock out.

## Decisions

1. **A new verb `static-run --repo R [--timeout S] [--json]`** (option A). It reuses the `ingest-gate` parsers and the
   ADR-066 born rule; it adds no parser.
2. **What is declared: `repos[].static_commands`**, a list. Each entry is a string (run through the shell: `cmd.exe` on
   Windows, `sh` elsewhere) or an argv list (no shell), exactly as `test_command`. A list, not one string, because
   analyzers exit non-zero when they find something: chaining with `&&` skips the second analyzer and `;` does not
   work in `cmd.exe`. Every entry runs, in order, every time. Resolution follows `_resolve_test_command`: the live
   `uscha.config.json` beside the ledger (only if it lists the repo), then the frozen copy; the origin is recorded.
3. **No default by type.** The kit never falls back to a command the project did not write. Nothing declared prints
   UNMEASURED and exits 2.
4. **The witnessed report set** is the type globs `ingest-gate` already uses, overridable per tool with an optional
   `repos[].static_reports: {tool: path}` when the project writes elsewhere. A report is born under the ADR-066 rule
   (absent before, or its bytes, file id or `mtime_ns` changed).
5. **The status comes from the born reports, never from an exit code.**

   | Situation | Status | Exit |
   |---|---|---|
   | at least one report born, with or without findings | `COMPLETED` | 0 |
   | every command ran, no report born | `NO_REPORT` | 2 |
   | nothing declared | UNMEASURED | 2 |
   | any command timed out or failed to start (an argv entry the OS cannot launch; a shell exit 127 is any other non-zero exit) | `TIMEOUT` / `FAILED` | 1 |

   Each command's exit code is recorded. A command whose report was not born is named in `missing` with its
   `output_tail`; the reports that were born are still ingested. Findings never move the exit code: they go through the
   severity gate as today (`gate-check`, `readiness`). `static-run` produces evidence; it does not judge it (ADR-043: a
   fact blocks, an opinion does not; "could not measure" and "measured and it is bad" stay separate). No default
   timeout, as `test-run`.
6. **The record.** `static_runs` gets `SR-n` with repo, started_at, ended_at, `wall_ms`, the commands with their origin
   and per-command exit codes, shell, platform, commit, dirty, tree, the born reports (sha256), `missing`, and the
   status. Every `static-gate` step the run writes carries `run_id: SR-n`. Run, steps and snapshot land in one call
   under the ledger lock (ADR-065).
7. **Fail closed.** `readiness` counts as evidence a `static-gate` step only if it is linked to an `SR-n` made at the
   current tree (`_tree_stamp`: commit plus dirty source blobs), the same "current" as ADR-055. A step written by
   `ingest-gate` (no `SR` link) is shown as `unwitnessed` and never counts as clean; static reads UNMEASURED until the first
   `static-run`. A red (gated) record that is not evidence still blocks (amendments C and F), and the seal and `pr-ready`
   additionally require the completion-floor `static` condition (amendment D). A code change after the run makes it stale:
   static reads UNMEASURED again. No grace period.
8. **The run must not stale itself.** The reports `static-run` writes (`target/`, `reports/`) must not change the tree
   stamp it records; `readiness` right after a run reads it as current.
9. **`ingest-gate` stays**, as a manual and diagnostic verb. Its records never count as clean (Amendment C: a red one still blocks).
10. **`doctor` advisory** (ADR-045 style): a repo of a lint-capable type with no `static_commands` is named in one
    `warn` row. It reads only the config, never a build file, and the exit code does not move.
11. **The README documents `static-run`** with one copyable example per stack: Maven (SpotBugs + FindSecBugs plugin,
    XML output) and Python (`ruff` JSON + `mypy` text). Generic names only (repo rule 4).

## Reasons

- The field showed the hole in use: a report produced by hand at the end counted the same as a real run.
- It closes the class ADR-055 left open, with the same mechanism (declared command, born rule, current tree), so there
  is one definition of witnessed evidence in the engine, not two.
- A list of commands is the only shape that runs every analyzer when analyzers signal findings through their exit code.
- Deriving the status from born reports keeps "the analyzer did not run" apart from "the analyzer found something".

## Consequences

+ A static gate means an analyzer ran on the code being merged, and the ledger can prove it.
+ The operator runs one declared command instead of "plugin by hand + ingest at the end".
+ Every repo of a lint-capable type is named by `doctor` until it declares its analyzers.
- Every project with a static gate today **loses its static dimension** in `readiness` until it declares
  `static_commands` and runs one `static-run`. The same migration price ADR-055 paid for JUnit; no grace period.
- Every code change makes static UNMEASURED until the next `static-run`, as tests already are.
- A Maven analyzer run costs a build; `static-run` does not cache.

## Out of scope

- Installing an analyzer: never (ADR-052, the kit reports, it does not install).
- Witnessing `pit-check`: PIT ingest already exists (`pit-check`, `mutations.xml`, `log-gate --kind pit-check`); running PIT as a witnessed command is the same class, next, its own ADR.
- `--sarif` for every stack (today dotnet only): its own ADR.
- Inspecting `pom.xml` or other build files for missing plugins: no; the config advisory carries the signal.
- `security-scan`, `smoke-ingest`, `log-gate`: they keep their own paths.
- Running static from inside `test-run`: rejected above (option B).

## Implementation Plan

- Affected paths: `_qa_ledger_impl.py` (verb, `_resolve_static_commands`, record, `readiness` and seal filter,
  `doctor` row, config schema), `uscha-kit/REFERENCE.md`, `README.md` (both twins if the README has one), a new suite
  block, `ACCEPTANCE.md` (promotion of AC-SR), `docs/adr/INDEX.md` (status on acceptance), the changelog.
- Patterns: `test-run` (E:4787) for the run, `_witness_inventory` + the ADR-066 born rule for the report set,
  `_run_declared` for the process tree and timeout, the `ingest-gate` parsers for the findings, the ADR-045 advisory
  row for `doctor`.
- Tests: RED first, one case per AC below, in a new block with its own sidecar; fixture analyzers are stand-in scripts
  that write a known report (no SpotBugs or ruff needed to run the suite).

## Verification

Promoted into `ACCEPTANCE.md` (see Status); the criteria as decided:

- [ ] AC-SR-01 - with no `static_commands`, `static-run` prints UNMEASURED, exits 2 and records nothing that gates.
- [ ] AC-SR-02 - every command runs in order even when an earlier one exits non-zero; each command's exit code is recorded.
- [ ] AC-SR-03 - a report present before the run and untouched by it is not born and not ingested (a pre-written
  `spotbugsXml.xml` with commands that write nothing: `NO_REPORT`, exit 2).
- [ ] AC-SR-04 - a born report yields a `static-gate` step carrying `run_id: SR-n`; the run record holds commit, tree,
  commands with origin and exit codes, `wall_ms`, and each born report with its sha256.
- [ ] AC-SR-05 - findings in a born report give `COMPLETED` and exit 0.
- [ ] AC-SR-06 - a command that times out or cannot start gives exit 1, `TIMEOUT` or `FAILED`, with its `output_tail`.
- [ ] AC-SR-07 - a command that fails and leaves its report unborn is named in `missing`; the reports the other commands
  wrote are ingested.
- [ ] AC-SR-08 - `static-gate` steps written by `ingest-gate` (no `SR` link) are shown as `unwitnessed`, and static reads
  UNMEASURED in `readiness` and the seal.
- [ ] AC-SR-09 - after a `static-run` and a later source edit, static reads UNMEASURED (stale).
- [ ] AC-SR-10 - the reports `static-run` writes do not change the tree stamp it records: `readiness` run right after
  reads the run as current. (Since ADR-083: the reports it writes AND reads; an untracked report no parser read is code.)
- [ ] AC-SR-11 - `static_reports` with a non-default path is witnessed at that path; without it the type globs apply.
- [ ] AC-SR-12 - a string entry runs through the shell and an argv entry without one; commands resolve from the live
  config, then the frozen copy, and the origin is recorded.
- [ ] AC-SR-13 - `doctor` names a lint-capable repo with no `static_commands` in one `warn` row; the exit code does not move.
- [ ] AC-SR-14 - the README documents `static-run` with the Maven (SpotBugs + FindSecBugs) and Python (`ruff` + `mypy`)
  examples; the facts gate passes.
- AC-SR-15..63 are listed in `ACCEPTANCE.md` only (amendments A-G and the review fixes below): each has its own criterion there and its
  own case in T229.

## Amendment (2026-12-07)

Two owner decisions made after the first implementation, both measured on this box:

- **A. The reports `static-run` wrote are not code for the ADR-070 completion floor**, like the reports `test-run` wrote. The born reports whose sha256 is recorded in `SR-n` are footprint; a run must not invalidate an earlier witnessed test-run or a review pass by rewriting tracked report files. The exemption is bound to the recorded bytes: a later hand edit of that file is code. `reports/` is evidence and is never git-ignored. (AC-SR-15, AC-SR-17.)
- **B. A born report of 0 bytes counts only if the command that wrote it exited 0.** One that did not goes to `missing` with that command's exit code and `output_tail`; with no report left the run is `NO_REPORT` (exit 2). The report set is inventoried before and after every command, so `missing` is per command. This closes the false clean of `"mypy src > reports/mypy.txt"` when the tool never starts. (AC-SR-16.)

- **C. A red blocks, a green never counts (owner decision, 2026-12-07; amends decision 7).** An unwitnessed or stale linter record WITH
  findings at or above the severity gate still blocks convergence, `phase --require pr-ready` and the readiness BLOCKER/CRITICAL cap
  exactly as before ADR-073, with a reason naming the tool and the exit that exists for that red; a `static-run` at the current tree lifts
  the red of each report path it rewrote clean (amendment F). An unwitnessed or stale record with zero gated findings never counts as clean (static stays UNMEASURED). Without it a team
  could merge over known HIGH findings by never running `static-run`. (AC-SR-18.)
- Code-review round 1 refinements: per tool only the newest current run's record counts as evidence (a tool dropped from `static_commands`
  stops gating from an older run, AC-SR-21 -- REVERSED by amendment F: it keeps blocking); `FAILED` is only an argv start failure `_run_declared` detects, a shell exit is any other exit
  (AC-SR-19); a repo with only fact-gate records reads static UNMEASURED (AC-SR-20); the inventory walks the tree once (AC-SR-22).

## Amendment D (2026-12-07, owner decision)

"The controls must run before the project finishes, without depending on the owner's will": **static analysis is a condition of the ADR-070
completion floor**, the one that gates `readiness` READY, `check-terminado` and `pr-gate` pr-ready.

1. Every repo of a lint-capable type needs, at completion, a COMPLETED `static-run` current at the final tree (the floor's own code-change
   test, on the `floor_tree` each run now records) with no gated finding open; under amendment C an unwitnessed or stale red still blocks.
2. A repo that declares no `static_commands` fails the floor with a named reason (`static: no analyzer declared (static_commands) in R`).
3. The only exit is the existing ADR-070 floor exception, per repo, for the pseudo-tool `static` (`floor-exception --repo R --tool static`),
   human-only, invalidated by a later code commit like every exception. No second mechanism.
4. No per-turn method-guard signal: the control is at completion only.
5. `readiness` shows `static pass | missing | invalidated | red | exception FE-n` in the completion-floor line; the cap-49 label names the reason.

A project can no longer finish without a witnessed static run or a human exception. This repo's own completion requires its `ruff` run.
(AC-SR-23..28.) Model (repo rule 12, owner decision 2026-12-08): this ADR is `model: required`. The decision changes the floor of ADR-070, so its model is extended rather than copied: `docs/quality-floor/models/QualityFloor.tla` now reads the floor over the three review tools UNION the per-repo `static` condition (a witnessed run current at the final code with no gated finding open, or a human-confirmed exception granted on the final code and invalidated by a later code commit), with the property `StaticHolds`, three teeth (a stale run counts, a red run counts, a static exception survives a commit), one vacuity (the condition removed from the floor) and one reachability control. The replays are AC-SR-23, AC-SR-27 and AC-SR-28 of T229. A green model proves no violation OF THE MODEL at its bounds; those replays are the only link to the engine.

## Amendment E (2026-12-08, owner decision)

**A born report of a TEXT kind that parses to zero findings counts only when the command that wrote it exited 0.** The text kinds are `mypy`, `tsc` and
`clang-tidy` (`_STATIC_TEXT_KINDS`): their parsers skip every line they do not recognize, so the shell's "not recognized" line of a tool that never started
(`mypy src > reports/mypy.txt 2>&1`) or a crash traceback is a non-empty report with zero findings, which amendment B (0 bytes only) did not catch.
From a non-zero command such a report is rejected like an empty one: it is listed in that command's `rejected_zero_findings`, the command becomes `missing`
and, with no report left, the run is `NO_REPORT`. A failing tool that DID report findings counts; so does a clean tool that exited 0. JSON, XML and SARIF
reports are untouched: a malformed file already makes the parser refuse. (AC-SR-33.)

## Fixes of the 2.28.0 review rounds (2026-12-08)

Recorded here so the text and the engine agree; none changes a decision above.

- **JD-01.** Every run stores `declaration_sha256` (the resolved `static_commands` + `static_reports`, canonical JSON). `_static_current` and the floor count
  a run only while the digest equals the one resolved now; a run without the field is not current (fail closed). The static twin of `_Witness.declared()`. (AC-SR-29.)
- **JD-02.** A run is COMPLETE when it is `COMPLETED` and `missing` is empty. The floor passes only on the newest run of the current declaration when it is
  complete; otherwise the state is `missing` and the reason names the command. (AC-SR-30.)
- **CR2-01.** A red linter record linked to an older run keeps gating/blocking unless a NEWER run that is current AND complete exists, so a broken analyzer never
  clears a finding. Refined by amendment F: that newer run must also have WRITTEN the tool. An unlinked (`ingest-gate`) red is unchanged (amendment C). (AC-SR-31.)
- **JD-03.** `static_reports` may not name a path the engine counts as source for the repo type (`_src_relevant`; a glob is judged by its literal extension), and
  `_static_footprint` never exempts a source-relevant path. "Tracked by git" is not the test: `reports/ruff.json` is tracked here. (AC-SR-32.)

What the TLA+ model of amendment D does NOT cover: the "no declaration" branch (amendment D point 2), a partial run (`missing`, JD-02) and the declaration digest
(JD-01). Those three are engine-only and measured by AC-SR-25, AC-SR-30 and AC-SR-29; the model says nothing about them. The per-tool supersede rule of
amendment F (which static-run lifts which red) is likewise engine-only and not modeled: the model reads the static condition as one per-repo boolean.

## Amendment F (2026-12-08, owner decision; REVERSES AC-SR-21 as first written)

**One per-tool rule: an open gated red recorded for tool T by a static-run is lifted ONLY by a newer static-run that is current (its declaration digest equals the
declaration resolved now and its tree is current), complete (empty `missing`) and that WROTE a report for that same tool T this run (born or rewritten, freshly
parsed) with zero gated findings.** "Not written" -- an analyzer that exits 0 and writes nothing (`--exit-zero`, `|| true`, a wrong output path, a pipe that masks
the exit), a report left unchanged (Gradle UP-TO-DATE, a module whose report was not rewritten), or a tool absent from the newer run -- is never "clean". A tool
dropped from `static_commands` therefore keeps its open red blocking; the exits besides a run that writes it clean are the human
`floor-exception --repo R --tool static` (amendment D for the floor line, amendment G for every consumer). This closes JD2-01, JD2-02, JD2-06 and CR3-01/CR3-03 with one predicate (`_static_last_and_open`) read by the
gate, the blocking set and the readiness text, so "still block" and `gated_open` cannot disagree. A tool counts once: a static-run record and an `ingest-gate`
record of the same tool are one red (CR3-02). Amendment C's first criterion is unchanged (an `ingest-gate` red blocks until a run writes that tool). (AC-SR-21, AC-SR-34, AC-SR-35.)

### Transition table (round 3 of the 2.28.0 reviews)

Three review rounds found one family of defects: the lift was keyed by TOOL and decided by exclusion, so every state nobody enumerated defaulted to clean.
Amendment F is therefore restated by SHAPE. **An open red is keyed by (repo, tool, report path).** Every run records `report_results` (path, kind, sha256,
reported, gated) for each report it freshly parsed and each step records `report_gated` (path -> gated findings of that tool in it). The ONLY transition
red -> clear for a path is a static-run that is current (its declaration digest equals the declaration resolved now and its tree is current), complete (empty
`missing`, and it carries `report_results`: a record without them fails closed) and that freshly parsed THAT EXACT path with zero gated findings. Everything else
keeps the red. A tool with an open red path the run did not rewrite gets no clean step credit and no `fixed` credit for that path. One predicate
(`_static_last_and_open`) feeds blocking, the readiness text, `gated_open`, the cap, convergence and the floor.

| # | State of the path's red after the run | Outcome | AC |
|---|---|---|---|
| 1 | the path rewritten clean | LIFTS | AC-SR-42 |
| 2 | the path rewritten, still red | STAYS | AC-SR-43 |
| 3 | the path left unchanged (another tool written) | STAYS | AC-SR-44 |
| 4 | the path vanished (a sibling path rewritten clean is lifted) | STAYS for the vanished path | AC-SR-45 |
| 5 | two reports of one tool, only one rewritten (multi-module, JD3-01); no `fixed` credit for the other | STAYS for the unchanged one; LIFTS when both were rewritten | AC-SR-46 |
| 6 | the tool dropped from `static_commands` | STAYS | AC-SR-47 |
| 7 | the `static_reports` override re-pointed to a new clean path | STAYS for the old path until a current run rewrites it clean (since ADR-083 the leftover report of the new path costs one more run) | AC-SR-48 |
| 8 | the analyzer exits 0 and writes nothing | STAYS | AC-SR-49 |
| 9 | the report is rejected (empty or zero findings from a failed command, a mypy report without its summary line even when it holds findings -- a truncated one -- or a summary claiming N > parsed errors; a BOM-prefixed clean report is accepted) | STAYS; the command is `missing` at any exit code and whatever else the run wrote (IM3-01, JD3-02) | AC-SR-50, AC-SR-51 |
| 10 | the run is partial (a declared command `missing`) | STAYS | AC-SR-52 |
| 11 | the run is stale (code changed after it, no newer run) | STAYS (the red counts, worded as made at another tree) | AC-SR-53 |
| 12 | the declaration digest changed | STAYS | AC-SR-54 |
| 13 | an `ingest-gate` red of the tool, then a static-run that writes that path clean | LIFTS | AC-SR-55 |
| 14 | an `ingest-gate` red of the tool, then a static-run that writes another path | STAYS | AC-SR-56 |
| 15 | an `ingest-gate --combined` red (`python-qa-gate`, ...) (no static-run names it: its only exit is the human exception, which amendment G suspends everywhere) | STAYS | AC-SR-57 |
| 16 | a confirmed, in-force human static exception (amendment G) | SUSPENDED for every consumer | AC-SR-58 |
| 17 | that exception invalidated by a code commit | STAYS | AC-SR-59 |
| 18 | a red recorded WITHOUT per-path results (older than this rule), another run wrote a sibling clean and its report vanished (JD4-01) | STAYS: no run lifts it, its exit is the human exception | AC-SR-60 |
| 19 | a red lifted by a clean run, then that run goes stale (code or declaration changed) (JD4-03) | the red COUNTS again until a current run; the reason says the lifting run is no longer current and the red may already be fixed | AC-SR-61 |
| 20 | a LEGACY red (no per-path data: no `report_gated` dict), then a LATER legacy clean record of the same tool (no run id, gated 0) (CR6-01, migration) | LIFTS, as 2.27 read it (newest wins); a 2.28 record carries per-path data, so a 2.28 clean `ingest-gate` after a legacy red STAYS, and a `static-run` never lifts a legacy red | AC-SR-62 |
| 21 | a red path whose report is ABSENT from disk (a clean build removed it), a declared command writes it clean again (JD5-02) | LIFTS; while it is absent the message says "the report is absent", that static-run clears it only if a declared command writes it again, and still lists every other open path | AC-SR-63 |

Other round-3 fixes: **JD3-02** `_mypy_summary` returns the error count the summary claims and a report whose parse finds fewer errors is rejected at any exit code;
`_MYPY_LINE` reads the `--show-error-end` form and module-level lines. **IM3-03** the output and the `missing` record name the refused file and the reason.
**Round 4 (wording and two edge fixes):** a red with no per-path results is never lifted (JD4-01); every mypy report `static-run` reads needs its summary line (`ingest-gate` shares the parser without that check and never lifts), is read as UTF-8 with BOM and the summary is matched on stripped lines (JD4-05); `_static_clear_how` leads with "re-declare" for a red whose run is no longer current, names the human exception alone for a path absent from disk (JD4-02) and carries `--repo` (IM4-05); a revived red says its lifting run is no longer current (CR5-01).
**Round 5:** rows 20 and 21 (CR6-01, JD5-02); a red recorded without per-path results says its only exit is the human exception before any other wording (JD5-01, CR6-02); a lift is recorded as stale only for a run that was complete, and a lift gone stale by a declaration change says to re-declare (JD5-03). `tools/release.py` preflight refuses on a new ShellCheck finding or a missing ShellCheck (I9, IM5-01).
**CR4-01** the duplicate-override check normalizes `\` to `/` before comparing, on every platform. **CR4-03 / IM3-04** the message never says "run static-run" where
a static-run cannot clear the red (a combined record, a dropped tool): it names the exit that exists. **CR4-06** the `_gate_open_and_sev` docstring.

## Amendment G (owner decision 2026-12-08; closes JD3-03, CR4-04, IM3-02)

**A confirmed, in-force human `floor-exception --repo R --tool static` suspends the static reds of that repo everywhere**, not only on the completion-floor line:
`gated_open`, the `still block` text of `readiness`, the BLOCKER/CRITICAL cap, `converged` and `pr-ready`. "In force" is the rule the floor already applies
(`_qf_exc_view`, the same function: confirmed by a human, granted on the current code, invalidated by a later code commit); there is no second predicate. It is
resolved once into `current.excepted` by `_static_current`, so `_static_last_and_open` and `_static_gating` -- the one path every consumer reads -- agree. While it suspends a red,
`readiness` names the exception id and the suspended count (fact `static_exception`). An unconfirmed (agent) request suspends nothing. The exception covers the
static condition only and never suspends a review-tool or tests condition. Amendment D's "only exit" and amendment F's "the human exception is the other exit" are now true
for the cap, `converged` and `pr-ready`, not only the floor line. (AC-SR-58, AC-SR-59.)

Model paragraph (rule 12): `QualityFloor.tla`, its `.cfg` files and `models.json` are UNCHANGED BY amendments F and G (amendment D is what extended them). The per-path rule of amendment F and the suspension of amendment G are engine-only;
the model reads the static condition as one per-repo boolean (a witnessed run current at the final code with no gated finding open, or an exception in force), which is what
amendment G makes true for every consumer. The replays remain AC-SR-23, AC-SR-27 and AC-SR-28.

## Fixes of round 2 of the 2.28.0 reviews (2026-12-08)

Recorded so the text and the engine agree; amendment F is the only decision, the rest are fixes.

- **JD2-03 / JD2-10.** A `static_reports` path must be relative in every form: a leading slash or backslash and a drive prefix (`C:q.json`) are refused as `release-bump` already
  refuses them, and two tools may not map to the same path. (AC-SR-36.)
- **JD2-04.** A live declaration the engine refuses (`static_commands: []`, a string) reads the floor as `invalidated` with the refusal as the reason; the readiness,
  `check-terminado` and `converged` answers do not die with it. (AC-SR-38.)
- **JD2-05.** A mypy report with no finding and no mypy summary line (`Success: no issues found` / `Found N errors in`) is not evidence at any exit code, like amendment E; the command
  becomes `missing`. `--no-error-summary` in a mypy command is refused at declaration time. `tsc` and `clang-tidy` can legitimately print nothing when clean (amendment B), so a
  masked exit 0 (`| tee`) of those two tools stays a KNOWN RESIDUAL: the kit cannot tell an empty clean report from an empty report of a tool that never ran. (AC-SR-37.)
- **JD2-07.** The run records `unchanged_sha256` for the reports it left alone; they stay footprint while their bytes hold (a stale untracked report no longer reads as code and
  invalidates its own run) but they are NOT "written" for amendment F. (AC-SR-39.)
- **JD2-08.** The static pass with no git work tree carries the same note as the other floor tools. (AC-SR-40.)
- **JD2-09.** The inventory walk does not follow links (AC-SR-22). **JD2-11.** `flutter` and `generic` are outside `STATIC_LINT_TYPES`: no floor condition, no `doctor` row, no UNMEASURED reading.
  **JD2-12 (known limit).** The recorded step stats and the on-disk report bytes can differ after a swap-run-revert of the declaration; the floor result is still correct (the digest governs).
- **IM2-01.** The static footprint is memoized per command and takes `only=<repo>`. (AC-SR-41.)
- Deferred, no decision needed: the single-pass `_static_view` (IM2-03), `land()` / `cmd_ingest_gate` step-writing duplication (IM2-06), `_qf_static` ladder reuse (IM2-08).

## How we measure success

- No `static-gate` step is counted as clean evidence by `readiness` or the floor without an `SR-n` at the current tree; an unlinked or stale red still blocks (amendments C and F).
- In a fresh project, one `static-run` replaces the hand-wired plugin plus a manual `ingest-gate`.
