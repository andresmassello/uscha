# FIXTURES -- built-in profiler (governed by ADR-067)

> **Status: Accepted (to ship as 2.20.0).** These are the scenarios for the RED cases. Each
> row feeds one criterion `AC-PROF-nn` from `SPEC.md` §9. The criteria are promoted to
> `ACCEPTANCE.md` on acceptance. Where a later suite differs from a row, the suite is the authority.

Each row is a concrete scenario: input (log lines, config, tree), then commands, then the
expected engine output and exit code.

- **Determinism.** No row compares against a real clock.
  - Recorder rows replace `_PROF_CLOCK` in-process with a scripted sequence: each read returns the
    previous value plus `STEP = 1_000_000` ns.
  - Aggregator rows are hand-written JSONL with fixed `t0` and `wall_ns`.
  - Concurrency is a fixture file, never a race.
- **Generic names only.** Repos are `backend-api` and `mobile-app`. Features are `rate-limit` and
  `export-csv` (repo rule 4).
- **Notation.**
  - `Q` = `python qa_ledger.py`.
  - `L(cmd, t0, wall, exit[, req])` = one `call` line for `QA-LEDGER.json` with the remaining
    fields defaulted (`ns` all 0, `n` all 0, except that a writer that succeeded (`review-start`,
    `log-step`, `init`, `test-run`) carries `n.ledger_save = 1`, so it is an opener).
  - `MK(op, feature, t0)` = one `cycle` marker line.
  - Times are in seconds in the tables; the files hold nanoseconds.

**Common base (`base-pr`).**

- `uscha.config.json`: one repo, `backend-api`, at `.`, type `python`, with `test_command`
  `[python, suite.py]`.
- `ACCEPTANCE.md` with one criterion.
- A `.gitignore` that does NOT list `.uscha/`. It stands for a project older than 2.20.0.
- `Q init`, then one commit.

---

## 1. Recorder (AC-PROF-01..09, 17..19)

