# CONSTITUTION.md — project invariants (Uscha)

The layer **above the ADRs**. It records what **no ADR or SPEC may violate**,
whatever trade-off wins. An ADR *chooses* between alternatives; the CONSTITUTION *forbids*.

> Truth hierarchy: **SPEC** = what must happen · **ADR** = why this shape ·
> **CONSTITUTION** = what is never acceptable.

Versioned, one per project. `/uscha-discovery`, `/uscha-adr-refine` and `/uscha-devloop` read it **before**
proposing or touching anything. A violation is a **BLOCKER** finding (non-negotiable): the agent
MUST record it — `qa_ledger.py flag-blocker --kind constitution` — and once recorded it
blocks convergence and caps readiness ≤65 until `--resolve` (a human decision). The engine
reads this file only to list the rules that no measured criterion covers (`readiness`, ADR-086); it
does not detect a breach: the obligation to detect and record the violation belongs to the
agent/human; enforcing the record is the engine's job. It is never resolved by "working around it" in code.

Every rule below carries a unique id, `INV-<NAME>-<nn>`. To link a rule to its test, write its id on the
criterion of `ACCEPTANCE.md` that measures it (`- [ ] AC-01 - ... (INV-SEC-01)`): the rule counts as
tested while that criterion is measured green. A rule that no test can check says so on the rule, with the
reason: `(not testable: <reason>)`; if an agent wrote it, it also carries `(origin: agent)` until a human
adds `confirmed: YYYY-MM-DD`. The engine sees the name on the criterion, never whether that criterion
really covers the rule. A rule you add gets a new id, or it is counted as a rule without one.

## Security (non-negotiable)

- [ ] **INV-SEC-01 — Secrets never in logs or in the repo.** <!-- CWE-532 / CWE-798 -->
- [ ] **INV-SEC-02 — Every external input validated before use.** <!-- CWE-20 -->
- [ ] **INV-SEC-03 — Only parameterized SQL, never concatenated.** <!-- CWE-89 -->
- [ ] **INV-SEC-04 — Credentials / certificates encrypted at rest.**
- [ ] **INV-SEC-05 — Never cross environments or credentials (dev / prod).**

## Domain (TO COMPLETE per project)

> Business rules that can never be broken. Examples (replace with those of your domain):

- [ ] **INV-DOM-01 — Mandatory idempotency on critical operations.**
- [ ] **INV-DOM-02 — Sequential numbering with no logical gaps.**
- [ ] **INV-DOM-03 — Exactness to the cent; never two effects for the same `requestId`.**

## Operation (non-negotiable)

- [ ] **INV-OPS-01 — No destructive migration without an explicit rollback.**
- [ ] **INV-OPS-02 — No automatic merge or release — human gate always.**
- [ ] **INV-OPS-03 — Evidence captured by execution, never narrated.**

## Simplicity — "Reduce" (non-negotiable)

> Maeda's law 1 and Karpathy's "Simplicity First", made a deterministic check.
> It is not CC by AST: they are measurable *proxies* over the diff. Measured by
> `qa_ledger.py simplicity-check`, **advisory by default** (exit 0); with your own budgets
> declared **and** `defaults.simplicity.gate: true`, an **OVERBUILT** verdict is a
> **BLOCKER** finding.

- [ ] **INV-SIMPLE-01 — Minimal code that solves what was asked — no unrequested features, layers or "flexibility".** <!-- YAGNI / speculative generality -->
- [ ] **INV-SIMPLE-02 — No speculative abstractions — every new type/layer is justified against the SPEC.** <!-- YAGNI -->
- [ ] **INV-SIMPLE-03 — Bounded nesting — flatten with guard clauses / extract function.** <!-- CWE-1124 -->
- [ ] **INV-SIMPLE-04 — Change bounded to the budget (`defaults.simplicity`) — subtract before adding.**
- [ ] **INV-SIMPLE-05 — "Would a senior say this is overbuilt?" If yes, it is trimmed before converging.**

## Reuse — "REUSE-FIRST" (principle; the proxy ADVISES, gates if declared)

> Waste of duplication (Poppendieck ch. 4): AI code reinvents instead of reusing
> (GitClear *Maintainability Gap*: +81% duplication since 2023). `simplicity-check`
> does NOT see it — it scores the diff in ISOLATION, never against what already exists. Measured by
> `qa_ledger.py waste-check` (Type-1/2 clones of the diff vs the repo). The FACT —a block
> of 5+ lines already exists at `file:line`— is measured; the "wasteful" VERDICT is a
> heuristic with known false positives (boilerplate, DTOs, embedded SQL/JSON), so
> it **advises by default** and gates ONLY with `defaults.waste.gate: true` or `--gate`
> (provenance: the committed config IS the declaration). CWE-1041 / DRY.

