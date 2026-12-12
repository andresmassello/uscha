---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/REFERENCE.md
model: not-needed -- a declared fact gate of the same shape as smoke: one witnessed run per repo, a verdict from exit codes, stale by the completion floor's existing code predicate; no new state that opens and closes, and the rules it adds (broken caps and blocks, absent or stale blocks pr-ready) are replayed by the criteria against the real engine (confirmed: 2026-12-09)
---
# ADR-078: Architecture fitness is witnessed -- `arch-run` runs the project's declared architecture checks, and a broken boundary is a fact

## Status: Accepted and implemented in 2.29.0 -- decided by the owner on 2026-12-09 (an `adr-refine` interview, three questions).

The criteria `AC-AF-01..11` are in `ACCEPTANCE.md` (ticked), measured by T234. They claim nothing the suite does not run (repo rule 2).

## Context

B. Boeckeler ("Harness engineering for coding agent users") names computational sensors of architecture fitness -- ArchUnit-style boundary
checks a coding agent cannot talk its way past -- as a control a harness should have. Uscha measures behaviour (`test-run`), static quality
(`static-run`) and security (`security-scan`), but nothing tells it whether a project's module boundaries hold. The tools that check them differ
per stack (ArchUnit and NetArchTest run as tests, import-linter prints kept and broken contracts, dependency-cruiser emits JSON), and every one
of them ends in an exit code.

Options considered:

- **How it is measured.** A) The project declares its architecture commands; the engine runs them as a witness and reads the verdict from the
  exit codes. B) The engine parses imports itself against declared layers -- fragile across ten stacks. C) Reuse `test-run` with tagged tests --
  the engine could not tell whether a boundary is checked at all. **Chosen: A.**
- **What a verdict weighs.** A) Declared means fact: broken caps and blocks, absent or stale blocks `pr-ready`, undeclared is an advisory
  line. B) Advisory unless `architecture.gate: true`. C) Part of the completion floor, so every project must declare it. **Chosen: A.**

## Decisions

1. **`repos[].architecture_commands`** (a list of command strings) in `uscha.config.json` declares the checks; `architecture.timeout_s`
   (default 300) bounds each command.
2. **`arch-run --repo R`** runs every declared command in order, in the repo's `path`, with the runner `static-run` uses, whatever the earlier
   ones exit. Each command's exit code and duration are recorded. The run is `HOLDS` when every command exits 0, `BROKEN` when any exits
   non-zero, and `UNMEASURED` when a command times out or cannot start (exit 127, not found), naming the command and the cause; `UNMEASURED`
   is never read as holding or broken. Exit codes of the verb: 0 holds, 1 broken, 2 unmeasured or nothing declared.
3. **The output stays out of the ledger.** Each run's combined output is written to `.uscha/arch/AR-n.log` beside the ledger; the record keeps
   the path, its sha256, the exit codes and the durations, so a secret printed by a tool never enters the committed ledger.
4. **Declared means fact.** A `BROKEN` latest run caps readiness at 65, blocks `converged` and makes `phase --require pr-ready` refuse naming
   the command. A run that is absent, `UNMEASURED`, or stale -- code changed after it, by the completion floor's own predicate, reused, not
   re-implemented -- makes `pr-ready` refuse naming why. A repo that declares no architecture command reads `architecture: not declared` in
   `readiness`, advisory, and is never blocked by it. It is not part of the completion floor.
5. **`readiness`** prints one `--- architecture:` line per repo (`holds AR-n` / `broken AR-n: <command>` / `stale` / `unmeasured` /
   `not declared`) and carries it in `--json`; the gates rollup counts it like any fact gate.
6. **No parser, no install.** The engine never parses a tool's output for findings and never installs one. `REFERENCE.md` gives declaration
   examples for Java (ArchUnit through the test runner), Python (import-linter) and JavaScript (dependency-cruiser).

## Reasons

- An exit code is the one contract every architecture tool already honours; reading it keeps the engine stack-agnostic.
- A boundary the project itself declared and its own tool reports broken is a fact, and facts block (the method's rule).
- Leaving it out of the completion floor keeps every existing project unchanged until it chooses to declare.

## Consequences

+ A project can make its boundaries a gate an agent cannot narrate past, in any stack, with the tool it already uses.
+ The ledger never stores tool output.
- No finding-level detail in the ledger: the verdict is per command, the details are in the log file.
- A project that declares nothing gets no protection, only the advisory line.

## Out of scope

- A built-in import checker; parsing tool output into findings; installing a tool; making it part of the completion floor; per-finding
  deferral of an architecture violation.

## Implementation Plan

- Affected paths: the engine (`arch-run`, `readiness`, `converged`, `phase`, the config reader), `uscha-kit/REFERENCE.md`, the devloop
  `SKILL.md` (where `arch-run` runs in the loop).
- Tests: RED first, one case per criterion in T234, with fixture commands that exit 0, exit 1, sleep past a short timeout, or do not exist.

## Verification

- [ ] `AC-AF-01..11` green in the suite.
