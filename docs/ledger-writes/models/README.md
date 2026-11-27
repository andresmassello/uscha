# Model check of ADR-065 (concurrent writers on QA-LEDGER.json) -- input for the engine change

A TLA+ model of `../../adr/ADR-065-concurrent-ledger-writers.md`, written BEFORE the engine
changes (repo rule 12). It is a design artifact: nothing here ships, and nothing here is a claim
about the engine (repo rule 2). **A green config proves no violation OF THE MODEL at its bounds --
not that the engine is correct.** Each counterexample below is meant to become a RED case
(`AC-LK-nn`) in the engine's suite, replayed against the real engine.

Every number in this README was measured with TLC v1.7.4 (the pinned jar, sha256
`936a2620...0e88`) on 2026-11-26, `-workers 1`, deadlock checking as each `.cfg` says.

## The shape

- One ledger file: a set of records `[id, n, kind]`. `n` is whatever the engine allocates from the
  copy it holds (a step number, a review id `RV-n`, a run id `TR-n`): the largest `n` in that copy,
  plus one -- the shape of `review id = len + 1` and `step_counter + 1`.
- `ver` counts writes. Every save stamps `updated_at`, so two writes never leave the same bytes;
  comparing the raw sha256 of the file (the save check) is comparing `ver`.
- **Two short commands** (`s1`, `s2`: `review-start`, `log-step`...). With the lock, `main()` takes
  it around the whole command: Acquire, Load, Validate, Allocate, Save, Release. `s2` may write an
  `inval` record: a fact the long command's record depends on.
- **One two-phase long command** (`L`, `test-run`). Phase A loads and validates WITHOUT the lock.
  The external process (`LongRun`) runs WITHOUT the lock. Phase B takes the lock, reloads,
  re-validates, allocates and saves TWICE (the run record, then the snapshot step), exactly as
  `cmd_test_run` saved twice at 2.18.3. (The shipped engine lands the record, the snapshot and the step in
  ONE save, so it never exposes the intermediate state the model keeps; the model stays the more
  conservative of the two.)
- **An optional OldWriter** (`O`, an engine at 2.18.3 or older): it loads at any time and later
  replaces the file with its copy plus one record, with no lock and no check.
- **A save is two steps**, as in the engine: Check (assert the lock is held, compare the file with
  the version the writer loaded) and Replace (`os.replace`). Only a writer outside the protocol can
  write between the two.
- **A crash** (at most `MaxCrash` protocol processes) freezes the process. With `KernelRelease` the
  lock it held is released, as the OS releases an advisory lock when its holder dies.
- **A waiter may give up** (`Timeouts`, the `USCHA_LEDGER_LOCK_TIMEOUT` budget) while someone else
  holds the lock. A short command then writes nothing. Phase B writes the computed record to the
  recovery file instead.
- **Self-invocation** (`SelfInvoke`): the long command's external process calls the engine (`s1`)
  on the same ledger and waits for it -- a test command that runs `log-step`.
- Bounds: three protocol processes (plus `O`), one record per short command, two per long one, at
  most one crash. Every action fires at most once per process, so the state space is finite with no
  counter bound.

## Flags (each one a rule of the ADR that can be switched off)

| flag | rule | ADR-065 |
|---|---|---|
| `LockOn` | the OS lock exists (FALSE: the 2.18.3 engine) | decision 1 |
| `PhaseBReload` | phase B reloads the file under the lock | decision 3 |
| `AllocInPhaseB` | phase B allocates ids and `n` from the fresh copy | decision 3 |
| `ValidateInPhaseB` | phase B re-runs the validations on the fresh copy | decision 3 |
| `SaveCheck` | `_save` refuses when the file is not the version the writer loaded | decision 4 |
| `AssertLock` | `_save` raises when the lock is not held | decision 4 |
| `WrapAll` | `main()` wraps every short writer (FALSE: one writer left unclassified) | decision 2 |
| `KernelRelease` | a crash releases the lock (FALSE: a create-exclusive lock file) | decision 1 |
| `LockWholeLong` | alternative (i): the lock is held for the whole long command | rejected (i) |
| `SelfInvoke` | the long command's external process calls the engine on the same ledger | decision 5 |
| `Timeouts` | a waiter may give up | decision 2 |
| `OldWriter` | an engine at 2.18.3 or older also writes | decision 6 |

