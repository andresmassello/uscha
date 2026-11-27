---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py
  - uscha-kit/skills/uscha-devloop/qa_ledger.py
  - uscha-kit/.claude/skills/uscha-status/SKILL.md
  - uscha-kit/skills/uscha-status/SKILL.md
  - uscha-kit/install-uscha.py
  - .gitignore
model: not-needed -- aggregation over an append-only local log; each engine call writes its own line with no cross-process coordination and never touches the ledger; the cycle rules are pure functions tested by fixtures (a phase going back, a marker without an end, overlapping markers, a log rotated mid-cycle); concurrent appends rely on one O_APPEND write of one line under 4 KiB (offset-atomic on POSIX local filesystems; Windows is an honest limit, covered by a reader that skips and counts a torn line)
---
# ADR-067: A built-in profiler -- every engine call appends one line to a local log, and `profile` says where a feature cycle's time went

## Status: Accepted (to ship as 2.20.0) — decided by the owner on 2026-11-26 (an `adr-refine` interview, eight questions).

The eight decisions below were confirmed by the owner in the interview. The three follow-up
questions the first draft raised (observers, the closer, the AC prefix) were answered by the owner
the same day; they are folded into decisions 2, 4, 11 and 12. Choices the owner did not make are
listed in *Decisions the owner did not state*. The narrative SPEC
and FIXTURES are in `docs/profiler/` (repo rule 8). Line references are
`uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py` at v2.19.0 (613669a).

## Context

A field project's `readiness` took 55 minutes: 3,314 s and 137,150 git processes. Nobody knew where
the time went until someone investigated by hand. Releases 2.18.1 to 2.18.3 cut it to 23 s, but the
kit itself could not have said "git, 137k spawns". The owner wants the kit to report, per
development cycle, where the time goes:

- the LLM and the agent;
- the project's tests;
- the engine (git, disk walks, ledger JSON load and save, other Python);
- other tools.

What the engine can observe today (measured at 613669a):

- **Ledger steps** carry `at`, `phase`, `kind`, `repo`, `run`, `tool`, `via`, `iteration` and `n`.
  No step has a feature or cycle field.
- **`check-terminado` records nothing.** It exits 0 when sealed, 1 on a break and 2 when
  UNMEASURED (14545, 14587). `phase --require pr-ready` exits 0 or 1 (6670) and writes nothing.
- **The derived phase is costly.** `_derive_phase` (6494) re-derives evidence and reads git.
  Computing it on every call would be exactly the overhead a profiler must not add.
- **There is no single chokepoint in the engine's own code for git.** There are 31
  `subprocess` spawn sites: 30 `subprocess.run` and 1 `subprocess.Popen` (in `_run_declared`, 3160).
  22 of them spawn git, through three helpers (`_seal_git` 14289, called from 33 sites; the
  `_git` closure in `_evidence_origin` 2860; a closure in `cmd_cleanroom` 8615) and 19 direct calls.
  Disk walks are spread over 48 sites: 6 `os.walk`, 27 `glob.glob`, 15 `os.listdir`. The ledger
  has single entry points: `_load` (160, 63 call sites) and `_save` (491, 42 call sites).
- **The engine is called on a timer.** The mirador's watcher (`mirador-watch.ps1`) calls the
  engine every `$Interval` seconds. `uscha top` calls `top --json` whenever the ledger changes.
  The PR hook calls `pr-gate`.

## Decision

1. **Unit: the feature cycle (Q1).** Profiling is reported per feature cycle, built from what each
   engine command records about itself.

