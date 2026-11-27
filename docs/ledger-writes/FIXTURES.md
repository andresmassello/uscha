# FIXTURES -- ledger writes (governed by ADR-065 and ADR-066)

> **Status: shipped in 2.19.0.** The scenarios of the RED cases. Each row feeds one criterion
> (`AC-LK-nn`, `AC-BR-nn`) of `ACCEPTANCE.md`, measured by smoke T187 and T188. Where the suite
> differs from a row (an independent lock holder instead of the engine helper, an in-process helper
> for LK-10), the suite is the authority.

Concrete scenarios: input (config / ledger / tree) → commands → expected engine output and exit
code.

- **Determinism.** Every row is deterministic. A long command's external process waits on a
  **handshake file** the harness creates. Lock contention is created by a harness process that
  signals "held" through a file. OS failures are **in-process monkeypatches**. No row depends on a
  sleep or a race won by timing.
- **Generic names only.** All repos are generic (`backend-api`, repo rule 4).
- **Real repos.** Every fixture is a temp git repo the ENGINE drives, like the design study's
  `repro.py`.
- **Notation.** `Q` = `python qa_ledger.py`.

**Common base (`base-lk`).**

- `uscha.config.json`: one repo `backend-api` at `.`, type `python`, with `test_command` a JSON
  list `[python, suite.py]`.
