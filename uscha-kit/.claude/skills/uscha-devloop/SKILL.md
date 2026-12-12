---
name: uscha-devloop
description: >
  Spec-driven, multi-repo development + QA orchestrator. Plans from an ADR, builds,
  then runs a severity-gated review loop (code-review / judgment-day / improve) that
  converges instead of looping forever, with tests as a guardrail between passes.
  Auto-triggers characterization tests when JaCoCo line coverage is below threshold.
  Records every step in a deterministic ledger and stops at the merge gate for human
  approval. Invoke for "run the dev loop", "QA this feature", "do the full cycle".
allowed-tools: Read, Edit, Write, Glob, Grep, Bash
disable-model-invocation: false
---

# dev-loop orchestrator

**Who this is for:** a single operator driving one non-trivial or risk-bearing change,
kept honest by a deterministic ledger and a human merge gate. **NOT for trivial or
throwaway work** — a one-file fix or config tweak runs build+test only and skips
discovery/ADR/uscha-sysdoc entirely (see the risk-profile table in the playbook, play 03).

You are running a disciplined development + QA cycle across one or more repositories.
The measurement engine is `./.claude/skills/uscha-devloop/qa_ledger.py` per project, or the installed Codex/Claude global engine (stdlib Python 3).
**All metrics come from the ledger — never estimate counts from memory.** Run every
QA tool through the ledger so the final retrospective is real. The ledger contract has
two tiers: **measured** records (snapshots, static-run, log-gate — parsed from real
artifacts; these can block) and **self-reported** agent counts (log-step — narration
recorded for the retrospective; a measured red always overrides a narrated green).

<!-- uscha:orientation-block:begin -->
<!-- uscha kit: 2.29.0 -- generated region: edit tools/skill-blocks/, then run `python tools/gen-skill-blocks.py` (never this block by hand) -->

## First contact (show ONCE, then never again)

**Only when this project has no uscha artifacts yet** -- no `QA-LEDGER.json`, no `SPEC.md` or
`ACCEPTANCE.md`, no `docs/adr/` -- open with this block, then start working. If any of those
exist, the operator already knows the method: skip it entirely and go straight to the
breadcrumb. Repeating it every run would be exactly the ceremony the method forbids.

```
[uscha · devloop · START]
Method: you bring the idea, the method builds the rest. Facts block, guesses advise;
        nothing closes on a checkbox, and the human approves the merge.
Here:   plan → build → a severity-gated QA loop that converges instead of chasing zero → PR.
Output: code, tests, and QA-LEDGER.json (every gate recorded with its evidence)
Next:   the human gate: review the PR and decide the merge. I stop there.
Stop:   say so at any point -- whatever is already written stays.
```

**Bilingual by construction.** The labels (`START`, `Method`, `Here`, `Output`, `Next`,
`Stop`) stay VERBATIM in English -- they are the method's vocabulary and the smoke suite checks
for them mechanically, which is only possible if they never move. The wording after each label
is the canonical English; **render it in the operator's language**. If they are writing to you
in Spanish, the whole block reads in Spanish under English labels. Do not translate the labels,
do not leave the content in English when they are not writing in English.

Unlike the close block, `Next` here MAY name the nominal route: on a first run there is no
measured state to derive from yet, so the nominal path is the honest answer. From the close
block onward, derived state wins.

## Orientation markers (non-negotiable)

The operator must never have to ask "where am I?" or "what happens now?". Two markers, always.
They are navigation, not ceremony: one line per turn, one block at the end.

**No statusline (kit 2.4.0): the visible reply IS the statusline.** On a surface with no live
statusline — Codex, pi, a plain terminal — these markers are the only signal the operator gets,
so they MUST appear in the visible reply text, never only inside a collapsed tool-call log the
operator may not expand. On such a surface, the FINAL message of every turn STARTS with the
compact `uscha-status` block (derived phase · loop · measured acceptance · next criterion, read
from the ledger — see the `uscha-status` skill), immediately before the breadcrumb/close marker
below.

**Open every turn with a breadcrumb**, then the content:

`[uscha · devloop · <step> → <target>]`

- `<step>` — `Q<n>` for a question, `pass <n>` for a loop iteration, `step <n>` otherwise.
  Count what has actually happened. **Never write a denominator** (`Q4/12`): this phase
  converges, its length is not known in advance, and an invented total is exactly the kind of
  narrated number the method forbids. **When the ledger already measures the count** (the QA
  loop's `loop_count`), use the measured number — never keep a parallel tally of your own.
- `<target>` — the artifact this turn feeds (`SPEC`, `ADR-003`, `ACCEPTANCE`, `LEDGER`,
  `RECEIVED`, ...). Drop `→ <target>` only when the turn genuinely feeds none.

**While an exit from the method is open (ADR-069, kit 2.23.0)** -- `drift --json` reports `exit` (`OFF-METHOD`) -- the
breadcrumb reads `[uscha · OFF-METHOD · devloop · <step> → <target>]`, so the operator never mistakes a deliberate exit for
the method. An exit the human has not confirmed suspends nothing; say so.

**Close with the close block ONCE, when the skill finishes** — not on every turn. Ending
without it is a defect, even when the phase converged cleanly:

```
[uscha · devloop · CLOSED]
Produced: <files actually written, or "nothing">
Blocks:   <what stands between here and the next phase, or "nothing">
Next:     <the next action, and why it is that one>
Run:      <the exact command or skill to invoke>
```

This is **not** the implementation handoff some skills also emit: that one is a prompt for
whoever implements next, this one is navigation for the human operator, and both can appear.

`Blocks` and `Next` are **derived from the state you just produced** — never copied from a
fixed route, **including any `Flow:` line in this file**. Those lines are the nominal path;
open ADR experiments, an unclosed spike, an unapproved golden or a red gate all change what
genuinely comes next, and the derived answer wins. If the next phase cannot start yet, name it
and say exactly what unblocks it.

Keep the CONTENT in the conversation's language, but keep the labels (`CLOSED`, `Produced`,
`Blocks`, `Next`, `Run`) verbatim — they are the method's vocabulary and the smoke checks them.

**Project language (ADR-064).** Read `language` from `uscha.config.json`. Reply in `language.conversation`;
an explicit request in the session wins over language.conversation, and with no setting, mirror the operator.
New method documents (SPEC, ADRs, ACCEPTANCE, CONSTITUTION, RUBRIC, HANDOFF, CONTEXT, RISKS, the sysdoc deck)
follow `language.artifacts`, forward only -- never translate an existing one unasked; language.artifacts covers
only the method documents, never code, comments or commits. Engine output and every token it parses stay English.
<!-- uscha:orientation-block:end -->

## Non-negotiable principles

1. **Converge, don't chase zero.** Block only on findings at or above the severity
   gate (`config.defaults.severity_gate`, default BLOCKER/CRITICAL/HIGH). Everything
   below goes to `ISSUES-DEFERRED.md`, never into the loop. Polishing Medium/Low
   findings forever is the failure mode this skill exists to prevent.
2. **Tests are a guardrail, not a finale.** Run the repo's test command (`mvn test` /
   `flutter test` / `pytest` / `npm test` / `go test` / `cargo test` / `dotnet test` / `ctest` / `./gradlew test` / `swift test`) after every tool pass that changed code. A red suite
   stops the loop.
3. **Generating tests is not running tests.** `/improve test` (writing coverage) runs
   ONCE at the end against stabilized code — never inside the loop. Inside the loop you
   only *run* the existing suite.
4. **Stop at merge.** You create the PR and confirm CI is green. You do NOT merge.
   The human owns the merge gate.
5. **Tracked-markdown protocol: READ the file, never ask for it.** Before modifying any
   tracked `.md` (CLAUDE.md, plan/delta docs, docs/adr), READ the current version out of
   the tree. Those files carry real progress (checkboxes, notes): preserve it and edit in
   place, never regenerate from scratch. The current version of a tracked file is
   INFORMATION the tree already holds, so asking the human for it is noise — you ask the
   human for DECISIONS, never for information you can read (ADR-044).
6. **`origin: agent` — a decision the human never made does not enter scope silently.**
   Every acceptance criterion, ADR decision item or HANDOFF rule that YOU introduce
   (rather than one the human answered) carries the marker on its own line:

   ```
   - [ ] AC-12 — when X then Y. (origin: agent)
   - [ ] AC-12 — when X then Y. (origin: agent, confirmed: 2026-09-07)
   ```

   Unmarked items are human-origin by default; nothing existing is retro-tagged. An
   unconfirmed item is **not in scope**: do not implement it, do not gate on it, do not
   quote it as agreed. Ask the human to confirm it ONE BY ONE — a package-level "ok" over
   a twenty-item summary confirms nothing — and only then write
   `confirmed: YYYY-MM-DD` on the same line. List every still-unconfirmed item in the PR
   body under **Agent-origin, unconfirmed**. `spec-check` names them with file:line and
   `readiness` counts them on their own line; both are ADVISORY and neither changes an
   exit code or the score.
7. **The golden is the one artifact you cannot author.** For migration/legacy work,
   `.approved` fixtures are field truth captured from the ORIGINAL code and approved by
   a HUMAN. You emit `.received` and stop; you never write, edit or rename `.approved`
   (a `PreToolUse` hook denies the write — INV-GOLDEN-01).

