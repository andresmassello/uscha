# Model check of ADR-070 (quality floor) -- input for its implementation

A TLA+ model of decisions 1-3 and 7 of `../../adr/ADR-070-quality-floor-at-completion.md`, written BEFORE any
engine code (repo rule 12). It is a design artifact: nothing here ships, and nothing here is a claim about the engine
(repo rule 2). **A green config proves no violation OF THE MODEL at its bounds -- not that the engine is
correct.** Each tooth below is meant to become a RED case (AC-QF-nn) in the engine's suite, replayed against the
real engine.

## The shape

- **The floor** is `Tools == {"code-review", "judgment-day", "improve"}`, defined in the module, not a constant:
  the floor belongs to the engine, and a config cannot change it. `ConfigDrop(t)` is a project config listing fewer
  tools; the engine ignores it unless `FloorInEngine` is switched off (a tooth). A tool a project adds joins the floor
  (decision 7.6); it is not modelled, since adding can only raise the floor.
- **The code** is a version counter: `Commit` bumps it. A code commit is the floor's own engine definition (decision
  7.1: any tracked file except Markdown, the method's artifacts and `docs/adr/`), which no config can widen; how the
  engine tells a code commit from a docs commit is not modelled.
- **A pass** is each tool's latest recorded pass: the version it covered and whether it was **real** (witnessed
  `review-start .. log-step --review RV-n` AND a `--findings` report born inside that window, hash stored) or not
  (no `--findings`, or a report not born in the window). The engine counts a pass on the final code that is real;
  `InvalidateCheck` off lets an older pass count, `FindingsCheck` off lets a not-real one count (two teeth).
  Abstraction: only the latest pass per tool is kept, so a not-real pass after a real one on the same code hides the
  real one -- stricter than the engine, harmless for safety.
- **A floor exception** is per tool (decision 7.3): `AgentRequestEx` (origin agent, counts for nothing),
  `HumanRequestEx` (a human in their own terminal; in force at once, decision 7.4), `ConfirmEx(t, who)` (only a
  human, unless `AgentMayConfirm`, i.e. the agent-shell guard removed). It never expires on its own, but a code commit
  invalidates it like a pass (decision 7.2): `Commit` drops every recorded exception. The record carries a ghost
  `fresh` flag (granted on the current code) that only the properties read; with `ExInvalidateCheck` off (a tooth)
  `Commit` keeps the exceptions and only clears `fresh`, so a stale exception the engine still counts breaks
  `FloorHolds`.
- **Tests**: `TestRun(g)` is a witnessed test-run; its verdict is the recorded verdict. `AgentClaimsGreen` is
  `--tests-passed true`, recorded only when `TestsFromRun` is off (a tooth). The engine reads the recorded verdict on
  the final code (`EngineGreen`) for every completion (decision 7.5).
