# SPEC -- ledger writes (governed by ADR-065 and ADR-066)

> **Status: Accepted, shipped in 2.19.0.** Both ADRs were decided by the owner (2026-11-26). The
> criteria (`AC-LK-01..12`, `AC-BR-01..07`) are in `ACCEPTANCE.md` and measured by smoke T187 and
> T188; the text below is the design they implement, and the engine is the authority where a
> sentence reads differently (repo rule 2).

> **Placement.** Two ADRs for one release, so the narrative SPEC and the FIXTURES live in
> `docs/ledger-writes/` while the ADRs were `Proposed` (repo rule 8; `docs/gate-integrity/` is the
> model). Line references are `uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py` at
> v2.18.3 (11664ee), the engine the study measured; the `uscha-kit/skills/` twin is byte-identical.

---

## 1. The problem, with evidence

Two field findings from one project (Windows), both reproduced deterministically by the design
study. The study's evidence:

- `repro.py`: cases A, B1 and B2, driven by handshake files, never sleeps;
- `out-a.txt`, `out-b.txt`: the outputs of those runs;
- `oslock.py`, `winreplace.py`, `statsig.py`: OS probes;
- `mutations.txt`: every command that calls `_save`.

These files are scratch material and are not committed. The facts below are copied from their
output.

### 1.1 Concurrent writers lose records (ADR-065)

- **Lost update, measured.** While `test-run`'s command was held on a handshake, three
  `review-start` and three `log-step` all exited 0 (`reviews=3 qa-steps=3 step_counter=3`). After
  the run: `reviews=0 qa-steps=0 step_counter=1`, and step 1, a `qa-step` before the run, is now
  the `snapshot`.
- **Why.** `cmd_test_run` (4167) loads at 4172, runs at 4194, and saves the loaded copy at 4228
  and again at 4233. Every saving command does the same with a shorter window: 34 commands call
  `_save` (`mutations.txt`), and none takes a lock.
- **`os.replace` on Windows.** With a reader holding the target open, the replace fails with
  `PermissionError` errno 13, winerror 5 (`winreplace.py`, re-run for this SPEC). `_save` (202)
  does not retry.
- **One shared tmp.** `_save` writes `path + ".tmp"` (206) for every writer.
- **Ids from the copy.** `TR-n` is max + 1 over the loaded runs (4215), the step is
  `step_counter + 1` (4230), and the review id is `len + 1`.
- **The claim nothing enforces.** The paper's "single-writer by design" (`uscha-paper.tex` ~884,
  `.html` ~877). ADR-055 lists "a concurrent writer during the run window" as out of scope.

### 1.2 A regenerated report reads "unchanged" (ADR-066)

- **B1.** `TR-1` exit 1, both reports born. `TR-2` exit 0, `TEST-green.xml` `unchanged`. The
  snapshot then stamps `TEST-green.xml` with `TR-1`: `_Witness.run_for` (2918) returns the newest
  run whose record has those bytes, and that run exited 1. `check-terminado` on that fixture prints
  "the test command exited 1 while its reports read green -- the reports do not explain the failure
  (run TR-1)" (3022).
- **B2.** Reports present before the first run, same bytes. `test-run` exits 2 `NO_REPORT`, both
  files `unchanged`.
