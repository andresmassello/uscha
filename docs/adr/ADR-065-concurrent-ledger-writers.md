---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/install-uscha.py
  - .gitignore
  - docs/paper/uscha-paper.tex
  - docs/paper/uscha-paper.html
model: required
model_manifest: docs/ledger-writes/models/models.json
---
# ADR-065: Concurrent writers on QA-LEDGER.json -- an OS lock around every write, and a long command writes only what it reloads under it

## Status: Accepted (to ship as 2.19.0) — decided by the owner on 2026-11-26 from a design study.

Decided by the owner on 2026-11-26 from a design study that reproduced a field loss
deterministically. The model (repo rule 12) is written before any engine code. The narrative SPEC
and FIXTURES are in `docs/ledger-writes/` (repo rule 8). This ADR ships in one release with ADR-066.

## Context

A field project (Windows) lost evidence silently. `test-run` loads the ledger, runs the declared
test command for minutes, then saves the copy it loaded before the run. Three `review-start` and
three `log-step` written during that run vanished, and the snapshot step reused a step number that
a `log-step` had already taken. Every command exited 0.

The design study reproduced it with handshakes, not sleeps (`repro.py`, case A). The test command
blocks on a file the driver creates. Six writes land meanwhile: `RV-1..3` and steps `#1..#3`, all
exit 0. Then the run ends. After it the ledger holds `reviews=0 qa-steps=0`, and step `n=1` is the
snapshot where it had been a `qa-step`.

The study found four more facts in `_qa_ledger_impl.py` at 2.18.3:

1. **Writes are not serialized at all.** The 34 commands that call `_save` (counted from the
   study's `mutations.txt`) each load, change and replace the whole file. Two short commands can
   lose an update the same way (milliseconds of window instead of minutes; the model reaches it at
   depth 13).
2. **`os.replace` fails on Windows while any reader holds the file open.** Measured: the error is
   `PermissionError` errno 13, winerror 5. The readers include `_load` itself, the statusline
   (`uscha_progress.py`) and the PR hook. `_save` does not retry, so the command dies with a
   traceback and the tmp file is left behind.
3. **The tmp name `path + ".tmp"` is shared by every writer.** Two writers write the same tmp.
4. **Ids come from the loaded copy.** `RV-n` is `len + 1`, `TR-n` is max + 1, and the step number
   is `step_counter + 1`. A stale copy hands out a number someone else already took.

The paper says "the ledger is single-writer by design" (`docs/paper/uscha-paper.tex` ~884,
`.html` ~877). Nothing enforces it. ADR-055 lists "a concurrent writer during the run window" as
out of scope. Meanwhile the field runs reviews in parallel with a test run, and ADR-063's parallel
slices make that the normal case.

Options considered:

- **(i) One lock held for the whole command.** Rejected:
  - every review blocks for the minutes a test run takes;
  - a test command that calls the engine on the same ledger deadlocks (the model reaches the
    deadlock at 48 states).
- **(ii) Pure compare-and-swap: refuse a save when the file moved.** Rejected as the main
  mechanism: the save of a minutes-long run is refused whenever a review landed during it (the
  model's `ci-cas-only-refuses`), so the run is thrown away. Kept as defense in depth (decision 4).
- **(iii) A transaction refactor of all 34 saving commands** (load, mutate and save inside one
  locked scope written per command). Rejected for cost and risk: an estimated 1,000 to 1,500
  changed lines across commands that work.
- **(iv) Enforce single-writer** (refuse a second writer). Rejected: the field runs parallel
  reviews. The strict behavior stays available with `USCHA_LEDGER_LOCK_TIMEOUT=0` (decision 2).
- **(v) A create-exclusive lock file (`O_CREAT|O_EXCL`).** Rejected: a crashed holder leaves the
  file, so a stale lock needs pid-liveness guesses (the model's `tooth-without-kernel-release`,
  and a deadlock at 243 states without a timeout).
- **(vi) The hybrid (chosen):**
  - an OS advisory lock around every short command;
  - long commands run their external process without it, then reload and write under it;
  - the save check behind both.

## Decision

1. **The lock.** It is an OS advisory lock on a sidecar file `<ledger>.lock` (for the root ledger,
   `QA-LEDGER.json.lock`).
   - **Mechanism.** On Windows, `msvcrt.locking` on one byte at a high offset (`0x7FFFFFF0`). On
     POSIX, `fcntl.flock`.
   - **No stale lock.** The kernel releases the lock when the holder dies.
   - **The file is permanent.** It is created on first use and never deleted, so deleting it can
     never race a holder.
   - **Holder info.** The holder writes `{pid, command, since}` at offset 0, so a waiter can print
     `waiting for QA-LEDGER.json -- held by pid N (log-step) since T`.
   - **Measured on Windows,** Python 3.8.20 and 3.13.12:
     - while the holder lives, a second lock attempt fails with `PermissionError` 13;
     - the holder info at offset 0 is readable while the high byte is locked;
     - after `taskkill /F` the lock is acquired at once.
   - POSIX `flock` is not yet measured: the CI cells measure it with the RED cases.

2. **Short commands hold the lock for the whole command.**
   - **Scope.** `main()` takes the lock around `args.func(args)` for every short writer: 29 of the
     34 saving commands (the five long ones of decision 3 excepted). `readiness` is one of the 29
     and locks only with `--record`. The command then loads fresh under the lock.
   - **Wait.** The default wait is 120 s, configurable with `USCHA_LEDGER_LOCK_TIMEOUT` (seconds).
     `0` means fail fast.
   - **Timeout.** The command exits 2, names the holder (pid, command, since) and writes nothing.
   - **Readers take no lock:** `phase`, `readiness` without `--record`, `dashboard`, `converged`,
     `top --json`.

3. **Long commands write in two phases.** The long commands are `test-run`, `cleanroom`,
   `model-check --run` and `corpus-run`, and `bootstrap-oracle`, which also runs an external
   process (see *Decisions the owner did not state*).
   - **Phase A,** without the lock: load, validate, resolve the command, run the external process.
   - **Phase B,** under the lock:
     - reload the ledger fresh;
     - re-derive the repo node and the witness;
     - re-run the validations;
     - allocate every id and step number from the fresh copy (`TR-n`, the step `n`);
     - append, `_tier_touch`, and snapshot on the fresh ledger.
   - **If phase B cannot take the lock in time:**
     - the computed record (without ids, which are allocated only under the lock) goes to a
       recovery file beside the ledger;
     - the command names the file and the holder, and exits 2;
     - the run is never silently lost.
   - **If phase B's re-validation fails,** the record goes to the recovery file the same way, and
     the refusal names the fact that moved.

4. **`_save` refuses instead of guessing.**
   - **Lock.** It asserts that the lock is held. A writer that reaches `_save` without it raises,
     naming the command. That is an engine bug, never a user state.
   - **Save check.** It compares the sha256 of the raw bytes on disk with the one recorded at the
     process's last `_load` (or at its own last `_save`; `test-run` lands in one save at 2.19.0). On a
     mismatch, a writer outside the protocol (an engine at 2.18.3 or older, a hand edit) wrote the
     file. `_save` refuses, names that, and does not overwrite: the foreign content is kept. A
     ledger that did not exist at load must still not exist (`init`).
   - **Write.** It writes to a unique tmp file (`tempfile.mkstemp` in the ledger's directory,
     prefix `<ledger>.`, suffix `.tmp`). On `PermissionError` with winerror 5 or 32 it retries
     `os.replace` for about 5 s. Past that budget it refuses with the named cause: the tmp is
     removed and the ledger is untouched. `fsync` before the replace is optional.

5. **No deadlock, by construction.**
   - One lock per process, never nested.
   - It is never held while a user-declared process runs. `git` reads under the lock are not such
     a process.
   - So a test command that calls the engine on the same ledger is safe: the nested call takes the
     free lock and returns.

6. **The residual is stated, not hidden.**
   - Engines at 2.18.3 or older take no lock.
   - The save check catches their writes that landed before a new writer compared. It cannot catch
     one that lands between the compare and the replace, nor an old engine overwriting a new
     writer's record.
   - So protection is complete only when every writer runs the new engine.
   - `doctor` says so in one advisory line, naming any outdated install it already detects
     (ADR-045), with its exit code unchanged.

7. **Hygiene.**
   - The `.gitignore` that `uscha init` generates (`install-uscha.py`, `gitignore_bytes`) lists
     `QA-LEDGER*.json.lock`, `QA-LEDGER*.json.*.tmp` and the recovery files. An EXISTING
     `.gitignore` stays untouched (ADR-049), and `doctor` advises when it does not ignore the lock.
   - `_review_exclusions` lists the lock, the tmp files and the recovery files.
   - This repo's `.gitignore` carries them.
   - **Amended at implementation (2.19.0):** a project whose `.gitignore` predates the engine does not
     list them, so an untracked lock would read as a dirty tree after the upgrade. The engine itself
     keeps the footprint out of `origin.dirty`, out of the seal's dirty-tree check (`check-terminado`)
     and out of the fast-path's untracked-file count, by the same three name patterns. `doctor`'s
     `.gitignore` advice fires only when the lock exists and git does not ignore it.

8. **Truth-pass, in the change that ships the engine** (rule 2: under-claim, wire, re-claim). The
   paper's "single-writer by design" sentence is re-stated in `docs/paper/uscha-paper.tex` and
   `.html`. The `site/docs/paper/` copies follow through `site/sync-docs.sh`. Until then the
   sentence stays: it is the current, honest scope.

## Reasons

- **The lock is what serializes. The reload is what saves the record.** The model shows it. Phase
  B locked without a reload loses a record (`tooth-phaseb-no-reload`, depth 18). With the reload,
  the field interleaving completes with every record kept (`ci-field-reachable`, depth 29).
- **Ids from the fresh copy.** A reload that keeps an id allocated in phase A still hands out a
  taken number (`tooth-alloc-before-acquire`, depth 18).
- **Re-validation under the lock.** A record validated only on the pre-run copy can land on a
  ledger whose facts moved (`tooth-validate-phase-a`, depth 19).
- **An OS lock, not a lock file.** The kernel is the only party that knows a holder died.
- **The save check stays.** It turns most writes from an old engine or a hand edit from a silent
  overwrite into a named refusal (`ci-old-writer-caught`, no error on `ForeignCaught`). It is
  cheap.
- **The tmp is unique and the replace retries.** These are the two Windows facts the study
  measured. Neither needs the lock to be correct, and both are needed with it.

## Consequences

+ Parallel reviews during a test run stop losing records. Two test runs on one ledger keep both
  runs.
+ A writer that waits says whom it waits for. A strict project sets
  `USCHA_LEDGER_LOCK_TIMEOUT=0` and gets single-writer behavior with a named refusal.
+ A test command may call the engine on its own ledger.
- A new sidecar file next to every ledger, and a recovery file when a long command cannot land.
  Both are ignored by git and excluded from review content.
- A short command can now wait up to the timeout behind another short command. A long command's
  external process never waits.
- Mixed engines (an old one beside a new one) are protected only partly, and `doctor` says so.
- The engine gains its first platform split in the write path (`msvcrt` / `fcntl`): one more
  thing the three CI cells must measure.

## Model

`docs/ledger-writes/models/` (`LedgerWrites.tla`, `models.json`, `README.md`) was measured with
TLC v1.7.4 on 2026-11-26:

- **The protocol holds.** Seven safety invariants (`NoLostRecord`, `UniqueN`, `SaveUnderLock`,
  `ValidAtLanding`, `LockNotHeldAcrossRun`, `NoOrphanLock`, `ForeignCaught`) and the liveness
  property `WaiterServed` (weak fairness per process) hold with deadlock checking on, a
  self-invoking test command, one crash and timeouts: 3,843 distinct states.
- **The protocol is not empty.** Four reachability controls break as they must: the field trace,
  a phase-B refusal, the recovery file, and alternative (ii) refusing the run.
- **The residual breaks.** With an old engine writing, `NoLostRecord` breaks (`deep-old-writer`,
  depth 10): the residual of decision 6.
- **Each rule bites.** Each of the nine teeth breaks the invariant its rule protects.

The nine teeth are in the manifest, each with `replays` naming the AC-LK case (smoke T187) that
measures its rule against the real engine; the `ci` tier ran with TLC v1.7.4 on the shipped manifest:
15 configs, 0 red.

What the model does not cover:

- the `os.replace` retry and the tmp name;
- readers;
- more than one long command;
- the concrete facts phase B re-validates;
- the recovery file's content.

A green model proves no violation OF THE MODEL at its bounds; the AC-LK replays are the only link
to the engine.

## Decisions the owner did not state (flagged for confirmation)

- **`bootstrap-oracle` is a long command.** It runs an implementation as a subprocess
  (`_run_oracle_case`). Decision 5 forbids holding the lock across a user-declared process, so it
  takes the two-phase path.
- **The exit code is 2** for a phase-B lock timeout and for a phase-B re-validation refusal, the
  same UNMEASURED code as a short command's timeout.
- **A phase-B re-validation refusal also writes the recovery file.**
- **The names:**
  - recovery file: `<ledger>.recovery-<command>-<UTC stamp>-<pid>.json`;
  - tmp: `<ledger>.<random>.tmp`;
  - the `.gitignore` patterns of decision 7.
- **No subcommand re-ingests a recovery file.** It is evidence for the human, and the remedy is to
  run the command again.
- **An existing `.gitignore` is never edited (ADR-049).** `doctor` advises instead.
- **The concrete fact AC-LK-10 changes** is the repo node, removed by a locked engine write during
  the run.
- **Three criteria were added beyond the owner's list:**
  - AC-LK-10 (re-validation);
  - AC-LK-11 (the recovery file);
  - AC-LK-12 (`doctor`'s residual line).

## Implementation Plan

- **Affected paths:**
  - both `_qa_ledger_impl.py` copies: the lock helper, `main()`, `_load` / `_save`, the long
    commands' phase B, `_review_exclusions`, `doctor`;
  - `uscha-kit/install-uscha.py` (`gitignore_bytes`);
  - this repo's `.gitignore`;
  - `docs/paper/uscha-paper.tex` and `.html` (and `site/docs/paper/` through `sync-docs.sh`);
  - the devloop `SKILL.md` copies (outside the generated region);
  - `uscha-kit/README.md` and the ES/EN doc HTML wherever they describe the ledger's writers;
  - `ACCEPTANCE.md` (the AC-LK family, promoted with the RED cases);
  - the smoke suite (a new unit with its own temp dirs and sidecar);
  - `docs/ledger-writes/models/models.json` (the teeth enter with `replays`).
- **Order** (rule 12 done, then TDD):
  1. RED cases AC-LK-01..12 against 2.18.3;
  2. the lock helper and `_save`;
  3. `main()`'s wrap;
  4. phase B for each long command;
  5. hygiene;
  6. docs ES/EN and the paper;
  7. the CHANGELOG.
- **Paper sentence** (proposed; both files): "The loop targets a single operator driving one
  non-trivial change; concurrent writers on one ledger are serialized by an OS lock and a long
  command lands only what it reloads under it (ADR-065); an engine at 2.18.3 or older writing the
  same ledger takes no lock, so protection is complete only when every writer is current."
- **Patterns:**
  - refusals exit 2 naming the cause (the house style);
  - the live environment variable is read once per command;
  - the lock helper is a context manager used by `main()` and by each phase B.
- **Tests:** one RED case per Verification item, deterministic through handshake files and
  in-process monkeypatches, never sleeps. Each model counterexample is replayed by an AC id.

## Verification (AC-LK-nn, promoted to ACCEPTANCE.md and measured by smoke T187)

- [ ] AC-LK-01 -- field replay. During one `test-run` held on a handshake, three `review-start`
  and three `log-step` complete with exit 0. After the run:
  - all six records, the run record and the snapshot are in the ledger;
  - every step `n` is unique;
  - the snapshot step is the last.
  (teeth `today-lost`, `today-dup`)
- [ ] AC-LK-02 -- two `test-run` on one ledger, both held on handshakes and released in turn,
  record distinct `TR` ids and two snapshot steps with distinct `n`. Neither run is lost.
  (teeth `phaseb-no-reload`, `alloc-before-acquire`)
- [ ] AC-LK-03 -- self-invocation. A declared test command that runs `log-step` on the same ledger
  completes. `test-run` completes too, and the step's record survives the run's save.
  (tooth `whole-command-lock`)
- [ ] AC-LK-04 -- fail fast. With `USCHA_LEDGER_LOCK_TIMEOUT=0` and the lock held by a harness
  process, a writer exits 2, names the holder (pid and command), and leaves the ledger
  byte-identical. After the release, the same command succeeds.
- [ ] AC-LK-05 -- a crash releases the lock. A holder process killed without cleanup
  (`taskkill /F`, `SIGKILL`) leaves a lock the next writer takes at once, with timeout 0.
  (tooth `without-kernel-release`)
- [ ] AC-LK-06 -- a foreign writer between `_load` and `_save` (an in-process monkeypatch writes
  different bytes with a valid integrity field) makes `_save` refuse, naming a writer outside the
  lock protocol. The foreign bytes are kept. (tooth `without-save-check`)
- [ ] AC-LK-07 -- the replace retry. `os.replace` monkeypatched to raise `PermissionError`
  (winerror 32) k times saves on try k+1. Past the budget (a monkeypatched clock), it refuses
  naming the cause, no tmp file is left, and the ledger is byte-identical. Two writers never share
  a tmp name.
- [ ] AC-LK-08 -- `_save` called without the lock raises, naming the command. The ledger is
  unchanged. (tooth `without-save-assert`)
- [ ] AC-LK-09 -- hygiene:
  - the generated `.gitignore` lists the lock, tmp and recovery patterns, and an existing one is
    untouched;
  - `_review_exclusions` lists them;
  - this repo's `.gitignore` carries them;
  - creating the lock file does not move a review's tree.
- [ ] AC-LK-10 -- phase B re-validates on the fresh copy. A locked engine write removes the repo
  node during the run. `test-run` then refuses naming it, lands nothing, writes the recovery file,
  and exits 2. (tooth `validate-phase-a`)
- [ ] AC-LK-11 -- phase B cannot take the lock (held by the harness, timeout 0). `test-run` exits
  2 naming the holder and the recovery file, the ledger is byte-identical, and the recovery file
  holds the computed record without ids.
- [ ] AC-LK-12 -- `doctor` prints the residual (engines at 2.18.3 or older take no lock) as an
  advisory line naming any outdated install it detects. Its exit code is the same with and
  without one.
- [ ] The paper sentence and the docs describe the shipped behavior (rule 2), in the same change.

## Out of scope

- Readers taking a lock.
- Distributed or network filesystems, where advisory locks may not hold; the residual is stated,
  not solved.
- Re-ingesting a recovery file automatically.
- Migrating old engines: the residual is reported, not fixed.
- Serializing writes across DIFFERENT ledgers (each ledger has its own lock).