## Setup (once per run)

```bash
QL="./.claude/skills/uscha-devloop/qa_ledger.py"                      # instalacion por proyecto
[ -f "$QL" ] || QL="$HOME/.codex/skills/uscha-devloop/qa_ledger.py"   # Codex raw-skills install
[ -f "$QL" ] || QL="$HOME/plugins/uscha/skills/uscha-devloop/qa_ledger.py"  # Codex plugin install
[ -f "$QL" ] || QL="$HOME/.claude/skills/uscha-devloop/qa_ledger.py"  # Claude global install
python3 $QL init --config uscha.config.json

# adding a service LATER never re-runs init: that would build a NEW ledger and drop every
# step. --add-repo appends and re-seals the checksum, leaving every existing repo untouched
# (kit 2.2.0). The new repo has no evidence yet, so it reads UNMEASURED and the repo
# averages read lower until its first snapshot — that is absence, not a regression:
python3 $QL init --add-repo <NAME> --path <path> --type <type> --test-command "<cmd>"
```

## Execution policy line (before every phase)

Before you start a phase, print the one-line routing note from the ledger, then do the
work. This tells the human what the methodology is doing and which model/effort policy is
selected for that phase:

```bash
python3 $QL execution-policy --phase <idea|disc|spec|adr|build|qa|verify|prod>
```

This is **routing metadata only**: it may guide the operator/adapter to use a stronger or
uncorrelated checker, but it never changes readiness and never overrides fact gates. If
`model=default`, keep the current agent model; if a phase declares a model/effort and the
host supports switching, use it for that phase.

### Discovery intake: reality can reopen the contract

Three facts are allowed to push work back into discovery/SPEC instead of being buried as narration:

```bash
python3 $QL production-finding --repo <REPO> --severity HIGH \
  --source <sentry|support|user|prod-log> --title "..." --evidence "..."
python3 $QL spec-doubt --repo <REPO> --kind spec-wrong \
  --note "why the SPEC/AC seems wrong" --evidence "demo/log/file pointer"
python3 $QL spec-change-request --repo <REPO> --source SD-001 \
  --requested-change "what must change in SPEC/ADR" --evidence "demo/log/file pointer"
```

- `production-finding` is for post-merge/prod feedback. It feeds the next discovery/SPEC cycle.
- `spec-doubt` is the builder's escape hatch when the SPEC conflicts with reality. Do **not** code around a doubtful SPEC silently; log it and ask the human.
- `spec-change-request` is the structured bridge from evidence/doubt to a human-approved SPEC/ADR amendment; an open SCR keeps the phase escalated.
- Resolve them only after the feedback was incorporated, explicitly reviewed, or the SPEC/ADR amendment decision was recorded:
  `production-finding --id PF-001 --resolve --note "fed into SPEC"` / `spec-doubt --id SD-001 --resolve --decision "SPEC amended"` / `spec-change-request --id SCR-001 --resolve --decision accepted --amended ACCEPTANCE.md`.

The config lists every repo and its type (maven|flutter|python|node|go|rust|dotnet|cpp|gradle|swift). In a multi-repo session the
other repos must be mounted via `--add-dir` or `additionalDirectories`; the `path`
fields in the config are relative to where you run `init`.

For migration/legacy (risk profile E) work, also wire the golden invariant once:
install `hooks/block-approved-writes.py` as a `PreToolUse` hook in
`settings.json`, and add `*.approved.* binary` to `.gitattributes` (`uscha init`
writes it) so line endings can't lie in the byte-compare.

### QA-tool pre-flight (ADR-051; run BEFORE Phase 0a)

Phase 3 runs QA tools the kit ORCHESTRATES but does not ship (`qa_tools_order`). Before any
planning, verify they are actually installed — the devloop never assumed this before, and a loop
must not converge trusting a QA tool that never ran:

```bash
python3 $QL qa-tools-check --repo <REPO>
```

Every tool resolves to a source — a project skill, a global skill under ANY agent root the
installer knows (`~/.claude/skills` or `$CLAUDE_CONFIG_DIR/skills`, Codex `~/plugins/uscha/skills`,
pi `~/.agents/skills`, cursor, copilot, gemini, cline — the row names the root that hit), an
installed+enabled plugin, a harness built-in (`code-review`, assumed and reported honestly as
*not measured*), a tool you declared in `defaults.qa_tools_external`, or **MISSING**. A MISSING
tool exits 1 and persists `gate:qa-tools` (readiness cap ≤ 65, convergence blocked,
`phase --require pr-ready` refuses naming it). If a tool is MISSING, **STOP** and tell the human
the named tool: install it, enable the plugin that provides it, or declare it in
`defaults.qa_tools_external` of the project's `uscha.config.json` if it is harness-provided, then
re-run `qa-tools-check`. A LIVE config that declares this one key wins over the ledger's frozen
copy (it is a fact about the machine, not a run parameter), so no re-init is needed; a live
config that omits it leaves the frozen declaration standing, an explicit `[]` withdraws it, and
a value that is not a list of unique nonempty strings is refused by name; `doctor` and the
check print the same value and origin (`live-config` / `frozen` / `default`). The gate is written
ONLY by `qa-tools-check` — `log-gate --kind qa-tools` does not exist. A step logged while its
tool was MISSING stays `unverified` after the tool is installed: re-log it. With no
`qa_tools_order` declared the check reports UNMEASURED and persists nothing.

## Phase 0a — Fast-path check (ADR-003; run FIRST, before planning ceremony)

If `defaults.fast_path` exists in config, run the measured classifier before demanding a
full spec package:

```bash
python qa_ledger.py fastpath-eval --repo <name> --json          # dry-run first
```

- **ALLOW** and the operator wants the shortcut: re-run with
  `--intent "<one sentence: what and why>"` to record it, then skip Phase 0's full-package
  demand. The micro-contract replaces it: the recorded INTENT plus at least one new/modified
  asserting test (readiness stays capped until that test shows up in measured evidence).
- **DENY**: state WHICH measured signal denied it — echo the engine's breakdown verbatim.
  The skill wires; it never computes and never argues with the verdict. Proceed with the
  normal full path. The operator may always choose the full path over an ALLOW; nothing —
  operator, agent or flag — can force ALLOW over a DENY (INV-RIGOR-02).
- **Re-evaluate before the PR step** (same command, same intent): thresholds exceeded mid-run
  flip the run to `ESCALATED` — the derived phase blocks pr-ready and readiness is capped.
  Produce the ADR + ACCEPTANCE the change turned out to deserve, then **STOP and ask the human**
  to run `resolve-escalation` in their own terminal: closing an escalation is a human act, never
  the agent's (see the escalation contract below).

## Phase 0 — Plan (ADR-first)

- **Read `CONSTITUTION.md` first (if present).** It lists the project invariants no SPEC
  or ADR may violate. A change that would breach an invariant is a BLOCKER — escalate, do
  not work around it. The CONSTITUTION constrains the whole build.
- The ADR set + `ACCEPTANCE.md` are the input to this loop. They typically come from the
  `uscha-adr-refine` skill (the front-half counterpart): `/uscha-adr-refine` → ADR set → `/uscha-devloop`.
- Confirm or write the ADR + PLAN. The plan must state **acceptance criteria** (the
  `ACCEPTANCE.md` checkboxes) and the **severity gate / coverage threshold** up front.
  The loop targets the plan, not "no issues". If acceptance criteria are missing, stop
  and run `uscha-adr-refine` first (or ask the human).
- Acceptance criteria become the contract tests in Phase 1.
- **Model question (ADR-070).** When `uscha.config.json` declares `model_check.from_adr` and the
  change is governed by an ADR numbered at or above it, ask at start: *does this design carry state
  and rules (a lifecycle, a gate, a quota, concurrent writers)?* If yes, the ADR needs
  `model: required` and its `docs/<feature>/models/models.json` BEFORE any code (repo rule 12 / ADR-061:
  `qa_ledger.py model-check`); if not, it carries `model: not-needed -- <reason>` and, when you wrote
  it, `(origin: agent)` until the human confirms. A project that declares no `from_adr` is not asked.

## Phase 1 — Coverage gate → conditional characterization (per repo)

For each repo, decide whether a safety net exists before any refactoring:

```bash
python3 $QL test-run --repo <REPO>      # runs the DECLARED test command, witnesses its reports
python3 $QL check-coverage --repo <REPO>
# exit 0 = OK, exit 1 = BELOW threshold (a real report), exit 2 = UNMEASURED (no report)
```

**Test evidence is WITNESSED (kit 2.10.0, ADR-055).** `test-run --repo <REPO>` is the only way a
JUnit or coverage report becomes evidence: the engine runs the command the PROJECT declared in
`uscha.config.json` (`repos[].test_command`, else `defaults.test_command_<type>`), hashes the
report files before and after, records the run and ingests the reports that run WROTE. A report
you write, copy or produce with a command of your own choosing is NOT evidence: `phase`,
acceptance and the seal refuse it and name `test-run`. There is no `--run` flag — if no command
is declared, `test-run` exits 2 and you ask the human to declare one (it is a config diff they
review). Never edit or hand-write a file under `reports/`. A report counts as written by the run when it
was absent before, or its bytes, file id or mtime changed (kit 2.19.0, ADR-066): a command that touches
nothing is `NO_REPORT` (exit 2) -- clean the report directory before the run, or declare a test command
that does.