2. **Cycle boundary: derived by default, an explicit marker wins (Q2).**
   - **The derived rule** reads only the profile log, never the ledger, so no new ledger write
     is needed. Cycles are scoped per ledger file, so each `QA-LEDGER.<slice>.json` of ADR-063
     gets its own cycles.
     - An **opener** is a call that actually wrote the ledger (`n.ledger_save > 0` on its line).
       `readiness` without `--record` or a refused writer does not open a cycle.
     - A **closer** is `check-terminado` exit 0 (SEALED), and nothing else (owner, follow-up Q-B).
       `phase --require pr-ready` is NOT a closer: it is per repo, so in a multi-repo project the
       first repo to reach pr-ready would cut the cycle early, while the seal covers every repo
       (ADR-057). An unsealed cycle shows as `open` in `profile --last`, and the explicit marker
       is the remedy.
     - A cycle opens at the first opener after the previous cycle's close. It closes at the last
       closer before the next opener, so a run of repeated seals is one close, not empty cycles.
     - `init` on a ledger always opens a new cycle. Any open cycle on that ledger ends unsealed at
       its last record.
     - Reader calls after a close are reported as *between cycles*, unless a later closer
       arrives before the next opener. In that case the close moves to the later closer and they
       join the closed cycle.
     - A cycle with no closer yet is reported as `open`.
     - **The derived rule cannot see the phase going back to `plan`.** That needs `_derive_phase`
       on every call, which is too costly. A phase that goes back without a seal stays in the open
       cycle. The marker is the remedy.
   - **The marker** is `qa_ledger.py cycle start|end <feature> [--ledger L]`. It appends one
     marker line to the profile log and writes nothing to the ledger. A marked span is a cycle,
     and the derived rule applies only outside marked spans:
     - a `start` while a span is open closes that span at the new start (flagged *closed by next
       start*);
     - an `end` naming a feature that is not open is ignored and reported as *unmatched end*;
     - a `start` with no `end` is `open`.
   - Full rules and fixtures: SPEC §4, FIXTURES §2.

3. **Time outside the engine (Q3).** The engine cannot see the LLM.
   - The gap between one engine call's end and the next one's start is reported as **outside the
     engine**: unattributed time spent on LLM thinking, non-engine tools and the human.
   - A gap longer than a threshold (default 10 minutes, configurable) is reported separately as
     **wait / human**.
   - Neither is ever labelled "LLM thinking".

4. **Storage: a separate append-only local file (Q4).**
   - **Path.** `.uscha/profile.jsonl`, in the ledger's directory.
   - **One JSON line per engine call,** with no lock. The exception is the observers of
     decision 11, which append no call line. It is rotated at 5 MB to `profile.jsonl.1`,
     and one generation is kept.
   - **Never committed.** The engine writes `.uscha/.gitignore` containing `*` with the directory, so it
     ignores itself in any project; the generated `.gitignore` lists `.uscha/` as well.
   - **The ledger is not written by profiling.** A read-only command stays read-only and takes no
     ADR-065 lock.

5. **Default ON, `USCHA_PROFILE=0` disables (Q5).** This is inviolable:
   - profiling never changes stdout, stderr or the exit code;
   - a failure to write the log never fails or alters the command: the line is silently skipped.
   - The overhead criterion is deterministic. Each call does exactly one append of one line. The
     only other filesystem operations are up to two `stat`s to confirm a uscha directory
     (`uscha.config.json`, then the ledger), one `stat` of the log, one `mkdir` when `.uscha/` is
     absent, and one rename when rotating. Output is byte-identical with and without profiling.

6. **Output (Q6).**
   - **The `profile` subcommand,** `qa_ledger.py profile [--cycle N|--last] [--json]`, prints a
     per-cycle table by category plus the top 5 commands by engine time. It reads only the log
     (and the config, for the threshold).
   - **One line in the `uscha-status` skill.** The skill runs `profile --last --json`, which is
     read-only. It prints `no profile data` when the log is absent and never invents a number.
     Its contract ("never runs tests, gates or readiness") is amended to name this one read. It
     is a read of a local log, not a test, a gate or `readiness`.
   - Not the mirador.

7. **Out of scope (Q7).**
   - Reading Claude Code or Codex transcripts to split LLM from tools (a later ADR).
   - The mirador.
   - A per-cycle summary committed to the ledger.
   - Profiling inside the project's tests. Their time is one `tests` block when run through
     `test-run`, and otherwise falls in *outside the engine*.
   - Comparing machines, or uploading anywhere.
   - Alerts and gates: the profiler informs and never blocks.

8. **No model (Q8, confirmed by the owner).** See the frontmatter. No state is shared between
   processes except an append-only file. The cycle rules are pure functions over a list of lines.

9. **What a call measures.** SPEC §3 has the detail.
   - **Categories.** `startup`, `lock_wait`, `ledger_load`, `ledger_save`, `git`, `walk`, `tests`
     and `tools`, each in nanoseconds, plus a count per category.
   - **Other Python.** `other` (the remainder) is `wall − Σ categories`. It is computed when the
     log is read, never stored.
   - **Innermost wins.** Each instant of a call is charged to exactly one category, so the sum is
     exact by construction.

10. **What a cycle sums to.** Where the calls do not overlap, `wall = engine-busy + outside +
    wait`. The engine-busy time breaks down into `tests + tools + engine categories + other`.
    Where calls overlap (a review during a `test-run`, a nested call, parallel slices), the table
    names the overlap. Engine-busy is the union of the call intervals. SPEC §5 gives the exact
    identity.