| ID | Kind | Setup → commands | Expected |
|---|---|---|---|
| R-01 | **RED** | `base-pr`; `Q log-step ...`; `Q phase --repo backend-api`; `Q no-such-command` | `.uscha/profile.jsonl` holds 3 lines, `kind: call`, in that order. The fields are those of SPEC §3. The third line has `cmd: null` and `exit: 2`. `os.mkdir` was counted once on the first call and 0 times after. The low-level write was counted once per call (AC-PROF-01) |
| R-02 | **RED** | two byte-identical copies of `base-pr`. Run the same sequence in each, with `USCHA_PROFILE=0` and unset: `review-start`, `log-step`, `phase --require pr-ready` (exit 1), `check-terminado` (exit 1 or 2), `log-step` with a missing `--repo` (refusal, exit 2). Each command is first run twice unprofiled, and is kept only if its output is identical across those two runs (no clock value in it) | for each kept command, stdout, stderr and the exit code are byte-identical across the copies. The final ledgers are equal once `at`, `*_at` and the integrity field are normalised (AC-PROF-02) |
| R-03a | RED | `base-pr`; create a regular FILE named `.uscha`; `Q log-step ...` | stdout, stderr and the exit code equal the R-02 unprofiled run. No traceback. `.uscha` is still the same file (AC-PROF-03) |
| R-03b | RED | in-process: patch the profiler's low-level write to raise `OSError(28)` | same as R-03a (AC-PROF-03) |
| R-04a | RED | `base-pr`; `USCHA_PROFILE=0 Q log-step ...` | no `.uscha/` (AC-PROF-04) |
| R-04b | RED | an empty temp dir; `Q spec-check --spec x.md` (exits 2) | no `.uscha/` in that dir, because it holds neither `uscha.config.json` nor the ledger (AC-PROF-04) |
| R-05 | RED | `base-pr` after one `test-run`; record the ledger's sha256 and `mtime_ns`; `Q phase`, `Q readiness`, `Q converged`, `Q check-terminado` | the ledger's sha256 and `mtime_ns` are unchanged. `QA-LEDGER.json.lock` does not exist if it did not exist before. Four lines were appended (AC-PROF-05) |
| R-06 | RED | in-process: the suite's git-counting spy (`smoke-engine.sh` ~25976) installed; `mod.main(["readiness", ...])` once with profiling on and once with `USCHA_PROFILE=0` | the spy counts are equal across the two runs. The line's `n.git` equals that count. After each `main()`, the stdlib attributes (including `os.scandir`) are the same objects as before (`is`) (AC-PROF-06) |
| R-07a | RED | in-process, scripted clock; `mod.main(["log-step", ...])` | every `ns[k]` is a multiple of `STEP`, and `wall_ns − Σ ns ≥ 0`. `startup` is `null`. The same values on a second identical run (AC-PROF-07) |
| R-07b | RED | in-process, scripted clock; a test-only command body that calls a hooked `_load` which calls `glob.glob` once | `n.walk = 1`, `n.ledger_load = 1`. The `glob` interval is charged to `walk` and NOT also to `ledger_load`: `ns.ledger_load` excludes it (AC-PROF-07) |
| R-07c | RED | through the shim: `python qa_ledger.py phase ...` | `startup` is non-null and `≥ 0`; no time value is asserted (AC-PROF-07) |
| R-08 | RED | `base-pr`; `suite.py` writes `started`, waits for `go`, then writes `reports/junit/TEST-a.xml`; in-process `test-run` with the scripted clock; create `go` | `n.tests = 1`, and `ns.tests` equals the clock reads elapsed inside `_run_declared`. Its git reads land in `git`. The ledger's `TR-1` is unchanged from an unprofiled run (AC-PROF-08) |
| R-09 | RED | `base-pr` (its `.gitignore` lacks `.uscha/`); one profiled `log-step` so `.uscha/profile.jsonl` exists untracked; then `Q check-terminado`, `Q snapshot`, `Q review-start`, `Q fastpath-eval` | the `check-terminado` exit code, the snapshot's `origin.dirty`, the review's tree stamp and the fast-path untracked count are each equal to a twin run with `USCHA_PROFILE=0`. `_review_exclusions` lists `.uscha/`. `install-uscha.py init` on a python repo with no `.gitignore` writes `.uscha/`, and one with an existing `.gitignore` leaves it byte-identical. `Q doctor` prints the `.uscha/` advisory, with the same exit code as without `.uscha/` (AC-PROF-09) |
| R-17a | RED | `base-pr`; record the ledger's sha256; `Q cycle start rate-limit`; `Q cycle end rate-limit` | exactly 2 lines, both `kind: cycle`, and no `call` line. The ledger's sha256 is unchanged. Each command prints one line and exits 0 (AC-PROF-17) |
| R-17b | RED | `Q cycle start "rate limit!"` | exit 2, naming `^[A-Za-z0-9._-]{1,64}$`. Nothing is appended (AC-PROF-17) |
| R-18 | RED | `Q log-step ... --note "SENTINEL-7f3a"`; `Q escalate ... --note "SENTINEL-9b2c"`; then a human-act command with `--human SENTINEL-HUMAN` | the log bytes contain none of the three sentinels. Each line's keys are exactly the SPEC §3 set (AC-PROF-18) |
| R-19 | **RED** | `base-pr`; count the lines; `Q dashboard --json`, `Q top --json`, `Q profile --last`, `Q cycle start rate-limit`; then `Q phase --repo backend-api` and `Q pr-gate --cwd .` | the observers add 0 `call` lines, and `cycle` adds exactly 1 `kind: cycle` line. `phase` and `pr-gate` add one `call` line each. Every command's output equals its `USCHA_PROFILE=0` twin (AC-PROF-19) |

| R-19b | RED | the same repo; `Q profile --bogus`, `Q cycle badop`, `Q dashboard --bogus`, `Q top --bogus` | each is refused by argparse and appends nothing (AC-PROF-19) |
| R-09b | RED | a fresh git repo with NO `.gitignore`: `Q init` (profiling off), commit, then a profiled `Q phase` | `git status --porcelain` is empty, `git add -A` stages nothing, and `.uscha/.gitignore` holds `*`. With that file removed, `doctor` advises once and the tree measurements still do not move (AC-PROF-09) |

## 2. Cycles (aggregator, pure; AC-PROF-10..13)

Each row is a hand-written `.uscha/profile.jsonl`, read with `Q profile --json` (default `T` =
600 s unless stated). Abbreviations: `LS` = `log-step` (an opener), `RS` = `review-start` (an
opener), `PH` = `phase` (a reader), `CT` = `check-terminado` (the only closer), `PR` = `phase`
with `req=pr-ready` (a reader: it never closes a cycle).

