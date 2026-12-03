# SPEC -- built-in profiler (governed by ADR-067)

> **Status: Accepted (to ship as 2.20.0).** ADR-067's eight decisions were made by the owner
> on 2026-11-26. The criteria `AC-PROF-01..19` are promoted into `ACCEPTANCE.md`. Where this SPEC and a later engine differ, the engine is the
> authority (repo rule 2).

> **Placement and line references.** The narrative SPEC and the FIXTURES sit in `docs/profiler/`
> while the ADR is `Proposed` (repo rule 8). Line references are to
> `uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py` at v2.19.0 (613669a). The
> `uscha-kit/skills/` twin is byte-identical.

---

## 1. The problem

In the field, `readiness` ran for 3,314 s and spawned 137,150 git processes. Finding that out
took an investigation by hand. Releases 2.18.1 to 2.18.3 then brought it down to 23 s. The kit
keeps no record of where a command's time goes, and none of where a feature cycle's time goes
between commands. This SPEC adds both, without writing the ledger and without changing any output.

## 2. Instrumentation points (counted with `rg` at 613669a)

| Category | Where the time is spent | Sites | Chokepoint? | How it is measured |
|---|---|---|---|---|
| `git` | `subprocess.run(["git", ...])` | 22 of the 31 spawn sites: three helpers (`_seal_git` 14289, called from 33 sites; the `_git` closure in `_evidence_origin` 2860; a closure in `cmd_cleanroom` 8615) and 19 direct calls (3017, 3732, 6614, 6662, 7607, 7614, 7624, 7663, 7864, 7918, 7970, 8547, 8858, 8862, 8961, 9120, 15699, 18117, 18831) | **No** chokepoint in the engine's code. **Yes** at the stdlib attribute: all 30 `subprocess.run` sites look up `subprocess.run` when they call it, including the function-local `import subprocess` at 6660 and 15695, which bind the same module object | Wrap the attribute `subprocess.run` for the call's duration. The wrapper classifies the call as `git` when `argv[0]` is a list or tuple element whose basename is `git`, and as `tools` otherwise |
| `tools` | non-git spawns the engine makes | 8 `subprocess.run` sites: `taskkill` 3133, corpus 5860, TLC 7422, the golden-coverage harness 8509, cleanroom setup and run 8651 and 8658, the node probe 9225, the oracle case 10766 | as above | the same wrapper |
| `tests` | the declared test command of `test-run` | 1 `subprocess.Popen` site in `_run_declared` (3145-3190), called only by `cmd_test_run` (4567) | **Yes**: one function | Hook `_run_declared`, from entry to return. Its own reader thread calls nothing that is profiled |
| `walk` | directory listing | 6 `os.walk` (955, 1059, 1583, 9290, 15516, 16176), 27 `glob.glob`, 15 `os.listdir`; no `rglob` or `iterdir`; `os.scandir` appears from 2.19.1 (`_scan_entries`) and is wrapped too (shipped in 2.20.0: the open is charged to `walk`, and so is each step of the iterator it returns) | **No** in the engine. **Yes** at the stdlib attributes | Wrap `os.walk`, `glob.glob`, `os.listdir` and `os.scandir` for the call's duration. `os.walk` is a generator: the wrapper times each `next()`, so the loop body is never charged to `walk` |
| `ledger_load` | `_load` (160) | 63 call sites. Five of them load the config or a baseline (`what=` at 2795, 2967, 5021, 15557, 15583) | **Yes** | Hook `_load`. The category covers every file loaded through `_load`, including config and baseline, and its name says "ledger" for brevity. It is not split by `what` (SPEC §8) |
| `ledger_save` | `_save` (491) | 42 call sites | **Yes** | Hook `_save` |
| `lock_wait` | `_ledger_lock` (338), ADR-065 | 2 call sites: phase B (439) and `main()` (20212) | **Yes** | Hook entry into the context manager up to its `yield`: wait plus acquire, up to 120 s |
| `startup` | interpreter start, then the cached-bytecode import of the engine | the shim `qa_ledger.py` | **Yes**: the shim | The shim stamps both clocks on its first line. `startup` runs from that stamp to `main()` entry. It is `null` for an in-process `main()` with no shim (the suite does this). Interpreter boot before the shim's first line is not seen |
| `other` | everything else: hashing report bytes, reading non-ledger files (47 `json.load` sites outside `_load`), XML parsing, the logic | -- | the **remainder** | `wall − Σ(measured categories)`, computed when the log is read and never stored |