**Several commands may write the ledger at once (kit 2.19.0, ADR-065).** Every writing command holds an OS
lock on `QA-LEDGER.json.lock`; a command that waits prints `waiting for QA-LEDGER.json -- held by pid N`.
Wait, do not delete the lock file. Exit 2 with `is held by pid N ... nothing written` means retry after
the holder ends (or raise `USCHA_LEDGER_LOCK_TIMEOUT`). Exit 2 naming a `recovery` file means the run
finished but its record could not land: run the command again. `test-run` does not hold the lock while
your test command runs, so a test command may call this engine on the same ledger.

- **Coverage >= threshold:** the existing suite is the guardrail. Skip to Phase 2.
- **Coverage < threshold (a real report, exit 1):** write **characterization / contract
  tests at the boundary** (public API, endpoints, input→output behavior) — NOT internals.
  These must survive refactoring. The ADR acceptance criteria are the spec for these.
  **Have the human review these tests before trusting them as a gate** — a test that
  passes for the wrong reason poisons the whole loop. Characterization tests are for
  EXISTING code nobody has tested yet, not for code that has not been run at all.
- **UNMEASURED (exit 2, no report found or none born of a recorded run):** on a greenfield
  repo this means the declared test command has never produced coverage — not that the code
  failed a test. Make sure the declared command writes the coverage report, run `test-run`,
  then re-run `check-coverage`. Only if a real report then shows coverage below threshold does the
  characterization path above apply.
- **Migration/legacy (profile E): capture the golden BEFORE touching anything.** Run
  the `uscha-characterize` skill (or `uscha-reverse-discovery` for a whole-system map first): it
  executes the ORIGINAL code against a real input corpus, emits `.received` fixtures,
  and STOPS for the human to approve them as `.approved`. No approved golden = no
  migration build. This is the baseline `golden-diff` gates against in Phase 3.

## Phase 2 — Build

Implement per the PLAN. Commit per logical step with conventional commits
(`feat:`, `fix:`, `refactor:`…) so the trail is reviewable and revertible.

### ADR discipline during build

- **Consult before touching governed areas.** Before working on an area covered by an
  accepted ADR, read it and follow its Implementation Plan (affected paths, patterns,
  tests). Also re-check `CONSTITUTION.md`: if the change would breach an invariant, stop
  and escalate — a constitution breach is a BLOCKER and is never resolved silently in code.
  If the code contradicts the ADR, flag it to the human — never resolve the conflict
  silently in code.
- **Proactive ADR triggers — stop and propose an ADR** when you are about to: introduce
  a new dependency, create a new architectural pattern others must follow, choose between
  real alternatives with non-obvious trade-offs, or contradict an accepted ADR. Tell the
  human the decision, why it matters, and ask whether to capture it. If no, leave a short
  `// ADR-not-taken: <why>` comment and move on.
- **Link code ↔ ADR.** When implementing a decision, add one lightweight comment at the
  entry point: `// ADR: <slug> — see docs/adr/ADR-NNN-<slug>.md`. This makes supersede
  safe (you can find all code an ADR governs).
- **Treat `Status: Experiment` as a visible hypothesis, not a license to improvise.** It
  may proceed only when the ADR declares Hypothesis, Feedback Signal, Review By/Trigger,
  Promote Criteria and Rollback/Supersede Criteria. `dashboard --json`/Mirador expose
  malformed or expired experiment metadata as advisory; it is not a readiness score and
  not a hard PR gate by itself.
- **Never edit the SPEC/ADR to make the implementation look correct.** If reality forces
  a change, amend the SPEC (version it) and return to Ready.

## Phase 2b — Simplicity check ("Reduce") — ADVISORY by default (kit 2.1.0)

Before the QA loop, check the change isn't overbuilt. This is the CONSTITUTION's
**Simplicidad** invariant made deterministic — diff minimality, nesting depth and new
abstractions, scored over the diff (not AST cyclomatic complexity; honest proxies):

```bash
git diff --unified=0 <base> | python3 $QL simplicity-check --config uscha.config.json
# or: python3 $QL simplicity-check --from-git --base <base>
```

Reads `SIMPLICITY: NN/100 — SIMPLE | ACCEPTABLE | OVERBUILT  (advisory | declared gate)`.

**Advisory is the default and it exits 0** (ADR-043). Every budget is the KIT'S OPINION until
the project declares its own; an opinion that stops a loop is a gate nobody asked for. In
advisory mode an OVERBUILT verdict is **information for the human**: cut what is cheap to cut,
**report it in the PR body** with the score and the flags, and **never block on it** — do not
loop, do not refuse to converge, do not "fix" the diff to chase the number.

**It gates only when the project says so**: at least one declared budget in
`config.defaults.simplicity` **AND** `defaults.simplicity.gate: true` (or `--gate`). Then
OVERBUILT is exit 1 and a BLOCKER again: reduce first (guard clauses, drop speculative
types/layers, split giant hunks) and re-run. `gate: true` with **no** budget declared is a
config error, exit 2 — a gate with no budget is not a gate.

**`max_nesting` is an INDENTATION-DEPTH proxy, not AST nesting** — it counts leading
indentation on added lines. A wrapped call argument, JSX, or a multi-line Java/Kotlin literal
raises it with no control flow present at all, which is the single most common false OVERBUILT.
Discount it accordingly; the kit does not try to make it language-aware. For a 2-space codebase
pass `--indent-width 2`.

**Tests are OUTSIDE the budget** (kit 1.11.0): test files (the 9 stack conventions) are
counted and reported apart (`test_lines_added`) but never gate — writing tests must not
push a diff toward OVERBUILT (deleting them is already blocked by gate-check). A good
project can have MORE test code than production code.

**Persist the verdict** so convergence and readiness see it (facts block through the
ledger, not through your goodwill) — and persist it as what it WAS:

```bash
# advisory mode (the default): the run is recorded, and it caps nothing and blocks nothing
python3 $QL log-gate --repo <REPO> --iteration <N> --kind simplicity \
  --verdict advisory [--note "OVERBUILT 58/100 — advisory, no budget declared"]

# declared gate only (defaults.simplicity.gate: true + budgets)
python3 $QL log-gate --repo <REPO> --iteration <N> --kind simplicity \
  --verdict <pass|fail> [--note "OVERBUILT: +612 lines vs 400 budget"]
```

**Never log an advisory run as `pass`.** `pass` means a declared gate ran and came back clean;
an advisory run means there was no gate. Readiness prints them apart (`N ok · 1 advisory`) and
the mirador shows `ADVISORY` instead of `OK` — but only if you tell it the truth here.

### Phase 2c — REUSE-FIRST gate (kit 1.26.0)

Simplicity scores the diff in ISOLATION; it cannot see that the new block re-implements
something the repo already has. `waste-check` closes that gap — deterministic Type-1/2
clone detection of the diff **vs the repo** (the muda GitClear calls dominant in AI code):

```bash
python3 $QL waste-check --from-git --base <base> --repo-root . --config uscha.config.json
```

Reads `WASTE: NN/100 — LEAN | ACCEPTABLE | WASTEFUL`. **Advisory by default** (exit 0): the
flags name the existing `file:line` to reuse instead of cloning. It reports a FACT (the block
exists elsewhere) but "wasteful" is a heuristic with false positives (boilerplate, DTOs,
embedded SQL/JSON), so it does NOT block unless the human declares it — `defaults.waste.gate:
true` or `--gate`. When gated and WASTEFUL, reuse/refactor before the QA loop and persist:

```bash
python3 $QL log-gate --repo <REPO> --iteration <N> --kind waste \
  --verdict <pass|fail> [--note "clona util/money.py:40 — reusar"]
```

It runs on **prod code only** (tests excluded, like simplicity) and skips the files the diff
touches (no self-match). Honest scope: Type-1/2 over normalized lines, not semantic clones;
tune `defaults.waste` (`allow_paths` for legit boilerplate, `window_size`, budgets). In risk
profile A (trivial change) skip it. It **collapses into `readiness`** as a `gate:waste` line.

## Phase 3 — QA loop (per repo)

Run the tools in `config.defaults.qa_tools_order`. One pass of all tools = one cycle.

**The order is the config's.** The engine has NO default order: with none declared, convergence
falls back to a window of `tools_per_cycle` agent steps (the config's `defaults.tools_per_cycle`,
else 3 -- never a flag). `uscha init` (since 2.25.0) PROPOSES the explicit order
`code-review -> judgment-day -> improve` in the generated config; a project that never declared
one runs whatever its `risk_profile` expands to. Read the EFFECTIVE order, not the config file:
`qa_ledger.py doctor --json` prints it as `effective.qa_tools_order` with its `origin`; the
ledger froze the same value at `init`. A project on **profile A** (or any config that lists fewer
tools) runs only those tools **per loop** -- while working, nothing waits for judgment-day or
improve -- and then passes the **completion floor** like every project (next section).

### The completion floor (kit 2.25.0, ADR-070)

