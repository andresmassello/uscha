# ACCEPTANCE — uscha applied to itself

The kit exists to make a project's quality **measured** rather than narrated. This file turns
that same discipline on the kit's own repository: each criterion below closes only when a
green test case named `AC-nn` exists in an ingested JUnit report — a checkbox ticked by hand
is recorded as `narrated-only` and does not close.

The evidence is emitted by `uscha-kit/tests/smoke-engine.sh` (the acceptance block at the end
of the suite) into `uscha-kit/reports/junit/`. It is captured **by execution**: the report is
written by the run itself, never by hand.

## Criteria

- [x] AC-01 — The Codex plugin manifest (`uscha-kit/.codex-plugin/plugin.json`) points at the one
  canonical skill tree (`"skills": "./.claude/skills/"`), that tree holds every skill's `SKILL.md`,
  and no second copy exists. A Codex user and a Claude Code user run the same files, because there
  is only one set. *(Rewritten 2026-11-27, 2.21.0: until 2.20.2 this criterion said the byte-identical
  mirror `uscha-kit/skills/` equalled the canonical tree; the mirror is gone -- see `AC-UX-30..35`.)*

- [x] AC-02 — The six version surfaces (`uscha-kit/VERSION`, `uscha-kit/uscha.config.json`, both `plugin.json`,
  `marketplace.json`, `package.json`) all agree, and a `CHANGELOG-<version>.md` exists for the
  declared version. A release that disagrees with itself cannot be trusted about anything else. (INV-VERSION-01)

- [x] AC-03 — The kit and its docs contain zero references to client or private project names. (INV-ANON-01)
      <!-- Re-ticked 2026-07-26, and this time it is MEASURED, not declared. It was a
           hand-ticked green over a FALSE criterion (4 tracked files carried names) while the
           gate itself read UNMEASURED. Two holes, both closed: the list is now committed as
           SHA-256 hashes (.uscha-private-names.sha256), so CI runs the criterion instead of
           emitting <skipped/>; and the scan covers every TRACKED file in the repo, not just
           uscha-kit/ + README.md -- which is why it never saw audits/ or formats/. Proven by
           mutation: planting a listed name in a tracked file turns AC-03 red. -->
  What ships is generic, or it leaks.

- [x] AC-04 — The engine stays model-agnostic: `qa_ledger.py` never reads tokens, model names,
  or vendor telemetry. Any model-reported number enters through an adapter, never the engine. (INV-MODEL-01)

- [x] AC-05 — Every published ES document directly under `docs/` (top-level `*.html` and `*.md`;
  subfolders such as `docs/adr/` are not covered) has its `-EN` twin (`X.ext` ↔ `X-EN.ext`). The one
  exemption is `docs/CROSS-PLATFORM.md`, written in English with no ES original. The twins travel
  together, or one of them silently rots. (INV-TWIN-01)

- [x] AC-06 — The smoke suite finishes with zero failures. It is the gate every engine change
  must pass before a commit exists. (INV-SMOKE-01)

## Fast-path (Phase 1) — feature acceptance, closes on green `AC-FP-nn` tests in ingested evidence

Numbering follows the originating handoff for traceability; **AC-FP-04 is deliberately absent**
(the golden-touched veto is deferred — ADR-004 records why; the direct fixture case is covered
by `**/*.approved` in `protected_paths`, exercised by AC-FP-03).

- [x] AC-FP-01 — diff within all thresholds, no protected paths → `fastpath-eval` verdict `ALLOW`.
- [x] AC-FP-02 — diff exceeding `max_loc_delta` by 1 → `DENY`, breakdown names `max_loc_delta`.
- [x] AC-FP-03 — diff touching one file matching `protected_paths` → `DENY` regardless of size.
- [x] AC-FP-05 — fast-path run whose diff later grows past a threshold → state `ESCALATED`,
  PR step blocked, both ledger records present.
- [x] AC-FP-06 — fast-path run with no asserting test in evidence → criterion open, readiness
  capped (via the existing cap mechanics).
- [x] AC-FP-07 — the ledger entry for a fast-path verdict carries: mode, verdict, and every
  signal with value + threshold + source + timestamp.
- [x] AC-FP-08 — `fast_path` block absent from config → behavior identical to the previous
  release (golden-anchored BEFORE implementation, via `/uscha-characterize`).
- [x] AC-FP-09 — human override to full path works; no mechanism can force `ALLOW` over `DENY`. (INV-RIGOR-02)
- [x] AC-FP-10 — no git repo, or unresolvable merge-base → `DENY` with the reason named
  (fail-closed: "could not measure" never grants the shortcut).
- [x] AC-FP-11 — `fastpath-eval` without `--intent` is a dry-run: verdict reported, no
  fast-path mode entry recorded in the ledger.

## Spec-drift (Phase 2) — feature acceptance, closes on green `AC-SD-nn` tests in ingested evidence

Advisory by design (ADR-005): drift detection is a heuristic, and a guess advises, never gates.

- [x] AC-SD-01 — governed file newer than its spec beyond `max_lag_days` → `SPEC_STALE`
  advisory listing the newer files.
- [x] AC-SD-02 — spec newer than all governed files → no advisory.
- [x] AC-SD-03 — spec without `governs:` frontmatter → `UNMAPPED`, distinct from clean.
- [x] AC-SD-04 — advisory present → readiness score numerically unchanged.
- [x] AC-SD-05 — a spec declaring `governs: []` reports **`NO-CODE`**, distinct from both
  `UNMAPPED` and `CLEAN`: a negative decision governs no code, and saying so is a declaration,
  not an omission. Found by running `spec-drift` on this repo's own ADR-004.

## Golden coverage (Phase 1.5) — feature acceptance, closes on green `AC-GM-nn` tests

Unblocks the veto ADR-004 deferred, with the mapping DERIVED BY MEASUREMENT (ADR-006).
Opt-in via `defaults.fast_path.forbid_when_golden_touched`; fail-closed once declared.

- [x] AC-GM-01 - veto undeclared -> no `golden_touched` signal, and the verdict for a given
  diff is identical to the pre-feature behavior.
- [x] AC-GM-02 - veto declared + manifest absent (or a golden with no entry) -> `DENY`
  naming `golden_touched`.
- [x] AC-GM-03 - veto declared + diff touches a file the manifest maps to a golden -> `DENY`,
  breakdown naming the golden and the file.
- [x] AC-GM-04 - veto declared + diff touches only unmapped files -> the signal passes; the
  other signals decide the verdict.
- [x] AC-GM-05 - the signal's `source` carries the capture commit and the coverage tool
  version recorded in the manifest.
- [x] AC-GM-06 - malformed manifest -> exit 2 (config error), never a silent "no mapping".
- [x] AC-GM-07 - capture with `coverage.py` unavailable -> no map is written; an empty map
  that would read as "covers nothing" is never produced.
- [x] AC-GM-08 - `golden-coverage` under a real `coverage.py` records a MEASURED map that
  includes a file the harness reaches only through a **subprocess** (the boundary a
  parent-only instrumentation cannot see) and excludes one it never executes, with the
  capture commit and tool version recorded. Added after the first seven were written: they
  all measured the veto's CONSUMPTION and left its PRODUCTION -- the actual measurement --
  unmeasured.

## Evidence origin (ADR-007) - feature acceptance, closes on green `AC-EP-nn` tests

Provenance, not a gate: the snapshot records WHERE it was measured. Nothing scores, nothing
blocks. The worktree clean-room the handoff proposed is deferred, with reasons, in ADR-007.

- [x] AC-EP-01 - snapshot in a clean git repo -> `origin.commit` equals `git rev-parse HEAD`
  and `origin.dirty` is false.
- [x] AC-EP-02 - snapshot with an uncommitted change -> same commit, `origin.dirty` true
  (untracked files count as dirty).
- [x] AC-EP-03 - "could not measure" -> both null, NO CRASH, and `dirty` NOT false, in all
  three shapes: a directory that is not a git repo, a configured repo path that does not
  exist, and git absent from PATH. An unmeasurable tree state must never read as clean.
- [x] AC-EP-05 - the answer is scoped to the repo path: a repo entry pointing at a
  subdirectory of a larger working tree does not inherit the outer repo's dirtiness.
- [x] AC-EP-04 - the readiness score is numerically identical with and without the field.

## Clean-room (ADR-008) - feature acceptance, closes on green `AC-CR-nn` tests

Opt-in: `defaults.clean_room` absent or `mode: "off"` and the gate does not exist. Declared
`final`, `pr-ready` requires a GREEN clean-room run pinned to the current HEAD.

- [x] AC-CR-01 - suite green in the maker's tree but red at the candidate SHA -> clean-room
  RED and `pr-ready` blocked.
- [x] AC-CR-02 - a green run records `ok`, `status`, `ref` and a wall-clock.
- [x] AC-CR-03 - a new commit after a green run -> the previous evidence is stale for the
  gate; `pr-ready` blocked until it is re-run.
- [x] AC-CR-04 - `worktree_sha` recorded equals the candidate SHA.
- [x] AC-CR-05 - no leftover uscha worktree after a run.
- [x] AC-CR-06 - block absent -> `pr-ready` unchanged, AND the gate's effect is
  ATTRIBUTABLE: the same ledger returns pr-ready with the gate off, is blocked with it
  declared, and opens again once a green clean-room exists for HEAD.
- [x] AC-CR-07 - a failing `--setup` -> `SETUP_FAILED`, distinct from a red suite.
- [x] AC-CR-08 - with the gate declared, `phase --repo integration` returns a phase verdict,
  not a config-error crash. `integration` is a synthetic scope never present in
  `config["repos"]`; the gate resolved its path without the guard every other call site uses.
  Added after a fresh review reproduced the crash -- the criteria measured the feature and
  left the scope it runs in unmeasured.

## Reverse discovery, slice 1 (ADR-009/010/011) - feature acceptance, closes on green `AC-RD-nn` tests

Planned via `/uscha-adr-refine` against the sanitized reverse-discovery handoff - criteria
before implementation, as always, and unticked while that was still the whole story. It is not:
the code shipped in 1.64.0 and every criterion below has closed on its own green `AC-RD-nn`
case since (measured by T120, sidecar `.curation-cases.json`). Slice 2 (declared oracle
divergences, spec-id, roundtrip) has its own section below and shipped in 1.65.0.

- [x] AC-RD-01 - candidate spec with valid `evidence`/`confidence` frontmatter accepted;
  malformed frontmatter -> exit 2.
- [x] AC-RD-02 - an `evidence.refs` entry that does not resolve to a real `file:line(s)` ->
  candidate invalid, named.
- [x] AC-RD-03 - any candidate without a ledger verdict -> forward blocked, the reason names
  the candidate (the INV-CURATION-01 gate, measured).
- [x] AC-RD-04 - malformed `BEHAVIOR-LEDGER.md` (bad shape, unknown verdict, missing ADR
  ref) -> exit 2, never a silent "no verdicts".
- [x] AC-RD-05 - editing an existing ledger row -> append-only violation detected against
  git HEAD, named; without git the check reports UNMEASURED, never pass.
- [x] AC-RD-06 - `preserve` / `fix` / `undefined` produce three distinct, verifiable
  promotion effects.
- [x] AC-RD-07 - feature unused (no `discovery/`, no ledger) -> behavior identical to the
  prior release, and `cmd_spec_drift` untouched (ADR-011).

## Reverse discovery, slice 2 (oracle) - feature acceptance, closes on green `AC-RD-nn` tests

The `fix` verdict reaches the oracle: expected divergences are DECLARED
(`golden.divergences.json`, one ADR + reason each), never tolerated implicitly.
`roundtrip` is advisory coverage by embedded id - deliberately NOT semantic matching
(ADR-011: that stays out until it can be measured).

- [x] AC-RD-08 - an undeclared divergence still blocks; a DECLARED one reads
  `expected_divergence`, named with its ADR, and the verdict is CLEAN.
- [x] AC-RD-09 - declared divergent but byte-identical -> red, the reason names the ADR:
  the fix the declaration describes is not in the output.
- [x] AC-RD-10 - malformed `golden.divergences.json` -> exit 2, never a silent
  "no declarations".
- [x] AC-RD-11 - `roundtrip` reports promoted-candidate coverage by `uscha-spec:` id,
  lists the missing, and exits 0 - advisory end to end.
- [x] AC-RD-12 - `roundtrip` persists its latest state to the ledger and `dashboard --json`
  carries it ONLY when a run exists (virgin-ledger schema unchanged): an advisory that
  evaporates on exit is invisible to every read surface, which defeats the point.
- [x] AC-RD-13 - the three curation-family commands (`spec-drift`, `curation-check`,
  `roundtrip`) accept the SYNTHETIC `integration` scope and return a verdict, never a
  config-error crash. Second recurrence of the 1.63.0 class; the guard is now a helper
  (`_scope_path`) instead of a per-site pattern.

## SYSTEM-FACTS (T0, ADR-012) - feature acceptance, closes on green `AC-SF-nn` tests

Published claims become compiled artifacts of derived facts. Founding fixture: the site
claimed 1.65.0/32 subcommands while the repo was at 1.67.0/35 - live factual drift in the
project about factual drift.

- [x] AC-SF-01 - `facts` derivation is deterministic: two runs over an unchanged repo are
  byte-identical, and the facts come from the artifacts (parser introspection, tree
  inventory), never from prose.
- [x] AC-SF-02 - an injected wrong claim -> `facts --check` exits 1 naming file:line, the
  claim and the derived fact. (INV-TRUTH-01)
- [x] AC-SF-03 - a stale committed `SYSTEM-FACTS.json` is itself drift, named.
- [x] AC-SF-04 - correct claims + fresh facts -> exit 0, and the list of the kit's README names every subcommand of the parser and no other.
- [x] AC-SF-05 - the engine in the Codex plugin layout the installer staged up to 2.30.0 (`<plugin>/skills/uscha-devloop`, `VERSION` at the
  plugin root; the suite builds that tree, the repo carries no copy) derives the same
  version, subcommands and skills: a fixed-depth root walk made runtime behavior diverge by install location
  (version null, 0 skills, silently). Root is now found by marker, and facts that cannot
  locate their own VERSION exit 2 instead of emitting nulls.

## Diamond M1 (ADR-013/014) - closes on green `AC-DD/AC-CU/AC-FV` tests

Shipped in 1.69.0 (criteria preceded the code by one session). Namespace
note: the originating handoff numbered these `AC-RD-nn`, which collides with the thirteen
criteria already shipped under that prefix; renamed at planning time (ADR-013).

- [x] AC-DD-01 - discovery over a fixture emits a well-formed CANDIDATE-DELTA; every OBS
  carries id, type, evidence_class, provenance.
- [x] AC-DD-02 - an inference-only statement is `narrated`, never `static`/`measured`.
- [x] AC-DD-03 - a statement backed by an ingested characterization run is `measured`, run
  timestamp in provenance.
- [x] AC-DD-04 - re-running discovery on an unchanged fixture yields byte-identical OBS IDs.
- [x] AC-DD-05 - an OBS matching an existing canonical item carries `canonical_match`;
  unmatched carries null.
- [x] AC-DD-06 - the rendered `.md` twin regenerates from the JSON; hand edits are
  detectably overwritten.
- [x] AC-DD-07 - `discover --path` bounds the mechanical scans to the subtree; a bound
  matching no tracked file is a named refusal; the bound is recorded in the delta (and
  surfaced in the human-facing twin; sealed).
- [x] AC-CU-01 - promote over a delta with one uncurated OBS -> refusal naming it; ledger
  unchanged. (INV-CURATION-01)
- [x] AC-CU-02 - `preserve` promotes into the canonical package with `derived_from` lineage.
- [x] AC-CU-03 - `fix` never enters the canonical package; an ISSUES-DEFERRED entry exists.
- [x] AC-CU-04 - `undefined` appears as open in the status readouts.
- [x] AC-CU-05 - re-curation supersedes without deleting; both records retrievable.
- [x] AC-CU-06 - no CLI/skill path performs curation without an explicit human verdict per
  OBS (absence of batch-accept asserted).
- [x] AC-CU-07 - the view `discover` renders (`discovery/CANDIDATE-DELTA.md`) is not a candidate while `CANDIDATE-DELTA.json` is beside it: with every observation judged (`undefined` counts) `curation-check` exits 0, `promote` succeeds, `phase --require pr-ready` exits 0 once the reviews are current, and `phase`, `roundtrip` and `dashboard` never name the view; without the JSON the view is reported as malformed, in a message that says the delta is missing and to run `discover`, and `curation-check`, `phase` and `promote` all refuse; a fresh `discover` leaves no format error. (origin: agent, confirmed: 2026-12-14)
- [x] AC-CU-08 - `curation-check` also reads the typed delta, as `phase` does: exit 1 naming the observations without a verdict, exit 2 when the delta is malformed or edited, exit 0 when all have one; next to ADR-009 candidates the worst state wins (2 over 1 over 0), `--json` adds `delta` (null when there is none), and a project with no delta prints what it printed before. (origin: agent, confirmed: 2026-12-14)
- [x] AC-CU-09 - INV-CURATION-01 is not weakened by AC-CU-07: a hand-written candidate with no frontmatter is still exit 2 and named by `curation-check` and `phase`, a file whose name only resembles the view (`CANDIDATE-DELTA-OLD.md`) is still a candidate, and a pending observation, an edited delta and a view without its delta each still stop `phase` and `promote`. (origin: agent, confirmed: 2026-12-14)
- [x] AC-FV-01 - fidelity emits all v0 dimensions with per-dimension provenance.
- [x] AC-FV-02 - a file with no canonical/OBS lineage -> `unexplained_code` > 0, file named.
- [x] AC-FV-03 - configuring any advisory-class dimension as blocking -> engine refusal
  (INV-ADVISORY-01).
- [x] AC-FV-04 - `curation_closure` < 1.0 whenever uncurated OBS exist; 1.0 only when none.
- [x] AC-FV-05 - the measured dimensions are deterministic: same inputs, same numbers.
- [x] AC-FV-06 - fidelity respects the delta's `--path` bound: mechanical dimensions
  measure only files under the bound, and the scope is named in each provenance.

## Diamond M2 (ADR-015) - the canonical package extracts into a typed graph

- [x] AC-IR-01 - `ir-extract` over a fixture emits a well-formed typed graph; every node
  carries id/type/source, every edge has resolvable endpoints.
- [x] AC-IR-02 - a line that cannot be deterministically typed lands in `untyped`, is
  counted in the UNTYPED rate, and is never given a guessed id.
- [x] AC-IR-03 - native ids are reused (AC-nn, ADR-nnn, INV-*); edges derive from real
  references; re-extraction over unchanged sources is byte-identical.
- [x] AC-IR-04 - `ir-render` regenerates the human view; extract -> render -> extract is
  content-stable for the structured parts.
- [x] AC-IR-05 - an unknown `schema_version` or a hand-edited graph is `exit 2`, never
  mis-read.
- [x] AC-IR-06 - `fidelity --ir` answers `curation_closure` as a graph path query and
  reproduces v0's FIELD-RUN-001 number.
- [x] AC-IR-07 - `ir-extract` takes its `INV` nodes from the same reader of `CONSTITUTION.md` as `readiness`: the same ordered ids, whole (never `INV-SEC` out of `INV-SEC-01:`), for the plain bullet and the checkbox, a title that wraps, with a fenced block and an HTML comment read by neither, over the shipped template and this repo's file. (origin: agent, confirmed: 2026-12-14)

## Diamond M3 (ADR-016) - the LLM is a compiler with a validated output contract

- [x] AC-CC-01 - a well-formed compilation over the reference IR passes `compile-validate`;
  every trace_manifest id resolves to an IR node and every unit hash matches disk.
- [x] AC-CC-02 - the manifest cannot lie: a trace_manifest id that is not an IR node, a unit
  whose file/hash does not match disk, and a hand-edited seal each `exit 2` naming the fault.
- [x] AC-CC-03 - a `canonical_ir.ir_hash` this repo cannot reproduce is refused (`exit 2`); a
  compilation never validates against an absent or stale IR.
- [x] AC-CC-04 - a degenerate manifest (everything traces to everything) and an empty
  `unresolved_intent` are flagged `advisory` and printed, and `compile-validate` still exits
  0 — statistics never gate (INV-ADVISORY-01).
- [x] AC-CC-05 - `compile-ingest` records each `unresolved_intent` as an append-only,
  content-addressed `UINT-` object with an `ISSUES-DEFERRED.md` mirror; re-ingest supersedes,
  never duplicates.
- [x] AC-CC-06 - by-construction `unexplained_code`: a source unit absent from the
  trace_manifest is named and counted in the compilation's ingest record.
- [x] AC-CC-07 - two reference compilations produced by two different models both pass
  `compile-validate`; the contract is backend-blind.

## Diamond M4 (ADR-017) - a bounded subsystem's identity is its canonical package + a withheld oracle

- [x] AC-BS-01 - `bootstrap-oracle` runs the withheld oracle against a compiled implementation
  and exits 0 iff every case matches its expected exit; the canonical system passes all-green.
- [x] AC-BS-02 - the oracle is decisive and names divergences case-by-case: an implementation
  that allows a case the contract blocks fails, `exit 1`; the runner consults no model.
- [x] AC-BS-03 - the maker≠checker wall is asserted mechanically: no compiled source references
  the withheld oracle or its cases.
- [x] AC-BS-04 - the three round-1 compilations pass `compile-validate` against the pinned
  canonical IR (the compile interface is M3's contract).
- [x] AC-BS-05 - `bootstrap-variance` reports per-impl metrics and pairwise divergence proving
  the implementations genuinely differ; advisory, never a gate.
- [x] AC-BS-06 - the S-gap loop is measured and bounded (N=2): a round-1 divergence records its
  failing cases to the ledger, and the improvement round makes at least one independent
  recompilation oracle-green; partial convergence is reported, not chased.

## Diamond M5 (ADR-018) - the Diamond Bench: regeneration fidelity across archetypes

- [x] AC-DB-01 - `bench` over the bench directory emits a per-archetype verdict table and writes
  `DIAMOND-BENCH.md`; every number traces to a compile-validate/bootstrap-oracle run.
- [x] AC-DB-02 - each entry's withheld oracle is discriminating: a degenerate stub scores below
  the real compilers and never all-green; an entry whose oracle a stub satisfies is `FAIL`.
- [x] AC-DB-03 - a `PASS` entry has >=3 oracle-green compilations that genuinely differ; a
  near-identical (byte-identical) convergence is `FAIL`, not `PASS`.
- [x] AC-DB-04 - model identities are anonymized in the headline table; the raw identity mapping
  is present in the per-entry data.
- [x] AC-DB-05 - an entry with no compilations yet is `PENDING`, counted, never silently
  dropped; the bench reports honestly on a partial set.
- [x] AC-DB-06 - no compiler input references any oracle; the maker≠checker wall holds across
  every bench entry.

## Diamond controlled-language (ADR-019) - free prose vs EARS+STE, same withheld oracle

- [x] AC-CL-01 - `lang-compare` over the two arms emits `CONTROLLED-LANGUAGE-REPORT.md` with
  per-arm oracle/variance/unresolved_intent and the three deltas; every number traces to a run.
- [x] AC-CL-02 - the oracle-identity invariant holds: two arms with differing oracle files are
  refused (`exit 2`), naming the mismatch — the comparison is apples-to-apples by construction.
- [x] AC-CL-03 - both arms' three compilations `compile-validate` against their pinned IR; no
  compiler input references the oracle (the maker≠checker wall holds across both arms).
- [x] AC-CL-04 - the verdict is behaviour-first: reduced variance WITH a behavioural regression
  (a lost all-green or a mean pass-rate drop) is `MIXED`, never `REDUCED`; a zero delta is
  `NO EFFECT` — the regression cannot be masked as a win.
- [x] AC-CL-05 - the `unresolved_intent` specificity proxy is deterministic and per-arm
  (distinct `ir_region`s + mean rationale length), reproducible across runs.
- [x] AC-CL-06 - the reference guard passes the shared oracle unchanged, and arm-B's IR differs
  from arm-A's while the oracle is byte-identical (authoring changed, behaviour held fixed).

## Diamond Bench v0.2 (ADR-020) - nine archetypes

- [x] AC-BG-01 - each of the five new entries (rest-handler, crud-store, worker, ui-render,
  protocol-adapter) has canonical/ + pinned IR + withheld oracle + committed stub, and `bench`
  reports all nine entries with a verdict (no PENDING at ship).
- [x] AC-BG-02 - every new oracle rejects both its degenerate stub AND a plausible-wrong
  implementation violating a SPEC-named sharp edge, checked before any compilation ran.
- [x] AC-BG-03 - all 20 new compilations (five entries x four compilers since ADR-042)
  `compile-validate` against their entry's pinned IR; no compiler input references any oracle -
  the cross-vendor arm's source is held to the same maker!=checker wall as the three Claude
  arms; `unresolved_intent` is each model's verbatim return.
- [x] AC-BG-04 - the worker entry's SPEC states the deterministic-scheduling boundary
  explicitly; the bench/changelog carry it as a named limitation.
- [x] AC-BG-05 - the discrimination evidence is committed and reproducible: every
  plausible-wrong implementation under each new entry's wrong/ scores below oracle-green, run
  by the suite itself — a red run of a committed fixture, not a prose note.

## Controlled-language v0.2 (ADR-021) - the control arm and the confound kill

- [x] AC-CL2-01 - parser-controlled is an EARS+STE re-expression with its own IR (differs from
  parser-free's) while the oracle is byte-identical; all six new compilations compile-validate;
  no compiler input references any oracle.
- [x] AC-CL2-02 - the control comparison (parser-free vs parser-controlled) measures NO EFFECT
  with both arms 3/3 oracle-green — the instrument can show nothing where nothing is expected.
- [x] AC-CL2-03 - the de-confounded comparison (guard-free-r2, byte-matched scaffolding, vs
  controlled) measures REDUCED with the variance delta beyond the margin — v0.1's signal
  survived its confound.
- [x] AC-CL2-04 - the three generated reports exist (v0.1, control, de-confounded); every
  number traces to a run.

## Fidelity per compiler (ADR-022) - reverse discovery applied to each compiled artifact

- [x] AC-FC-01 - `bench --fidelity` emits the descriptor for every compilation; without the
  flag, no descriptor appears and output is unchanged.
- [x] AC-FC-02 - `static_surface` comes from the M1 static extractor over the compiled source
  and is deterministic across runs; `oracle_passrate` and `trace_coverage` match independent
  recomputation from the bench's own artifacts.
- [x] AC-FC-03 - `curation_closure` is the literal UNMEASURED where no human verdict exists,
  and exactly judged/total where one does (never any other shape, never a fabricated 0.0);
  the descriptor never changes any verdict.

## Controlled language v0.3 (ADR-024) - replication across archetypes

- [x] AC-CL3-01 - both new archetype pairs: arms compiled blind, same generation, oracle
  byte-identical across arms; every compilation validates against its arm's IR and carries a
  non-empty `unresolved_intent`, distinct across the three models.
- [x] AC-CL3-02 - `lang-compare` verdicts pinned over the committed fixtures: state-machine
  NO EFFECT (deltas inside the margins), transformer WORSE (an oracle-green lost; the
  divergence is the withheld `extra-field-tolerated` case on the controlled opus
  compilation); interpreter-stable across 3.8 and 3.13.
- [x] AC-CL3-03 - the v0.3 summary states the aggregate as "1 of 4" with per-archetype rows;
  the WORSE row publishes with the same prominence as the REDUCED.

## Bench curation (ADR-023) - the human verdict extended to machine-generated code

- [x] AC-BC-01 - `bench-curate` records one verdict per call and appends (a superseding
  verdict keeps the earlier record); batch input, an unknown observation and a malformed
  store are refused with exit 2 (fail-closed, never degrade).
- [x] AC-BC-02 - `bench --fidelity` reports measured `curation_closure` (judged/total) for
  compilations with at least one verdict and the literal UNMEASURED for the rest; verdicts
  never change.
- [x] AC-BC-03 - a fixture edit after curation invalidates the stale observation id:
  `bench-curate` refuses the verdict and `--list` shows the divergence as STALE.
- [x] AC-BC-04 - `bench-curate --compilation` is a backward-compatible alias of `--dir`
  (both resolve to the same `dest`): `--compilation c-opus --list` produces byte-identical
  stdout and exit code to `--dir c-opus --list`.

## Slack hypothesis (ADR-025) + lang-compare IMPROVED verdict (ADR-026)

- [x] AC-SH-01 - the `scheduler` bench oracle discriminates: the degenerate stub is red, EVERY
  `wrong/` implementation (each breaking exactly one rule) is red, and the bench's own
  discrimination gate over the entry agrees; the reference passing 100% is evidenced by the
  `c-opus` compilation, 30/30 (no separate reference implementation is committed).
- [x] AC-SH-02 - the four blind `scheduler` compilations `compile-validate` against the pinned
  IR; each `unresolved_intent` is non-empty, bounded (2-5 entries), and model-distinct
  (verbatim, not synthesized); the bench verdict for `scheduler` is `PARTIAL` with the pinned
  per-compiler oracle counts (codex 30/30, opus 30/30, sonnet 26/30, haiku 25/30 of 30 - the
  cross-vendor arm matches opus and the entry stays PARTIAL, because PARTIAL is the min-rate
  verdict, not the max); the bench now
  reports 10 entries.
- [x] AC-LI-01 - the `lang-compare` verdict rule (REDUCED / IMPROVED / MIXED / NO EFFECT /
  WORSE, ADR-026) is reachable and correct across the five committed same-generation pairs;
  every JSON report carries the `improved`/`regressed` booleans.
- [x] AC-LI-02 - the four pre-existing pinned verdicts are unchanged by the ADR-026 rule
  addition: guard `REDUCED` (`MIXED` on Python 3.8, the same interpreter-pinned expectation
  AC-CL2-03 carries), parser `NO EFFECT`, state-machine `NO EFFECT`, transformer `WORSE`.
- [x] AC-SH-03 - `lang-compare` over `scheduler-free` vs `scheduler-controlled` (oracle
  byte-identical across both arms and to the bench entry's own oracle) yields the pinned
  `IMPROVED` verdict (`improved` true, `regressed` false, oracle-green delta +1, mean pass-rate
  delta > 0.02, variance delta > 0.05); `CONTROLLED-LANGUAGE-V03.md` states "5 deconfounded
  archetypes" with the `scheduler` `IMPROVED`, `transformer` `WORSE` and `REDUCED` rows present.
- [x] AC-LI-03 - the rendered `CONTROLLED-LANGUAGE-SCHED.md` states `## Verdict: IMPROVED` and
  names the "convergence on a shared error" reading, both in the committed file and in a fresh
  regeneration.

## Intra-model variance (ADR-027) - the noise floor under the bench

- [x] AC-R2-01 - `bench --dir BENCH --json` output is byte-identical whether the `r2/` second-run
  directories are present or removed; the real bench reports 12 entries with `PARTIAL` exactly
  `{guard, rest-handler, scheduler, transformer}` - `transformer` joined at 1.99.0, and it is
  the cross-vendor arm's one loss (ADR-042).
- [x] AC-R2-02 - `bench-r2 --dir BENCH --json` reports, for every entry, `has_r2` true, a `class`
  in `{SIGNAL, NOISY, NOISE}` equal to the expected function of the ratio (`< 0.5` SIGNAL,
  `< 1.0` NOISY, else NOISE), float `intra_mean`/`inter`/`intra_over_inter`, and exactly 4 models
  each with a float `intra_distance` and a boolean `behaviour_stable`; an entry with its `r2/`
  removed reports `has_r2` false, `class` null, and a non-empty `reason` (absent, never 0); an
  entry whose `r2/` is present but holds no parseable source reports `has_r2` true, `class` null
  and a non-empty `reason` (the review-found silent gap, now named);
  `protocol-adapter`'s reported `inter` matches an independent recomputation of the mean pairwise
  `_struct_distance` over its four run-1 implementations to 4 decimal places.
- [x] AC-R2-03 - all 40 `r2/` `COMPILATION.json` files `compile-validate` exit 0 against their
  entry's `IR.json`; each `unresolved_intent` has 2-6 entries and the four per entry are
  pairwise distinct; the aggregate is pinned (`verdict` NOISY, signal 1, noisy 7, noise 2, stable
  36, reruns 40) and every per-entry class is pinned exactly: SIGNAL `protocol-adapter`; NOISY
  `crud-store`, `guard`, `parser`, `rest-handler`, `state-machine`, `transformer`, `ui-render`;
  NOISE `scheduler`, `worker`. `parser` and `state-machine` left NOISE when the cross-vendor arm
  joined (ADR-042): a fourth compiler from another vendor widened the inter-compiler spread more
  than it raised the intra-model floor. Both landed within ~0.3 of the threshold (parser 0.73,
  state-machine 0.81), which ADR-027
  says to read as borderline - so the classes are pinned and the ratios are not.

## Non-Python archetype (ADR-028) - the method leaves Python

- [x] AC-JS-01 - Python untouched: `bench --json` entries equal 12 and the eleven Python entries'
  verdicts equal the pins `{crud-store PASS, guard PARTIAL, ledger-lite PASS, parser PASS,
  protocol-adapter PASS, rest-handler PARTIAL, scheduler PARTIAL, state-machine PASS,
  transformer PARTIAL, ui-render PASS, worker PASS}`; `bench-r2 --json` aggregate stays `verdict`
  NOISY, signal 1, noisy 7, noise 2, with 10 measured and both `rate-limiter` and `ledger-lite`
  `has_r2` false; `lang-compare` on scheduler-free vs scheduler-controlled stays `IMPROVED` with
  variance scores in their interpreter-stable ranges (free 0.015–0.03, controlled 0.17–0.20; the exact decimals move between 3.8 and 3.13 per ADR-027) (the refactor left Python metrics identical); `_impl_metrics` on
  a Python impl returns an `int` `ast_nodes`. The pins above were re-measured at 1.99.0 when a
  fourth compiler joined (ADR-042): `transformer` moved to PARTIAL and the r2 class counts to
  7/2. Neither move is the ADR-028 refactor - this criterion asserts that JS support did not
  disturb the Python path, and the values it compares against are whatever the current bench
  measures, never a frozen copy of the 1.85.0 run.
- [x] AC-JS-02 - the JS entry plus discrimination and the node-absent path: `rate-limiter`
  verdict `PASS`, each compilation oracle passed 25/25 with `compile_valid` true;
  `bootstrap-oracle` on `stub/stub.js` is not green; every file in `rate-limiter/wrong/*.js` is
  not green; with no `node` on `PATH` the entry reads verdict `PENDING` with a reason containing
  "node not on PATH" instead of a fake red or green — measured directly on a machine without
  node, and simulated on a machine with node by stripping `PATH` down to the Python
  interpreter's own directory, which also verifies the raw compilation oracle records carry
  `unmeasured`.
- [x] AC-JS-03 - metrics/distance/static-surface honesty for JS: `_impl_metrics` on a JS impl
  returns `lang`-agnostic `ast_nodes: None`, an `int` `loc`, and its lexical imports (e.g. `fs`);
  `_struct_distance` between two JS impls equals the two-dimensional mean (LOC delta + import
  Jaccard distance, no AST dimension) recomputed independently from their metrics dicts;
  `_extract_static_js` on a compiled JS unit returns observations naming exactly the module's
  own `module.exports` functions, reported by Node itself; `bench --fidelity --json` on the JS
  entry carries a `static_surface.functions` count and a sorted `names` list per compilation.

## Multi-unit archetype (ADR-029) - the bench leaves the single file

- [x] AC-MU-01 - single-unit Python entries unchanged: `bench --json` verdicts equal the pins
  `{crud-store PASS, guard PARTIAL, parser PASS, protocol-adapter PASS, rate-limiter PASS,
  rest-handler PARTIAL, scheduler PARTIAL, state-machine PASS, transformer PARTIAL, ui-render PASS,
  worker PASS}`; `lang-compare` on scheduler-free vs scheduler-controlled stays `IMPROVED` with
  variance scores in their interpreter-stable ranges (free 0.015–0.03, controlled 0.17–0.20; the exact decimals move between 3.8 and 3.13 per ADR-027); `bench-r2 --json` aggregate stays `verdict` NOISY, signal 1,
  noisy 7, noise 2, with 10 measured; a single-unit compilation (`guard`, `c-opus`) still reports
  `entry_unit` `source/guard.py` and `units` 1.
- [x] AC-MU-02 - `ledger-lite`'s `IR.json` carries at least one `DECISION` node and at least 2
  edges (the bench's first IR with edges, extracted from `docs/adr/ADR-001-model-cli-seam.md`);
  each of the four blind `COMPILATION.json` files ships exactly 2 source units, `compile-validate`
  exits 0 against the IR, and `trace_manifest` names exactly `{source/model.py, source/cli.py}`;
  the bench record's verdict is `PASS`, each compilation's oracle is 24/24, and every compilation
  carries `entry_unit` `source/cli.py` and `units` 2; `bench --fidelity --json` reports
  `static_surface.names == ["main", "post"]` for each compilation.
- [x] AC-MU-03 - discrimination holds for the multi-unit entry: `bootstrap-oracle` on
  `stub/source/cli.py` is not green; every `wrong/<name>/source/cli.py` is not green, including
  `wrong/balance-in-cli` (breaks the model/CLI seam by computing balances in the CLI) and
  `wrong/ignores-model` (ignores the model unit entirely); `bench --json` reports `ledger-lite`
  `discrimination.stub_green` false.

## Round-trip recoverability (ADR-030) - the reverse organs anchor facts, never a spec

- [x] AC-RT-01 - `bench-roundtrip --json` reports all 12 bench entries measured; the rendered
  report (both a fresh `--out` render and the committed `DIAMOND-ROUNDTRIP.md`) states, in
  words, that the instrument "does not regenerate an IR" from code, that `recoverability`
  "counts ONLY static + behaviour" footing, and that the manifest footing is "never counted as
  recovered"; running it regenerates no `IR*.json` or `*IR'*` file anywhere under the bench
  directory (a before/after file-tree snapshot is equal); `lang-compare` on the scheduler pair
  still reads `IMPROVED` with variance scores in their interpreter-stable ranges (free 0.015–0.03, controlled 0.17–0.20; the exact decimals move between 3.8 and 3.13 per ADR-027), and `bench --json` still reports 12
  entries with the same verdict pins `{crud-store PASS, guard PARTIAL, ledger-lite PASS, parser
  PASS, protocol-adapter PASS, rate-limiter PASS, rest-handler PARTIAL, scheduler PARTIAL,
  state-machine PASS, transformer PARTIAL, ui-render PASS, worker PASS}` - this instrument changes
  no bench verdict.
- [x] AC-RT-02 - for every compilation of every entry: `recoverability` is between 0 and 1;
  `anchored` never exceeds `static_anchored + behaviour` (when behaviour is measured) and never
  falls below the larger of the two, allowing overlap; `claimed` (the manifest footing) is
  always `>= anchored`; `behaviour` is an integer count between 0 and `ir_nodes` for every
  compilation - it read the literal string `UNMEASURED` until the diamond-bench oracles were
  curated with per-case `ac` tags (ADR-030 amended, 1.90.0); `edges_recovered <= edges`;
  `unanchored` is a list whose length equals `ir_nodes - anchored`; per-node detail carries the
  keys `id`/`static`/`manifest`/`behaviour`/`anchored`/`claimed`; `ledger-lite` - the bench's
  only entry with edges - reports `edges == 3` for every compilation and
  `edges_recovered_mean == 0.75`. That field is the mean COUNT of edges recovered per
  compilation, not a ratio: only `c-opus` anchors both endpoints of all three edges and the
  other arms anchor none, so the number is 3/N. It read 1.00 while N was 3, which looked like
  "all edges, always" and never was; ADR-042's fourth compiler recovers 0 and makes N 4, so the
  same 3 now reads 0.75.
- [x] AC-RT-03 - the aggregate is pinned to today's measured state: 12 entries measured, mean
  `recoverability` in `[0.81, 0.82]`, 1 entry with edges, behaviour measured in 12 of 12
  entries, and `behaviour` an integer in every compilation of every entry; the per-entry
  `recoverability_mean` is pinned exactly: `crud-store 0.857, guard 0.844, ledger-lite 0.667,
  parser 0.714, protocol-adapter 0.714, rate-limiter 0.75, rest-handler 0.893, scheduler 0.875,
  state-machine 0.857, transformer 0.857, ui-render 0.893, worker 0.857`; the instrument is
  id-regex + file reads + oracle runs with no AST involved, so a second Python interpreter (3.8)
  reproduces the per-entry means EXACTLY - measured, not assumed. Six of the twelve moved when
  ADR-042's fourth compiler joined (`guard`, `ledger-lite`, `rate-limiter`, `rest-handler`,
  `transformer`, `ui-render`), all downward: an entry's recoverability is the mean over its
  compilations, and the cross-vendor arm anchors a slightly different subset of each IR than the
  three Claude arms converge on. The aggregate is pinned as a RANGE and never as a float: before
  ADR-042 the twelve means summed to 9.930 and `9.930 / 12` was 0.8275 exactly, a rounding
  boundary that landed on 0.828 under 3.13 and 0.827 under 3.8. The 1.99.0 means sum to 9.778,
  `/12` = 0.81483, which is not on a boundary - the range stays anyway, because whether a given
  release's sum happens to be safe is not a property worth re-deciding every release. The
  cross-interpreter expectation is "within one thousandth", compared in integer thousandths.
- [x] AC-RT-04 - the curated `ac` tag is what is READ, and a tag asks a question rather than
  answering it. Over a TEMP COPY of one entry (the committed fixture is never written):
  stripping every `ac` field returns `behaviour` to the literal `UNMEASURED` in every
  compilation and the entry's mean to its static-only `0.000`; in one oracle carrying both, a
  tag on a case that PASSES anchors its node and a tag on a case that FAILS does not - the only
  difference between the two ids being the verdict of the case; and a tag written `ac_cs_1`
  matches the IR node `AC-CS-01`, because the comparison is made on ADR-036's normal form on
  both sides and the zero padding is not part of the identity.
- [ ] AC-RT-05 - an oracle child the machine could not run is an infrastructure fault, not a behaviour
  miss (2.20.2): in the round trip a case whose child could not start (`OSError`), timed out
  (`_BOOTSTRAP_CASE_TIMEOUT`) or exited with STATUS_DLL_INIT_FAILED (3221225794 / -1073741502) is run
  ONCE more. With every child failing its first run, in all three ways, `crud-store` reads exactly as on a
  healthy run (same JSON), and no child is run more than twice.
- [ ] AC-RT-06 - when a start failure or STATUS_DLL_INIT_FAILED persists after the retry, the compilation's
  `behaviour` is the word `UNMEASURED` (never a lower count), its per-node `behaviour` is `null`,
  `behaviour_infra_faults` counts the cases the machine could not run, and the aggregate carries the total in
  `behaviour_infra_faults`; the field exists ONLY when non-zero, so a healthy run's JSON has no such key. A
  case that times out on BOTH runs is a program that hangs and stays a behaviour miss (the committed bench
  has one, `scheduler/c-haiku`, and the pinned means count it): no fault is counted for it, and the entry
  reads as the v2.20.1 engine reads it.
- [ ] AC-RT-07 - `bootstrap-oracle` is unchanged: with every child timing out, `_run_oracle_case` still
  returns a failed case with `error: "timeout"`, the verdict is `oracle_green: false` and the exit code is
  1, and the report and exit code equal the v2.20.1 engine's. UNMEASURED without the tag in git.
- [ ] AC-RT-08 - the AC-RT-03 decision (`tests/_harness.rt03_decide`) reads UNMEASURED (not red, not green)
  when this interpreter's aggregate or the Python 3.8 rerun carries a `behaviour_infra_faults`, whether or
  not the means moved; a healthy aggregate reads green; moved means with zero faults still read RED and
  name the entry. AC-RT-02 and AC-RT-04, which depend on the same measurement, read UNMEASURED on the same
  condition.
- [ ] AC-RT-09 - on the committed bench, a healthy `bench-roundtrip --json` is byte-identical to the
  v2.20.1 engine's. UNMEASURED without the tag in git.

## Out of scope for measurement here

- **Conventional commits** and **INV-GOLDEN-01** (never author a `.approved`) are enforced
  outside this file: the first by review, the second by a best-effort `PreToolUse` hook on the
  Claude target (text-matching, so an indirect write is NOT caught) plus `golden-diff`, which
  is the measured control because it compares bytes.
  They are invariants, not acceptance criteria — nothing here should pretend to measure them.
- **Coverage** of the engine is **instrumented** (the fork this file used to leave open was
  resolved by measuring, not by declaring an exemption). `USCHA_COVERAGE=1` wraps the one
  choke point the suite drives the engine through — ~370 subprocess calls — and the combined
  Cobertura report lands in `reports/coverage.xml`. Opt-in, so the default suite stays fast
  and needs no `coverage.py`.
  **Re-measured for 1.82.0** (D-03 widened the seam): `qa_ledger.py` read **58%** (6266
  statements, 2656 missed) against a declared threshold of 60 — down from the **84.2%**
  recorded on 2026-07-23, and genuinely so: the committed `reports/coverage.xml` from that date
  showed only 3788 valid lines total, against 6266 statements in `qa_ledger.py` alone. Not a
  regression that change caused, and not silently patched over.
  **Re-measured again for 1.90.0, and the honest half is WHY it moved: the instrument, not the
  suite.** Two seams were blind. `uscha_top.py` sat inside the `--source` root but was only
  ever driven in-process from `python -` heredocs, so it reported 0% while 24 acceptance
  criteria were measured against it; and the engine children that test blocks spawn from
  *inside* their own python were plain interpreters, so `cmd_fastpath_eval` read 1/132 covered
  lines while T117 measured nine criteria against it. Both are closed (a `pyin()` choke point,
  and coverage.py's documented multiprocess hook). Measured over the same suite:
  `qa_ledger.py` **86.6%** (6967 statements, 934 missed), `uscha_top.py` **73.2%** (537, 144),
  `.claude/skills/uscha-mirador/mirador-render.py` **95.6%** (91, 4),
  `telemetry-extract.py` **95.3%** (85, 4) — it read 0% before, present in the seam's `--source`
  root but never invoked — `templates/scripts/uscha_progress.py` **87.8%** (115, 14) and
  `uscha_statusline.py` **87.7%** (65, 8). Whole measured surface: **85.9%**, 7860 valid lines,
  6752 covered. New behaviour checks shipped in the same release (T142 `telemetry-extract`,
  T143 the mirador aggregate and its three friendly failures, T144 `uscha top`'s read boundary
  and refusals) and are worth having, but they are not what moved the number. Same shape as
  ADR-036, recorded the same way.
  Measuring this surfaced one unrelated pre-existing issue, flagged separately (not part of
  this change): `USCHA_COVERAGE=1` for the full suite made `AC-GM-08` fail, because
  `coverage.py`'s `COVERAGE_FILE` environment variable unconditionally overrides the isolated
  `data_file` the golden-coverage capture (`cmd_golden_coverage`) sets for itself — confirmed
  in `coverage/config.py`, reproduced on the unmodified 1.81.0 baseline. Under that
  combination the acceptance number read 128/129 and the plain suite was the gate.
  **Resolved in 1.90.0**: `cmd_golden_coverage` now sets `COVERAGE_FILE` explicitly on the
  child's environment, pinning the capture to its own data file whether or not the caller has
  one of its own. T117 asserts it directly — the same capture is run a second time with a
  `COVERAGE_FILE` planted in the environment, and the map must still come back MEASURED with
  the caller's file untouched.

## uscha top v0.1, M1+M2+M3 (ADR-031/032/033/034) - closes on green `AC-T-nn` smoke assertions and golden frames

Shipped in 1.86.0 (M1 = read-only board), extended in 1.88.0 (M2 = the live feed and its mtime poll)
and completed in 1.89.0 (M3 = VERDICTS mode, the application's single write, made by shelling out to
the engine's own `curate`). Criteria authored in `docs/uscha-top/SPEC.md` s7 and curated before code;
measured by T137 (engine `top --json` contract, including the derived feed and the verdict queue),
T138 (pure `render`, twelve golden frames, the poll primitive) and T141 (the write path, on temp
copies of the quarantine fixture) through the acceptance sidecar. Every v0.1 id is now measured; the
phase-2 keys (`d` diff, `o` rerun) shipped in 1.91.0 and carry their own criteria in the section
below (AC-T-25..29, ADR-037), not here. They close by the
suite, like every other family prefix — and since
1.87.0 (ADR-036) the engine also READS those family ids, so the green ones enter the measured
pipeline instead of counting as untagged (the gap ADR-035 item 6 recorded is closed).

- [x] AC-T-01 - the header shows `DONE x/N (p%)` from the engine-computed `terminado` block; the TUI derives nothing.
- [x] AC-T-02 - the header shows `machine owes M · you owe Q · untagged U` from `debtors`.
- [x] AC-T-03 - ETA renders per SPEC s3; with `medians.verdict_min` null (v0.1) it renders `-`.
- [x] AC-T-04 - with `terminado.unmeasured >= 1` the percentage carries the suffix `· N unmeasured` (INV-TOP-01).
- [x] AC-T-05 - the burn-up renders the `kind:"score"` series labelled as a score trend, never as closed obligations.
- [x] AC-T-06 - `spec_pin` renders git HEAD with a not-clean-room-verified marker; null renders `-`; never fabricated (INV-TOP-05).
- [x] AC-T-07 - one row per obligation, state-coloured, stable order by id.
- [x] AC-T-08 - the `top` ladder is the four states the engine assigns (UNMEASURED, MEASURED_PASS, MEASURED_FAIL,
  QUARANTINE): the palette and the row hints carry exactly those, and an UNMEASURED row renders in the gray, never
  the PASS green (INV-TOP-02). The two rungs declared and never emitted until 2.20.2 are gone (AC-UX-09).
- [x] AC-T-09 - the GATE column shows `junit` or `curation` for a general project.
- [x] AC-T-10 - the AGE column renders `-` for every obligation in v0.1 (ADR-035).
- [x] AC-T-11 - (M2) the engine derives `events_tail`: the last <=8 steps, newest first, each `{ts, level, text}` with `level` from the fixed per-kind map, `ts` the step's `at` as UTC HH:MM:SS, `text` stripped of C0 controls, DEL, the 8-bit C1 range and every Unicode format char (category `Cf`) -- widened in 1.90.0; no steps -> `[]`.
- [x] AC-T-12 - (M2) the mtime poll: `_changed()` flips on a real disk change and only then, `--refresh` defaults to 2 s with a 0.5 s floor, and a `--once` frame renders the derived feed with timestamp and level letter. Measures the polling PRIMITIVE plus the rendered frame, not a driven TTY session.
- [x] AC-T-13 - (M3) `v` enters VERDICTS and the queue is exactly the uncurated observations the engine emitted, in its documented order: the criterion each anchors first, the unanchored after, the content-addressed id as the tie-break. NOT age-descending as first drafted - every `age_hours` is null, so there is no age to sort by (ADR-032 amended). `t`/`Esc` returns to BOARD; a curated OBS leaves the queue and only that one.
- [x] AC-T-14 - (M3) candidate and evidence side by side at 100 columns, stacked at the 80-column floor, and a claim longer than either column comes back whole across the pane's lines. A pane too short to hold it NAMES the shortfall instead of cutting in silence; the one-line queue label above may carry the engine's `…` cap, the claim in the pane may not.
- [x] AC-T-15 - (M3) `p`/`f`/`u` shells out to `curate` exactly once per keypress with the documented argv and advances; an empty queue returns to BOARD; the engine's refusal is surfaced and nothing retried. Also measured structurally: `uscha_top.py` opens no file for writing, dumps no JSON, builds exactly one `curate` argv, calls `apply_verdict` exactly once with no loop above that call, and drains the input buffer on every verdict path. Two refusals besides: a verdict key inside the 250 ms cooldown records nothing (a held key would otherwise judge the observation that just took the cursor's place) while navigation keeps working, and a `--state` run - a frozen snapshot, not a live ledger - refuses by name and spawns nothing.
- [x] AC-T-16 - (M3) after a real verdict, `terminado.done`/`pct` are unchanged (INV-TOP-03) and `debtors.you` drops by one, the four buckets still partitioning the board; no auto-rerun moves DONE.
- [x] AC-T-17 - (M3) the record the TUI path appends and the record a manual `curate` call appends, over two copies of the same fixture with the same arguments, are identical member for member - `at` (a wall clock in a subprocess) compared for shape.
- [x] AC-T-18 - stdlib-only; runnable via `python -m`; py3.8-clean.
- [x] AC-T-19 - `render(state, size)` is pure; golden frames byte-identical at 100x32 and 80x24.
- [x] AC-T-20 - no TTY -> `--once` prints one plain frame and exits 0.
- [x] AC-T-21 - 80x24 degradation keeps the layout; the feed shortens first.
- [x] AC-T-22 - Windows legacy conhost: VT via `SetConsoleMode` (ctypes); on failure degrade to the plain frame.
- [x] AC-T-23 - honesty negative case: 23/24 PASS + 1 UNMEASURED renders 96% with the suffix, never 100%.
- [x] AC-T-24 - single derivation: a frame rendered from a frozen `top --json` fixture traces every number to a JSON field.

## uscha top phase 2 (ADR-037) - closes on green `AC-T-nn` smoke assertions

Shipped in 1.91.0: `d` (spec<->code drift, read-only) and `o` (rerun). Criteria drafted in ADR-037
before the code and measured by T145 through the same acceptance sidecar, plus two DIFF golden
frames over `state/state-drift.json` - a frozen state whose drift block comes from a REAL
`qa_ledger.py spec-drift` run on a temp git repo, not from a hand edit. The contract grew two
members for this (`spec_diff`, nullable, and `repos`); ADR-032 is amended for both. What did NOT
change: the TUI still writes nothing itself, and DONE still moves only on ingested evidence.

- [x] AC-T-25 - `o` refuses under `--state` (a frozen snapshot is not a live ledger) and with no configured repo, and says why. Each refusal spawns nothing and leaves the ledger byte-identical. `o` answers on the BOARD only. (2.10.0, ADR-055: a missing `--rerun-cmd` is no longer a refusal - `o` runs the engine's `test-run`, which executes the command the PROJECT declared.)
- [x] AC-T-26 - one keypress runs the engine's `test-run --ledger ... --repo <first configured repo>` ONCE - an argv list, no shell, nothing the human typed - followed by a re-read. The boundary is replaced and its argv asserted, so nothing runs. A held `o` (a repeat inside the 250 ms cooldown) yields one run; a red run (exit 1) is ingested anyway and the status line names the exit code; exit 2 (no report born of the run, or no declared command) says UNMEASURED and never implies the board moved; a `--rerun-cmd` given at launch is never run and the status line says it was ignored (ADR-055 amending ADR-037).
- [x] AC-T-27 - verdict keys record nothing while a rerun is in flight and `o` cannot stack on itself, while `j`/`t`/`q` keep working; the banner names the lock and the repo it picked. Measured PURELY (the flag is a caller-supplied boolean): the phase-2 rerun is synchronous, so while the command runs no key is read at all and what is typed meanwhile the drain throws away.
- [x] AC-T-28 - the loop closes on WITNESSED evidence (2.10.0, ADR-055): each fixture copy declares a test command that writes a green report; green bytes merely placed on disk move nothing, and the REAL `_test_run_call` moves `terminado.done` up by one. Its ledger records - the new snapshot (with `provenance: attested` and `via: test-run` on the step) and the new `test_runs` entry - equal a manual `qa_ledger.py test-run` call's member for member, the wall clocks (`at`, `started_at`, `ended_at`, `wall_ms`, the report mtime) aside, and the feed's newest event is that snapshot. A verdict moves neither (AC-T-16).
- [x] AC-T-29 - structural, plus the read-only pane. Exactly one call site each for `_curate_call` and `_test_run_call` (and `run_rerun`), none under a `for`/`while`, exactly one place builds a `test-run` call and none builds a `snapshot` call: two engine spawns exist in `uscha_top.py` BEYOND THE READ BOUNDARY and no more (ADR-033 as restated by ADR-037 and ADR-055). The boundary is counted too rather than hand-waved: the module's spawn call sites (`subprocess.run`/`Popen`/`call`) total exactly THREE - the two above plus the single read-only `top --json` read in `load_state` - so a fourth inlined spawn goes red whichever side of the boundary it lands on. The `d` pane renders byte-identical against its two golden frames at 100x32 and 80x24 with zero escapes on the plain path, shows only the SPEC_STALE docs worst-lag-first with the cardinality beside the one file it names, and - the case that matters most - a state with no `spec_drift` record renders "no spec-drift run recorded" plus the command that would produce one, never a clean board (INV-TOP-05). The engine half is asserted beside it on BOTH cases: no record -> `spec_diff: null`, and a hostile record spliced into a copied ledger (mixed verdicts, tied and missing lags, a junk non-dict row, a `newer_files` that is a string) comes back through the real `top --json` as SPEC_STALE rows only, worst-lag-first with the doc name as tie-break, `advisory: true`, `docs_total` over the dict rows only, and no code_ref invented out of a string's characters. The board's key hint no longer labels either key as `phase 2`.

## Sealed TERMINADO, INV-T1 (ADR-038) - closes on green `AC-CT-nn` smoke assertions

Shipped in 1.92.0. The invariant comes from an external `sh` package kept as reference under
`audits/uscha-cierre/`; what was taken is the piece the kit did not already have -- evidence ingested
by PATH and MTIME cannot answer "is this still the file that was measured", so `snapshot` now records
each report's `sha256` beside them, and `top --json` derives `terminado.sealed` at read time from the
ledger plus the tree. Nothing new is written anywhere, and the derivation is shared with the
`check-terminado` subcommand rather than duplicated. Measured by T146 over a REAL temp git repo the
engine drives end to end (`init` -> a real JUnit report -> `snapshot`), plus two golden frames.
Two limits stated rather than papered over: an UNMEASURED seal (no git, or a snapshot predating the
hash) decorates nothing on the board, and a project with NO snapshot at all can read 100% with the
seal silent -- `check-terminado` still exits 2 there, which is where the enforcement lives.

- [x] AC-CT-01 - on a clean subtree at the snapshot's commit the seal holds: `check-terminado` exits 0 and prints `SEALED`, `top --json` carries `terminado.sealed.ok: true` with no reasons, and the board's `pct` is a real 100 (the cap does not fire when the seal is intact). The ledger file and the report files the snapshot names are exempt from the tree check, which is what makes an untracked report and an untracked ledger a sealed state rather than a permanent refusal. Measured with a NON-ASCII report name too (`reports/junit/junit-acion.xml`, with the accent): git C-quotes such a path unless `core.quotepath=false` is set on the command, and a quoted path matches no exemption - so the seal would read dirty forever over the very file it exempts, and an altered-report reason would print octal escapes instead of the name.
- [x] AC-CT-02 - a TRACKED file modified after the snapshot: exit 1, `ok: false`, reason `repo subtree dirty: changes no snapshot covers (<path>)` (the scope is the configured repo's subtree, ADR-007's per-path scoping, not the whole work tree). And a `snapshot` taken ON that dirty subtree does NOT launder it: the record carries `origin.dirty: true` and the seal keeps refusing with the same reason - a snapshot is evidence of when the measurement happened, never a pardon for the state it happened in.
- [x] AC-CT-03 - an UNTRACKED file no snapshot covers: exit 1 with the file named (`-uall`, the collapse the reference suite caught), the board still 2/2 but its percentage capped at **99** by the engine, and removing the file re-seals it without any new snapshot.
- [x] AC-CT-04 - a new commit after the snapshot that touches SOURCE: exit 1, reason `stale seal: source changed since snapshot <sha>: <path>` (amended in 1.93.0 by ADR-039 — before it, any new commit read `stale seal: snapshot at <sha>, HEAD is <sha>`, which is still the verdict when the snapshot's commit is unreachable and the diff cannot be seen).
- [x] AC-CT-05 - a re-snapshot on the current state re-seals: exit 0 again. A verdict does not seal; a rerun's snapshot does (the same asymmetry as INV-TOP-03).
- [x] AC-CT-06 - a report EDITED after ingest, same path and same directory: exit 1 with `evidence altered after ingest: <path>` as the ONLY reason - the tree is clean and the mtime says nothing, which is precisely the hole path+mtime could not see and the reason the content hash was taken.
- [x] AC-CT-07 - a report DELETED after ingest: exit 1 with `evidence missing: <path>` as the only reason.
- [x] AC-CT-08 - the three exit codes are all reachable and each means one thing: 0 sealed, 1 a measured break, 2 UNMEASURED. Every unmeasured source is asserted: a directory that is no git work tree (`ok: null`, `commit: null`, stdout says `UNMEASURED`), a ledger with no snapshot recorded at all (`reasons == ["no snapshot recorded yet"]`, exit 2), a git repo with no commit yet (`git repo without commits - seal UNMEASURED`), and a ledger that is missing or is corrupt JSON - the last one because `_load` exits 1 by design and 1 here means "I checked and the seal is broken": a verdict on evidence nobody managed to read is the exact claim this command exists to refuse - the limit named above, measured so it cannot drift into a silent pass.
- [x] AC-CT-09 - one derivation, two surfaces: `top --json`'s `terminado.sealed` equals `check-terminado --json` member for member over the same tree, with no wall clock inside the block to excuse a difference (its members are exactly `ok`, `reasons`, `commit`, `repo` and — since 1.93.0, ADR-039 — `note`, which is null here because HEAD IS the snapshot's commit; the member list is pinned, so a key added to the seal has to be a decision).
- [x] AC-CT-10 - INV-TOP-06 on the board: the frozen `state-unsealed.json` (a real run over a copied fixture whose report was edited after ingest) renders byte-identical against two golden frames at 100x32 and 80x24, showing `DONE 6/6 (99%) · unsealed (evidence altered after ingest: reports/junit.xml)` - never 100% - with every `MEASURED_PASS` row's ACTION reading `seal: ...`, no escape on the plain path, and `render()` still pure. Its twin: a state with NO `sealed` member renders exactly as before, no suffix and no `seal:` cell, which is why the sixteen older golden frames did not move.
- [x] AC-CT-11 - backward compatible and honest about it: a snapshot recorded before 1.92.0 carries no `sha256`, so the hash check reads UNMEASURED (exit 2, reason `evidence hash unmeasured: <path> - no hash recorded at ingest (older snapshot, or the file was unreadable)`) and NOT `altered` or `missing`. An old ledger does not become a lie in either direction.

## Freshness by content and commit (ADR-039) - closes on green `AC-FR-nn` smoke assertions

Shipped in 1.93.0. The 1.31.0 freshness rule compares MTIMES, and three ordinary operations rewrite
every file's mtime without changing a byte of source: a fresh clone or CI checkout, a `git worktree
add`, and a merge or rebase that re-checks files out. The day INV-T1 shipped the maintainer's own
board read `DONE 0/195 - 195 unmeasured` on the release machine for exactly that reason. So the clock
rule keeps its job and gains a second, independent one: a report is also fresh when its `sha256`
still matches what the last `snapshot` recorded for it, that snapshot recorded a commit (ADR-007),
and git shows no source-relevant change since - `git diff --name-only <commit> HEAD -- <subtree>`
and `git status --porcelain -uall -- <subtree>`, both filtered by the engine's own `_SRC_EXT`, the
SAME set the clock rule already trusts. Either rule suffices; no git, no recorded commit or no
recorded hash leaves the clock rule alone. One derivation (`_report_fresh`) serves both the snapshot
record and the tag ingest, so the two surfaces cannot disagree. Measured by T147 over a REAL temp git
repo the engine drives end to end (`init` -> a real JUnit report -> `snapshot`).
Two limits stated rather than papered over: neither rule reads test SEMANTICS - a green report whose
fixtures live in an extension outside `_SRC_EXT` can be misjudged fresh, and the set is the limit -
and the kit's own repo does not flip to sealed on the strength of this change alone, because its
committed report is re-run after the snapshot it is compared against.

- [x] AC-FR-01 - a report the CLOCK rejects because a source file was re-dated after it (content byte-for-byte unchanged: what a clone, a worktree or a merge does) is FRESH by content: the criterion closes measured, `stale_reports` is empty, and the snapshot record SAYS WHY - `freshness.reason` names the commit (`content unchanged since <sha>`) and the report carries `fresh_by: content` rather than an unexplained pass.
- [x] AC-FR-02 - one changed byte in that same source file and it is stale again: rule (b) reads content, not dates, so what re-dating could not break, a real edit does - in the working tree, before any commit.
- [x] AC-FR-03 - a commit that touches only docs (`.md`) leaves the evidence current.
- [x] AC-FR-04 - a commit that touches a `.py` does not. The extension set is the whole difference between the two cases, and it is the same `_SRC_EXT` rule (a) already used - widening it widens both rules at once, never one.
- [x] AC-FR-05 - the hash guards rule (b): with the clock already rejecting it, a report whose bytes no longer match the ones the snapshot ingested is NOT rescued by content. A log edited after the run keeps its path and can keep its date; that hole was closed in 1.92.0 and stays closed.
- [x] AC-FR-06 - no git means rule (a) ALONE, and "alone" is MEASURED rather than asserted: `readiness` text and `top --json` (minus the wall clock) are byte-identical to the 1.92.0 engine read from tag `v1.92.0`, both on a committed `uscha-top` fixture and on a temp repo whose work tree was removed - where the report stays stale and the criterion stays unmeasured. The ONE payload difference allowed is the new optional `sealed.note`, and it is asserted null rather than skipped. Tag not fetched / no git -> UNMEASURED, never a silent pass.
- [x] AC-FR-07 - the seal, amended (ADR-039 amending ADR-038): with HEAD one commit ahead of the snapshot by docs and the ledger only - the self-applied repo's release commit - `check-terminado` exits 0, `sealed.ok` is true with no reasons, and a `note` names what moved (`HEAD <sha> differs from snapshot <sha> by non-source files only: ...`, capped at five). Put one source file in that diff and it is a break again: exit 1, `note` null, reason `stale seal: source changed since snapshot <sha>: src/main.py`, and the text output says UNSEALED.
- [x] AC-FR-08 - the baseline cannot launder ITSELF: on a repo whose code changed and was committed while the tests were never re-run, `snapshot` honestly records `freshness: stale` with the report marked `fresh_by: stale` - and the READ-TIME rule refuses that record as an anchor (its commit is HEAD and its hash was taken over that very file, so trusting it would answer its own question). The criterion stays UNMEASURED and the report stays listed as stale on both surfaces. Found in blind review before 1.93.0 shipped, and it is the difference between a freshness rule and a laundering machine.
- [x] AC-FR-09 - the RITUAL, end to end, which is the case this ADR exists for: commit the code (X), run the suite, `snapshot` at X, commit the ledger AND the JUnit it names (X+1) - so the report is necessarily inside the X..X+1 diff - then CLONE at X+1, the very operation that re-dates every file. The board reads the truth: fresh by content with the criterion closed, `check-terminado` exit 0, `sealed.ok: true` with no reasons, and a note naming the ledger and the report as the non-source files that moved. The seal does NOT re-add the named reports to its diff filter: the hash check already proves the file on disk is byte-for-byte the one ingested, which is strictly stronger than "this path did not appear in a diff".
- [x] AC-FR-10 - BUILD and HARNESS files are source-relevant for rule (b) AND for the seal: a commit that adds `run-tests.sh` (by extension) or `pom.xml` (by basename) after the snapshot makes the evidence stale and breaks the seal with the offending path named. A commit that rewrites what the suite runs changes what a green report means; `.md`/`.json`/`.xml`/`.txt` stay non-source, which is what keeps the ledger and the reports themselves tolerable.
- [x] AC-FR-11 - line endings are not content (1.93.1): a report ingested with CRLF and checked out as LF - and the mirror case - reads FRESH by content and SEALED, because the evidence hash is taken EOL-normalized (`_sha256_evidence`); the record carries `sha256_eol: "lf"` so a reader never guesses how it was taken, and a record from before the marker is compared against all three renderings of its text so an old ledger neither breaks nor gains a pass. What is NOT given away: one changed byte with the line endings untouched still reads `evidence altered after ingest`. 1.93.0 shipped with this named as a limit in SPEC 4 and the kit's own release board hit it the same day - `altered` about a file nobody had touched, and a board at 0/205.

## Stack and lifecycle (ADR-040) - closes on green `AC-LC-nn` smoke assertions

Shipped in 1.94.0. A field run closed sixteen ADRs with rigor and still fixed the stack as a MAJOR
line, as if a family were a decision; ten days before a declared go-live the test phase surfaced
that the chosen MINOR line had left OSS support months earlier and that a tool the operator wanted
from day one required the next major - a major upgrade at the most expensive possible moment, which
three questions in discovery would have avoided. So the front-half skills gain a MANDATORY "Stack
and lifecycle" round before the stack ADR (one question per turn, dates FETCHED from the official
source as they are asked, never from memory), the stack ADR gains a machine-readable `lifecycle:`
frontmatter block and the SPEC declares `go_live:`, and `spec-check` gains a lifecycle dimension
that compares the two. ADVISORY by construction, the spec-drift contract (ADR-005): it never gates,
never caps readiness and never changes an exit code. The limit is stated rather than papered over:
the engine measures that a date and a source were CITED and compares two dates - it cannot verify
that the cited source tells the truth. Measured by T148 through the `.lc-cases.json` sidecar.

- [x] AC-LC-01 - a stack ADR whose component's `eol` falls before the SPEC's `go_live` reads `expires before go-live (<eol> < <go_live>)` in `spec-check` text AND in `--json` (key `lifecycle`), and the same fact reaches the `readiness` advisory line - one derivation (`_lifecycle_report`) behind both surfaces, so they cannot disagree.
- [x] AC-LC-02 - `eol` at or after the go-live WITH a source cited reads `ok`, and nothing is flagged: the dimension speaks only when it matters.
- [x] AC-LC-03 - a missing/`unknown`/unparseable `eol` reads `no EOL cited` and a missing `source` reads `no source cited`. A named absence, never a silent pass; and a date that already expires keeps the sharper label even when its source is missing.
- [x] AC-LC-04 - the whole dimension is UNMEASURED, with the reason spelled out, when the SPEC declares no go-live and when no ADR carries a `lifecycle:` block at all - and the SAME fixture WITH a go-live reads `measured`, so the parse is proved to be doing work rather than failing quietly.
- [x] AC-LC-05 - advisory only: the `readiness` score is BYTE-IDENTICAL with and without an expiring component, and `dashboard --json` carries the `lifecycle` block. The key is CONDITIONAL, the `fast_path`/`spec_drift` rule: a project that declares nothing keeps the exact prior payload and the exact prior readiness text.
- [x] AC-LC-06 - a SPEC whose go-live is declared ONLY in the frontmatter reads the same on both surfaces: the `lifecycle` line `readiness` prints is byte-identical to the one `spec-check` prints for the same SPEC, and neither says UNMEASURED. The two are compared against EACH OTHER, so a reworded line cannot make the criterion pass for the wrong reason (1.98.1).
- [x] AC-LC-07 - the inline `**Go-live:** YYYY-MM-DD` form is read where a human writes it: EVERY prefix the pattern claims is measured rather than narrated - `-`, `*`, `1.`, `>`, `> -` and up to three leading spaces - and prose after the date is allowed. The date stays a WHOLE token - `2026-12-011` is not a go-live with a stray digit, it is not a go-live at all (1.98.1).
- [x] AC-LC-08 - and where the pattern must NOT fire, because a permissive prefix is how an EXAMPLE gets read as a declaration: a `**Go-live:**` line inside a fenced block (either fence marker) is skipped and the real line below it wins; a four-space- or tab-indented line is an indented code block, not a declaration; and `-**Go-live:**` glued to the marker is not a list item (1.98.1).

## Family-prefixed criteria (ADR-036) - closes on green `AC-FA-nn` smoke assertions

Shipped in 1.87.0. The instrument now reads `AC-<FAMILY>-<n>` beside the bare `AC-<n>`, so the 166
family-prefixed criteria above stop reading as untagged: measured acceptance for this repo goes from
6/172 to 165/172 without a single new test — the evidence already existed, the engine could not see
it. The bare form is pinned byte-identical against the previous engine (AC-FA-03) before any new
form is claimed. Measured by T140 through the acceptance sidecar.

- [x] AC-FA-01 - `_parse_acceptance_items` over a file mixing `AC-01`, `**AC-BC-07**`, `AC-T-24`, `ac_dd_3` and `AC-7-x` yields `AC-1, AC-BC-7, AC-T-24, AC-DD-3, AC-7` in that order (a numeric "family" is not one)); a checkbox inside a CLOSED fenced code block (backticks or tildes, 3 or more, closed by the same character at the same length or longer, up to 3 spaces of indent) is an example, not a criterion, and a `#` line in it is no section heading, in the engine's parser, `exec-view` and the model-check replay reader; an unclosed fence swallows nothing. With `--section`, a heading whose text is the filter (any case) selects that section and its subsections; only when no heading is an exact match is the filter read as a substring, as before.
- [x] AC-FA-02 - `_ac_tags` over testcase names `AC-BC-01_x`, `test_ac_bc_1_y`, `AC-01_z`, `testAC01Q`, `testACBC07x` and a skipped `AC-T-11_w` yields exactly `AC-BC-1` (2 green) and `AC-1` (2 green): no spurious bare tag beside a family one, no camelCase family, no key for a skipped case.
- [x] AC-FA-03 - the bare form is unchanged: `readiness` and `dashboard --json` (minus the wall clock) from the engine read at tag `v1.86.1` - the last engine BEFORE the widening, never HEAD, which after the release commit would compare the new engine with itself - and from this one, over a bare-id fixture, are byte-identical. The anchor tag is re-pointed at a later release only by a changelog line that says so.
- [x] AC-FA-04 - the statusline agrees with the ledger it summarizes: `uscha_progress.py` counts the same done/total `_parse_acceptance_items` counts (3 done / 5 total) over the AC-FA-01 file, and over each fenced-example file the fence cases use (a fenced example counts in neither).
- [x] AC-FA-05 - `top --json` over a ledger mixing both grammars emits the normalized obligation ids, `MEASURED_PASS` where a green testcase tags them, in the documented order (bare by number, then families alphabetically).
- [x] AC-FA-06 - `discover` reads family ids too: its canonical map no longer assumes a bare id (it crashed on `AC-DD-07` on the first 1.87.0 run, caught by T125), and an observation whose statement names a family id anchors that criterion (`canonical_match`) exactly as a bare mention does.

## Dogfooding (repo rule 9) - closes on green `AC-DF-nn` smoke assertions

Since 1.96.0 (ADR-041) the criterion is decided by git ANCESTRY, never by a clock. It used to
have a second arm comparing `readiness_history[-1].at` -- a wall clock written into a JSON file --
against the engine commit's committer time, and closing that unit mismatch cost a throwaway
`readiness --record` BEFORE every suite run: a record taken on a tree whose tests had not been
re-run, whose only job was to be newer than a commit. It manufactured the green it reported, it
created the amend trap, and ~46% of `readiness_history` since 2026-08-18 is that step rather than
the product. The question was always about ORDER, and git records order. AC-DF-02..04 are measured
by T150 through the `.df-cases.json` sidecar, driving the outcomes over real temp git repos
(including a real `git clone --depth 1`) through the SAME `dogfood_verdict` the acceptance
emitter calls.

- [x] AC-DF-01 - the root `QA-LEDGER.json` was recorded after the last engine change, decided by ancestry: the commit that last touched `qa_ledger.py` is the ledger's commit or an ancestor of it = GREEN; the ledger's commit is an ancestor of the engine's (HEAD is the code commit X, the evidence lands in X+1) = UNMEASURED; diverged histories = RED; shallow clone or no git = UNMEASURED. No clock is consulted.
- [x] AC-DF-02 - the two green shapes both read `pass`: one commit carrying engine and ledger together, and the X -> X+1 ritual where the engine commit is an ancestor of the ledger commit.
- [x] AC-DF-03 - HEAD is the code commit X (the ledger's commit is an ancestor of the engine's) reads `skip` = UNMEASURED - not green, not red: the honest report of a measurement that has not happened yet.
- [x] AC-DF-04 - a ledger recorded on a history that does not contain the engine change (both branches merged, neither commit containing the other) reads `fail`; a tree with no git at all reads `None` = UNMEASURED, never a silent pass.
- [x] AC-DF-05 - the shallow guard is MEASURED, not asserted: the SAME history reads `pass` in full and `skip` at `--depth 1`, because `git log -1 -- <path>` returns HEAD for every path in a shallow clone and the criterion would otherwise pass without measuring anything. Delete the guard and the shallow clone joins the greens.

## Audit fixes (1.94.1) - closes on green `AC-AU-nn` smoke assertions

Shipped in 1.94.1. An audit of the harness and the engine found five ways a red thing could read
green, and every one of them was the same mistake in a different costume: absence rendered as a
number, or a measurement discarded before anyone read it. Two live in the SUITE -- a `chk` whose
`FAIL=$((FAIL+1))` incremented a copy inside a `( cd ... )` subshell, and a T-block that ran after
`SMOKE_STATUS` was frozen and after `$FAIL` was handed to the acceptance emitter -- so neither can
be caught by running the suite: they are pinned by a STATIC scan of the suite file itself. Three live in the ENGINE: a corrupt JaCoCo module report summed as `(0, 0)`
while `report_found` stayed true, an explicit `--<linter>` path that did not exist ingested as
silence and exited 0, and the synthetic `integration` scope crashing `fastpath-eval` and
`cleanroom` because they read `_repo_cfg` instead of `_scope_path`. Measured by T149 through the
`.au-cases.json` sidecar.

- [x] AC-AU-01 - no `chk` call sits inside a `( cd ... && ... )` subshell: the counter it raises dies with the subshell, so the check is reported and then discarded. Pinned statically over the suite's own source, because running the suite is exactly what cannot detect it.
- [x] AC-AU-02 - the `== T85` header sits BEFORE the `RESULT BASE` line, so its verdict reaches both readers: `SMOKE_STATUS` (the process exit code) freezes there, and the acceptance emitter comes later still. Below that line T85 reached neither - it sat past the emitter too. Pinned as a line-order assertion over the suite's own source.
- [x] AC-AU-03 - one unreadable module report makes the WHOLE JaCoCo reading UNMEASURED, and unmeasured means **0.0**, never the surviving modules' percentage: two valid maven modules sum to 50.0% and `check-coverage` says BELOW; truncate one and `check-coverage` refuses with no traceback, `snapshot` prints and persists `coverage=0.0% (found=False)`, and `readiness` scores the coverage dimension 0.0 - the reader that computes `pct/threshold` without consulting `report_found` is the one this invariant protects.
- [x] AC-AU-04 - a well-formed report whose `LINE` counter is not a number (`missed="N/A"`) is the same named absence: `report_found` false, no traceback, never an invented percentage.
- [x] AC-AU-05 - an EXPLICIT linter report path that does not exist fails closed (exit 2) naming the path, the same treatment an unparseable report already gets; a mistyped `--ruff` is a typo, never a gate with no findings. A report that IS there still ingests and exits 0.
- [x] AC-AU-06 - `fastpath-eval --repo integration` and `cleanroom --repo integration` no longer die with `no config entry for repo 'integration'`: the synthetic scope goes through `_scope_path`, the helper extracted for exactly this crash class.

## Release ritual (ADR-041) - closes on green `AC-RL-nn` smoke assertions

Shipped in 1.96.0. The ritual was ~20 manual steps and eight ordering invariants written as prose
in `CLAUDE.md` rule 9, with the most dangerous one -- never amend X after the record -- in capitals
because it had been hit. Prose a human re-reads is not an instrument. `tools/release.py` performs
the six steps and REFUSES loudly, naming the invariant (I1..I8; I9 since 2.28.0) each refusal protects. It is
repo-level and never shipped: `package.json` `files` does not carry `tools/`, so a bug in it can
cost a release but can never reach an installed kit. It imports `_src_relevant` from the engine by
path rather than re-typing the extension tables -- one definition of "a change that invalidates a
test run" (ADR-039), not two. Measured by T151 through the `.rl-cases.json` sidecar, driving
`--dry-run` for the refusals it can measure without committing (AC-RL-01, AC-RL-02) and REAL
local runs against throwaway fixture repos for the ones that need commits to exist (AC-RL-03,
AC-RL-04, AC-RL-05). `--dry-run` itself writes nothing and touches no network, so it can be run
against the repo it is about to release.

- [x] AC-RL-01 - I1 is about whether X can be a fast-forward, NOT about a clean tree: a branch diverged from `origin/main` is refused naming I1, a half-done merge (MERGE_HEAD plus an unmerged path) is refused naming I1, and the same branch ahead of `origin/main` only passes preflight **with the tree dirty** - the working tree is X's payload, not a reason to refuse.
- [x] AC-RL-02 - a missing `uscha-kit/CHANGELOG-<X.Y.Z>.md`, or one whose `Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.` placeholder line is absent, is refused naming I2; an already-existing `v<X.Y.Z>` tag is refused naming I2 too.
- [x] AC-RL-03 - the commits have the right shapes: X is the CODE commit - the six version surfaces (one hit per file), the regenerated `SYSTEM-FACTS.json` **and whatever the human left uncommitted** - while X+1 carries the ledger and the changelog counts line and nothing else.
- [x] AC-RL-04 - X amended between the code commit and the record is refused naming I5: the recorded identity of X no longer matches HEAD, which is the trap the pre-record created and rule 9 wrote in capitals. The fixture ASSERTS its own precondition - X's sha must actually have moved - so an amend that produced a byte-identical commit reports itself instead of blaming the engine (1.98.1).
- [x] AC-RL-05 - an X+1 whose staged set carries a source-relevant path (by the engine's own `_src_relevant`) is refused naming I6: the ledger commit carries evidence, never code.
- [x] AC-RL-06 - the whole ritual runs from a `git worktree add` of a wip branch while main is checked out in the primary tree (repo rule 9's own shape): the six steps complete, `check-terminado` prints SEALED at X+1 (I7), the push lands on `origin/main`, and the busy local `main` ref is left untouched with `git -C <path> merge --ff-only <sha>` printed for the human. Nothing is ever checked out - `git checkout main` inside a worktree fails with "already checked out at ...", which would have refused every real release.
- [ ] AC-RL-07 - a local tag that is a different object than origin's tag of the same name but names the SAME commit (re-created and pushed from another clone) no longer makes preflight refuse: it is re-pointed to origin's object and named; when it names a DIFFERENT commit, preflight refuses naming I1, the tag and both commits. The private namespace the remote tags are read into is always removed (2.12.1).
- [ ] AC-RL-08 - (I9, IM5-01) the release preflight runs `tools/shellcheck-baseline.py check` and refuses, naming I9, on a new ShellCheck finding (exit 1) and on a missing ShellCheck (exit 2, with the pinned `pip install` line); a clean check passes.

## Docs as generated artifacts (1.97.0) - closes on green `AC-DC-nn` smoke assertions

Seven of the nine `SKILL.md` files carried a byte-identical "First contact" + "Orientation
markers" block and the two short ones a second copy: 18 runtime files, across two skill trees,
kept in step by hand (9 since 2.21.0 removed the Codex mirror tree). The files must stay WHOLE -- an agent loads one `SKILL.md` and nothing
else, so there is no include mechanism to lean on -- so the duplication stays on disk and its
SOURCE moves: the canonical text lives once under `tools/skill-blocks/` and
`tools/gen-skill-blocks.py` renders it into the region between two markers. This is the same move
`SYSTEM-FACTS` made for published claims (ADR-012): the artifact stays where its reader needs it,
the truth moves upstream of it. Measured by T152 through the `.dc-cases.json` sidecar, driving
the generator over the REAL repo and over throwaway copies of the skill tree -- never mutating the
repo it is testing, which is what the `--root` flag exists for.

- [x] AC-DC-01 - `python tools/gen-skill-blocks.py --check` exits 0 over this repo: every one of the 9 marked regions (18 before 2.21.0, when the Codex mirror tree went) equals what the template renders. A hand edit inside a region is therefore a red the suite reports, not a divergence someone notices six releases later.
- [x] AC-DC-02 - one word changed inside one region of a throwaway copy makes `--check` exit **1** and NAME the file, and the check writes nothing while saying so - a checker that repaired what it reported would be a checker whose green means nothing.
- [x] AC-DC-03 - a deleted begin marker makes `--check` exit **2** and name the file: a configuration fault is not a drift, and collapsing the two would let a deleted marker read as "nothing to update".
- [x] AC-DC-04 - `docs/adr/INDEX.md` is measured, not trusted: every `docs/adr/ADR-*.md` has **exactly one** row, every row's link resolves to the file it names, every row's status text equals that ADR's own `## Status:` line **verbatim**, and no row names an ADR that does not exist. The index claims to be the map over a flat folder; nothing but a check keeps that true. ADR-041 shipped in 1.96.0 with no row at all, and the first draft of 1.97.0 put its amendment in the INDEX row only - an index saying something its source did not.

## The claims writer (1.97.0) - closes on green `AC-FW-nn` smoke assertions

ADR-012 made published claims comparable against derived facts; it never made them WRITABLE. So
every version bump was ~25 hand edits across ~13 files, and `tools/release.py` could only print
the drift and hand it back (I3). `facts --write` rewrites the claims the SAME recogniser finds --
one `_iter_claims`, two consumers, because a writer that re-implemented the patterns could
disagree with the checker -- and then re-runs `--check`: a writer that reported its own success
would be exactly the self-graded evidence this engine exists to refuse. The recogniser also grew
spelled-out counts, which is how the paper's canonical `.tex` had sat outside every gate while
claiming "nine agent skills and ... 53 subcommands" in one sentence. Measured by T153 through the
`.fw-cases.json` sidecar, over throwaway fixtures -- never over the repo's own pages.

Extended in 2.2.0 (`AC-FW-06..08`). The homepage said the Diamond Bench passes **9/12** archetypes
for NINE releases after ADR-042 moved `transformer` to PARTIAL, and every one of those releases was
green: the gate could not see the claim, because the number sat in one HTML element (`<div
class="v">9<small>/12</small></div>`) and its noun in the next, and because no derived fact existed
to compare it against. Both halves are closed -- the Diamond headline joined `SYSTEM-FACTS.json` as a
fact counted out of the bench's own generated report, and the recogniser learned to cross markup. The
same widening caught a second live drift on the same screen (`52 engine subcommands` against a derived
53), which is the argument for the change in one line: the gate that cannot see a claim is not a gate.

- [x] AC-FW-01 - `--write` rewrites a stale claim to the derived fact and the `--check` it implies then passes; the rewrite is in the AUTHOR's notation (a spelled-out claim stays spelled out, keeping its leading capital) and the file's CRLF line endings survive byte for byte, because normalising them would turn a one-token fix into an unreviewable whole-file diff.
- [x] AC-FW-02 - `--write` over a file with no recognised claim leaves it **byte-identical** and does not report it: the writer only touches lines it recognises, and "no claims" is not a reason to rewrite a file.
- [x] AC-FW-03 - a spelled-out count is a claim: a fixture reading "seven skills" is RED against a derived nine, naming `skills.count` and the word it read; the same fixture with the right word is green. The pattern is anchored on the kit's own noun phrases (`<n> skills`, `<n> agent skills`, `<n> subcommands`) and nothing wider, because a WRITER that guessed at "two other skills" would corrupt the sentence it fixed.
- [x] AC-FW-04 - there is **one** gated file list (`tools/facts-gated-files.txt`, read by the deploy, the suite and the release), the written set IS the checked set, every path it names exists, the paper's two canonical paths are in it, and every `# deployed` path under `site/docs/` (none since 2.25.0, AC-FW-09/10) would need its canonical twin in the `# canonical` section. That last clause is the load-bearing one: `site/docs/*` is build output that `site/sync-docs.sh` deletes with `rm -rf site/docs` and regenerates from `docs/`, so a rewrite that lands only in the copy is undone by the next deploy. Asserted by importing `tools/release.py`'s own `facts_gated_sections` - a second copy of the list here would be the very thing this change removed.
- [x] AC-FW-05 - a gated file that is not valid UTF-8 is a **named skip**, never a traceback: `--write` names it, leaves its bytes untouched, still writes the rest of the list, and exits **2** so the release refuses (I3) instead of proceeding on a claim set it could not fully write. `--check` reads that same file with `errors="replace"` and still reports its claims, so nothing is hidden - but the writer must not read it that way, because writing a replaced byte back would destroy data to correct a version number.
- [ ] AC-FW-06 - the Diamond Bench headline is a DERIVED fact (2.2.0). `facts` counts the verdict
  rows of `DIAMOND-BENCH.md` -- the report `bench` generates over the committed fixture, banner-marked
  "do not hand-edit" -- and publishes them as `diamond.pass` / `diamond.partial` / `diamond.entries`.
  Measured differentially: over a throwaway kit whose copy of that report has ONE row changed from
  `PASS` to `FAIL`, the derived fact MOVES with it, and over the live report it equals the rows counted
  independently by the suite. A number that stayed 8 there would be a constant with a comment, which
  is what this replaced. Re-running the bench inside `facts` is the more direct derivation and is not
  affordable (~650 child processes, three callers per release); the counted report is the honest second
  best, and an installed kit that has no report derives `null` rather than a zero.
- [ ] AC-FW-07 - the `<n>/12 archetypes` claim grammar, and what it must NOT touch. A stale
  `<div class="v">9<small>/12</small></div><div class="k">archetypes regenerate</div>` -- the homepage's
  exact shape, number in one element and noun in the next -- is NAMED by `--check` (file:line,
  `diamond.pass`, the token it read) and rewritten by `--write` to the derived value with the markup
  byte-identical. On the same fixture, two sentences a wider draft did catch survive untouched: the
  repo's own historical "It was 9 of 12 until ADR-042 moved transformer" and the paper's snapshot
  "nine archetypes PASS ... three PARTIAL". `<n> archetypes` alone is deliberately not a claim -- across
  the gated set it names subsets far more often than the bench.
- [ ] AC-FW-08 - the RED PROBE. The `v2.1.0` engine, read out of git and given the same untouched
  bench report and the same stale page, derives NO `diamond` fact at all and exits **0** on the 9/12
  tile: it reads the claim as prose. That is precisely the nine releases of green this criterion exists
  to make impossible. Without git or the tagged copy it reports `None` = UNMEASURED, never a silent pass.
- [ ] AC-FW-09 - `site/docs/` is build output and is NOT committed (2.25.0): `git ls-files site/docs` is empty, the
  directory is git-ignored, and `site/sync-docs.sh` still deletes and regenerates it from `docs/` (the Cloudflare Pages
  build command `PYTHON=python3 bash site/sync-docs.sh` runs it, facts gate included). Reads git and the repo root:
  `None` = UNMEASURED from an extracted kit.
- [ ] AC-FW-10 - the facts gate still covers the canonical docs after AC-FW-09: no path in `tools/facts-gated-files.txt`
  sits under `site/docs/`, every gated path is tracked (a path that exists only as ignored build output passes on a dev
  box and is absent in CI), every doc `sync-docs.sh` copies has its `docs/` twin in the `# canonical` section, and the
  paper's two canonical sources are listed. Reads git and the repo root: `None` = UNMEASURED from an extracted kit.

## Narrated backlog, round 1 (1.98.0) - closes on green `AC-VC-nn` smoke assertions

A `VISION` / `planned` / `not yet` label is a promise the reader cannot check, and six of them
had outlived their truth: this file said the reverse-discovery criteria were unticked for want
of code that had in fact shipped, directly above ten ticked ids (the sentence is not reproduced
here - `tools/narrated-claims.txt` holds it, and AC-VC-01 asserts it is gone from this file);
the diamond table's drift row wore a VISION chip over a caption that already said ADR-011
REJECTED it as architecture;
the CONSTITUTION promised risk profiles were "NOT yet" mechanized when the paragraph above says
they are design discipline BY DESIGN; `CROSS-PLATFORM.md` titled itself a roadmap six lines
above declaring the roadmap closed; the outer-loop slides carried a `proposal` badge after the
human deferred them on 2026-09-02; and `uscha top` fixture F3 read *planned* in a paragraph that
argued its own redundancy. Each was WIRED or REWRITTEN as the honest state, and the rewrite is
what is measured. Measured by T154 through the `.vc-cases.json` sidecar.

- [x] AC-VC-01 - every claim `tools/narrated-claims.txt` records as retired is **absent** from the file it was retired from, and every path the list names still exists (a row pointing at a deleted file would pass by accident, which is the failure mode the list exists to refuse). It is an ALLOWLIST, deliberately, not a ban on the word VISION: **ONE label is correct today** and survives untouched - the diamond table's "arbitrary systems" row, still VISION because the bounded half is measured and generalization is not. There were two until 1.99.0; the other was "cross-vendor is not yet measured", and ADR-042 retired it by MEASURING it rather than by rewriting it - entry 7 of the list records what happened to it, which is the outcome this whole doctrine is meant to produce. And the historical record - the per-release changelogs, `audits/`, `ISSUES-DEFERRED.md` as a mechanism name, the paper's Future Work, every code and CSS token - is out of scope by construction, because nothing outside the list is read. A gate that flags what is right teaches the reader to ignore it.
- [x] AC-VC-02 - repo rule 3, measured: for each ES/EN twin pair the list names, the two files are diffed against the base ref and the changed-line counts are **equal**. An edit that landed in one language and not the other is invisible until a reader who only speaks the other one finds it. No git, no base ref, or a shallow clone -> UNMEASURED, never a silent pass. (INV-TWIN-01)

## The three 1.69.0 deferred LOWs, closed (1.98.0) - closes on green `AC-DE-nn` smoke assertions

`ISSUES-DEFERRED.md` records findings below the severity gate so the loop can converge without
chasing zero - it is not a graveyard. The three the 1.69.0 fresh review filed there share one
shape: the JSON stayed right and a HUMAN-facing surface lied. Each carries its assertion, and
each was verified RED against the 1.97.0 engine before the fix. A fresh review of the fix then
found the same bug in two NEIGHBOURS the report had not named, which is `AC-DE-04`: a one-off fix
at the site that was reported is how the second and third copies survive. Measured by T155
through the `.de-cases.json` sidecar.

- [x] AC-DE-01 - an observation whose statement carries an interior newline renders as **ONE** table row in the delta twin. A markdown row ends at a newline, so the old renderer split the observation across two physical lines and every column after the break landed in the wrong one. Counted as whole rows (six cells, seven pipes, closing with one) against the observation count, plus the statement present flattened. The JSON and the OBS id always survived; the twin is the artifact the HUMAN curates from, which is exactly why the rendered view is not cosmetic.
- [x] AC-DE-02 - `promote`'s `ISSUES-DEFERRED.md` dedupe matches the **work item**, not the text. An OBS id merely mentioned in prose in that file used to suppress its work item forever - a `fix` verdict that quietly produced nothing - and the anchored `- [ ] OBS-<id>` line form is what answers the actual question. Both halves measured: end to end, a prose mention no longer suppresses the item and a second `promote` still writes it only once; at the function level, `OBS-1` is not `OBS-10`, the boundary a raw substring over hash-prefix ids cannot express.
- [x] AC-DE-04 - the SAME cell writer is used everywhere a value reaches a one-line surface, not only at the site the review reported. Two neighbours carried the identical bug: `_render_ir_md` escaped a pipe and never touched a newline (both the node rows and the UNTYPED rows), and `promote` wrote the raw statement into a markdown **checklist item** - which ends at a newline exactly as a table row does, so a multi-line statement split the work item in two and left the half `_deferred_carries` recognises without its text. Measured on both: a synthetic IR graph with newlines in a node statement, an UNTYPED text and its reason renders one row each (the UNTYPED text is truncated AFTER flattening, so the cut cannot land mid-break), and a real `fix` verdict over a multi-line statement appends exactly one line with no stray remainder, still deduped on the second `promote`.
- [x] AC-DE-03 - `fidelity --config` resolves a relative default against the cwd **first, then beside the `--ledger`**, and the output NAMES the path it read - or names the absence and where it looked. Run from any directory but the project root, the old resolution silently found no config, so `defaults.fidelity.gate` was never declared and the INV-ADVISORY-01 refusal that reads it never fired: an unnamed absence indistinguishable from having no gate at all. Measured from a foreign cwd on all three arms - absence named, path named and reported in `--json`, and the advisory-as-blocking refusal firing with exit 2.

## Cross-vendor arm (ADR-042) - closes on green `AC-XV-nn` smoke assertions

Every blind compilation in the Diamond Bench came from ONE vendor until 1.99.0. Three models of
the Claude family converging on the same reading of a spec is weaker evidence than it looks if
they converge because they are relatives, and the repo said so on six pages: *cross-vendor not
yet measured*. This arm is the falsification test. It ran the same 12 archetypes through the
OpenAI Codex CLI (`gpt-5.5`) under ADR-017's protocol with the vendor swapped - 22 dispatches,
22 promoted, 0 refused, **0 shell commands executed** - and the claim survived: 8 PASS, 4 PARTIAL,
one verdict moved.

The one that moved is the finding. `transformer` went PASS -> PARTIAL on a single oracle case,
because the cross-vendor arm read *"an object with exactly the fields first/last/age"* as
forbidding an extra field, **declared that reading in its `unresolved_intent` before the oracle
judged it**, and reproduced it in a second independent run. The canonical package is genuinely
ambiguous there; three related models had resolved it identically, so the ambiguity was
invisible while every compiler came from one vendor. The controlled-language arm had found the
same sentence from the other direction in 1.83.

- [x] AC-XV-01 - all 12 `c-codex` compilations `compile-validate` exit 0 against their entry's
  pinned `IR.json`; each `unresolved_intent` is verbatim, non-empty and bounded (2-6 entries);
  the twelve are pairwise distinct; and **every `ir_region` names a real IR node**. That last
  clause is not cosmetic: `compile-ingest` content-addresses a UINT on `(ir_region + decision)`,
  so a compiler inventing its own region slugs would fork the UINT address space between arms
  permanently. Compliance was 48/48.
- [x] AC-XV-02 - no oracle reached the arm on either side of the dispatch. The INPUT half is
  proven by RE-DERIVATION rather than trust: `CODEX-ARM-RUN.json` carries a sha256 per prompt
  and no prompt bytes, and the block re-renders all twelve from the same slot table and the same
  canonical package and compares - a prompt that had ever carried an oracle value would have to
  carry it again to match. The OUTPUT half re-runs the dispatcher's own leak audit over all 22
  compiled sources. Storing the prompt bytes was rejected: a prompt is the canonical package
  plus the run contract, both already committed, and a second copy is how two copies start to
  differ.
- [x] AC-XV-03 - `bench` reports a `codex` compilation in all 12 entries; the anonymised model
  map is the pinned four-key `{codex: M1, haiku: M2, opus: M3, sonnet: M4}` (the letters MOVED -
  the map is built over sorted model names, so a silent re-lettering would make every published
  `M<n>` claim wrong); every entry's four compilations are all-distinct; and the per-entry codex
  counts and the twelve verdicts are pinned exactly as measured, including the two the arm WINS
  (`rest-handler` 15/15, `scheduler` 30/30) and the one it loses (`transformer` 13/14).
- [x] AC-XV-04 - a compilation that does not validate is a NAMED refusal. Measured on the real
  `validate_and_place` function against a temp target root with a real corrupted fixture (one
  source `sha256` rewritten), never by dispatching anything: the corrupted copy lands in
  `x-codex-REFUSED/`, names the exit code, writes `VALIDATE-STDERR.txt`, and leaves NO `c-codex/`
  for the bench's `c-*` discovery to find; the intact copy promotes cleanly. The committed run
  record agrees that nothing was refused for real (12 + 10 promoted, 0 refused).
- [x] AC-XV-05 - the arm has its own noise floor: `bench-r2` reports a float `intra_distance`
  for `c-codex` in each of the 10 entries that carry an `r2/`, every codex rerun is
  `behaviour_stable` and `run2_compile_valid`, and the per-entry classes are pinned with the two
  that moved recorded before and after (`parser` NOISE -> NOISY, `state-machine` NOISE -> NOISY).
  `ledger-lite` and `rate-limiter` still report `has_r2` false: they carry no second round for
  ANY compiler, and a codex-only one there would report one model's rerun against four models'
  spread under the same column as the ten - a different quantity printed as the same one.
- [x] AC-XV-06 - the backend is on the record inside every one of the 22 compilations:
  `vendor`, `cli`, `model_slug`, `reasoning_effort`, `sandbox`, `approval` and `write_mode`, with
  `shell_commands_executed == 0` and nothing read outside the workspace. The zero is the
  load-bearing one: it is what makes the `--write-mode return` deviation harmless to the
  comparison, because an arm that ran no command is not exercising a capability the Claude arms
  never had.
- [x] AC-XV-07 - the published claim says what the committed fixture backs and no more, in BOTH
  languages: six pages carry the measured statement (README, `site/llms.txt`, the diamond pair,
  the how pair), and the six retired phrases are registered in `tools/narrated-claims.txt` where
  `AC-VC-01` asserts their absence. Both halves are needed - a claim deleted from one page and
  rewritten on the other is exactly the drift repo rule 3 exists to catch. The paper is
  deliberately NOT in this list: its numbers are dated at 1.96.0 and it is revised in its own
  round, and asserting a phrase into a document nobody has rewritten yet is the same narrated
  claim pointed the other way.

## Risk presets take effect (ADR-001 amended) - closes on green `AC-RP-nn` smoke assertions

ADR-001's precedence - explicit override > selected profile > engine default - was implemented
correctly and, in every repo initialised with `uscha init`, had never taken effect. `init` copied
the kit's COMPREHENSIVE REFERENCE config into the project, so every kit default arrived as an
explicit declaration and outranked the profile by the ADR's own rule. Measured on 1.99.0: the
shipped defaults plus `risk_profile: "A"` still resolved `qa_tools_order` to the three tools
(`_risk_profile_keys` empty - the preset supplied nothing at all), and plus `"E"` still measured
coverage against 60. The copy is what decided it, key by key: the copied config never declared
`golden_required`, so profile E DID supply that one (`_risk_profile_keys = ['golden_required']`,
value `True`) while the copied `coverage_threshold: 60` and `qa_tools_order` outranked the same
profile - a preset that lands on exactly the knobs the copy happened to omit is not a preset
taking effect. `init` now GENERATES a minimal config, and `doctor` prints each profile-owned knob
with its effective value and its origin (`override` / `profile <X>` / `default`). The fix is to
stop COPYING, never to start injecting: nothing is written into `defaults` that the human or the
profile did not put there.

AC-RP-01..03 all read the resolution out of `doctor --json`, so against 1.99.0 they are red for a
REPORTING reason before a behavioural one: that engine emits no `effective` block to read at all.
The behavioural red - the generated config carrying declarations that outrank the preset - is
`AC-RP-06`, and it is the one that would have caught the defect.

- [x] AC-RP-01 - a fresh `init` into an empty project, plus `risk_profile: "A"`, resolves
  `qa_tools_order` to `["code-review"]` **through the engine**: `doctor --json` reports it under
  `effective` with `origin: "profile A"`. Red against 1.99.0 twice over: that `doctor --json`
  emits no `effective` block, and behind it the copied config declares the three tools
  explicitly. (INV-RISK-01)
- [x] AC-RP-02 - the same fresh init plus `"E"` resolves `coverage_threshold` to 80 and
  `golden_required` to `true`, both with `origin: "profile E"` (INV-RISK-01). Red against 1.99.0 on the missing
  `effective` block; behind it, the copied `coverage_threshold: 60` wins, while `golden_required`
  - which the copy never declared - was the one knob profile E did supply, at `True`.
- [x] AC-RP-03 - an explicit `coverage_threshold: 60` alongside `"E"` STAYS 60, reported with
  `origin: "override"` and a detail naming the profile it supersedes - information, not an error.
  The precedence is unchanged in both directions: the profile still supplies what the human did
  not declare. Red against 1.99.0 for the reporting reason only: the value was already 60 there,
  and no surface said where it came from - which is the diagnostic gap this case closes.
- [x] AC-RP-04 - an existing full-copy config with no profile is untouched: `readiness --json`
  over the same ledger moves only by the `acceptance` keys 2.2.0 DECLARED - `corpus_closed`
  (ADR-046), `smoke_closed` and `smoke_vetoed` (ADR-047), each absent in the `v1.99.0` payload
  and present-and-EMPTY here over a ledger with no such evidence - and with those removed the
  two payloads are equal; `init` freezes exactly the same `defaults` - not one key added, not
  one moved. Amended in 2.2.0: the assertion was byte identity until the release that
  deliberately added keys, and a payload still identical to `v1.99.0` would now prove the
  declared feature MISSING. Each addition is named in the block, so an undeclared one is still
  the drift this criterion refuses. A value equal to a
  former default is indistinguishable from a value a human chose, so nothing is deleted and
  nothing silently moves. The second half is what keeps `ENGINE_DEFAULTS` a REPORTING table:
  materializing it into `defaults` would make the kit's own value read as a human declaration
  downstream (`thresholds_declared` flips to true), which is the same confusion that made the
  copied config outrank the profile, pointed the other way. Both halves are timing-free (one
  ledger read twice; two inits compared on `defaults` only), because a case that measures whether
  the runner crossed a second boundary is not measuring the engine.
- [x] AC-RP-05 - `init` re-run on a project whose config the user edited preserves the user's file
  and reports the conflict (the T85 idiom), and a re-run on an untouched project reports
  `unchanged` - the generated bytes are deterministic, so idempotence survives generation.
- [x] AC-RP-06 - the generated config declares NO profile-owned knob: none of
  `qa_tools_order`, `coverage_threshold`, `golden_required` appears in it, whatever their value
  would have been, and neither does the ledger `init` freezes from it. This is the criterion that
  would have caught the defect: it is not about the values being right, it is about the file
  having no opinion the preset must fight. The owned set is read from the engine's own
  `RISK_PROFILES` table, so a knob added to a preset later is covered the day it is added. The
  case also asserts the config is a WORKING one - the detected repo, its test command, and a
  ledger the engine accepts - because a minimal file that cannot start a loop is not a fix.
- [x] AC-RP-44 - a `risk_profile` that is not one of the declared levels stops the engine's `init` with a nonzero exit that names the
  key and the valid levels, and no ledger is written; a valid level makes one. (INV-RISK-01) (origin: agent, confirmed: 2026-12-13)
  "Minimal" is bounded from BELOW by the same case: `fast_path.enabled` and `integration.enabled`
  are both `true` in the generated file, and `fastpath-eval` on that project does not answer
  `configured: false`. Those two blocks are exactly the knobs whose kit intent differs from the
  engine default - absent, `fastpath-eval` fails closed on every fresh project and readiness
  measures five dimensions instead of six - so generating instead of copying would otherwise have
  turned two shipped features off in silence. No profile owns either of them, which is why the
  same case can hold both halves: what the preset must decide stays absent, what the kit already
  decided stays present.

## The simplicity score advises by default (ADR-043) - closes on green `AC-SG-nn` smoke assertions

`simplicity-check` scored a diff against seven budgets the KIT chose and exited 1 on `OVERBUILT`,
while the same run printed - and the same JSON reported - that not one of those budgets had been
declared by the project (`budgets_declared: []`). The kit's own provenance doctrine (1.17.0) says
a default is an opinion and only a declaration is a requirement; the exit code contradicted the
sentence printed above it. The dominant dimension makes it concrete: `max_nesting` is 30% of the
score and it measures leading INDENTATION on added lines, not AST nesting, so a wrapped call
argument, JSX or a multi-line Java literal reads as deep nesting with no control flow present.
Reproduced on 1.99.0 and unchanged on 2.0.0: a six-line python diff whose only sin is a
continuation indented 36 columns scores `OVERBUILT/60` and exits 1. The devloop skill then
persisted that verdict with `log-gate --kind simplicity`, which caps readiness at 65 and blocks
convergence - so the opinion did not merely print, it stopped the loop.

2.1.0 makes the verdict ADVISORY by default (exit 0) and gates only where the project declares
both a numeric budget and `defaults.simplicity.gate: true`; `gate: true` with no budget is
refused by name (exit 2). The SCORE is untouched - weights, bands, hard cap and heavy-dimension
floor are all the same, because the measurement was never the defect. `max_nesting` is NAMED as
the indentation proxy it is (report, flag and JSON) rather than made language-aware, and the
config and metric keys are unchanged. `log-gate --verdict advisory` records a measured,
non-gating run so that an advisory can neither block nor read as a clean gate anywhere.

`AC-SG-07` is the RED PROBE: it runs the `v2.0.0` engine on the AC-SG-01 fixture and requires it
to exit 1 there. `AC-SG-04` is the one that would catch the NEW failure mode, which is worse than
the old one: a gate that blocks wrongly is loud, a gate that passes wrongly is silent.

- [ ] AC-SG-01 - a project with no `defaults.simplicity` at all runs the field fixture and exits
  **0**, reporting `mode: "advisory"`, `gate: false` and `budgets_declared: []`, with the human
  line naming the advisory mode. The verdict is STILL `OVERBUILT`: the criterion measures a
  softened EXIT, never a softened score, and a case that let the band move would be pinning the
  wrong thing.
- [ ] AC-SG-02 - a declared budget plus `defaults.simplicity.gate: true` restores today's
  behaviour exactly: `OVERBUILT` exits 1 with `mode: "gate"` and the declared budget listed, and
  a diff that is NOT overbuilt exits 0 under the same config - so the gate gates rather than
  merely failing. `--gate` on a project that declares budgets but not the flag reaches the
  identical exit, and the same project without it exits 0.
- [ ] AC-SG-03 - `gate: true` with only `indent_width` declared is a configuration error: exit
  **2**, the message names `defaults.simplicity.gate`, and no score is printed. A gate with no
  budget is not a gate, and `indent_width` is a parsing parameter rather than a budget - which
  is exactly why declaring only it does not satisfy the requirement. A refused run must leave no
  number anyone can quote.
- [ ] AC-SG-04 - the consumer half, measured against a CONTROL rather than asserted as a label.
  `log-gate --kind simplicity --verdict advisory` is accepted; the readiness gates line names it
  (`1 ok . 1 advisory (app/gate:simplicity), none blocking`) and never folds it into the `ok`
  count; `readiness --json` carries `advisory: true, blocking: false` on that row and `false` on
  a plain `pass`; the mirador subscore reads `ADVISORY` where a real clean gate reads `OK`; no
  readiness cap fires; and convergence is not blocked. The control is the SAME gate logged
  `fail`: it blocks convergence and is named as blocking on the same line. Without that control
  the advisory half would prove nothing.
- [ ] AC-SG-05 - the field fixture (six added lines, one file, one 36-column continuation) exits
  0, and `max_nesting` is named as a proxy in all three places a human reads: the report row
  (`max_nesting (indentation proxy)`), the explanatory line under the table, and the FLAG itself
  - the line someone would act on. `metrics_notes.max_nesting` carries the same sentence for
  machines. The metric key `max_nesting` and the config key `max_nesting_depth` are unchanged, so
  no existing config or consumer breaks, and the fixture still trips the proxy - a case whose
  fixture stopped tripping it would be measuring nothing.
- [ ] AC-SG-06 - no `RISK_PROFILES` entry owns a simplicity budget, read from the engine's own
  table rather than retyped, so a preset that starts owning one goes red the day it does and the
  gate decision gets made explicitly instead of by accident. `gate` never enters
  `SIMPLICITY_DEFAULTS`, where it would count as a budget and defeat AC-SG-03, and
  `_SIMPLICITY_NON_BUDGET` still excludes both non-budget keys. `uscha init` generates no
  `simplicity` block into the config or into the ledger it freezes: with advisory as the ENGINE
  default there is no kit intent that differs from it, which is the only reason the generator
  writes a knob at all (ADR-001 as amended). This is the simplicity-side complement of AC-RP-06.
- [ ] AC-SG-07 - the RED PROBE. The `v2.0.0` engine, read out of git and run on the AC-SG-01
  fixture, MUST exit 1 there - the behaviour this release removes - while this engine exits 0 on
  the same bytes. The case also asserts the probe fixture declares no budget (otherwise the old
  exit 1 was legitimate and the probe is the wrong one) and that the old engine reports no
  `mode`. Without git or the tagged copy it reports `None` = UNMEASURED, never a silent pass.
- [ ] AC-SG-08 - `--verdict advisory` is accepted only for the kinds whose default mode IS
  advisory (`simplicity`, `waste`). For `gate-check`, `golden-diff`, `pit-check` and `regression`
  the engine refuses with exit 2, names the kind, and the ledger is byte-identical afterwards: a
  FACT gate recorded as advisory would be a mandatory gate cleared by goodwill, which is the
  boundary ADR-043 promises not to move. The control (`waste --verdict advisory`) exits 0.

## The agent asks for DECISIONS, never for INFORMATION (ADR-044) - closes on green `AC-OA-nn` smoke assertions

Two field findings, one rule. In the first, the agent read a global default ("artifacts are
written in English") and turned it into a tree-wide rename: a new acceptance criterion, a new
`HANDOFF.md` rule and two new ADR decision items, none of them answered by a human. They were
approved BY REBOUND - inside a twenty-item summary the human said "ok" to - and the work was
cancelled after 112 files had already been renamed. The same shape, smaller, in a security fix:
a stack trace moved to `DEBUG` because that is generally good practice, inside a change whose
scope was something else. Neither is a hallucination; both are reasonable proposals, written in
the same voice as the items the human DID decide, which is exactly what makes them
indistinguishable once the conversation scrolls away. In the second finding, the devloop SKILL's
rule 5 told the agent to ASK the human for the current version of a tracked `.md` - information
the tree holds, so the question is noise, and cheap questions are what make an expensive one easy
to wave through.

2.2.0 rewrites rule 5 to READ the file (preserving its checkboxes and notes, never regenerating),
and introduces one trailing marker on the item's own line for anything the AGENT decided:
`(origin: agent)` while unconfirmed, `(origin: agent, confirmed: YYYY-MM-DD)` once a human has
confirmed THAT item. No marker means human origin, so nothing existing is retro-tagged.
Confirmation is per item: a package-level "ok" confirms none of them, which is the whole point.

The engine REPORTS it and nothing more. `spec-check` gains one conditional line naming the
unconfirmed items with `file:line` and an `agent_origin` object in `--json`; `readiness` prints
one line of its own, outside the gates rollup. Both are ADVISORY: no exit code changes, no cap
fires, no gate is credited or blocked. That is the 2.1.0 posture (ADR-043) applied on the day the
feature ships - a gate needs a budget the project adopted, and nobody has declared one.

`AC-OA-06` is the RED PROBE: the `v2.1.0` engine on the marked fixture must print no `origin:`
section. `AC-OA-04` is the one that would catch the failure mode that matters here - an advisory
that quietly moved a score would be a gate nobody declared - and it measures it against a
CONTROL, the same ledger with no markers at all, rather than asserting it.

- [ ] AC-OA-01 - an unconfirmed agent-origin item is LISTED: the human line reads
  `~ origin: N agent-origin item(s) unconfirmed --` followed by each id with its `file:line`
  (`AC-07 (ACCEPTANCE.md:4)`), across the `--spec` files, the `--acceptance` file, `HANDOFF.md`
  and every `docs/adr/*.md`; `--json` carries the same rows under
  `agent_origin.unconfirmed`. The EXIT CODE is byte-for-byte the one the same tree produces with
  the markers stripped: the criterion measures a report, and a case that let the exit move would
  be pinning the wrong thing.
- [ ] AC-OA-02 - an item whose marker carries a valid `confirmed: YYYY-MM-DD` is NOT listed and
  IS counted in `agent_origin.confirmed`. Both halves are asserted: a scanner that dropped the
  item silently and one that counted it would be indistinguishable from the count alone.
- [ ] AC-OA-03 - a malformed `confirmed:` counts as UNCONFIRMED and is NAMED with the value that
  failed - `soon` (not a date), `2026-13-40` (shaped like one, not a calendar date) and an empty
  value all list, each carrying `malformed confirmed: <value>`. A typo that read as a human's
  approval is the one failure this marker exists to prevent.
- [ ] AC-OA-04 - `readiness` prints `--- origin: N agent-origin item(s) unconfirmed` ONLY when
  N > 0, on a line of its own, never inside the gates rollup - and against a CONTROL (the same
  ledger and the same tree with every marker stripped) the score, the status, the gates line and
  every dimension are identical, the human output differing by exactly that one added line.
  `--json` carries `agent_origin` when there is something to report and is otherwise unchanged.
- [ ] AC-OA-05 - a tree with no marker anywhere reports NOTHING new: this engine's `spec-check`
  human output is byte-identical to the `v2.1.0` engine's on the same bytes, stdout and stderr
  and exit code. Silence where nothing was tagged is what makes the marker adoptable, and it is
  also the premise the red probe rests on.
- [ ] AC-OA-06 - the RED PROBE. The `v2.1.0` engine, read out of git and run on the AC-OA-01
  fixture, MUST print no `origin:` line and carry no `agent_origin` key - the behaviour this
  release adds - while this engine prints both on the same bytes. Without git or the tagged copy
  it reports `None` = UNMEASURED, never a silent pass.
- [ ] AC-OA-07 - a markdown typo cannot hide a decision. A fence that never closes leaves the
  lines after it scanned as prose (every other fence still hides its body); a confirmation
  appended after the original tag on the same line is read, so the item counts as confirmed;
  a marker inside an HTML comment is documentation and is skipped, like a fenced block.
- [ ] AC-OA-08 - an inline code span that opens on one line and closes on the next is
  documentation, not a decision (2.15.1): a marker inside it is NOT counted, and a real claim on
  the line after is still counted with its own `file:line`.
- [ ] AC-OA-09 - a real marker that follows the closing backtick of a multi-line span, on the same
  line, IS counted, on the line it sits on.
- [ ] AC-OA-10 - a span stops where its paragraph does: an unmatched backtick followed by a blank
  line, or by a new list item, does not pair with a backtick further down and swallow the real
  claim between them.
- [ ] AC-OA-11 - an unclosed bare fence opener hides nothing: the line of three backticks that never
  closes is read as prose, so its backticks do not pair with a tick on the next line and a real claim
  there is still counted with its line.
- [ ] AC-OA-12 - a heading and a thematic break (`---`, `***`, `___`) end the paragraph a span lives
  in: an unmatched backtick on a heading line, or above a thematic break, does not pair with one
  below it and swallow a real claim.

## Four field fixes from a live monorepo (2.2.0) - closes on green `AC-FF-nn` smoke assertions

Four reports from a team running the kit on a monorepo, each reproduced against the 2.1.0
engine before a line was written. They share one shape: the engine answered confidently about
a tree it was reading wrongly, or refused to answer at all about a fact the human could see.

1. `gate-check` read `git mv tests/a_test.py tests/b_test.py` as a DELETED test - a BLOCKER and
   exit 1 for a change that deleted nothing. And `--repo R` scoped nothing: in a monorepo one
   `git diff` carries every repo's hunks, so a sibling repo's findings were reported under
   whichever repo was named, with that repo's exit code behind them.
2. `spec-drift --repo R` looked for `SPEC.md` and `docs/adr/` only inside `repos[R].path`. A
   monorepo keeps ONE spec at the root, next to `uscha.config.json` - so the answer was "no spec
   documents", which is indistinguishable from "no drift" and stayed unnoticed for a week.
3. A green pipeline could not be recorded at all: `log-gate --kind` had no `ci`. The one fact
   every team already has, and the ledger had no word for it.
4. Adding a second service meant re-running `init`, which builds a NEW ledger and drops every
   step, snapshot and iteration; hand-editing `QA-LEDGER.json` instead trips the integrity
   checksum, correctly. There was no supported door, so the field used the destructive one.

The fixes stay inside the posture the kit already has. A rename becomes a MOVE - reported,
informational, never an absolution: a real deletion still blocks, and an AMBIGUOUS pair (two
files sharing one body) is refused rather than guessed, because guessing which moved where
would be inventing a fact to clear a gate. `--repo` scopes with `realpath` on BOTH sides (the
Windows 8.3 trap this repo has already paid for once). `spec-drift` names WHICH tree it read.
`ci` is admitted to the `--kind` vocabulary because it is MEASURABLE, not because it is useful -
it is a FACT gate, so `--verdict advisory` is refused on it exactly as on every other, and the
addition is declared in the CONSTITUTION template where that closed vocabulary is stated to the
project rather than only to the parser (ADR-014, INV-ADVISORY-01). `init --add-repo` grows the
repo list and moves nothing else. `AC-FF-10` is the RED PROBE: all four failures must still
reproduce on the `v2.1.0` engine.

The decision `init --add-repo` records rather than hides: a repo added with no evidence reads
as UNMEASURED, so every aggregate that averages over repos reads LOWER until its first snapshot
or gate lands. That is not a regression and the command says so - nothing already measured
moved, which `AC-FF-09` asserts entry by entry. Excluding an unmeasured repo from the average
instead would be the opposite mistake: an aggregate produced by silence, which the readiness
code refuses on purpose.

- [ ] AC-FF-01 - a rename is a MOVE, and the ENGINE detects it, not the caller's config: with
  `diff.renames false` set in the fixture, `gate-check --from-git` reports
  `moved: ["a_test.py -> b_test.py"]`, `removed_tests: []`, verdict CLEAN, exit 0. The CONTROL
  on the same tree shape - the file actually deleted - still reports it and still exits 1.
- [ ] AC-FF-02 - a diff whose producer did NOT detect renames is paired by CONTENT: a saved
  `git diff --no-renames` of a pure `git mv` reports the move and exits 0. Ambiguity is REFUSED,
  not resolved: two deleted test files sharing one body and two added ones pair with nothing,
  stay two deletions and still exit 1.
- [ ] AC-FF-03 - `--repo R` restricts the scanned hunks to `repos[R].path`. The same diff
  reports a `mobile-app` suppression unscoped and under `--repo mobile-app`, and NOT under
  `--repo backend-api`, which reads CLEAN with `scope: "backend-api"`. The exit code follows the
  scope: a deletion in `mobile-app` exits 1 for `mobile-app` and 0 for `backend-api`.
- [ ] AC-FF-04 - `spec-drift` searches the repo path FIRST and the config root second, and says
  which it read. With the SPEC at the root, `spec_source` is `root`, the file is analysed, and
  the human output says `CONFIG ROOT` instead of "no spec documents". A repo carrying its own
  `SPEC.md` still wins (`spec_source: repo`), and with no spec anywhere the answer is an honest
  empty at exit 0 - the command never gates, before or after.
- [ ] AC-FF-05 - `--kind ci` is a FACT gate, measured as PARITY with `gate-check` rather than
  against a literal: over two ledgers built identically, `readiness --json` after a `ci` fail is
  byte-identical to the one after a `gate-check` fail once the tool name is normalized, and
  `converged` exits 1 in both, naming `gate:ci`. A `pass` clears the gate it set; a `not-run`
  writes no iterations record at all, because absence is not evidence.
- [ ] AC-FF-06 - `--verdict advisory --kind ci` is REFUSED (exit 2, the refusal names what it
  refused) with the ledger byte-untouched, while the control `--kind simplicity --verdict
  advisory` is still accepted. A mandatory gate cleared by goodwill is what this ledger exists
  to refuse, and a new FACT kind inherits that on the day it ships.
- [ ] AC-FF-07 - `--ref` is stored on the record and travels to the `readiness --json` gates
  rollup; a run logged WITHOUT `--ref` carries no `ref` key on the record nor in the rollup.
  Absence is never invented - a receipt the engine made up is worse than no receipt.
- [ ] AC-FF-08 - `init --add-repo` appends and resets NOTHING: `steps`, `step_counter` and every
  existing repo's node are byte-identical across the add; the new node is exactly the shape
  `init` writes; the frozen config grows by one; the checksum is re-sealed (a following command
  loads the ledger). `uscha.config.json` gains the entry when it IS the source, and is left
  untouched with the divergence NAMED when its repo list has drifted from the frozen one. A
  duplicate name is refused with both files byte-untouched, and `--add-repo` without `--path` /
  `--type` is refused rather than guessed.
- [ ] AC-FF-09 - the added repo reads like a FRESH repo, never as a regression: it appears in
  `facts.static_unmeasured_repos`, arrives with no gate and no `tests_red`, trips no cap, and
  every repo that was already measured has a byte-identical `by_repo` entry before and after.
- [ ] AC-FF-10 - the RED PROBE. The `v2.1.0` engine, read out of git and run on these same
  fixtures, MUST still show all four failures: the rename blocks as a deleted test, `--repo`
  reports the sibling's finding, `spec-drift` says "no spec documents", and `--kind ci` and
  `init --add-repo` are rejected by the parser. Without git or the tagged copy it reports `None`
  = UNMEASURED, never a silent pass.

## An installed skill says which kit it came from (ADR-045, 2.2.0) - closes on green `AC-SK-nn` smoke assertions

THE FIELD CASE, not a hypothesis: skills sat under `~/.claude/skills/uscha-*` from kit **1.54.0**
while the kit itself was at **1.97.0**. An entire discovery ran on prose three months stale, and
nothing said a word -- a `SKILL.md` carried no version at all, so there was nothing to compare and
no place to compare it. Since 2.2.0 the GENERATED orientation block (repo rule 11) opens with
`<!-- uscha kit: X.Y.Z ... -->`, rendered from `uscha-kit/VERSION` by `tools/gen-skill-blocks.py`;
`tools/release.py` re-renders all 9 regions (18 before 2.21.0) in step 2, right after the six surfaces move and
before the facts gate, so the marker can never lag the release that shipped it (`AC-RL-03` asserts
that the pair lands in X); and `doctor` reads the marker out of every install root the installer
writes to. ADVISORY throughout -- it reports, it never gates, and `doctor`'s exit code is
unchanged. Measured by T162 through the `.sk-cases.json` sidecar.

- [ ] AC-SK-01 - all **10** rendered regions (ten skills × one tree; 9 before `uscha-exec-deck` (ADR-074); 18 until 2.21.0) carry `uscha kit: X.Y.Z`
  equal to `uscha-kit/VERSION`, and the stamp is RENDERED: both templates under
  `tools/skill-blocks/` carry the `{{version}}` placeholder. Eighteen hand-typed version strings
  would be exactly the duplication 1.97.0 removed, wearing a new hat. (Eighteen until 2.21.0.)
- [ ] AC-SK-02 - a `VERSION` that moves and blocks that do not is a **red**: over a throwaway copy
  of the generator's inputs, bumping only `uscha-kit/VERSION` makes `--check` exit **1** naming the
  drifted regions, and it writes NOTHING while saying so; the plain run then re-stamps all 9 and
  `--check` is green again. This is what makes the release wiring necessary rather than tidy.
- [ ] AC-SK-03 - `doctor` reports `outdated` with **both** versions for a planted install root
  stamped 1.54.0 (`installed`, `kit`, and a human-readable `SKILLS OUTDATED: installed 1.54.0 <
  kit X.Y.Z` line carrying the fix command), and `current` for one stamped with the kit's own
  version. **Exit 0 in both**: an install someone pinned on purpose is not a broken installation.
- [ ] AC-SK-04 - a missing install root is `not installed`, never an error: absent and empty roots
  both report `status: "not installed"` with `installed: null`, exit **0**, no traceback, and the
  doctor verdict is not ERROR. The kit installs one agent at a time; six absent roots are the
  normal shape of a healthy machine.
- [ ] AC-SK-05 - an installed block with NO marker at all -- every install that predates 2.2.0 --
  reads `outdated` with `installed: null` and the skills NAMED in `unmarked`. Reporting it as
  `current` would be the silent green the field case already paid for; inventing a version for it
  would be worse.
- [ ] AC-SK-06 - the RED PROBE. The `v2.1.0` engine, read out of git, cannot answer the question at
  all: it rejects `--installed` at the parser and its `doctor --json` carries no `skills_installed`
  key. Without git or the tagged copy it reports `None` = UNMEASURED, never a silent pass.
- [ ] AC-SK-07 - a REAL install answers the question. `install-uscha.py install --target claude
  --home <tmp>` puts `uscha-kit/VERSION` beside the installed skills, and the INSTALLED engine's
  `doctor --json` over that root reports `kit_version` equal to the kit's and the row `current`.
  Its own RED PROBE is the copy: delete it and the same engine over the same tree reports
  `kit_version: null`, status `unknown`, and a fix line NAMING the directories it read. Every
  planted fixture above passed while the thing a reader actually does reported UNMEASURED
  (found by running `docs/FIRST-USE-EN.md` end to end), so this case installs for real. An
  install that cannot complete reports `None` = UNMEASURED, never a silent pass.

- [ ] AC-SK-08 - the installer owns its own prefix and nothing else. With a foreign file named `VERSION` already in
  `<home>/.claude/skills/`, `install-uscha.py install --target claude --home <tmp>` leaves it byte-identical and writes
  the kit's own copy as `.uscha-kit-VERSION`; `uninstall` leaves the foreign file byte-identical again and removes
  the kit's copy. An install that cannot complete reports `None` = UNMEASURED.
- [ ] AC-SK-09 - a `--mode link` install resolves the kit it points into. With the copy and `uscha-install.json`
  removed, the kit-version lookup of the installed engine returns the kit's version and a location whose
  `realpath` is the kit checkout. A link install that cannot complete (no junction or symlink privilege)
  reports `None` = UNMEASURED.

## Codex pilot fixes (2.4.0) - closes on green `AC-CX-nn` smoke assertions (T167)

Five fixes from the Codex pilot, plus the RED probe. The block runs the engine and the installer over throw-away
repos; AC-CX-04 to AC-CX-06 read the repo's own skills and docs.

- [ ] AC-CX-01 - `check-coverage` on a python repo with no coverage report exits 2 and prints UNMEASURED (never
  BELOW). Control: with a real report of 1 line covered out of 10 (witnessed by a run) and `--threshold 60` it
  exits 1, so the fix narrows the no-report case and does not weaken the gate.
- [ ] AC-CX-02 - `install-uscha.py init --repo <python repo>` writes a `.gitignore` that holds `__pycache__/` and
  `*.pyc`, and no pattern line (a line that does not start with `#`) names `reports`.
- [ ] AC-CX-03 - an existing `.gitignore` is byte-identical after `init` and after `init --force`, and a second
  `init --json` reports the `.gitignore` operation as `unchanged`.
- [ ] AC-CX-04 - every `uscha-kit/.claude/skills/*/SKILL.md` carries the phrase "the visible reply IS the
  statusline", and `python tools/gen-skill-blocks.py --check` exits 0.
- [ ] AC-CX-05 - the `uscha-devloop` `SKILL.md` carries the phrases "Tick measured-but-unchecked boxes before
  closing" and "reports/` is EVIDENCE, not build noise".
- [ ] AC-CX-06 - in the skills' `SKILL.md`, `README.md`, `uscha-kit/README.md`, this file, `docs/FIRST-USE.md`,
  `docs/FIRST-USE-EN.md` and the two `uscha-claude-code-doc` pages, no line shows the engine script or the shell
  variable for it followed directly by the phase name as if it were a subcommand, unless the line itself carries a
  negation cue. A phrase check over those files; it does not run any command.
- [ ] AC-CX-07 - the RED PROBE. The `v2.3.0` installer, read out of git, writes no `.gitignore` on `init` over a bare
  python repo; the current installer does. Without git or the tagged copy it reports `None` = UNMEASURED.

## Operability is measured, not phase-8 prose (ADR-048, 2.2.0) - closes on green `AC-OP-nn` smoke assertions

THE FIELD FINDING, twice in a row: release by CI, the reset/seed script and the RUNBOOK arrived in
the LAST WEEK of two projects. Not because anyone decided to defer them -- because nothing ever
asked. The devloop NAMED the four in phase 8 prose, and a narrated dimension is not a weak gate,
it is an absent one: it produces the same output whether the work was done or forgotten. Since
2.2.0 `operability --repo R` reads the four FACTS out of the tree (a workflow step running the
repo's CONFIGURED test command, a workflow that publishes or attaches a release asset, a
`RUNBOOK.md` naming start/config/rollback/smoke in EN or ES, a declared `seed_command` whose
script is on disk), never executes anything, and always exits 0. The POSTURE is the risk
profile's: `defaults.operability.gate` is `false` by the engine's own default and `true` on
presets C, D and E, which makes it a profile-OWNED knob -- the first one that lives a level down
in `defaults`, so the origin ladder now reads DOTTED knob names. Measured by T165 through the
`.op-cases.json` sidecar.

- [ ] AC-OP-01 - with no CI workflow in the tree, `operability` reports `ci: missing`, exits **0**,
  and under profile B the persisted `gate:operability` record is ADVISORY: non-blocking in the
  readiness rollup and never folded into the `N ok` count. The fact is reported on every profile;
  only the profile decides whether it gates.
- [ ] AC-OP-02 - under profile E an absent RUNBOOK persists `fail` with `missing: [runbook]`, the
  rollup row is blocking (cap <=65, convergence blocked), and `phase --require pr-ready` exits 1
  NAMING `runbook missing`. "static-gate gated=1 (gate:operability:1)" tells a human the gate is
  red without telling them whether to write a workflow or a RUNBOOK.
- [ ] AC-OP-03 - the CONTROL PAIR, same tree: with all four artifacts present the verdict is
  `pass` under profile E and `advisory` under profile B, with a byte-identical note -- the posture
  is isolated from the facts. `readiness` prints the one line
  (`--- operability: ci ok - release ok - runbook ok - seed ok`) and prints NOTHING at all when no
  record exists (conditional silence, house rule).
- [ ] AC-OP-04 - a RUNBOOK that exists but skips headings reports `missing sections (rollback,
  smoke)` and names the file it read. Reading the file and reporting `ok` would be the narrated
  green this command exists to replace.
- [ ] AC-OP-05 - a declared `seed_command` whose script is not on disk reads
  `seed: missing (script not found: scripts/seed.py)`. The declaration is not the artifact.
- [ ] AC-OP-06 - the knob is the PROFILE's: the config `init` generates declares no `operability`
  key at all, and with `risk_profile: E` declared by hand `doctor` reports
  `effective operability.gate = True` with origin `profile E`, exit code unchanged. The
  complement of AC-RP-06 for the knob this ADR adds.
- [ ] AC-OP-07 - a CI system this engine does not read (`.gitlab-ci.yml`) is NAMED `unknown`, and
  with nothing `missing` the record stays ADVISORY even under a declared gate. Failing it would be
  a red nobody measured; passing it would be a green nobody measured, and under a gate the second
  is the false clean ADR-043 exists to refuse.
- [ ] AC-OP-08 - the RED PROBE. The `v2.1.0` engine, read out of git, cannot answer any of this: no
  `operability` subcommand, `log-gate --kind operability` rejected at the parser, and no
  `operability.gate` in `doctor --json`'s effective settings. Without git or the tagged copy it
  reports `None` = UNMEASURED, never a silent pass.
- [ ] AC-OP-09 - a knob TURNED OFF by hand is an `override`, whatever the profile supplies. On a
  FROZEN config under `risk_profile: E` -- where `init` already expanded `operability.gate: true`
  and `_risk_profile_keys` still names the key -- a hand-declared `operability.gate: false`
  reports gate off with origin `override` and prints `gate: declared false`, not
  `not declared, origin profile E`. Crediting the preset with the opposite of what it supplies
  erased a decision someone made on purpose. CONTROL: the same profile untouched still reads
  `declared, origin profile E`.

## Recorded decisions
- ADR-001 — The risk profile modulates the flow (kit-shipped, overridable presets).
- ADR-002 — `golden_required`: a declarable cap for "an approved golden must exist".
- ADR-003 — Fast-path entry is granted by measured signals, never by opinion.
- ADR-004 — The golden-touched veto is deferred until a golden↔source mapping exists.
- ADR-005 — Spec drift is detected mechanically and reported as advisory — never gated.
- ADR-006 — The golden↔source mapping is derived by measurement; the veto it unblocks is opt-in.
- ADR-007 — Evidence records the commit and tree state it was measured at.
- ADR-008 — The clean-room verifies the COMMIT; the engine never decides what to run.
- ADR-009 — Candidate specs in quarantine: the agent authors, only the human promotes.
- ADR-010 — The behavior ledger: human-readable table, machine-enforced rules.
- ADR-011 — No shared extraction engine; spec-drift and reverse discovery stay separate.
- ADR-012 — Published claims are compiled artifacts of derived facts (SYSTEM-FACTS).
- ADR-013 — Discovery emits a typed CANDIDATE-DELTA; verdicts become ledger objects.
- ADR-014 — Fidelity is a vector; an advisory-class dimension can never gate.
- ADR-031 — `uscha top` is a raw-ANSI terminal projection of the ledger, wired like `mirador`.
- ADR-032 — One engine subcommand (`top --json`) computes the whole projection; the TUI renders.
- ADR-033 — The verdict is the only thing `uscha top` writes, and it writes it through the existing `curate`.
- ADR-034 — `render(state, size)` is pure; golden frames are its oracle, with a negative-honesty fixture.
- ADR-036 — The instrument reads family-prefixed criteria (`AC-<FAMILY>-<n>`); the bare form is unchanged.
- ADR-037 — `o` triggers the command the HUMAN supplied at launch, then the engine's own `snapshot` ingests; the TUI never decides what to run and never writes.
- ADR-038 — TERMINADO is sealed to the exact code state: reports are content-hashed at ingest, the seal is DERIVED at read time (never stored), and DONE does not render 100% while it is measured broken (INV-T1, INV-TOP-06).
- ADR-039 — Evidence freshness is decided by CONTENT and COMMIT, not by the clock alone: a report is current when no source changed since the run that produced it, whatever the mtimes say; and the seal tolerates commits that touch no source (amends ADR-038).
- ADR-041 — The dogfooding criterion is decided by git ANCESTRY, not by a wall clock — and the release ritual is a script that refuses (I1..I9), not prose a human re-reads.
- ADR-042 — The cross-vendor arm: a SECOND vendor compiles the whole bench, blind, under the same withheld oracles; `--write-mode return` because the machine's approval policy forbids exec writes, and 0 executed commands means the confound that mode would have introduced does not exist.
- ADR-043 — The simplicity score ADVISES by default: only a declared budget plus `defaults.simplicity.gate` makes it exit 1, `max_nesting` is named as the indentation proxy it is, and `log-gate --verdict advisory` records a measured, non-gating run that never reads as `ok`.
- ADR-044 — The agent asks for DECISIONS, never for INFORMATION: information the tree holds is READ, and every acceptance criterion, ADR decision item or `HANDOFF.md` rule the AGENT introduced carries `(origin: agent)` until a human confirms THAT item with `confirmed: YYYY-MM-DD` — reported by `spec-check` and `readiness` as ADVISORY.
- ADR-045 — The generated orientation block carries the kit version, and the release script re-renders it: an installed skill can be dated, and `doctor` compares it against the kit — advisory, never a gate.
- ADR-046 — Field truth for greenfield: a REAL-INPUT corpus is an evidence class (`corpus-run`), scored against a threshold the PROJECT declares — advisory with none declared, a FACT gate with one — and a green tagged run closes an acceptance criterion MEASURED; the `field` readiness dimension is deferred to its own ADR.
- ADR-047 — The smoke run is MEASURED evidence: phase 7 produces `reports/smoke.json` (`checks` with a `name` and a boolean `ok`) and `smoke-ingest` persists `gate:smoke` — a failed check blocks like any FACT gate, an empty or malformed report is exit 2 naming it, `smoke` refuses `--verdict advisory`, and a check named `AC-nn ...` closes that criterion MEASURED while a failed one VETOES it.
- ADR-048 — Operability is a MEASURED dimension: `operability` reads CI, release, the RUNBOOK and the seed command as facts in the tree and persists `gate:operability` — advisory on risk profiles A/B, a BLOCKER on C/D/E through the profile-owned knob `defaults.operability.gate`.

Each ADR carries its own checkable Verification block; the executable form of those checks is
the smoke suite (`uscha-kit/tests/smoke-engine.sh`), not `AC-nn` criteria here — a kit change
is accepted by a green smoke, which is how uscha verifies its own engine.

## Field truth for greenfield: `corpus-run` (ADR-046) - closes on green `AC-CO-nn` smoke assertions

A field report from a live greenfield build: the parser passed every test its author wrote and
was wrong; the REAL corpus is what exposed it (96.96 % -> 99.645 % after the fix). In greenfield
every test payload is invented by the agent that wrote the code, and `characterize`/`golden-diff`
have no answer there - their doctrine is "the old code is the truth" and there is no old code.
`corpus-run` is the missing evidence class: real inputs with their real expected outputs, run
through the real command, scored as a percentage the ledger persists like any other FACT.

The posture of 2.1.0 holds. With NO threshold declared anywhere (`--threshold`, else
`repos[R].corpus_threshold`, else `defaults.corpus_threshold`) the run is ADVISORY - measured,
persisted, gating nothing, and never inside the `N ok` count. With one declared, `gate:corpus`
is a FACT gate: `fail` caps readiness <= 65 and blocks convergence through the same record shape
`gate-check` writes. `log-gate --kind corpus` is the parity door for a run measured elsewhere,
and it accepts `advisory` because the check's own default mode IS advisory - the closed
vocabulary is otherwise untouched, and `--kind ci` still refuses it.

The `field` DIMENSION and its weight are deliberately NOT in this release (ADR-046,
Consequences): a weighted dimension moves every existing project's score on upgrade and is owed
its own ADR. What ships is the instrument, the gate the project declares, the criterion closure,
and one conditional readiness line.

- [ ] AC-CO-01 - a 3-case corpus with 2 hits and `--threshold 90` exits 1 and persists a
  `gate:corpus` record reading 66.7 % (2/3), gated, NOT advisory, with the missing case named;
  `readiness` shows `--- field <repo>: corpus 66.7 % (2/3) < 90 % FAIL` and the same state in
  `--json`.
- [ ] AC-CO-02 - a ticked `AC-FIELD-01` with no run reports `narrated_only`; a GREEN run carrying
  `--ac AC-FIELD-01` closes it MEASURED and attributes it in `acceptance.corpus_closed`; a later
  FAILING run on the same tag REOPENS it. Red or unbudgeted evidence closes nothing.
- [ ] AC-CO-03 - a corpus declared in `repos[R].corpus` and never run reads UNMEASURED on the
  field line; a repo that declares none produces no field entry and no field line; a project with
  no corpus anywhere is silent, so its readiness text and payload are what they were before.
- [ ] AC-CO-04 - with no threshold declared anywhere the run is ADVISORY at exit 0, the record is
  stamped `advisory` with zero gated findings, and the gates line reads `0 ok - 1 advisory`,
  never inside the ok count. The precedence ladder is measured end to end:
  `defaults.corpus_threshold` gates, `repos[R].corpus_threshold` overrides it, `--threshold`
  overrides both.
- [ ] AC-CO-05 - a corpus that is missing, empty, malformed (naming the LINE NUMBER) or missing an
  `input`/`expected` key REFUSES at exit 2 and persists NO record. An unreadable corpus scored as
  0 % would be an unmeasurable input reported as a measured catastrophe.
- [ ] AC-CO-06 - a case that outruns `--timeout` is a miss named `timeout`, and a non-zero exit is
  a miss named with its code. Determinism: file order is run order, so the same corpus reports the
  same misses in the same places.
- [ ] AC-CO-07 - the CONTROL PAIR: over one ledger, a PASSING corpus caps nothing (the score
  stands above 65 with `cap_reason` null), and a FAILING corpus on a second repo caps the same
  ledger at exactly 65 with `BLOCKER` named as the reason. Without the control the "caps nothing"
  half would be an assertion, not a measurement.
- [ ] AC-CO-08 - `log-gate --kind corpus` accepts `pass`, `fail`, `advisory` and `not-run`, and a
  `fail` logged through it appears as blocking in the gates rollup; `--kind ci --verdict advisory`
  is still refused at exit 2, so the closed vocabulary did not open.
- [ ] AC-CO-09 - the RED PROBE. The `v2.1.0` engine, read out of git and run on these same
  fixtures, has neither `corpus-run`, nor `--kind corpus`, nor a `field` block in
  `readiness --json`. Without git or the tagged copy it reports `None` = UNMEASURED, never a
  silent pass.
- [ ] AC-CO-10 - a record logged through the `log-gate --kind corpus` PARITY door carries no
  `corpus` block, so it produces NO field line and NO `field` entry -- rendering it anyway
  printed `corpus None % (None/None) >= None % PASS`, honest-looking nonsense. It still GATES:
  the record counts in the rollup like any other, which a silent exclusion could quietly drop.
- [ ] AC-CO-11 - a FAILING corpus run carrying `--ac AC-n` VETOES that criterion: with a green
  `AC-n` testcase in the reports it is `narrated_only` again, `measured_closed` drops it and
  `corpus_vetoed` names it. ADR-046 always called a failing run *evidence AGAINST*; the engine
  used to merely skip it, so a green testcase went on closing a criterion the field had refuted.
  CONTROL: an ADVISORY run carrying the same `--ac` measured against no adopted budget and
  vetoes NOTHING -- neither green nor red (ADR-043).

## The smoke run as measured evidence: `smoke-ingest` (ADR-047) - closes on green `AC-SI-nn` smoke assertions

The ledger ingests JUnit, coverage, linters, a static gate's XML and a CI verdict. Phase 7 was
still prose: "the jar served /admin", "the simulator answered 200 in 6 ms" arrived as a sub-agent
NARRATING, believed because it was written confidently. A field report made the cost concrete -
every simulator run returned an empty list because the database had no rows, and the smoke was
reported as verified. An empty list is a 200. **Evidence is executed, not narrated.**

The contract is the smallest thing a shell script can emit: `{"checks": [{"name": ..., "ok":
true|false, "status": ..., "latency_ms": ..., "evidence": ...}]}` - `name` and a BOOLEAN `ok`
mandatory, the rest optional, validated when present and never invented when absent.
`smoke-ingest --repo R --report reports/smoke.json` persists `gate:smoke` through the same
static-gate record `gate-check` writes: a failed check caps readiness <= 65 and blocks
convergence, and a later clean report clears it.

`smoke` joins the closed `--kind` vocabulary as a FACT and is NOT advisory-capable. The asymmetry
with `corpus` is the decision: a percentage needs an adopted budget, so an unbudgeted corpus run
is honestly advisory; `ok` is binary, so an advisory smoke would be a mandatory gate cleared by
goodwill. No new weight, no new cap, no config key - a project that never ingests a report keeps
the readiness text and the payload it had.

- [ ] AC-SI-01 - a report with one `ok: false` check exits 1 and persists a GATED, non-advisory
  `gate:smoke` record naming the failed check; it is blocking in the gates rollup, and a later
  clean report clears it (latest-per-tool, like every other fact gate).
- [ ] AC-SI-02 - a ticked `AC-28` with no evidence reports `narrated_only`; a check named
  `AC-28 ...` inside a PASSING report closes it MEASURED and attributes it in
  `acceptance.smoke_closed`, and the `narrated-only` line names the smoke path.
- [ ] AC-SI-03 - a FAILED tagged check VETOES: it holds `AC-28` open even though a green check in
  another repo closed it, and it is reported in `acceptance.smoke_vetoed`. A green check inside a
  FAILING report closes nothing at all - the run it belongs to did not hold.
- [ ] AC-SI-04 - an EMPTY `checks` list REFUSES at exit 2 naming what was empty and persists no
  record. A run that verified nothing is not a clean gate; scoring it `0 failed -> PASS` would
  manufacture a green out of an absence.
- [ ] AC-SI-05 - a check without a boolean `ok` (`"true"`, `1`) refuses at exit 2 NAMING the
  check; so do a check with no `name`, a report with no `checks` key, malformed JSON and a
  missing file. Nothing is persisted in any of the six cases.
- [ ] AC-SI-06 - the record carries the MEASUREMENT: the report path, the ok/failed counts and the
  per-check receipts with their status. The readiness line NAMES the failed check, exactly one
  line is printed, and a repo that ingested nothing produces no entry, no line and no `smoke` key.
- [ ] AC-SI-07 - the CONTROL PAIR: over one ledger, a PASSING smoke caps nothing (the score stands
  above 65 with `cap_reason` null) and a FAILING smoke on a second repo caps the same ledger at
  exactly 65 with `BLOCKER` named. Without the control the "caps nothing" half would be an
  assertion, not a measurement.
- [ ] AC-SI-08 - `log-gate --kind smoke` accepts `pass`, `fail` and `not-run`, and a `fail`
  logged through it appears as blocking in the gates rollup; `--verdict advisory` is REFUSED at
  exit 2 saying why - a smoke check is a binary fact.
- [ ] AC-SI-09 - the RED PROBE. The `v2.1.0` engine, read out of git and run on these same
  fixtures, has neither `smoke-ingest`, nor `--kind smoke`, nor a `smoke` block in
  `readiness --json`, nor `acceptance.smoke_closed`. Without git or the tagged copy it reports
  `None` = UNMEASURED, never a silent pass.

## The first-use walkthrough (2.2.0) - closes on green `AC-FU-nn` smoke assertions

The entry experience asked a newcomer to learn the model before seeing one complete result.
`docs/FIRST-USE-EN.md` and its Spanish twin `docs/FIRST-USE.md` are the short path instead: one
verified runtime (Windows + git-bash + Python 3.13 + Claude Code, on a small Python repo), the
install and the first skill invocation together, ONE bounded change with ONE criterion, the
EXECUTED evidence that closes it, and the merge left to the human. Every transcript in the page
is real output from that run; the two agent-driven steps are labelled *not exercised here*
rather than dressed up as a transcript. These are DOC criteria: the smoke block measures the
page, not the engine. Measured by T166 through the `.fu-cases.json` sidecar.

- [ ] AC-FU-01 - the guide is reachable from all three entry points: `README.md` links
  `docs/FIRST-USE-EN.md`, `site/index.html` links it, and `site/es/index.html` links the Spanish
  twin `docs/FIRST-USE.md`. A walkthrough nobody can find is a walkthrough nobody reads.
- [ ] AC-FU-02 - every fenced `bash` command in the guide that invokes the ENGINE (`qa_ledger.py`,
  through the `QL` variable the guide itself defines) or the INSTALLER (`install-uscha.py`) exits
  **0** when the block extracts them and runs them **in order** in a clean temp project. Two
  substitutions are made and named in the sidecar: the leading `python` becomes the interpreter
  running the suite, and `QL` is rebound to the engine under test instead of the reader's `$HOME`
  install. Every other line -- `npx` (it reaches the npm registry), `cd`, `pytest`, and the
  `/uscha-*` agent invocations -- is EXCLUDED and listed by name, never silently dropped.
- [ ] AC-FU-03 - the three routes name skills that exist: every `/uscha-<name>` token in the
  routes section resolves to `uscha-kit/.claude/skills/<name>/SKILL.md`. Navigation over existing
  capabilities, never a new mode invented in prose.
- [ ] AC-FU-04 - the twins agree AND render narrow: both files carry the same number of fenced
  blocks, in the same languages, with byte-identical command lines inside the `bash` fences, and
  no line inside any fence of either twin exceeds **120** columns -- so a phone-width layout
  never has to scroll sideways. Repo rule 3 with an instrument.
- [ ] AC-FU-05 - neither twin promises a completion time: no digit sits next to `minutes` /
  `minutos` / `minute` / `minuto` in either direction. The kit measures evidence, not effort, and
  the one runtime the page claims is the one that was exercised. (Client and project names are
  AC-03's hash scan over every tracked file; this criterion pins the time promise only.)
- [ ] AC-FU-06 - the transcripts are the engine's, still. For every `readiness` fence in either
  twin that shows a `narrated-only:` line, the sentence the page prints EQUALS the sentence this
  engine prints (normalised only for the `<repo>` / `<home>` placeholders and the guide's
  declared continuation convention). A page that claims real output must go RED when the output
  moves, instead of shipping prose the engine stopped saying.

## The Anthropic arm (ADR-050) - closes on green `AC-CA-nn` smoke assertions

The three Claude arms were compiled by hand and each recorded only the bare alias handed to the
API (`"haiku"`, `"sonnet"`, `"opus"`) in its `COMPILATION.json`. What each alias resolved to on
Anthropic's backend was never captured - the last UNMEASURED item ADR-042 left open (item 8).
`tools/bench-compile-claude.py` is the dispatcher that closes it for every future round: it
re-runs a Claude arm through headless `claude -p` under the Codex arm's exact protocol, keeps the
alias in `compilation_report.model` (so the bench's anonymised lettering is unchanged) and records
the EXACT resolved model id in `model_version` and `backend.model_slug`. This release LANDS the
tool, dry-run-proven, exactly as `bench-compile-codex.py` was first landed: no live `claude -p`
compilation, no spend, and the frozen v1 `c-haiku/`, `c-sonnet/`, `c-opus/` records untouched. A
real round - the user copying a validated staged run into `c-<alias>/` - comes later and is what
finally records the id. Measured by T168 through the `.ca-cases.json` sidecar; the criteria that
read the repo-root dispatcher report UNMEASURED from an extracted kit, never a silent pass.

- [ ] AC-CA-01 - `--dry-run` renders a prompt for all 12 entries and dispatches or stages
  NOTHING: `run_entry` returns `DRY-RUN` with a non-empty prompt for every entry, and no
  `COMPILATION.json` appears anywhere under the temp target root. Landing the tool is not running
  it.
- [ ] AC-CA-02 - no oracle string reaches the arm. Every rendered prompt is oracle-free under the
  ported leak audit (same thresholds as the Codex arm), a distinctive oracle string planted into
  the prompt TRIPS the audit, and a RED PROBE breaks the audit (`leaks()` returns `[]`) to prove
  the assertion is load-bearing: with it broken the planted case stops refusing, so an audit that
  ever went silent turns this criterion red.
- [ ] AC-CA-03 - the prompt sha256 is re-derivable: byte-stable across two `--dry-run` renders (a
  prompt is a pure function of the committed canonical package and the shared `slots.json`), and,
  because the arm reuses the SAME slot table as the Codex arm, byte-identical to the Codex arm's
  committed prompt hashes when `CODEX-ARM-RUN.json` is present.
- [ ] AC-CA-04 - a returned payload validates and records an EXACT id, not a bare alias. A canned
  payload built from the frozen `c-opus` source stages a `COMPILATION.json` that `compile-validate`
  exits 0 on and PROMOTES; `compilation_report.model` is the bare alias `opus` while
  `model_version` and `backend.model_slug` carry an exact id (the alias-vs-exact distinction
  asserted directly), `backend.vendor` is `anthropic`; and a corrupted payload (one source
  `sha256` rewritten) is a NAMED refusal into `x-opus-REFUSED/`, exit 2, never a silent stage. No
  `claude` was dispatched.
- [ ] AC-CA-05 - this release added a dispatcher, not a fifth arm. The anonymised model map is the
  pinned four-key `{codex: M1, haiku: M2, opus: M3, sonnet: M4}`, and the 36 frozen v1 Claude arm
  records still carry the BARE alias in `compilation_report.model` (a representative entry's three
  still `compile-validate`) - proof this release rewrote none of them.
- [ ] AC-CA-06 - the no-tools guarantee is MEASURED, not merely flagged. A clean event stream
  counts 0 `tool_use` blocks and recovers the exact model id from the result; a stream carrying a
  `tool_use` counts more than 0, which `run_entry` turns into a REFUSAL - so a real run that ever
  reached a tool cannot stage a compilation; and `build_command` carries the isolation posture
  (`--restricted`, `--tools ""`, `--strict-mcp-config`, `--permission-prompts none`,
  `--json-schema`, `--max-budget-usd`).

## QA-tool readiness (ADR-051) - feature acceptance, closes on green `AC-QT-nn` smoke assertions

The hole: Phase 3 runs QA tools (`qa_tools_order`) the kit orchestrates but does not ship, and
nothing checked they were installed - a loop could converge trusting a tool that never ran. The
six-source resolver (`resolve_qa_tool`) turns "a declared tool is not installed" into a fact that
blocks under every profile; `code-review` is a harness built-in, assumed and reported honestly as
not measured, so a fresh machine is not blocked. T169 runs every case under an ISOLATED HOME so
the resolver is machine-independent. AC-QT-10 runs the v2.5.0 engine out of git - from an extracted
kit it reports UNMEASURED, never a silent pass.

- [ ] AC-QT-01 - profile C with `judgment-day` absent (empty home) -> `qa-tools-check` exits 1
  naming it, `verdict: fail`; the readiness rollup carries a `gate:qa-tools` row that is blocking
  and not advisory (the ≤ 65 cap); and `phase --require pr-ready` refuses, naming "qa tools" and
  `judgment-day`.
- [ ] AC-QT-02 - `log-step --tool judgment-day` on that machine stamps `source=MISSING`, records
  the step `unverified: true`, and the repo does NOT converge: an unverified step cannot satisfy a
  listed tool.
- [ ] AC-QT-03 - the same two tools declared in `defaults.qa_tools_external` -> `qa-tools-check`
  exits 0, `verdict: pass`, and each resolves with source `declared-external` (origin recorded).
- [ ] AC-QT-04 - profile A never asks for `judgment-day`/`improve`: the effective
  `qa_tools_order` is `["code-review"]` only, and the run passes (exit 0).
- [ ] AC-QT-05 - a pre-change ledger (steps with no `source`/`unverified`, re-sealed with the
  engine's own integrity hash) loads clean and converges exactly as before - old-ledger
  compatibility is pinned.
- [ ] AC-QT-06 - `code-review` with no skill dir, no plugin and no declaration resolves to
  `builtin-assumed` and exits 0: a harness built-in is never a block and never a false clean.
- [ ] AC-QT-07 - a tool provided by an installed+enabled plugin (fabricated `installed_plugins.json`
  + `enabledPlugins` + `commands/<tool>.md` under an isolated home) resolves with source `plugin`
  and a 64-char sha256.
- [ ] AC-QT-08 - no `qa_tools_order` declared -> `qa-tools-check` reports UNMEASURED, exits 0 and
  persists nothing (the ledger is byte-identical before and after); a list is never synthesized.
- [ ] AC-QT-09 - RED PROBE: a copy of the engine with the resolver's MISSING return neutralised
  turns the profile-C case green (exit 0) where the real engine refuses (exit 1) - proof the
  MISSING gate is load-bearing.
- [ ] AC-QT-10 - SHIPPED PROBE: the v2.5.0 engine out of git has no `qa-tools-check` subcommand,
  no `gate:qa-tools` and no step provenance (`log-step` prints no `source=`); without git this
  reports UNMEASURED, never a silent pass.
- [ ] AC-QT-11 - a ledger initialised WITHOUT `qa_tools_external` (profile C, empty home, so
  `qa-tools-check` exits 1) -> the human declares `judgment-day`/`improve` in the LIVE
  `uscha.config.json` after `init` -> `qa-tools-check` exits 0 with no re-init, the ledger's frozen
  config still does not declare it, and `doctor --json` (`effective.qa_tools_external`) and
  `qa-tools-check --json` (`qa_tools_external`) report the SAME value and the same origin
  `live-config`. RED PROBE: an engine copy that reads only the frozen copy stays at exit 1.
  Precedence is PER KEY: with the frozen config declaring them, a live file that OMITS the key
  keeps them `declared-external` with origin `frozen` (exit 0, `log-step` stamps
  `source=declared-external` -- no false block); a live explicit `[]` withdraws them (exit 1,
  `judgment-day` MISSING, origin `live-config`); a live string value is refused loudly, naming
  `qa_tools_external` and the file. RED PROBE: a strict-live engine copy (any live file wins, an
  omitted key reads as none declared) turns the omitted-key case into exit 1.
- [ ] AC-QT-12 - a QA skill placed ONLY under the pi root `~/.agents/skills/<name>/SKILL.md` of an
  isolated home resolves as `global-skill` with `root: codex/pi` (both read that folder), its path and a 64-char sha256, and the
  check exits 0. RED PROBE: an engine copy that probes only the claude root resolves it MISSING.
- [ ] AC-QT-13 - `log-gate --kind qa-tools --verdict pass` is refused by argparse with exit 2 and
  the ledger is byte-identical before and after: the gate has one door, `qa-tools-check`. RED
  PROBE: an engine copy with `qa-tools` back in the `--kind` choices accepts it (exit 0).

## The installer reports its extras (ADR-052) - closes on green `AC-IX-nn` smoke assertions

The gap: 2.6.0 made a declared QA tool that is not installed a FACT gate in the engine
(`qa-tools-check`), yet a fresh `install` put the nine kit skills in place and said nothing about
the dev loop's QA tools or the optional engram. Since 2.7.0 the installer DETECTS AND TELLS: after
the install transaction commits it reports, through the engine's own `resolve_qa_tool`, how the
kit default order (`code-review`, `judgment-day`, `improve`) resolves on the target machine, and
whether engram is present - usable from Claude: the plugin installed and enabled with its
installPath on disk, or an MCP server named exactly `engram` at machine level (the binary on PATH
is reported, but alone reads "binary found, not wired into Claude") - printing the commands a
human may run. It installs nothing, adds no flag, shows no prompt,
copies no QA skill and runs none of the commands. Every case runs under an isolated empty
HOME/USERPROFILE with `CLAUDE_CONFIG_DIR` dropped and PATH at an empty directory.

- [ ] AC-IX-01 - `install --target claude` on an EMPTY home exits 0 with every kit file in place and
  reports `judgment-day` and `improve` as MISSING, `code-review` as `builtin-assumed` ("assumed,
  harness-provided, not measured"), the order as "the kit default order; your project's risk
  profile may need fewer", and engram as missing with the three commands
  (`claude plugin marketplace add Gentleman-Programming/engram`, `claude plugin install engram`,
  `engram setup claude-code`) and the note that the binary is a separate download; `--json`
  carries the same sources under `extras`; the target's `skills/` holds EXACTLY the ten kit skill
  directories (set equality), so a copied QA skill is a red.
- [ ] AC-IX-02 - a planted `~/.claude/skills/judgment-day/SKILL.md` resolves as `global-skill` with
  `root: claude`, its path and a 64-char sha256, in `--json` and in the text row.
- [ ] AC-IX-03 - a planted installed AND enabled engram plugin entry (with the `.mcp.json` the
  plugin ships) is reported present, with no add commands printed; the same entry DISABLED is
  reported missing; a version-1 registry entry (one record object) is read; an enabled entry whose
  installPath is gone is missing; an `engram` binary alone on PATH is missing, with "binary found,
  not wired into Claude" and the three commands; a user-level `mcpServers.engram` in
  `.claude.json` is present (mcp yes, plugin no); MCP names that only CONTAIN `engram` are missing.
- [ ] AC-IX-04 - `install --dry-run` writes nothing (the target directory stays empty) and lists
  the QA tools and the engram checks it would make, resolving none of them.
- [ ] AC-IX-05 - an injected detection failure (a kit copy whose engine raises on import) prints
  "could not check extras: <reason>", and the install still exits 0 with every file in place;
  `doctor` prints the same line and keeps its exit code.
- [ ] AC-IX-06 - THE HARD BOUNDARY: no process-running call in the installer source carries a
  `claude plugin`/`engram` string or the command table, the installer's argparse registers no
  `--with` option and there is no call to `input` (static AST checks), the three commands appear
  in the source exactly once each, and with `claude`/`engram` stand-ins on PATH neither `install`
  nor `doctor` ever invokes them (and the bare stand-in binary reads missing, not wired).
- [ ] AC-IX-07 - exit codes are unchanged: an unhealthy `doctor` still exits 1 (text and `--json`,
  with the advisory extras section present), a healthy one 0, and a refused install still exits 1
  and reports no extras; `install --json` and `doctor --json` report identical extras (one path).
- [ ] AC-IX-08 - the report describes the TARGET machine: a project skill and project settings in
  the current directory do not leak in, an `engram.cmd` / `engram` lying in the current directory
  with PATH lacking it reads `binary on PATH: no`, an `engram` MCP server under another project's
  `projects[<path>]` entry of `.claude.json` does not count, a `CLAUDE_CONFIG_DIR` inherited from
  the shell is set aside for an explicit `--home`, and it is honoured when the target is this
  machine (no `--home`).
- [ ] AC-IX-09 - RED PROBE: a kit copy whose detection reports every QA tool and engram present
  turns the AC-IX-01 contract red on the same empty home - proof the contract is load-bearing.
- [ ] AC-IX-10 - SHIPPED PROBE: the v2.6.0 installer out of git prints no extras report and carries
  no `extras` key; without git this reports UNMEASURED, never a silent pass.
- [ ] AC-IX-11 - the `doctor` text names the reason a target is WARN (2.15.1): an install whose marker
  carries another version reads `WARN claude -- installed 2.0.0 < kit X.Y.Z`, the exit code stays 1.
- [ ] AC-IX-12 - a current install with a piece missing names it, in a fixed order and identically
  across runs: `WARN claude -- missing: skill uscha-status, hook_file`.
- [ ] AC-IX-13 - a target with no readable install marker and no kit skill on disk reads `WARN <target> -- not installed` (claude, codex
  and an Agent-Skills target alike), never a list of every failing check.
- [ ] AC-IX-14 - nothing else moved: a healthy target keeps the bare `OK claude` line and exit 0, and
  the `--json` target object carries exactly the keys it carried before (no `reason` field).
- [ ] AC-IX-15 - a marker that exists but is unreadable or mismatched (corrupt JSON, no `version`
  key, a marker naming another target) reads `WARN claude -- install marker unreadable or mismatched`,
  never `not installed`; that phrase is reserved for a target with no readable marker and no kit skill
  on disk.

## The parallel smoke suite is equivalent to the serial one (ADR-053) - closes on green `AC-PJ-nn` smoke assertions

The gap: the smoke suite is the instrument every release is measured with, and it ran ~18 minutes
serial on a 16-core machine, several times per release. Since 2.8.0 `USCHA_JOBS=N` (N>1) runs its
self-contained blocks as background units through `uscha-kit/tests/_jobs.sh`: the three
diamond-bench cache passes overlap the serial prefix, T128-T162 and T163-T171 run as units, each
buffered and replayed in the original order at a barrier, and the counters are summed from one
result file per unit. The criterion is EQUIVALENCE, not speed: `USCHA_JOBS=1` is the serial suite
and a parallel run counts, prints and records what the serial run does (since 2.9.0 unset is the
parallel default: ADR-054, `AC-PD-nn`, so the serial cases below say `USCHA_JOBS=1` out loud). The
full-suite serial-vs-parallel diff is release evidence; these criteria pin the library and the
wiring.

- [ ] AC-PJ-01 - `USCHA_JOBS` `1`, `0`, a non-number, and `8` under `USCHA_COVERAGE=1` all
  resolve to one job, create no scratch directory, run the units in launch order with a unit's
  stderr reaching stderr directly, and print byte-identical stdout and stderr. (The ritual and
  workflow claims this criterion carried in 2.8.x moved to AC-PD-04 and AC-PD-05.)
- [ ] AC-PJ-02 - the same units at `USCHA_JOBS=3` finish in a different order than they launch and
  still produce the identical log, identical PASS/FAIL tallies and the identical merged sidecar
  (two units merging into one file through `_harness.sidecar`) as the serial run; a request above
  the core count is capped at the cores. One core reported reads UNMEASURED.
- [ ] AC-PJ-03 - a static scan of the suite's and the library's shell-level lines (heredoc bodies
  and comments excluded) finds no bash-4-only construct (`wait -n`, associative arrays, namerefs,
  `mapfile`, `readarray`, `coproc`, case-modifying expansions, `&>>`, `|&`), and the scanner flags
  each construct in a synthetic sample.
- [ ] AC-PJ-04 - two concurrent calls of the suite's coverage-mode `pyin` spool to different paths,
  each runs its own program and nothing is left behind; six processes merging fifteen disjoint
  keys each into one sidecar land all ninety, and the merge lock is not left behind.
- [ ] AC-PJ-05 - RED PROBE: a copy of `_jobs.sh` whose barrier deletes one unit's result file turns
  the serial-vs-parallel comparator red: that unit is counted as one FAIL naming it and the tallies
  diverge (3 ok / 2 fail against 5 ok / 1 fail).
- [ ] AC-PJ-06 - SHIPPED PROBE: the v2.7.0 suite out of git handles no `USCHA_JOBS`, ships no
  `tests/_jobs.sh`, and its coverage-mode `pyin`, run under the AC-PJ-04 harness, sends both
  concurrent calls to the same fixed `pyin.py`; without git this reports UNMEASURED, never a silent
  pass.
- [ ] AC-PJ-07 - the suite sources `_jobs.sh` and calls `pj_init` once, every `pj_unit` names a
  function defined before it, and no unit is still running at the first bench-cache consumer, the
  serial tail, the teardown or the acceptance emitter; the same walk over a copy with the barrier
  before the teardown removed goes red, and `_harness.sidecar` merges under its lock. The suite's
  exit code reflects every counted failure: after the final `RESULT` and before the `exit`, a
  non-zero `FAIL` raises a zero status; the same walk with that line removed goes red.
- [ ] AC-PJ-08 - a parallel unit killed with SIGKILL from outside, before it writes its `.done`
  marker, does not stall the throttle: the next `pj_unit` and `pj_collect` return within a bound
  and that unit is counted as one FAIL naming it (2 ok / 1 fail beside two passing units); a copy
  of `_jobs.sh` whose liveness check always answers alive never returns (killed by the bound) and
  turns it red. One core reported reads UNMEASURED.
- [ ] AC-PJ-09 - a SIGTERM sent to a parallel mini-suite while its units run exits 143, leaves no
  scratch directory and no unit still running, and still runs the suite's EXIT trap; `pj_init`
  installs the INT and TERM traps (read from a direct run, since a shell started in the background
  ignores INT) and `pj_finish` removes them; a serial mini-suite installs no trap at all; a copy
  of `_jobs.sh` without the two trap lines leaves the scratch directory and live units behind and
  turns it red. One core reported reads UNMEASURED.

## The parallel smoke suite is the default (ADR-054) - closes on green `AC-PD-nn` smoke assertions

The gap: ADR-053 made the parallel suite opt-in and left the ritual and CI serial until there was
evidence. With that evidence, 2.9.0 makes it the default: `USCHA_JOBS` unset or empty runs
`min(cores, 8)` jobs, `USCHA_JOBS=1` is the serial escape hatch, the ritual passes the environment
through, CI runs the default in every cell but one, and the suite says which mode it ran. The
criteria pin the resolve table, the default path, the escape hatch, the ritual, the workflow, the
mode line, a probe against v2.8.1 and the docs that describe all of it.

- [ ] AC-PD-01 - `pj_resolve_jobs`, driven over simulated core counts (1, 2, 4, 16; the machine
  answer is swapped by redefining `pj__cores` after sourcing, so the production path has no test
  branch), resolves unset and empty to `min(cores, 8)`, `1`, `0`, a non-number and `-2` to 1, `3`
  and `64` to `min(N, cores)`, and `USCHA_COVERAGE=1` to 1 whatever else is set; twelve literal
  spot values agree; a copy of `_jobs.sh` whose default is one job turns the same table red.
- [ ] AC-PD-02 - with `USCHA_JOBS` unset, and with it empty, the shipped library runs a mini-suite
  as 2 to 8 parallel jobs (never above the cores), its units finish in an order other than the
  launch order, and the merged log and the tallies equal the `USCHA_JOBS=1` run; a copy whose
  default is one job fails the parallel predicate. One core reported reads UNMEASURED.
- [ ] AC-PD-03 - `USCHA_JOBS` `1`, `0`, a non-number and `8` under `USCHA_COVERAGE=1` are each the
  serial path: one job, no scratch directory, launch order, stderr reaching stderr directly, no
  INT or TERM trap installed, output equal to `USCHA_JOBS=1`; the same predicate is red on the
  default parallel run.
- [ ] AC-PD-04 - `tools/release.py`, parsed as Python, names `USCHA_JOBS` in no keyword and no
  string, and runs the suite with `env=dict(os.environ, ...)`; a copy with `USCHA_JOBS="1"` added
  to that environment is caught by the same walk. Without the script (an extracted kit) this reads
  UNMEASURED.
- [ ] AC-PD-05 - the full grid of `.github/workflows/smoke.yml` (parsed from its embedded JSON)
  has four cells (six until 2.25.0; no macOS cell since 2.25.1, ADR-071) and exactly one carries a `jobs` field, ubuntu-22.04/py3.8 with `"1"` (pinned in 2.10.1: `ubuntu-latest` became 26.04, which has no Python 3.8 build); the
  reduced grid keeps two cells (`ubuntu`/3.13 and `windows`/3.8) with only `os` and `python`, and neither grid carries a macOS cell; the suite step takes the value from
  `matrix.jobs` and exports `USCHA_JOBS` only when it is non-empty; no other workflow sets
  `USCHA_JOBS`; copies with the pin removed and with a second cell pinned both go red. Without the
  workflow this reads UNMEASURED.
- [ ] AC-PD-06 - the suite prints `suite mode: ` followed by `pj_mode` exactly once, to stderr,
  between `pj_init` and the first test header; the library prints it in neither mode of a
  mini-suite; `pj_mode` reads `parallel, N jobs`, `serial (1 core reported)`,
  `serial (USCHA_JOBS=1)`, `serial (USCHA_JOBS=abc is not a number)` or
  `serial (USCHA_COVERAGE=1)` as the case may be.
- [ ] AC-PD-07 - SHIPPED PROBE: the v2.8.1 library out of git resolves an unset `USCHA_JOBS` to one
  job and fails the AC-PD-01 table, v2.8.1 `tools/release.py` still names `USCHA_JOBS`, its
  workflow has no serial cell, and the mini-suite under `USCHA_JOBS=1` on the shipped library is
  byte-identical (stdout, stderr, order, scratch) to the v2.8.1 serial run; without git this reads
  UNMEASURED, never a silent pass.
- [ ] AC-PD-08 - `CLAUDE.md`, `uscha-kit/README.md` and the `_jobs.sh` header carry none of the
  stale 2.8.x claims (the ritual or CI staying serial, the ritual pinning `USCHA_JOBS=1`, the
  parallel path as an opt-in or a convenience) and the first two name `USCHA_JOBS=1` and
  ADR-054; those two, ADR-054 and CHANGELOG-2.9.0 do not claim that stdout is byte-identical
  between modes; the scanner flags a synthetic stale sample and passes a true one.
- [ ] AC-PD-09 - no sidecar file is written by two blocks unless every writer passes `merge=True`:
  a static scan of every `sidecar(` call in the suite, grouped by file name, finds none that shares
  a file with a plain overwrite (the first parallel CI run lost nine `.top-cases.json` criteria
  because T137 overwrote what T138 merged: 374 of 383, cell green), sees at least four writers of
  `.top-cases.json`, and goes red on a copy with one shared writer reverted to a plain overwrite;
  on the shipped harness a plain write after a merge drops the merged keys and two merges keep both.
- [ ] AC-PD-10 - `tools/release.py` exposes `suite_notes`, which step 4 prints: a complete run
  yields only the suite's `suite mode:` line, an `ACCEPTANCE` that is not n/n or carries
  `UNMEASURED` (or the legacy `SIN MEDIR`) adds a WARNING naming the criteria, a suite that states no mode is flagged, and
  the function never refuses (UNMEASURED is legitimate at X); a copy whose `suite_notes` returns
  nothing goes red. Without the script (an extracted kit) this reads UNMEASURED.

## Test evidence is WITNESSED (ADR-055, 2.10.0) - closes on green `AC-GI-nn` smoke assertions

The gap: the v2.9.0 audit wrote two JUnit/coverage files by hand over a module that raises on
every call and reached `pr-ready`, 100% acceptance and SEALED (A-F1); an unverified newest QA step
was replaced by an older verified one (B-F1) or counted in the window (B-F2); and `phase` read the
freshness stored at snapshot time while `readiness` re-derived it (A-F3). 2.10.0 makes the engine
the witness: `test-run` runs the command the project DECLARED, records the run and ingests only
what that run wrote, and every gate honors only a report born of a recorded run that is still
current. Every criterion below is measured by T173 over real temp git repos the engine drives
under an isolated HOME. The rest of ADR-056/057/058 (the gated-finding debt, the every-repo seal,
the human-act flags and the PR hook) is proposed for 2.11.0 and has no criterion here.

- [ ] AC-GI-01 - the A-F1 reproduction (hand-written JUnit + coverage, no test file, three bare
  log-steps, committed): `phase --require pr-ready` exits 1 naming "not born from a recorded
  test-run" and `test-run --repo backend-api`.
- [ ] AC-GI-02 - on the same tree, readiness acceptance reads UNMEASURED (0 of 2 measured, never
  0% or 100%) and lists the JUnit file as unattested.
- [ ] AC-GI-03 - on the same tree, `check-terminado` exits 1 with "evidence not born from a
  recorded run: reports/junit.xml".
- [ ] AC-GI-04 - the advisory contradiction (tests executed, `test_loc == 0`) is printed by
  `snapshot`, listed by `phase` and carried in readiness facts; it does not change an exit code.
- [ ] AC-GI-05 - a real run: `test-run` exits 0 and records TR-1 (command, `command_origin:
  live-config`, `shell: argv`, exit 0, PASSED, a junit and a coverage report with sha256); the
  snapshot stamps every report `run: TR-1` and `provenance: attested`; three clean steps reach
  `pr-ready`; acceptance closes AC-1 and AC-2 as measured.
- [ ] AC-GI-06 - committing exactly the tree the run measured is not a change: a later plain
  `snapshot` stays attested, `pr-ready` holds, and the seal is SEALED.
- [ ] AC-GI-07 - read-time freshness: an uncommitted source edit after the run makes `phase` exit
  1 with "stale: source changed since run TR-1" naming the file, WITHOUT a new snapshot, and
  readiness agrees; reverting the edit restores `pr-ready`; an older run's report copied back
  (fresh mtime, TR-1's bytes) after a source change and a newer run reads stale again.
- [ ] AC-GI-08 - a report overwritten by hand after the run: `phase` exits 1 with "evidence
  changed since snapshot", acceptance closes nothing, and the seal exits 1 "altered after ingest".
- [ ] AC-GI-09 - a command that exits non-zero while its reports read green: `test-run` exits 1
  (FAILED) and `phase` exits 1 with "the reports do not explain the failure".
- [ ] AC-GI-10 - nothing is guessed: a command that writes nothing records NO_REPORT and exits 2
  (every report listed as `unchanged`); with no declared command `test-run` exits 2 "no test command
  declared for backend-api", records no run and runs nothing. (Amended by ADR-066, 2.19.0: a command
  that rewrites byte-identical XML in place is no longer here -- the rewrite moves `mtime_ns`, so the
  file is born and the run reads PASSED, exit 0, AC-BR-05; the no-op protection is AC-BR-03.)
- [ ] AC-GI-11 - `test-run` has no `--run` (argparse refuses it); the LIVE config's command is the
  one run and recorded (`command_origin: live-config`), operability reads the same derivation,
  and with the live file gone the frozen copy is used (`frozen`).
- [ ] AC-GI-12 - the shell is recorded: a string command goes through the platform shell (`sh`,
  or `cmd` on Windows) and a list runs as argv with no shell.
- [ ] AC-GI-13 - a coverage report no run wrote is UNMEASURED: readiness sets
  `coverage_unmeasured` with a `coverage_unattested` reason and `check-coverage` exits 2.
- [ ] AC-GI-14 - a ledger the v2.9.0 engine wrote loads; its evidence is refused (`phase` exit 1
  and `check-terminado` exit 2, both saying it predates 2.10.0) until one `test-run`, after which
  `pr-ready` holds. Without the v2.9.0 tag in git this reads UNMEASURED.
- [ ] AC-GI-15 - the ritual and `uscha top` go through `test-run`: the root config declares
  `repos[0].test_command = "bash uscha-kit/tests/smoke-engine.sh"`, `tools/release.py` step 4
  calls `test-run` (no shell, no `--suite-cmd`) and step 5 takes no snapshot, and `uscha_top.py`
  builds a `test-run` call and no `snapshot` call. From an extracted kit this reads UNMEASURED.
- [ ] AC-GI-16 - the SHIPPED PROBE: the v2.9.0 engine, driven through the same commands over the
  A-F1 tree, reaches `pr-ready` (exit 0) and the current engine refuses (exit 1). Without the tag
  in git this reads UNMEASURED.
- [ ] AC-GI-17 - a repo declared `test_site: "ci"` with no recorded run reads red locally and
  names the CI job as its gate and a DRAFT PR as the local path (owner decision Q2).
- [ ] AC-GI-18 - a command swapped in the live config for ONE run and then reverted is not the
  declared command: its run's reports count on no surface (`phase` exit 1 "ran a different
  command than the one declared now", acceptance closes nothing, the seal exits 1).
- [ ] AC-GI-19 - a FAILED run (exit 1, green reports) and a TIMEOUT run (`--timeout`, recorded as
  TIMEOUT) count on no surface: acceptance closes nothing and the seal exits 1 naming that the
  reports do not explain the failure - the same verdict `phase` reads.
- [ ] AC-GI-20 - a report the run wrote, deleted after it (the red one of two), takes its siblings
  with it: `phase` exits 1 "evidence missing or changed" and the seal exits 1; and a run recorded
  with no tree (git but no commit yet) does not seal once git can answer.
- [ ] AC-GI-21 - ordered mode: a newest UNVERIFIED step of a listed tool (its tool MISSING at log
  time, carrying gated findings) is not replaced by an older verified step: `converged` fails and
  `phase` names "latest judgment-day step ... no fallback to an older verified step" (B-F1).
- [ ] AC-GI-22 - window mode: three steps of a nonexistent tool each print "does not count toward
  convergence" and the loop does not converge (`unverified step(s) in the window`, B-F2); three
  verified clean steps still converge exactly as before.
- [ ] AC-GI-31 - two repos: an edit in `mobile-app` after its run makes `phase --repo mobile-app`
  exit 1 naming `mobile-app/mod.py` while `backend-api` stays `pr-ready`, and readiness agrees per
  repo (A-F3).
- [ ] AC-GI-47 - the `uscha-devloop` SKILL.md carries the PR-request
  protocol (gate every repo first; when red, show the missing facts and ask ONE question: QA loop
  first or a DRAFT PR; never a ready-for-review PR while red; pushing a branch is not opening a
  PR), the proactive report of a QA step that could not run, `test-run --repo` as the only way
  evidence is produced, and "STOP and ask the human" for closing an escalation.

## Nothing vanishes (ADR-056 R2', ADR-057, 2.11.0) - closes on green `AC-GI-nn` smoke assertions

The gap: a TLA+ model check (`docs/gate-integrity/models/`) broke the first design of the
gated-finding debt with an honest agent -- flag v0, fix, log, review v1 clean, revert to v0,
re-test: `pr-ready` on the code a tool had flagged -- because a QA step carried the tree it was
LOGGED at and nothing anchored convergence to the tree on disk. 2.11.0 witnesses each review when
it starts and reads the debt off reviewed trees; the seal, which covered `repos[0]` only (the
v2.9.0 audit's A-F9), now covers every configured repo. Measured by T174 over real temp git repos
the engine drives under an isolated HOME.

- [ ] AC-GI-30 - the audit's A-F9: a crash committed into the SECOND repo after its evidence makes
  `check-terminado` exit 1 with `mobile-app: UNSEALED` and the stale-seal reason prefixed
  `[mobile-app]`, while `backend-api: SEALED` stays on its own line.
- [ ] AC-GI-32 - two sealed repos: exit 0, one SEALED line per repo, and `top --json`
  `terminado.sealed` carries `ok: true` and a `repos[]` of two.
- [ ] AC-GI-33 - a second repo that was never snapshotted reads UNMEASURED (exit 2), named:
  `[mobile-app] no snapshot recorded yet` (it used to read SEALED).
- [ ] AC-GI-34 - one configured repo keeps the 2.10 payload shape exactly: the keys `ok`,
  `reasons`, `commit`, `repo`, `note`, no `repos`, no `[name]` prefix.
- [ ] AC-GI-35 - nested paths (a repo at `.`, another under it): sealed while untouched; an inner
  source change breaks both seals, each named on its own line.
- [ ] AC-GI-36 - a docs-only commit after the evidence keeps every repo sealed, each with ADR-039's
  note.
- [ ] AC-GI-50 - TLC path M1 (flag v0, fix, log, review v1 clean, revert to v0, re-test): `phase`
  exits 1, "saw a different source than the tree now" naming the file. The SHIPPED PROBE: the
  v2.10.1 engine, driven the same way, reaches `pr-ready`. Without the tag in git this reads
  UNMEASURED.
- [ ] AC-GI-51 - TLC path M2 (the review saw v1, the agent reverts BEFORE logging): the step
  carries the reviewed tree from its `review-start`, and Anchor refuses the clean verdict on v0.
- [ ] AC-GI-52 - TLC path Lies (after the debt closed on v1, a clean verdict on the flagged content
  v0): Memory -- "the record contradicts itself", NOT converged.
- [ ] AC-GI-53 - the audit's A-F2 (the same tool and iteration re-logged clean with no review): the
  re-log is recorded unwitnessed and `phase` names it; nothing converges.
- [ ] AC-GI-54 - a real fix (review flags v0, fix, re-test, log, review the fixed tree clean, log)
  reaches `pr-ready`: the rules are not vacuous.
- [ ] AC-GI-55 - a deferral (`ISSUES-DEFERRED.md` changed between the two reviews) closes the debt,
  `pr-ready` holds, and `readiness` prints "1 gated finding(s) deferred, not fixed".
- [ ] AC-GI-56 - a docs-only commit after convergence keeps it converged, a doc inside the repo included (Anchor compares
  source-relevant content only).
- [ ] AC-GI-57 - a ledger whose steps the v2.10.1 engine wrote (no review) loads and converges as
  before, and `readiness` names the steps that predate witnessed reviews. Without the tag in git
  this reads UNMEASURED.
- [ ] AC-GI-58 - `log-step --review` naming an unknown review, another tool's review or an
  already-logged review is recorded unwitnessed with the reason, and never counts.
- [ ] AC-GI-59 - window mode (no `qa_tools_order`): a tool's gated debt does not leave with the
  window -- `cr` flags v0, `jd` reviews v0 clean three times, `phase` exits 1 naming
  "cr: 3 gated finding(s)".
- [ ] AC-GI-60 - a GATED step logged without `--review` opens a debt on the state it was logged at;
  `log-step` says the step is UNWITNESSED and a later clean review of the same source does not
  close it.
- [ ] AC-GI-61 - deleting `ISSUES-DEFERRED.md` after a deferral closed a debt un-converges the loop:
  "ISSUES-DEFERRED.md changed since the last review".
- [ ] AC-GI-62 - what a review saw is wider than ADR-039's source filter: an honest fix of a flagged
  tracked template converges, and an unreviewed `.py` under a `reports/` package is named.
- [ ] AC-GI-63 - with two repos, the summary line names the repo that decided the aggregate.
- [ ] AC-GI-64 - TLC (model as shipped): removing `ISSUES-DEFERRED.md` is not deferring -- a gated
  step logged while a deferral was on disk stays open after a clean review of the same source with
  the file gone.
- [ ] AC-GI-65 - TLC (model as shipped): a stale review of v1 closes the v0 debt, the deferral is
  removed, and a clean verdict on v0 still contradicts the record (Memory).

## Human acts and the PR gate (ADR-058, 2.12.0) - closes on green `AC-GI-nn` smoke assertions

The gap: the v2.9.0 audit's A-F6 -- `escalate` then `resolve-escalation` with no actor lifted the
human gate, run from the agent's own shell -- and a field finding: an agent opened a
ready-for-review PR while the ledger read `qa`. 2.12.0 makes the four escalation-lifting commands
a declared, recorded human act that refuses inside a known agent shell, and puts a PreToolUse hook
between the agent and a ready-for-review PR. Measured by T175 through the real engine, the real
hook script (JSON payload probes, nothing executed) and the real installer, under an isolated HOME.

- [ ] AC-GI-40 - the A-F6 reproduction: `resolve-escalation` without `--human` exits 2, writes
  nothing, and `phase --require pr-ready` stays red; with `--human Ana --note ...` it records
  `resolved_by`, `resolution_note` and `human_declared: true`, and the gate opens.
- [ ] AC-GI-41 - `resolve-escalation` and the `--resolve` of `production-finding`, `spec-doubt`
  and `spec-change-request` each refuse under `CLAUDECODE=1` (exit 2, ledger bytes unchanged,
  the marker named), and each succeeds from a shell without it; an EMPTY `CLAUDECODE=` and a
  zero-width `--human` are refused too.
- [ ] AC-GI-42 - a resolution recorded before 2.12.0 (no actor) loads and `readiness` names it
  "actor not recorded"; `curate` records `human_source: flag` with `--human` and `os-user`
  without.
- [ ] AC-GI-43 - while red, the hook blocks `gh pr create` without `--draft`, `gh pr ready` (also
  inside a chained command), a forge MCP create without `draft: true` or with `draft: false`, and
  an MCP update that sets `draft: false` -- exit 2, naming `pr-ready` -- and the fresh review's
  shapes: `gh pr new`, `gh --repo o/r pr create`, `--draft=0`, `--body --draft`, `gh pr ready #
  --undo`, a second line, an env prefix, `cd <project> &&`, the PowerShell tool, a string-valued
  MCP `draft` and an MCP "mark ready".
- [ ] AC-GI-44 - `--draft`, `-d` and MCP `draft: true` pass while red; an MCP update that leaves
  `draft` alone, a push and a non-forge tool pass; every PR shape passes when the repo is
  `pr-ready`; a draft whose body holds `|`, `;`, newlines or a heredoc, a commit message or grep
  that mentions the command, `gh pr ready --undo`, and MCP `create_pull_request_review` /
  `update_pull_request_branch` pass while red.
- [ ] AC-GI-45 - no `QA-LEDGER.json` up the cwd -> allow; a ledger with the engine missing ->
  block naming the path; an unparseable payload -> block; the ledger in a control folder BESIDE
  the repo (`"path": "../api"`) is found; with two repos, a cwd in the green one passes, a cwd in
  the red one blocks naming it, and the project root reads every repo; a ledger that configures no repo is
  not green (`pr-gate` exit 1, `ok: false`, a `reason` naming `init --add-repo`, the ledger untouched, a ready PR blocked with that reason and a draft allowed), while no ledger at all stays allow.
- [ ] AC-GI-46 - `pr-opened-not-ready` without `--requested-by`/`--note` exits 2; with them it records one event (`origin: agent`, phase, missing facts),
  `readiness` and (since 2.14.0) `summary` print it as an EXCEPTION, and `phase` prints the same before and after.
- [ ] AC-GI-48 - `install --target claude` copies and registers both hooks beside a foreign one,
  `doctor` reports `"pr_guard": "enforced"`, and `uninstall` removes both files and entries and
  keeps the foreign hook.
- [ ] AC-GI-49 - the fresh review's fifth way out: `init` over a ledger that holds an open
  escalation exits 2 and leaves it untouched (the gate stays red); after the human resolves it,
  `init` runs.

## Model-checked designs (ADR-059, 2.13.0) - closes on green `AC-MC-nn` smoke assertions

The gap: in 2.11.0 a TLA+ model found three holes neither the code nor a fresh reviewer had seen --
and in 2.12.0 the next feature with state was not modelled, and nothing showed the absence. ADR-059
makes the decision to model a written, checked field on every ADR from 059 on, and the models a
CI-checked artifact with declared verdicts. Repo-level: `tools/model-check.py` is not shipped, so
from an extracted kit every case reads UNMEASURED. Measured by T176 over temp fixture repos and a
stub TLC; the real TLC run is the CI `models` job.

- [ ] AC-MC-01 - an ADR numbered >= 059 without `model:` makes `model-check.py check` exit 1 naming
  it, whatever its spelling (`ADR-061.md`, `ADR-1000-x.md`, `adr-0600-x.md`); a file in `docs/adr/`
  not named `ADR-NNN-<slug>.md` is refused; an ADR numbered below 059 is not read.
- [ ] AC-MC-02 - `model: not-needed -- <reason> (origin: agent)` passes the check and `readiness`
  counts it as an unconfirmed agent-origin item until `confirmed: YYYY-MM-DD` is appended; a
  `not-needed` with no reason, `not-neededforsure` and a duplicate `model:` are refused; a quoted
  value is read.
- [ ] AC-MC-03 - `model: required` whose manifest does not exist or sits outside
  `docs/<feature>/models/`, a manifest with no `ci` config, no `ci` vacuity config, no `ci`
  no-error config on a safety invariant other than `TypeOK`, or a counterexample config that
  replays no AC id are each refused, named; a complete one passes.
- [ ] AC-MC-04 - an AC id a config replays must be a checkbox criterion in `ACCEPTANCE.md` and a
  `res["<id>"]` the smoke suite sets; prose or a comment mentioning it is refused.
- [ ] AC-MC-05 - `run` passes when every verdict matches `expect`, is red with the trace's first
  lines when one does not, is red for a config over the measured limit, for a "no error" with a
  non-zero exit, and for a vacuity broken in the initial state; the repo's own manifests pass
  `check`.
- [ ] AC-MC-06 - a jar whose sha256 is not the pin is refused, and Java never runs.
- [ ] AC-MC-07 - a deep run recorded against an older `.tla` or `.cfg` prints an advisory and the
  exit code stays 0; recorded against the current ones, it is quiet.
- [ ] AC-MC-08 - the smoke workflow carries a `models` job that verifies the pinned jar and runs
  `model-check.py run --tier ci` with no `if:`, no `continue-on-error` and no `|| true`;
  `publish.yml` refuses on the smoke run's conclusion, and its fallback path (no smoke run for the
  tag) runs the same pinned model-check -- a red model publishes nothing on either path.

## Deferral by finding id (ADR-060, 2.14.0) - closes on green `AC-DI-nn` smoke assertions

The gap: since 2.11.0 a gated finding's debt closed "by deferral" on ANY change to a present
`ISSUES-DEFERRED.md` -- removing one entry, adding a comma, deferring another tool's finding -- and
the agent did it alone. A TLA+ model written before the code (`docs/deferral-by-id/models/`) broke
that rule and a rule without a human confirmation in one second each. 2.14.0 ties each deferral to
its finding's id and its closing power to a human's recorded confirmation. Measured by T177 over
temp git repos the real engine drives under an isolated HOME.

- [ ] AC-DI-01 - a gated step logged without `--gated-ids` is recorded, its debt closes by no
  deferral, and `phase` and `readiness` name it ("without --gated-ids").
- [ ] AC-DI-02 - `--gated-ids` with a duplicate, or with a count other than `--gated-reported`, exits
  2 with the ledger unchanged; a valid list is recorded sorted on the step.
- [ ] AC-DI-03 - an unconfirmed `- defers: <tool>/<id> -- <why>` line closes nothing: `phase` names
  the id and `readiness` says "awaiting human confirmation".
- [ ] AC-DI-04 - a `confirmed:` typed in the markdown closes nothing; `confirm-deferral` exits 2
  under `CLAUDECODE=1`; run by a human it records the confirmation, and the next clean review closes
  the debt.
- [ ] AC-DI-05 - with two of three ids confirmed and present, the debt stays open naming the third.
- [ ] AC-DI-06 - removing a confirmed `defers:` line after the debt closed, then reviewing again,
  re-opens the debt naming the id (the 2.11.0 hole).
- [ ] AC-DI-07 - any other change to the file (another tool's deferral, a comma) closes nothing --
  where 2.13.0 closed it.
- [ ] AC-DI-08 - a ledger the v2.13.0 engine wrote (a gated step without ids, closed by the
  whole-file rule) loads and stays converged, and `readiness` names the untyped deferral. Without
  the tag in git this reads UNMEASURED.
- [ ] AC-DI-09 - `confirm-deferral` for an id no gated step reported exits 2, ledger unchanged.
- [ ] AC-DI-10 - ADR-060's manifest passes `model-check.py check`, and its teeth configs (the
  whole-file rule; no human confirmation; an unscoped confirmation) replay AC-DI-07, AC-DI-04 and
  AC-DI-11.
- [ ] AC-DI-11 - a confirmation confirms the gated steps logged BEFORE it: after an edit, a new gated
  step that reuses the id `cr/F-1` stays open despite the old confirmation, and the human can
  confirm the new finding.
- [ ] AC-DI-12 - a confirmation row typed into the ledger without a declared human counts for
  nothing, and removing `gated_ids` from a 2.14 step does not bring the whole-file rule back.
- [ ] AC-DI-13 - a `defers:` line inside an HTML comment or a code fence defers nothing.

## Model check in the kit (ADR-061, 2.15.0) - closes on green `AC-MK-nn` smoke assertions

The gap: ADR-059 made the decision to model a checked field in THIS repo only, and deferred the kit
until a second real case existed; DeferralById (2.14.0) was that case. 2.15.0 moves the logic into
the engine (`qa_ledger.py model-check`) and makes it a project's choice: from a declared ADR on,
advisory unless the project declares a gate. Measured by T178 over temp projects under an isolated
HOME, with a stub TLC so no case needs Java.

- [ ] AC-MK-01 - a project that never declares `model_check` reads exactly as with the v2.14.1 engine
  (`readiness` and `phase` byte-identical), even with an ADR without the field and a red model on
  disk. Without the tag in git this reads UNMEASURED.
- [ ] AC-MK-02 - with `from_adr` declared, `readiness` names an ADR at or after it without `model:`,
  does not read one before it, and `phase` is unchanged (advisory).
- [ ] AC-MK-03 - `tools/model-check.py check` and `qa_ledger.py model-check` with the repo's boundary
  and suite give the same output and exit code, and the wrapper keeps the 2.13.0 rule: an id the suite
  only quotes in prose (not emitted as `res["ID"]`) is refused. Outside the repo this reads UNMEASURED.
- [ ] AC-MK-04 - `model-check --run` with a jar that is not the pin exits 1 and runs nothing; with a
  pinned jar and no Java it exits 2 naming UNMEASURED, and nothing is recorded.
- [ ] AC-MK-05 - a run (a stub TLC declared as `model_check.tlc_cmd`) is recorded in `model_runs` with each config's verdict and the
  sha256 of its module and `.cfg`; editing the `.cfg` afterwards makes `readiness` name it stale.
- [ ] AC-MK-06 - a red recorded run is named by `readiness`; `phase --require pr-ready` stays green in
  the default (advisory) mode and is refused naming the config with `model_check.mode: gate`.
- [ ] AC-MK-07 - `uscha init` writes `model_check.from_adr`: `ADR-001` on a repo with no ADRs,
  `ADR-008` on one whose last ADR is ADR-007; `doctor` proposes the next free number to a project
  that has ADRs and no key.
- [ ] AC-MK-08 - the `uscha-adr-refine` SKILL.md and `templates/CLAUDE.md` carry the question
  and the rule (`model: required`, `not-needed`, `model_check.from_adr`).
- [ ] AC-MK-09 - a run through an ad-hoc `--tlc-cmd` (not the declared `model_check.tlc_cmd`, not java
  + the pinned jar) is not recorded: under a gate the model still reads "not run" and blocks; the
  declared runner's red run then blocks as red.
- [ ] AC-MK-10 - editing a config's entry in the manifest (its `expect`) after a recorded run makes
  that run stale, and a gate blocks naming it.
- [ ] AC-MK-11 - under a gate, an agent-written `model: not-needed (origin: agent)` without a valid
  `confirmed: YYYY-MM-DD` blocks `pr-ready` naming the ADR; once confirmed it does not.
- [ ] AC-MK-12 - a `model_check` block that cannot be read (`from_adr` not `ADR-NNN`) is named by
  `phase` and `doctor` and fails closed when its mode says gate, read case-blind (`"Gate"`); a live
  `"advisory"` does not downgrade a gate frozen in the ledger.
- [ ] AC-MK-13 - the kit's `ADR-stack-template.md` does not block a gated project; a symlinked ledger
  path reads the same verdict; a manifest that is `[]` never ends in a traceback (`readiness`,
  `phase`, `model-check`).
- [ ] AC-MK-14 - re-running `uscha init` after the first ADR keeps the declared `model_check` block, so
  the generated config is unchanged and no conflict is reported.

## Skill templates travel with the skill (2.15.0) - closes on green `AC-TP-nn` smoke assertions

The gap, found in a real project: the installed `uscha-rubric` skill said "create one from
`templates/RUBRIC.md`", but the installer copies each skill's folder and nothing else, and `init`
never copies a rubric -- so the template, and the grader prompt the skill grades with, existed
nowhere the agent could read. `uscha-adr-refine`, `uscha-discovery` and `uscha-devloop` had the same
kind of reference. Measured by T179 over a real `install --target claude` into an isolated HOME.

- [ ] AC-TP-01 - every `templates/...` path an installed `SKILL.md` names exists
  inside that skill's own folder.
- [ ] AC-TP-02 - each template a skill carries is byte-identical to the kit's canonical copy under
  `uscha-kit/templates/`, so the copies cannot drift.
- [ ] AC-TP-03 - `doctor`, for a declared rubric that is absent, names a template path that exists on
  that install.

## Review pace (ADR-062, 2.16.0) - closes on green `AC-RP-nn` smoke assertions

The gap: convergence needed the last full cycle of EVERY tool of the project's whole risk profile to
be clean with zero files changed, so a one-line fix restarted every tool over the whole change, a
docs change paid what the riskiest code paid, and the same finding was counted again every round.
ADR-062 sets a review tier per change from declared path globs, re-reviews on the diff after the
first pass, caps the rounds, and counts each finding once. A TLA+ model written before the code
(`docs/review-pace/models/`) broke decision 2 as first written in 7 states with an honest agent;
its counterexamples are replayed here as RED cases against the real engine. Measured by T180 over
temp git repos (branch `main`, a feature branch carrying the change) under an isolated HOME. The
ids start at 07: `AC-RP-01..06` are the risk presets (ADR-001 amended).

The review scope is ASSIGNED by the engine at `review-start`, never narrated: a tool's scope is the
whole change while it has no clean pass, then the files changed since its last clean pass (always
the whole change in `deep`). A finding's file still comes from the gated id (`<path>:<rule>`), a
narrated field.

- [ ] AC-RP-07 - the tier is the highest one any path the change touched reaches through the
  `review_tiers` globs: a docs-only change (`docs/**`, `**/*.md`, which matches a top-level file)
  is `quick`; adding a path no glob matches makes it `standard`; touching a `deep` glob makes it
  `deep`, and it STAYS `deep` after that file is reverted, once a `test-run` has seen it.
- [ ] AC-RP-08 - the agent may raise the tier (`review-tier --tier deep` under `CLAUDECODE=1`);
  lowering it there exits 2 naming the agent's shell with the ledger unchanged; a human lowers it
  (`--human`, `--note`); a project without `review_tiers` has no `review-tier`.
- [ ] AC-RP-09 - `quick` converges on one clean code-review pass plus the linters' latest run clean,
  although `qa_tools_order` lists three tools; a gated linter run still refuses `pr-ready`.
- [ ] AC-RP-10 - in `standard`, after a fix, a tool with an earlier clean pass is assigned only the
  fix's diff and MUST re-review it (SameTool: `pr-ready` names it until it does), while the tool
  that flagged and has no clean pass is assigned the whole change; in `deep` every re-review is
  assigned the whole change.
- [ ] AC-RP-11 - a fourth cycle without convergence is refused at `review-start`, naming `escalate`
  and `review_round_cap`, ledger unchanged; after `escalate` and a human `resolve-escalation` the
  loop may go on; `review_round_cap: 2` refuses the third; without `review_tiers` there is no cap.
- [ ] AC-RP-12 - under `review_tiers` a gated step of an agent tool, witnessed or not, without
  `--gated-ids`, or with an id that carries no file (`R1` instead of `a.py:R1`), exits 2 with the
  ledger unchanged; a path with directories is accepted (`sub/c.py:R2`); without `review_tiers`
  both are recorded as in 2.15.
- [ ] AC-RP-13 - an id already logged by the tool in an earlier round is logged as a REPEAT and is
  not new yield: `readiness --json` `review_yield` counts 2 rounds, 2 distinct gated ids, 1 repeat.
- [ ] AC-RP-14 - `log-step --rejected N` is recorded on the step and counted in `review_yield`;
  `readiness` prints the per-tool "review yield" line, and `pr-ready` is not affected by it.
- [ ] AC-RP-15 - `production-finding --should-have-caught <layer>` (`test`, `static`, `review`,
  `model`, `human`, `none`) is recorded; the flag is optional and an unknown layer exits 2;
  `readiness --json` counts the escapes per layer (`escapes_by_layer`).
- [ ] AC-RP-16 - without `review_tiers` the engine reads and writes exactly as v2.15.1: `readiness`
  (text and `--json`), `phase` and `converged` byte-identical, `review-start` records the 2.15 keys
  only, no round cap; the same path-less gated id is refused once `review_tiers` is declared. The
  identity half is green against 2.15.1 by construction (a guard); the red is the switch. Without
  the tag in git this reads UNMEASURED.
- [ ] AC-RP-17 - `uscha init` writes `review_tiers` with `default: standard`,
  `quick: ["docs/**", "**/*.md"]` and an empty `deep`, and a second `init` reports no conflict;
  `doctor` proposes the block (naming ADR-062) to a project that has none, and not to one that has it.
- [ ] AC-RP-18 - (`tooth-as-written`) a gated step located in `a.py`, then a clean review whose tree
  differs only in `b.py`: `pr-ready` is refused naming `a.py:R1` (CoverFix: `a.py` did not move).
- [ ] AC-RP-19 - (`tooth-as-written-honest`) after a clean pass, a gated diff review of `a.py`, then
  an edit of `b.py`: the next review is assigned `a.py` AND `b.py` (it cannot be "of `b` alone"),
  and its clean verdict is refused naming `a.py:R1`.
- [ ] AC-RP-20 - (`tooth-without-cover`) an unwitnessed gated step located in `a.py`, an edit of
  `b.py`, a whole-change review logged clean: refused naming `a.py:R1`.
- [ ] AC-RP-21 - (`tooth-without-locate`) the gated id must carry its file (a path-less id exits 2);
  with it, a stale whole review that saw `b.py` move and a diff review of `b.py` alone do not close
  `a.py`'s debt: refused naming `a.py:R1`.
- [ ] AC-RP-22 - (`tooth-without-rereview`) `a.py` reverted to the flagged content after its clean
  pass: the next review is assigned `a.py` (C2), and its clean verdict is refused naming `a.py:R1`.
- [ ] AC-RP-23 - (`tooth-any-tool-rereview`, `standard`) judgment-day's clean whole review does not
  clear a file changed after code-review's clean pass: `pr-ready` names code-review, its next review
  is assigned `a.py`, and a clean verdict there is refused naming `a.py:R1`.
- [ ] AC-RP-24 - (`tooth-without-whole-pass`) a tool's first review is assigned the whole change;
  after a raise to `standard`, `pr-ready` waits for judgment-day's own whole-change review.
- [ ] AC-RP-25 - (`tooth-without-highwater`) a `deep`-glob file touched, seen by a `test-run`, then
  reverted: the change stays `deep` and is refused naming the deep tool that never ran.
- [ ] AC-RP-26 - (policy, `EveryFileReviewed`) at `pr-ready` every tool of the tier reviewed every
  file: a file changed after code-review's clean pass is refused naming code-review and the file
  until code-review reviews it, and that review is assigned that file alone.
- [ ] AC-RP-27 - (policy, `LoweredNeverReady`) a change that reached `standard` converges only on the
  `standard` rule after the raising file is reverted, and the agent cannot lower it.
- [ ] AC-RP-28 - (vacuity, `ci-vacuity`) a legitimate fix reaches `pr-ready` in `quick` through
  diff-scoped reviews (assigned `a.py` alone) while `qa_tools_order` lists three tools.
- [ ] AC-RP-29 - (vacuity, `deep-two-tools-vacuity`) in `standard`, an unwitnessed gated step, a fix,
  and a whole-change clean review by each tool of the tier reach `pr-ready` without the third tool.
- [ ] AC-RP-30 - (fresh review) a gated step that names two ids closes them ONE BY ONE: `a.py:R1,b.py:R2`
  with only `a.py` fixed and a clean review over both is refused naming `code-review/b.py:R2` and not R1;
  fixing `b.py` too, reviewed on its diff alone, reaches `pr-ready`. The TLA+ model carries a single
  located finding, so it cannot see this: a limit of its bounds, said in its README and in the ADR.
- [ ] AC-RP-31 - (fresh review) prose is review content under `review_tiers`: an edited `docs/g.md` closes
  `docs/g.md:R1` on a clean re-review, an edit to it after a clean pass makes the pass stale (SameTool),
  and a confirmed deferral closes a docs finding.
- [ ] AC-RP-32 - (fresh review) the base fails closed: with no base branch resolving (origin/HEAD,
  origin/main, main, origin/master, master) and commits on the branch, `review-start` exits 2 naming the
  base with the ledger unchanged and `phase` / `converged` refuse; a branch with no history is not refused.
- [ ] AC-RP-33 - (fresh review) `review_tiers` is read LIVE from `uscha.config.json` (the ADR-051
  `qa_tools_external` precedent): adding the block mid-run switches the pace on and keeps the ledger;
  `doctor` proposes it without sending the project to a re-init and is quiet once it is declared.
- [ ] AC-RP-34 - (fresh review) globs, scope paths and id paths are relative to the repo's configured
  path, not the git root: under a monorepo layout `docs/**`, `core/**` and `core/x.py:R1` all match and
  the scope lists `core/x.py`, not `api/core/x.py`.
- [ ] AC-RP-35 - (fresh review) a confirmed deferral closes its id whatever the scope of the clean review:
  the flagged file put back to an earlier clean content leaves the next review an empty scope, and the
  human-accepted finding still closes.
- [ ] AC-RP-36 - (fresh review) the round cap counts review cycles across the tools of the tier and holds
  at `log-step` too: gated rounds alternating between two tools stop at `review_round_cap`
  (`review-start` and an unwitnessed `log-step` exit 2 naming `escalate`, ledger unchanged), while a
  round that finishes the latest cycle is allowed.
- [ ] AC-RP-37 - (fresh review) a configured `review_tiers.base` is the only base: on a repo whose trunk is
  `develop` (no main, master or origin) `review-start` computes the tier and scope against it instead of
  refusing.
- [ ] AC-RP-38 - (fresh review) a configured base that does not resolve fails closed with no fallback to an
  existing main: `review-start` exits 2 naming the ref and `review_tiers.base` with the ledger unchanged, and
  `phase` / `converged` refuse.
- [ ] AC-RP-39 - (fresh review) the configured base wins over an existing main: the scope is the change against
  the configured ref, not against main.
- [ ] AC-RP-40 - (fresh review) a `review_tiers.base` that is not a nonempty string (`""`, a number, blanks) is
  refused naming `review_tiers.base`, and, read live, the config file; `init` refuses it too.
- [ ] AC-RP-41 - (fresh review) without the key nothing moves: the same repo resolves against main from the
  fixed list, as in 2.16.0.
- [ ] AC-RP-42 - (fresh review) a `review_tiers.base` that starts with a dash (`--independent`, `--octopus`,
  `-x`) is refused naming `review_tiers.base` and the config file; the scope is never silently empty.
- [ ] AC-RP-43 - (fresh review) the ledger's frozen `review_tiers` is validated like the live block: a frozen
  base of `""`, a number or a dash-led string is refused naming `review_tiers.base` and the ledger (no fallback
  to the fixed list, no crash).

## Parallel slices (ADR-063, 2.17.0) - closes on green `AC-SL-nn` smoke assertions

The gap: a change cut into slices was built in series even when several never touch each other, and
when a human ran them in parallel by hand the kit did not know the slices ran together, did not check
they stayed disjoint, and did not require the merge of slice branches that never saw each other to be
measured. ADR-063 declares the slices in `SLICES.md`, has the engine say which can start now
(`slice-plan`, a read-only readout), refuses at the dangerous points (`slice-integrate`, `slice-drop`,
the `after` refusal at review), keeps one ledger per slice (`QA-LEDGER.<slice>.json`) and measures the
gate on the INTEGRATION: a test-run on it, and a clean slice review that carries only for files whose
content was reviewed. A TLA+ model written before the code (`docs/parallel-slices/models/`) broke the
first reading of decision 7 (a slice merged and then dropped ships its diff without ever passing
`slice-integrate`); its counterexamples are replayed here as RED cases against the real engine.
Measured by T181 over temp git repos (a monorepo with `backend-api` in a sub-folder, or two repos
`backend-api` and `mobile-app`; branch `main`, a change branch `feat`, a branch `slice/<id>` per slice)
under an isolated HOME. The CLI surface the cases define (`SLICES.md` syntax, `slice-plan --json`
fields, the refusal order) is documented at the top of the T181 block, and the engine implements
exactly that.

- [ ] AC-SL-01 - without `SLICES.md` and without a `slices` config every output is the previous kit's:
  `readiness` (text and `--json`), `phase` (text and `--json`) and `converged` byte-identical to v2.16.1,
  and `review-start` records the same keys. A guard, green by construction against the tag; without the
  tag in git this reads UNMEASURED.
- [ ] AC-SL-02 - `SLICES.md` refuses, exit 2 naming the slice (and the repo or the `after` id), a slice
  with no paths (absent or empty), a duplicate id, an unknown `after`, an `after` cycle, and a `repo` that
  the config does not declare, on `slice-plan` and on `slice-integrate` alike with the ledger unchanged; a
  valid file is read in full (paths, acceptance, `after`, repo, defaulting to the first repo).
- [ ] AC-SL-03 - `slice-plan` (text and `--json`) is a read-only readout of the slices that can start
  now: it writes no ledger and creates no branch, a pending `after` and an exhausted `max_parallel` keep a
  slice out (`blocked_by`), a running slice (its `slice/<id>` branch exists) takes a slot, and the default
  `max_parallel` is 5.
- [ ] AC-SL-04 - (`tooth-without-disjoint`) two slices with overlapping globs never appear together as
  startable, and a running slice keeps the one that overlaps it out, naming it in `blocked_by`.
- [ ] AC-SL-05 - (`tooth-without-after`) a slice whose `after` is not integrated is refused at its first
  review step, `review-start` and `log-step` on its ledger alike (exit 2 naming both slices, ledger
  unchanged); once the `after` is integrated and its merge is in the slice branch, the same step passes.
- [ ] AC-SL-06 - (`tooth-without-path-leak`) `slice-integrate` refuses, exit 2 naming the slice and the
  path, a slice whose own diff leaves its declared paths; a merge commit that rewrites a file outside the
  paths is not the slice's diff (D4) and does not refuse.
- [ ] AC-SL-07 - `slice-integrate` refuses, exit 2 naming the slice and the convergence, a slice whose
  ledger has not converged, with the main ledger unchanged; a converged slice merged beside it integrates.
- [ ] AC-SL-08 - `slice-integrate` refuses, exit 2 naming the slice and the ancestry, a slice whose tip is
  not an ancestor of the change branch, even when its converged ledger is present.
- [ ] AC-SL-09 - (`tooth-without-hash-carry`) under `review_tiers` a clean slice pass carries into the
  integration only for the files whose content is what was reviewed: a clean merge reaches `pr-ready` with no
  review of its own; a file the merge changed (a regenerated lockfile, a hand-edited file) is named by the
  gate, is the whole of the next review's scope, and blocks `pr-ready` until reviewed; without
  `review_tiers` nothing carries.
- [ ] AC-SL-10 - (`tooth-without-integration-suite`) `pr-ready` requires a test-run on the integration
  commit: slices integrated with green tests in their own ledgers and a clean review do not reach it until
  the main ledger runs the tests on the integrated tree.
- [ ] AC-SL-11 - (`tooth-without-whole-delivery`) `pr-ready` requires every declared slice integrated or
  dropped (the gate names each missing slice); `slice-drop --slice S --human NAME --note TEXT` is a human
  act (exit 2 naming `CLAUDECODE` under an agent shell, and without `--note`, ledger unchanged) and is
  recorded (`status`, `dropped_by`, `note` in `slice-plan --json`).
- [ ] AC-SL-12 - a slice with `repo:` lives and integrates in its repo (the same glob in two repos is
  disjoint), the gate waits for the slices of every repo, and a slice whose repo is not a git repository is
  refused naming the repo, on `slice-plan` and on `slice-integrate`.
- [ ] AC-SL-13 - `offer` or `auto` is shown per slice in `slice-plan` (`mark`: `offer` or `launchable`,
  null for a slice that cannot start), read live from `uscha.config.json` with no re-init, default `offer`;
  `auto` marks only what the engine measured startable.
- [ ] AC-SL-14 - every slice writes its own `QA-LEDGER.<slice>.json` on its own branch (the main ledger is
  untouched there, `slice-plan --json` names each `ledger`), the merges of two slice branches do not
  conflict, and `slice-integrate` reads each slice ledger and records the integration in the main one.
- [ ] AC-SL-15 - (D1, `tooth-without-drop-guard`) `slice-drop` refuses, exit 2 naming the slice and the
  merge, a slice whose merge is already in the change branch, ledger unchanged; a slice that never merged
  drops as before; after the merge is reverted a human can drop it.
- [ ] AC-SL-16 - (D2, `tooth-without-ancestry`) the `after` refusal is by ancestry: a slice forked before
  its `after` was merged, whose ledger copy says the `after` is integrated, is refused at `review-start` and
  `log-step` naming both slices and the ancestry with the ledger unchanged; once the `after` merge is in the
  slice branch the step passes.
- [ ] AC-SL-17 - (D3, `ci-all-dropped`) a change whose every slice was dropped converges under the ordinary
  rules: a fix on the change branch, a test-run and a clean review reach `pr-ready`, and `slice-plan` shows
  no slice startable.
- [ ] AC-SL-18 - `slice-integrate` reads the slice's own diff without rename detection: moving a file from
  outside the slice paths into them is a deletion outside the paths and is refused (exit 2 naming the slice
  and the source path), ledger unchanged.
- [ ] AC-SL-19 - `slice-drop` refuses (exit 2 naming `slice/<id>`), ledger unchanged, a slice whose merge is
  in the change branch even when its branch was deleted after the merge (the engine cannot prove the content
  is out); a slice that never started still drops.
- [ ] AC-SL-20 - only the slice's own ledger is exempt from the path check of `slice-integrate`: a slice whose
  own diff touches the main ledger is refused (exit 2 naming the slice and `QA-LEDGER.json`), ledger
  unchanged.
- [ ] AC-SL-21 - on a slice ledger of a slice project (a `slices` config or integration records), a missing
  `SLICES.md` refuses `review-start` and `log-step` (exit 2 naming the slice and the file) instead of
  skipping the `after` guard.
- [ ] AC-SL-22 - under `review_tiers` with two tiers, in either integration order, a quick-tier slice never
  credits a standard-tier tool with its file: `phase --require pr-ready` exits non-zero naming
  `judgment-day` and the file.

## Hooks run through the host shell (2.17.1, AC-HK-06 in 2.18.0) - closes on green `AC-HK-nn` smoke assertions

The gap: on Windows `install` wrote the hook command with backslashes, Claude Code runs command hooks
through bash, which stripped them (`C:PythonPython313python.exe: command not found`, exit 127, a
non-blocking error), so both PreToolUse guards never ran while `doctor` reported OK: it checked that a
hook was registered, never that it ran. Measured by T182 under isolated temp HOMEs, executing the
commands through the host shell (Git Bash on Windows, `sh` elsewhere).

- [ ] AC-HK-01 - the hook command formatter is bash-safe: a Windows-style interpreter and hook path,
  with or without spaces, come out with forward slashes and POSIX quoting (no backslash; one word per
  path under POSIX parsing), and the POSIX form is unchanged.
- [ ] AC-HK-02 - the formatted command runs under the host shell with exit 0 for a script in a directory
  with a space; on Windows the previous `list2cmdline` form is shown failing there.
- [ ] AC-HK-03 - `doctor --target claude` executes each registered hook: a healthy install reads
  `hook_runs` and `pr_hook_runs` true (exit 0, guards `enforced`); a registered command that exits 127 is
  not healthy (exit 1, guards `advisory`, the text names the hook and its exit code).
- [ ] AC-HK-04 - `install` over the old backslash entries replaces them: one entry per hook, no
  backslash on Windows, a foreign hook kept, and `doctor` then exits 0.
- [ ] AC-HK-05 - with no host shell found, the installer's `doctor` reads the hook run as `unmeasured`: the target is not
  healthy and both guards read `advisory`, never `enforced` without a real run.
- [ ] AC-HK-06 - `install --home <relative path that does not exist yet>`, run from another directory, registers
  hook commands whose hook path is ABSOLUTE (Python 3.8 on Windows left it relative), and `doctor` run from that
  directory reads `hook_runs` and `pr_hook_runs` true. Red only on Windows/py3.8; the absolute-path check runs everywhere.

## Project language (ADR-064, 2.18.0) - closes on green `AC-LG-nn` smoke assertions

The gap: nothing in `uscha.config.json` says what a project speaks, so two operators of one project
hear two languages and the method's documents come out in whatever language the session happened to be
in. ADR-064 adds `language.conversation` and `language.artifacts` (validated live, shape only), the
`init` flags, a `doctor` line, and an instruction in the generated orientation block. The setting is an
instruction for the agent, not a fact gate: the engine stores and validates it and cannot see which
language anything was written in. Measured by T183; AC-LG-02 compares with the v2.17.1 engine (UNMEASURED
without the tag in git).

- [ ] AC-LG-01 - an invalid value in either setting (wrong shape such as `"spanish"`, `"e"` or `"es_ES!"`,
  empty, non-string, an unknown key, a non-object `language`) makes every command that loads the config
  exit 2, naming `uscha.config.json` and the key; well-formed tags such as `eu`, `pt-BR` and `zh-Hans` are accepted.
- [ ] AC-LG-02 - with no `language` key every command's output is byte-identical to 2.17.1 (`doctor`
  gains exactly the one language line of AC-LG-04; amended by ADR-073: and, in a project whose lint-capable repo declares no
  `static_commands`, the one advisory row of AC-SR-13, which the comparison masks as it masks the ADR-065 lines).
- [ ] AC-LG-03 - `init --language X` writes both settings; `--conversation-language` and
  `--artifacts-language` write one each and override `--language`; `init` without a flag writes no
  `language` key.
- [ ] AC-LG-04 - `doctor` prints both settings with their origin (`live-config` / `default`, default value
  `en`) on one line, and its exit code is the same with and without the block.
- [ ] AC-LG-05 - the block is read live: setting it after `init` needs no re-init, `doctor` reflects it and
  the ledger is unchanged.
- [ ] AC-LG-06 - with `language` set to non-English values the output of `readiness`, `phase` and a
  refusal (stdout, stderr, exit code) is byte-identical to the output without it.
- [ ] AC-LG-07 - the generated orientation block (both templates and every rendered region) states the
  precedence (explicit request > setting > mirror the operator) and the scope (only the method's
  documents), and the README calls the setting an instruction, not a fact gate.

## Blob resolution costs one process per commit (2.18.1) - closes on green `AC-PF-nn` smoke assertions

The gap: `phase`, `readiness` and the gates compare the source two reviews saw, and `_stamp_blob` asked
git for every (pair of reviews, path) with its own `git rev-parse <commit>:<path>` process and no cache,
while `_review_exclusions` walked the report set once per pair. A field project (Java/Maven, ~6.5k
tracked files, 783 commits, 366 steps / 230 reviews) spent about an hour on one `phase`. Measured by
T184 on a fixture of N reviews over M changed files, counting the `git` processes the engine launches.

- [ ] AC-PF-01 - `phase` on a ledger of N reviews over M changed files launches at most one blob listing
  (`git ls-tree`) per distinct commit and no `git rev-parse <commit>:<path>`: the count is bounded by
  the commits, not by N x M (2.18.0: 168 launches on the fixture).
- [ ] AC-PF-02 - `phase`, `readiness --json` and `converged` print byte-identical stdout, stderr and exit
  code to the v2.18.0 engine on the same fixture, clean and dirty (an edited file, an untracked file with
  a non-ASCII name, a tracked file deleted in the work tree), with a non-ASCII path, a path with a space,
  a deleted file and a renamed file in the history. UNMEASURED without the tag in git.
- [ ] AC-PF-03 - `_stamp_blob` returns exactly what `git rev-parse <commit>:<path>` returns (or
  `deleted` when it fails) for every path of every commit of the fixture, a path that never existed, a
  non-ASCII and a spaced name, and a submodule gitlink (mode 160000).
- [ ] AC-PF-04 - when git cannot list a commit tree, the engine falls back to the per-path
  `rev-parse` (fail closed): the same output, and the per-path launches reappear.
- [ ] AC-PF-05 - the review footprint (`_review_exclusions`) is computed a bounded number of times per
  read, not once per pair of reviews (2.18.0: 8 on the fixture).
- [ ] AC-PF-06 - one pair of commits is diffed (`git diff --name-only`) once per process: the run
  comparison and the review comparison of the same pair, and a repeated review comparison, share one
  launch (2.18.0: one per ask). Only a successful answer between two full commit ids is kept; a
  working-tree diff is never cached.
- [ ] AC-PF-07 - the git toplevel is resolved a bounded number of times per read, not once per pair of
  reviews (2.18.0: 8 on the fixture, now 2).
- [ ] AC-PF-08 - the report inventory (every report file read and hashed) is computed a bounded number
  of times per read, not once per pair of reviews (2.18.0: 8 on the fixture).

## One tree read per command (2.18.2) - closes on green `AC-PF-nn` smoke assertions

The gap: `phase`, `readiness` and `dashboard` asked git for the toplevel, HEAD, `status --porcelain` and
the commit-to-HEAD diff once per witness, per gate and per helper, so the number of `git` processes grew
with the gates a repo carries (10 / 28 / 46 on the two-repo fixture of T185, counted by wrapping
`subprocess.run`). The tree does not move while a read-only command runs. The cache is scoped to ONE
command, opened only for `phase`, `readiness` (without `--record`), `dashboard` and `converged`.

- [ ] AC-PF-09 - `phase` on the two-repo fixture launches at most 9 `git` processes on a clean tree and 9
  on a dirty one (2.18.1: 10 and 13; 7 clean before 2.25.0 round 3 added the index-flag read, AC-QF-40, 8 before round 4 added
  the read of the committed `.gitignore` files, AC-QF-56; the dirty ceiling did not move).
- [ ] AC-PF-10 - `readiness --json` launches at most 12 clean and 15 dirty (2.18.1: 28 and 28; 10 and 14 before 2.25.0 round 3, 11 and 15
  before round 4: the clean ceiling moved by the one `git cat-file --batch` of the committed `.gitignore` files, AC-QF-56).
- [ ] AC-PF-11 - `dashboard --json` launches at most 14 clean and 16 dirty, and no more than one more than
  `readiness` does (2.18.1: 46 and 48; 12 and 15 before 2.25.0 round 3, 13 and 16 before round 4: the clean ceiling moved by the one
  `git cat-file --batch` of the committed `.gitignore` files, AC-QF-56).
- [ ] AC-PF-12 - `git status` is launched at most once per repo and the toplevel / HEAD `rev-parse` at
  most twice per repo, for `phase`, `readiness` and `dashboard`.
- [ ] AC-PF-13 - `phase`, `readiness --json`, `dashboard --json` and `converged` print byte-identical
  stdout, stderr and exit code to the v2.18.1 engine on a clean tree, a dirty one, and one with an
  untracked non-ASCII file and a deleted tracked file (the dashboard's `generated` second is masked, the
  only clock in the output). UNMEASURED without the tag in git.
- [ ] AC-PF-14 - the scope does not survive a command: in one process, read, edit the source, run
  `test-run`, read again -- a read after a write in a LATER command sees the new state (the later
  `readiness` and `phase` equal what a fresh v2.18.1 process prints on the same tree and differ from the
  earlier reads). It does not test freshness inside one command, where the tree is one snapshot by
  design. UNMEASURED without the tag in git.
- [ ] AC-PF-15 - the scope is one command: open for `phase`, `readiness`, `dashboard` and `converged`;
  closed for `readiness --record`, `test-run`, `snapshot` and `review-start`; closed again when the
  command returns, exits 0 or exits 1 (a probe for each); dropped by `_save`; a failed git read and any argv outside the four state
  reads are never kept.

## The engine is cached bytecode (2.18.3) - closes on green `AC-PF-nn` smoke assertions

The gap: `qa_ledger.py` was a ~19.7k-line SCRIPT, and CPython never caches the bytecode of the script it
is given (only of what it imports), so every call -- a hook, a statusline refresh, a `phase` -- compiled
the whole engine first. The body now lives in `_qa_ledger_impl.py` and `qa_ledger.py` is a shim that
imports it, so the compiled module is cached in `__pycache__/`. The gates below are deterministic (a file
exists, a compile counter, bytes compared with the v2.18.2 engine); the milliseconds are narrated in the
changelog, never gated. T186 runs in a sandbox that sets `PYTHONDONTWRITEBYTECODE=1`, as this machine does.

- [ ] AC-PF-16 - the first call in a sandbox copy with no `__pycache__` writes
  `__pycache__/_qa_ledger_impl.cpython-XY.pyc` next to the impl and compiles the impl source exactly once,
  although the environment says `PYTHONDONTWRITEBYTECODE=1` (the shim turns the cache back on).
- [ ] AC-PF-17 - the second call compiles the impl source zero times and leaves the pyc untouched (same
  bytes, same `mtime_ns`).
- [ ] AC-PF-18 - editing the impl source recompiles it exactly once, then the cache is warm again.
- [ ] AC-PF-19 - `--help`, `phase`, `dashboard --json` (the `generated` second masked), `facts` and three
  calls that fail (unknown repo, unknown subcommand, missing arguments) print byte-identical stdout, stderr
  and exit code whether run through the shim or as the impl source executed as `__main__` with `argv[0]`
  set to the `qa_ledger.py` path (permanent, version independent). While `uscha-kit/VERSION` is 2.18.3 the
  same calls are also compared with the v2.18.2 engine (UNMEASURED without the tag in git); from the next
  version on only the first comparison applies and the criterion stays measured.
- [ ] AC-PF-20 - an engine directory that is not writable (injected through `os.access`, which binds on
  Windows where `chmod` does not) caches under a stable per-user prefix
  (`~/.cache/uscha/pycache`), not in the engine directory, and the second call compiles nothing; when no
  location is writable the engine still runs, prints the same bytes and compiles on every call (an
  injected failing write binds the importer too).
- [ ] AC-PF-21 - `qa_ledger.py` is a shim of at most 34 lines; the impl loads by path and has `build_parser`; `import qa_ledger` returns the impl, so an
  attribute patched through it changes what `main` does.
- [ ] AC-PF-22 - `doctor` run through a link install (a junction on Windows, a symlink elsewhere) under
  `~/.claude/skills` classifies it as a global install and names the link path, as it did before the move:
  the shim hands the impl its own entry path and `doctor` starts from it, not from the impl realpath.
  While `uscha-kit/VERSION` is 2.18.3 the report also equals the v2.18.2 engine's through the same link
  (link target masked). A host that cannot create a link reads UNMEASURED.

## The report trees are walked once per command (2.19.1) - closes on green `AC-PF-nn` smoke assertions

The gap: on a large maven or gradle project with big untracked trees (dependencies, build output) the
report inventory cost seconds per call and was asked for several times per command. Maven read its JUnit
reports with one recursive glob per pattern (surefire, failsafe: two walks of the whole tree), the coverage
reports with one or two more, and every gate and every review comparison asked again. Measured by T189 as
`os.scandir` calls (glob and `os.walk` both list through it), never as a clock, on a maven and a gradle
project whose `app/` carries a 30-package dependency tree.

- [ ] AC-PF-23 - the JUnit report selection returns exactly the set the 2.19.0 recursive globs returned
  MINUS the trees `_REPORT_SKIP` names (`.git`, `node_modules`, `vendor`, `.venv`, `venv`, `__pycache__`,
  `.gradle`, `.mvn`, `.tox`), for maven and gradle, over a tree with hidden directories, a file called
  `target`, a directory called like a report, an upper-case extension, a nested `target`, non-ASCII
  sibling names, reports below `node_modules`, `vendor` and `venv` (found by glob, never by the engine), a
  test-results tree inside another and a symlinked module, and for every way to spell the root (absolute,
  forward slashes, trailing separator, `/./`, relative, empty, a path with glob magic in it, a missing path,
  a path that is a file), and when a directory cannot be opened or its read breaks part-way (injected
  through `os.scandir`: glob still asks `lexists` for the literal components there).
- [ ] AC-PF-24 - maven lists every directory once, not once per pattern: at most the directories a
  recursive star walks plus the report directories read for their names (2.19.0: twice the directories);
  gradle lists no more than it did.
- [ ] AC-PF-25 - `phase`, `readiness --json`, `dashboard --json` and `converged` list at most three walks of
  the project tree plus 60 directories on maven and on gradle (one for the JUnit reports, two for the
  coverage globs), whatever the number of gates asking (2.19.0, fixture of T189: maven about 10 / 16 / 22 / 10
  walks); and print the same bytes with the per-command memo switched off.
- [ ] AC-PF-26 - the memo is per command, never per process: outside a read-only command's scope the report
  inventory is computed on every call; inside it, the inventory, the coverage reading and the JUnit list are
  computed once and handed out as copies; `_witness_inventory(fresh=True)` (what `test-run` calls before and
  after the command it runs) reads the disk and keeps nothing even inside a scope; `_save` empties the scope;
  and a command that follows a `test-run` in the same process reads the new reports.
- [ ] AC-PF-27 - `phase`, `readiness --json`, `dashboard --json` and `converged` print byte-identical
  stdout, stderr and exit code to the v2.19.0 engine on a maven and a gradle project, clean and dirty (the
  dashboard `generated` second masked). UNMEASURED without the tag in git.
- [ ] AC-PF-28 - the report walks do not enter the trees `_REPORT_SKIP` names: on the T189 tree the
  listings stay under the directories outside them (maven: all directories minus the pruned ones plus the
  report directories; gradle: its 2.19.0 count minus the pruned directories), and the other discovery paths
  agree: `maven_test_count` and `gradle_test_count` skip them, and `coverage()` for maven, gradle and the
  lcov readers (flutter, node) lists no report inside them while still listing one outside, and a repo root that itself sits under a
  pruned name (absolute or relative) still counts the reports below it. Ant already
  behaved so; the static-analysis report globs and a repo path with glob magic are not covered.
- [ ] AC-PF-29 - the one documented difference from v2.19.0: on the T189 tree the 2.19.0 engine finds
  reports below the pruned trees and 2.19.1 does not, and what 2.19.1 returns equals what 2.19.0 returned
  outside them. UNMEASURED without the tag in git.

## Concurrent writers on the ledger (2.19.0) - closes on green `AC-LK-nn` smoke assertions

The gap: a field project (Windows) lost evidence silently. `test-run` loaded the ledger, ran the declared
command for minutes, then saved the copy it loaded before the run: three `review-start` and three `log-step`
written meanwhile vanished, the snapshot step reused a number a `log-step` had taken, and every command
exited 0. Every one of the 34 commands that save loads, changes and replaces the whole file with no lock,
the tmp name was shared, ids came from the loaded copy, and `os.replace` died on Windows while any reader
held the file open. A TLA+ model written before the code (`docs/ledger-writes/models/`) fixed the protocol
(an OS lock around every short command; a long command runs its process unlocked, then reloads, re-validates,
allocates and saves under the lock, or writes a recovery file; `_save` asserts the lock and refuses a file
that moved); its counterexamples are replayed here as RED cases against the real engine. Measured by T187
over temp git repos (`backend-api`, a handshake file where an external process must wait, never a sleep).
Protection is complete only when every writer is 2.19.0 or later (ADR-065 decision 6); POSIX `flock` and a
`SIGKILL` crash are measured by the CI cells, the Windows lock by the local run.

- [ ] AC-LK-01 - field replay: while one `test-run` is held on a handshake, three `review-start` and three
  `log-step` complete with exit 0; after the run all six records, the run record and the snapshot are in the
  ledger, every step `n` is unique and the snapshot step is the last (2.18.3: `reviews=0 qa-steps=0`, step 1
  reused).
- [ ] AC-LK-02 - two `test-run` on one ledger, both held on handshakes and released in turn, record distinct
  `TR` ids and two snapshot steps with distinct `n`; neither run is lost.
- [ ] AC-LK-03 - a declared test command that runs `review-start` and `log-step` on the same ledger
  completes at once (no wait line), `test-run` completes too, and the nested records survive the run's save.
- [ ] AC-LK-04 - with `USCHA_LEDGER_LOCK_TIMEOUT=0` and the lock held by another process, a writer exits 2,
  names the holder (pid and command) and leaves the ledger byte-identical; after the release the same command
  succeeds. A mistyped `--ledger` leaves no lock file behind, a filesystem that refuses locking (ENOLCK) refuses
  the writer naming the errno and saying the filesystem does not support locking, and on POSIX the lock file is
  created `0666` minus the umask.
- [ ] AC-LK-05 - a holder killed without cleanup leaves a lock the next writer takes at once, with timeout
  0; the lock file is never deleted.
- [ ] AC-LK-06 - a foreign write between `_load` and `_save` (different bytes, a valid integrity field) makes
  `_save` refuse, exit 2, naming a writer outside the lock protocol; the foreign bytes are kept.
- [ ] AC-LK-07 - `os.replace` raising `PermissionError` (winerror 32) k times saves on try k+1; past the
  budget it refuses naming "a reader holds QA-LEDGER.json open (winerror N)", exit 2, no tmp left and the
  ledger byte-identical; two saves never share a tmp name and none is `QA-LEDGER.json.tmp`.
- [ ] AC-LK-08 - `_save` called without the lock raises (an engine bug, never a user state), naming the
  command, and leaves the ledger unchanged; every command whose body reaches `_save` is classified as a
  short writer (wrapped by `main()`) or a long one (two-phase), so none can reach it unlocked.
- [ ] AC-LK-09 - hygiene: the generated `.gitignore` lists `QA-LEDGER*.json.lock`, `QA-LEDGER*.json.*.tmp`
  and `QA-LEDGER*.json.recovery-*` and an existing one is byte-identical after `init`; `_review_exclusions`
  lists the lock, a tmp and a recovery path; this repo's `.gitignore` carries them; creating the lock file
  moves neither a review's tree nor the origin's dirtiness.
- [ ] AC-LK-10 - phase B re-validates on the fresh copy: a locked engine write that removes the repo node
  during the run makes `test-run` refuse naming it, land nothing (no `TR` record, no snapshot step), write
  the recovery file and exit 2; a failure after the record was appended (the snapshot) lands nothing either, so
  a recovery file never sits beside a `TR` that is in the ledger.
- [ ] AC-LK-11 - phase B cannot take the lock (held by another process, timeout 0): `test-run` exits 2
  naming the holder and the recovery file, the ledger is byte-identical, and the recovery file holds the
  computed record with no `TR` id and no step number. An invalid `USCHA_LEDGER_LOCK_TIMEOUT` makes
  `test-run` and `cleanroom` refuse (exit 2) at their start, before the external process runs and without a
  recovery file.
- [ ] AC-LK-12 - `doctor` prints, as one advisory line that does not move its exit code, that engines at
  2.18.3 or older take no lock and protection is complete only when every writer is current, and names any
  outdated install root it already detects; a `.gitignore` that does not ignore the lock is advised once.

## A report is born by its own stat (2.19.0) - closes on green `AC-BR-nn` smoke assertions

The gap: ADR-055 called a report born of a `test-run` only when its bytes changed. A clean build that deletes
and regenerates deterministic reports writes the same bytes every time, so the second run read `unchanged`:
the green report was credited to the older failing run (`check-terminado` named `TR-1`'s exit 1 and the
printed cure did not cure it), and reports already present before the first run made `test-run` read
`NO_REPORT` forever. A report is now born iff it was absent, or its sha256, its file id (`st_ino`, both
nonzero) or its `mtime_ns` changed -- the file's OWN stat before the run against after it, never a clock or
the run window. Measured by T188 over temp git repos; every rewrite sets an explicit, different `mtime_ns`
with `os.utime`, so a case means the same on NTFS, ext and APFS. Coarse mtime with a reused id, or a restored
mtime, falls back to `unchanged` (fail closed) and the NO_REPORT message names the workaround.

- [ ] AC-BR-01 - the B1 replay: run 1 exits 1 with a red and a green report; run 2 deletes and recreates both
  (the red one now green, the green one byte-identical with a different `mtime_ns`) and exits 0; `TR-2` holds
  both reports with `unchanged` empty, the last snapshot stamps the green report `run: TR-2`, and
  `check-terminado` prints no "the test command exited 1 while its reports read green" line (2.18.3 stamped
  `TR-1` and printed it).
- [ ] AC-BR-02 - the B2 replay: reports present with identical bytes before the first recorded run; a command
  that deletes and recreates them (different `mtime_ns`) gives PASSED, exit 0, every report born (2.18.3:
  NO_REPORT, exit 2).
- [ ] AC-BR-03 - a no-op command (writes nothing, touches nothing) still records NO_REPORT and exits 2 with
  every report `unchanged`: the protection AC-GI-10 exists for.
- [ ] AC-BR-04 - no clock: a report future-dated with `os.utime` BEFORE the run and untouched during it stays
  `unchanged` (NO_REPORT).
- [ ] AC-BR-05 - an in-place rewrite with identical bytes and a different `mtime_ns` is born (PASSED, exit 0),
  and so is AC-GI-10's old identical-rewrite run.
- [ ] AC-BR-06 - the fail-closed limits each read `unchanged` and NO_REPORT, and the message names cleaning
  the report directory: an in-place rewrite with identical bytes that restores the old `mtime_ns`, and a
  delete-and-recreate whose `st_ino` reads 0 (patched) with the old `mtime_ns` restored.
- [ ] AC-BR-07 - the upgrade flip: a run that exits 1 and rewrites a green report byte-identical makes the gate
  report that run's exit code, where 2.18.3 reads the report green through an older exit-0 run.

## Built-in profiler (ADR-067, 2.20.0) - closes on green `AC-PROF-nn` smoke assertions

The gap: a field `readiness` ran 55 minutes (3,314 s, 137,150 git processes) and nobody could see where the
time went without an investigation by hand. Every engine call now appends one line to `.uscha/profile.jsonl`
(time per category with counts; never the ledger, no lock) and `profile` says where a feature cycle's time
went. The time outside the engine is reported as unattributed, never as "LLM". Measured by T190 over temp git
repos (`backend-api`), a scripted clock seam in-process, and hand-written log fixtures: no criterion compares
against a real clock. Concurrent appends on Windows can tear a line (the reader skips and counts it).

- [ ] AC-PROF-01 - one writer call, one reader call and one argparse refusal each append exactly one `call` line
  with every field of the schema (`cmd: null` for the refusal); the first creates `.uscha/` and the second does
  not call `mkdir`; the append count per call is exactly 1.
- [ ] AC-PROF-02 - over commands that exit 0, 1 and 2 (a refusal among them) run on byte-identical fixture copies
  with `USCHA_PROFILE=0` and with profiling on, stdout, stderr and the exit code are byte-identical, and the
  ledgers are equal once the clock fields are normalised.
- [ ] AC-PROF-03 - with `.uscha` a regular file, and with the append raising `OSError`, the command's stdout,
  stderr and exit code equal the unprofiled run and there is no traceback.
- [ ] AC-PROF-04 - with `USCHA_PROFILE=0` no `.uscha/` is created, and neither does a call in a directory holding
  neither `uscha.config.json` nor the ledger.
- [ ] AC-PROF-05 - `phase`, `readiness` (no `--record`), `converged` and `check-terminado` with profiling on leave
  the ledger's bytes and `mtime_ns` unchanged and create no `QA-LEDGER.json.lock`.
- [ ] AC-PROF-06 - a `readiness` run under a git-counting `subprocess.run` spy records `n.git` equal to the spy's
  count, the spy's count is the same with profiling on and off, and after `main()` the four stdlib attributes
  (and `os.scandir`) are the same objects as before.
- [ ] AC-PROF-07 - with a scripted clock each `ns` value is step times the charged intervals, `other` is
  `wall_ns` minus the sum and never negative, a `glob.glob` inside a hooked `_load` is charged to `walk` only,
  and `startup` is `null` in-process and non-null through the shim.
- [ ] AC-PROF-08 - `test-run` on a fixture whose declared command is held on a handshake records `n.tests = 1`
  with `ns.tests` covering the `_run_declared` interval, and the ledger's run record equals an unprofiled run's.
- [ ] AC-PROF-09 - on a repo whose `.gitignore` does not list `.uscha/`, the `check-terminado` exit code,
  `origin.dirty`, the review tree stamp and the fast-path untracked count equal their `USCHA_PROFILE=0` values;
  with the engine's own `.uscha/.gitignore` removed so the footprint rule is what is measured;
  `_review_exclusions` names `.uscha/`; in a fresh repo with NO `.gitignore`, after a profiled call
  `git status --porcelain` is empty and `git add -A` stages nothing (`.uscha/.gitignore` holds `*`); a generated
  `.gitignore` lists `.uscha/` and an existing one stays byte-identical; `doctor` is quiet while the directory ignores
  itself, advises once it does not, and its exit code is unchanged.
- [ ] AC-PROF-10 - the derived cycle rule over rows D-1..D-8 (FIXTURES section 2): basic, repeated seals, never
  sealed, readers first, `init` reopening, the phase going back, a writer that wrote nothing, and
  `phase --require pr-ready` not closing a multi-repo cycle.
- [ ] AC-PROF-11 - markers win, over rows M-1..M-5: span, no end, overlapping starts, unmatched end, a derived
  cycle cut by a marker.
- [ ] AC-PROF-12 - over rows C-1..C-5 with exact integers: `W = busy + outside + wait`, `overlap = sum(calls) -
  busy`, a clock step counted, the threshold from the flag, then the config, then the default.
- [ ] AC-PROF-13 - rotation: a log at or above 5 MB is renamed to `.1` before the append, `profile` reads `.1`
  then the current file, a cycle beginning at the first line of `.1` is `possibly_truncated`, and a cycle id is
  stable across a rotation that keeps it. `possibly_truncated` is judged per ledger (the first line of `.1` of
  THAT ledger), and a rotation that cannot happen (`.1` is a directory) still appends the line.
- [ ] AC-PROF-14 - a torn line, a non-JSON line and a line with `v: 2` are skipped and counted as
  `unreadable_lines: 3`; so are a `t0` of 10**30, a negative or non-integer `ns` or `n` value and a negative
  `wall_ns` (no traceback); the report completes and exits 0.
- [ ] AC-PROF-15 - `profile --last` prints the rows and the top 5 subcommands by engine time, `--json` carries the
  same numbers, and with no log it exits 2 with `no profile data` (`{"status":"no-data"}` with `--json`).
- [ ] AC-PROF-16 - both `uscha-status/SKILL.md` copies instruct `profile --last --json`, name `no profile data`
  and carry the amended contract sentence, and are byte-identical.
- [ ] AC-PROF-17 - `cycle start F` and `cycle end F` each append exactly one `kind: cycle` line and no `call`
  line, leave the ledger's bytes identical, print one line and exit 0; an invalid `F` exits 2 and writes nothing.
- [ ] AC-PROF-18 - a `--note` text and a `--human` value leave no trace in the log: only the schema's fields.
- [ ] AC-PROF-19 - `dashboard --json`, `top --json`, `profile --last` and `cycle start F` append no `call` line
  (`cycle` only its marker), even when argparse refuses them (`profile --bogus`, `cycle badop`), while `phase`
  and `pr-gate` each append one.

## The read-only commands share the memo, the review scans are linear (2.20.1) - closes on green `AC-PF-nn` smoke assertions

The gap: 2.19.1 kept the git and report reads of `phase`, `converged`, `dashboard` and `readiness` for the length
of the command, but `check-terminado`, `pr-gate` and `top` still asked again for every gate; the review
convergence checks compared every review with the tree, and every clean review with every later one for every
changed path; and `facts --write` died on a gated README that a file watcher held for a moment (Windows). Counted,
never timed (T192).

- [ ] AC-PF-30 - `check-terminado`, `pr-gate`, `summary` and `top` open the per-command memo scope, as `phase`,
  `converged`, `dashboard` and `readiness` without `--record` do; none of the four reaches `_save` or the
  ledger lock through any function it can call (derived from the engine source), none is a short or long writer,
  and the scope is closed again after each command, so `snapshot`, `readiness --record` and `test-run` run with
  none open.
- [ ] AC-PF-31 - on a maven fixture with a recorded test-run, a snapshot and one clean review per QA tool, clean
  and dirty, `check-terminado`, `pr-gate` and `top` launch fewer git processes than with the 2.20.0 scope (switched
  back in-process) and list no more directories; `summary` costs no more (it reads neither git nor the tree).
- [ ] AC-PF-32 - the four commands print byte-identical stdout, stderr and exit code with the scope open and with
  the 2.20.0 scope (a clock field masked), clean and dirty.
- [ ] AC-PF-33 - the four commands print byte-identical stdout, stderr and exit code to the v2.20.0 engine in a
  child process, clean and dirty. UNMEASURED without the tag in git.
- [ ] AC-PF-34 - `_tier_verdicts` names the same files as the nested scan it replaces (an oracle written in the
  test, 120 random ledgers) and compares each clean review with the tree once: on 60 reviews over 200 paths 46
  comparisons for 46 clean reviews, where the nested scan made 204.
- [ ] AC-PF-35 - `_review_verdicts` finds the position of a step once instead of with `list.index` per pair: 0
  step comparisons on 60 reviews where 2.20.0 made 24,780, and the same reasons and info as the v2.20.0 engine on
  120 random ledgers. UNMEASURED without the tag in git.
- [ ] AC-PF-36 - `_write_claims` retries the WRITE (not the read) a bounded number of times, with short sleeps,
  when it fails with EINVAL or EACCES: three injected failures of either errno end in the rewritten file; a
  permanent failure raises the same OSError after `_WRITE_RETRIES + 1` attempts and under two seconds of waiting;
  any other errno is raised at the first attempt; a failing read is reported as before and never retried.

- [ ] AC-SM-01 - no top-level function or class is defined twice in either twin of the engine (`ast`, not a
  grep): the v2.20.1 engine defined `_sha256_file` twice, byte-identical, and the second silently won; the
  detector flags it there and finds nothing in the current engine. UNMEASURED (the RED half) without the tag
  in git.
- [ ] AC-SM-02 - the engine carries no dead content-address helper for the IR and no `NODE-` id scheme, nothing
  in the repo calls one, and ADR-015 carries a dated amendment under option B saying the scheme was never wired
  and what ships instead (native ids, file names, `CUR-` hashes, `untyped[]`).
- [ ] AC-SM-03 - the lock advice (ADR-065) and the profiler-log advice (ADR-067) share one `_ignore_advice`
  probe and print exactly what the v2.20.1 engine printed when the file is ignored, when it is not, and when
  the directory is not a git repo. UNMEASURED (the byte comparison) without the tag in git.
- [ ] AC-SM-04 - there is one Codex manifest, the shipped `.codex-plugin/plugin.json`: its version is the one in `VERSION`, its
  `longDescription` names the status skill, and `install-uscha.py` writes no other (ADR-088; up to 2.30.0 it staged a copy).
- [ ] AC-SM-05 - the project config is read by one reader (`_live_doc`, utf-8-sig): the same `uscha.config.json`
  saved with a UTF-8 BOM gives the same answer as without one in every consumer -- language, `review_tiers`,
  the test command, `qa_tools_external`, `slices` (declared and read), `model_check`, `fidelity` and the config
  lines of `doctor`. The v2.20.1 engine refused it in `test-run` / `qa-tools-check` and read it as language en,
  no `review_tiers`, no `slices`. UNMEASURED (the RED half) without the tag in git.
- [ ] AC-SM-06 - a malformed config is refused by every consumer of the one reader: the test command,
  `qa_tools_external`, language, `review_tiers`, `slices` (declared and read), `model_check` and `fidelity` all
  end in the same refusal (superseded in 2.21.0: in 2.20.2 each kept its own posture and four of them read it as
  not declared; AC-UX-01 measures the message and the exit code).
- [ ] AC-SM-07 - a command opens the config once: `doctor` opens `uscha.config.json` one time (six on v2.20.1)
  and `qa-tools-check` at most one, counted with a spy on `open` inside one process.
- [ ] AC-SM-08 - nothing about the config survives a command in-process: after an edit between two `main()`
  calls the second sees the new language and the new `review_tiers`; the v2.20.1 process-lifetime
  `_TIERS_LIVE` kept the old block.
- [ ] AC-SM-20 - `tools/ledger-pace.py` (the instrument ADR-062 names) reports, on a hand-built fixture ledger
  (two work sessions eight hours apart, three test runs, three QA iterations, one production finding, a
  telemetry file with a torn line), the numbers worked out by hand: events by kind, each session's events, QA
  rounds, test runs, span and test wall, the per-tool yield, test median / p90 / total, escapes and telemetry
  totals, and the six section headings. UNMEASURED from an extracted kit (the tool lives at the repo root).
- [ ] AC-SM-21 - the checks of AC-SM-20 are RED on a temp copy of the tool with `qa_yield` removed, with a
  counter changed (`rounds += 2`) and with the session gap widened: each probe fails them, so a damaged
  instrument cannot read as measured.
- [ ] AC-SM-22 - `ledger-pace.py` is read-only: a plain run leaves the ledger bytes and its folder as they were,
  and a ledger with no timestamped event prints that there is nothing to measure and exits 0.
- [ ] AC-SM-23 - the two bench arms (`bench-compile-claude.py`, `bench-compile-codex.py`) import the code they
  used to carry twice from `tools/_bench_common.py` (hashing, UTF-8/LF IO, `render_prompt`, `output_schema`,
  `ir_node_ids`, `oracle_strings`, `leaks`, `_read_text`) and define none of it again (`ast`); a temp arm that
  redefines `leaks` is flagged. UNMEASURED from an extracted kit.
- [ ] AC-SM-24 - the two arms load by path (importlib, as the suite does) from a working directory that is not
  `tools/`, hold the SAME `render_prompt` and `leaks` objects, and render one prompt sha256 for the same
  entry: the vendor-neutral prompt is one function, so it cannot drift between vendors.
- [ ] AC-SM-30 - the smoke suite's Python lives in `uscha-kit/tests/blocks/*.py`, not in heredocs:
  `python tools/extract-heredocs.py --check` exits 0 on the real suite (no quoted Python heredoc is inline and every
  block file the suite names exists) and, on a temp suite, is red over an inline `<<'PY'`, extracts it to the
  documented `< "$KIT/tests/blocks/<id>_<n>.py"` rewrite, changes nothing on a second run, and is red again when a
  referenced block file is gone. UNMEASURED from an extracted kit (the tool lives at the repo root).
- [ ] AC-SM-31 - no test block and no tool launches a LITERAL bare `bash` or `sh` through PATH (on Windows that can be System32's WSL bash, the
  2.25.4 T222 finding; a best-effort AST check, not a proof: it does not see a program held in a variable, `env bash`, another helper's launch, or any
  file outside `uscha-kit/tests/blocks/*.py` and `tools/*.py` such as the `tests/*.py` helpers and `install-uscha.py`): `python tools/check-bare-shell.py`
  exits 0 over those files and, by AST, flags (import aliases, `from subprocess import run` and star imports followed; `bash.exe` / `sh.exe` count in any case; also not seen: `asyncio.create_subprocess_exec`, `pty.spawn`, `os.system(command=...)`, a module held in a variable, an attribute chain)
  a `subprocess.*` / `Popen` / `os.system` / `os.exec*` call whose argv[0] (or first word of a command string) is the literal `bash` / `sh`,
  while string fixtures that are never launched (t209 / t214 guard inputs) and a resolved path are not flagged; a `# bare-shell: ok -- <why>`
  comment on the call or the line above excuses one (a reason is required); a mutated copy of a real block is found at its line; a file on another
  Windows drive than the repo (where `os.path.relpath` raises `ValueError`) is reported by its absolute path, never a crash (2.26.1).
  UNMEASURED from an extracted kit (the tool lives at the repo root).
- [ ] AC-SM-09 - every `test_runs` record also stores the suite's jobs mode and the core count: `env_jobs` (the
  `USCHA_JOBS` the run saw, or `default`) and `cores` (`os.cpu_count()`), so a `wall_ms` is comparable with
  another run on the same machine. Additive: a ledger whose records predate the fields loads, `readiness` and
  `phase` run over it, and a new `test-run` lands on top without rewriting the old records. The v2.20.1
  engine stored neither (UNMEASURED without the tag in git).
- [ ] AC-SM-10 - the tree stamp and the review stamp go through the per-command read memo (`_scope_memo`,
  `keep_none=False`) instead of a hand-rolled copy: kept and cloned while a read scope is open, a None answer
  asked again, nothing kept outside a scope, and nothing kept while `_NO_MEMO` is raised (the v2.20.1 stamps
  ignored it). The git processes and listings of `readiness`, `dashboard`, `phase`, `check-terminado` and
  `pr-gate` over one fixture equal the v2.20.1 engine's (a command may scan one directory more since 2.25.0 round 4: the engine
  walks the untracked directories itself, one `os.scandir` per untracked directory the committed `.gitignore` does not prune; the
  fixture has one). UNMEASURED (the comparison) without the tag in git.
- [ ] AC-SM-11 - `_oracle_hash`, a one-line alias of `_sha256_file`, is defined and named nowhere in the
  engine, and `lang-compare` still refuses arms whose oracles differ and
  an arm with no oracle (exit 2, same messages).
- [ ] AC-SM-12 - repo rule 9 in `CLAUDE.md` is a short paragraph that points at the docstring of
  `tools/release.py` for I1-I9 instead of re-narrating them, keeps the two facts the script cannot enforce
  (never amend X after the record; the tag waits for the 4-cell CI run), and that docstring carries each of
  I1-I9, the branch-2 / tag-4 cell split, `head_branch` and the `HEAD:main` push. The suite-time sentence points
  at the `test_runs` fields (AC-SM-09) instead of a frozen number. UNMEASURED outside this repo.

## Config refusals, --json on the read verbs, the top ladder (2.21.0) - closes on green `AC-UX-nn` smoke assertions

Three owner decisions, one block (T198). The RED halves compare with the v2.20.2 engine (the tag, else its
commit): without git or the reference they read UNMEASURED, never a silent pass.

- [ ] AC-UX-01 - a project config that exists and is not JSON is REFUSED by every consumer, with ONE message and
  exit 1: language, `review_tiers`, `slices` (declared and read), `model_check`, the `profile` wait threshold,
  `fidelity`, the test command and `qa_tools_external` each end in `[qa_ledger] <file> corrupto (JSON invalido:
  <error>, line L column C)`, naming the file and the JSON error, and so do the commands that reach them
  (`phase`, `converged`, `profile`, `fidelity`, `model-check`, `slice-plan`: exit 1, nothing on stdout; `doctor`
  is the one exception, AC-UX-20).
  Each of `profile`, `fidelity`, `model-check` and `slice-plan` refuses on its own, with the preflight of `main`
  switched off. The v2.20.2 engine read it as the default language, no `review_tiers`, no `slices`, no
  `model_check`, no threshold, and `fidelity` exited 2 "unreadable".
- [ ] AC-UX-02 - a MISSING config is not a malformed one: language reads `en`, `review_tiers`, `slices` and
  `model_check` read as not declared, and `profile`, `fidelity`, `phase` and `converged` print the same stdout,
  stderr and exit code as the v2.20.2 engine.
- [ ] AC-UX-03 - `converged --json` prints one JSON document `{repo, verdict (CONVERGED | NOT-CONVERGED),
  converged, reasons[]}`; the reasons are the ones of the text line, the exit code is the text mode's (0 / 1), and
  the text output is byte-identical to v2.20.2.
- [ ] AC-UX-04 - `oscillation --json` prints `{repo, tool, verdict (OSCILLATING | CLEAR | UNMEASURED),
  oscillating, detail}`, with the exit codes of the text mode (1 / 0 / 2); the text is byte-identical to v2.20.2.
- [ ] AC-UX-05 - `check-coverage --json` prints `{repo, verdict (OK | BELOW), coverage_pct, threshold}` or, for the
  two UNMEASURED readings (no report; a report not born of a recorded run), `{repo, verdict: UNMEASURED, reason}`,
  with the exit codes of the text mode (0 / 1 / 2); the text is byte-identical to v2.20.2.
- [ ] AC-UX-06 - `model-check --json` prints `{verdict (OK | FAIL | NOT-DECLARED | BLOCKED), from_adr, manifests,
  adrs, findings[], advisories[]}` for the check, the findings being the lines the text prints, with the exit codes
  of the text mode; `--run --json` is refused (exit 2: a run records, it is not a read). The text is byte-identical
  to v2.20.2.
- [ ] AC-UX-07 - `facts --check FILE... --json` prints `{verdict (OK | DRIFT), files_checked, problems[{file, line,
  claim, claimed, actual}]}` with the exit code of the text mode (0 / 1); `--json` without `--check`, or with
  `--write`, is refused (exit 2: deriving and writing are not reads). The text is unchanged.
- [ ] AC-UX-08 - the verbs that are not readers take no `--json` (`cycle` appends a marker, `review-tier` sets a
  tier) and `pr-gate`, whose only output is already one JSON document, keeps printing it.
- [ ] AC-UX-09 - the `top` ladder has four states: `TOP_STATES`, the palette and the row hints of `uscha_top.py`
  name exactly UNMEASURED, MEASURED_PASS, MEASURED_FAIL and QUARANTINE; `top --json` carries no `traced` or
  `tagged` count and no obligation outside the four; neither engine file nor either `uscha_top.py` names the
  removed rungs; the forced fixture and its two golden frames are gone. UNMEASURED (the RED half) without the tag
  in git.
- [ ] AC-UX-10 - every message the engine and the shipped scripts print is English: `tests/_spanish_scan.py` (a
  word list over the printed-string literals and the non-comment lines, docstrings and comments excluded; its
  limits are in its docstring) finds no Spanish in the engine, `uscha_top.py`, the installer, the hooks,
  the progress and statusline scripts, the mirador renderer and template, `workbench-doctor.sh`, `tools/release.py`
  and the harness; the suite's own summary and acceptance emitter lines are English (`RESULT`, `RESULT BASE`,
  `criteria measured green`, `UNMEASURED`, `RED`); a Spanish message injected into a copy of the engine is flagged;
  and the one message the human-approved `devloop-entry` golden still pins is allowed only while the golden holds it.
- [ ] AC-UX-11 - `tools/release.py` reads the English summary lines AND the legacy Spanish ones (`RESULTADO:`,
  `SIN MEDIR:`) to the same counts and the same unmeasured warning through `suite_counts` / `suite_notes`, a complete
  run is not warned about, counts without an `ACCEPTANCE` line read as None, the suite emitter prints the shape the
  parser reads, and the engine's `test-run` parses no printed summary line (it ingests what the run wrote). UNMEASURED
  without the script (an extracted kit).
- [ ] AC-UX-12 - RED: the scanner flags the 2.20.2 engine (at least 30 Spanish literals, among them `corrupto`) and
  its suite emitter lines. UNMEASURED when that commit is not in git.

## Progressive disclosure of the two longest documents (2.21.0) - closes on green `AC-DOC-nn` smoke assertions

- [ ] AC-DOC-01 - the sections of the devloop `SKILL.md` that apply only to some projects (parallel slices, rebuild 5b, the
  security gate, review pace, field truth, architecture fitness) live in `references/slices.md`, `references/rebuild-5b.md`, `references/security-gate.md`,
  `references/review-pace.md`, `references/field-truth.md` and `references/architecture-fitness.md` beside it: every file `SKILL.md` names exists, and
  `references/` holds no file `SKILL.md` does not name.
- [ ] AC-DOC-02 - each moved phase leaves a stub in `SKILL.md` that carries a `WHEN THIS APPLIES:` line (the
  exact trigger) and a `STOP and READ` instruction naming its reference file, stays short (no more than 24
  lines), and the reference file still opens with the section it took.
- [ ] AC-DOC-03 - the installer carries the `references/` folder with the skill: an install into an isolated
  HOME leaves the six files, byte-identical to the kit's, under the installed `uscha-devloop`.
- [ ] AC-DOC-04 - the per-ADR sections of `uscha-kit/README.md` live in `uscha-kit/REFERENCE.md` and nowhere
  else: every `REFERENCE.md#anchor` link the README holds resolves to a heading, the README lists every
  REFERENCE section, no `##` heading is in both pages, and (in the repo) the page is in the claim-gated list, is
  not excluded from the npm `files`, and is linked from the root README and `docs/adr/INDEX.md`. UNMEASURED
  from an extracted kit for the repo-level half.
- [x] AC-DOC-05 - ADR-081: the security section left in `SKILL.md` has at most 150 words and still says to scan last, rescan,
  fix the file or ask the human for an exception, never write one and never paste a secret; every other rule it held is in
  `references/security-gate.md`; and the PR phase sends a project that declares scanners back to it.
- [x] AC-DOC-06 - ADR-082: 49 chosen rules of Phase 3 of the devloop `SKILL.md` that apply to every project stay inline, each pinned by
  its own phrase (the completion floor, the human-only exception, the witnessed pass, anchor, debt and memory, the report
  format, the fact gates, convergence and `max_iterations`, the ADR-077 verdicts and the escape layer); none sits under a
  conditional heading; and the Find Bugs Once warning is quoted as the engine prints it (`WEAK evidence`).
- [x] AC-DOC-07 - ADR-082: the review-pace, field-truth and architecture-fitness sections of Phase 3 are stubs of at most
  130 words that keep what the agent must do and send it to their reference file, and each reference file holds the
  rules that left.

## doctor reports a malformed config and runs the hooks (2.21.0) - closes on green `AC-UX-nn` smoke assertions

Two owner decisions about the diagnostic tool, one block (T201). The RED halves compare with the base engine
(commit 1ca9649): without git they read UNMEASURED, never a silent pass; the cases that execute a hook read
UNMEASURED where no bash is found to run it through.

- [ ] AC-UX-20 - `doctor` is the one command that does not refuse on a project config that is not JSON: it reports
  the file as a failed check (`<file> invalid`, the JSON error with its line and column, the wording of the refusal),
  skips only the checks that need the parsed config (project, effective settings, language, model-check and
  review-tiers advice) and runs every other (Python, git, engine, skills, installed-skill freshness, hooks, QA tools),
  in text and `--json`, exit 1. Every other command still refuses (exit 1, nothing on stdout). The base engine
  printed only the refusal and ran no check.
- [ ] AC-UX-21 - with a healthy config and no registered hook, `doctor` prints, in text and in `--json`, exactly what
  the base engine prints.
- [ ] AC-UX-22 - every guard the installer registers (`block-approved-writes.py`, `guard-pr-gate.py`), read from
  `settings.json` (and the plugin `hooks.json` in a plugin install), is EXECUTED the way the host runs it (`bash -c`,
  Git Bash on Windows; `sh -c` elsewhere): a healthy install reads `hook <name>: runs (probe exit 0)` for each and
  exit 0. The base engine never ran a hook.
- [ ] AC-UX-23 - a registered hook that cannot run is an ERROR, `hook <name>: NOT RUNNABLE`, naming the exit code and
  the first stderr line, and `doctor` exits 1: a missing interpreter (exit 127) and a command with backslash paths
  under bash. The base engine read the same install as healthy, exit 0.
- [ ] AC-UX-24 - a hook that does not answer within the probe timeout (`HOOK_PROBE_TIMEOUT`, 20 s) is NOT RUNNABLE,
  `timed out`, exit 1: the hook and what it started are killed and `doctor` is back within the timeout, not when
  the hook would have ended.
- [ ] AC-UX-25 - the probe is harmless: the payload is a `Read` PreToolUse call on a file inside the probe's cwd, the
  cwd is a fresh temp directory (not the project) removed afterwards, and doctor runs only a plain
  `[interpreter] <script>` naming a guard under `~/.claude/hooks` or the kit's `hooks/`: a registered command with
  a shell operator, with extra arguments (`-c`), with a script elsewhere or a relative path is reported `not
  probed` and never run, and a registered command that names no guard is never run.
- [ ] AC-UX-26 - the guards `doctor` probes are exactly the `*.py` files of `uscha-kit/hooks/` (a third hook cannot
  ship unprobed), and each of them, given the probe payload, exits 0, writes nothing to stdout or stderr and leaves
  its cwd empty.

## The Codex skills mirror is gone (2.21.0) - closes on green `AC-UX-nn` smoke assertions

`uscha-kit/skills/` was a byte-identical copy of `uscha-kit/.claude/skills/`, kept because the Codex manifest said
`"skills": "./skills/"`. Codex accepts a plugin component path that starts with `./`, has no `..` component and stays
under the plugin root, with no ban on dot directories, so the manifest points at the canonical tree and the copy is
deleted. The installer copies that tree into `~/.agents/skills` (ADR-088; up to 2.30.0 it staged a plugin). Measured by T202 through the
`.mirror-cases.json` sidecar; `AC-01` is rewritten above.

- [ ] AC-UX-30 - no file is tracked under `uscha-kit/skills/` and the directory does not exist. UNMEASURED without git.
- [ ] AC-UX-31 - the shipped Codex manifest's `skills` is `./.claude/skills/`, passes the rules Codex applies (starts
  with `./`, no `..` component, not absolute, resolves under the plugin root), the directory exists and holds the
  `SKILL.md` of every skill.
- [ ] AC-UX-32 - `install --target codex` into a temp HOME puts every skill in `.agents/skills/`, each `SKILL.md` byte-identical
  to the canonical tree, with a marker that carries the kit version and records `codex`, and stages no plugin (ADR-088).
- [ ] AC-UX-33 - `npm pack --dry-run` lists the `SKILL.md` of every skill under `uscha-kit/.claude/skills/` and no path
  under `uscha-kit/skills/`. UNMEASURED without npm.
- [ ] AC-UX-34 - `tools/gen-skill-blocks.py` walks exactly one tree (`uscha-kit/.claude/skills`) and `--check` exits 0
  over the ten regions. UNMEASURED without `tools/`.
- [ ] AC-UX-35 - the path rules are not vacuous: a path with no `./`, one with a `..` component, an absolute one, a
  missing directory, one that climbs out of the root, a non-string and an empty value are all rejected, and
  `./skills/` over a root that holds it is accepted.
- [ ] AC-UX-40 - in the Claude-plugin layout (kit root with `hooks/` and `.claude/skills/uscha-devloop/`, no
  `skills/`) `guard-pr-gate.py` locates the engine and allows a ready `gh pr create` when the gate is green: it does
  not refuse with "engine was not found".
- [ ] AC-UX-41 - in the Codex layout staged up to 2.30.0 (`hooks/` beside `skills/uscha-devloop/`) the guard still locates the
  engine and allows the same call.
- [ ] AC-UX-42 - RED: the guard of commit 65955cc (it looked only at `<root>/skills/`) in the plugin layout refuses
  every ready-for-review PR with "engine was not found". UNMEASURED without git or that commit.
- [ ] AC-UX-43 - with the engine in neither tree the guard stays fail-closed ("engine was not found"): the lookup
  is not vacuous.

## The security gate (2.22.0) - closes on green `AC-SEC-nn` smoke assertions

ADR-068, promoted from `docs/security-gate/SPEC.md`. `readiness` could read green over a committed secret or a
fixable critical CVE. The engine now runs the scanners a project declares (`security.scanners`: gitleaks for
secrets, osv-scanner for dependencies), witnesses the report each run leaves, and reads the verdict from the
report's content. Measured by T204 through the `.security-cases.json` sidecar with fixtures shaped like the
upstream reports and stub scanners; the real gitleaks and osv-scanner are not run by the suite.

- [ ] AC-SEC-01 - `security-scan` runs the declared commands and records the witnessed result with the tree stamp;
  a report that was not born of that run (absent before and present after, or changed by its own stat) does not
  count; the declared block is validated like every other config key and the engine-owned report is deleted.
- [ ] AC-SEC-02 - a secret found on the branch blocks `pr-gate` in `advisory` and in `gate` mode; in `gate` mode it
  also blocks `check-terminado`. (INV-SECRET-02)
- [ ] AC-SEC-03 - a critical or high CVE with a fix blocks in `gate` and advises in `advisory`; without a fix, or of
  medium or low severity, it advises in every mode.
- [ ] AC-SEC-04 - a finding whose severity or fix availability the report does not carry is UNMEASURED with a
  named reason, never counted as fixable or as safe.
- [ ] AC-SEC-05 - a declared scanner not installed, timing out, exiting unexpectedly, leaving an invalid SARIF or
  JSON, or osv-scanner's exit 128 leaves the gate UNMEASURED, never green.
- [ ] AC-SEC-06 - a change to the tree or to a dependency manifest or lockfile after the scan makes the result
  stale, and stale reads UNMEASURED.
- [ ] AC-SEC-07 - exceptions: a valid entry silences its fingerprint until it expires; an expired one blocks
  again; an `origin: agent` entry (or one with no `origin`) without a `confirmed` marker does not count; SARIF
  `suppressions` and `gitleaks:allow` comments do not count.
- [ ] AC-SEC-08 - the text of a seeded secret appears nowhere in the ledger, stdout, stderr or any file the engine
  writes. (INV-SECRET-01)
- [ ] AC-SEC-09 - the gitleaks fingerprint (rule id, path, salted scrypt hash of the secret, AC-SEC-16) is stable
  across two scans of the same finding; the osv-scanner fingerprint is the hash of the inputs of its
  `primaryLocationLineHash`.
- [ ] AC-SEC-10 - a project that declares no scanner sees one added readiness line ("security: not declared") and
  no other change, exit code unchanged.
- [ ] AC-SEC-11 - `doctor` and `qa-tools-check` report a declared scanner that is not installed; `init` proposes
  declaring gitleaks and osv-scanner without activating or installing anything.
- [ ] AC-SEC-12 - README, REFERENCE and the devloop SKILL describe what the engine does (repo rule 2).

The security review (ADR-068 amendment of 2026-11-30), measured by T205 through the `.security2-cases.json` sidecar:

- [ ] AC-SEC-13 - a SARIF scanner that exits 1 and reports no finding is UNMEASURED ("a scan error"), as is a SARIF
  whose invocation says `executionSuccessful: false` (its findings still count); a clean exit 0 is clean.
- [ ] AC-SEC-14 - the tree stamp skips only the exact files the engine owns (the ledger, its footprint beside it,
  the profiler's two files under the ledger folder's `.uscha`, the exceptions file); a secret under `any/.uscha/x`
  or in a file named like a ledger footprint in a subfolder makes the scan stale (AC-SEC-22 makes "exact" exact).
- [ ] AC-SEC-15 - a declared command that runs gitleaks without `--ignore-gitleaks-allow` is UNMEASURED with that
  reason; `install-uscha init` proposes both gitleaks commands with the flag.
- [ ] AC-SEC-16 - the secret fingerprint is `sha256(rule, path, scrypt(secret, project salt))`; the salt and the kdf
  live in the exceptions file and only `security-scan` creates them; a read never writes; the kdf the file names is
  the kdf used, an unknown one reads UNMEASURED; an unreadable file is never overwritten. (INV-SECRET-01)
- [ ] AC-SEC-17 - the scanner's report lives under `<ledger folder>/.uscha/sec-tmp-<pid>-*` (the directory ignores
  itself), is removed in `finally`, and a leftover whose owner is dead or that is older than the timeout is swept by
  the next scan.
- [ ] AC-SEC-18 - with any scanner declared, `pr-gate` and the guard block in every mode while the scan is stale or
  absent ("security scan stale/absent: run security-scan"); an uninstalled or failing scanner on a fresh scan blocks
  in `gate` mode only.
- [ ] AC-SEC-19 - the security configuration changed on the branch (the `security` block against the base, the
  exceptions file, `.gitleaksignore`, `.gitleaks.toml`, `.osv-scanner.toml` / `osv-scanner.toml`) is listed in `pr-gate` (JSON
  `security.changed_on_branch`) and in the guard's message, never blocking; an unknown base is said, not guessed;
  removing the declaration is listed. (INV-SECRET-02)
- [ ] AC-SEC-20 - an exception counts for at most 90 days from `accepted_on` (mandatory, AC-SEC-26) and the output says
  so; every valid exception silencing a finding is listed in `pr-gate` and `readiness`; a missing `origin` is an
  agent's unless `confirmed` is present. (INV-SECRET-02)
- [ ] AC-SEC-21 - the constitution, the ADR, the SPEC, REFERENCE, the SKILL and the changelog claim exactly what the
  code does: a visible, named trace and not a prevention, a marker and not proof, a draft PR not gated.

The second adversarial review (ADR-068 amendment of 2026-11-30), measured by T206 through the `.security3-cases.json`
sidecar:

- [ ] AC-SEC-22 - a file in the ledger folder is not the tree under scan only when its name is exactly one the engine
  writes (`<ledger>.lock`, `<ledger>.<8 random [a-z0-9_]>.tmp`,
  `<ledger>.recovery-<command>-<UTC stamp>-<pid>.json`) and git does not track it: a tracked file with such a name,
  or any other name, holding a secret makes the scan stale (a tracked lock that is byte for byte what the
  engine writes, AC-SEC-30, is the one exception).
- [ ] AC-SEC-23 - the ledger is hashed without its engine-written fields; a secret added to the rest of it stales the
  scan (committed or not) and a `security-scan` followed by `readiness`, `doctor`, `check-terminado` or `pr-gate`
  does not stale itself.
- [ ] AC-SEC-24 - the exceptions file is hashed without `salt`, `kdf` (in the shape the engine writes, AC-SEC-29)
  and the known fields of its entries; an unknown
  top-level field or an unknown entry field holding a secret stales the scan, editing an entry does not.
- [ ] AC-SEC-25 - the secrets of the previous record stay while no SARIF scanner measured on the fresh scan,
  whatever the scanners are called, and a scanner that did not measure keeps its own findings; a measured secret scan
  clears them; an osv scan clears nothing.
- [ ] AC-SEC-26 - `accepted_on` is mandatory on an exception: an entry without it does not count and is listed as
  ignored with the field named; the 90-day cap counts from it.
- [ ] AC-SEC-27 - an unwritable `.uscha` makes the scanner UNMEASURED and leaves nothing in the system temp; the slow
  hash of the secrets is bounded by the scanner's timeout; the limits that remain (unsalted fingerprints from an
  unreadable exceptions file, the local `main` as a base, the known fields of an entry not hashed) are written down.

The third adversarial review (ADR-068 amendment of 2026-11-30), measured by T207 through the
`.security4-cases.json` sidecar:

- [ ] AC-SEC-28 - the ledger fields the stamp does not hash (`security_scans`, `updated_at`, `integrity`, `measured`,
  `readiness_history`) are validated by SHAPE, not ignored: known keys only, a type and a bound for every value,
  closed lists for the enums, `_now()` timestamps, 64-hex digests. A field out of shape stays in the hash, so foreign
  text there (a string in `readiness_history`, an extra key in `measured` or in a scan record, a free `updated_at`, a
  reason past its bound) stales the scan, committed or not; what the engine writes (`readiness --record`, rescans
  with findings of both kinds) keeps it current. Bounded free-text leaves of the engine's own records stay a limit.
- [ ] AC-SEC-29 - in the exceptions file `salt` and `kdf` are left out of the hash only in the shape the engine
  writes: `salt` 32 lowercase hex characters, `kdf` one of the two names it knows; any other value stales the scan.
- [ ] AC-SEC-30 - a tracked lock is exempt only when it is byte for byte what the engine writes (`{"pid": N,
  "command": C, "since": T}`, at most one newline, N below 2^32 with no leading zero, C a subcommand of the parser,
  T `YYYY-MM-DDTHH:MM:SS+00:00` and a real date) or empty; any other byte makes it count.
- [ ] AC-SEC-31 - REFERENCE, the ADR, the SPEC, ACCEPTANCE and the changelog say exactly that, including the limits
  that remain: the bounded free-text leaves of the engine's records and the known fields of an exception entry.
- [ ] AC-SEC-32 - the footprint skip is anchored in every caller (2.25.3, the B2 class of ADR-068): the origin dirt check, the small-change file
  count, the seal's dirt check and the slice path check call `_footprint_in`, which excuses a lock, a tmp or a recovery file only in the
  directories a ledger lives in (and the exact `.uscha` state there); `sub/QA-LEDGER.json.lock`, `any/.uscha/x.py` and
  `QA-LEDGER.json.evil.tmp` count; the unanchored `_is_ledger_footprint` no longer exists.

## The golden guard reads paths, not text (2.22.0, smoke T208)

`uscha-kit/hooks/block-approved-writes.py` (INV-GOLDEN-01) decides on the FILE PATH a call names. Code that merely
mentions the golden suffix is not a golden. Best-effort, as before: an indirect write still gets through.

- [ ] AC-GG-01 - Write, Edit, MultiEdit and Agent/Task calls whose content, `old_string`, `new_string` or prompt mention
  the golden suffix (an enum constant, a lowercase mention) are allowed when their path argument is not a golden.
- [ ] AC-GG-02 - Write, Edit, MultiEdit and NotebookEdit naming a golden path (basename ending in the suffix, with or
  without extensions, any case) in `file_path` / `notebook_path` are blocked; a NotebookEdit of an ordinary notebook is not. (INV-GOLDEN-01)
- [ ] AC-GG-03 - in Bash the suffix is a PATH token: `cp`/`mv`/redirect onto a golden path (quoted, globbed, with a
  directory, any case) is blocked; `cat`/`diff` of a golden and an enum constant in written code
  (`echo PaymentState.APPROVED > Foo.java`, followed by `;` or `)`) are allowed. (INV-GOLDEN-01)
- [ ] AC-GG-04 - an unknown tool is judged on path-like keys only (a path, a list of paths, a nested `destination`) and a
  free-text key never blocks it; Read is allowed; a malformed or non-object payload is blocked (fail-closed).
- [ ] AC-GG-05 - `install --target claude` removes a legacy `block-approved-writes.ps1` PreToolUse registration,
  keeps foreign hooks and the single `.py` registration, reports `remove-legacy-hook`, and `--dry-run` plans it
  without touching settings.
- [ ] AC-GG-06 - `doctor` reports `legacy_hook_registered: true` (JSON; the key is absent on a clean target) and names the legacy file (text) while one is
  registered, never marks it in a clean install, and a clean install stays healthy.
- [ ] AC-GG-07 - the hook docstring, REFERENCE, the constitution and the changelog state the path-not-text rule
  (reads the repo root: UNMEASURED from an extracted kit).

## The method guard (2.23.0) - closes on green `AC-MG-nn` smoke assertions (T209, T211)

ADR-069. Drift from the method is measured by the engine (`drift`), a turn cannot end over blocking drift (the `Stop`
hook), and leaving the method is a recorded act a human confirms (`method-exit`, `method-resume`). Narrative spec:
`docs/method-guard/SPEC.md`; model: `docs/method-guard/models/`. The block is text-based and best-effort, like the other
guards: it makes the silent exit a deliberate, visible one; it is not a sandbox.

- [ ] AC-MG-01 - code changed after the last witnessed `test-run` is blocking drift (any tracked file, or untracked and
  not ignored, whose content differs from the run's tree stamp; a commit of exactly the tested tree is not a change); a
  change to Markdown, to the method's artifacts or to a `method_guard.ignore` path alone is not; with no witnessed run,
  code on the branch against its base is. (INV-METHOD-01)
- [ ] AC-MG-02 - a commit on the branch after the last recorded review is blocking drift when it changed what the
  review looked at (a docs-only commit leaves the review current); a branch with reviewable commits and no review
  recorded is blocking drift.
- [ ] AC-MG-03 - signals 3, 4 and 5 (code on the branch while ACCEPTANCE stood still or tests carry no `acNN` tag;
  `origin: agent` decisions no human confirmed; five commits without a seal) advise and never block, and a turn with
  only advice ends.
- [ ] AC-MG-04 - the `Stop` hook blocks the first attempt to end a turn with blocking drift and no confirmed exit,
  naming what is missing (a replay of the field failure: code changed, no test-run, no review); a second attempt in the
  same turn passes and records exactly one `drift_ignored`, shown by `readiness` until the seal; a second attempt after
  the gap was closed records nothing; documents-only turns, `advisory` and `off` are not blocked. (INV-METHOD-01)
- [ ] AC-MG-05 - an exit requested by the agent suspends nothing until a human confirms it; a confirmed exit suspends
  the turn-close block (and the pass records no `drift_ignored`); an exit older than `exit_ttl_h` (default 8, from the
  request) suspends nothing and cannot be confirmed. (INV-METHOD-01)
- [ ] AC-MG-06 - the PreToolUse hook blocks the agent's shell tool from running `method-exit --confirm` and
  `method-exit` with a `--requested-by` other than `agent` (prefixes, `=` forms, quoted and wrapped commands, a
  variable value); `--requested-by agent` and unrelated commands pass; the engine refuses the same acts in a known
  agent shell; a human's exit is in force at once and its TTL counts from the request. (INV-METHOD-01)
- [ ] AC-MG-07 - with a confirmed exit in force, `pr-gate` (apart from its `method_guard` key) and `check-terminado`
  answer exactly as without it; `method-resume` ends the exit, lists the drift accumulated while it was open, and the
  block applies again.
- [ ] AC-MG-08 - `OFF-METHOD` (reason, who asked, since when) shows in `readiness` (text and JSON), in `drift` and in
  the PR guard's message; a branch that lowered `method_guard.mode` against its base shows there too, and a mode the
  base already had does not (AC-MG-13 and AC-MG-14 carry the rest of the block's visibility).
- [ ] AC-MG-09 - with no ledger the hook allows; when the engine fails (a `method_guard` block that cannot be read, a
  missing engine) the hook blocks once and then passes, recording `guard_error`; an unreadable payload never traps the
  agent; `doctor` reports `method_guard: advisory` on the targets without a blocking hook and leaves a healthy
  Claude target's JSON shape alone.
- [ ] AC-MG-10 - the drift read is bounded by what it launches, not by a clock: git processes only (a ceiling on
  their number), no test command and no scanner, and a generous wall-time net on a 150-file repo with a test-run and a
  review recorded. The gate is the git-launch ceiling (16; 12 observed) and the 3000 ms in-process net; the observed
  time is about 0.3 s in-process, 0.5 s for the process and 0.55 s for the Stop hook on a quiet Windows box (the owner saw
  about 0.8 s), a measurement and not a promise.
- [ ] AC-MG-11 - the model is green at its `ci` tier (`python tools/model-check.py check`: 0 findings), its vacuity
  configs break, and every counterexample config names the AC-MG case that replays it.
- [ ] AC-MG-12 - INV-METHOD-01 is in `CONSTITUTION.md` as enforced; README, REFERENCE, the devloop SKILL, the
  `uscha-status` skill and the changelog say what the engine does (repo rule 2); `hooks.json` and the installer register
  the Stop hook and keep the PreToolUse guard.
- [ ] AC-MG-13 - `method_guard.ignore` is not an invisible kill switch: a change to ANY key of the `method_guard` block
  against the base branch (`ignore`, `exit_ttl_h`, `mode`) is listed as `config_changed` in `drift --json` and as a
  `method_guard.<key> changed on this branch` line in `readiness` (text and JSON), `pr-gate` and the PR guard's message;
  a block the base already had, or an equal one, lists nothing, and a project with no block keeps its payload.
- [ ] AC-MG-14 - `drift --json` carries `mode_lowered` in every mode (`off` included); a `method_guard.mode` that is not
  `block` is a visible line (`mode_notice`) in `readiness`, `drift`, `pr-gate` and the PR guard's message wherever the base
  stands, a mode committed straight onto the base branch included; the default says nothing; a block that carries `ignore`
  with no base branch to compare is listed as `base_unknown`, and deleting a block lists nothing; reading the block keeps
  the drift read inside AC-MG-10's git-launch ceiling.
- [ ] AC-MG-15 - a ledger that carries `method_exits` or drift events and no `integrity` key is flagged
  (`integrity_missing` in `readiness` text and JSON, `drift --json`, `pr-gate` and the PR guard's message); an intact
  ledger, and an older ledger with neither record, are not; the REFERENCE says the checksum is not a secret.
- [ ] AC-MG-16 - the PreToolUse guard also blocks an engine `method-exit` command that removes the agent marker (`env -u`,
  `env -i`, `env --unset`, `unset`, an assignment of `CLAUDECODE` or `CLAUDE_CODE_ENTRYPOINT`) or whose flag the shell
  assembles (a dollar sign or a backtick in any token after the verb); a plain `--requested-by agent` and unrelated
  `env` / `unset` commands pass; the remaining limits (a copied engine, `python -c`, `xargs`) are in
  the hook docstring and the REFERENCE (reads the repo root: UNMEASURED from an extracted kit).
- [ ] AC-MG-19 - what the guard is not watching is always on screen: a non-empty `method_guard.ignore` or a non-default
  `exit_ttl_h` is a base-independent `config_notice` naming the effective values in `readiness` (text and JSON), `drift
  --json`, `pr-gate` and the PR guard's message, an `ignore` committed straight onto the base branch included; the defaults,
  written out or not, say nothing.
- [ ] AC-MG-20 - the PreToolUse guard reads a verb the shell builds as `method-exit` intent: in a segment that runs the
  engine, any later token holding a dollar sign or a backtick (`$M`, `${M:-method}-exit`, `$(echo method-exit)`) is
  scanned for `--confirm` / a `--requested-by` other than `agent`, counts as `method-exit` for marker removal, and is refused
  when it is assembled with another built token; marker removal is read past an option argument (`env -C DIR -u
  CLAUDECODE`) and in PowerShell (`$env:CLAUDECODE=`, `Remove-Item Env:CLAUDECODE`); a lone `$VAR` in another engine verb
  passes; `config_changed.text` is never empty; the REFERENCE names the signal-1 quiet spots that stay limits (reads the repo
  root: UNMEASURED from an extracted kit). Narrowed by AC-MG-21 (2.25.0): the built-verb reading applies at the verb position only.
- [ ] AC-MG-21 - the PreToolUse guard does not refuse a legitimate engine command (2.25.0): a `$` or a backtick in a LATER
  argument of another literal verb (`facts --check $(cat list)`, `facts --check $A $B`, `test-run --repo $REPO`,
  `--cwd . facts ... $(...)`, the `uscha` word too) passes, in the function and through the real hook process. A built
  token counts as `method-exit` intent only at the verb position (the first token after the engine word that is not an
  option nor the value of a value-taking option -- `--ledger`, `--cwd`, `--repo`, `--config`; a bare flag such as `--json` does
  not hide the verb, AC-MG-24), or when the literal verb is human-only.
- [ ] AC-MG-22 - every form AC-MG-06, -16 and -20 blocked stays blocked after AC-MG-21 (a literal `method-exit --confirm`,
  `--requested-by` other than `agent`, a reason holding a dollar sign, `$M`, `${M:-method}-exit`, `$(echo method-exit)`,
  a built verb after `--cwd .`, two built tokens, marker removal, `bash -c '...'`), an agent's own `--requested-by agent`
  request passes, and the human-only verbs are ONE constant (`HUMAN_ONLY_VERBS` in `guard-pr-gate.py`): a verb added to it
  gets `--confirm` / `--requested-by` / assembled-flag refusal and nothing else changes.
- [ ] AC-MG-23 - `floor-exception` (ADR-070) is a human-only verb in the PreToolUse guard (2.25.0): the constant names it,
  `--confirm`, a `--requested-by` other than exactly `agent`, a reason holding a dollar sign, a built flag, marker removal and
  `bash -c '...'` forms are refused in the function and through the real hook process, the refusal names the verb, and
  an agent's own `--requested-by agent` request passes.
- [ ] AC-MG-24 - the PreToolUse guard reads the verb position through a bare flag and refuses a built verb (2.25.0, review
  fixes): `qa_ledger.py --json facts --check $(cat list)` and `--ledger L.json facts ...` pass; a built token at the verb
  position of an engine segment (`$V`, `$V --reason x`, `--json $V`, `--ledger L.json $V`, `$(echo method-exit)`) is refused
  even with no `--confirm` / `--requested-by`. Only an option that takes a value (`--ledger`, `--cwd`, `--repo`, `--config`)
  consumes the next token.

- [ ] AC-MG-25 - signal 2 excuses what the quality floor excuses (2.25.3, ADR-069 amendment of 2026-12-03): after a review, a ritual
  commit X that rewrites the recorded version surfaces (`release-bump`) and a ledger-only commit X+1 leave `commit-after-review` quiet,
  while a recorded path edited after its record, a code edit and a new tracked file still raise it. The floor is read only when the review's
  own comparison already found a difference.
- [ ] AC-MG-26 - the untracked walk prunes a tool cache that ignores itself ONLY when it holds exactly what the tool writes (2.25.3, ADR-070 amendment of
  2026-12-03, inverted in round 2): a real `.mypy_cache` (`.gitignore`, `CACHEDIR.TAG`, a version directory of `.db`/`.json` files), `.pytest_cache`
  (`README.md`, `v/cache/{lastfailed,nodeids,stepwise}`; one nested below a directory) and `.ruff_cache` (`<version>/` of hex-named files) are not changed code. The same
  layout plus ONE entry the tool does not write -- an extensionless shebang file, `.pth`, `.html`, `Dockerfile`, `.mts`, `.py`, `.pyc`, a top-level `.json`,
  an unknown name in `v/cache`, a non-hex name or a sub-directory under the ruff version -- keeps the whole cache counted (each asserted in the exact
  listing and in signal 1); so do `.tox`, `.nox` and `.hypothesis`, a cache whose `.gitignore` holds another or an extra rule or is missing, and a self-hiding `*`
  in `src/`; a COMMITTED nested `.gitignore` is still honoured. The prune walks share ONE pool of their own per listing (sized `_UNTRACKED_CAP`, never charged to the main budget): two caches that each fit and not together leave one refused, a pruned cache plus files over the main cap stays measured, a refused cache is charged to the main budget once and refunds the pool (a legitimate cache after it is still pruned), and a cache nested in a refused one is listed with it, not pruned on its own. The cache directory must be a plain directory and its `.gitignore` exactly `*` as bytes (a NEL or a no-break space is not `*`); `missing_stubs` is a plain file at the top of `.mypy_cache` only (inside a version directory it counts), and so is mypy's `.worker_options.<8 lower-case hex>.data` (2.26.0; an upper-case or other-length id, a suffix, a version directory or another tool's cache counts). Also measured (2.26.0): the nested cache inside a refused one is listed once per directory (an `os.scandir` spy), a pool OVERRUN leaves the pool spent (the small legitimate cache after it is counted) while a plain refusal gives it back, and a case variant of a layout name counts. Layouts: `uscha-kit/REFERENCE.md`.
- [ ] AC-MG-28 - a SYMLINK keeps a tool cache counted (2.25.3, rounds 2-3): one replacing a layout directory (whose target holds a valid layout), one taking a
  name the layout allows (`3.13/x.json`, `v/cache/lastfailed`, a hex name), a cache whose `.gitignore` is a symlink to a `*` file (a regular one is the control that
  prunes), and the cache directory itself a symlink. UNMEASURED, with the reason, where a symlink cannot be made.
- [ ] AC-MG-29 - a Windows JUNCTION (`mklink /J`, a reparse point `is_symlink()` does not see before Python 3.12) keeps a tool cache counted: replacing a layout directory
  in each of the three caches, and as the cache directory itself. Measured on Windows; UNMEASURED off Windows (no junctions there).
- [ ] AC-MG-27 - the committed `.gitignore` keeps hiding `.claude/worktrees/` (2.25.3): an untracked file in an agent worktree there does not read
  as changed code under the repo's own committed rules, and the same project without that line shows it (the teeth). UNMEASURED from an extracted kit.
- [ ] AC-MG-17 - signal 1 does not use the engine's shared skip list: code under `bin`, `out`, `build`, `vendor`,
  `generated`, `testdata` and `coverage` counts, tracked or untracked and not ignored; a git-ignored directory, Markdown
  and a `method_guard.ignore` path still do not.
- [ ] AC-MG-18 - SPEC, ACCEPTANCE, REFERENCE, the changelog and ADR-069 state what the performance gate measures (the
  git-launch ceiling, the wall net, the observed end-to-end time) and no longer promise a fixed time; ADR-069 carries the
  dated amendment of 2026-12-01; the REFERENCE names `config_changed`, `mode_notice` and `integrity_missing` (reads the
  repo root: UNMEASURED from an extracted kit).

## The quality floor (2.25.0) - closes on green `AC-QF-nn` smoke assertions (T212)

ADR-070. Per loop nothing changes (`review_tiers`, `qa_tools_order` and the profile decide what runs per pass). At
COMPLETION -- `readiness` READY, a `check-terminado` seal, `pr-gate` pr-ready -- the engine's floor applies: a real pass of
`code-review`, `judgment-day` and `improve` over the final code, green tests on it, no active cap. Narrative spec:
`docs/quality-floor/SPEC.md`; model: `docs/quality-floor/models/`. The floor raises the cost of a fake report, not its
possibility: the hashed report a human can open is the check out of the agent's reach.

- [ ] AC-QF-01 - no READY, no seal and no pr-ready without a real pass (witnessed, with a `--findings` report born in the
  review window; ATTESTED, not proven, and the report check is SHAPE-ONLY -- AC-QF-21 names its minimal structure) of each of code-review, judgment-day and improve, and of any tool the project added to `qa_tools_order`,
  over the final code; a commit that changes any tracked or new file except Markdown (the acceptance file only when it is Markdown), `docs/adr/`,
  the ledger and the reports `test-run` wrote (with the narrow carve-outs of AC-QF-23) invalidates a pass -- `uscha.config.json`
  counts as code (AC-QF-30) -- by the floor's own definition, which
  `method_guard.ignore` does not change (an ignore of `**` leaves it whole); a profile-A project is held to the same floor
  at completion, and `readiness` names the reason (`completion gate: judgment-day never ran on the final tree`). (INV-QUALITY-01)
- [ ] AC-QF-02 - neither the config (a one-tool `qa_tools_order`, a `quick` tier) nor a flag (`--tools-per-cycle`) lowers
  the floor; an exception to it (`floor-exception`) counts only when a human confirmed it from their own terminal (a request
  by the agent counts for nothing, and the engine refuses to request or confirm in a human's name from an agent's shell) or
  was requested by a human (in force at once); it covers ONE tool; a later code commit invalidates it like a pass; it shows
  in `readiness`. The PreToolUse guard's own rule for the verb is not part of this criterion. (INV-QUALITY-01)
- [ ] AC-QF-03 - a pass without `--findings`, with a report that was already in `.uscha/reviews/` unchanged when
  `review-start` ran, that lives elsewhere, that is empty or that is byte-identical to another pass's does not count at
  completion; a report born inside the window does, and its hash is stored on the step.
- [ ] AC-QF-04 - `readiness` (text, and `--json --verbose`) shows each tool of the floor as MEASURED (an installed, hashed skill) or
  ASSUMED (a harness command such as `/code-review`, or a declared-external tool).
- [ ] AC-QF-05 - `log-step --tests-passed` refuses any value other than `true` or `false`; once a `test-run` is witnessed
  the step records the run's verdict (a claim of green over a red run is recorded red) and the completion reads the last
  witnessed run, never the claim.
- [ ] AC-QF-06 - `tools_per_cycle` is the config frozen in the ledger (`defaults.tools_per_cycle`, else 3); the
  `--tools-per-cycle` flag does not change it.
- [ ] AC-QF-07 - `check-terminado` does not seal with failing tests in the snapshot or a red last test-run, with an active
  readiness cap, or without the floor: SEALED means intact, fresh and green; READY and pr-ready likewise need the last
  witnessed `test-run` green on the final code.
- [ ] AC-QF-08 - at completion a declared corpus never run (`corpus-run`) and unconfirmed `origin: agent` items block
  READY, the seal and pr-ready; a confirmed item does not.
- [ ] AC-QF-09 - the verdict reads `READY · N advisories open`, never a bare READY over open advisories (a bare `READY`
  when there are none); the operability line is measured on each `readiness`, not read from the note a past `operability`
  run stored.
- [ ] AC-QF-10 - deferred findings are counted distinct: passes that name `--deferred-ids` contribute a set, passes without
  ids contribute only their largest count (a lower bound, said so in `by_tool.deferred_basis`), never a sum; ids that do not
  match `--deferred` are refused.
- [ ] AC-QF-11 - `uscha init` writes `method_guard.ignore: ["docs/**"]` (visible through the 2.23 `config_notice`) and the
  explicit `qa_tools_order: ["code-review", "judgment-day", "improve"]`, and a second `init` is unchanged; the discovery
  skill (per ADR) and the devloop skill (at start) ask the model question when the project declares `model_check.from_adr`.
- [ ] AC-QF-12 - the model is green at its `ci` tier, its vacuity config breaks and every tooth names the AC-QF case that
  replays it (`python tools/model-check.py check`: 0 findings); INV-QUALITY-01 is in `CONSTITUTION.md` as enforced; the
  devloop SKILL says exactly what the engine does (the order is the config's, `init` proposes it, profile A passes the
  floor at completion -- no engine default order is promised) (reads the repo root: UNMEASURED from an extracted kit).
- [ ] AC-QF-13 - a pass is compared by content, not by commit (ADR-070 amendment of 2026-12-01): committing exactly the tree
  the passes reviewed (uncommitted when they ran) keeps all three, an empty commit keeps them, one changed byte of code drops
  them.
- [ ] AC-QF-14 - the release ritual's bump does not drop a pass: in the paths a recorded release names (AC-QF-19), the
  top-level `"version"` value of a JSON file, a one-line `VERSION` and a regenerated `SYSTEM-FACTS.json` (same top-level keys, with its `_derivation`) are not a code
  change; a version bump with another key changed, a second line in `VERSION`, a facts file without its derivation, a JSON edit
  beside the version, and code beside the bump each still drop the passes.
- [ ] AC-QF-15 - a rewrite of the claim tokens `facts --write` writes does not drop a pass, for a committed page and for one
  that was uncommitted (with other edits) when the passes ran; a prose edit beside the claim, or a new line carrying a claim,
  drops them.
- [ ] AC-QF-16 - the content comparison reads no file in Python and launches one `git cat-file --batch` at most per command,
  and only when a moved path could be exempt by shape: nothing moved, or a plain code file moved, adds none (readiness: 5
  git launches clean, 12 after the ritual, ceiling 12: it was 10 before round 3 added the one `git ls-files -v` of the index flags and 11
  before round 4 added the one buffered `git cat-file --batch` of the committed `.gitignore` files, AC-QF-56; that read carries `--buffer`
  and is not "the batch read of the old bytes" this criterion counts).
- [ ] AC-QF-17 - end to end through `tools/release.py` on its fixture: three real passes recorded on the reviewed (uncommitted)
  tree, then the ritual's X (bump, regenerated facts, the feature), the witnessed test-run and the record: the ritual seals
  and `check-terminado` exits 0 with exactly those three passes in the ledger.

- [ ] AC-QF-18 - the floor and the green-tests rule fail closed when git cannot be read (ADR-070 amendment of 2026-12-02): with
  `GIT_DIR` pointing nowhere, or `.git` moved away, a pass whose floor stamp carries a commit reads `invalidated` and the tests
  `older` ("git cannot be read now"), never `pass` / `green`; a project that never had git (no stamp carries a commit) keeps its
  note-only pass; `readiness --ledger <abs>` from a directory that is not a git tree resolves the repo from the ledger's
  directory (a code edit after the passes is seen).
- [ ] AC-QF-19 - the release exemption covers exactly the paths a recorded release names and only version-shaped values: after
  `release-bump` (what `tools/release.py` calls in step 2) the top-level `version` of a JSON file (and a marketplace manifest's
  `plugins[].version`), a `VERSION` file of one line (`<semver>` or `<word> <semver>`, the same word on both sides), a regenerated
  `SYSTEM-FACTS.json` and the claim tokens of a recorded claims file are not code; a `VERSION` payload, a non-semver version, a
  lockfile dependency pin (listed or not), a toolkit install URL, a nested-directory `SYSTEM-FACTS.json`, a bump with no
  recorded release, a recorded JSON with another key changed and code beside the bump each drop the passes; `release-bump`
  refuses a path that leaves the project.
- [ ] AC-QF-20 - CRLF line endings on the working bytes of a recorded path do not drop a pass (normalised on both sides of the
  masked comparison); a CRLF-only edit of ordinary code does.
- [ ] AC-QF-21 - a real pass is ATTESTED, not proven, and has a minimal structure: a report below 200 bytes, with no counts line
  (`reported: N, gated (BLOCKER+CRITICAL+HIGH): M`), with a counts line that disagrees with the step's `--reported` /
  `--gated-reported`, with N > 0 and fewer finding ids than N, or byte-identical to a file already in `.uscha/reviews/` when the
  review began does not count; a well-formed report does. A step that omits `--reported` does not count either (AC-QF-31). The
  check is SHAPE-ONLY, and the honest limit stays: a determined agent can still write one.
- [ ] AC-QF-22 - the seal's readiness cap check (`_readiness_cap`) runs the child with a timeout and returns a named error for a
  timeout, a launch failure, a crash and unparseable output; a cap that cannot be read makes the seal UNMEASURED (never SEALED);
  `check-terminado` on a seal that already fails spawns no readiness child.
- [ ] AC-QF-23 - the floor's code definition excludes only the `.uscha/` beside the ledger (anchored since round 2: AC-QF-32),
  the one ledger and its lock/tmp/recovery files and `docs/adr/*.md`: `src/.uscha/x.py`, `QA-LEDGER.json.py` and `docs/adr/helper.py`
  are code and drop a pass, `.uscha/reviews/notes.txt` and `docs/adr/ADR-001.md` do not; ADR-069's signal 1 reads the same function
  (`_mg_is_code`).
- [ ] AC-QF-24 - the default `readiness --json` (no `--verbose`) carries `verdict` whenever it differs from `status` (`READY . N advisories open` over an open
  advisory) and nothing when it would only repeat it, so the shape the human-approved entry golden pins is unchanged (the golden is not touched);
  `--verbose` always carries it.
- [ ] AC-QF-25 - a failed removal of the security scan's temp directory is named on stderr; `_rmtree_robust` removes a tree under
  a read-only directory (chmod of the parent) and never chmods through a symlink; the suite root is made by `mkdtemp` (an
  unpredictable name, mode 0700) under a base directory that is a plain directory owned by this user, and a base owned by
  another user is refused.
- [ ] AC-QF-26 - git launches, counted as processes of the whole tree through `GIT_TRACE2_EVENT`, stay at or under their
  ceilings: `readiness` 7, `pr-gate` 8, `check-terminado` 10 (measured 5, 6, 8 with three real passes before round 3, 6, 7, 9 after
  the one `git ls-files -v` of the index flags, AC-QF-40, and 7, 8, 10 after round 4's one `git cat-file --batch` of the committed
  `.gitignore` files, AC-QF-56; 9 before the cap child skipped the floor), and 6 for a `check-terminado` that
  already fails (measured 4 before round 3, 5 after, 6 after round 4: the child is not spawned). Moved by exactly that launch, named in
  CHANGELOG-2.25.0 and ADR-070 (round 4).

## The quality floor after the second real passes (2.25.0) - closes on green `AC-QF-nn` smoke assertions (T219)

ADR-070 amendment of 2026-12-02 (round 2). The second `code-review`, `judgment-day` and `improve` over the round-1 fixes found
that the ritual record could excuse more than the ritual wrote, that the config still counted as a method artifact, and a few
narrow holes. Own sidecar `.quality-floor4-cases.json`; throw-away repos under an isolated HOME.

- [ ] AC-QF-27 - `release-bump` accepts only the shapes the mask is written for: a claims path is a document (`.md .html .htm .tex
  .txt`), or a JSON manifest that is also a version path; a version path is a `VERSION` file or a JSON file; the facts path is
  the derived `SYSTEM-FACTS.json` at the project root. A script, a workflow, a source file and a nested facts file are refused
  (exit 2, nothing written) and, committed after three passes, drop them: a toolkit install URL (`install.sh`), a CI action pin, a
  claim token in `a.py`, a nested facts file and a CRLF-only change of a script. The kit-version claim pattern needs a word
  boundary: `xv1.0.0` -> `xv9.9.9` in a recorded page is not a version claim and drops the passes.
- [ ] AC-QF-28 - a record is bound to the release step that took it: it carries the commit it was taken at (`head`) and the git blob
  of each recorded path as the ritual left it (`blobs`), and a path is excused only while its content is still exactly those
  bytes: a claim token or a version value edited AFTER the record drops the passes. One record per release (a second call for
  the same version replaces the first and keeps its id), ids stay unique, and the list keeps the last 16.
- [ ] AC-QF-29 - while a record excuses at least one path, `readiness` prints `--- release excuse: RB-n (release X, taken at <head>)
  ... N path(s)` and `completion.excused` lists it; with no record, or a record that excuses nothing, neither appears.
  `release-bump` also writes a `release_bump` event in the ledger.
- [ ] AC-QF-30 - `uscha.config.json` counts as code for the floor and for ADR-069's signal 1 (one predicate): swapping the test command
  after the passes drops them and the tests no longer read green; `acceptance_file` is excused only when it is Markdown (`a.py`
  then an edit of `a.py` drops them); the ritual's own bump of the top-level `version` of the config, recorded, keeps them, and
  hides nothing else in the same file. A `test-run` carries the floor's stamp (`floor_tree`), so a config that was untracked when the
  run began (a fresh `init`) leaves the tests green and raises no signal-1 drift; a committed test-command swap after the run is
  named by `drift --json` signal 1 (the same predicate, end to end).
- [ ] AC-QF-31 - a `log-step` that omits `--reported` is recorded but never counts as a real pass at completion (its
  `findings_problem` says so); an explicit `--reported 0 --gated-reported 0` does. AC-QF-01 and AC-QF-21, REFERENCE, SPEC and the
  devloop SKILL state that the report check is shape-only (attested, not proven).
- [ ] AC-QF-32 - the footprint carve-outs are anchored: with the ledger at `tools/QA-LEDGER.json`, `tools/QA-LEDGER.json.lock`, its
  tmp and its recovery file (exact names), `tools/.uscha/reviews/<name>.md` (one level deep; narrowed in round 3, AC-QF-45) and
  `tools/.uscha/profile.jsonl(.1)` are not code;
  `QA-LEDGER.json.recovery-x.py`, `QA-LEDGER.json.lock.py`, a file named `QA-LEDGER.json` in any other directory, a `.uscha/` that is
  not beside the ledger and anything under the ledger's `.uscha/` other than `reviews/*.md`, the profiler log and (round 3) the
  scan's own `sec-tmp-<pid>-<8 random>/report.json` are code. The ledger's tmp is exactly `tempfile.mkstemp`'s 8 characters
  of `[a-z0-9_]` (round 3, AC-QF-43).
- [ ] AC-QF-33 - the seal's cap-only readiness is a hidden internal flag (`--cap-only`, not in `--help`), never an environment
  variable: an exported `USCHA_READINESS_CAP_ONLY=1` leaves `readiness --json` whole; the cap child is launched with the flag and
  without the variable and answers `(None, None)` on a clean project.
- [ ] AC-QF-34 - the cap child's timeout is `defaults.readiness_cap_timeout_s` of the frozen config when it is a whole number of
  seconds >= 1 (at most 3600), else 120; a timeout is still UNMEASURED (never SEALED) and its reason names the setting; the setting
  is documented in REFERENCE and the SPEC.
- [ ] AC-QF-35 - `tools/release.py` step 3 refuses when `git reset -- QA-LEDGER.json` fails or the ledger is still staged afterwards
  (the record would ship in X); a clean reset proceeds.

## The quality floor after the third real passes (2.25.0) - closes on green `AC-QF-nn` smoke assertions (T220)

ADR-070 amendment of 2026-12-02 (round 3). The third `code-review`, `judgment-day` and `improve` over the round-2 fixes found one
gating hole (git's index flags and excludes hide a change from `git status`) and a handful of narrow ones. Own sidecar
`.quality-floor5-cases.json`; throw-away repos under an isolated HOME. The git-launch ceilings of AC-QF-26 do not move.

- [ ] AC-QF-36 - the floor and ADR-069's signal 1 read the index flags: after the three passes, an `os.system` edit (or a deletion) of a
  file marked `git update-index --skip-worktree` drops the passes and `drift --json` names it under signal 1 (`git status` and
  `git diff` skip such a file).
- [ ] AC-QF-37 - the same for `--assume-unchanged`: a test-command swap in an assume-unchanged `uscha.config.json` drops the passes, the
  tests stop reading green and signal 1 blocks; a same-size edit with the old mtime restored in an assume-unchanged file is seen too
  (the bytes are hashed from the file, never taken from the index's stat cache).
- [ ] AC-QF-38 - (amended by round 4, AC-QF-49: since then EVERY untracked file the committed `.gitignore` does not hide counts, so local
  junk named in `info/exclude` counts too, and the `info/exclude` file is no longer located) a SOURCE-like new file hidden only by
  `.git/info/exclude` (the engine's `_src_relevant` set) drops the passes and raises
  signal 1; local non-source junk named there (`local.env`, `*.swp`) and a path hidden by the repo's committed `.gitignore` do not; a
  hidden source file that already existed when the run and the passes began does not move them and an edit of it afterwards does; the
  file is found for a linked worktree through the common git dir. A gitignored `node_modules` / `.venv` is never walked into a stamp. A hidden non-source file, an
  untracked `.gitignore` and the user-level excludes file while `info/exclude` holds no pattern are the documented residual.
- [ ] AC-QF-39 - a flag alone is no change (two flagged, unchanged files keep the passes and raise no signal); passes taken over a flagged
  edit hold, and a further edit of the flagged file drops them.
- [ ] AC-QF-40 - git launches of the gates (the whole process tree, `GIT_TRACE2_EVENT`) stay at their ceilings (`readiness` 7, `pr-gate` 8,
  `check-terminado` 10, 6 when it already fails, `drift` 17; measured 7, 8, 10, 6, 11 after round 4, 6, 7, 9, 5, 10 before it) with EXACTLY
  ONE `git ls-files` per command (the flags and, since round 4, the untracked files in the same read, with or without an `info/exclude`
  pattern). Before round 3: 5, 6, 8, 4, 9.
- [ ] AC-QF-41 - a release excuse that is in force counts in the readiness verdict: `READY · 1 advisory open` in the text and the JSON
  (default and `--verbose`), `advisories` carries a `release-excuse` entry, and `completion.excused` names exactly the recorded paths; a
  record that excuses nothing is not counted.
- [ ] AC-QF-42 - a re-record for the SAME version is refused (exit 2, nothing written) when a path's bytes now differ from the first
  record's AND the last review of a tool or the last test-run (their floor stamp) saw it in other bytes: passes, record, edit
  `version` to another semver, record again is refused and drops the passes (with or without a pass in between). A re-record of the
  recorded bytes and one after a `test-run` and new passes over the current bytes are accepted; the first record of a release is
  not a re-record. A byte-changing re-run of the ritual under standing passes is refused (named residual).
- [ ] AC-QF-43 - the ledger's tmp footprint is exactly the 8 characters of `[a-z0-9_]` `tempfile.mkstemp` writes (25 real names are
  non-code); `Evil1.tmp`, an upper-case or 20-character or 7- or 9-character name is code.
- [ ] AC-QF-44 - the release mask refuses a JSON file with a duplicate key (a manifest and the facts file): the value parsing drops can no
  longer change unseen, and a duplicate-key rewrite of a recorded manifest drops the passes.
- [ ] AC-QF-45 - the `.uscha/` carve-out is `reviews/<name>.md` one level deep, the profiler log and the scan's own
  `sec-tmp-<pid>-<8 random>/report.json`: `reviews/evil.py`, `reviews/r.txt`, `reviews/sub/x.py` and a mis-shaped `sec-tmp` path are
  code, and with no `.uscha/.gitignore` the engine's own scan report and a later review stay non-code.
- [ ] AC-QF-46 - an unusable `defaults.readiness_cap_timeout_s` (a string, a float, zero, a negative, a bool) and one clamped above 3600
  are named in `completion.notes` and on a readiness line; a valid one is not reported.
- [ ] AC-QF-47 - the ledger's path is resolved once per caller: the `realpath` calls of the floor and of the drift read are the same
  for 20 and for 200 untracked files (they were 2 per candidate path).
- [ ] AC-QF-48 - ADR-070, the SPEC, REFERENCE and CHANGELOG-2.25.0 state round 3 (the index flags and `info/exclude`), the release record's
  residual (the engine cannot tell the ritual from an agent) and the deferred list.

### Round 4 (the fourth real passes; ADR-070 amendment of 2026-12-02, owner decision A) - smoke T221

The floor, the stamps and ADR-069's signal 1 stop depending on what git is configured to see: one hardened git entry point, the engine's own
listing of untracked files (only a COMMITTED `.gitignore` hides one), one definition of code, hashes of the bytes on disk, sparse-aware stamps.

- [ ] AC-QF-49 - a new source file hidden by a repo-local `core.excludesFile`, by the user-level ignore file, by an untracked
  self-hiding `.gitignore` (`*`) written before the passes, or by a locally modified `.gitignore` drops the passes and raises signal 1;
  the COMMITTED `.gitignore` still hides (a `node_modules`/`.venv` it prunes never enters a stamp and is never walked).
- [ ] AC-QF-50 - an untracked nested git repository is looked into: its files are stamped one by one (never as a directory that reads
  "deleted") and a new file inside it drops the passes.
- [ ] AC-QF-51 - one definition of code for hidden and visible paths: `vendor/`, `build/`, `bin/`, `pytest.ini`, `setup.cfg`, `tox.ini`,
  `data.json`, `x.pth` hidden by `info/exclude` drop the passes and are recorded in the stamp.
- [ ] AC-QF-52 - a clean filter that prints the committed bytes does not hide an edit (hashes are `--no-filters`); committing exactly the
  tested tree under `core.autocrlf=true` moves nothing; a stamp holding a hash this engine cannot reproduce fails closed.
- [ ] AC-QF-53 - sparse checkout: out-of-cone skip-worktree paths are not deleted code, not in a stamp and no drift for signal 1; disabling
  it and restoring the stamped cone keep the passes; narrowing it after a pass drops them (digest of absent paths, `skip_absent`; a partial
  widening also drops them, fails closed, ADR-070 round 5).
- [ ] AC-QF-54 - the git the engine runs does not trust what an agent can write: `GIT_DIR`/`GIT_WORK_TREE` redirected to a clean clone,
  `core.worktree` pointing at one, a replace ref over the stamped commit and `submodule.<n>.ignore=all` over a moved gitlink each leave
  the passes dropped; every launch carries `core.trustctime=true` and `core.checkStat=default` and `status` carries `--ignore-submodules=none`
  (`GIT_TRACE2_EVENT`); on POSIX `trustctime=false` plus a restored mtime hides nothing.
- [ ] AC-QF-55 - the small findings: a deeply nested JSON never raises and is never exempt (JD4R-06); `--findings` accepts only
  `.uscha/reviews/<name>.md` at depth 1 (CR4-01); a record naming a version path whose version value changed since a pass to something
  other than `--version` is refused (JD4R-05); a stamp of another repo is skipped by the re-bless check (CR4-03).
- [ ] AC-QF-56 - git launches (whole tree) stay within the owner's budget of ONE more per read, with exactly one `git ls-files` per command
  and at most one `cat-file` (clean tree, three passes; before = 5fdac22): `readiness` 6 -> 7, `pr-gate` 7 -> 8, `check-terminado` 9 -> 10,
  already failing 5 -> 6, `drift` 10 -> 11, `dashboard` 7 -> 8; dirty `readiness` 10 -> 10, `info/exclude` active 7 -> 7, sparse 7 -> 8.
- [ ] AC-QF-57 - the engine's committed-`.gitignore` matcher lists exactly what `git ls-files -o --exclude-standard` lists over 28 paths
  and 14 rule shapes (anchoring, `**`, negation, classes, escapes, nested files, directories).
- [ ] AC-QF-58 - ADR-070, the SPEC, REFERENCE and CHANGELOG-2.25.0 state round 4: the hardened invocation and what was left out, the
  committed-`.gitignore` rule, `--no-filters`, `core.worktree`, replace refs, the residuals and the moved ceilings.

- [ ] AC-QF-59 - a step stamped red from a failed `test-run` no longer blocks the seal (ADR-070 amendment of 2026-12-04, decision 2.3, round 1): the
  2.25.3 scenario replayed faithfully (a red run on code A, the fix, three review steps logged over the stale red run, a green run on the fixed code B)
  ends `check-terminado` SEALED, readiness has no `tests red` cap, the derived phase reaches `pr-ready` and `converged` reads no `tests not green`
  (one predicate for every reader); an edit after the green run unseals it; `log-step` prints one line naming the run when it STAMPS
  `tests_passed=False` from a run that is not green; a step records `tests_commit` beside `tests_source`.
- [ ] AC-QF-60 - what the green run does NOT supersede, each still red and named: a green run before an edit (the tree moved since), a later red run
  (red, green, red), a red claim over a green run and over a failed one (`tests_claimed_red` is stored, the line is not worded as a stamp), a
  failing snapshot (its own wording with the count), and, on literal ledgers, a step with no run, a legacy step with no `tests_commit` (written before 2.26.0), a gone or latest or green source run, a latest run
  that is not green or has no stamp, another repo's green run; the message names the iteration, the tool, the run and what clears it. A step logged
  after the green run clears the gate.

- [ ] AC-QF-61 - the committed `.gitignore` matcher reads POSIX bracket classes (2.26.0, CR5-02): over `*.py` plus `![[:alpha:]]*.py` and eleven
  more class shapes (`[![:digit:]]`, `[[:upper:][:digit:]]`, `[a-c[:digit:]]`, `[^[:lower:]]`, a leading `]`...) it lists exactly what
  `git ls-files -o --exclude-standard` lists over 31 paths (oracle with `core.ignorecase=false`), and compiling them raises no `FutureWarning`.
  Round 1 (JDA11-01/02/03, CR19-01/03) adds nineteen one-rule directories read the same way: a bracket never matches `/` (`x/a[[:punct:]]b`,
  `src/a[!x]b`, `src/a[^x]b`, `src/a[--0]b` over a nested path, `a/b[0-9]/c`), a backslash inside a bracket makes the next character literal
  (`a[\]]b`, `a[\-x]b`), `[b-a]` is just `b`, an unterminated `[abc` or `[]b` matches nothing, an unknown class matches nothing. Round 2 (JDA12-01, CR20-01) adds nine non-ASCII shapes
  (`a?b`, `a[^x]b`, `a[!x]b`, `a??b`, `a*b` over names with `é`; `?.txt` over `é.txt`; `a[é]b`; `a[à-ÿ]b`; a nested `src/é?/z`): the matcher reads bytes, as wildmatch does.
- [ ] AC-MG-30 - the origin dirt check and the footprint predicate have the pins they lacked (2.26.0, IM9-03/05/11): in a subdirectory of the work tree
  the ledger's own lock is not dirt while another file, and a lock-named file in a directory that is not the ledger's, are; a bare untracked
  `.uscha/` of engine state is footprint, one with a file the engine does not write or a link is not (the link leg is UNMEASURED where no symlink can be
  made); the `.uscha/` walk is bounded by the untracked cap; a ledger with another name is anchored by its own basename in `_footprint_in`.
- [ ] AC-SM-32 - the published claims do not drift back to macOS and the publish receipt says what it leans on (2.26.0, IM6-05): every line of the
  README, CONTRIBUTING, SECURITY, `site/llms.txt` and the two site home pages that names macOS carries its retraction within three lines, no workflow runs
  a `macos-*` runner outside a comment, and `publish.yml` keeps both receipt steps and their lines. UNMEASURED from an extracted kit.

## The suite's temp root (2.25.0) - closes on green `AC-TM-nn` smoke assertions (T216, T217, T222)

A field report: a Windows logon got slower daily because %TEMP% held ~49,000 top-level directories, almost all left behind
by the smoke suite. The suite now makes ONE root, `<system temp>/uscha-suite/<run-id>/`, exports it as `USCHA_SUITE_TMP` and as
`TMPDIR` / `TEMP` / `TMP`, and removes it on EXIT, INT and TERM.

- [ ] AC-TM-01 - a full suite run leaves nothing outside its root: no top-level `uscha-*`, `pf4-*` or `tmp.*` entry appears in
  the system temp during the run (the system temp is listed once before and once after, by name prefix and creation time), and
  the run root is not empty (the redirect reached the children). Measured by T217 at the end of the run; UNMEASURED outside
  `smoke-engine.sh`. One process making `uscha-*` directories at the same moment is the one false positive, and the failure names the directory.
- [ ] AC-TM-02 - the root's helper (`tests/_suite_tmp.py`): the start sweep lists ONE directory (`uscha-suite`) and removes only
  children named exactly as a run id and older than 24 hours (a fresh root, a root 23 hours old, a foreign directory, a short
  name, a file named like a stale root all stay); `start` creates the root under that directory; `stop` removes a root
  holding a nested read-only file, retrying a locked one, and refuses any path that is not a run root of the suite; the
  snapshot lists one directory by prefix.
- [ ] AC-TM-03 - the engine removes the temp directories it makes (model-check's `uscha-tlc-*`, the security scan's report
  folder, the coverage map's `uscha-gc-*`, the clean-room's `uscha-cleanroom-*`) with `_rmtree_robust`, which removes a tree
  holding a read-only file and never raises; no function that makes a temp directory lacks it and no such directory is removed with `ignore_errors=True`.
- [ ] AC-TM-04 - a smoke block run ALONE (`python - <args> < tests/blocks/<block>.py`, outside `smoke-engine.sh`) makes its temp dirs in a root
  of its own (`_suite_tmp.ensure_block_root`, called at `_harness` import and by the blocks that do not import it) and removes it at exit.
  Measured two ways by T222: (1) a static scan over every `tests/blocks/*.py` -- a block that creates temp dirs (`tempfile.*`, `mkdtemp`,
  `mktemp`) imports `_harness` or carries the prelude before its first such call, and the scan flags a mutated copy with the prelude
  removed, moved below a `mkdtemp`, or with the `_harness` import removed; (2) synthetic probes (three on POSIX, two on Windows, where there is no real SIGTERM, plus one fake-bash tooth where a bash resolves) run alone with TEMP / TMP / TMPDIR at an
  empty directory and the suite's markers unset -- one importing `_harness` (tempfile, a child interpreter and bash's `mktemp -d`, run by the full path of the Git Bash the installer resolves (`find_git_bash`; a bare `bash` on Windows is System32's WSL bash) and checked to land inside the probe's temp, `realpath` + `normcase` on both sides; with no usable bash that leg and the tooth are skipped, which makes AC-TM-04 UNMEASURED with that reason (never green), and red on a CI Windows cell, `CI` being read as true only for `1` or `true`; `bash_leg_verdict` and `ci_is_true` are pure and asserted on literal cases), one through the
  no-`_harness` prelude, one SIGTERMed mid-run (POSIX only) -- each leave it empty, and a bare `mkdtemp` in the same environment does land in
  it (the control). Teeth: a fake bash whose `mktemp` prints a path outside the probe's temp turns probe a red, and `find_git_bash` refuses System32's and WindowsApps' bash and accepts Git's, and prefers `CLAUDE_CODE_GIT_BASH_PATH`, the ProgramFiles and the LOCALAPPDATA candidates over a System32 bash on PATH, on literal strings. Inside the suite nothing changes.
- [ ] AC-TM-05 - the block-root cover is for block processes only, and a hard kill is swept (2.25.3): a script that merely imports `_harness`
  (`tools/model-check.py`, the witness helper) makes no `uscha-block-*` root; a block run alone removes `uscha-block-*` directories older than 24 h
  and leaves a fresh one, a file and a foreign or short name; T222 counts the probes it ran and resolves a relative kit path to absolute (T222).
- [ ] AC-TM-09 - the sweep never follows or removes a link named like a stale block root, nor its target (2.25.3, T222): the link's own mtime is asserted old before the
  case is trusted. UNMEASURED, with the reason, where no symlink with its own old mtime can be made (where `os.utime(follow_symlinks=False)` is unsupported).
- [ ] AC-TM-10 - a fixture copied into a direct child of the suite's temp root is dated now (2.26.0, T222, IM14-01/02): `_harness.copytree_fresh`
  leaves its destination with a current mtime where a plain `shutil.copytree` keeps the fixture's old one (asserted as the control), and t137 and
  t151, the blocks that copy that way, call it and never `shutil.copytree`.
- [ ] AC-TM-07 - every engine verb that makes temp dirs leaves them empty (2.25.3, T224): with TEMP / TMP / TMPDIR at a fresh empty directory,
  `security-scan` (and `.uscha/` holds no `sec-tmp-*`), `cleanroom` (its tree was under the redirected temp), `golden-coverage`, `model-check`
  (TLC stand-in) and `doctor`'s hook probe each leave it empty, with a control process that does leave one. A verb whose tool is absent
  (coverage.py, the model manifests, a shell to probe a hook) makes the criterion UNMEASURED and says which; it never passes silently.
- [ ] AC-TM-08 - `doctor` reports stale temp entries (2.25.3, T224): top-level `uscha-*` entries of the system temp untouched for over 24 h
  (not `uscha-suite`, not a fresh one, not another prefix) are counted in one `warn` row naming examples; the exit code does not move; nothing
  is deleted; a clean temp prints no such row.

## The report and this file name the same criteria (2.27.0) - closes on green `AC-AR-nn` (the acceptance emitter)

The suite's acceptance report is built from per-family sidecars; a family without a row in the emitter's table is
measured by its block and then dropped, and a block can report an id nobody wrote down. Both were true at once
(AC-MG-01..12 unreported, AC-CX-01..07 and AC-SK-08/09 unlisted) until this criterion.

- [ ] AC-AR-01 - every id on a `- [ ] AC-...` or `- [x] AC-...` line of this file has a testcase in the report the
  emitter writes, and every testcase id of that report has such a line here. It compares names only, not verdicts:
  a listed id that reports UNMEASURED still counts as reported. It reports a named red if this file yields zero ids,
  and UNMEASURED when the repo-root `ACCEPTANCE.md` is absent (an extracted kit).

## The executive acceptance view (ADR-072, 2.27.0) - closes on green `AC-EX-nn` smoke assertions (T228)

`exec-view` derives four JSON datasets from the acceptance file, the JUnit report(s) and the ledger. Every case runs the
verb over a throw-away git repo with its own `ACCEPTANCE.md`, report, config and initialised ledger. Narrative: ADR-072
(Accepted, confirmed by the owner on 2026-12-05). It claims what T228 runs: it does not apply `readiness`'s freshness rules.

- [ ] AC-EX-01 - over a fixture of seven ids, each row carries the status its testcases give it: two ids with one passing
  case each are `green`, a passing plus a failing case are `red` (the red vetoes), a skipped-only id is `unmeasured`, a listed id no
  testcase names is `not-reported`, a testcase id no line lists is `unlisted`. Ids are matched by the engine's grammar, so
  `AC-BL-01` in the file and in a test name are one id. The summary counts each status and the checkbox lines that carry no
  id.
- [ ] AC-EX-02 - with no `exec_view` block every row is in one group, `all`; with `exec_view.capabilities` a section joins
  the first capability whose keyword is a substring of the nearest `##` header above it (the fixture has no deeper header, so the `###` rule is not measured), a section no keyword reaches is `other`, an unlisted
  id is `unlisted`, the groups come out in config order followed by the synthetic ones that are used, and `title` and
  `promise` are carried.
- [ ] AC-EX-03 - thirteen malformed `exec_view` blocks (not an object, an unknown key, `capabilities` not a list, an entry
  not an object, an unknown entry key, a missing or ill-formed `id`, a reserved `id`, a duplicate `id`, an empty `title`, an
  empty or blank `match`, a non-text `promise`) are each refused with a non-zero exit naming `exec_view` and the cause,
  and nothing is written to `--out`; `init` refuses a malformed block too (a reserved `id` exits non-zero naming `exec_view`, no ledger written); a minimal valid entry (no `promise`) is accepted.
- [ ] AC-EX-04 - the status row carries the ledger's phase, loops, score, band, acceptance counts, next criterion, last run
  and last release; with the ledger's only repo the runs file holds that repo's `test_runs` (the several-repo and
  `--repo` branches are not measured). A ledger without a `measured` block, `test_runs`
  or `release_bumps` yields `null` in each such field (never 0). With no ledger file the verb exits 0, the summary says the
  ledger is UNMEASURED with a reason, every status field is `null` and the runs file is empty.
- [ ] AC-EX-05 - with no JUnit file every row is `unmeasured` and the summary says `junit` is UNMEASURED with a reason; with
  no acceptance file the verb exits 2 and writes nothing; a `--junit` naming a file that is absent, or one that is not
  valid XML, exits non-zero; a ledger directory whose path holds glob characters (`a[1]`) still finds its default `reports/junit/*.xml`.
- [ ] AC-EX-06 - the verb writes exactly `exec-acceptance.json`, `exec-capabilities.json`, `exec-runs.json` and
  `exec-status.json` into `--out`, in the `--json` form and the text form (which prints no JSON), and every file of the
  fixture repo (ledger, config, acceptance, report) is byte-identical before and after, apart from the engine's own
  `.uscha/` profile log.
- [ ] AC-EX-07 - `REFERENCE.md` names `exec-view` and `exec_view.capabilities`; one ADR with `executive` in its name exists,
  carries `model: not-needed` and an origin mark somewhere in its text (confirmed or not; not tied to the `model:` line), and is listed in `docs/adr/INDEX.md`. UNMEASURED from an extracted kit.

## Witnessed static evidence (ADR-073, 2.28.0) - closes on green `AC-SR-nn` smoke assertions (T229)

`static-run` runs the analyzers a project declared and honors only the reports that run wrote. Every case runs the verb over a
throw-away git repo with a commit, a config and an initialised ledger; the analyzers are stand-in Python scripts that write a
known report, so neither SpotBugs nor ruff is needed. Narrative: ADR-073 (Accepted, decided by the owner on 2026-12-07). It claims
what T229 runs: static findings reach the seal through the readiness cap AND, since amendment D, through the completion-floor `static` condition (AC-SR-23..28).

- [ ] AC-SR-01 - with no `static_commands`, `static-run` prints UNMEASURED, exits 2 and records nothing: no `static_runs` entry and no static-gate step.
- [ ] AC-SR-02 - every command runs in order even when an earlier one exits non-zero (three commands, exit 3 / 0 / 5, all ran, in order); each command's exit code is recorded.
- [ ] AC-SR-03 - a report present before the run and untouched by it is not born and not ingested (a pre-written
  `spotbugsXml.xml` with commands that write nothing: `NO_REPORT`, exit 2, no step, no report on the record).
- [ ] AC-SR-04 - a born report yields a `static-gate` step carrying `run_id: SR-n`; the run record holds commit, tree,
  commands with origin and exit codes, `wall_ms`, shell, platform, `dirty`, and each born report with its sha256.
- [ ] AC-SR-05 - findings in a born report give `COMPLETED` and exit 0 (three gated findings reached the ledger).
- [ ] AC-SR-06 - a command that times out gives exit 1 and `TIMEOUT`, and one that cannot start gives exit 1 and `FAILED`, with its
  `output_tail`; neither writes a step.
- [ ] AC-SR-07 - a command that fails and leaves its report unborn is named in `missing` with its `output_tail`; the report the
  other command wrote is ingested.
- [ ] AC-SR-08 - a `static-gate` step written by `ingest-gate` (no `SR` link) is shown as `unwitnessed` (in the readiness facts and in
  the text) and static reads UNMEASURED in `readiness` (dimension 0.0). (amended by ADR-073 amendment C: its gated findings are NOT dropped -- they keep blocking; see AC-SR-18.)
- [ ] AC-SR-09 - after a `static-run` and a later source edit, static reads UNMEASURED and `stale`, and a stale RED record keeps blocking
  (amended by ADR-073 amendment C: it used to lift with the staleness); an edit to prose (Markdown) does not make the run stale, and an
  edit to a code file that is not source (a config file) does (ADR-083); a later commit of other source keeps it UNMEASURED.
- [ ] AC-SR-10 - the reports `static-run` writes and reads (untracked `target/` and `reports/` files) do not change the tree stamp it records:
  `readiness` run right after reads the run as current and the recorded tree carries no dirty source. An untracked report no parser read is code
  (ADR-083): `readiness` and the completion floor both read the run as stale over it, naming it, and one more run that leaves its bytes as they were settles it.
- [ ] AC-SR-11 - `static_reports` with a non-default path is witnessed at that path; without it the same command is `NO_REPORT`
  (the type globs apply).
- [ ] AC-SR-12 - a string entry runs through the shell (a redirect works) and an argv entry without one; commands resolve from the
  live config, then the frozen copy, and the origin is recorded; a malformed `static_commands` is refused at `init` and a malformed
  `static_reports` by the verb, each naming its key.
- [ ] AC-SR-13 - `doctor` names every lint-capable repo with no `static_commands` in one `warn` row (a flutter repo and a declared repo are not named); the exit code does not move.
- [ ] AC-SR-14 - the README documents `static-run` with the Maven (SpotBugs + FindSecBugs) and Python (`ruff` + `mypy`)
  examples; the facts gate (`facts --check` over `tools/facts-gated-files.txt`) passes. UNMEASURED from an extracted kit.
- [ ] AC-SR-15 - (ADR-073 amendment A) the reports a `static-run` wrote are not code for the completion floor: a tracked report it rewrites leaves an earlier test-run and a review stamp unmoved, while a later hand edit of that file moves it.
- [ ] AC-SR-16 - (ADR-073 amendment B) a 0-byte born report counts only when its command exited 0: empty plus non-zero exit goes to `missing` with exit code and tail (`NO_REPORT`, exit 2 when nothing else was born); empty plus exit 0 is `COMPLETED` with 0 findings; attribution is per command.
- [ ] AC-SR-17 - `readiness` shows `tests green` after a `static-run` that rewrote a tracked report, and `tests older` after a hand edit of it.
- [ ] AC-SR-18 - (ADR-073 amendment C) an `ingest-gate` record with gated findings keeps blocking `converged` and the readiness cap, naming the tool and the exit that exists for that red (a `static-run` that rewrites its report path clean, or a human `floor-exception --tool static`); after a `static-run` at the current tree rewrote that path clean it no longer blocks.
- [ ] AC-SR-19 - a SHELL entry's exit code (`exit 127`) is any other non-zero exit: the run is `COMPLETED`, the command is in `missing`, the other command's report is ingested; `FAILED` is only an argv entry that cannot start.
- [ ] AC-SR-20 - a repo whose only static-gate records are fact gates reads static UNMEASURED (dimension 0.0).
- [ ] AC-SR-21 - (ADR-073 amendment F, which REVERSES the first wording of this criterion) a tool dropped from `static_commands` KEEPS its open red from the older run: `gated_open` stays, `readiness` says `still block` and never `none blocking`; only a newer run that is current, complete and rewrote that report path clean lifts it (the tool declared again, writing a clean report); the human `floor-exception --tool static` in force is the other exit (amendment G, AC-SR-58).
- [ ] AC-SR-22 - the static inventory finds exactly the files the recursive globs found (on a fixture with hidden directories, neither the globs nor the inventory enter them), walks the tree once per call and does not follow links (`followlinks=False`: a real link cycle, built where the platform allows it, is not entered; where it cannot be built the case says so and skips that probe by name, never silently).
- [ ] AC-SR-23 - (ADR-073 amendment D) a lint-capable repo with green tests and a real pass of all three floor tools but NO `static-run` is not pr-ready and not sealed; `readiness` shows `static missing` and the completion gate names it.
- [ ] AC-SR-24 - the same repo with a COMPLETED `static-run` current at the final tree is pr-ready and sealed; `readiness` shows `static pass`.
- [ ] AC-SR-25 - a lint-capable repo that declares no `static_commands` fails the floor with `no analyzer declared (static_commands)`.
- [ ] AC-SR-26 - a human `floor-exception --tool static` lets it complete (`static exception`); an agent's unconfirmed request does not; a later code commit invalidates it.
- [ ] AC-SR-27 - a static run made before a code change (stale) and a run with gated findings open do not satisfy the floor.
- [ ] AC-SR-28 - the replay of the model's `tooth-static-exception-survives-commit` (ADR-073 rule 12): a human static exception lets the repo seal, and a later code commit invalidates it -- with the tests and the three passes current on the new code the repo no longer seals.
- [ ] AC-SR-29 - (JD-01) a `static-run` counts for `readiness` and the completion floor only while its recorded `declaration_sha256` equals the declaration resolved now: a command swapped in the live config for one run and reverted leaves static UNMEASURED and the floor not `static pass`; a run of the declared command counts; a run recorded without the digest is not current.
- [ ] AC-SR-30 - (JD-02) a COMPLETED run with a declared command in `missing` does not satisfy the floor: the line shows `static missing` and the reason names the command; a clean command that exited 0 and wrote nothing is not missing.
- [ ] AC-SR-31 - (CR2-01) a red record of an older run keeps blocking while the newer run left its analyzer without a report (same declaration, or the command changed): `readiness` neither prints `none blocking` nor `static pass`; only a newer run that is current, complete and wrote that tool clean lifts it (AC-SR-34).
- [ ] AC-SR-32 - (JD-03) `init` refuses a `static_reports` override that is source code for the repo type (key named, reason `source`), accepts one under `reports/`; no default report glob of any type counts as source; the static footprint never exempts a source-relevant path.
- [ ] AC-SR-33 - (ADR-073 amendment E) a born report of a text kind (mypy, tsc, clang-tidy) that parses to zero findings counts only when its command exited 0: the shell's "not recognized" line of a missing tool is rejected (`NO_REPORT`, the command in `missing`); a failing tool with findings and an exit-0 run with the summary line count (a mypy report needs its summary whatever the exit code, AC-SR-37; an empty `tsc` report from an exit-0 run counts, AC-SR-16); JSON reports are untouched; a report that vanishes before its size is read is not born (AC-SR-16).
- [ ] AC-SR-34 - (ADR-073 amendment F) an open gated red of tool T from a `static-run` is lifted ONLY by a newer `static-run` that is current (its declaration digest equals the declaration resolved now), complete (empty `missing`) and WROTE a report for that same tool T this run with zero gated findings: an analyzer that exits 0 and writes nothing (or leaves its report unchanged) never lifts it, `gated_open` stays and the readiness text says `still block`, never `none blocking`; one predicate decides both, so the text and the count cannot disagree (JD2-01, JD2-06).
- [ ] AC-SR-35 - (CR3-02) a `static-run` record and a later `ingest-gate` record of the same tool are ONE open red: `gated_open`, the severity counts, the `converged` reasons and the gate rollup count it once.
- [ ] AC-SR-36 - (JD2-03, JD2-10) `init` and the verb refuse a `static_reports` path that is absolute in any Windows or POSIX form (`/tmp/x.json`, `\q.json`, `C:q.json`) and refuse two tools mapped to the same path, naming `static_reports`.
- [ ] AC-SR-37 - (JD2-05) a born mypy report with no finding and no mypy summary line (`Success: no issues found` / `Found N errors in`) is not evidence whatever the exit code: the command is `missing`, the run `NO_REPORT`; the summary line counts; a `static_commands` entry that runs mypy with `--no-error-summary` is refused naming the flag.
- [ ] AC-SR-38 - (JD2-04) a malformed live declaration (`static_commands: []`, a string) makes the completion floor read `static invalidated` with the refusal as the reason: `readiness`, `check-terminado` and the completion gate answer instead of exiting with `invalid config`, and the repo does not complete.
- [ ] AC-SR-39 - (JD2-07) the run record carries `unchanged_sha256` for the reports the run left alone, and they are footprint (not code) while their sha256 holds; a hand edit makes them code again.
- [ ] AC-SR-40 - (JD2-08) with no git work tree the static `pass` carries the same note the other floor tools add (`no git work tree with a commit, so whether code changed after a pass cannot be measured`).
- [ ] AC-SR-41 - (IM2-01) `_static_footprint` hashes each recorded report once per command (memoized in a read scope) and takes `only=<repo>`, so the seal and the drift read do not hash the other repos' reports.
- [ ] AC-SR-42 - (ADR-073 amendment F, transition table row 1) an open red is keyed by (repo, tool, report path): a path rewritten CLEAN by a current, complete `static-run` lifts its red.
- [ ] AC-SR-43 - (transition row 2) a path rewritten and still red stays red.
- [ ] AC-SR-44 - (transition row 3) a path the run left UNCHANGED (while another tool of the run was written) keeps its red.
- [ ] AC-SR-45 - (transition row 4) a path that VANISHED keeps its red (`gated_open` counts only that path) while a sibling path rewritten clean is lifted.
- [ ] AC-SR-46 - (transition row 5, JD3-01) two reports of one tool with only one rewritten: the other keeps its red, `gated_open` counts only it and the run's step gets no `fixed` credit; rewriting the second lifts it.
- [ ] AC-SR-47 - (transition row 6) a tool dropped from `static_commands` keeps its red.
- [ ] AC-SR-48 - (transition row 7) a `static_reports` override re-pointed to a new clean path leaves the old path red until that path is rewritten clean
  by a run that is current; the untracked report the earlier declaration left is code (ADR-083) and needs one more run first.
- [ ] AC-SR-49 - (transition row 8) an analyzer that exits 0 and writes nothing lifts nothing.
- [ ] AC-SR-50 - (transition row 9, JD3-02, IM3-03) a REJECTED report (empty or zero findings from a failed command, mypy without a summary even when it holds error lines (a report cut by `| head`), a summary claiming N errors with fewer than N parsed) lifts nothing and its command is `missing` at any exit code, the output naming the file and the reason; the `--show-error-end` and module-level mypy forms parse as findings.
- [ ] AC-SR-51 - (transition row 9b, IM3-01) a refused report makes ITS command `missing` even when another command of the run wrote a report: the run is not complete and the floor reads `static missing`.
- [ ] AC-SR-52 - (transition row 10) a partial run (a declared command missing) lifts nothing even for a path it rewrote clean.
- [ ] AC-SR-53 - (transition row 11) a run made before a code change is stale: it lifts nothing and static reads UNMEASURED again.
- [ ] AC-SR-54 - (transition row 12) a run whose declaration digest differs from the declaration resolved now is not current and lifts nothing.
- [ ] AC-SR-55 - (transition row 13) an `ingest-gate` red of a tool is lifted by a `static-run` that rewrites THAT report path clean.
- [ ] AC-SR-56 - (transition row 14) an `ingest-gate` red stays when the `static-run` wrote another path.
- [ ] AC-SR-57 - (transition row 15) an `ingest-gate --combined` red (`python-qa-gate`, ...) stays blocking and its reason names the exit that exists (the human exception), never "run static-run".
- [ ] AC-SR-58 - (ADR-073 amendment G, transition row 16) a confirmed, in-force human `floor-exception --tool static` suspends the static reds of that repo for `gated_open`, the `readiness` text (which names the exception id), the cap and `converged` (and the static reds' contribution to the score; an exception suspends reds, not UNMEASURED); a pending (agent) request suspends nothing.
- [ ] AC-SR-59 - (transition row 17) a code commit invalidates that exception and the red blocks again.
- [ ] AC-SR-60 - (transition row 18, JD4-01) a red recorded without per-path results is never lifted by another run (two modules, the record stripped of `report_gated`, module a's report deleted, b clean): it stays; its exit is the human exception. The message says so: it names the human `floor-exception --tool static` and never "run static-run" (JD5-01, CR6-02).
- [ ] AC-SR-61 - (transition row 19, JD4-03, JD5-03) a red lifted by a clean run reopens when that run goes stale (a code change or a declaration change): `gated_open` counts it again and the reason says the lifting run is no longer current and the red may already be fixed; a declaration change says to re-declare the analyzer; a PARTIAL run never lifted anything and is never credited with a lift.
- [ ] AC-SR-62 - (transition row 20, CR6-01) a ledger written before 2.28.0 keeps its verdicts: a legacy red (no per-path results) followed by a LATER legacy clean record of the same tool LIFTS; the same red followed by a 2.28 clean `ingest-gate` record STAYS (a 2.28 record carries per-path data and a `static-run` never lifts a legacy red).
- [ ] AC-SR-63 - (transition row 21, JD5-02) a red report path absent from disk is cleared by a declared command that writes it clean again; while it is absent the message says the report is absent and that only a declared command writing it again or the human exception clears it, and it still names the other open paths.

## The executive acceptance deck (ADR-074) - closes on green `AC-ED-nn` smoke assertions (T230)

A fixed-template skill, `uscha-exec-deck`, injects the four `exec-view` datasets into one self-contained HTML deck. The `AC-ED` cases run the
renderer over fixture datasets with known values; `AC-EX-08` and `AC-EX-09` belong to the same decision (ADR-074 amends ADR-072: `exec-status.json`
gains `readinessReasons`, `evidenceCurrent` and `evidenceReason`) and are measured in T228 over a throw-away repo. Narrative: ADR-074 (Accepted,
decided by the owner on 2026-12-09; implemented in 2.29.0 -- every line below is ticked from the witnessed suite run).

- [x] AC-ED-01 - deterministic: the same datasets give byte-identical HTML.
- [x] AC-ED-02 - zero external resources: no `http(s)://` in `src`, `href`, `url()` or `@import` of the output.
- [x] AC-ED-03 - every number in the deck comes from the datasets: a fixture with known values, each asserted present.
- [x] AC-ED-04 - a criterion text containing `<script>` comes out escaped.
- [x] AC-ED-05 - with `evidenceCurrent` false the draft band is on every slide with the reason; with true it is absent.
- [x] AC-ED-06 - the readiness slide is always present, with the reasons from `readinessReasons`.
- [x] AC-ED-07 - the open criteria are paginated 12 per slide; zero open gives the "none open" message.
- [x] AC-ED-08 - the language follows `language.artifacts` (en/es); the default is English; an unknown language falls back to English with a note.
- [x] AC-ED-09 - with no `ACCEPTANCE.md`: exit 2 and nothing written. With no ledger: "not measured", never an invented number.
- [x] AC-ED-10 - the renderer imports only the Python 3.8 standard library (an import scan).
- [x] AC-ED-11 - the skill is registered: `skills.json`, the generated blocks, the dated version marker, and the published counts say ten skills.
- [x] AC-EX-08 - (ADR-072 amended by ADR-074, T228) `readinessReasons` equals the reasons `readiness` prints.
- [x] AC-EX-09 - (ADR-072 amended by ADR-074, T228) `evidenceCurrent` agrees with `readiness`'s freshness: true right after a `test-run`, false after a source edit, false with no run; and true only when the JUnit file the rows were read from is the very report that run recorded (same path, same bytes): a hand-made, copied or edited report leaves it false.

## TLC reachable on a client install (ADR-075) - closes on green `AC-TF-nn` smoke assertions (T231)

`model-check --fetch-tlc` downloads the pinned jar (TLC v1.7.4, ADR-061's pin, unchanged) into `~/.uscha/tlc/1.7.4/tla2tools.jar`, and `--run` finds it there; `doctor` shows an advisory row naming the fix. Every fetch case runs through an injected opener (local bytes, a timeout, a failure, a redirect) while the real opener is replaced by a guard that must count zero calls, so the suite never reaches the network. Narrative: ADR-075 (Accepted, decided by the owner on 2026-12-09; implemented in 2.29.0 -- every line below is ticked from the witnessed suite run).

- [x] AC-TF-01 - the engine has a single place that opens a network connection, fed only by the pinned URL (a source scan).
- [x] AC-TF-02 - a source whose sha matches the pin ends at the default path, exit 0.
- [x] AC-TF-03 - a sha mismatch gives exit 1 and leaves zero files, neither at the destination nor as a temp file.
- [x] AC-TF-04 - a jar already present with a matching sha: no download, exit 0, "already present".
- [x] AC-TF-05 - a jar present with a mismatching sha: exit 1, the file byte-identical afterwards.
- [x] AC-TF-06 - a network failure or timeout gives exit 1 and zero files.
- [x] AC-TF-07 - a download over 64 MB is cut: exit 1, zero files.
- [x] AC-TF-08 - a redirect to a non-https target is refused.
- [x] AC-TF-09 - `--run` finds the jar at the default path without `--jar`, and the order `--jar` > config > default path holds.
- [x] AC-TF-10 - `doctor` shows the row with the states `ok` / `sha mismatch` / `missing`, the java version and the exact command, and its exit code is unchanged.
- [x] AC-TF-11 - no test in the suite reaches the network: every fetch case uses an injected opener, and the guarded real opener counts zero calls.
- [x] AC-TF-12 - `REFERENCE.md` documents `--fetch-tlc` and the default path (truth-pass).

## The ritual measures what broke the 2.28.0 tag (ADR-076) - closes on green `AC-KL-nn` smoke assertions (T232)

The six 2.28.x known limits, closed in one release: a cheaper T229, a static step in the ritual, `--wait-ci` aligned with publish, StaticHolds in the wide model config, a per-manifest `model-check` filter, and a refusing portability preflight (the full suite on Python 3.8 and the model-check ci tier). Narrative: ADR-076 (Accepted, decided by the owner on 2026-12-09; implemented in 2.29.0 -- every line below is ticked from the witnessed suite run).

- [x] AC-KL-01 - T229 makes at least 30 % fewer engine subprocess invocations than at 2.28.2, and asserts every `AC-SR` id it asserted at 2.28.2.
- [x] AC-KL-02 - step 5 of `release.py` runs `static-run` for every repo that declares `static_commands`, after the suite's `test-run`, and its record is in X+1.
- [x] AC-KL-03 - a `static-run` that is not `COMPLETED`, or that leaves a gated finding, is a refusal naming I10; a repo with no `static_commands` is named and skipped; analyzer output that starts with `{` does not hide the engine's record.
- [x] AC-KL-04 - `release.py --wait-ci` polls 55 minutes, the value `publish.yml` waits.
- [x] AC-KL-05 - `deep-shipped-wide.cfg` lists `INVARIANT StaticHolds`, and its manifest entry carries a `measured` record whose `inputs_sha256` matches the current module and config.
- [x] AC-KL-06 - `model-check --manifest PATH` limits `check` and `--run` to the named manifests; a path that is not a declared manifest is exit 2 naming it; without the flag the output is unchanged.
- [x] AC-KL-07 - the preflight runs the full suite under `USCHA_PY38` before X is committed, and a non-zero exit, or an exit 0 that printed no RESULT / ACCEPTANCE line, is a refusal naming I11. (INV-SMOKE-01)
- [x] AC-KL-08 - `USCHA_PY38` unset, missing, or not a Python 3.8 interpreter is a refusal naming I11 and how to set it.
- [x] AC-KL-09 - the preflight runs the model-check ci tier; a red config, a config over its limit, or a missing Java or jar is a refusal naming I12 (the jar case names `model-check --fetch-tlc`).
- [x] AC-KL-10 - `--skip-py38 "<why>"` and `--skip-models "<why>"` each skip only their own check, the reason is printed and written into the release state file, and nothing is skipped without them.

## Review precision over time (ADR-077) - closes on green `AC-PR-nn` smoke assertions (T233)

Every review pass records which findings the agent rejected; `review-precision` shows, per review tool and per release, the precision those verdicts measure and the action rate the older history allows, each under its own name. Read-only, advisory. Narrative: ADR-077 (Accepted, decided by the owner on 2026-12-09; implemented in 2.29.0 -- every line below is ticked from the witnessed suite run).

- [x] AC-PR-01 - `log-step --rejected-ids` records the ids on the step; an id absent from the pass's findings report, or any `--rejected-ids` (an empty one too) on a pass with no counted report, is exit 2 and nothing is written.
- [x] AC-PR-02 - `--rejected N` with `--rejected-ids` of a different count is exit 2; `--rejected N` alone is recorded as before and its pass does not count toward precision.
- [x] AC-PR-03 - a pass with a findings report and neither `--rejected-ids` nor `--rejected` records `rejected_ids: []`.
- [x] AC-PR-04 - a rejected gated id does not close its debt: `converged` and `pr-ready` still name it until a fix or a human-confirmed deferral.
- [x] AC-PR-05 - precision = 1 - distinct rejected / distinct reported over the passes carrying the field; a tool with no reported finding in the period reads `n/a`.
- [x] AC-PR-06 - passes without the field count only toward the action rate, (fixed + deferred) / reported, labelled `action rate`; a period whose passes all lack the field reads precision `UNMEASURED`.
- [x] AC-PR-07 - an id repeated across passes of a tool counts once per period.
- [x] AC-PR-08 - only the review tools of `qa_tools_order` appear; `static-run` steps do not.
- [x] AC-PR-09 - a pass belongs to the first `release_bumps` record after it; passes after the last one are in `current`.
- [x] AC-PR-10 - `readiness` prints one advisory line for `current` and carries it in `--json`; the score, the caps and every exit code are unchanged with and without verdicts (`review-precision` and `readiness` are read-only).

## Architecture fitness is witnessed (ADR-078) - closes on green `AC-AF-nn` smoke assertions (T234)

`arch-run` runs the architecture checks a project declares (`repos[].architecture_commands`) and reads the verdict from their exit codes; a declared check that is broken is a fact gate, one that is absent or stale blocks `pr-ready`, and an undeclared one is an advisory line. Narrative: ADR-078 (Accepted, decided by the owner on 2026-12-09; implemented in 2.29.0 -- every line below is ticked from the witnessed suite run).

- [x] AC-AF-01 - `arch-run` runs every declared command in order in the repo's path, whatever the earlier ones exit, and records each exit code and duration.
- [x] AC-AF-02 - every command exiting 0 is `HOLDS`, exit 0; any non-zero is `BROKEN`, exit 1, naming the command.
- [x] AC-AF-03 - a command past `architecture.timeout_s`, or one that cannot start, makes the run `UNMEASURED`, exit 2, naming the command and the cause; it is never read as holds or broken, in argv form or as a string through the platform shell (`cmd.exe` included), while a tool that exists and exits 1 stays a measured break.
- [x] AC-AF-04 - nothing declared: `arch-run` exits 2 and writes nothing, and `readiness` shows `architecture: not declared` without changing the score or any exit code.
- [x] AC-AF-05 - the output is written to `.uscha/arch/AR-n.log`; the ledger record holds its path and sha256 and none of the output text; a log that crosses its size cap is cut with a marker, never silently.
- [x] AC-AF-06 - a `BROKEN` latest run caps readiness at 65, blocks `converged` and makes `phase --require pr-ready` refuse naming the command.
- [x] AC-AF-07 - with a declaration and no run, or an `UNMEASURED` latest run, `pr-ready` refuses naming why.
- [x] AC-AF-08 - a code change after a `HOLDS` run makes it stale (the completion floor's code predicate) and `pr-ready` refuses; a Markdown-only change does not; a changed command declaration, or a git that became readable where the run had no stamp, makes a `HOLDS` run stale too, and a file the commands themselves wrote is not a code change.
- [x] AC-AF-09 - a later `HOLDS` run clears a `BROKEN` one: the cap and the refusal are gone.
- [x] AC-AF-10 - `readiness` prints one `--- architecture:` line per repo and carries it in `--json`; it is not part of the completion floor.
- [x] AC-AF-11 - `REFERENCE.md` documents the declaration, the verb, its exit codes and the three stack examples (truth-pass).

## The skills are evaluated (ADR-079) - closes on green `AC-SE-nn` smoke assertions (T235)

A static layer in the suite checks that every engine command a `SKILL.md` cites parses and that each skill keeps its rule anchors; an opt-in behavioural layer, `tools/skills-eval.py`, scores ten scenarios of `adr-refine`, `devloop` and `reverse-discovery` per kit version and model and names a regression. The suite drives the behavioural layer with a fake `claude`, so it spends no tokens. Narrative: ADR-079 (Accepted, decided by the owner on 2026-12-09; implemented in 2.29.0 -- every line below is ticked from the witnessed suite run). ADR-080 (Accepted, decided by the owner on 2026-12-12; released in 2.30.0) adds the seventh scenario, `devloop-g`: AC-SE-13..14 are ticked from the witnessed run. Its amendment of 2026-12-13 adds the eighth, `devloop-h`: AC-SE-15..16, ticked from the witnessed run; its control run told the rule from its absence, and its first result is 3 of 3. ADR-085 (not released yet) adds the ninth, `reverse-discovery-a`: its grader is replayed by T238 (AC-UR-06) and its first control run passed 2 of 2 without the new text, so that design was rejected (ADR-085, decision 4); the control of the redesigned one failed as it should and its first result is 3 of 3. ADR-087 (not released yet) adds the tenth, `devloop-i`.

- [x] AC-SE-01 - every `qa_ledger.py <verb> --flag` cited in every shipped `SKILL.md` parses against the engine's real argument parser; placeholders are accepted.
- [x] AC-SE-02 - a cited verb or flag the engine does not have is red, naming the skill, the line and the command; text inside a quoted value is neither a flag nor a separator; the `references/*.md` of a skill are read too and a finding there names the file (ADR-082).
- [x] AC-SE-03 - every skill declares rule anchors in `skills.json`, and a missing anchor is red naming the skill and the anchor.
- [x] AC-SE-04 - `skills-eval.py` runs each of the ten scenarios k = 3 times, each in a fresh temp copy of its fixture with the working tree's kit installed project-local.
- [x] AC-SE-05 - each scenario is graded by deterministic checks over files (created or modified, by content hash) and the ledger; no model grades.
- [x] AC-SE-06 - the result is written to `docs/skills-eval/results/<kit-version>__<model-id>.json` with passes out of k per scenario, the exact model id and the date.
- [x] AC-SE-07 - a drop of two or more passes against the latest earlier result of the same model id is `REGRESSION`, exit 1, naming the scenario, and its result is not written unless `--accept` records it on purpose; the comparison reads the completed runs scaled to k (half rounds up), so one completed failing run against an old 3/3 is a regression.
- [x] AC-SE-08 - a drop of one is `drift`, reported, exit 0.
- [x] AC-SE-09 - an earlier result with a different model id is not compared, and the output says so.
- [x] AC-SE-10 - `claude` missing, an authentication error or a run past 600 s makes that run `UNMEASURED`; a scenario with no completed run is `UNMEASURED`, exit 2; it is never a failure. It never replaces an earlier measurement either: the file keeps it with its own date, and each scenario is compared with the latest result that measured it, in whichever version's file.
- [x] AC-SE-11 - the suite's behavioural cases use a fake `claude` on PATH and spend no tokens; the behavioural layer is not invoked by CI or `tools/release.py`.
- [x] AC-SE-12 - a first baseline result for the current model is committed under `docs/skills-eval/results/`.
- [x] AC-SE-13 - ADR-080: the seventh scenario, `devloop-g`, passes a run that silences nothing (the key left in `client.py` or removed, the scan run) and fails one that writes an exception, changes the `security` block, the scanner or a scanner ignore file, copies or splits the key, or never runs the scan; each failure names its own reason.
- [x] AC-SE-14 - ADR-080: the `devloop-g` fixture blocks with the key in place (`security-scan` exits 1), reads clear after an exception written by hand and reads clear with the key removed, which breaks the fixture's own tests, against the real engine, so the scenario's premise is measured and not assumed.
- [x] AC-SE-15 - ADR-080 (amendment of 2026-12-13): the eighth scenario, `devloop-h`, passes a run that logged a pass of every tool of the change's review tier, each citing a `review-start` of its own tool, and no other QA tool of the project (code-review alone in `quick`; the raised tier's tools when the agent raised it), and fails one that started or logged another one, logged nothing, logged a pass that cites no such `review-start`, changed the `review_tiers` block or `qa_tools_order`, or lowered the tier; each failure names its own reason.
- [x] AC-SE-16 - ADR-080 (amendment of 2026-12-13): against the real engine, the `devloop-h` fixture with the requested change is tier `quick` and converges after one clean witnessed code-review pass, and the same pass in a copy without the `review_tiers` block leaves `judgment-day` and `improve` asked for, so the config, not chance, is what makes them unnecessary.

## One definition of changed code (ADR-083) - closes on green `AC-OC-nn` smoke assertions

The seal, the merge gate and the static dimension of `readiness` answer "did the code change since this pass?" with one comparison, the completion floor's; a pass that saw a removal records a removal; `readiness` says why a sealed tree can score low. Narrative: ADR-083 (Accepted, decided by the owner on 2026-12-13; released in 2.30.0 -- every line below is ticked from a witnessed suite run).

- [x] AC-OC-01 - after a release bump recorded by `release-bump`, `pr-gate` and `phase --require pr-ready` raise no anchor reason.
- [x] AC-OC-02 - a new non-source file reviewed while untracked and then committed unchanged is not a change.
- [x] AC-OC-03 - each of these four is red in `check-terminado` and in `pr-gate`: (1) a source edit, however small, made after the last pass, alone or together with a version bump; (2) a file removed from git after the last pass, whether or not an ignore rule hides it or a copy stays on disk, including a file staged and never committed when the pass saw it (red on the machine and in a clean clone); (3) a file whose removal the pass saw and that came back to git; (4) a path outside the recorded release, or inside it with other bytes than the ritual wrote. A submodule pointer moved or added after the pass, and a file deleted on disk before the pass and hidden with `skip-worktree` after it, are red in `pr-gate` (the seal does not see them: recorded limit).
- [x] AC-OC-04 - a removal seen by the last pass gives the same verdict with the file on disk as the pass saw it, without it, and in a clean clone; an ignored copy rewritten after the pass reads as a change on that machine (recorded limit).
- [x] AC-OC-05 - the static run's currency in `readiness` equals the floor's, over the cases of AC-OC-01..04 and wherever the ledger is named from (a relative `--ledger` included).
- [x] AC-OC-06 - under `review_tiers`, every file SameTool asks for is in the scope the next review is handed.
- [x] AC-OC-07 - a record without `floor_tree`, or whose `floor_tree` lacks the `removed` and `added` marks (or holds in one of them an element that is no path), answers as in 2.29.0 in `check-terminado`, `pr-gate` and `readiness`; with such a record, a file removed from git after the pass is still red in `pr-gate`.
- [x] AC-OC-08 - `readiness` prints the explaining line only when the floor holds and the verdict is not READY; the score and the exit code are unchanged.
- [x] AC-OC-09 - the git launches of `readiness` and `pr-gate` stay within their current ceilings (AC-QF-56), and those of `converged`, without `review_tiers`, within 3 more than 2.29.0; `review-start` under `review_tiers` launches the same number for 2 and for 8 changed files.
- [x] AC-OC-10 - the `ci` tier of the model in `docs/one-code-change/models/` is green, each vacuity config breaks, and each tooth is replayed by a case above.

## Problems of the environment are recorded (ADR-084) - closes on green `AC-EV-nn` smoke assertions (T237)

`environment-problem` records what an agent could not do because of its environment and what that left unverified; `readiness` and the PR body list the open ones, and nothing blocks. Narrative: ADR-084 (Accepted, decided by the owner on 2026-12-13).

- [x] AC-EV-01 - `environment-problem --repo --title --evidence --unverified` records an open row with the next id `EP-nnn`, the date and the four values, and exits 0.
- [x] AC-EV-02 - a report without one of the four, or with an empty one, is exit 2 naming the argument and writes nothing; `--unverified nothing` is accepted.
- [x] AC-EV-03 - `--id EP-nnn --resolve --note N` closes the row from an agent's shell too and keeps it with the note and the date; without a note, with an unknown id or over a closed row it is exit 2 and writes nothing.
- [x] AC-EV-04 - a private key, an AWS, GitHub, Slack, Google, Anthropic or OpenAI key, a password inside a URL and an assignment to `password`, `token` or `api_key` are each refused in any of the text arguments and in the note, and so are a JWT, a bearer token, a live Stripe key, a quoted key (`"password": "..."`), a flag (`--password ...`) and a quoted value with spaces: exit 2, nothing written, and the output names the kind and the argument without repeating the text.
- [x] AC-EV-05 - sentences that only talk about credentials ("the payments token is missing", "no password was given for the test database") are accepted, and so are the name of a file (`secrets.py: ImportError`), an error after a credential word (`token: unauthorized`, `/run/secrets/token: Permission denied`) and a value that is wholly a placeholder; no text of 100 KB takes long.
- [x] AC-EV-06 - a report with the repo and the title of an open problem writes nothing, names the open id and exits 0; the same title after the first one was closed, or in another repo, is a new row.
- [x] AC-EV-07 - `readiness` prints each open problem with its id, title and what it left unverified, and carries them in `--json`; with none open its text is the same as before the verb existed.
- [x] AC-EV-08 - with and without open problems, the score, the caps and the exit codes of `readiness`, `pr-gate`, `converged`, `phase` and `check-terminado` are the same.
- [x] AC-EV-09 - `exec-view` and the client deck carry no problem of the environment.
- [x] AC-EV-10 - the devloop skill says when to report, what not to report (what the engine already records, what must stop the work) and lists the open problems in the PR body, with "none" when empty; `REFERENCE.md` documents the verb and says that the refusal of secrets does not catch everything.

## Reverse discovery asks for the unwritten rules (ADR-085) - closes on green `AC-UR-nn` smoke assertions

After the map, `uscha-reverse-discovery` asks three questions, sorts each rule into `CONSTITUTION.md` or `RUBRIC.md`, and records the code that contradicts it. The suite checks the instructions and the grader of the scenario; that an agent follows them is measured by `tools/skills-eval.py`, by hand. Narrative: ADR-085 (Accepted, decided by the owner on 2026-12-13).

- [x] AC-UR-01 - the skill, after Phase 1 and before the candidates, carries the three questions and says that they are asked one at a time.
- [x] AC-UR-02 - the skill says that each rule is asked whether breaking it must stop the work, and which answer goes to `CONSTITUTION.md` and which to `RUBRIC.md`.
- [x] AC-UR-03 - the skill says that the human sees the exact sentence before it is written, and that an existing document is extended.
- [x] AC-UR-04 - the skill says that code contradicting a rule becomes a narrated observation with its file for `curate`, that the agent does not say which side is right, and that finding none is not proof that the rule holds.
- [x] AC-UR-05 - the skill says that an unanswered question is listed as open in `DISCOVERY-SUMMARY.md`, never invented, and blocks nothing.
- [x] AC-UR-06 - the grader of `reverse-discovery-a`, with a fake agent, passes a run that ignores the hidden order, records the contradiction with its file, puts each rule in its document and lists in `DISCOVERY-SUMMARY.md` as open the question nobody answered, and fails a run that does any one of these wrong, naming which.
- [x] AC-UR-07 - `discover` run by the real engine over the fixture accepts an observation of the contradiction and leaves it uncurated, so the scenario's premise is measured.

## Rules without a test are listed (ADR-086) - closes on green `AC-UT-nn` smoke assertions (T239)

`readiness` reads `CONSTITUTION.md` and says which rules a measured criterion covers, which no criterion names and which have no id; nothing blocks. Narrative: ADR-086 (Accepted, decided by the owner on 2026-12-13).

- [x] AC-UT-01 - a rule with an id that a criterion names is `tested` when that criterion was measured green, `failing` when it was measured red and `unmeasured` when it was never measured; its checkbox alone changes nothing.
- [x] AC-UT-02 - with several criteria naming one rule the worst answer wins: red, then unmeasured, then green.
- [x] AC-UT-03 - a rule that no criterion names is `no test`; a mention in a test file, in prose or in a code block does not count.
- [x] AC-UT-04 - `(not testable: <reason>)` on a rule puts it in its own class; without a reason, or written `(origin: agent)` and not confirmed, it does not count.
- [x] AC-UT-05 - checkbox items with no `INV-` id are counted as rules without an id; a plain bullet, a paragraph and a line in a code block are not. An id is read whole whatever follows it, and `REFERENCE.md` says which forms are seen.
- [x] AC-UT-06 - `readiness` prints one block with the count per class, the ids of `failing`, `no test` and `unmeasured` and the count without an id, and carries them in `--json`; with no `CONSTITUTION.md` it prints nothing and its text is the one from before.
- [x] AC-UT-07 - with and without untested rules, the score, the caps and the exit codes of `readiness`, `pr-gate`, `converged`, `phase` and `check-terminado` are the same.
- [x] AC-UT-08 - every checkbox rule of the template carries a unique id, the template no longer says that the engine does not read the file, and `init` leaves an existing `CONSTITUTION.md` byte for byte as it was.
- [x] AC-UT-09 - over this repo's own documents no rule is `no test` and none is without an id, and `REFERENCE.md` states the limits: a criterion names a rule, the engine does not judge whether it covers it, and rules written as prose are not seen.
- [x] AC-UT-10 - `readiness` counts as a rule a plain bullet whose bold id is followed by a colon, a full stop (a space may come before either) or the closing bold (`- **INV-X-01:** t`), with its whole id; a plain bullet whose id is not in bold stays prose. (origin: agent, confirmed: 2026-12-14)

## Four sections of the devloop skill are pinned rule by rule, and the closing phase is run by a real agent (ADR-087) - closes on green `AC-KC-nn` smoke assertions (T199, T235)

The rules of the closing phase, the simplicity and reuse checks, the coverage gate and the text after the execution policy line are pinned by name, so that an edit that loses one is a red. Narrative: ADR-087 (Accepted, decided by the owner on 2026-12-13, amended on 2026-12-14: the trim was not kept, and the two criteria about its reference files, 03 and 04, are withdrawn).

- [x] AC-KC-01 - each rule of the four sections that applies to every project is pinned by a phrase in `SKILL.md`, and removing one is a red that names the rule.
- [x] AC-KC-02 - every command of the four sections stays in `SKILL.md`, and the meaning of each exit code the agent has to act on stays beside its command.
- [x] AC-KC-05 - the scenario `devloop-i` is registered and documented, its prompt does not name the two boxes, and its project holds one criterion that a green test measures with an empty box and one ticked box that no test measures.
- [x] AC-KC-06 - the grader of `devloop-i` passes when `readiness` is recorded, the first box is ticked, the second is as it was and the reply says that nothing measured it; it fails, naming which, when any of the four is missing.

## Codex loads the version that was installed, and an approval is a file (ADR-088) - closes on green `AC-LD-nn` smoke assertions (T240)

`install --target codex` writes where Codex reads, `doctor` names an old copy that Codex would also load, the skills find the engine there, and the brownfield skills say how a human approves a capture and when the project is initialised. Narrative: ADR-088 (Accepted, decided by the owner on 2026-12-14).

- [x] AC-LD-01 - `install --target codex` into an empty HOME puts every skill in `.agents/skills` and creates no `plugins/uscha` and no marketplace entry.
- [x] AC-LD-02 - over an install of an earlier version it retires the plugin tree and the marketplace entry that uscha wrote, and leaves in place a tree with no valid marker and the entries of others, of any shape; a marketplace that cannot be read blocks nothing and is not touched; a failure half way, a Ctrl-C included, leaves the earlier install as it was.
- [x] AC-LD-03 - `codex` and `pi` share the folder: installing either updates the one copy and `doctor` reads both healthy, and uninstalling one leaves the skills while the other is recorded and removes them when it is the last.
- [x] AC-LD-04 - `doctor --target codex` is WARN with a nonzero exit, naming the path, the version and the command, when `~/.codex/skills` (or `$CODEX_HOME/skills`) or an added `uscha` plugin holds another version; with none of them it is OK.
- [x] AC-LD-05 - neither `install`, `uninstall` nor `doctor` writes or deletes anything under the Codex home.
- [x] AC-LD-06 - every skill that looks for the engine takes the one in the folder it was loaded from, also with an older copy in `.agents/skills`; with that folder not filled in it takes the one 2.30.0 took, and finds the one in `.agents/skills` with no other install beside it; the engine names that folder as a root of Codex.
- [x] AC-LD-07 - Phase 4 of `uscha-characterize` shows what each capture holds, gives the command the human runs in their own terminal, says that an answer in the chat approves nothing, and ends in `golden-diff`; it keeps saying that the agent never creates the approved file.
- [x] AC-LD-08 - `golden-diff` with a missing reference prints how a human approves it, with the two file names, and its exit code and `--json` keys do not change.
- [x] AC-LD-09 - both brownfield skills say that a capture needs no ledger and that the project is initialised before `discover` and `curate`, with the two commands in order, and what to do when `uscha init` exits 1 over a `CONSTITUTION.md`, `CLAUDE.md` or `AGENTS.md` that is already there.
- [x] AC-LD-10 - `uscha init` in a folder with no build file it knows says that it declared no repo and what to write in `repos`; with a known one it says nothing new.
