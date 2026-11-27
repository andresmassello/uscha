# uscha-kit 2.20.0 -- a built-in profiler: every engine call records where its time went, and `profile` says where a feature cycle's time went

In the field, `readiness` ran for 3,314 s and spawned 137,150 git processes, and finding that out took an
investigation by hand. The kit could not have said it. 2.20.0 adds the instrument (ADR-067, decided by the
owner on 2026-11-26): a local log with one line per engine call, a `profile` subcommand that reads it per
feature cycle, and a `cycle` marker. It never writes the ledger, takes no lock, and changes no output. Two
new subcommands (67 to 69); no change to the ledger format.

## What changed

- **Every engine call appends ONE line to `.uscha/profile.jsonl`** (next to the resolved `--ledger`, `--out`
  for `init`, else the current directory), written once at the end of the call. Fields: `v`, `kind`, `t0`
  (wall clock at the shim's first line, used only to place calls against each other), `wall_ns` (monotonic),
  `pid`, `cmd` (`null` when argparse refused), `req` (the `--require` of `phase`), `repo`, `ledger` (basename),
  `exit`, and per category `ns` and `n`. Categories: `startup`, `lock_wait`, `ledger_load`, `ledger_save`,
  `git`, `walk`, `tests`, `tools`; the remainder (`other Python`) is computed when the log is read and never
  stored. Each instant is charged to the innermost active category, so the rows sum exactly.
- **How it measures, without editing 78 call sites.** For the length of one `main()` the profiler wraps four
  stdlib attributes (`subprocess.run`, `os.walk`, `glob.glob`, `os.listdir`), `os.scandir` (the engine's own
  2.19.1 walk helpers use it) and four engine functions (`_load`, `_save`, `_ledger_lock`, `_run_declared`),
  then restores exactly what was current. The wrappers take the same arguments, return the same value and raise
  the same exception. A test's own spies keep counting.
- **`qa_ledger.py profile [--last | --cycle N|ID] [--wait-threshold MIN] [--json]`** reads only the log (and
  the config for the threshold). Per cycle it prints the rows (`tests`, `tools`, the engine rows, `other Python
  (remainder)`, `- overlap` when calls overlap, `outside the engine (unattributed)`, `wait / human (> T min)`,
  `= wall`) and the top 5 subcommands by engine time (calls, total, slowest, dominant category). `--json`
  carries the same numbers; with no log it exits 2 and prints `no profile data`. The rows sum to the cycle's
  wall time exactly, in integer nanoseconds.
- **Cycles are derived from the log, never from the ledger.** A call that wrote the ledger (`n.ledger_save >
  0`) opens a cycle; `check-terminado` exit 0 (the seal) closes it, a run of seals is one close, `init`
  always opens a new cycle. `phase --require pr-ready` does not close (it is per repo). The gap between calls
  is reported as `outside the engine` (the LLM, other tools and the human, never labelled "LLM") and, past 10
  minutes, as `wait / human`.
- **`qa_ledger.py cycle start|end <feature>`** appends one marker line and never opens the ledger. A marked
  span is a cycle and wins over the derived rule (`closed_by_next_start`, `cut_by_marker`, `unmatched_end`).
  `<feature>` must match `^[A-Za-z0-9._-]{1,64}$` (else exit 2, nothing written).
- **Observers record nothing:** `dashboard`, `top`, `profile` and `cycle` append no call line, so the mirador's
  timer and `uscha top` do not split every wait into short gaps.
- **Footprint.** `.uscha/` is the kit's local state and it ignores itself: the engine writes `.uscha/.gitignore`
  containing `*` when it creates the directory (and when it finds one without it), so no project `.gitignore` is
  needed and a plain `git add -A` stages nothing, in any project. As defence in depth `_is_ledger_footprint`
  also treats `.uscha/` as footprint (`origin.dirty`, the fast-path untracked count, the seal's dirty check and
  the slice leak check do not move), `_review_exclusions` names `.uscha/profile.jsonl` and `.1`, `install-uscha
  init` lists `.uscha/` in a `.gitignore` it creates (an existing one is never edited), this repository's
  `.gitignore` lists it, and `doctor` advises once when git does not ignore the log (it is tracked, or the
  inner file is missing; exit code unchanged).
- **`uscha-status`** shows one line from `profile --last --json` (`profile: no profile data` when absent) and
  its read-only contract names that one engine read. Both skill trees.
- **Truth-pass.** ADR-067 is Accepted, AC-PROF-01..19 are in `ACCEPTANCE.md`, the README has a Profiler
  section, the ES/EN doc tables carry `profile` and `cycle`, and the published subcommand counts read 69.

## Behavior changes on upgrade (read before upgrading)

- **A `.uscha/` directory appears in every project the first time a 2.20.0 engine runs there** (only where
  `uscha.config.json` or the ledger exists), holding `profile.jsonl` (rotated at 5 MB to `profile.jsonl.1`, one
  generation kept) and a `.gitignore` of `*`. Nothing needs adding to the project's `.gitignore`; a project whose
  history already committed `.uscha/` should `git rm --cached -r .uscha` (`doctor` says so).
- **Profiling is ON by default and costs one append per call.** Beyond the command's own work: one `stat` of
  the marker file (two when there is no `uscha.config.json`), one `stat` of the log, one of `.uscha/.gitignore`,
  one `os.makedirs` plus that one extra file only on the FIRST call in a project, one rename only when rotating
  (skipped, with the line still appended, when it cannot happen), and exactly one `os.write` for the line.
  Measured in-process (AC-PROF-01): one `os.mkdir` on the first call and none after, and exactly one append per
  call. The `stat`s are by design and are not counted by the harness on Windows, where `os.path.exists` does not
  go through `os.stat`. The instrumentation itself reads the clock twice per category interval: 23 reads for a
  `log-step`, 3 for a `phase` (scripted clock), and a directory entry iterated through a bare `os.scandir` costs
  two reads (inside a wrapped `glob.glob` or `os.walk` it costs none). Output is byte-identical with and without
  profiling (AC-PROF-02).
- **Turn it off with `USCHA_PROFILE=0`** (exactly `0`, read once per call): nothing is created and `cycle`
  prints `profiling disabled (USCHA_PROFILE=0) -- nothing recorded`.
- **A failure to write the log never fails or alters a command.** `cycle` is the one place the profiler
  speaks: a failed append prints the cause and exits 2.
- **No argv beyond the allowed fields** reaches the log: a `--note`, `--reason` or `--human` text never does.
- Python 3.8 compatible, no new dependency. `doctor` gains no line unless `.uscha/` is unignored.

## Why the suite missed it

Nothing measured where a command's time went: the suite asserted what the engine decided, not how long its
parts took, and a clock is the one thing a deterministic suite refuses to compare. T190 and T191 never read
a real clock. Times come from a seam (`_PROF_CLOCK`, a counter advancing one step per read), from hand-written
log lines, or from exact counts (appends, `mkdir`, git spawns under the suite's own spy). Against 2.19.1 all
nineteen criteria were red. The guards that pass on 2.19.1 by construction (identical output, nothing created)
also require a control run to prove profiling is live, so they cannot go green without the recorder.

## Honest limits

- **Concurrent appends.** POSIX `O_APPEND` makes each write land at the end of the file, and a small single
  `write()` is not interleaved in practice on Linux and macOS local filesystems, but POSIX does not promise it
  for regular files. **On Windows the C runtime seeks and then writes, which is not atomic, so two processes
  can overwrite or tear a line.** On NFS `O_APPEND` is not honoured. The reader skips and counts an unparsable
  line (`unreadable_lines`) and never stops a report, but a line that was OVERWRITTEN by another is simply gone:
  it is invisible, only torn lines are counted.
- **Rotation races.** Two processes rotating at once can drop one generation of profiling history, never the
  ledger; on Windows a rename can also lose to another process holding the file, and then rotation is skipped for
  that call (the line is still appended and the next call tries again, so the log can exceed 5 MB for a while). A cycle that begins at the first line of `profile.jsonl.1` is flagged `possibly_truncated`.
- **Calls with no line.** A kill, a Ctrl-C or the BrokenPipe `os._exit` leaves no line, and that time reads as
  `outside the engine`. A 55-minute command killed at minute 54 is invisible.
- **`--help` and usage refusals do record.** In a project directory they append a `cmd: null` line (exit 0 for
  `--help`, 2 for a refusal), because argparse exits before the command is known.
- **Not measured locally:** bash 3.2 parsing of the T190/T191 heredocs (macOS CI cell) and the POSIX half of
  concurrent appends.
- **`walk` is listing time only.** Per-file work inside a walk loop (hashing, reading) is `other`. `ledger_load`
  includes the config and baseline loads that go through `_load`. `startup` misses interpreter boot before the
  shim's first line and is `null` for an in-process `main()`.
- **`outside the engine` is unattributed.** It holds the LLM, non-engine tools and the human, and the derived
  rule cannot see the phase going back to `plan` without a seal. An unsealed cycle stays `open`; `cycle` is the
  remedy.
- **The wrappers are visible to anything else in the process** for the length of one call and are not
  reentrant across threads; the one engine thread (the `_run_declared` output pump) calls none of them. A
  nested `main()` runs unprofiled, and the outer call's record then takes the inner command's name.
- **Not measured here:** POSIX concurrent appends and the six-cell CI grid. The release was built on Windows
  (Python 3.13 and 3.8.20).

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