Per loop nothing changes: the tiers, the order and the profile decide what runs per pass, cheap on
purpose. At COMPLETION -- `readiness` READY, a `check-terminado` seal, `pr-gate` pr-ready -- the
ENGINE asks for more, and no config key or flag lowers it:

- **Every repo of a lint-capable type has a COMPLETED `static-run` current at the final tree with no gated finding open (ADR-073
  amendment D).** A repo that declares no `static_commands` fails this with a named reason: not declaring is no way out. The only exit is
  a human `floor-exception --repo R --tool static --reason ...`, from the owner's own terminal, which a later code commit invalidates
  like a pass. `readiness` shows it next to the review tools: `static pass`, `static missing`, `static invalidated`, `static red`,
  `static exception FE-n`.
- **Each of `code-review`, `judgment-day` and `improve` (and any tool the project added to
  `qa_tools_order`) has a REAL pass over the branch's final code.** Real means: witnessed
  (`review-start` ... `log-step --review RV-n`) AND `--findings <file>`, the report that pass
  produced, a file under `.uscha/reviews/` next to the ledger that did NOT exist (or was not the same
  bytes) when `review-start` ran -- the engine hashes it and stores the hash. Write the report AFTER
  `review-start`, never reuse another pass's (a copy of ANY file that was already in `.uscha/reviews/`
  when the review began is refused); a pass without it counts for the loop and for nothing
  at completion. The report has a minimal structure (below). The pass is **attested**, not proven:
  the check is shape-only -- the engine checks that a report of that shape was born in the window, never that a review
  happened. Always say `--reported N --gated-reported M` on the step: a step that omits `--reported` never counts at completion.
  `readiness` shows each tool `pass`, `missing`, `unreal` or `invalidated`, and
  `MEASURED` (an installed, hashed skill) or `ASSUMED` (a harness command such as `/code-review`).
- **A code commit after a pass invalidates it** -- the floor's own definition: any change to a tracked
  or new file except Markdown (`docs/adr/*.md` included; the acceptance file only when it is Markdown), the
  ledger and its lock/tmp/recovery files, the `.uscha/reviews/` and profiler log beside the ledger and the reports `test-run`
  wrote -- `uscha.config.json` is code (it carries the test command). `method_guard.ignore` never decides it. A late fix re-runs the tools. A release ritual's
  version bump is not code **only in the paths the ritual recorded** (`release-bump`, a document, a manifest or the facts
  file, bound to the bytes it wrote) and only as a strict-semver value or a claim token -- see REFERENCE. If git cannot be read when a pass is judged,
  and the pass carries a git stamp, the pass is `invalidated` (fail closed), never `pass`.
- **The last witnessed `test-run` is green AND ran on that final code.** `--tests-passed` takes `true`
  or `false` (anything else is refused) and, once a run is witnessed, the step records the run's
  verdict: a claim of green over a red run is recorded red.
- **A declared corpus has run** (`corpus-run`) and **no `origin: agent` item is unconfirmed.**
- Without all of it `readiness` is capped at 49 with a named reason (`completion gate: judgment-day
  never ran on the final tree`), `phase --require pr-ready` and `pr-gate` name the same facts, and
  `check-terminado` does not seal: SEALED means intact, fresh AND green.

**An exception is per tool and a human's act.** If the human decides a tool does not apply to this
branch, ask them to run, in their own terminal, `python3 $QL floor-exception --repo <REPO> --tool
<TOOL> --reason "<why>" --requested-by <NAME>` (in force at once). You may only request it as
`--requested-by agent`, which counts for nothing until a human runs `floor-exception --confirm <ID>
--by <NAME>`; both refuse in your shell **where the agent marker (`CLAUDECODE`) and the Claude Code
PreToolUse hook exist**. On a surface without them (Codex, pi) nothing enforces the human-only rule --
the same stated limit as ADR-069's `method-exit`. A code commit invalidates an exception exactly like a pass.
To give a project a lighter LOOP, edit its config; the floor stays.

These tools are **resolved, not assumed** (ADR-051): the QA-tool pre-flight already proved each
one is a project/global skill, an installed+enabled plugin, a harness built-in, or
declared-external — and `log-step` stamps every step with its tool's resolved `source`. A step
whose tool is MISSING is recorded `unverified` and cannot satisfy convergence, so this loop never
closes on a QA pass from a tool that is not installed.