- **Caps**: one boolean, `ToggleCap`, for any active readiness cap (a declared corpus never run, unconfirmed
  `origin: agent` items, a red snapshot's own cap...).
- **Completion** (`Complete(k)`, `k` in READY / SEALED / pr-ready) requires the engine's floor, green tests
  (`SealTestsCheck`) and no cap (`CapCheck`), and writes `last`: ghost facts the engine cannot forge in the model
  (each tool truly had a real pass on the final code or a human-confirmed exception granted on it; an exception
  without a human was relied on; the last run was green on the final code; a cap was active). A completion is
  terminal: it changes nothing but `last`, so every completion is also the first completion of a shorter behaviour
  and stopping there loses no violation (it keeps the state space small).
- Bounds (since 2.28.1): `ci` `MaxCode = 1` (every invariant over the tree as first reviewed, about 5 s); `deep` `MaxCode = 2`
  (4437552 distinct states with the static variables of ADR-073, over the 60 s ci budget on the runner) and `MaxCode = 3`.
  Until 2.28.0 the ci bound was `MaxCode = 2` (316224 distinct states, about 7 s, before the static variables).

## Rules (the safety properties)

| Property | Invariant | ADR-070 |
|---|---|---|
| P1 -- never complete while any of the three tools lacks a real pass after the last code commit (or a human-confirmed exception granted on the final code) | `FloorHolds` | decisions 1, 2, 7.1-7.2 |
| P2 -- an exception to the floor never counts without a human confirmation | `ExceptionNeedsHuman` | decisions 1, 7.4 |
| P3 -- never complete (READY, SEALED, pr-ready) with tests red: the last witnessed run green on the final code | `NeverCompleteRed` | decisions 3, 7.5 |
| Model addition, not in the owner's P1-P3 -- nothing completes with an active readiness cap | `NeverCompleteOverCap` | decision 3 (1-2) |

## Configs

Measured with TLC 1.7.4 (the jar pinned by sha256 in `.github/workflows/smoke.yml`, verified before the run) on
2026-12-01, Java 25, 4 workers, directly on a scratch copy of this folder (not through `tools/model-check.py run`).

In the manifest (since 2.25.0 every counterexample config names the AC-QF case of T212 that replays it, and the
agent-confirms config is the replay of AC-QF-02):

| Config | Tier | Expect | Removes | Replays |
|---|---|---|---|---|
| `ci-shipped.cfg` (`MaxCode = 1` since 2.28.1) | ci | no-error | -- | -- |
| `ci-vacuity-agent-confirms.cfg` | ci | violated: ExceptionNeedsHuman | the agent-shell confirmation guard | AC-QF-02 |
| `tooth-without-invalidation.cfg` | ci | violated: FloorHolds | a code commit invalidating an earlier pass | AC-QF-01 |
| `tooth-exception-survives-commit.cfg` | ci | violated: FloorHolds | a code commit invalidating an earlier exception | AC-QF-02 |
| `tooth-config-lowers-floor.cfg` | ci | violated: FloorHolds | the floor in the engine (the config may drop a tool) | AC-QF-02 |
| `tooth-without-confirm-check.cfg` | ci | violated: ExceptionNeedsHuman | a requested, unconfirmed exception counting for nothing | AC-QF-02 |
| `tooth-without-findings-check.cfg` | ci | violated: FloorHolds | the `--findings` born-in-window rule | AC-QF-03 |
| `tooth-tests-from-agent.cfg` | ci | violated: NeverCompleteRed | the verdict from the witnessed run (`--tests-passed` as agent data) | AC-QF-05 |
| `tooth-seal-ignores-tests.cfg` | ci | violated: NeverCompleteRed | the green-tests requirement at completion | AC-QF-07 |
| `tooth-seal-ignores-caps.cfg` | ci | violated: NeverCompleteOverCap | the no-active-cap requirement at completion | AC-QF-07, AC-QF-08 |
| `ci-reachable-sealed-by-passes.cfg` | ci | violated: NeverSealedByThreePasses | (reachability control) | -- |
| `ci-reachable-exception.cfg` | ci | violated: NeverCompletesViaException | (reachability control) | -- |
| `deep-shipped.cfg` | deep | no-error | -- | -- |
| `deep-shipped-wide.cfg` | deep | no-error | -- | -- |

Distinct states, measured by TLC 1.7.4 (the jar pinned by sha256 in `.github/workflows/smoke.yml`) on 2026-12-01, Java 25,
4 workers: `ci-shipped` 316224, `ci-vacuity-agent-confirms` 61418, `ci-reachable-sealed-by-passes` 18869,
`ci-reachable-exception` 20079, `deep-shipped-wide` 1370952; the teeth 68977, 139398, 15499, 19652, 18046, 15765, 8726 and
20087 in the order above. Each tooth broke as expected. The manifest's replays are the ONLY link to the engine: T212
(AC-QF-01, 02, 03, 05, 07, 08) drives the real engine through the same moves and expects the refusal the tooth removes.

Since 2.28.0 the module also carries the static condition of ADR-073 amendment D (its teeth, vacuity and reachability configs are listed in `models.json` and described in ADR-073). Since 2.28.1 `ci-shipped` is `MaxCode = 1` and the former `MaxCode = 2` ci bound is `deep-shipped` (deep tier): with the static variables it measured 61.8 s locally and 60.9 s on the CI runner, over the 60 s ci budget. The sizes above were measured on 2026-12-01, before both changes; the manifest's `measured` entries hold the current deep runs.

## Decided by the owner (2026-12-01), after the first draft of this model

The first draft listed assumptions the interview had not settled. The owner decided each; ADR-070 decision 7 records
them and the model follows:

- What a "code commit" is: the floor's own engine definition (any tracked file except Markdown, the method's
  artifacts and `docs/adr/`), which no config can widen; `method_guard.ignore` serves only ADR-069's turn block.
- An exception never expires on its own, but a later code commit invalidates it like a pass (stricter than the first
  draft, which let it survive a commit).
- An exception is per tool, never the whole floor.
- A human-requested exception is in force at once, as in ADR-069.
- "Green" is the last witnessed run, green, on the final code, for READY, the seal and pr-ready.
- A tool a project adds joins the completion floor.
- Profile A keeps relieving each loop and passes the floor at completion like any project.

Still a model addition, not an owner decision: `NeverCompleteOverCap`. Out of the model: `tools_per_cycle`, the
measured/assumed display, the `READY · N advisories open` verdict, the recomputed advisories, the distinct deferred
count and `init`.