**Trade-off: stdlib attributes against per-site wrapping.**

| Option | Edits | Risk | Chosen |
|---|---|---|---|
| (a) Wrap `subprocess.run`, `os.walk`, `glob.glob`, `os.listdir` and `os.scandir` as module attributes, inside `main()`, then restore them in `finally` | 5 install and restore pairs, 0 call sites | The wrappers are visible to anything else in the process for that call. They are not reentrant across threads, and the one engine thread (the `_run_declared` pump) calls none of them. The suite already reassigns `subprocess.run` with git-counting spies before it calls `mod.main()` in-process (`smoke-engine.sh` ~25700 and ~25976). The wrapper captures whatever attribute is current at install and restores exactly that, so the spies keep counting (AC-PROF-06) | ● |
| (b) An engine helper `_spawn()` and `_walk()`, with every site edited to call it | 30 + 48 call sites | A mechanical diff of about 80 lines and a review cost. A site added later must remember to use the helper | -- |

- **The wrappers never alter a call.** They take the same arguments, return the same value and
  raise the same exception.
- **Exclusive charging.** A per-call stack charges each instant to the innermost active category,
  so categories never double-count.
- **The other categories are hooked at four engine functions,** each with a single definition.

## 3. The record line

`.uscha/profile.jsonl` gets one line per engine call, written once at the end of the call, in
`main()`'s `finally`.

```json
{"v":1,"kind":"call","t0":1764151200123456789,"wall_ns":812000000,"pid":4242,
 "cmd":"log-step","req":null,"repo":"backend-api","ledger":"QA-LEDGER.json","exit":0,
 "ns":{"startup":95000000,"lock_wait":0,"ledger_load":21000000,"ledger_save":9000000,
       "git":140000000,"walk":3000000,"tests":0,"tools":0},
 "n":{"ledger_load":1,"ledger_save":1,"git":3,"walk":2,"tests":0,"tools":0}}
```

The line is printed on several lines here for readability. In the file it is one line.

| Field | Meaning |
|---|---|
| `v` | schema version, `1` |
| `kind` | `call`, or `cycle` for a marker (§6) |
| `t0` | wall clock (`time.time_ns`) at the shim's first line, or at `main()` entry in-process. Used ONLY to place calls against each other across processes |
| `wall_ns` | monotonic (`time.perf_counter_ns`) duration from that same instant to the record. The append itself is outside it |
| `pid` | the process id |
| `cmd` | the subcommand, or `null` when argparse refused (exit 2 before dispatch) |
| `req` | the `--require` value for `phase`, else `null` |
| `repo` | the `--repo` value, else `null` |
| `ledger` | the basename of the resolved `--ledger` (`--out` for `init`), else `null` |
| `exit` | the integer exit code: `SystemExit.code` (`None` → 0, a non-integer → 1), `0` on a normal return, `1` for an uncaught exception (the field `exc: true` is added) |
| `ns`, `n` | the measured categories (§2) and their counts. `startup` is `null` with no shim. `other` is never stored |

- **No other argv.** A `--note`, `--human` or path argument never reaches the log (AC-PROF-18).
- **Size.** A line is kept under 4 KiB: `repo` and `ledger` are truncated to 200 characters each.
  It is written with ONE `os.write` on a descriptor opened `O_WRONLY|O_APPEND|O_CREAT`.
- **The clock seam.** `_PROF_CLOCK = (time.time_ns, time.perf_counter_ns)` is a module attribute.
  Tests replace it in-process with a scripted sequence, so every time-valued criterion is exact.

**When nothing is written:**

- the call is an observer: `dashboard`, `top`, `profile` or `cycle` (owner follow-up Q-A), including one argparse
  refused (`profile --bogus`, `cycle badop`: the first argv word names it);
  `cycle` writes only its marker line (§6);
- `USCHA_PROFILE` is exactly `0`, read once per call;
- the target directory holds neither `uscha.config.json` nor the ledger (one `stat`);
- any `OSError`, `ValueError` or `TypeError` while building or writing the line: it is swallowed,
  and nothing is printed;
- the call never reaches `finally`: a kill, Ctrl-C before the handler, or the BrokenPipe path's
  `os._exit(0)` at 20224. These leave no line (§8).

**Filesystem operations per call, beyond the command's own:**