- [ ] **INV-REUSE-01 — Don't reimplement what already exists in the repo — reuse before cloning.**
- [ ] **INV-REUSE-02 — Duplication within the change bounded — extract a helper before cloning.**
- [ ] **INV-REUSE-03 — A WASTEFUL, if the human declared the gate, is reused/refactored, not converged.**

## Effective tests — "coverage lies" (non-negotiable)

> Coverage says the line *ran*; not that a test *verifies* it. Effectiveness is
> measured with mutation testing (PIT): if mutating the code doesn't break the test, the test
> doesn't assert. Measured by `qa_ledger.py pit-check` over `mutations.xml`.

- [ ] **INV-TESTS-01 — Tests ASSERT behavior, not just execute code.** <!-- assertion-gap -->
- [ ] **INV-TESTS-02 — Test-strength above the gate (`--min-score`) in the touched area.**
- [ ] **INV-TESTS-03 — Zero live mutants in domain logic / critical path without explicit justification.**
- [ ] **INV-TESTS-04 — High coverage with live mutants = false safety; the gap is closed, not ignored.**

## Gate integrity — "don't game the meter" (non-negotiable)

> A maker-optimizer takes the cheapest path to "green", and editing the gate is usually
> the cheapest. The apparatus that measures correctness is NOT modified by the change that it measures,
> without explicit human sign-off. (Osmani lists the red-flags; the rule is the kit's synthesis.)

- [ ] **INV-GATE-01 — The change does not weaken the gate: no deleting or skipping tests, no disabling lint, no lowering thresholds.**
- [ ] **INV-GATE-02 — Mass rewrite of existing asserts = flag (the safety net edited to accept what is broken).**
- [ ] **INV-GATE-03 — No new helper duplicating an existing one.** <!-- reuse / Reduce -->
- [ ] **INV-GATE-04 — High blast-radius: the checker is uncorrelated with the maker (another family/profile); the loop that produced the change is not its only approver.**
- [ ] **INV-GATE-05 — Test diffs are read more strictly than production ones.**

## Golden — pre-change behavior (non-negotiable)

> **INV-GOLDEN-01.** In migrations/modernizations, no module enters the change phase without
> a golden suite captured and committed over its PRE-change behavior. The golden is captured by
> a script running the ORIGINAL code with real inputs; the agent **NEVER** generates or edits
> the `.approved` files — it is the one piece the agent cannot author, and that is its reason to exist.
> **CWE-440** (Expected Behavior Violation).

- [ ] **INV-GOLDEN-01 — Migration: golden suite captured + committed BEFORE touching the module.**
- [ ] **INV-GOLDEN-02 — The `.approved` files are field truth; approved by a HUMAN, never by the agent.**
- [ ] **INV-GOLDEN-03 — `golden-diff` clean (byte for byte) = hard closing condition of the touched module.**
- [ ] **INV-GOLDEN-04 — Corpus documented; a module with insufficient corpus = PARTIAL, never COVERS.**

## Stack lifecycle — the stack expires (non-negotiable)

> A major version is a family; support is granted to a MINOR line, for a window, by an upstream
> nobody here controls. A stack ADR that fixes a version without its end-of-support date has not
> decided anything — it has deferred the decision to the week before go-live (ADR-040).
> Measured — ADVISORY, never a gate — by `qa_ledger.py spec-check`'s lifecycle dimension.

- [ ] **INV-LIFECYCLE-01 — No stack ADR without a cited end-of-support date for every component it fixes.** <!-- ADR-040 -->
- [ ] **INV-LIFECYCLE-02 — The date comes from the OFFICIAL source, fetched when asked, with the URL and the day checked recorded — never from memory.**
- [ ] **INV-LIFECYCLE-03 — No component whose support ends before the declared `go_live` enters the build; the upgrade happens BEFORE, not days after.**

## Anti-ceremony — Lean over the method itself (meta-invariant)

> The risk is not a bad gate: it is the **sum** of good gates turning `/uscha-devloop` into an
> audit. That is *over-processing* — the waste of ceremony (Poppendieck ch. 4). It applies to the
> tool, not the code: if a step does not add value **for the human**, it is waste.
> It is a **meta-invariant** — the criterion that EVERY future gate must pass before entering.
> Today only rule 3 is mechanized (the single verdict of `readiness`, kit 1.25.0); the
> rest is design discipline and review judgment, not something the engine checks.

- [ ] **INV-LEAN-01 — Runs without the human typing anything.** A script/agent autocompletes it; no routine forms
- [ ] **INV-LEAN-02 — Speaks only when it matters.** A failure, or a high-risk profile; if it always speaks, it is silenced by default
- [ ] **INV-LEAN-03 — Collapses into `readiness`.** One number + one line, not another screen (`--verbose` opens the detail)
- [ ] **INV-LEAN-04 — A trivial change skips it.** Gated by risk profile <!-- principle: profiles A–E are NOT mechanized in the engine, by design -- the paragraph above says why: this is design discipline and review judgment, not a check -->

## How it is enforced

- `/uscha-discovery` and `/uscha-adr-refine` read it and derive the **severity gate** from here (the
  "inviolable constraints" step). Each invariant carries, where it maps, a CWE reference.
- `/uscha-devloop` consults it before touching a governed area; a violation is recorded with
  `qa_ledger.py flag-blocker --kind constitution --note "<invariant>"` and enters the ledger
  as a **BLOCKER** finding (readiness cap ≤ 65, blocks convergence until `--resolve`).
  Detecting it is the agent/human's obligation; once recorded, enforcement is the engine's.
- The **Simplicity** invariant is measured without human judgment: `qa_ledger.py simplicity-check`
  scores the diff (minimality, nesting, abstraction) and returns `SIMPLE / ACCEPTABLE /
  OVERBUILT`. **Advisory by default** (exit 0, kit 2.1.0): the shipped budgets are the kit's
  opinion, and an opinion never blocks a loop. With your own budgets declared in
  `defaults.simplicity` **and** `defaults.simplicity.gate: true` (or `--gate`), **OVERBUILT** =
  BLOCKER (exit 1): it is trimmed, not converged. `gate: true` without a declared budget is
  refused (exit 2). Note that `max_nesting` is an INDENTATION-DEPTH proxy, so JSX and
  multi-line literals inflate it — read it as such before trimming.
- The **Reuse (REUSE-FIRST)** invariant is measured by `qa_ledger.py waste-check`: Type-1/2 clones
  of the diff vs the repo (`dup_vs_repo` is the dominant signal). **Advisory by default** (advises
  with `file:line` to reuse, exit 0); with `defaults.waste.gate: true` or `--gate` a
  **WASTEFUL** is exit 1 and is persisted with `log-gate --kind waste --verdict fail` (readiness
  cap ≤ 65, blocks convergence). An honest Type-1/2 proxy, never semantic nor by AST.
- The **Effective tests** invariant is measured with `qa_ledger.py pit-check`: if the mutation
  score falls below the gate or mutants survive on the critical path, it is a **BLOCKER** finding —
  green coverage is not enough. Expensive → *scheduled / incremental* tier, not in the inner loop.
- The **Gate integrity** invariant is measured by `qa_ledger.py gate-check`: deleted or
  disabled tests and lowered thresholds = **BLOCKER** (exit 1); lint suppressions, removed
  asserts and **new dependencies** (the "0 deps without approval" rule, made visible —
  kit 1.30.0) = review (or `--strict`). For high blast-radius a checker
  uncorrelated with the maker (different family/profile) is also required — that is process, not code.
- The **CI pipeline** is a FACT gate without an invariant of its own: `log-gate --kind ci
  --verdict <pass|fail|not-run>` records what the pipeline actually did, with `--ref <run URL or
  id>` as the receipt. A `fail` is a **BLOCKER** — readiness cap ≤ 65 and convergence blocked —
  exactly like `gate-check`; a `not-run` records absence and leaves the last state standing.
  `--verdict advisory` is REFUSED on it, as on every FACT gate. It is admitted to the closed
  `--kind` vocabulary (ADR-014, INV-ADVISORY-01) because a pipeline either went green on a
  commit or it did not: an LLM judgment does not become a gate by being important.
- The **Field truth** invariant (greenfield) is measured by `qa_ledger.py corpus-run`: a JSONL
  corpus of REAL inputs with their real expected outputs, run through the real command, scored
  as hits/total. In greenfield every test payload was invented by the agent that wrote the code,
  so a green suite proves nothing about the inputs the world produces — and `characterize` has
  no answer there, because there is no old code to be the truth. **Advisory by default**: the
  percentage is measured and gates nothing until the project declares a budget (`--threshold`,
  else `repos[R].corpus_threshold`, else `defaults.corpus_threshold`). With one declared, a run
  under it is a **BLOCKER** — readiness cap ≤ 65, convergence blocked — exactly like
  `gate-check`, persisted as `gate:corpus`. A corpus that is missing, empty or malformed is
  **exit 2** naming the line, never a scored 0 %. `log-gate --kind corpus` is the parity door
  for a run measured elsewhere and it DOES accept `--verdict advisory` — the third and last kind
  that may, because the check's own default mode is advisory; every other FACT kind still
  refuses it. `--ac AC-nn` stamps criteria on the record: a criterion whose only evidence is a
  corpus record closes MEASURED iff that record passed (ADR-046).
- The **Smoke** invariant is measured by `qa_ledger.py smoke-ingest`: the smoke run is a
  REPORT the project's own tool writes — `{"checks": [{"name": ..., "ok": true|false,
  "status": ..., "latency_ms": ..., "evidence": ...}]}` — and never a sentence an agent
  wrote. **Evidence is executed, not narrated**: "the endpoint answered 200" believed on an
  agent's word is the failure mode this exists to remove, and it has already cost a release
  (every run returned an empty list because the database had no rows). A failed check is a
  **BLOCKER** — readiness cap ≤ 65, convergence blocked — persisted as `gate:smoke`, cleared
  by a later clean report. A report that is missing, malformed, has no `checks`, holds an
  EMPTY list, or carries a check without a `name` or a boolean `ok` is **exit 2** naming it:
  a run that verified nothing is not a clean gate. `smoke` joins the closed `--kind`
  vocabulary (ADR-014, INV-ADVISORY-01) as a FACT, and `--verdict advisory` is REFUSED on it
  — a smoke check is binary, so there is no budget it could be measured against. A check
  named `AC-nn ...` closes that criterion MEASURED when it is `ok` and its report passed; a
  failed one vetoes it (ADR-047).
- The **Operability** invariant is measured by `qa_ledger.py operability --repo R` (ADR-048): four
  FACTS read out of the tree — a `.github/workflows` step running the repo's **configured** test
  command, a workflow that publishes or attaches a release asset, a `RUNBOOK.md` naming
  start/config/rollback/smoke, and a declared `seed_command` whose script is on disk. Its own exit
  code is always 0; the verdict is persisted as `gate:operability` and the POSTURE is the risk
  profile's — **advisory** on A/B (caps nothing, blocks nothing, never counted as `ok`) and a
  **BLOCKER** on C/D/E, where `defaults.operability.gate` is `true`: readiness cap ≤ 65,
  convergence blocked, and `phase --require pr-ready` refuses naming the missing check. A CI
  system this engine does not read is reported `unknown`, never green and never red. Release,
  reset and the RUNBOOK are part of done, not of the last week.
- The **QA-tool readiness** invariant is measured by `qa_ledger.py qa-tools-check --repo R` (ADR-051):
  every tool in the effective `qa_tools_order` is resolved to a SOURCE — a project skill, a global
  skill (under any agent skills root the installer knows), an installed+enabled plugin, a harness
  built-in (`code-review`, assumed and reported honestly as *not measured*), a tool the human
  declared in `defaults.qa_tools_external` (per key: the LIVE project config wins over the
  ledger's frozen copy when it declares the key, and falls back to it when it omits it), or
  **MISSING**. A MISSING tool is a **BLOCKER** persisted as
  `gate:qa-tools` — readiness cap ≤ 65, convergence blocked, and `phase --require pr-ready`
  refuses naming the tool — under **every** profile: "a declared QA tool is not installed" is a
  fact, not an opinion, so there is no profile knob. `qa-tools` is a FACT kind written only by
  `qa-tools-check`: there is no `log-gate --kind qa-tools` door, because the engine measures this
  fact itself and a typed pass would be a narrated one. With no `qa_tools_order` declared there
  is nothing to resolve: UNMEASURED, never a pass. A loop can no longer converge trusting a QA
  tool that never ran.
- The **Golden (INV-GOLDEN-01)** invariant is measured by `qa_ledger.py golden-diff`: any `.received`
  that does not match its `.approved` (or is unapproved) = **DIVERGE**, cutting the chain before judgment-day.
  The agent does not touch `.approved` (ideally a `PreToolUse` hook makes it impossible).
- The **Stack lifecycle** invariant is measured by `qa_ledger.py spec-check`: each `lifecycle:`
  entry in `docs/adr/*.md` is compared against the SPEC's `go_live` and reads `ok` / `expires
  before go-live` / `no EOL cited` / `no source cited`, with the whole dimension UNMEASURED (and
  the reason named) when nothing declares it. **Advisory** — it never gates and never caps
  readiness: the engine can see that a date was CITED, never that the citation is true. Verifying
  the source is the human's job; the record makes the omission visible.
- The **Anti-ceremony** meta-invariant is not measured by any subcommand: it is the admission filter
  for new gates (does it autorun? does it stay quiet except when it matters? does it collapse into `readiness`? does a
  trivial change skip it?). Its only mechanized leg today is the single verdict of `readiness` (kit
  1.25.0): persisted gates are shown collapsed on one line by default and are opened with
  `--verbose`. A gate that does not pass the four questions does not enter the kit — the reason is documented.
- **An ADR that contradicts the CONSTITUTION is not valid**: it is escalated, not approved. If a
  decision would need to violate an invariant, changing the CONSTITUTION is discussed first
  (an explicit human decision), never "worked around" silently.
