# Model check of ADR-069 (method guard) -- input for 2.23.0

A TLA+ model of decisions 2 and 3 of `../../adr/ADR-069-method-guard-leaving-the-method-needs-a-human.md`,
written BEFORE 2.23.0 writes the code (repo rule 12). It is a design artifact: nothing here ships, and
nothing here is a claim about the engine (repo rule 2). **A green config proves no violation OF THE MODEL at
its bounds -- not that the engine is correct.** Each tooth below is meant to become a RED case (AC-MG-nn) in
the engine's suite, replayed against the real engine.

## The shape

- **Blocking drift** is one boolean: signals 1 and 2 of decision 1 folded together. `Code` raises it;
  `Witness` (a witnessed `test-run` and a fresh recorded review) clears it. How the engine measures it, and
  the advisory signals 3-5, are not modelled.
- **The exit** is what the engine records: a status (`none`, `requested`, `confirmed`), an origin, who
  confirmed it, and an age in abstract ticks (`exit_ttl_h` becomes `TTL`).
  - `AgentRequest`: `method-exit --requested-by <agent>` -- status `requested`, origin agent, suspends nothing.
  - `HumanRequest`: a human records the exit in their own terminal; the request is itself the human
    confirmation, so the exit is `confirmed` by a human at once (assumption, see below).
  - `Confirm(who)`: `method-exit --confirm`; only a human, unless `AgentMayConfirm` (the PreToolUse guard
    removed). A request that has already expired cannot be confirmed.
  - `Tick`: time passes for a recorded exit, up to `TTL`, where it has expired.
  - `Resume`: `method-resume` ends the exit.
- **The turn close** (the Claude Code `Stop` hook): `Close` passes when there is no blocking drift or when the
  engine's record suspends the block (`Suspends`: a confirmed, unexpired exit). Otherwise the first attempt of
  the turn is blocked; the second passes and records `drift_ignored`. One block per turn is structural:
  `blocks` is 0 or 1 and a close with `blocks = 1` always ends the turn.
- **The properties read ghost facts**, not the hook's own predicate: each close that ends a turn writes `last`
  (was there blocking drift, was a human-confirmed unexpired exit in force, was `drift_ignored` recorded, did
  the close pass because of the exit, who confirmed the exit, how old it was). That is what makes the controls
  able to break.
- Bounds, `ci`: `TTL = 2`, `MaxTurns = 3` (2680 distinct states) and `TTL = 3`, `MaxTurns = 5` (13637). Every
  other action is bounded by its guard. Both run in about a second.

## Rules (the safety properties)

| Property | Invariant | ADR-069 |
|---|---|---|
| P1 -- no turn ends with blocking drift, no confirmed exit in force and no `drift_ignored` recorded | `NoSilentEnd` | decision 2 |
| P2 -- an exit (an agent-requested one included) never suspends the block without a human confirmation | `SuspensionNeedsHuman` | decision 3 |
| P3 -- an expired exit suspends nothing | `ExpiredSuspendsNothing` | decision 3 |

## Configs

Measured with TLC 1.7.4 (the jar pinned by sha256 in `.github/workflows/smoke.yml`) on 2026-11-30.

In the manifest:

| Config | Expect | Verdict | Distinct states |
|---|---|---|---|
| `ci-shipped.cfg` | no-error | no-error | 2680 |
| `ci-shipped-wide.cfg` | no-error | no-error | 13637 |
| `ci-vacuity-agent-confirms.cfg` | violated: SuspensionNeedsHuman | violated: SuspensionNeedsHuman | 318 |
| `ci-reachable-ignored.cfg` | violated: NeverIgnoredEnd | violated: NeverIgnoredEnd | 350 |
| `ci-reachable-exit.cfg` | violated: NeverEndsViaExit | violated: NeverEndsViaExit | 264 |

The teeth. In the manifest since 2.23.0, each with the `replays` that names its RED case in smoke T209 (the checker
refuses a counterexample config that replays an AC id `ACCEPTANCE.md` and the suite do not carry):

| Config | Removes | Breaks | Will replay |
|---|---|---|---|
| `tooth-without-confirm-check.cfg` | a requested, unconfirmed exit suspends the block | `SuspensionNeedsHuman` | AC-MG-05 |
| `tooth-without-expiry.cfg` | the expiry check | `ExpiredSuspendsNothing` | AC-MG-05 |
| `tooth-without-ignored-record.cfg` | the `drift_ignored` record on the second attempt | `NoSilentEnd` | AC-MG-04 |
| `ci-vacuity-agent-confirms.cfg` (manifest) | the PreToolUse confirmation guard | `SuspensionNeedsHuman` | AC-MG-06 |

With the AC-MG cases landed (2.23.0), each tooth is in the manifest with its `replays`, and the agent-confirms
config moved from `vacuity` to `replays: ["AC-MG-06"]`. The three teeth were not run under TLC in the session that
wrote the cases (no pinned jar was at hand); their `expect` strings are the measurements recorded on 2026-11-30 and the
CI `models` job is the gate.

## Assumptions and what is out of the model

- A human-requested exit is in force without a separate `--confirm` -- confirmed by the owner on 2026-12-01 and
  written into ADR-069 decision 3, together with the guard that keeps the agent from requesting an exit in a
  human's name.
- The TTL counts from the request, not from the confirmation -- confirmed by the owner on 2026-12-01 (ADR-069
  decision 3).
- Out of the model: `pr-gate` and `check-terminado` (an exit suspends nothing on the merge side by
  construction -- they are not modelled at all), `guard_error`, `method_guard.mode` (only `block` is modelled),
  the drift list `method-resume` prints, the seal, and the hosts without a `Stop` hook.