- one `stat` of the target directory's marker file;
- one `stat` of the log and one of `.uscha/.gitignore`;
- one `os.makedirs` only when `.uscha/` is absent, and the self-ignore file written with it (the FIRST call in a
  project writes one extra file; a directory found without the file gets it on the next call);
- one `os.replace` only when rotating; a rotation that cannot happen (`.1` is not a regular file, the rename
  fails) is skipped for that call and the line is still appended;
- exactly one append.

## 4. The cycle rule

The rule is a pure function over the lines of one ledger, sorted by `t0` (then by `pid` and file
order). Line order in the file is completion order, which is why the rule sorts first.

**Derived (no marker covers the line):**

```
opener  := kind=call and n.ledger_save > 0       (the call DID write the ledger: a recorded fact,
                                                  so `readiness` without --record, a refused
                                                  writer or a model-check that did not record
                                                  never opens a cycle)
closer  := kind=call and cmd=check-terminado and exit=0
                                                 (the seal only, owner follow-up Q-B:
                                                  `phase --require pr-ready` is per repo and
                                                  would cut a multi-repo cycle early)
reopen  := kind=call and cmd=init and n.ledger_save > 0

state BETWEEN:  opener         -> open a cycle at this line         -> OPEN
                anything else  -> "between cycles"
state OPEN:     closer         -> mark it the tentative end         -> CLOSING
                reopen         -> end the cycle unsealed at the previous line; open a new one
                anything else  -> stays in the cycle
state CLOSING:  closer         -> move the tentative end here       (a run of seals is one close)
                opener         -> close at the tentative end; open a new cycle at this line -> OPEN
                anything else  -> "between cycles" (pending: a later closer before an opener
                                  pulls these lines into the cycle)
end of log:     OPEN -> "open"; CLOSING -> closed at the tentative end
```

**Explicit marker (wins):**

- `cycle start F` opens a marked span. Any open marked span is closed at this line (flag
  `closed_by_next_start`), and any open derived cycle is closed at its last line before this one
  (flag `cut_by_marker`).
- `cycle end F` closes the open span when `F` matches it. Otherwise the line is ignored and counted
  as `unmatched_end`.
- Every line inside a marked span belongs to that span's cycle, whatever the derived rule would
  say. Outside the spans the derived rule runs on the lines left over.
- A span with no `end` is `open`.

**The cycle's identity.** The id is the UTC start stamp plus the ledger, for example
`QA-LEDGER.json@20261126T101500.123Z`. It is stable under rotation. The positional index `N` shown
by `profile` is not: rotation drops the oldest cycles. `--cycle` accepts either.

**Assignment and window.** A call belongs to the cycle that holds its `t0`. The cycle's window runs
from its first line's `t0` to the latest end (`t0 + wall_ns`) of any call assigned to it. A marker
`end` extends the window to its own `t0`.

**Lines with `ledger: null`.** These are an argparse refusal, or a command with no `--ledger` such
as `spec-check` or `golden-diff`.

- Such a line never opens or closes a cycle.
- It joins the `QA-LEDGER.json` cycle (the default ledger in that log) whose window holds its
  `t0`. Otherwise it is *between cycles*.
- Its time is engine time either way. It never reads as *outside the engine*.

**Rotation and truncation.** One generation is kept, so the reader cannot know whether an older,
dropped generation held a cycle's start. A cycle that begins at the very first line of
`profile.jsonl.1` OF ITS OWN LEDGER is therefore flagged `possibly_truncated`. Every other cycle is complete.

## 5. Category math

For one cycle with window `[S, E]`, `W = E − S`. Let `I` be the set of intervals
`[t0, t0+wall_ns]` of its calls.

```
busy      = |∪ I|                                    (union, not sum)
gaps      = the maximal sub-intervals of [S,E] not covered by ∪ I
outside   = Σ gaps with length ≤ T                   (T = threshold, default 600 s)
wait      = Σ gaps with length >  T
W         = busy + outside + wait                    (exact, in integer ns)

Σcalls    = Σ wall_ns over the cycle's calls
overlap   = Σcalls − busy                            (≥ 0; 0 when no two calls overlap)
other_i   = wall_ns_i − Σ(non-null ns_i)             (per call, ≥ 0 by construction)
Σcalls    = tests + tools + startup + lock_wait + ledger_load + ledger_save + git + walk + other
```