**Each tool pass is WITNESSED (kit 2.11.0, ADR-056 R2').** Right BEFORE you run a QA tool,
record the tree it is about to review:

```bash
python3 $QL review-start --repo <REPO> --tool <TOOL> --iteration <N>   # prints RV-n
```

Then run the tool, apply the fixes, run `test-run`, and log the pass with `--review RV-n`. The
step carries the tree the tool REVIEWED, not the tree you log it from. A step logged without
`--review` is **unwitnessed** and never counts toward convergence. Three rules then read the
ledger, so do not try to work around them:

- **Anchor**: the latest review of each tool must have seen the source that is on disk now. Any
  source edit after the last pass (a late fix, a revert) means that tool runs again.
- **Debt**: a gated finding closes only on a later clean review of a DIFFERENT source (a fix),
  or -- since kit 2.14.0 (ADR-060) -- by the deferral of ITS id: a `- defers: <tool>/<id> --
  <why>` line in `ISSUES-DEFERRED.md` AND a human's `confirm-deferral`, both present at the clean
  review and now. Name the gated ids when you log (`--gated-ids`); a gated step without them
  closes only by a fix. Deferring a GATED finding is the human's decision, never yours: write the
  `defers:` line, then **STOP and ask the human** to run, in their own terminal,
  `python3 $QL confirm-deferral --repo <REPO> --id <tool>/<id> --human <NAME> --note "<why>"` --
  it refuses in your shell, and a `confirmed:` you type in the markdown closes nothing. A
  confirmation covers the findings logged before it: a later finding that reuses the id needs a new
  one.
- **Memory**: a clean verdict on exactly the content an earlier review flagged contradicts the
  record and does not count. Fix it, or defer it.

**Review pace (kit 2.16.0, ADR-062) -- only when the config declares `review_tiers`.** `uscha init`
writes the block for a new project and `doctor` proposes it to an existing one; the LIVE
`uscha.config.json` wins over the ledger's frozen copy (like `qa_tools_external`), so adding the
block mid-run needs no re-init and keeps the ledger. Without it, the review loop reads as in
2.15 (output differs only by `doctor`'s advisory, the new help text and the opt-in flags). With
it, the ENGINE decides how much a review covers, and a fix no longer restarts every tool over
the whole change. Every path below -- globs, scopes, ids -- is relative to the repo's
configured `path`, not the git root:

- **Tier.** The change's files (committed since the merge-base with the base branch --
  `origin/HEAD`, `origin/main`, `main`, `origin/master`, `master`, the first that resolves, or the one
  ref `review_tiers.base` names (2.16.1) --
  plus the working tree; prose files count here and in every review) are matched against the `quick` / `standard` / `deep` globs; the tier is the
  highest any file reaches, and a file no glob matches gets `default`. It never drops by itself: once
  a `test-run`, `review-start` or `log-step` has seen a deep file, reverting that file leaves the
  change `deep`. You may RAISE it (`review-tier --repo <REPO> --tier deep`); lowering it is a human
  act (`--human <NAME> --note "<why>"`), refused in your shell.
- **Tools.** `quick` runs code-review; `standard` code-review + judgment-day; `deep` the project's
  `qa_tools_order` (each overridable in `review_tiers.tools`). Convergence waits for the tools of the
  tier, not for the whole `qa_tools_order`; the linters still run once and a gated one still blocks.
- **Scope.** `review-start --json` prints `tier`, `scope` (the files, sorted) and `whole`. Review
  exactly `scope`. A tool with no clean pass yet is handed the WHOLE change; after its first clean
  pass, only the files changed since it. In `deep` every review is of the whole change. Do not
  narrow or widen it: the engine assigned it, and what convergence reads is that assignment.
  If no base branch resolves while the branch has commits, `review-start` exits 2 and `phase` /
  `converged` refuse: the change cannot be computed, and an empty scope is never read as clean.
  A project whose trunk is `develop` or a release branch sets `review_tiers.base` (a git ref such as
  `develop` or `origin/develop`) in `uscha.config.json`: it is then the ONLY base, with no fallback
  list, and one that does not resolve fails closed the same way, naming the ref and the key.
- **Convergence (`quick` and `standard`).** Every tool of the tier has had a review of the whole
  change; its latest review is clean on the tree on disk; and every file changed after a tool's
  clean pass was reviewed clean AGAIN, after it, by THAT tool. A clean pass of another tool does not
  clear the file, and `phase` names the tool and the file (`code-review: b.py changed after its clean
  review ...`; a refusal names the tool, and the file when one is the cause). In `deep` it is the rule above over the tier's tools, and each tool's last review
  must have been of the whole change.
- **A finding carries its file.** A gated step needs `--gated-ids <path>:<rule>,...` -- the path
  relative to the repo's `path` (`src/pay.py:R3`; a bare `R3` is refused). Each id closes ON ITS
  OWN: a later clean review that COVERED its file and in which THAT file changed, or its confirmed
  deferral (a human accepted it, so no coverage is needed). Fixing one id of a step never closes its
  siblings, and a clean review that covered a file unchanged contradicts that id. A clean review of
  OTHER files closes nothing.
- **A finding is counted once.** An id this tool already logged prints `repeat` and is not new
  yield. `log-step --rejected N` (optional) records how many of the reported findings you judged the
  tool wrong about; `readiness` prints a per-tool `review yield` line (rounds, distinct gated ids,
  repeats, rejected) and `--json` carries `review_yield`. Advisory: it gates nothing.
  `log-step --rejected-ids ID,ID` (ADR-077) names WHICH findings of the pass you judged wrong; each
  id must be in that pass's `--findings` report (else exit 2, nothing written). It is your own
  verdict, so it never closes a gated debt: only a fix or a human-confirmed deferral does.
  `review-precision` shows per tool and per release the precision those verdicts measure and the
  action rate (fixed + deferred of reported) the older passes allow; `readiness` prints one
  advisory line. Neither gates anything.
- **A round cap.** After `review_round_cap` (default 3) either rounds in which a tool reported gated
  findings with no clean round of its own between, or review cycles (iteration numbers) across the
  tier's tools in which something was gated with no clean cycle between, `review-start` AND
  `log-step` exit 2: do NOT run another cycle -- reconsider the approach and `escalate`. A human's
  `resolve-escalation` restarts the count. Iteration numbers are narrated: a round that reuses the
  latest iteration finishes that cycle and is not counted as a new one.
- **An escape names its layer.** `production-finding --should-have-caught <test|static|review|model|
  human|none>` (optional) is recorded; `readiness --json` counts `escapes_by_layer`.

After **each** tool pass:

1. Apply only fixes at/above the severity gate. Send the rest to `ISSUES-DEFERRED.md`.
2. Run `python3 $QL test-run --repo <REPO>` — the engine runs the declared test command and
   witnesses the reports (never run the suite yourself and `snapshot` its output: that report
   is not born of a recorded run and the gate refuses it). If red and the fix isn't obvious →
   escalate.
3. Log the agent QA tools (code-review / judgment-day / improve) with `log-step`,
   using counts from each tool's own summary. These counts are **self-reported
   narration** (recorded for churn/retrospective); the blocking signals in this loop
   are the MEASURED records — static-run, log-gate, snapshots:

```bash
# --findings is the report this pass produced, written AFTER review-start (ADR-070)
python3 $QL log-step --repo <REPO> --tool <code-review|judgment-day|improve> \
  --iteration <N> --review <RV-n from review-start> \
  --findings .uscha/reviews/<tool>-<N>.md \
  --reported <total findings> --gated-reported <findings at/above gate> \
  --gated-ids <one id per gated finding, comma-separated> \
  --fixed <fixed this pass> --deferred <sent to backlog> --suppressed <false positives> \
  --rejected-ids <the report ids you judged WRONG, comma-separated; omit when none> \
  --tests-passed <true|false> --files-changed <count> \
  --fingerprint <stable,finding,ids>   # enables oscillation detection
```

**The findings report format (ADR-070 amendment of 2026-12-02).** A report that counts at completion is a
Markdown file under `.uscha/reviews/` with: at least 200 bytes; one heading or bullet per finding that starts
with its id (`## CR-01 -- MEDIUM -- file:line -- title`, `- JD-01 (HIGH, both judges) -- ...`), at least as
many ids as `--reported`; and, as its own last line, the counts line

```
reported: 8, gated (BLOCKER+CRITICAL+HIGH): 1
```

whose two numbers equal the step's `--reported` and `--gated-reported`. A report without the line, with
different numbers, with fewer ids than findings, below the minimum size, or byte-identical to a file that was
already in `.uscha/reviews/` when the review began does not make the pass real (`readiness` names which). The
three reports of this kit's own 2.25.0 passes use exactly this format. It raises the cost of a fake report; it
is still attestation.

**A QA step that could not run is reported, AT THAT MOMENT (kit 2.10.0, ADR-058).** When a
QA tool call cannot run — permission denied, the tool is missing, it crashed, a timeout — say so
to the human immediately, in plain words: which step (tool + iteration), that the QA loop is
therefore INCOMPLETE, and that this repo cannot reach `pr-ready` until that step runs. Log NO
step for it (a `log-step` for a pass that never happened is narration of nothing), never skip
silently to the next tool, and never stop silently either: the human must learn about the gap
from you, not from a red gate later.

3b. **Fact gates — on every pass that changed code**, run gate-check (did the change
weaken the measuring apparatus? did it ADD a secret? — private keys, cloud tokens and
key-container files block as facts, kit 1.12.0; generic password/token literals advise;
new dependencies advise too — the change-budget rule "no new deps without approval" made
visible, kit 1.30.0). A rename is reported as a MOVE, never as a deleted test, and `--repo`
SCOPES the diff to that repo's path, so a monorepo sibling's hunks are neither this repo's
findings nor this repo's exit code (kit 2.2.0)
and, for migration work, golden-diff (does behavior still match the human-approved
baseline?). Then PERSIST each verdict with `log-gate` — a failing fact gate blocks
convergence and caps readiness ≤65 through the ledger:

**Rubric — the non-testable layer (kit 1.23.0).** If a `RUBRIC.md` exists (or
`defaults.rubric.file` declares one), on passes that changed code run the
`uscha-rubric` grade (isolated context — the grader reads ONLY diff + rubric;
evidence-or-nothing) and ingest the contract JSON:
`rubric-ingest --repo <REPO> --report reports/rubric-grade.json --iteration <N>`.
Advisory by default — it gates ONLY when the human declared
`defaults.rubric.gate: true` (then a below-threshold score blocks convergence like
any fact gate). Never declare the gate yourself.

**Find Bugs Once (kit 1.16.0).** When a pass you log carries `--fixed > 0`, run
`regression-check --repo <REPO> --from-git --base <base>`: closing findings without
adding a single NON-BLANK test-tree line is **NARRATED** closure — the failing test
goes BEFORE the fix (Tip 31), and every bug is found ONCE (Tip 94). It is a tripwire,
not a judge: any non-blank test line counts (even a comment — content across 9 stacks
is not guessed), so honor the `has_test_definition`/`has_assertion` facts and the
"evidencia DÉBIL" warning; test QUALITY is pit-check's job. NARRATED advises by
default; persist `log-gate --kind regression --verdict fail` if the team gates it.
Resolving a `flag-blocker` now REQUIRES `--escape-analysis "<which gate/test should
have caught this and what was done>"` — reflection is part of closing, not optional.

```bash
python3 $QL gate-check --from-git --base <base> --repo <REPO>   # exit 1 = BLOCKER
python3 $QL log-gate --repo <REPO> --iteration <N> --kind gate-check --verdict <pass|fail>

# CI, when the pipeline has run for this commit (kit 2.2.0). A green run is a FACT and
# belongs in the ledger; --ref is the receipt that outlives the conversation:
python3 $QL log-gate --repo <REPO> --iteration <N> --kind ci   --verdict <pass|fail|not-run> --ref <run URL or id>

python3 $QL golden-diff [--dir <fixtures-root>]   # exit 0 CLEAN · 1 DIVERGE · 2 NOT-RUN
python3 $QL log-gate --repo <REPO> --iteration <N> --kind golden-diff \
  --verdict <pass|fail|not-run>   # not-run records the absence — it is never green
```

(pit-check stays on its scheduled/incremental tier — CONSTITUTION §Tests efectivos —
but when a PIT report EXISTS and fails the gate, persist it the same way:
`log-gate --kind pit-check --verdict fail`.)

**Field truth — the greenfield evidence class (kit 2.2.0, ADR-046).** `characterize` and
`golden-diff` answer "does it still do what the OLD code did?", which greenfield has no way to
ask: there is no old code, and every test payload was invented by the agent that wrote the
subject. `corpus-run` is the evidence class for that gap — REAL inputs with their real expected
outputs, one JSON object per line (`input`, `expected`, optional `id`), each fed to the command
on stdin and compared against its trimmed stdout. Run it when the repo declares a corpus
(`repos[R].corpus`) or when the human hands you one; it is NOT part of the inner loop, since a
real corpus can be large (schedule it like pit-check). It is **advisory** until the project
declares a budget — with no `--threshold`, `repos[R].corpus_threshold` or
`defaults.corpus_threshold`, the percentage is measured and gates nothing, and it never counts as
an `ok` gate. With one declared, a run under it caps readiness ≤65 and blocks convergence like
any fact gate. A missing, empty or malformed corpus is exit 2 naming the line — never a scored
0 %. Never author a corpus yourself: an invented corpus is the invented input this instrument
exists to expose.

```bash
python3 $QL corpus-run --repo <REPO> --corpus <path.jsonl> --command "<cmd>"   [--threshold <P>] [--ac AC-FIELD-01] [--timeout 30]   # exit 1 = under the declared budget
# a corpus measured elsewhere (CI, a nightly) goes in through the parity door:
python3 $QL log-gate --repo <REPO> --iteration <N> --kind corpus   --verdict <pass|fail|advisory|not-run>
```

`--ac` stamps criterion ids on the record: a criterion whose only evidence is a corpus record
closes MEASURED iff that record PASSED, and a ticked criterion without one reports
`narrated_only` — the same rule a green JUnit testcase has always obeyed. `readiness` prints one
conditional `--- field <repo>: ...` line per repo that declares a corpus or ran one; it carries
no weight in the score (that dimension is deferred to its own ADR).

4. The **static analysis gate** (`java-qa-gate`: Checkstyle/PMD/SpotBugs/FindSecBugs)
   is NOT counted by hand and its reports are NOT produced by hand. The project declares its
   analyzers once (`repos[].static_commands` in `uscha.config.json`); `static-run` runs them,
   ingests only the reports that run wrote, and the ledger parses them, normalizes severities
   to the common gate scale, splits FindSecBugs (SECURITY) out from SpotBugs, and computes the
   real `fixed` count by diffing finding-IDs against the previous run. A static-gate step counts
   only while its `static-run` still describes the code (ADR-073): re-run it after every change.

```bash
python3 $QL static-run --repo <REPO>
# every declared command runs, in order, whatever the earlier ones exit; one static-gate step
# per linter whose report the run wrote. Exit 0 COMPLETED, 1 TIMEOUT/FAILED, 2 NO_REPORT or
# nothing declared (UNMEASURED) -- findings never move the exit code.
```

`ingest-gate` stays as a manual, diagnostic verb: its records never count as clean (shown as
`unwitnessed`), but one with gated findings still blocks `converged` and `pr-ready` until a `static-run` replaces it. Nothing declared in `static_commands`: say so, do not run the analyzer by hand
and ingest the XML -- declare it (the README has a Maven and a Python example).

**Architecture fitness (ADR-078).** A project that wants its module boundaries to be a gate declares the
commands that check them (`repos[].architecture_commands`: ArchUnit through the test runner,
import-linter, dependency-cruiser -- `REFERENCE.md` has an example per stack). Run `arch-run` beside
`static-run`, after every code change:

```bash
python3 $QL arch-run --repo <REPO>
# every declared command runs, in order, whatever the earlier ones exit. Exit 0 HOLDS, 1 BROKEN
# (names the command; caps readiness at 65 and blocks converged and pr-ready until a later run
# HOLDS), 2 UNMEASURED (a command timed out or could not start) or nothing declared. The output is
# in .uscha/arch/AR-<n>.log, never in the ledger.
```

A declared check with no run, an UNMEASURED run or a run the code has moved past is stale and blocks
`pr-ready` too. A repo that declares nothing reads `architecture: not declared`: say so, do not run an
architecture tool by hand and call it evidence.

Severity normalization: Checkstyle error→HIGH / warning→MEDIUM; PMD priority
1→BLOCKER … 5→LOW; SpotBugs priority 1→HIGH / 2→MEDIUM / 3→LOW; FindSecBugs
(category SECURITY) floored to HIGH. A report file that EXISTS but is empty credits the
fix; an ABSENT report is not treated as clean (means the gate didn't run).

**End-of-cycle checks (advisory — you make the final call):**

```bash
python3 $QL converged   --repo <REPO> --tools-per-cycle <count>   # exit 0 = converged
python3 $QL oscillation --repo <REPO> --tool <tool>               # exit 1 = oscillating
```

Convergence requires ALL of: the latest agent step of EVERY tool in `qa_tools_order`
clean (zero gated findings, zero files changed, tests green — padding the window with
extra clean steps does not help, and a red snapshot vetoes a narrated green), AND the
latest static-gate run of every linter clean at the gate level, AND every persisted
fact gate (`gate:*`, `blocker:*` records from log-gate/flag-blocker) clean. A clean
agent cycle alone does not converge if any measured gate still flags something.

With `review_tiers` declared (see Review pace above) "every tool in `qa_tools_order`" becomes
"every tool of the change's tier", and in `quick` / `standard` the latest-step rule is replaced by
the whole-change first review plus the same-tool re-review of every file changed after a clean pass;
the linters and the fact gates read as before.

- **Converged** → leave the loop for this repo.
- **Not converged** → next cycle, up to `config.defaults.max_iterations`.

### Parallel slices (kit 2.17.0, ADR-063) -- only when the project has a `SLICES.md`

**WHEN THIS APPLIES:** the project has a `SLICES.md` beside `uscha.config.json` (check for the
file before leaving Phase 3). If there is no `SLICES.md`, skip this section entirely.

**If it applies, STOP and READ `references/slices.md` (in this skill's folder) BEFORE you plan,
launch or integrate ANY slice.** The `slice-plan` / `slice-integrate` / `slice-drop` rules live
only there; running slices from memory of this stub is the failure it exists to prevent.

## Phase 4 — Integration / contract pass (multi-repo)

After each repo converges individually, run the cross-repo layer with all repos mounted.
Run the integration/contract test command from the config and treat contract breakages
as gated findings. Log under `--repo integration`. This is the second layer of your
two-layer QA architecture; per-repo green does not imply the seams are green.

## Phase 5 — Verify (coverage generation, once)

Now that code is stable:

```bash
# /improve test  → write the fine-grained coverage you deferred earlier
# Then run the full suite and regenerate coverage reports.
python3 $QL test-run --repo <REPO>   # for every repo + integration: run, witness, ingest
```

Full suite must be green and coverage at/above threshold before proceeding.

**`reports/` is EVIDENCE, not build noise (kit 2.4.0).** JUnit XML, coverage reports
(JaCoCo/Cobertura/lcov/go cover), and `reports/smoke.json` are what `snapshot`,
`check-coverage` and `smoke-ingest` read to turn "we ran tests" into a measured fact.
Keep it, commit it, and never delete or `.gitignore` it to get a clean-looking commit —
a repo with no `reports/` reads UNMEASURED, not "clean". (`uscha init`'s generated
`.gitignore`, kit 2.4.0, never lists `reports/` for exactly this reason.)

## Phase 5b — Rebuild test (optional; risk profile C+/E or periodic CI)

**WHEN THIS APPLIES:** the risk profile is **C+/E**, or the project schedules a periodic CI
rebuild, or the human asks whether the spec package is enough to regenerate the system. On any
other run this phase is skipped (it is optional, not every feature).

**If it applies, STOP and READ `references/rebuild-5b.md` (in this skill's folder) BEFORE you run
`rebuild --mode baseline` or `--mode compare`.** The procedure and the verdict thresholds
(COVERS / PARTIAL / DIVERGE) live only there.

## Phase 6 — PR (stop at merge)

**PR-request protocol (kit 2.10.0, ADR-058).** Whenever the human asks for a PR — in ANY
wording: "open the PR", "push and open a PR", "send it for review", "make a pull request" —
run the gate for EVERY repo FIRST, before any forge command:

```bash
python3 $QL phase --repo <REPO> --require pr-ready   # one call per repo
```

- **All green** → follow the checklist below.
- **Any red** → show the missing facts the engine printed, verbatim, and ask the human ONE
  question: *run the QA loop first to close them (recommended), or open a DRAFT PR now with
  the missing facts listed in its body?* Then do what they choose. If they choose the draft,
  record it right after opening it — it is an exception, and the ledger says so:
  `python3 $QL pr-opened-not-ready --repo <REPO> --requested-by <NAME> --note "<why now>"`.
- **Never open a ready-for-review PR while the gate is red** — not on an instruction to hurry,
  not because the change looks small. A DRAFT PR whose body lists the missing facts is the only
  PR the agent opens while red; marking it "ready for review" is the human's own act in the
  forge.
- **On Claude Code a hook enforces this (kit 2.12.0).** `guard-pr-gate.py` blocks `gh pr create`
  without `--draft`, `gh pr ready`, and a forge MCP create without `draft: true` while
  `qa_ledger.py pr-gate` reads red. A block is the gate speaking, not an obstacle: never route
  around it (`gh api`, a script, a browser) — open the draft, or run the QA loop.
- **Pushing a branch is not opening a PR.** A request to push is answered by pushing; it never
  implies a PR, and a PR request never implies skipping the gate.
- A repo declared `test_site: "ci"` (its suite runs only in CI) reads red locally until CI
  measures it: open a DRAFT and let the CI job — `test-run` + `phase --require pr-ready` against
  the committed ledger — be the gate.
- **The security gate (kit 2.22.0, ADR-068).** A project that declares `security.scanners` in
  `uscha.config.json` (gitleaks for secrets, osv-scanner for dependencies) has the engine RUN them:
  `python3 $QL security-scan` (exit 0 clear or advisory, 1 blocking, 2 UNMEASURED). It records the
  witnessed result with the tree stamp; `readiness` prints one `--- security` line and never scans.
  **A secret found on the branch blocks `pr-gate` in every mode** (INV-SECRET-02), and so does a scan
  that is stale or absent, in every mode (`security scan stale/absent: run security-scan`): rescan after
  any change, and scan last (a ledger write by another command, or a secret added to the ledger or the exceptions
  file, makes the scan stale). Fix the file and rescan, or ask the human for an exception — never write one yourself:
  `SECURITY-EXCEPTIONS.json` needs a fingerprint, a reason, who accepted it, an expiry date and
  `accepted_on` (mandatory; an entry without it does not count); no entry counts for more than 90 days from `accepted_on`, a missing
  `origin` is treated as an agent's, and `origin: human` / `confirmed` are a marker, not proof — the
  engine cannot tell who wrote an entry. What stops you is not the file: every exception silencing a
  finding and every change on the branch to the security configuration (the `security` block, the
  exceptions file, `.gitleaksignore`, `.gitleaks.toml`, `.osv-scanner.toml` / `osv-scanner.toml`) is listed in `pr-gate`
  and in the guard's message ("Security configuration changed on this branch - review before
  merging"): put that list in the PR description, the human reviewer is the check. A draft PR is not
  gated. In `security.mode: gate` a critical or high CVE with a fix, and a scanner that did not
  measure on a fresh scan (missing, timing out), block `pr-gate` and `check-terminado` too. A command
  that runs gitleaks needs `--ignore-gitleaks-allow`, and a gitleaks exit 1 with no finding is a scan
  error, not a clean scan. The engine never keeps a secret it finds (INV-SECRET-01): do not paste one
  into a ledger step, a note or an exception.

- **The method guard (kit 2.23.0, ADR-069).** The engine measures the drift from this method
  (`python3 $QL drift --json`, a pure read): code changed after the last witnessed `test-run`, or a commit after the last
  recorded review, BLOCKS the end of your turn; untagged tests / an unchanged `ACCEPTANCE.md`, an unconfirmed
  `origin: agent` decision and commits without a seal only advise. On Claude Code the `Stop` hook stops your first
  attempt to end a turn over blocking drift and names what is missing; ending the turn again passes and the engine
  records `drift_ignored`, which the human sees in `readiness` until the seal -- so close the gap (`test-run`, the review
  loop) instead. If leaving the method is deliberate, ask for it: `python3 $QL method-exit --reason "<why>"
  --requested-by agent` (it suspends NOTHING until a human confirms it in their own terminal with `method-exit --confirm
  <ID> --by <NAME>`; you never run `--confirm` or a `--requested-by` other than `agent`: a hook and the engine refuse).
  An exit suspends only that block -- never `pr-gate` or `check-terminado` -- lasts 8 hours (`method_guard.exit_ttl_h`) and
  ends with `method-resume`, which lists the drift to close before the seal. While one is open the breadcrumb says
  `[uscha · OFF-METHOD · ...]`. `method_guard.mode` (`block` | `advisory` | `off`) is the project's, and a change to
  ANY key of the block on your branch (`mode`, `ignore`, `exit_ttl_h`) is listed for the reviewer: never lower the mode or
  widen `ignore` to get a turn closed. Do not run `method-exit` with the agent marker removed (`env -u`, `unset`) or a
  flag the shell builds: the hook refuses it, and the exit is a human act.

- **Gate the PR on the DERIVED state (kit 1.18.0)** — per repo:

```bash
python3 $QL phase --repo <REPO> --require pr-ready   # exit 1 = the facts say no
```

`pr-ready` is a PHASE VALUE, not a subcommand — there is no `qa_ledger.py pr-ready`.
It is always read through `phase --repo <REPO> --require pr-ready` as shown above
(`qa_ledger.py pr-ready` alone is an argparse error).

The state is COMPUTED from the ledger (converged + green tests + zero
BLOCKER/CRITICAL + no open escalation), never self-declared — if it exits 1, the
output lists exactly which facts are missing; do NOT open the PR, close the gap.
A `spike/*` branch NEVER passes this gate (kit 1.19.0): spike code is disposable
by contract — its only legitimate output is an ADR with lessons, never a merge.
- **Before declaring TERMINADO, run the seal (kit 1.92.0, INV-T1 / ADR-038):**

```bash
python3 $QL check-terminado          # 0 = sealed · 1 = broken · 2 = UNMEASURED
```

  It recomputes, from the ledger and the tree, whether the recorded evidence still belongs to
  the code on disk: the repo subtree clean, no source-relevant change since the last
  snapshot's commit (a non-source difference — docs, the ledger, the reports themselves —
  seals with a `note` naming what moved; ADR-039), every ingested report still hashing to
  what was recorded. **Exit 1** — do not declare TERMINADO:
  re-run the evidence on the CURRENT state (`test-run --repo <REPO>`) and record why the
  seal broke. **Exit 2** — the seal is UNMEASURED (no git, or no snapshot recorded): say so
  plainly; an answer nobody could measure is not a TERMINADO either.
- Ensure conventional-commit history is clean.
- **List the agent-origin items that are still unconfirmed** in the PR body, under
  **Agent-origin, unconfirmed** (principle 6). `spec-check` names them with file:line;
  copy that list. An empty list is written as "none" — silence and "none" are not the
  same fact.
- **Cite the operability line** in the PR body, under **Operability** (kit 2.2.0, ADR-048):
  copy `readiness`'s `--- operability: ...` line verbatim, whichever four verdicts it
  carries. A reviewer should not have to ask whether this change ships with a release
  path, a reset and a RUNBOOK — and a red line in the PR body is a conversation, which is
  exactly the conversation two projects never had until their last week.
- Open the PR(s). Confirm CI is green.
- **STOP.** Present the PR link(s) and wait for the human to merge.

## Phase 7 — Smoke run (measured, kit 2.2.0, ADR-047)

**Evidence is executed, not narrated.** This phase used to end in a prose checklist, and
prose is exactly where a smoke run goes to die: "the jar served /admin", "the simulator
answered 200 in 6 ms" are an agent's sentences, believed because they are written
confidently. A real one cost a field team a release — every simulator run returned an
empty list because the database had no rows, and a smoke narrated as "verified" would
have hidden it behind a paragraph. So RUN the smoke paths (real endpoints, real user
flows, real device paths for this change) with the project's own tool, have that tool
write `reports/smoke.json`, and INGEST it:

```json
{"checks": [{"name": "AC-28 the jar serves /admin", "ok": true, "status": 200,
             "latency_ms": 6, "evidence": "curl -sS localhost:8080/admin | head -1"}]}
```

```bash
python3 $QL smoke-ingest --repo <REPO> --report reports/smoke.json   # exit 1 = a check failed
```

`name` and a boolean `ok` are the whole mandatory contract; `status`, `latency_ms` and
`evidence` are optional and never invented. A missing `checks`, an EMPTY list, or a check
without a name or a boolean `ok` is exit 2 naming it — a run that verified nothing is not
a clean gate. A failed check is a BLOCKER like any other fact gate: readiness ≤65,
convergence blocked, cleared by a later clean report. `smoke` is a FACT kind and never
runs advisory — a check either answered or it did not. Name a check `AC-nn ...` (the same
tag grammar a JUnit testcase name uses) and a green check inside a passing report closes
that criterion MEASURED; a failed one vetoes it, exactly like a red test.
`log-gate --kind smoke --verdict pass|fail|not-run` is the parity door for a smoke
measured elsewhere. `templates/smoke-report-example.json` in this skill's
folder is the reference report. If the human runs the smoke by hand, they still write the report: a
checklist a human ticked is evidence, a checklist an agent narrated is not.

**The PR body cites the gate** (phase 6): paste the `smoke-ingest` verdict line —
`<repo>/gate:smoke: PASS — 8/8 checks ok` — not a prose claim that the smoke passed.

## Phase 8 — Hand off to docs + retrospective

```bash
python3 $QL summary           # human-readable
python3 $QL summary --json    # machine-readable, includes post_merge_calibration
```

**Operability is MEASURED here, not promised (kit 2.2.0, ADR-048).** Release by CI, the
reset/seed script and the RUNBOOK used to live in this phase as PROSE, and prose is what
lets "we do that at the end" survive every gate the kit has. Run it, per repo, BEFORE
readiness so the record is in the ledger when the KPI renders:

```bash
python3 $QL operability --repo <REPO>          # exit 0 always; the gate is the profile's
```

It reads four FACTS out of the tree and never runs anything: a `.github/workflows` step
that runs the repo's **configured** test command, a workflow that publishes or attaches a
release asset, a `RUNBOOK.md` (`docs/` first) naming start/config/rollback/smoke in EN or
ES, and a `seed_command` the config declares whose script is on disk. Repo path first,
CONFIG ROOT second, and it NAMES which it read. A CI system it does not read (GitLab,
Jenkins, Azure) is reported `unknown` — never green, never red.

The POSTURE is the risk profile's, not the kit's: on **A/B** the record is `advisory`
(caps nothing, blocks nothing, never counted as `ok`); on **C/D/E** — where
`defaults.operability.gate` is `true` — a missing check is a BLOCKER that caps readiness
≤65, blocks convergence, and makes `phase --require pr-ready` refuse NAMING the missing
one. Do NOT hand-wave a missing check: write the workflow, write the RUNBOOK section,
declare the seed command. If the project genuinely does not want the gate, that is a
declaration (`defaults.operability.gate: false`), not a silence.

`readiness` then prints one conditional line — `--- operability: ci ok · release missing ·
runbook ok · seed missing (advisory)` — and that is the line you cite in the PR body.

**Readiness KPI — show this after finishing ANY task, not only full runs.** It measures
the STATE of the result (not effort spent), as a weighted score 0..100 with hard caps:

```bash
python3 $QL readiness --acceptance <ACCEPTANCE.md> --tools-per-cycle <count> --record
```

Always pass `--record` here (kit 1.47.0): it persists the score to `readiness_history`
(the mirador time-lapse) and the measured summary + loop odometer — derived phase, pass
count, plateau flag per repo — to `ledger["measured"]` (what the statusline reads).
Without it the trail starves: the mirador shows "no history yet" and the statusline
falls back to counting checkboxes. Recording is append-only facts, never a gate.

**Tick measured-but-unchecked boxes before closing (kit 2.4.0).** `readiness` reports
`measured_unchecked` (`--json`) / a `· measured but unticked: AC-...` line (default view):
AC-IDs the ledger already closed with a green, name-tagged test but whose `ACCEPTANCE.md`
checkbox is still `[ ]`. For every ID it lists, flip that box to `[x]` in `ACCEPTANCE.md` —
the engine measured it; ticking is bookkeeping, never the other way round. Then re-run
`readiness` and confirm the list is empty before the close block. This is ONE-DIRECTIONAL:
never tick a box the ledger has not closed (that would be narrating, and `readiness`
already reports narrated-but-unmeasured boxes separately as `narrated_only`) — a tick
without a green test stays narrated-only, not measured.

Right after readiness, run the spec-maintenance advisory (kit 1.66.0):

```bash
python3 $QL spec-drift --repo <REPO>
```

It searches the repo's own path first and the CONFIG ROOT (where `uscha.config.json` and
the ledger live) second, and NAMES which of the two it read — in a monorepo the single
`SPEC.md` at the root is the spec of every repo, and "no spec documents" used to be
indistinguishable from "no drift" (kit 2.2.0).

Milliseconds, deterministic, exit 0 always — it never gates, so running it every pass
adds zero ceremony. What it adds is VISIBILITY: the run lands in the ledger, so the
mirador card and `/uscha-status` show drift without anyone remembering the command —
the user this advisory exists for is precisely the one who never types it. If any doc
reads `SPEC_STALE`, mention it in the close block's `Blocks:` line as advisory context
(it blocks nothing; it informs the human's next conversation).

**Single-verdict view (kit 1.25.0, anti-ceremony).** By default `readiness` is ONE
screen: the verdict line, any conditional warning that actually fired (it speaks only
when it matters), and a `--- gates:` line that COLLAPSES every persisted gate record —
the per-language linter gates (the linter steps `static-run` wrote while its run is current) plus the discrete fact
gates (`gate:*` from `log-gate`, `rubric:grade`, `blocker:*` from `flag-blocker`) — into
`N ok / M bloqueando (repo/gate...)`. This
is presentation over facts already in the ledger — it never recomputes the score, so
the KPI is identical to before the rollup existed. When the acceptance file has traceable
AC-IDs, the default view also prints the honest **`acceptance measured: X%`** line (kit
1.28.0 — criteria closed by a green name-tagged test / total; the `measured_pct` field in
`--json`): the one "% done" the kit can sign, MEASURED not narrated, informational and
never a gate. With no AC-IDs it does not print (a % over bare checkboxes would be
narrated). Pass `--verbose` to expand the dimensions table, the acceptance/coverage/churn
summary and the per-repo breakdown.
Show the human the default; reach for `--verbose` only when they ask what is inside the
number.

Dimensions and default weights: acceptance (traced, MEASURED) 30, ADR/checkbox
completion 15, coverage 15, static gate 20, convergence 10, integration 10. A
lint-capable repo whose static gate NEVER ran scores that dimension UNMEASURED (0.0) —
silence is not success. Hard caps override the weighted score: tests red → ≤35,
BLOCKER/CRITICAL open → ≤65, unresolved escalation → ≤75 (held until
`resolve-escalation` — a recorded event, not an implication). A `CONSTITUTION.md`
breach does NOT reach the engine by itself: **you MUST log it** —
`flag-blocker --repo <REPO> --kind constitution --note "<invariant breached>"` — and
once logged it caps readiness ≤65 and blocks convergence until resolved with
`flag-blocker --repo <REPO> --kind constitution --resolve --escape-analysis
"Added a regression test for the invariant."`. Bands:
<50 NOT READY, 50–79 IN PROGRESS, 80–94 RELEASE CANDIDATE, 95–100 READY.

**Acceptance traceability (the DOMINANT dimension — kit 1.10.0).** Each ACCEPTANCE
criterion carries a stable ID: `- [ ] AC-01 — when X then Y`. A criterion counts as
CLOSED only when ≥1 GREEN testcase whose name carries the tag (`test_ac1_x`,
`testAC01X`, `"AC-01: ..."` — IDs normalize by number, `AC-01 == AC_1 == ac1`) exists
in the ingested JUnit reports AND no tagged testcase is red. Since kit 1.87.0 (ADR-036)
a FAMILY prefix is read the same way: `- [ ] AC-BC-07 — ...` closes on `AC-BC-07_x`,
`test_ac_bc_7_y` or `AC_BC_7` (normalized to `AC-BC-7`; the family needs a separator on
both sides — camelCase `testACBC07` is NOT a tag, and `AC-7-x` is still the bare `AC-7`). The checkbox is the
NARRATIVE; the testcase is the FACT — a checked box without a green tagged test shows
up as `narrated_only` and does NOT close (measured beats narrated, per criterion).
A JUnit report older than the repo's source code is treated as STALE (the code changed
after the tests ran) and is DISCARDED — a criterion backed only by stale reports stays
UNMEASURED, never falsely closed or vetoed (kit 1.31.0; surfaced as `stale_reports`).
Since 1.93.0 (ADR-039) that clock rule is not the only one: a report the clock rejects is still
FRESH when its `sha256` matches what the last `snapshot` recorded for it AND git shows no
source-relevant change since that snapshot's commit — so a clone, a `git worktree add`, a merge
or a CI checkout, which re-date every file without changing a byte, no longer un-measure green
evidence. Either rule suffices; with no git, no recorded commit or no recorded hash the clock
rule decides alone, exactly as before.
So: when you write the tests for a criterion, put its AC-n in the test name; run
`spec-check --acceptance ACCEPTANCE.md` up front (zero traceable criteria / duplicate
IDs block as structural FACTS). Files without IDs fall back to the checkbox ratio
with a warning (legacy mode — adopt incrementally).

**Heed the two readiness advisories (kit 1.14.0 — they recommend, never gate).**
`stall:` = gated findings flat or RISING for 3 agent cycles: more iteration is not
approaching the solution — stop iterating, go back to the ADR / re-plan WITH the human.
`stop-signal:` = every repo converged and zero blocking facts remain: what's left is
measurable debt (coverage/acceptance), not findings — raise "candidate to cut and go
to PR" to the human instead of polishing further.

ADR completion is parsed from the **acceptance task list** (markdown `- [x]`/`- [ ]`),
read-only — set the path via `config.defaults.acceptance_file` or `--acceptance`. Count
the WHOLE file (the CLI default); only pass `--section` if you have verified the heading
text matches your template exactly — a mismatched section silently zeroes a heavy
dimension. Present the single-verdict headline (the number, the capping blocker if any,
and the collapsed `--- gates:` line); add `--verbose` only if the human wants the
dimension breakdown behind the number. Cycles/regressions are churn (process health) and
are reported separately — they never raise readiness.

Optionally (on request — reporting, not part of the verified build) invoke the `uscha-sysdoc`
skill to generate the two-view HTML deck. Finish with a retrospective drawn FROM the
ledger summary: total steps, %fixed per tool, coverage, prod LOC vs test LOC, test
count, tests/kLOC, **first-time yield** (kit 1.27.0 — the Lean % of repos that cleared
QA on the first cycle with no second pass, regression or escalation; passive, derived
from the ledger, informational only — never a gate), plus concrete methodology
improvements.

## Escalation contract — STOP and ask the human when:

- The iteration cap is hit without convergence.
- Oscillation is detected (a finding set keeps returning).
- A previously-passing test now fails and the fix is non-trivial.
- Two tools give contradictory directives on the same code.
- A fix would require an architectural decision (ADR-level change).
- A change would breach the `CONSTITUTION.md` (an inviolable invariant) — never trade it
  away; changing the constitution is a separate, explicit human decision.

Record every escalation, and record its CLOSURE — the readiness cap holds until the
human resolves it:

```bash
python3 $QL escalate --repo <REPO> --reason "<what blocked + what you need from me>"
# ... human reviews/decides ... and the HUMAN closes it, in their own terminal:
python3 $QL resolve-escalation --repo <REPO> --human <NAME> --note "<how it was closed>"
```

Closing an escalation is a human act: **STOP and ask the human** to run `resolve-escalation`
(and the `--resolve` of `spec-doubt`, `spec-change-request` and `production-finding`) themselves.
The agent never runs them — a record that says the human decided is worth nothing if the agent
wrote it. Since kit 2.12.0 the engine holds the line: the four commands require
`--human NAME --note TEXT`, record `resolved_by`, and refuse (exit 2, nothing written) inside
Claude Code's shell (`CLAUDECODE=1`). Show the exact command, filled in, and ask the human to
paste it into their own terminal; never unset the marker to get past it.

A CONSTITUTION breach is escalated AND flagged as a first-class blocker:

```bash
python3 $QL flag-blocker --repo <REPO> --kind constitution --note "<invariant breached>"
# after the human decision:  flag-blocker --repo <REPO> --kind constitution --resolve
```

Never auto-merge, never silently exceed the iteration cap, never fix below the gate to
make the number look better.