- `ACCEPTANCE.md` with one criterion.
- A `.gitignore` that ignores the handshake files.
- `Q init`, then one commit.
- `suite.py` writes `started`, waits until `go` exists, then writes `reports/junit/TEST-a.xml`
  (the study's `SUITE_A`).

**`hold(cmd)`.** A harness subprocess that takes the ledger lock through the engine's own lock
helper, records `{pid, command}`, writes `held`, and waits for `release`.

---

## 1. ADR-065 -- concurrent writers

| ID | Kind | Setup → commands | Expected |
|---|---|---|---|
| LK-01 | **RED (field)** | `base-lk`; start `Q test-run --repo backend-api` in the background; wait for `started`; run `review-start` and `log-step --review RV-i` for i = 1..3; create `go`; wait for test-run | each of the six calls exits 0 while the run is held (the lock is free during the external process); after: 3 reviews, 3 `qa-step` iterations, `TR-1`, one snapshot step; the steps are 1..4 with no repeat (three `qa-step`, then the snapshot as step 4; `review-start` adds no step) (2.18.3: `reviews=0 qa-steps=0`, step 1 reused) (AC-LK-01) |
| LK-02 | RED | `base-lk` with a suite keyed by an argument file; start two `test-run` (A, B), both held on their own `go-A` / `go-B`; release A, wait; release B, wait | `TR-1` and `TR-2` both recorded, distinct; two snapshot steps with distinct `n`; A's records survive B's save (2.18.3: B's save drops A's run) (AC-LK-02) |
| LK-03 | RED | `base-lk` with a suite that runs `Q review-start ...` and `Q log-step ... --review RV-1` on the SAME ledger before writing its report; default timeout | the nested calls exit 0 at once (no wait line); `test-run` exits 0; `RV-1` and its step are in the ledger after the run's save (AC-LK-03) |
| LK-04 | RED | `hold(log-step)`; `USCHA_LEDGER_LOCK_TIMEOUT=0 Q log-step ...`; then `release`; the same call again | first call exits 2, names `pid <holder>` and `log-step`, ledger bytes identical (sha256 before/after); after release, exit 0 (AC-LK-04) |
| LK-05 | RED | `hold(review-start)`; kill the holder without cleanup (`taskkill /F /PID`, `kill -9`); `USCHA_LEDGER_LOCK_TIMEOUT=0 Q review-start ...` | exit 0 at once; the lock file still exists (never deleted) (AC-LK-05) |
| LK-06 | RED | in-process: load the engine, run `review-start` with `_save` wrapped so that, just before it, a helper rewrites the ledger with different valid content (a correct integrity field, as an old engine writes) | `_save` refuses, exit 2, the message names a writer outside the lock protocol; the file holds the helper's bytes, not the command's (AC-LK-06) |
| LK-07a | RED | in-process: `os.replace` patched to raise `PermissionError(13)` with `winerror = 32` twice, then succeed | the command exits 0; replace was called 3 times; no `*.tmp` left beside the ledger (AC-LK-07) |
| LK-07b | RED | in-process: `os.replace` always raises winerror 32; the retry clock patched to run out at once | exit 2 naming "a reader holds QA-LEDGER.json open (winerror 32)"; no `*.tmp` left; ledger bytes identical (AC-LK-07) |
| LK-07c | RED | in-process: two `_save` calls with `mkstemp` observed | two distinct tmp names, neither equal to `QA-LEDGER.json.tmp` (AC-LK-07) |
| LK-08 | RED | in-process: call `_save(ledger, data)` with no lock held | raises naming the command; ledger bytes identical (AC-LK-08) |
| LK-09 | hygiene | `install-uscha.py init` on a python repo with no `.gitignore`; on one with an existing `.gitignore`; `_review_exclusions` on a repo with the lock file present; this repo's `.gitignore`; a `review-start` before and after creating the lock file | the generated file lists the three patterns; the existing one is byte-identical; the exclusions contain the lock, a tmp and a recovery path; this repo's `.gitignore` carries them; the review tree stamp is equal before and after (AC-LK-09) |
| LK-10 | RED | `base-lk`; held `test-run`; during the run a helper takes the lock with the engine's helper, removes `repos["backend-api"]` from the ledger and saves through `_save`; create `go` | `test-run` exits 2 naming the unknown repo; no `TR` record and no snapshot step land; `QA-LEDGER.json.recovery-test-run-*.json` exists with the computed run (command, exit code, born reports, no id) (AC-LK-10) |
| LK-11 | RED | `base-lk`; held `test-run` with `USCHA_LEDGER_LOCK_TIMEOUT=0`; `hold(log-step)`; create `go` | `test-run` exits 2 naming the holder and the recovery file; ledger bytes identical; the recovery file holds the record with no `TR` id and no step `n` (AC-LK-11) |
| LK-12 | advisory | `Q doctor` on a project with no outdated install, and with an outdated install root carrying a 2.18.3 marker (ADR-045) | one line stating that engines at 2.18.3 or older take no lock; with the outdated install, it names the root; exit code equal in both (AC-LK-12) |

## 2. ADR-066 -- the born rule

**Common base (`base-br`).**

- One repo, as `base-lk`.
- `suite.py` reads `mode`, deletes `reports/junit/*` (a clean build), writes `TEST-green.xml` with
  fixed bytes, then sets an explicit `mtime_ns` on every report it wrote with `os.utime`: the value
  read from `stamp`, a file the harness changes before each run. Every recreate therefore differs in
  `mtime_ns` by construction, with no dependence on the filesystem's tick or its inode reuse, so a
  row means the same on NTFS, ext and APFS. No hard link is kept.
- In `red` mode it also writes a failing `TEST-flaky.xml` and exits 1; in `green` mode it writes a
  passing `TEST-flaky.xml` (the study's `SUITE_B`).

| ID | Kind | Setup → commands | Expected |
|---|---|---|---|
| BR-01 | **RED (field B1)** | `mode=red`; `Q test-run`; `mode=green`, new `stamp`; `Q test-run`; `Q check-terminado` | `TR-2.reports` holds both files (`unchanged` empty); the last snapshot stamps `TEST-green.xml` with `TR-2`; `check-terminado` prints no "the test command exited 1 while its reports read green" line (2.18.3, measured: stamped `TR-1`, and that line naming `run TR-1`) (AC-BR-01) |
| BR-02 | **RED (field B2)** | `mode=green`; run `suite.py` by hand (outside the engine); new `stamp`; `Q test-run` | `PASSED`, exit 0, both files born (2.18.3: `NO_REPORT` exit 2, both `unchanged`) (AC-BR-02) |
| BR-03 | guard | after BR-02, declare a no-op command (`[python, -c, pass]`); `Q test-run` | `NO_REPORT`, exit 2, both files `unchanged` -- the protection AC-GI-10 exists for (AC-BR-03) |
| BR-04 | guard | after BR-02, `os.utime` both reports ten days into the future BEFORE the run, nothing else; the no-op command; `Q test-run` | `NO_REPORT`, exit 2, both `unchanged`: the before/after stat is equal, no clock is read (AC-BR-04) |
| BR-05 | RED | a command that rewrites `TEST-green.xml` in place (`open(..., "w")`) with identical bytes, then `os.utime`s it to a different `mtime_ns` | `PASSED`, exit 0, the file born; AC-GI-10's second run reads the same (AC-BR-05) |
| BR-06a | limit | a command that rewrites in place with identical bytes and restores the old `mtime_ns` | `unchanged`, `NO_REPORT` exit 2; the message names cleaning the report directory (AC-BR-06) |
| BR-06b | limit | in-process: `os.stat` patched so `st_ino` reads 0; a command that deletes and recreates identical bytes and restores the old `mtime_ns` | `unchanged`, `NO_REPORT`: with no id and an equal mtime the rule falls back to bytes (AC-BR-06) |
| BR-07 | upgrade | a `mode=green` run (`TR-1`, exit 0); then a command that rewrites the green reports byte-identical (new `stamp`) and exits 1 | the gate reports `TR-2`'s exit 1 (2.18.3: the unchanged files resolve to `TR-1`, green) (the upgrade criterion) |