**The table** lists `tests`, `tools`, then the engine rows (`startup`, `lock_wait`, `ledger_load`,
`ledger_save`, `git`, `walk`, `other` with the label *other Python (remainder)*), then
`− overlap` when it is not 0, `outside the engine (unattributed)`, `wait / human (> T)`, and the
total `= W`. So the rows sum exactly to the cycle's wall time.

- **Clock step.** `t0` is a wall clock, and lines are appended in completion order.
  - **Detection.** A line whose end (`t0 + wall_ns`) is more than 1 s earlier than the end of a
    line appended before it means the wall clock stepped back (NTP) between the two. The report
    counts it as `clock_anomalies: k`.
  - **The math still holds.** Gaps come from the union of the sorted intervals, so they are never
    negative and `W = busy + outside + wait` stays exact.
  - **What is lost.** Only the placement of the call in time is wrong, and the report says so.
  - Durations are monotonic and never affected.
- **The threshold `T`** comes from `profile --wait-threshold MIN`, else
  `defaults.profile.wait_threshold_min` in `uscha.config.json`, else 10. It applies only when the
  log is read: changing it re-classifies history and records nothing.
  A `uscha.config.json` that exists and is not JSON is refused (exit 1, the file and the JSON error), like
  everywhere since 2.21.0; an absent one reads as 10.

## 6. The `cycle` command

```
qa_ledger.py cycle start <feature> [--ledger QA-LEDGER.json]
qa_ledger.py cycle end   <feature> [--ledger QA-LEDGER.json]
```

- **Validation.** `<feature>` must match `^[A-Za-z0-9._-]{1,64}$`. Anything else exits 2, naming
  the rule, and writes nothing.
- **The marker line.** It appends exactly one line
  `{"v":1,"kind":"cycle","op":"start","feature":"<f>","t0":...,"pid":...,"ledger":"<basename>"}`
  and no `call` line of its own. It never opens or writes the ledger.
- **Output.** One line on stdout, `cycle start <f> recorded (.uscha/profile.jsonl)`, and exit 0.
- **`USCHA_PROFILE=0`.** It prints `profiling disabled (USCHA_PROFILE=0) -- nothing recorded` and
  exits 0. The marker is advisory and refuses nothing.
- **A failed append** is the only place the profiler speaks. The user asked for this one write, so
  `cycle` prints the cause on stderr and exits 2.

## 7. Footprint

An existing `.gitignore` is never edited (ADR-049). The engine writes `.uscha/.gitignore` containing `*`
(2.20.0), so the directory ignores itself in any project; in a fresh repo with no `.gitignore` a plain `git add -A`
stages nothing. As defence in depth it also keeps the profiler's files out of tree measurements itself, by the
same predicate ADR-065 introduced:

- **`_footprint_in`** (named `_is_ledger_footprint` until 2.25.3) also returns true for the engine's own state under the
  `.uscha/` beside the ledger (`profile.jsonl`, its rotated generation, the directory's self-ignore, the pass reports and the scan
  reports). Since 2.25.3 it is anchored to the directories a ledger lives in, so `any/.uscha/x.py` and `sub/QA-LEDGER.json.lock` are
  ordinary paths. Its four call sites inherit the change:
  - `origin.dirty`;
  - the fast-path untracked count;
  - the seal's dirty check;
  - the slice leak check.
- **`_review_exclusions`** (3639) gets its paths from `_ledger_footprint_paths` (474), not from the
  predicate. That helper also returns `.uscha/profile.jsonl` and `.uscha/profile.jsonl.1`.
- **`gitignore_bytes`** in `install-uscha.py` lists `.uscha/` in a generated `.gitignore`.
- **`doctor`** gives one advisory line when `.uscha/` exists and git does not ignore the log (it is tracked, or
  the inner `.gitignore` is missing; the same shape as the lock advice). Its exit code is unchanged.
- **This repo's `.gitignore`** carries `.uscha/`.

## 8. Honest limits

- **Concurrent appends.**
  - On POSIX local filesystems, `O_APPEND` makes each write land at the end of the file
    atomically with respect to the offset, so no line overwrites another. A single small `write()`
    is not interleaved in practice on Linux and macOS local filesystems. POSIX does not promise
    that for regular files: the `PIPE_BUF` guarantee is for pipes.
  - On Windows, the C runtime's `_O_APPEND` seeks and then writes, which is not atomic, so two
    processes can overwrite or tear a line.
  - On NFS, `O_APPEND` is not honoured.
  - The remedy is the reader: an unparsable line is skipped and counted (`unreadable_lines: k`),
    and never stops the report (AC-PROF-14). A line that was OVERWRITTEN by another is invisible: only torn
    lines are counted.