| ID | Kind | Lines (t0, wall, exit) | Expected |
|---|---|---|---|
| D-1 | basic | `PH(0,1,0)`, `RS(10,1,0)`, `LS(20,2,0)`, `CT(30,1,0)` | `PH` is between cycles. Cycle 1 runs `[10, 31]`, `W = 21`, sealed (AC-PROF-10) |
| D-2 | repeated seals | `RS(0,1,0)`, `CT(10,1,0)`, `PH(12,1,0)`, `CT(20,1,0)`, `CT(30,1,0)`, `LS(40,1,0)` | Cycle 1 closes at the last seal, `[0, 31]`, and absorbs `PH`. Cycle 2 opens at 40 and is `open`. No empty cycle (AC-PROF-10) |
| D-3 | never sealed | `RS(0,1,0)`, `LS(100,1,0)`, `CT(200,1,1)` | one cycle, `open`. `CT` exit 1 is not a closer (AC-PROF-10) |
| D-4 | readers first | `PH(0,1,0)`, `PH(5,1,0)`, `RS(10,1,0)` | 2 lines between cycles. Cycle 1 opens at 10 (AC-PROF-10) |
| D-5 | `init` reopens | `RS(0,1,0)`, `LS(10,1,0)`, `init(20,1,0)`, `LS(30,1,0)` | cycle 1 runs `[0, 11]` and is `unsealed`. Cycle 2 opens at 20 with `init` and is `open` (AC-PROF-10) |
| D-7 | non-writing "writer" | `RS(0,1,0)`, `CT(10,1,0)`, then `readiness(20,1,0)` with `n.ledger_save = 0` (no `--record`), and `log-step(30,1,2)` refused, with `n.ledger_save = 0` | neither opens a cycle: both are between cycles, and cycle 1 stays `[0, 11]` (AC-PROF-10) |
| D-6 | phase goes back | `RS(0,1,0)`, `LS(10,1,0)`, `PR(20,1,0)`, `LS(30,1,0)` (the ledger was reset to `plan` by hand), `CT(40,1,0)` | one cycle `[0, 41]`, sealed. `PR` is not a closer, and the reset is invisible because the rule reads no ledger. A marker is the remedy (AC-PROF-10) |
| D-8 | multi-repo pr-ready | `RS(0,1,0)` repo `backend-api`; `PR(10,1,0)` repo `backend-api`; `LS(20,1,0)` repo `mobile-app`; `PR(30,1,0)` repo `mobile-app`; `LS(40,1,0)` | one cycle opened at 0, still `open`: neither `PR` closes it. `profile --last` shows `state: open` (AC-PROF-10) |
| M-1 | span | `MK(start,rate-limit,0)`, `RS(5,1,0)`, `CT(10,1,0)`, `LS(15,1,0)`, `MK(end,rate-limit,20)` | one cycle, `rate-limit`, `[0, 20]`. The seal inside the span does not split it (AC-PROF-11) |
| M-2 | no end | `MK(start,rate-limit,0)`, `LS(5,1,0)` | `rate-limit`, `open` (AC-PROF-11) |
| M-3 | overlapping starts | `MK(start,rate-limit,0)`, `LS(5,1,0)`, `MK(start,export-csv,10)`, `LS(15,1,0)`, `MK(end,rate-limit,20)`, `MK(end,export-csv,25)` | `rate-limit` `[0, 10]` with `closed_by_next_start`. `export-csv` `[10, 25]`. `unmatched_end: 1` (the `end rate-limit` at 20) (AC-PROF-11) |
| M-4 | unmatched end | `MK(end,export-csv,0)`, `RS(5,1,0)`, `CT(9,1,0)` | `unmatched_end: 1`. The derived cycle runs `[5, 10]` (AC-PROF-11) |
| M-5 | cut by marker | `RS(0,1,0)`, `LS(10,1,0)`, `MK(start,rate-limit,20)`, `LS(25,1,0)`, `MK(end,rate-limit,30)` | derived cycle `[0, 11]`, flagged `cut_by_marker`. `rate-limit` `[20, 30]` (AC-PROF-11) |
| C-1 | math | `RS(0,2,0)` with `ns.git = 1` and `n.git = 1`; `LS(5,1,0)`; `CT(1000,1,0)` | `W = 1001`, `busy = 4`, gaps `3` and `994`: `outside = 3`, `wait = 994` (> 600). The rows sum to 1001. `other` for `RS` is `1` (AC-PROF-12) |
| C-2 | nested | `test-run(0,100,0)` with `ns.tests = 90`; `LS(10,1,0)` (called by the test command); `CT(101,1,0)` | `LS` lies inside `test-run`, so `busy` is the length of `[0,100] ∪ [10,11] ∪ [101,102]`, which is 101. `Σcalls = 102`, `overlap = 1`, `outside = 1` (the gap from 100 to 101), `W = 102`. Rows: `tests 90`, `other 12`, `− overlap 1`, `outside 1`, total 102 (AC-PROF-12) |
| C-3 | concurrent slices | lines for `QA-LEDGER.json` and `QA-LEDGER.slice-a.json` interleaved in time | each ledger's cycles are computed on its own lines only. `--ledger QA-LEDGER.slice-a.json` selects the slice (AC-PROF-12) |
| C-4 | clock step | in file order: `RS(100,1,0)`, then `LS(50,1,0)`. `LS` completed later, but its end (51) is more than 1 s before `RS`'s end (101), so the wall clock stepped back | `clock_anomalies: 1`. After the sort by `t0`, `W = 51` (from 50 to 101), `busy = 2`, `outside = 49`, and no gap is negative (AC-PROF-12) |
| C-5 | threshold | C-1's lines; `--wait-threshold 20`, then `defaults.profile.wait_threshold_min: 1` in the config with no flag, then neither | 994 s is `wait` in all three cases. A 300 s gap reads `wait` at 1 min and `outside` at 10 min. The flag beats the config, and the config beats the default (AC-PROF-12) |
| O-1 | rotation | the recorder with a log pre-filled to exactly 5,242,880 bytes; one call | `profile.jsonl.1` holds the old bytes. `profile.jsonl` holds 1 line (AC-PROF-13) |
| O-2 | rotated mid-cycle | `.1` holds `PH(0,1,0)`, `RS(5,1,0)`, `LS(10,1,0)`; the current file holds `LS(20,1,0)`, `CT(30,1,0)` | one cycle `[5, 31]`, read across both files, and not flagged: it begins after the first line of `.1` (AC-PROF-13) |
| O-3 | start possibly rotated out | `.1` starts at `LS(10,1,0)` (an older generation, now dropped, held the cycle's `RS`); the current file holds `CT(30,1,0)` | the cycle begins at the first line of `.1`, so it is flagged `possibly_truncated`. A cycle that begins later in `.1` (O-2) is not flagged (AC-PROF-13) |
| O-4 | stable id | O-2's log; rotate again so `.1` holds the current file | the id of the cycle that is still visible is unchanged. Its positional index may change (AC-PROF-13) |
| O-5 | per-ledger first line | `.1` holds `PH(0,1,0)` for `QA-LEDGER.slice-a.json` first, then `LS(10,1,0)`; the current file holds `CT(30,1,0)` | the default ledger's cycle begins at the first line of `.1` that is ITS OWN, so it is flagged `possibly_truncated` (AC-PROF-13) |
| O-6 | rotation that cannot happen | the log at 5,242,880 bytes and `.1` a directory; one call | exit 0 and the line is appended to the current file (AC-PROF-13) |
| T-2 | corrupt values | `t0` = 10**30, a negative `ns` value, a non-integer `n` value, a negative `wall_ns` | four unreadable lines, no traceback, exit 0 (AC-PROF-14) |
| T-1 | torn lines | valid lines, plus `{"v":1,"kind":"call","t0":17` (torn), `garbage`, and `{"v":2,...}` | `unreadable_lines: 3`, the report completes, exit 0 (AC-PROF-14) |

## 3. Output (AC-PROF-15, 16)

`profile --last --json` emits one cycle, plus `unreadable_lines` and `clock_anomalies` at the top
level:

```json
{"status":"ok","threshold_s":600,"unreadable_lines":0,"clock_anomalies":0,
 "cycle":{"id":"QA-LEDGER.json@20261126T101500.000Z","index":1,"ledger":"QA-LEDGER.json",
          "feature":null,"state":"sealed","flags":[],"wall_s":1001.0,
          "rows":{"tests":0.0,"tools":0.0,"startup":0.0,"lock_wait":0.0,"ledger_load":0.0,
                  "ledger_save":0.0,"git":1.0,"walk":0.0,"other":3.0,"overlap":0.0,
                  "outside":3.0,"wait":994.0},
          "counts":{"calls":3,"git":1,"walk":0,"ledger_load":0,"ledger_save":0,"tests":0,"tools":0},
          "top":[{"cmd":"review-start","calls":1,"engine_s":2.0,"max_s":2.0,"dominant":"git"},
                 {"cmd":"check-terminado","calls":1,"engine_s":1.0,"max_s":1.0,"dominant":"other"},
                 {"cmd":"log-step","calls":1,"engine_s":1.0,"max_s":1.0,"dominant":"other"}]}}
```

- The identity `Σ rows − overlap == wall_s` holds exactly in integer nanoseconds and is rounded
  only for display.
- `profile --cycle N --json` emits the same object.
- `profile` without `--json` prints the rows as a table, labelled `other Python (remainder)`,
  `outside the engine (unattributed)` and `wait / human (> 10 min)`.

| ID | Kind | Setup → commands | Expected |
|---|---|---|---|
| P-1 | RED | C-1's log; `Q profile --last --json` | the object above. `rows` sum (minus `overlap`) to `wall_s` (AC-PROF-15) |
| P-2 | RED | a log with 7 subcommands; `Q profile --last` | the table shows exactly 5 `top` rows, ordered by `engine_s` descending, then by name (AC-PROF-15) |
| P-3 | RED | no `.uscha/`; `Q profile --last` and `Q profile --last --json` | both exit 2. The text output prints `no profile data (.uscha/profile.jsonl absent)`. The JSON output is `{"status":"no-data",...}` (AC-PROF-15) |
| S-1 | text | both `uscha-status/SKILL.md` copies | each contains `profile --last --json` and `no profile data`. The Contract names that one engine read as the only allowed one. The two files are byte-identical (AC-PROF-16) |