11. **Observers append no call line (owner, follow-up Q-A).** `dashboard`, `top`, `profile` and
    `cycle` write no `call` line; `cycle` writes only its marker line.
    - **Why.** The mirador's watcher calls `dashboard` on a timer, and `uscha top` calls
      `top --json` on every ledger change. If those calls were recorded, they would split every
      *wait / human* gap into gaps shorter than the threshold. Those would then read as *outside
      the engine*, and the calls would fill the 5 MB quickly.
    - **Cost.** An observer's own time falls in the gaps. The limits say so.

12. **The criteria prefix is `AC-PROF` (owner, follow-up Q-C).** `AC-PR` reads like "pull
    request", and the controlled-language bench fixtures already use it.

## Reasons

- **Per cycle, not per call.** The field question was "where did this feature's time go". A
  per-call log answers "which call", and the cycle answers the owner's question.
- **Derived from the log, not the ledger.** Every fact the rule needs is in the line each call
  writes about itself (command, `--require`, exit code). The seal does not have to start writing the
  ledger, which would make the one read-only verdict a writer.
- **Readers count, writers open.** A reader run after a seal (a status read, the PR hook) must not
  open an empty cycle.
- **A separate file, not the ledger.** ADR-065 made every ledger write take an OS lock. Profiling
  through the ledger would make every reader a writer and serialize it.
- **Stdlib chokepoints instead of 78 edits.** For the duration of one `main()` call the profiler
  wraps five stdlib attributes (`subprocess.run`, `os.walk`, `glob.glob`, `os.listdir`, `os.scandir`) and restores
  them afterwards. It also hooks four engine functions (`_load`, `_save`, `_ledger_lock`,
  `_run_declared`). Per-site wrapping would touch 30 + 48 call sites. SPEC §2 gives the trade-off.
- **Unattributed, not guessed.** The gap between calls holds the LLM, other tools and the human
  together, and the engine cannot tell them apart. Naming the gap honestly is the method's rule:
  measured beats narrated.

## Consequences

+ A case like the 55-minute one would show git's share of the time and its spawn count on the first
  run, with no manual investigation. This is a design claim until the RED cases measure it.
+ Every cycle shows how much time the engine took against how much time went everywhere else.
+ No new ledger field and no new lock. Read-only commands stay read-only.
- A new local file in every project, `.uscha/profile.jsonl`. It is git-ignored by a generated
  `.gitignore`, and the engine keeps it out of every tree measurement itself (decision 4 and SPEC
  §7), because an existing `.gitignore` is never edited (ADR-049).
- Two new subcommands (`profile`, `cycle`) move the published subcommand count (`SYSTEM-FACTS`).
- On Windows, two concurrent appends can interleave (SPEC §8). The reader skips and counts a torn
  line, and that is the whole remedy.
- A call killed before its end (Ctrl-C, `taskkill`, the BrokenPipe `os._exit` path at 20224)
  leaves no line. Its time reads as *outside the engine*.

## Model

`not-needed`, decided by the owner (Q8). The reason is in the frontmatter. The fixtures that stand
in for a model's counterexamples are in FIXTURES §2:

- the phase going back;
- a marker without an end;
- overlapping markers;
- a log rotated mid-cycle;
- concurrent and nested calls.

## Decisions the owner did not state (flagged for confirmation)

- **Decisions 9 and 10 and the details of the derived rule** (SPEC §3-§5) are the agent's design:
  - the categories and the innermost-wins charging;
  - the stdlib-attribute wrapping;
  - the opener defined as `n.ledger_save > 0`;
  - the run-of-closers rule;
  - the interval union with a named overlap;
  - the clock-step detection;
  - `possibly_truncated`.
- **Lines with no ledger** (`spec-check`, `golden-diff`, an argparse refusal) join the
  `QA-LEDGER.json` cycle whose window holds them. They never open or close one.

- **`pr-gate` exit 0 is not a closer** either, because it runs on every PR tool call. It is not an
  observer of decision 11, so it records a call line.
- **`init` always opens a cycle.**
- **The log's directory** is the directory of the resolved `--ledger` (`--out` for `init`), else
  the cwd.
- **The log is written only when that directory holds `uscha.config.json` or the ledger** (one
  extra `stat`), so commands run in a non-uscha directory leave nothing behind.
- **`.uscha/` is reserved for the kit's local state,** and the whole directory is footprint.
  `git status --porcelain` without `-uall` names the directory, not the file.