## Rules (the properties)

| # | property | name | kind |
|---|---|---|---|
| 1 | a record a save wrote is never silently dropped by a later save | `NoLostRecord` | invariant |
| 2 | an allocated `n` is never given to two records | `UniqueN` | invariant |
| 3 | a protocol writer replaces the file only while it holds the lock | `SaveUnderLock` | invariant |
| 4 | the run record never lands on a ledger whose facts no longer allow it | `ValidAtLanding` | invariant |
| 5 | the lock is never held while the external process runs | `LockNotHeldAcrossRun` | invariant |
| 6 | the lock is never held by a dead process | `NoOrphanLock` | invariant |
| 7 | a protocol save never replaces a foreign write that was already on disk when it compared | `ForeignCaught` | invariant |
| 1', 2' | rules 1 and 2 restricted to the long command's saves (the field's own trace) | `RunKeepsRecords`, `RunTakesFreshN` | invariant |
| L | a live waiter is eventually served: it holds the lock, gave up, or died | `WaiterServed` | liveness, weak fairness per process |

## Results (in `models.json`, run by the CI `models` job)

| config | tier | flags | expected | measured |
|---|---|---|---|---|
| `ci-protocol.cfg` | ci | all rules on, `SelfInvoke`, one crash, timeouts; `FairSpec`, deadlock check ON | no error, liveness included | no error; 3,843 distinct states; the temporal check passes |
| `ci-old-writer-caught.cfg` | ci | all on plus `OldWriter`; deadlock check ON | no error on `ForeignCaught`, `SaveUnderLock`, `LockNotHeldAcrossRun`, `NoOrphanLock` | no error; 47,737 distinct states |
| `ci-field-reachable.cfg` | ci (vacuity) | all on | `NeverFieldScenario` violated | violated at depth 29: both short commands land while the external process runs, then the run lands both of its records and nothing is lost |
| `ci-revalidate-reachable.cfg` | ci (vacuity) | all on | `NeverInvalidB` violated | violated at depth 16: `s2` lands an `inval` record during the run and phase B refuses |
| `ci-recovery-reachable.cfg` | ci (vacuity) | all on | `NeverRecovered` violated | violated at depth 8: phase B gives up while `s2` holds the lock and writes the recovery file (`s1` crashed first, so the self-invoking external process could end) |
| `ci-cas-only-refuses.cfg` | ci (vacuity) | alternative (ii): no lock, save check on, no reload | `NeverLongRefused` violated | violated at depth 14: the run is refused at its save after a short command wrote during it -- the minutes of test run alternative (ii) throws away |
| `deep-old-writer.cfg` | deep (vacuity) | all on plus `OldWriter`, no crash | `NoLostRecord` violated | violated at depth 10 (377 distinct states): the residual of decision 6 |

`ci-field-reachable` matters most: it is the very interleaving that lost six records in the field
(three `review-start`, three `log-step` during one `test-run`), shortened to two short commands, and
under the protocol it completes with every record kept. Without it, the green of `ci-protocol` could
be green because short commands never write during a run.

## The teeth (in `models.json`, each with `replays`)

A counterexample config must name the `AC-LK` case that replays it, and the repo's check requires
that case to be measured by the smoke suite (`res["AC-LK-nn"]`). The cases exist since 2.19.0 (smoke
T187), so the nine teeth are in the manifest with `replays`, and `python tools/model-check.py check`
refuses a missing or unmeasured id. Each one switches off ONE rule of the all-on config (the two
`today` ones switch off all of them) and was measured:

| config | rule off | violated | depth | replayed by |
|---|---|---|---|---|
| `tooth-today-lost.cfg` | the 2.18.3 engine: no lock, no reload, no check | `RunKeepsRecords` | 15 | AC-LK-01 |
| `tooth-today-dup.cfg` | the 2.18.3 engine | `RunTakesFreshN` | 15 | AC-LK-01 |
| `tooth-phaseb-no-reload.cfg` | `PhaseBReload` and `SaveCheck`: the lock alone | `NoLostRecord` | 18 | AC-LK-02 |
| `tooth-alloc-before-acquire.cfg` | `AllocInPhaseB` | `UniqueN` | 18 | AC-LK-02 |
| `tooth-whole-command-lock.cfg` | `LockWholeLong` on (alternative i) | `LockNotHeldAcrossRun` | 4 | AC-LK-03 |
| `tooth-without-kernel-release.cfg` | `KernelRelease` | `NoOrphanLock` | 4 | AC-LK-05 |
| `tooth-without-save-check.cfg` | `SaveCheck`, with `OldWriter` | `ForeignCaught` | 10 | AC-LK-06 |
| `tooth-without-save-assert.cfg` | `AssertLock`, with one writer unwrapped | `SaveUnderLock` | 7 | AC-LK-08 |
| `tooth-validate-phase-a.cfg` | `ValidateInPhaseB` | `ValidAtLanding` | 19 | AC-LK-10 |

The `today` teeth check rules 1' and 2' so that TLC's shortest trace is the field's: a short
command loads and checks, the run loads its pre-run copy, the short command lands, the run's
external process ends, and the run's save drops the short record (or gives its `n` to the run
record). Checked against the unrestricted rules, the same 2.18.3 config breaks `NoLostRecord` and
`UniqueN` at depth 13 through two SHORT commands racing each other (measured by hand): in 2.18.3 the
window is milliseconds there and minutes in `test-run`, but it is the same lost update.

`tooth-phaseb-no-reload` switches off the save check together with the reload: with the save check
on, the stale save is refused instead of landing (that is `ci-cas-only-refuses`'s shape), so the
tooth shows what the lock ALONE buys -- nothing, without the reload.

## Measured by hand (not expressible in the manifest's grammar)

The manifest compares TLC's verdict with `no-error` or `violated: <Invariant>`; a deadlock and a
temporal violation are neither, so these three runs are recorded here only:

- **Alternative (i) deadlocks.** All on, `LockWholeLong`, `SelfInvoke`, no timeouts, no crash:
  `Deadlock reached` (48 distinct states). The run holds the lock while its test command waits for
  a `log-step` that waits for the lock. With the timeout, the nested call fails after the budget
  instead and the record the test command meant to write is never written; the invariant
  `LockNotHeldAcrossRun` catches both (the tooth above).
- **A lock a crash does not release deadlocks.** All on, `KernelRelease` off, no timeouts:
  `Deadlock reached` (243 distinct states): a waiter behind a dead holder waits forever.
- **The liveness property is not vacuous.** All on with no fairness (`Spec` instead of
  `FairSpec`): `Temporal properties were violated` (615 distinct states).

## What the model does not cover

- `os.replace` itself, the `PermissionError` retry and the unique tmp name (AC-LK-07): the model's
  Replace is atomic and always succeeds. The retry is an OS-level behaviour measured on Windows by
  the design study, and its RED case monkeypatches `os.replace`.
- The recovery file's content, its name and what a human does with it; the `.gitignore` and the
  review exclusions (AC-LK-09); `doctor`'s line (AC-LK-12).
- Readers: `phase`, `readiness` without `--record`, the statusline. They take no lock and are not
  modelled; a reader only matters to `os.replace` on Windows, which the retry covers.
- More than one long command at a time. AC-LK-02 (two concurrent test-runs) is replayed from the
  one-long-command traces, where a short command stands for the other run's phase B; both phase Bs
  serialize on the same lock, so the second run is a short writer from the first run's point of view.
- `init` saving a ledger that did not exist when it started; the engine's integrity field.
- The exact facts phase B re-validates: `Pre` is one abstract fact that one short command can
  change.
- A green model proves no violation OF THE MODEL at its bounds; the AC-LK replays are the only link
  to the engine.