- **Rotation races.** Two processes rotating at once can drop one generation. Only profiling
  history is lost, never the ledger.
- **Calls with no line.** A kill, a Ctrl-C or the BrokenPipe `os._exit` leaves no line, and that
  time reads as *outside the engine*. A 55-minute command killed at minute 54 is invisible.
- **`walk` is listing time only.** Per-file work inside a walk loop (hashing, reading) is `other`.
  `os.scandir` is wrapped (2.20.0), because 2.19.1 moved the report walks onto it. A directory entry iterated through a bare `os.scandir` costs two clock reads; inside a wrapped `glob.glob` or `os.walk` it costs none (the nested interval is the same category).
- **`ledger_load` includes config and baseline loads** that go through `_load`.
- **`startup` misses interpreter boot,** and is `null` in-process.
- **`outside the engine` is unattributed.** It holds the LLM, non-engine tools and the human. The
  derived rule cannot see the phase going back to `plan` (ADR-067 decision 2).
- **Observers are invisible.** `dashboard`, `top`, `profile` and `cycle` append no call line, so
  the mirador watcher's timer and `uscha top`'s refreshes do not split gaps. Their own time falls
  in the gaps (*outside the engine* or *wait / human*).
- **Unsealed cycles stay `open`.** Only the seal closes a derived cycle. A project that reaches
  pr-ready but never runs `check-terminado` shows one long open cycle. The marker is the remedy.

## 9. Criteria (drafted; promoted to `ACCEPTANCE.md` on acceptance)

Each criterion is deterministic:

- times come from the `_PROF_CLOCK` seam or from fixture lines;
- counts are exact;
- concurrency is a fixture file, never a race.