- **Rotation keeps one generation** (`profile.jsonl.1`).
- **The threshold key** is `defaults.profile.wait_threshold_min` in `uscha.config.json`, read by
  `profile` only. `profile --wait-threshold MIN` overrides it.
- **"Top 5 commands"** is aggregated by subcommand name: calls, total engine time, the slowest
  call, the dominant category.
- **A call's line carries no argv** beyond the subcommand, `--repo`, the ledger's basename and
  `--require`. A `--note` text never reaches the log.
- **`--cycle`** accepts the index shown in the table and the cycle's stable id, its start stamp.
  The index is not stable under rotation; the id is.
- **`profile` with no readable log** exits 2 (UNMEASURED) and prints `no profile data`.

## Implementation Plan

- **Affected paths:**
  - both `_qa_ledger_impl.py` copies: the profiler core, `main()`, the four hooks, `profile`,
    `cycle`, `_is_ledger_footprint`, `_review_exclusions`, `doctor`;
  - both `qa_ledger.py` shims (a two-line start stamp);
  - `uscha-kit/install-uscha.py` (`gitignore_bytes`);
  - this repo's `.gitignore`;
  - both `uscha-status/SKILL.md` copies (the description, the Contract and the line guide, outside
    the generated region);
  - `uscha-kit/README.md` and the ES/EN docs wherever they list subcommands;
  - `ACCEPTANCE.md` (the AC-PROF family, promoted on acceptance);
  - the smoke suite (a new unit with its own temp dirs and sidecar).
- **Order** (TDD):
  1. RED cases AC-PROF-01..19 against 2.19.0;
  2. the profiler core and `main()`'s wrap;
  3. the hooks;
  4. footprint;
  5. `cycle`;
  6. `profile`;
  7. the `uscha-status` line;
  8. docs ES/EN;
  9. the CHANGELOG.
- **Estimate:** about 520 engine lines per copy (the two copies are byte-identical) and about 650
  suite lines. SPEC §10 has the breakdown.
- **Patterns:**
  - `USCHA_PROFILE` is read once per call;
  - a clock seam `_PROF_CLOCK = (time.time_ns, time.perf_counter_ns)` that tests replace in-process;
  - refusals exit 2, naming the cause;
  - nothing is ever printed by the recorder.

## Verification (AC-PROF-nn, promoted to ACCEPTANCE.md on acceptance)

The criteria and their fixtures are in `docs/profiler/SPEC.md` §9 and `docs/profiler/FIXTURES.md`.
No criterion compares against a real clock. Times come from the clock seam or from fixture lines,
and counts are exact.

- [ ] AC-PROF-01 -- one line per call, with the schema of SPEC §3
- [ ] AC-PROF-02 -- stdout, stderr and exit code are byte-identical with and without profiling
- [ ] AC-PROF-03 -- a failing log write is skipped silently
- [ ] AC-PROF-04 -- `USCHA_PROFILE=0` creates nothing
- [ ] AC-PROF-05 -- readers stay read-only: the ledger is untouched and no lock is taken
- [ ] AC-PROF-06 -- git spawn counts are recorded exactly and unchanged by profiling
- [ ] AC-PROF-07 -- per-call category math is exact (innermost wins)
- [ ] AC-PROF-08 -- `test-run` charges the declared command to `tests`
- [ ] AC-PROF-09 -- the footprint moves no tree measurement
- [ ] AC-PROF-10 -- the derived cycle rule
- [ ] AC-PROF-11 -- markers win
- [ ] AC-PROF-12 -- the cycle identity, overlap, clock step and threshold
- [ ] AC-PROF-13 -- rotation
- [ ] AC-PROF-14 -- torn and unparsable lines are skipped and counted
- [ ] AC-PROF-15 -- `profile` output (table, top 5, `--json`, no data)
- [ ] AC-PROF-16 -- the `uscha-status` line and the amended contract
- [ ] AC-PROF-17 -- `cycle start|end` writes one marker line and no ledger write
- [ ] AC-PROF-18 -- privacy: no argv text in the log
- [ ] AC-PROF-19 -- observers (`dashboard`, `top`, `profile`, `cycle`) append no call line
- [ ] The docs describe the shipped behavior (rule 2), in the same change.

## Out of scope

Decision 7, plus:

- a profiler for `uscha_top.py`, `uscha_progress.py` or the hooks themselves;
- per-file attribution inside a walk;
- sampling profilers (`cProfile`).