- **What changes on recreate** (500 repetitions each, measured for this SPEC):

  | change | NTFS, Python 3.8.20 and 3.13.12 | ext family (WSL 2) |
  |---|---|---|
  | delete + recreate: `st_ino` changed | 500/500 | 0/500 |
  | in-place rewrite: `st_ino` kept | 500/500 | -- |

  `mtime_ns` moves with any write (subject to the filesystem's tick). The creation time on Windows
  is tunneled, so it is never read.

## 2. ADR-065 -- the write protocol

### 2.1 The lock

| Question | Alternatives | Chosen and why |
|---|---|---|
| What locks | (a) `O_EXCL` lock file; (b) OS advisory lock on a sidecar; (c) lock the ledger itself | ● (b). (a) is stale after a crash. (c) collides with `os.replace`, which swaps the file the lock is on. (b): the kernel releases it when the holder dies, measured on Windows (`oslock.py`, and the high-offset probe for this SPEC). |
| Which byte | byte 0; a high offset | ● high offset (`0x7FFFFFF0`) on Windows, so the holder info at offset 0 stays readable by a waiter. Measured: readable while locked. POSIX `flock` locks the whole file and reading is unaffected. |
| The file's lifetime | delete on release; permanent | ● permanent: deleting it races the next holder. It is git-ignored and review-excluded. |
| Holder info | none; `{pid, command, since}` at offset 0 | ● the second, for the waiting message and the timeout refusal. It is advisory text: a dead holder's info stays until the next holder overwrites it, and the lock, not the text, is the truth. |

### 2.2 Who takes it, and for how long

```
short writer (29 of the 34 saving commands; readiness locks only with --record)
  main(): acquire --------------------------------------------- release
            load  validate  allocate  append  _save

long writer (test-run, cleanroom, model-check --run, corpus-run, bootstrap-oracle)
  phase A (no lock): load  validate  resolve  RUN EXTERNAL PROCESS (minutes)
  phase B:           acquire -- reload  re-derive  re-validate  allocate  append  _save(s) -- release
                     |
                     +-- cannot acquire in time / re-validation fails:
                         computed record -> <ledger>.recovery-<command>-<stamp>-<pid>.json, exit 2

reader (phase, readiness, dashboard, converged, top --json, statusline, PR hook): no lock
```

- **Wait budget.** `USCHA_LEDGER_LOCK_TIMEOUT` (seconds, default 120, `0` = fail fast) is read
  once per command. Waiting prints one line on stderr: `waiting for QA-LEDGER.json -- held by
  pid N (cmd) since T`.
- **Timeout.** A short command exits 2: `[qa_ledger] QA-LEDGER.json is held by pid N (cmd) since
  T -- nothing written (USCHA_LEDGER_LOCK_TIMEOUT=S)`.
- **Phase B, step by step.**
  - It reloads with `_load` (fresh integrity check and fresh raw sha256).
  - It re-derives what the record depends on: `_repo_node`, `_scope_entry` and the witness, so
    `run`, the provenance and `tests.provenance` are computed against the fresh ledger.
  - It re-runs the validations.
  - It allocates `TR-n` and every step `n` from the fresh copy.
  - It runs `_tier_touch` and `_snapshot` on the fresh ledger.
- **Why ids are allocated only in phase B.** The recovery record carries none: no id is ever
  promised outside the lock.

### 2.3 `_save`

1. **Lock.** Assert the process holds the lock, else raise naming the command (an engine bug,
   never a user state).
2. **Save check.** Compare `sha256(raw bytes on disk)` with the value recorded at this process's
   last `_load` or `_save`. For a ledger absent at load, it must still be absent. On a mismatch,
   refuse: `[qa_ledger] QA-LEDGER.json changed outside the lock protocol since this command loaded
   it (an engine at 2.18.3 or older, or a hand edit) -- nothing written; the file on disk is
   kept`. Exit 2.
3. **Write.** `mkstemp(dir=<ledger dir>, prefix=<ledger name>., suffix=.tmp)`, then write. `fsync`
   is optional.
4. **Replace.** `os.replace(tmp, ledger)`, retried on `PermissionError` with winerror 5 or 32 for
   about 5 s. Past the budget: remove the tmp, leave the ledger, refuse naming "a reader holds
   QA-LEDGER.json open (winerror N)", exit 2.
5. **Record.** Store the new raw sha256 as this process's baseline, (`test-run` lands in one save at 2.19.0; a baseline is still refreshed by every save).

### 2.4 Hygiene and the residual

- **`.gitignore`.** The one `uscha init` generates lists `QA-LEDGER*.json.lock`,
  `QA-LEDGER*.json.*.tmp` and `QA-LEDGER*.json.recovery-*`. An existing one is never touched
  (ADR-049); `doctor` advises when the lock is not ignored.
- **Review exclusions.** `_review_exclusions` (3278) adds the same three for the ledger beside it.
- **This repo's `.gitignore`.** It carries them in the change that ships the engine.
- **`doctor`.** An advisory line: engines at 2.18.3 or older take no lock, so protection is
  complete only when every writer is current. It names any outdated install it detects (ADR-045).
  The exit code is unchanged.

### 2.5 Considered and rejected

| Option | Why not |
|---|---|
| (i) one lock for the whole command | Reviews block for minutes; a test command that calls the engine deadlocks (model: 48 states). |
| (ii) compare-and-swap only | The run's save is refused whenever a review landed during it: minutes of test run thrown away (model: `ci-cas-only-refuses`). Kept as the save check. |
| (iii) a transaction refactor of the 34 saving commands | An estimated 1,000 to 1,500 changed lines across working commands. |
| (iv) enforce single-writer | The field runs parallel reviews. `USCHA_LEDGER_LOCK_TIMEOUT=0` gives the strict behaviour on demand. |
| (v) an `O_EXCL` lock file | Stale after a crash (model: deadlock at 243 states without a timeout). |

## 3. ADR-066 -- the born rule

| Question | Alternatives | Chosen and why |
|---|---|---|
| When is an unchanged-bytes report born | never (ADR-055); file id changed (rule 2); file id or `mtime_ns` changed (rule 1); attribute to the newest run (rule 3); mtime newer than the run start | ● rule 1 (owner, 2026-11-26). Every value is the file's OWN stat, before the run against after it: no clock is compared. Rule 2 leaves ext unfixed (inode reused 500/500); rule 3 launders old bytes; mtime-vs-run-start is the clock comparison gate-integrity rejected and stays rejected. |
| Gate-integrity's "forgeable by `touch`" | -- | A `touch` before the run is part of the "before" picture. A write during the run window was already possible by changing a byte (ADR-055 §6). Only a comparison against the window was forgeable, and that is not made. |
| A filesystem with no file id (`st_ino == 0`) | treat as changed; skip the id | ● skip the id: bytes and `mtime_ns` still decide. |
| Coarse mtime plus a reused id (FAT 2 s, HFS+ 1 s, some SMB/NFS); a writer that restores mtime | hide; name | ● name: they read `unchanged` (fail closed), and the `NO_REPORT` message names the workaround (clean the report directory). |
| AC-GI-10's identical in-place rewrite | keep NO_REPORT; amend | ● amend: it reads born (`PASSED`, exit 0). Its protection, a no-op command reading NO_REPORT, becomes AC-BR-03. |

The change, in `cmd_test_run`'s loop (4198-4203): a report is born iff `rel not in before`, or
`before[rel].sha != sha`, or `before[rel].ino and ino and before[rel].ino != ino`, or
`before[rel].mtime_ns != mtime_ns`.

`_witness_inventory` (2762) returns `(kind, sha256, st_ino, mtime_ns)`. Every other caller reads
only `kind` and `sha256`, so it is unaffected; `_review_exclusions` reads only the keys.

**Upgrade behaviour.** A deterministic re-run moves from `NO_REPORT` exit 2 to `PASSED` exit 0. One
latent false green flips to red: a latest run that exited non-zero but rewrote green reports
byte-identical hides today behind an older exit-0 run; after the fix the gate reports it.

## 4. Criteria

The AC-LK and AC-BR lists are in `ACCEPTANCE.md` (and in ADR-065 and ADR-066, *Verification*). The
scenarios that feed them are in `FIXTURES.md`. Each AC-LK tooth of the model (`models/README.md`) names the case that
replays it.

## 5. What remains trusted

- **Engines at 2.18.3 or older** writing the same ledger (ADR-065 decision 6).
- **Network filesystems,** where an advisory lock may not be honoured.
- **Coarse mtime with a reused file id,** or a writer that restores mtime: a same-bytes rewrite reads
  `NO_REPORT`, fail-closed (ADR-066).
- **The recovery file** is evidence for a human. Nothing re-ingests it.