| AC | Statement |
|---|---|
| AC-PROF-01 | One writer call, one reader call and one argparse refusal each append exactly one `call` line with every field of §3 (`cmd: null` for the refusal). The first call also creates `.uscha/`, and the second does not call `mkdir` (the `os.mkdir` attribute is counted). The append count per call is exactly 1 (the low-level write is counted in-process) |
| AC-PROF-02 | Over a set of commands that exit 0, 1 and 2 and include a refusal, run on byte-identical fixture copies with `USCHA_PROFILE=0` and with profiling on: stdout, stderr and the exit code are byte-identical. The set holds only commands whose output carries no clock value; the proof is two unprofiled runs giving identical output. The ledgers are equal once the clock fields (`at`, `*_at`, and the integrity field over them) are normalised |
| AC-PROF-03 | With `.uscha` a regular file (so `mkdir` fails), and separately with the append monkeypatched to raise `OSError`: the command's stdout, stderr and exit code equal the unprofiled run, and there is no traceback |
| AC-PROF-04 | With `USCHA_PROFILE=0` no `.uscha/` is created. Calls in a directory with neither `uscha.config.json` nor the ledger create nothing either |
| AC-PROF-05 | `phase`, `readiness` (no `--record`), `converged` and `check-terminado` with profiling on leave the ledger's bytes and `mtime_ns` unchanged and create no `QA-LEDGER.json.lock` |
| AC-PROF-06 | A `readiness` run under the suite's git-counting `subprocess.run` spy records `n.git` equal to the spy's count. The spy's count is the same with profiling on and off. After `main()` returns, `subprocess.run`, `os.walk`, `glob.glob` and `os.listdir` are the same objects as before |
| AC-PROF-07 | With a scripted clock (each read advances a fixed step) and an in-process `log-step`: each `ns` value equals step × the number of charged intervals, `other = wall_ns − Σns ≥ 0`, and a synthetic nested span (a `glob.glob` called inside a hooked `_load`) is charged to `walk` only. `startup` is `null` in-process and non-null through the shim |
| AC-PROF-08 | `test-run` on a fixture whose declared command is held on a handshake: `n.tests = 1`, `ns.tests` covers the `_run_declared` interval under the scripted clock, and the command's own engine time lands in the other categories |
| AC-PROF-09 | On a git repo whose `.gitignore` does not list `.uscha/`, after profiled calls: the `check-terminado` exit code, `origin.dirty`, the review tree stamp and the fast-path untracked count all equal their values with `USCHA_PROFILE=0`. `_review_exclusions` names `.uscha/`. A generated `.gitignore` lists `.uscha/`, and an existing one stays byte-identical. `doctor` prints the advisory line and its exit code is unchanged |
| AC-PROF-10 | The derived rule over FIXTURES §2 rows D-1..D-8: basic, repeated seals, never sealed, readers before the first writer, `init` reopening, the phase going back without a seal, a writer command that wrote nothing (no opener), and `phase --require pr-ready` exit 0 not closing a multi-repo cycle |
| AC-PROF-11 | Markers over rows M-1..M-5: span, no end, overlapping starts, unmatched end, a derived cycle cut by a marker |
| AC-PROF-12 | Over rows C-1..C-5, with exact integers: `W = busy + outside + wait`, `overlap = Σcalls − busy` for nested and concurrent calls, a clamped clock step counted, and the threshold from the flag, then the config, then the default |
| AC-PROF-13 | Rotation: a log at or above 5 MB is renamed to `.1` before the append. `profile` reads `.1` then the current file. A cycle that begins at the first line of `.1` is flagged `possibly_truncated`. A cycle id is stable before and after a rotation that keeps it |
| AC-PROF-14 | A fixture with a torn line, a non-JSON line and a line with `v: 2`: all three are skipped and counted as `unreadable_lines: 3`, the report completes, and the exit code is 0 |
| AC-PROF-15 | `profile --last` prints the §5 rows and the top 5 subcommands by engine time (calls, total, the slowest call, the dominant category). `--json` carries the same numbers under the schema in FIXTURES §3. With no log, it exits 2 with `no profile data` (`{"status":"no-data"}` with `--json`) |
| AC-PROF-16 | Both `uscha-status/SKILL.md` copies instruct `profile --last --json`, name `no profile data` for the absent case, and carry the amended contract sentence (the one engine read allowed). The two copies are byte-identical |
| AC-PROF-17 | `cycle start F` and `cycle end F` each append exactly one `kind: cycle` line and no `call` line, leave the ledger's bytes identical, print one line and exit 0. An invalid `F` exits 2 and writes nothing |
| AC-PROF-18 | A `log-step ... --note "<sentinel>"` and an escalation command with `--human` leave no trace of their argument values in the log: only the §3 fields are written |
| AC-PROF-19 | With profiling on, `dashboard --json`, `top --json`, `profile --last` and `cycle start F` append no `call` line, and `cycle` appends only its marker line. `phase` and `pr-gate` in the same run each append one `call` line (FIXTURES R-19) |

## 10. Size estimate

| Piece | Engine lines (one copy; the twin is byte-identical) |
|---|---|
| Profiler core: the seam, the stack, five stdlib wrappers, four engine hooks, the line builder, the writer, rotation | ~170 |
| `main()` wrap and the shim stamp | ~25 (+3 per shim) |
| Footprint predicate, `_review_exclusions`, `doctor` advice | ~20 |
| `cycle` subcommand | ~45 |
| `profile`: the reader, the cycle rule, markers, interval union, gaps, the table, the JSON, top 5 | ~230 |
| argparse | ~30 |
| `install-uscha.py` `gitignore_bytes` | ~2 |
| **Total** | **~520** |

**Tests: about 650 lines.** One new smoke unit with its own temp dirs and sidecar. It holds about
40 fixture logs written as heredoc Python, plus in-process clock-seam cases. The heredocs must
follow the bash 3.2 rules: no `${`, no backtick, no quote in a bracket expression. This SPEC does
not count the docs (the ES/EN twins, the README, both `SKILL.md` copies, the CHANGELOG).

**Risk to the estimate.** Profiling is on by default across the existing suite. Any check that
reads `git status` directly in a fixture repo, rather than through the engine, will now see an
untracked `.uscha/`. Those checks need the footprint rule too, or `USCHA_PROFILE=0`. They have not
been counted yet, so the test figure is a floor.

## 11. Owner follow-ups (decided 2026-11-26)

- **Q-A.** Observers (`dashboard`, `top`, `profile`, `cycle`) append no call line (§3, AC-PROF-19).
- **Q-B.** Only the seal closes a derived cycle (§4). `phase --require pr-ready` does not.
- **Q-C.** The criteria prefix is `AC-PROF`.
