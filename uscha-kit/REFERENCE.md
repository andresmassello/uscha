# uscha-kit reference — the per-feature sections

Each section below describes one feature of the kit in full: what it measures, the exact
commands, the exit codes, what blocks and what only advises. They were moved here verbatim from
the kit [README](README.md) in 2.21.0 so the README can stay what / install / first use; nothing
in them was rewritten. Sections cite their ADR (`docs/adr/`) and the kit version that shipped them.

## Contents

- [Fast-path (ADR-003) — measured entry for trivial changes](REFERENCE.md#fast-path-adr-003--measured-entry-for-trivial-changes)
- [Golden coverage (ADR-006) — the veto knows what a golden actually covers](REFERENCE.md#golden-coverage-adr-006--the-veto-knows-what-a-golden-actually-covers)
- [Spec-drift (ADR-005) — the spec maintenance tax, made visible](REFERENCE.md#spec-drift-adr-005--the-spec-maintenance-tax-made-visible)
- [Operability (ADR-048) — release, reset and the RUNBOOK are part of done](REFERENCE.md#operability-adr-048--release-reset-and-the-runbook-are-part-of-done)
- [QA-tool readiness — `qa-tools-check` (ADR-051)](REFERENCE.md#qa-tool-readiness--qa-tools-check-adr-051)
- [Witnessed test evidence (ADR-055, 2.10.0) - who wrote this report?](REFERENCE.md#witnessed-test-evidence-adr-055-2100---who-wrote-this-report)
- [Witnessed QA reviews (ADR-056 R2', 2.11.0) - which tree did the reviewer see?](REFERENCE.md#witnessed-qa-reviews-adr-056-r2-2110---which-tree-did-the-reviewer-see)
- [Review pace (ADR-062, 2.16.0) - how much review does this change need?](REFERENCE.md#review-pace-adr-062-2160---how-much-review-does-this-change-need)
- [Parallel slices (ADR-063, 2.17.0) - which slices of one change can run at once, and does the merge hold?](REFERENCE.md#parallel-slices-adr-063-2170---which-slices-of-one-change-can-run-at-once-and-does-the-merge-hold)
- [Project language (ADR-064, 2.18.0) - what the agent says, and what the documents say](REFERENCE.md#project-language-adr-064-2180---what-the-agent-says-and-what-the-documents-say)
- [Model-checked designs (ADR-061, 2.15.0) - did anyone check the design before the code?](REFERENCE.md#model-checked-designs-adr-061-2150---did-anyone-check-the-design-before-the-code)
- [Human acts and the PR gate (ADR-058, 2.12.0) - who lifted it, and who opened that PR?](REFERENCE.md#human-acts-and-the-pr-gate-adr-058-2120---who-lifted-it-and-who-opened-that-pr)
- [Evidence origin (ADR-007) - green, but green at *what*?](REFERENCE.md#evidence-origin-adr-007---green-but-green-at-what)
- [Clean-room (ADR-008) - verify the commit, not your tree](REFERENCE.md#clean-room-adr-008---verify-the-commit-not-your-tree)
- [Curation (ADR-009/010) - candidates in quarantine, verdicts on the record](REFERENCE.md#curation-adr-009010---candidates-in-quarantine-verdicts-on-the-record)
- [Oracle divergences + roundtrip (slice 2)](REFERENCE.md#oracle-divergences--roundtrip-slice-2)
- [Agent-origin markers — ask for DECISIONS, never for INFORMATION (ADR-044)](REFERENCE.md#agent-origin-markers--ask-for-decisions-never-for-information-adr-044)
- [Field truth for greenfield — `corpus-run` (ADR-046)](REFERENCE.md#field-truth-for-greenfield--corpus-run-adr-046)
- [The smoke run as measured evidence — `smoke-ingest` (ADR-047)](REFERENCE.md#the-smoke-run-as-measured-evidence--smoke-ingest-adr-047)
- [Profiler (ADR-067, 2.20.0) - where did this feature's time go?](REFERENCE.md#profiler-adr-067-2200---where-did-this-features-time-go)
- [Security gate (ADR-068, 2.22.0) - is there a secret or a fixable CVE on the branch?](REFERENCE.md#security-gate-adr-068-2220---is-there-a-secret-or-a-fixable-cve-on-the-branch)
- [Method guard (ADR-069, 2.23.0) - did the agent leave the method, and did a human say so?](REFERENCE.md#method-guard-adr-069-2230---did-the-agent-leave-the-method-and-did-a-human-say-so)
- [Quality floor (ADR-070, 2.25.0) - did the three quality tools review the code that ships?](REFERENCE.md#quality-floor-adr-070-2250---did-the-three-quality-tools-review-the-code-that-ships)
- [Executive acceptance view (ADR-072) - what does the acceptance report say, in one page?](REFERENCE.md#executive-acceptance-view-adr-072---what-does-the-acceptance-report-say-in-one-page)
- [Witnessed static evidence (ADR-073, 2.28.0) - who ran this analyzer?](REFERENCE.md#witnessed-static-evidence-adr-073-2280---who-ran-this-analyzer)
- [Review precision (ADR-077) - which findings were wrong, per tool and per release?](REFERENCE.md#review-precision-adr-077---which-findings-were-wrong-per-tool-and-per-release)
- [Architecture fitness (ADR-078) - does the declared boundary hold?](REFERENCE.md#architecture-fitness-adr-078---does-the-declared-boundary-hold)
- [Environment problems (ADR-084) - what did the environment keep from being verified?](REFERENCE.md#environment-problems-adr-084---what-did-the-environment-keep-from-being-verified)
- [Rules without a test (ADR-086) - which rules of the CONSTITUTION does no measured criterion cover?](REFERENCE.md#rules-without-a-test-adr-086---which-rules-of-the-constitution-does-no-measured-criterion-cover)


## Fast-path (ADR-003) — measured entry for trivial changes

A one-line fix should not pay the ceremony of a schema migration. `fastpath-eval` grants the
shortcut from **measured signals**, never from anyone's opinion of "small":

```bash
python qa_ledger.py fastpath-eval --repo <name> --json            # dry-run: verdict only
python qa_ledger.py fastpath-eval --repo <name> --intent "fix: x" # records it in the ledger
```

Config (`defaults.fast_path`; absent block = feature off, behavior identical to earlier
releases): `max_files_changed` (3) and `max_loc_delta` (80) measured from
`git diff --numstat` against the merge-base with `origin/main` (fallback `main`) **plus
untracked files** — a new file is still a change; `protected_paths` globs deny regardless of
size; `require_asserting_test` caps readiness while a fast-path run has no measured test.

**Fail-closed:** no git, no resolvable base, no config → `DENY` with the reason named.
"Could not measure" never grants the shortcut. **Escalation:** re-running `fastpath-eval`
mid-run (the devloop does, before the PR step) with thresholds now exceeded flips the run to
`ESCALATED` through the standard escalation machinery — the derived phase blocks `pr-ready`
and readiness is capped until a human runs `resolve-escalation`, after producing the ADR +
ACCEPTANCE the change turned out to deserve. **The override is asymmetric (INV-RIGOR-02):**
you can always force the full path; nothing can force `ALLOW` over a measured `DENY`.

## Golden coverage (ADR-006) — the veto knows what a golden actually covers

A golden freezes behavior. Changing code a golden exercises is never a trivial change — but
until the engine knew WHICH source files a golden covers, that veto could not be measured, so
ADR-004 deferred it rather than ship a gate that pretended. `golden-coverage` builds the
mapping **by measurement**:

```bash
python qa_ledger.py golden-coverage --harness tests/golden/harness-x.py --golden tests/golden/x.approved.json
```

It runs the harness under `coverage.py` and records the source files that actually executed
into `golden.coverage.json` at the repo root (same convention as `golden.scrub.json`). The
harnesses drive their subject through a **subprocess**, so instrumentation is injected into
every python they spawn — measuring only the parent would record nothing and produce an empty
map, which would read as "this golden covers nothing".

Then, **opt-in**, the fast-path grows a `golden_touched` signal:

```json
"fast_path": { "forbid_when_golden_touched": true }
```

Absent or `false` → the veto does not exist and behavior is identical to earlier releases.
Declared → **fail-closed**: touching a mapped file denies (naming the golden and the file), and
so does a missing manifest, because "could not measure" never grants the shortcut. A malformed
manifest exits 2 rather than degrading into a silent "no mapping". Every verdict carries the
capture commit and tool version in the signal's `source` — provenance, not a freshness gate:
an aged map's real risk is a false negative, which cannot be detected without re-capturing.

Two honest limits (ADR-006): `coverage.py` is Python-only, so a harness in another language
cannot produce a map — declaring the veto there yields a permanent `DENY`, and the remedy is
not to declare it. And **file** granularity over-fires on monolithic files: in a repo whose
engine is one large module, the veto fires on nearly every change to it. When it errs, it errs
toward more ceremony, never less.

**Approving a capture is copying a file** (2.31.0, ADR-088). When a capture has no approved file, the text output of
`golden-diff` prints once, after the list, the command a human runs in their own terminal, for PowerShell and for a POSIX
shell, with the real names of the first one: the received file is copied to the approved name. An answer in the chat
approves nothing and the agent never runs it. The exit codes (0 clean, 1 something missing or different, 2 no capture) and
`--json` are as they were. `golden-diff` reads only files: it needs no ledger and no config.

## Spec-drift (ADR-005) — the spec maintenance tax, made visible

Specs rot silently: the code moves and `SPEC.md` stays where it was. `spec-drift` detects
that lag **mechanically** — and reports it as **advisory, never a gate**, because whether an
older spec still covers newer code is a relevance judgment, and a guess advises.

```bash
python qa_ledger.py spec-drift --repo <name> --json   # advisory report; exit 0 always
```

It searches `repos[<name>].path` first and the **config root** (where `uscha.config.json` and the
ledger live) second, and the report NAMES which of the two it read (`spec_source`). A monorepo
keeps ONE `SPEC.md` at the root and it governs every repo — before 2.2.0 that case answered "no
spec documents", which reads exactly like "no drift".

Map specs to code with a `governs:` glob list in the frontmatter of `SPEC.md` and each
`docs/adr/*.md`:

```markdown
---
governs:
  - src/payments/**
  - db/**
---
```

Per document: **`SPEC_STALE`** when governed code outran the spec by more than
`defaults.spec_drift.max_lag_days` (default 30), listing the newer files; **`CLEAN`** when it
did not; **`UNMAPPED`** when there is no `governs:` frontmatter *or its globs match nothing*
— absence of a mapping is absence of measurement, not "no drift"; **`UNTRACKED`** when the
spec has no commit date to compare; **`NO-CODE`** when it declares `governs: []`, i.e. a
decision that governs no source (negative ADRs) — a declaration, not an omission. The latest run lands in the ledger (`spec_drift`) so the
mirador can surface it. No readiness impact, no exit-code gate: a stale spec is a prompt for
a human conversation, not a blocked pipeline.

## Operability (ADR-048) — release, reset and the RUNBOOK are part of done

A field finding, twice: release by CI, the reset/seed script and the RUNBOOK arrived in the
**last week** of two projects. The devloop named all four in phase 8 prose, and a narrated
dimension is not a weak gate — it is an absent one. `operability` reads them as FACTS in the tree:

```bash
python qa_ledger.py operability --repo <name> [--json]   # exit 0 always
```

| check | `ok` when |
|---|---|
| `ci` | a `.github/workflows/*.yml` step runs the repo's **configured** test command (`repos[R].test_command`, else `defaults.test_command_<type>`) — verbatim, or its first token beside a test-ish subcommand |
| `release` | a workflow publishes or attaches an asset: `softprops/action-gh-release`, `actions/upload-release-asset`, `gh release create`, `gh release upload`, `gh release`, `npm publish`, `twine upload` |
| `runbook` | `docs/RUNBOOK.md` (or `RUNBOOK.md`, or `defaults.operability.runbook`) exists AND names start/boot, config, rollback and smoke — EN or ES, case-insensitive; the absent ones are NAMED |
| `seed` | `repos[R].operability.seed_command` or `defaults.operability.seed_command` is declared, and its script is on disk when the command names a path |

Repo path first, **config root** second (`realpath` on both sides), and the output NAMES which it
read. It never executes anything. A CI system it does not read — GitLab, Jenkins, Azure — is
reported `unknown`, never green and never red.

The POSTURE is your risk profile's, not the kit's. `defaults.operability.gate` is `false` by the
engine's default and `true` on presets **C, D and E**:

- **advisory** (A, B, or no profile): the record caps nothing, blocks nothing, and never joins the
  `N ok` count in `readiness`;
- **gate** (C, D, E): a `missing` check is a BLOCKER — readiness capped ≤ 65, convergence blocked,
  and `phase --require pr-ready` refuses **naming** the missing check.

`readiness` prints one conditional line and stays silent with no record:

```
--- operability: ci ok · release missing · runbook ok · seed missing (advisory)
```

Nothing is graded. The engine can see that a `## Rollback` heading exists; whether the procedure
under it is correct is yours.

## QA-tool readiness — `qa-tools-check` (ADR-051)

Phase 3 runs QA tools the kit ORCHESTRATES but does not ship (`qa_tools_order`, default
`code-review → judgment-day → improve`). Nothing used to check they were installed — a loop could
converge trusting a tool that never ran. Now each tool is RESOLVED to a source:

```bash
python3 $QL qa-tools-check --repo <name> [--json]   # exit 1 when a tool is MISSING
```

| Source | What it means |
|---|---|
| `project-skill` / `global-skill` | `./.claude/skills/<name>/SKILL.md`, or `<root>/<name>/SKILL.md` under any agent skills root the installer knows — `~/.claude/skills` (or `$CLAUDE_CONFIG_DIR/skills`), Codex and pi `~/.agents/skills` (one folder, reported as `codex/pi`), the Codex plugin of 2.30.0 and before `~/plugins/uscha/skills`, cursor, copilot, gemini, cline (path + sha256 + the root that hit reported) |
| `plugin` | an installed **and enabled** plugin provides it (skill or command), bare or `<plugin>:<name>` |
| `builtin-assumed` | the name is a harness built-in (`code-review`) — assumed, reported honestly as *not measured*, never a false clean and never a block |
| `declared-external` | you listed it in `defaults.qa_tools_external` (a human declaration, never profile-owned; precedence is per key: a LIVE `uscha.config.json` that declares it — an explicit `[]` included, which withdraws it — wins over the ledger's frozen copy, so declaring it after `init` needs no re-init, while a live file that omits it leaves the frozen declaration standing — origin `live-config` / `frozen` / `default`, the same in `doctor`; a live value of the wrong shape is refused by name) |
| `MISSING` | none of the above |

Only **MISSING** blocks, under **every** profile: a `missing` tool persists `gate:qa-tools` as a
BLOCKER — readiness capped ≤ 65, convergence blocked, and `phase --require pr-ready` refuses
**naming** the tool. "A declared tool is not installed" is a fact, not an opinion, so there is no
profile knob; `qa-tools` is a FACT kind written only by `qa-tools-check` — there is no
`log-gate --kind qa-tools` door (refused, exit 2), because the engine measures this fact itself.
With no `qa_tools_order` declared there is nothing to resolve — UNMEASURED, never a pass.
`log-step` stamps every step with its tool's resolved source; a MISSING step is recorded
`unverified` and cannot satisfy convergence — and stays so after you install the tool: re-log it.
Ledgers written before 2.6.0 carry no provenance and load unchanged.

## Witnessed test evidence (ADR-055, 2.10.0) - who wrote this report?

Until 2.10.0 the engine read JUnit and coverage reports BY PATH and could not tell who wrote a
file: two hand-typed XML files over a module that raises on every call reached `pr-ready`, 100%
acceptance and SEALED. Now the engine is the witness. `qa_ledger.py test-run --repo R` runs the
test command the project DECLARED (`repos[].test_command`, else `defaults.test_command_<type>`;
the live `uscha.config.json` wins over the ledger's frozen copy), hashes the report files before
and after, records the run in `test_runs` (command, shell, commit, source-tree stamp, exit code,
the reports it wrote) and ingests them in the same call. There is no `--run` flag, and nothing
declared is exit 2 -- the kit never guesses a command. A report is BORN of the run iff it was absent
before, or its bytes, its file id (`st_ino`, both nonzero) or its `mtime_ns` changed: the file's own
stat before the run against after it, never a clock and never the run window (ADR-066, 2.19.0). A
clean build that deletes and regenerates identical reports reads PASSED; a command that touches
nothing reads NO_REPORT, exit 2, and the message says to clean the report directory before the run.
Coarse mtime with a reused file id (FAT, HFS+, some network mounts), or a writer that restores the
old mtime, falls back to `unchanged` (a `NO_REPORT`). The rule fails OPEN the other way: it attests that the
declared command rewrote the report during the run, not that it ran the tests -- a declared command that
touches or copies stale reports (a cache restore, `touch reports/*.xml`, a checkout of old reports) reads
born and `test-run` records PASSED. What stays trusted is the declared command, a config line a reviewer reads.

`phase`, the acceptance count and the seal honor only a report born of a recorded run whose
source tree is still the tree now (committing exactly that tree is not a change; a source edit
is, at read time, without a new snapshot). A report written, copied or edited by anything else is
listed as unattested and its criterion reads UNMEASURED. A run that exited non-zero while its
reports read green blocks. Coverage is witnessed the same way. Ledgers from before 2.10.0 load
unchanged, but their evidence is refused until one `test-run` per repo. A suite that only runs in
CI declares `test_site: "ci"`: CI runs the same `test-run` + `phase --require pr-ready` against
the committed ledger. What stays trusted is the declared command: provenance proves "this command
ran at this tree and wrote these bytes", never that the command tests anything -- it is a config
line a reviewer reads, and a `tests > 0` with `test_loc == 0` contradiction is flagged (advisory).

**Which testcase closes which criterion (ADR-036).** A criterion id is `AC-<n>` or `AC-<FAMILY>-<n>`, where the family starts with a
letter: `AC-BC-07`, `ac_bc_7` and `AC_BC_7` in a testcase name are one id. The family needs a separator on both sides (`testACBC07` is no tag),
and `AC-7-x` is still the bare `AC-7`. `--section TEXT` (`readiness`, `dashboard`, `top`) counts one part of the acceptance file: a heading whose
text is TEXT (any case) selects its section and its subsections; with no exact heading, every heading that contains TEXT.

**The seal (ADR-038) and its tolerance (ADR-039).** `check-terminado` recomputes from the ledger and the tree whether the recorded evidence still
belongs to the code on disk: exit 0 sealed, 1 broken, 2 UNMEASURED. A change outside the source (docs, the ledger, the reports) seals with a
`note` naming what moved, and every ingested report must still hash to what was recorded. A report older than the source by the clock alone
is still current when its bytes are the recorded ones and git shows no source change since that snapshot's commit, so a clone or a checkout
that re-dates files un-measures nothing. The quality floor (ADR-070, below) adds what the seal asks of reviews, tests and static evidence.

**Concurrent writers (2.19.0, ADR-065).** Several commands may write one ledger at the same time -- a
review during a test run, parallel slices. Every command that writes holds an OS lock on the sidecar
`QA-LEDGER.json.lock` for the whole command (the kernel releases it if the holder dies; the file is
permanent and git-ignored by the `.gitignore` `init` generates -- an existing one is never edited and
`doctor` advises). A waiting command prints who holds it; `USCHA_LEDGER_LOCK_TIMEOUT` (seconds, default
120, `0` = fail fast) bounds the wait, and on timeout the command exits 2 naming the holder and writes
nothing. `test-run`, `cleanroom`, `model-check --run`, `corpus-run` and `bootstrap-oracle` run their
external process WITHOUT the lock -- a test command may call the engine on its own ledger -- then
reload the ledger under the lock, re-validate, allocate their ids and save, so what other commands
wrote meanwhile is kept. If the record cannot land, it goes to
`QA-LEDGER.json.recovery-<command>-<stamp>-<pid>.json` (evidence for a human: run the command again) and
the command exits 2. `_save` also refuses, naming the cause, a ledger that changed since the command
loaded it. The protection is complete only when every writer runs 2.19.0 or later: an engine at 2.18.3
or older takes no lock, and `doctor` says so.

## Witnessed QA reviews (ADR-056 R2', 2.11.0) - which tree did the reviewer see?

`log-step` counts are narration, and until 2.11.0 a step also carried the tree it was LOGGED at,
not the tree the tool REVIEWED -- the SKILL's order (review, fix, test, log) makes those differ on
every pass that fixes something. A TLA+ model check found the consequence: flag v0, fix, review v1
clean, revert to v0, re-test, and the loop read `pr-ready` on the code a tool had flagged, with no
lie anywhere. So a pass now starts with `qa_ledger.py review-start --repo R --tool T --iteration
N`, which stamps the tree the review starts on and prints `RV-n`, and is logged with `log-step
--review RV-n`. A step without one is unwitnessed and never counts. Convergence then reads three
rules off reviewed trees: the latest review of each tool saw the source on disk now (a late edit
means that tool runs again; since ADR-083 the completion floor's comparison answers this, see
"One definition of changed code"); a gated finding closes only on a later clean review of different
source or -- for steps before 2.14.0 -- of a changed `ISSUES-DEFERRED.md` (since 2.14.0, by id: see below;
reported as "deferred, not fixed"); and a clean
verdict on exactly the content an earlier review flagged contradicts the record. What this does
NOT prove: that the review ran, or that a fix addresses a given finding -- only that every verdict
is about the tree it claims, and that the verdicts do not contradict each other. Ledgers from
before 2.11.0 keep their steps' 2.10 semantics until a tool's first witnessed step.

Since 2.14.0 (ADR-060) a gated finding is deferred BY ITS ID: `log-step --gated-ids` names the
gated findings, `ISSUES-DEFERRED.md` carries one `- defers: <tool>/<id> -- <why>` line per deferred
one, and the debt closes by deferral only when every id also has a `confirm-deferral` -- a HUMAN
act recorded in the ledger and refused in an agent's shell -- with its line present at the clean
review and now. A confirmation covers the gated steps logged before it -- a later finding reusing
the id needs its own. Any other change to the file, or a line inside a code fence or an HTML
comment, closes nothing; a gated step logged without ids closes only by a fix; steps from before 2.14.0 keep the whole-file rule and `readiness` names them. The
ids are narrated like the counts: what is guaranteed is that the deferred id is the reported one
and that a human confirmed it.

## Review pace (ADR-062, 2.16.0) - how much review does this change need?

Until 2.15.1 convergence needed the last review of EVERY tool in `qa_tools_order` to be clean on the
tree on disk, so a one-line fix restarted every tool over the whole change, a docs change paid what
the riskiest code paid, and the same finding was counted again each round. A project that declares
`review_tiers` in `uscha.config.json` (`uscha init` writes the block; `doctor` proposes it to an
existing project) gets the review pace instead. The block is read LIVE, like `qa_tools_external`
(ADR-051): a project adds it mid-run with no re-init and keeps its ledger. Without it the review
loop reads as in 2.15.1; output differs only by `doctor`'s advisory, the new help text and the
opt-in flags.

- **A tier per change.** The change's files (committed since the merge-base with the base branch --
  `origin/HEAD`, `origin/main`, `main`, `origin/master`, `master`, the first that resolves, or the one
  ref `review_tiers.base` names (2.16.1) -- plus the
  working tree; prose counts here and in every review) are matched against the `quick` / `standard` / `deep` globs;
  the tier is the highest any file reaches, and a file no glob matches gets `default`. The tier
  never drops by itself: once a `test-run`, `review-start` or `log-step` has seen a deep file,
  reverting it leaves the change deep. `review-tier --repo R --tier T` raises it (anyone); lowering
  it is a human act (`--human`, `--note`, refused in an agent's shell). `quick` runs code-review,
  `standard` code-review and judgment-day, `deep` the project's `qa_tools_order`; each is
  overridable in `review_tiers.tools`. Convergence waits for the tools of the tier.
- **The scope is assigned, not narrated.** `review-start --json` prints `tier`, `scope` (the files)
  and `whole`. A tool with no clean pass reviews the whole change; afterwards only the files changed
  since its last clean pass, plus every file the rule below asks that tool for (ADR-083); in `deep`
  always the whole change. Paths -- globs, scope, ids -- are
  relative to the repo's configured `path`, not the git root. If no base branch resolves while the
  branch has commits, `review-start` exits 2 and `phase` / `converged` refuse (fail closed). A project
  whose trunk is `develop`, `trunk` or a release branch sets `review_tiers.base` (a git ref such as
  `develop` or `origin/develop`): when set it is the ONLY base -- no fallback list -- and one that does
  not resolve fails closed the same way, naming the ref and the key. A value that is not a nonempty
  string is refused naming the file; `init` does not write it.- **Convergence in `quick` and `standard`**: every tool of the tier had a review of the whole
  change, its latest review is clean on the tree on disk, and every file changed after a tool's
  clean pass was reviewed clean again, after it, by THAT tool (a clean pass of another tool clears
  nothing). In `deep` it is the 2.15.1 rule over the tier's tools, plus each tool's last review
  covering the whole change. `phase` names the tool in every refusal, and the file whenever a file is
  the cause.
- **A finding names its file.** A gated step needs `--gated-ids <path>:<rule>,...` (the path relative
  to the repo's `path`). Each id closes on its own: a later clean review that covered its file and in
  which that file changed, or its confirmed deferral (no coverage needed); fixing one id of a step
  never closes its siblings. A clean review that covered a file unchanged contradicts that id; a
  clean review of other files closes nothing. The
  file is narrated like the count: what is guaranteed is that the review which closes it was
  assigned that file.
- **Counted once, measured, capped.** An id the tool already logged prints `repeat` and is not new
  yield. `log-step --rejected N` (optional) records what the author judged the tool wrong about (`--rejected-ids`, ADR-077, names which: see Review precision below);
  `readiness` prints an advisory `review yield` line per tool (rounds, distinct gated ids, repeats,
  rejected; `review_yield` in `--json`) and nothing gates on it. After `review_round_cap` (default
  3) gated rounds of one tool with no clean round of its own between, or gated review cycles
  (iteration numbers) across the tier's tools with no clean cycle between, `review-start` and
  `log-step` exit 2 and ask for an `escalate`; a human's `resolve-escalation` restarts the count.
  Iteration numbers are narrated: a round that reuses the latest one finishes that cycle.
  `production-finding --should-have-caught <test|static|review|model|human|none>` (optional) is
  counted per layer in `readiness --json` (`escapes_by_layer`).

The design was model-checked with TLA+/TLC before the code (`docs/review-pace/models/`): decision 2
as first written let a flagged finding ship with an honest agent, which is why a finding carries its
file and the debt reads that file. Every counterexample is replayed against the engine (AC-RP-18..25).
The model carries a single located finding, so it cannot see two ids of one step: the engine closes
each id on its own (AC-RP-30), a rule the model does not check.
A green model proves no violation OF THE MODEL at the bounds checked, not that the engine is
correct; two tools were checked only where the bound allowed. A fix that breaks a file it did not
touch is seen only by the tests.

## Parallel slices (ADR-063, 2.17.0) - which slices of one change can run at once, and does the merge hold?

A change is often cut into slices that never touch each other, and the devloop built them in series.
Parallelizing them by hand (one git worktree and one agent session per slice) worked, but the kit
saw none of it: it did not know the slices were disjoint and did not require the merge of branches
that never saw each other to be measured. Green per slice does not prove green together. With a
`SLICES.md` the engine says what can run at once and governs what runs. **The engine never launches
anything**: no worktree, no session, no merge -- git is only read (`rev-parse`, `merge-base`,
`rev-list`, `diff`, `diff-tree`). The agent or the platform creates them. A project with no
`SLICES.md`, no `slices` config and no slice record in its ledger reads and writes as in 2.16.1.

- **Declared in `SLICES.md`**, beside `uscha.config.json`. A level-2 heading is a slice id (letters,
  digits, `-`, `_`); inside its block `paths:` (required; globs relative to the slice's repo path),
  `acceptance:`, `after:` (slice ids it needs) and `repo:` (a repo of the config; default the first)
  are comma-separated; anything else is prose. The file is refused (exit 2, naming the slice) for a
  slice without paths, a duplicate id, an unknown `after`, an `after` cycle, a `repo` the config
  does not declare, or an absolute or `..` path. Config, read live: `slices.parallel` (`offer`, the
  default, or `auto`) and `slices.max_parallel` (default 5).
- **`slice-plan [--json]`** is read-only. It lists each slice with its status (`planned`,
  `running` when branch `slice/<id>` exists, `integrated`, `dropped`) and which can start now:
  `planned`, every `after` integrated, globs disjoint from every running slice of the same repo
  and from those already picked, at most `max_parallel` running. Each startable slice is marked
  `offer` (propose it to the human) or, with `auto`, `launchable` (launch it, and ONLY what is
  marked, never your own reading that slices look independent); `blocked_by` names why not
  (`after:<id>`, `overlap:<id>`, `cap`). Two globs overlap when the literal prefix before the first
  wildcard of one is a prefix of the other's: conservative, a false overlap only delays a launch. A
  slice whose repo is not a git repository is refused, naming the repo.
- **One ledger per slice.** Slice S works on branch `slice/S` and writes `QA-LEDGER.S.json` beside
  the main ledger, so slice ledgers never conflict at merge. `review-start` and `log-step` on a slice
  ledger refuse (exit 2, naming both slices) while an `after` slice is not integrated in the main
  ledger, or is integrated but its merge is not an ancestor of the slice's branch (the slice was
  built without the content it depends on; checked when both slices are in the same repo).
- **`slice-integrate --slice S`**, run on the change branch after the agent merged `slice/S` with
  `git merge --no-ff`, refuses (exit 2, ledger unchanged) when: the slice tip is not an ancestor of
  HEAD; the slice ledger has not converged (judged by its recorded cycles with tree currency at the
  slice tip -- other slices merging legitimately move the change tree); or the slice's OWN diff
  (merge-base of the merge's parents to the merged tip, never the merge commit's diff, which may
  regenerate a lockfile) leaves its declared paths, named `S -> path`. That diff is read without
  rename detection (moving a file in from outside the paths is a deletion outside them), and only the
  slice's own ledger is exempt: a slice whose diff touches the main ledger is refused. Otherwise it
  records the integration in the main ledger.
- **The gate is measured on the integration.** `phase --require pr-ready` needs a `test-run` on the
  integration commit (slice runs do not count) and every declared slice integrated or dropped, for
  every repo of a slice project. Under `review_tiers` a slice's clean review carries into the main
  ledger only for the files whose content (git blob) is the content that slice reviewed: a file the
  merge regenerated or a conflict the agent resolved stays unreviewed, is named, and is the whole of
  the next review's scope. A tool is credited only with the files of the slices that carried that
  tool, and only the tools of the slice's tier carry. Without `review_tiers` nothing carries and the
  integration converges under the ordinary rules. SLICES.md and the sibling `QA-LEDGER*.json` files are bookkeeping, not
  review content, in a slice project.
- **`slice-drop --slice S --human NAME --note TEXT`** is a human act (exit 2 in an agent's shell) and
  a scope change: it is recorded. It refuses a slice whose merge is already in the change branch (its
  tip is an ancestor of HEAD and a file of its own diff still holds the slice content): pass
  `slice-integrate`, or revert the merge first. A slice that started but whose branch was deleted is
  refused too (the engine cannot prove the content is out): restore `slice/S` first, then the
  ordinary check applies. A
  change whose every slice was dropped converges under the ordinary rules. A slice ledger with no
  `SLICES.md` beside it, in a slice project, is refused at `review-start` / `log-step`.

The design was model-checked with TLA+/TLC before the code (`docs/parallel-slices/models/`); the
model broke a drop after a merge (the diff shipped without ever passing `slice-integrate`), which is
why `slice-drop` has its guard. A green model proves no violation OF THE MODEL at its bounds. It does
not cover the revert path, a slice branch that merges the change branch in again (re-sync),
multi-repo slices, `offer` versus `auto`, the `SLICES.md` refusals or the path without
`review_tiers`: the AC-SL cases replay its counterexamples against the engine and are the only link.
Known limits: convergence is judged at the slice tip and does not read the test-run bytes of a
shared checkout (the integration suite is the gate for the sum); ancestry of an `after` slice is not
checked across repos; a slice merged by fast-forward cannot be integrated (the engine looks for the
merge commit); the carry needs a resolvable base branch.

## Project language (ADR-064, 2.18.0) - what the agent says, and what the documents say

Two optional settings in `uscha.config.json`, each a language tag (`en`, `es`, `pt-BR`, `zh-Hans`):

```json
"language": { "conversation": "es", "artifacts": "en" }
```

- `language.conversation` is the language the agent talks in. An explicit request in the session
  ("reply in French") wins; with no setting the agent mirrors the operator, as before.
- `language.artifacts` is the language of the method's documents (SPEC, ADRs, ACCEPTANCE,
  CONSTITUTION, RUBRIC, HANDOFF, CONTEXT, RISKS, the sysdoc deck) -- forward only: existing
  documents are never translated unless a human asks. Code, comments, commits and test names stay
  English.
- A missing key or setting means `en`. `uscha init --language X` writes both;
  `--conversation-language X` / `--artifacts-language X` write one each; no flag writes no key.
- The block is read live (no re-init, the ledger is kept). A value that is not a tag, or an unknown
  key, makes every command exit 2 naming `uscha.config.json` and the key (the one in the current
  directory, read before any subcommand -- `doctor` included, for a bad `language` block). `doctor` always prints
  `language: conversation=<tag> (<origin>), artifacts=<tag> (<origin>)`; a valid setting never changes
  its exit code. Tags are checked for shape and not case-normalized: `EN` is accepted and shown as `EN`.
- The engine's own output and every token it parses (AC ids, frontmatter keys, labels) stay English
  in every project; the agent translates when it talks.

**The language is an instruction, not a fact gate.** The generated orientation block tells the agent
what to do; the engine validates the setting and shows it, but it cannot see which language the
agent replied in or a document was written in. An agent that ignores it is caught by the human, not
by the engine.

## Model-checked designs (ADR-061, 2.15.0) - did anyone check the design before the code?

A design with state and rules -- a lifecycle, a gate, something that opens and closes -- can be
model-checked with TLA+ before it is built. From the ADR a project names in
`model_check.from_adr` (`uscha init` writes it: `ADR-001`, or the next free number), every ADR
declares `model: required` (with a `docs/<feature>/models/models.json` manifest) or `model:
not-needed -- <reason>`. `qa_ledger.py model-check` checks the field and the manifests without Java;
`model-check --run` runs TLC -- your JDK 11+ and `tla2tools.jar` v1.7.4, verified by sha256 (without
them the models read UNMEASURED), or the runner you declare in `model_check.tlc_cmd` -- and records
each run in the ledger, stale once its module, config or manifest entry changes (an ad-hoc
`--tlc-cmd` runs but records nothing). `readiness` names what is missing; with `"mode": "gate"` it blocks `pr-ready`. A
green model proves no violation OF THE MODEL at its bounds; the RED case each counterexample replays
is the only link to the code. Born in this repo (ADR-059): in 2.11.0 and 2.14.0 the models found
holes neither the code nor a fresh reviewer had seen.

**Getting the jar (ADR-075).** `qa_ledger.py model-check --fetch-tlc` downloads the pinned
`tla2tools.jar` v1.7.4 to `~/.uscha/tlc/1.7.4/tla2tools.jar` (one folder per version). It is run by a
human, never by another verb: `model-check --run` never fetches by itself, and it does not combine with
`--run` or `--json`. It opens one https URL, the pinned one (no URL, source or "skip TLS verification"
option exists), follows a redirect only to another https target, stops after 60 s without an answer and
cuts a download over 64 MB. It writes a temp file in the destination folder, checks the sha256 against the
pin (`model_check.jar_sha256` when you set it) and only then renames it into place, so the destination
never holds an unverified file; every failure (network, timeout, certificate, size, sha, an unwritable
folder) exits 1 with the reason and leaves no file. A jar already there with the right sha is left alone
(exit 0, "already present"); one with another sha is never overwritten (exit 1, the file named). `--run`
looks for the jar in this order: `--jar`, then `model_check.jar`, then that default path -- no other
folder is searched -- and verifies the sha256 of whichever it uses. `doctor` always shows one advisory row,
`model checking (optional)`: the java version, and the jar at the default path as `ok`, `sha mismatch` or
`missing`, with the fix (`model-check --fetch-tlc`, or "install a JDK 11+"); its exit code does not move.
A corporate proxy that intercepts TLS makes the fetch fail by design: obtain the jar another way and pass
`--jar`.

**One manifest at a time (ADR-076).** `model-check --manifest PATH` (repeatable) limits both the check and
`--run` to the named manifests, so one model can be re-measured without running every other. A path
resolves against the working directory, then the root, and must be a declared manifest (a
`docs/<feature>/models/models.json`); one that is not, or does not exist, is exit 2 naming it. With the
flag the check reads only the ADRs whose `model_manifest` is one of the named ones; naming every manifest
prints what naming none prints, and without the flag nothing changes.

`check-terminado` and `top --json` seal EVERY configured repo since 2.11.0 (ADR-057): one verdict
line per repo, the exit code of the aggregate, and a `repos[]` detail only when there are several
(a single-repo payload is byte-identical to 2.10).

## Human acts and the PR gate (ADR-058, 2.12.0) - who lifted it, and who opened that PR?

Four commands lift the `escalated` phase: `resolve-escalation` and the `--resolve` of
`production-finding`, `spec-doubt` and `spec-change-request`. Each now requires `--human NAME
--note TEXT`, records `resolved_by`, `resolution_note` and `human_declared: true`, and refuses
(exit 2, nothing written) when the process carries a known agent-shell marker -- today
`CLAUDECODE` or `CLAUDE_CODE_ENTRYPOINT`, which Claude Code sets in its Bash tool (presence
counts, an empty value included). `init` also refuses to re-initialise a ledger that still holds an
open human gate. Resolutions recorded before 2.12.0 load
and `readiness` names them ("actor not recorded"); `curate` keeps its OS-user default and records
`human_source: flag | os-user`. What `--human` proves: a name and a reason were typed, outside a
known agent shell. Not identity -- an agent can unset the variable, and other harnesses expose no
marker the engine knows.

On the Claude target the installer also registers `hooks/guard-pr-gate.py`: while the read-only
`qa_ledger.py pr-gate --cwd <cwd>` says a repo mapped to the cwd is not `pr-ready`, it blocks
`gh pr create`/`gh pr new` without `--draft`, `gh pr ready`, and a forge MCP create without
`draft: true`. A draft passes; "ready for review" stays the human's act in the forge. The ledger is
found up from the cwd, in a control folder beside the repo that maps it (`"path":
"../backend-api"`), or at `USCHA_LEDGER`; none -> allow; a ledger without a readable engine ->
block. A ledger that configures no repo is not green either: `pr-gate` exits 1 with `ok: false`, `repos: []` and a
`reason` naming `init --add-repo`, and the hook blocks a ready PR with that reason (no ledger at all stays allow). A draft opened while red is recorded with
`pr-opened-not-ready` and printed by `readiness` as an EXCEPTION. `doctor` reports `pr_guard:
enforced | advisory` beside `golden_guard`. Like the golden hook it reads the call, not its effects:
`gh api`, a script or a browser get through.

**The golden guard (INV-GOLDEN-01, `block-approved-writes.py`) reads paths, not text** (2.22.0,
AC-GG-01..07). Write, Edit, MultiEdit and NotebookEdit are judged on the path argument only: its
basename ends in `.approved` or `.approved.<ext>`, any case. `content`, `old_string` and `new_string` are
never read, so ordinary code (`PaymentState.APPROVED`) writes freely. In Bash the command is split into
tokens and a golden is a PATH token (`x.approved`, `x.approved.json`, `dir/x.approved`, quoted or globbed)
that a command able to write (default-deny, unchanged) names; the exact uppercase `.APPROVED` without a
directory reads as an enum constant and passes (a stated gap: `cp a.received.json a.APPROVED.json` is not
caught in Bash). Any other tool is read on path-like keys only (`path`, `file_path`, `filename`,
`destination`, `source`, `target`, ...); Agent and Task write nothing themselves. An unparseable payload
still blocks. `install` retires a legacy `block-approved-writes.ps1` registration and reports it;
`doctor` warns (`legacy_hook_registered: true`, a key present only then) while one is left.

## Evidence origin (ADR-007) - green, but green at *what*?

Freshness compares file mtimes, so the ledger could say "tests green" without being able to
say which commit that was true of. Every snapshot now stamps where it came from:

```json
"origin": { "commit": "5d17cf4...", "dirty": false }
```

Measured with `git rev-parse HEAD` and `git status --porcelain` in the repo path. **Untracked
files count as dirty** - an untracked file the suite depends on is exactly the contamination
worth recording. **No git, no repo -> both `null`**, and `dirty: null` never reads as clean:
a tree state nobody could measure is not a clean one.

Advisory throughout: `snapshot` prints `origin=<sha8>/<clean|dirty|unknown>`,
`dashboard --json` carries `evidence_origin` when a snapshot has one, `/uscha-status` says one
line when the latest evidence was dirty. Readiness, phase and convergence are untouched -
knowing a tree was dirty does not tell you the evidence is wrong, only that it was not
produced from a commit alone. The git-worktree clean-room that would answer the stronger
question is deliberately deferred; ADR-007 records why.

## Clean-room (ADR-008) - verify the commit, not your tree

A suite can pass in your working tree *because of uncommitted state* and fail against the
commit alone. The ledger records that as measured, with provenance true of the TREE and not of
the COMMIT that will merge.

```bash
python qa_ledger.py cleanroom --repo <name> --run "<your test command>" [--setup "npm ci"]
```

It creates a detached `git worktree` of the commit, verifies it is clean by construction, runs
what you gave it, records `ref` / `worktree_sha` / `status` / wall-clock, and removes the
worktree unconditionally (a zombie worktree is a defect). Status is specific:
`GREEN`, `RED`, `SETUP_FAILED` (a bootstrap failure is not a failing suite),
`WORKTREE_FAILED`, `WORKTREE_DIRTY`.

**The engine never decides what to run.** The command arrives via `--run`, the same contract
`golden-coverage` uses for `--harness`: the engine owns isolation, the SHA binding and
cleanup, and never turns a config file into a code-execution surface. That is also why it
works for any stack - it never had to know the stack.

**Opt-in gate:** `defaults.clean_room.mode` absent or `"off"` and nothing changes. `"final"`
makes `pr-ready` require a GREEN run pinned to the current HEAD; a new commit makes the
previous run stale for the gate.

Honest limit: this is **not** a substitute for CI. A local worktree runs on your machine, your
OS, your shell - environment variance is invisible to it. Different failure class, different
instrument.

## Curation (ADR-009/010) - candidates in quarantine, verdicts on the record

Reverse discovery's brownfield entry: the agent may author CANDIDATE specs of a legacy
system - in `discovery/`, with mandatory `evidence` (`test|code|inference`) and
`confidence` frontmatter, refs the engine resolves against real files - and **nothing is
promoted without a human verdict**:

```bash
python qa_ledger.py curation-check --repo <name> [--json]
```

Verdicts live in `BEHAVIOR-LEDGER.md` (`preserve` / `fix` / `undefined`, one ADR each) -
a human-readable table with machine-enforced rules: strict shape (`exit 2` on malformed,
because under this gate a silent "no verdicts" would UNBLOCK what it guards), append-only
verified against git (revert = new row + new ADR, never an edit; latest row wins). While
any candidate lacks a verdict, `pr-ready` is blocked naming it (INV-CURATION-01) - the
quarantine is measured, not promised. No `discovery/` directory -> the feature does not
exist and nothing changes.

`curation-check` also reads the typed delta `discovery/CANDIDATE-DELTA.json` (ADR-013), the state `phase` reads:
exit 2 when it is malformed or edited, exit 1 while an observation has no verdict (the text names the first three
ids), exit 0 when every observation has one (`undefined` is a verdict). With ADR-009 candidates beside it the worst
state wins (2 over 1 over 0). `--json` keeps its keys and adds `delta` (`null` with no delta). The rendered
`CANDIDATE-DELTA.md` is a view, not a candidate, and only while `CANDIDATE-DELTA.json` is beside it (exact file
name, and only when its first line, after an optional BOM, is exactly the banner line `discover` writes, LF or CRLF; a file of that
name with any other first line (empty, blank, `---`, an edited banner) is checked like any candidate, so a malformed one is exit 2 and
named; the name is the engine's: a hand-written candidate must not use it, because `discover` overwrites that file; the name is compared exactly, so a view renamed
to another case, such as `Candidate-Delta.md`, is checked as a candidate and stays exit 2 even after `discover`: rename it back): without the JSON the view alone is reported as malformed,
saying to restore the JSON (from git or a copy) or to run `discover` again with the same `--narrated` input (that malformed entry carries `view: true` in `--json`). With both files
deleted `curation-check` finds nothing to judge and exits 0, while `promote` refuses. A JSON root that is not an object, or an
observation id that is not a string, is a named exit 2; the text line then reads `unreadable or edited`. A project with no delta gets the output it always had. Measured by T123 (AC-CU-07..09).

## Oracle divergences + roundtrip (slice 2)

A `fix` verdict means the new system must NOT match the legacy golden - and that divergence
is **declared**, never tolerated implicitly:

```json
// golden.divergences.json
{ "divergences": { "invoice-totals.approved.json": {
    "adr": "ADR-RD-003", "reason": "IVA now rounds; legacy truncated" } } }
```

`golden-diff` then reads the pair as `expected_divergence` (named, with its ADR) instead of
a blocker - and a declared pair that comes back **identical** goes red: the fix the
declaration describes is not in the output. Malformed declarations exit 2.

`roundtrip --repo <name>` is the advisory closing of the loop, v1: which promoted
candidates are traceable in the code via an embedded `uscha-spec: <candidate>` marker -
coverage by id, deliberately not semantic matching, exit 0 always.

## Agent-origin markers — ask for DECISIONS, never for INFORMATION (ADR-044)

Two field findings, one rule. **Information the tree holds is READ, never asked**: the current
version of a tracked `.md`, what a config says, whether a test exists. And **a decision the human
never made never enters scope silently** — an agent turned a global default into a tree-wide
rename that was approved by rebound inside a twenty-item summary, and had to be cancelled after
112 files had moved.

So anything the AGENT introduced — an acceptance criterion, an ADR decision item, a `HANDOFF.md`
rule — carries one trailing marker on its own line:

```
- [ ] AC-12 — when X then Y. (origin: agent)
- [ ] AC-12 — when X then Y. (origin: agent, confirmed: 2026-09-07)
```

- **No marker = human origin.** That is the default, so nothing already written is retro-tagged.
- **Confirmation is PER ITEM**, recorded as `confirmed: YYYY-MM-DD` on the same line. A
  package-level "ok" confirms none of them, which is the whole point.
- **An unconfirmed item is not in scope**: it is not implemented, not gated on, not quoted as
  agreed.
- A `confirmed:` that is not a real `YYYY-MM-DD` date counts as **unconfirmed** and is named — a
  typo must never read as a human's approval.
- A marker inside a fenced block or an inline code span (like the two above) is documentation and
  is skipped, so a file that DEFINES the grammar is not read as a finding.

What the engine does with it, on the files it already reads plus `ACCEPTANCE.md`, `docs/adr/*.md`
and `HANDOFF.md`:

```bash
python3 $QL spec-check --spec SPEC.md --acceptance ACCEPTANCE.md
#   ~ origin: 2 agent-origin item(s) unconfirmed -- AC-07 (ACCEPTANCE.md:41), D-03 (docs/adr/ADR-002-x.md:57)
python3 $QL readiness
#   --- origin: 2 agent-origin item(s) unconfirmed   (spec-check names them)
```

**ADVISORY, both of them.** `spec-check` keeps the exit code it had; `readiness` prints its line
outside the gates rollup and caps nothing, blocks nothing, and changes no score. A gate here would
need a budget the project adopted, and nobody has declared one (the 2.1.0 posture, ADR-043).
`spec-check --json` carries `agent_origin: {unconfirmed: [...], confirmed: n}`; `readiness --json`
carries the same object when there is anything to report. A tree with no marker anywhere prints
exactly what it printed before.

## Field truth for greenfield — `corpus-run` (ADR-046)

From a live greenfield build: *the parser passed every test the agent wrote, and it was wrong.*
Running the REAL corpus is what exposed it — 96.96 % before the fix, 99.645 % after. In greenfield
every test payload is invented by the agent that writes the code, so a green suite can be silent
about the inputs the world actually produces; and `characterize`/`golden-diff` have no answer
there, because their doctrine is *the old code is the truth* and there is no old code.

The corpus is **JSONL** — one object per line, `input` and `expected` required, `id` optional:

```jsonl
{"id": "inv-2019-03", "input": "...raw payload...", "expected": {"total": 1042, "currency": "EUR"}}
```

Each case runs the command once with its input on **stdin** (verbatim when it is a string,
JSON-encoded otherwise); the trimmed **stdout** is compared to `expected` — string compare, then
JSON-equal when both sides parse as JSON. A non-zero exit is a miss named with its code; a case
past `--timeout` (default 30 s) is a miss named `timeout`. File order is run order, so two runs
over one corpus report the same misses in the same places.

```bash
python3 $QL corpus-run --repo <REPO> --corpus corpus/real.jsonl --command "python -m myparser"   --threshold 99 --ac AC-FIELD-01
#   [qa_ledger] backend-api/gate:corpus: FAIL 96.96 % (3195/3295) — threshold 99 % from --threshold
python3 $QL readiness
#   --- field backend-api: corpus 96.96 % (3195/3295) < 99 % FAIL
```

- **The threshold is yours**: `--threshold`, else `repos[R].corpus_threshold`, else
  `defaults.corpus_threshold`. With **none declared the run is ADVISORY** — measured, persisted,
  gating nothing, and never counted as an `ok` gate (the 2.1.0 posture, ADR-043). With one
  declared, a run under it caps readiness ≤65 and blocks convergence like any fact gate.
- **A corpus that cannot be read is exit 2, naming the line** — missing, empty, malformed, or
  missing an `input`/`expected` key. An unreadable corpus scored as 0 % would be an unmeasurable
  input reported as a measured catastrophe.
- **`--ac AC-nn` closes a criterion MEASURED on a green run**, exactly as a green testcase does; a
  ticked criterion whose only corpus evidence is red or advisory reports `narrated_only`.
- **`log-gate --kind corpus`** records a run measured elsewhere (CI, a nightly) and is the third
  and last kind that accepts `--verdict advisory`, because the check's own default mode is
  advisory. Every other FACT kind still refuses it.
- **No weight.** `readiness` prints one conditional `field` line per repo that declares a corpus
  or ran one, and nothing else moves; the `field` *dimension* is deferred to its own ADR.
- **Never author the corpus yourself.** A corpus the agent invented is the invented input this
  instrument exists to expose.

## The smoke run as measured evidence — `smoke-ingest` (ADR-047)

From the field: *every simulator run returned an empty list, because the database had no rows —
and the smoke was reported as verified.* An empty list is a 200. Phase 7 used to end in a
paragraph — "the jar served /admin", "the simulator answered 200 in 6 ms" — and a paragraph
cannot tell "the endpoint answered correctly" from "the endpoint answered". **Evidence is
executed, not narrated.**

The contract is the smallest thing a shell script can emit — `name` and a **boolean** `ok` are the
whole mandatory surface:

```json
{"checks": [{"name": "AC-28 the jar serves /admin", "ok": true, "status": 200,
             "latency_ms": 6, "evidence": "curl -sS localhost:8080/admin | head -1"}]}
```

```bash
python3 $QL smoke-ingest --repo <REPO> --report reports/smoke.json
#   [qa_ledger] backend-api/gate:smoke: FAIL — 7/8 checks ok
#     FAIL healthz (status 503)
#     caps readiness <=65 and blocks convergence until a clean smoke
python3 $QL readiness
#   --- smoke backend-api: 7/8 checks ok, 1 failed (healthz) FAIL
```

- **A failed check is a BLOCKER**, through the same record `gate-check` writes: readiness ≤65,
  convergence blocked, cleared by a later clean report.
- **A report the engine cannot read is exit 2, naming the check or the field** — missing,
  malformed, no `checks` key, a check with no `name` or no boolean `ok`. An **EMPTY** `checks`
  list is refused too: a run that verified nothing is not a clean gate.
- **`smoke` is a FACT kind and never runs advisory.** `corpus` may (a percentage needs an adopted
  budget); `ok` is binary, so an advisory smoke would be a mandatory gate cleared by goodwill.
  `log-gate --kind smoke --verdict pass|fail|not-run` is the parity door.
- **A check named `AC-nn ...` closes that criterion MEASURED** when it is `ok` and its report
  passed — the same tag grammar a JUnit testcase name uses. A **failed** tagged check VETOES,
  exactly like a red test, and `readiness --json` reports both halves
  (`acceptance.smoke_closed`, `acceptance.smoke_vetoed`).
- **No weight.** One conditional `smoke` line per repo that ingested a report, and nothing else
  moves.
- **`templates/scripts/smoke-report-example.json`** is the reference report (three checks, one
  tagged `AC-01`). Never narrate the report: a checklist a human ticked is evidence, a checklist
  an agent wrote is not.

## Profiler (ADR-067, 2.20.0) - where did this feature's time go?

Every engine call appends ONE line to `.uscha/profile.jsonl` (next to the ledger; the directory carries its own
`.gitignore` of `*`, so no project file needs editing, and the engine also keeps it out of every tree measurement):
the call's wall time split into `startup`, `lock_wait`, `ledger_load`, `ledger_save`, `git`, `walk`, `tests`
and `tools`, with a count for each. What is left is `other Python`, computed when the log is read. It never
writes the ledger, takes no lock, and prints nothing: stdout, stderr and the exit code are byte-identical
with `USCHA_PROFILE=0`, and a failed write is skipped silently. `dashboard`, `top`, `profile` and `cycle`
append no call line (the mirador's timer would otherwise split every wait). The log rotates at 5 MB to
`profile.jsonl.1` and keeps one generation.

```
python qa_ledger.py profile --last                    # the latest cycle: a table + the top 5 commands
python qa_ledger.py profile --json                    # every cycle; --cycle N|ID picks one
python qa_ledger.py cycle start rate-limit            # an explicit marker (one line, never the ledger)
python qa_ledger.py cycle end rate-limit
```

A cycle is DERIVED from the log: a call that wrote the ledger opens it and `check-terminado` exit 0 (the
seal) closes it; an unsealed one reads `open`, and the marker is the remedy. The gap between calls is
*outside the engine* (unattributed: the LLM, other tools, the human) and, past 10 minutes (`--wait-threshold
MIN`, or `defaults.profile.wait_threshold_min`), *wait / human* -- never "LLM". The rows sum exactly to the
cycle's wall time. `profile` with no log exits 2 and prints `no profile data`. `uscha-status` shows one line
from `profile --last --json`.

Upgrade note: a `.uscha/` directory appears in each project the first time a 2.20.0 engine runs there, and
each call appends one line. Set `USCHA_PROFILE=0` to turn it off; `doctor` advises when git does not ignore the
log (it is tracked: `git rm --cached -r .uscha`). An existing `.gitignore` is never edited. Since 2.25.3 `doctor` also warns, as an advisory (exit code unchanged, nothing deleted), when the system temp holds top-level `uscha-*` entries untouched for over 24 hours (entries named `uscha-*`; a killed run or a crashed check can leave them), naming a few and the count. Limits: on Windows two concurrent appends can tear a
line (the reader skips and counts it); a call killed before it ends leaves no line; `walk` is listing time,
not per-file work; the derived rule cannot see the phase going back without a seal.

## Security gate (ADR-068, 2.22.0) - is there a secret or a fixable CVE on the branch?

`readiness` could read green over a committed API key or a dependency with a critical CVE: the static gate measures
code quality, not secrets or the supply chain. The security gate is its own gate, with its own declared tools. The
engine RUNS the scanners you declare (as `test-run` runs your test command) and reads the report of that run; it
never trusts a report a project left lying around.

```jsonc
// uscha.config.json
"security": {
  "mode": "advisory",                       // advisory (default) | gate
  "scanners": {                              // name -> command; the engine puts its own path where {out} is
    "secrets": "gitleaks git --log-opts=\"main..HEAD\" --ignore-gitleaks-allow --report-format sarif --report-path {out} .",
    "secrets_tree": "gitleaks dir --ignore-gitleaks-allow --report-format sarif --report-path {out} .",
    "dependencies": "osv-scanner scan source --format json --output {out} ."
  },
  "timeout_s": 300,
  "exceptions": "SECURITY-EXCEPTIONS.json"  // beside the ledger
}
```

A scanner is a string (platform shell) or a JSON list (argv, no shell). `install-uscha init` writes this block
under a key the engine ignores (`_security`), as a proposal; renaming it to `security` is the owner's act. The kit
installs nothing: `doctor` and `qa-tools-check` report a declared scanner that is not on PATH.

```bash
python3 $QL security-scan [--json]   # run the declared scanners, record the witnessed result (exit 0 clear/advisory, 1 blocking, 2 UNMEASURED)
```

**What blocks.**

| Finding | Verdict |
|---|---|
| a secret in the working tree or the branch's commits | **blocks `pr-gate` in every mode** (INV-SECRET-02); in `gate` mode it also blocks `check-terminado` |
| a critical or high CVE **with** a fix | blocks in `gate`, advises in `advisory` |
| a critical or high CVE **without** a fix; a medium or low CVE | advises |
| a scanner not installed, failing, timing out, exiting unexpectedly, with an invalid report, or osv-scanner exit 128 | **UNMEASURED**, never green (blocks in `gate` only, on a fresh scan) |
| a SARIF scanner (gitleaks) that exits 1 and reports no finding; a SARIF whose invocation says `executionSuccessful: false` | **UNMEASURED**: a scan error (the findings such a report does carry still count) |
| a command that runs gitleaks without `--ignore-gitleaks-allow` | **UNMEASURED**, the reason named; the scanner is not run |
| a finding whose severity (or, for critical/high, fix availability) the report does not carry | that finding is UNMEASURED, with the reason named |
| no scan, or a scan older than the tree (a tracked or untracked change, HEAD, a manifest or a lockfile moved) | UNMEASURED, and **blocks `pr-gate` in every mode**: `security scan stale/absent: run security-scan` |

So, with a scanner declared, a fresh scan is required in every mode; a declared-but-uninstalled or failing scanner on
a fresh scan keeps the ADR rule and blocks only in `gate` mode.

`readiness` prints one line (`--- security: not declared` when nothing is declared; nothing else changes for such a
project) and never runs a scan. `pr-gate` carries a `security` object in its JSON and refuses when
`security.pr_blocks`; the PR hook prints its reasons. A scan that held a secret keeps blocking `pr-gate` after the
tree moves until a new scan says otherwise, and a scanner that crashes or times out on a rescan keeps the secrets
its last measured scan found on the record (marked `carried_from`): touching a file does not unblock a PR. So does a
scanner that was renamed or removed, whatever its name: while NO secret scanner (a SARIF one) measured on the fresh scan,
every secret of the previous record stays, and only a measured secret scan clears one; a scanner that did not measure
keeps its own findings even when another one did. A HEAD
that moved only by committing the ledger, its footprint or the exceptions file does not make a scan stale -- but only
what the engine writes itself is exempt. The stamp skips ONLY the exact names the engine writes: the lock
`<ledger>.lock`, a tmp `<ledger>.<8 random [a-z0-9_]>.tmp`, a recovery
`<ledger>.recovery-<command>-<UTC stamp>-<pid>.json`, and the profiler's log and its rotated generation under the
ledger folder's own `.uscha`, and only while git does not track them: a file with such a name that is tracked is
committed content and counts (the one exception is the lock while it is byte for byte what the engine writes:
`{"pid": N, "command": C, "since": T}` and at most one newline, N below 2^32 with no leading zero, C a subcommand of
the parser, T `YYYY-MM-DDTHH:MM:SS+00:00` and a real date, or an empty file; a committed lock is rewritten by every
writer, and any other byte makes it count). The ledger and the exceptions file are not skipped by content: they are
hashed without their engine-written fields, and only while each of those is in the shape the engine writes (the
ledger without `security_scans`, `updated_at`, `integrity`, `measured` and `readiness_history`: known keys only, a type
and a bound for every value, closed lists for the enums, `_now()` timestamps and 64-hex digests; the exceptions file
without `salt`, 32 lowercase hex characters, and `kdf`, one of the two names the engine knows, and without the known
fields of its entries). A field out of shape stays in the hash, so it makes the scan stale, as does a secret added to
either file after the scan, and a `security-scan` followed by `readiness`, `doctor` or `pr-gate` does not stale
itself. A ledger an older engine wrote in another shape reads stale once: scan again. A secret under `any/.uscha/x` makes the scan stale, and since 2.25.3 such a path counts as tree content in the origin dirt check, the small-change count, the seal's dirt check and the slice path check (they share the anchored `_footprint_in`, anchored to the repo and the ledger's folder). Limits of that rule: an untracked file with an exact
engine name is not the tree under scan (and, untracked, is in no commit); the known fields of an exception entry
(`reason`, `accepted_by`...) are not hashed, because editing an entry after the scan is the normal workflow and every
entry in force is listed for the reviewer; a shape cannot tell a bounded free-text leaf of the engine's own records
from the real value (every string leaf and dict key of the engine's own records -- a finding's rule, path, package,
version, commit, fixed_in, severity_reason and fix_reason, a scanner's name and reason, the keys of tree, lockfiles
and own, the next criterion's id and text in measured, cap_applied, a repo or phase name, the reports of a history
entry; at most 2000 characters each, a 64-hex value in a digest field included; the leaves are bounded one by one, not
in aggregate), so a
short string put there by hand is not detected; the rest of the ledger counts, so a ledger write by another command
(`test-run`, a review, a step) after the scan makes it stale: scan last.
`readiness` and `phase --require pr-ready` do not read the gate; only `pr-gate` and `check-terminado` do.

**Where the verdict comes from.** The report's content, with one use of the exit code: gitleaks writes its report
(an empty-results report when clean) and exits 1 both for a leak and for a scan error, and exits 0 when clean (v8.30.1,
`cmd/root.go`), so a SARIF scanner that exits 1 and reports no finding is a scan error, UNMEASURED. Each scanner
writes to a path the engine creates and deletes, `<ledger folder>/.uscha/sec-tmp-<pid>-<random>/report.json` (the
`.uscha` directory ignores itself; a leftover of a killed run is swept by the next scan; when `.uscha` cannot be
created the scanner is not run and reads UNMEASURED, the report is never moved to the system temp): the report counts only when
it was absent before the run and a regular file after it, and the scanner's own stdout and stderr are discarded. SARIF
results are read as secrets; osv-scanner is read from its native `--format json` through a bounded adapter
(5000 findings; larger is UNMEASURED). Severity is osv-scanner's `max_severity`, else the CVSS v3 base score
computed from the record's vector, else the database's severity label, mapped with the standard CVSS v3 bands
(9.0-10 critical, 7.0-8.9 high, 4.0-6.9 medium, 0.1-3.9 low). The fix is an `events[].fixed` of an affected range
of the package.

**Fingerprints and the secret.** A finding's identity is a fingerprint: secrets, `sha256(rule id, path, scrypt of the
secret keyed with the project salt)`; dependencies, `sha256(vulnerability id, lockfile path, package)` (the inputs of
osv-scanner's `primaryLocationLineHash`; its JSON carries no such field). The salt (and the kdf name, `scrypt-n16384-r8-p1`,
or `pbkdf2-sha256-600000` where this Python has no scrypt) is generated once by the first `security-scan` and kept in
`SECURITY-EXCEPTIONS.json`, which you COMMIT, so fingerprints match across machines and in CI; a read never creates it.
The salt defeats a table built ahead of time, not a targeted attack on a known-weak secret. A file the engine cannot read
is never overwritten and the secrets are then fingerprinted unsalted: they still count, but those fingerprints are not
the ones a readable file gives, so an exception written against one does not match the other. The slow hash of the
secrets runs inside the scanner's own timeout; past it the scanner is UNMEASURED. Deleting the salt changes every
fingerprint (the exceptions stop matching and the findings block again). gitleaks' SARIF holds the plaintext secret in
`region.snippet.text`: the engine hashes it on read and drops it. It is never written to the ledger, stdout, stderr
or any file (INV-SECRET-01; smoke AC-SEC-08 searches everything the engine produced for a seeded secret).

**Exceptions.** `SECURITY-EXCEPTIONS.json`, beside the ledger: `{"salt", "kdf", "exceptions": [{"fingerprint",
"reason", "accepted_by", "expires": "YYYY-MM-DD", "accepted_on": "YYYY-MM-DD", "origin": "human" | "agent",
"confirmed": "YYYY-MM-DD"}]}` (a bare list still works and gains the salt on the next scan). Fingerprint, reason,
accepted_by, expires and `accepted_on` are mandatory: **accepted_on is mandatory**: an entry without it does not
count and the output lists it as ignored with the missing field named. An expired entry blocks again with no rescan. **No entry counts for more than
90 days from `accepted_on`** (clamped to today, so a date in the future buys nothing): an entry that declares a later expiry is treated as expiring at the cap and the output says
so. A missing `origin` is treated as an agent's: the entry counts only with a `confirmed` date, as does `origin: agent`
(ADR-044). **`origin: human` and `confirmed` are a marker, not proof**: nothing local can tell who wrote an entry, so
an agent can write one. SARIF `suppressions` and `gitleaks:allow` comments do not count: gitleaks must run with
`--ignore-gitleaks-allow` (a root persistent flag of gitleaks v8.30.1: `git` and `dir` both take it), as the proposal
does, or an allowed secret never reaches the report; a command that runs gitleaks without it is UNMEASURED. An
unreadable exceptions file is no exception and is never overwritten.

**What the gate claims about silencing, and what it does not.** It does not prevent an agent from writing an exception
or editing the scanner configuration. It makes the act visible: `pr-gate` and `readiness` list every valid exception
that is silencing a finding now (fingerprint, rule, path, reason, accepted_by, expires), and `pr-gate` (JSON
`security.changed_on_branch`, `branch_base`, `base_unknown`) and the PR guard's message list the security
configuration that changed on this branch, under "Security configuration changed on this branch - review before
merging:": the `security` block of `uscha.config.json` (its content at the merge-base of the base branch against now,
so editing another key does not list it, and removing the declaration does), the exceptions file, `.gitleaksignore`,
`.gitleaks.toml` and `.osv-scanner.toml` / `osv-scanner.toml` at any depth, committed or not. When no base branch resolves it says "base
unknown" and lists only what is uncommitted. A deleted or renamed file is listed under the name it had (the config
too: a deleted `uscha.config.json` that held the block reads "security block removed (the config file is gone)").
`osv-scanner.toml` is the file name osv-scanner itself reads (v2.7.1, `internal/config/config.go`); the dotted
`.osv-scanner.toml` is listed too. Listing never blocks; the human reviewer of the PR is the check that is out of the
agent's reach. Three limits of the listing: the base is the merge-base with the first of origin/HEAD, origin/main, local `main`,
origin/master, local `master` that resolves, so an agent that advances local `main` to HEAD empties the list (a remote
`origin/HEAD` or `origin/main` takes precedence where there is one); it is computed by `pr-gate` (so also what the guard
prints), not by `readiness`; and a project that never had the gate (no scan recorded, no frozen block, no exceptions file beside the
ledger) pays no git read for it, so a declaration removed on a branch before any scan or salt existed is not listed.

The first `security-scan` creates `SECURITY-EXCEPTIONS.json` (the salt). Commit it: untracked, in a ledger folder that lives
inside a repo, it is a file no snapshot covers, which the seal's dirt check reads as a change (read from the code, not
measured by the suite).

Limits: the gate reads what the scanners find and nothing else (no live check of a secret, no history scan of the
base branch, no license, container or IaC scanning); the suite proves the engine with fixtures shaped like the
upstream reports and stub scanners, not with the real gitleaks or osv-scanner run end to end. A SARIF declared as a
secret scanner treats every result as a secret. One exception covers the same secret value in the same file at any
line (the fingerprint has no line). `guard-pr-gate.py` gates ready-for-review PRs, so a draft PR is not gated.


## Method guard (ADR-069, 2.23.0) - did the agent leave the method, and did a human say so?

In a field session an agent shipped three behavior changes with tests and a review but no acceptance criterion, no
seal and no marker, and said so only when asked where the method was. Nothing measured the exit. Since 2.23.0 the
engine measures the drift, a Claude Code `Stop` hook stops a turn from ending over it, and leaving the method is a
recorded act a human confirms. Criteria AC-MG-01..20 (smoke T209 and T211); the design is model-checked
(`docs/method-guard/models/`, repo rule 12).

```json
"method_guard": {"mode": "block", "exit_ttl_h": 8, "ignore": ["gen/**"]}
```

`mode` is `block` (the default: a project with drift is blocked on its first turn after the upgrade), `advisory` or
`off` (`off` measures nothing). The LIVE `uscha.config.json` block wins over the ledger's frozen copy; an invalid block
makes the method-guard commands (and so the Stop hook) fail, naming it, and nothing else. The block is itself
guarded, because every key of it is a way out of the method (an `ignore` of `**` silences signal 1 with no other trace):
a key that differs from the base branch's (the config at the merge-base) is listed as `config_changed` in `drift
--json`, and as `method_guard.<key> changed on this branch: <from> -> <to>` lines in `readiness` (text and JSON),
`drift`, `pr-gate` and the PR guard's message; a lowered `mode` also keeps its own `mode_lowered` record (present in
`drift --json` in every mode, `null` when nothing was lowered). A mode that is not `block` is shown wherever the base
stands (`mode_notice`: `method_guard.mode is advisory (the default is block): ...`), so a lowering committed straight
onto the base branch, where no comparison sees it, is still on screen. The comparison reads git (about three more
launches, only when a block exists). Two cases it does not list as a change, named: a branch that DELETES the block (the
defaults are stricter, so there is nothing to see) and no base branch resolving at all, where a block that carries
`ignore` or `exit_ttl_h` is listed as `base_unknown` instead of compared (the ADR-068 precedent). A base-independent
notice covers the rest, like `mode_notice`: whenever `ignore` is non-empty or `exit_ttl_h` is not the default, `config_notice`
names the effective values in `readiness`, `drift --json`, `pr-gate` and the PR guard's message, so an `ignore` committed
straight onto the base branch is still on screen and a reader always sees what the guard is not watching (it is shown on
every read while it holds, as `mode_notice` is, not only once).

**`drift [--json]` is the read** (a pure reader: it runs no test and no scanner, and writes nothing). Five signals; 1
and 2 block the end of a turn, 3 to 5 advise:

| # | Signal | Verdict |
|---|---|---|
| 1 | Code changed after the last witnessed `test-run` (a PASSED or FAILED run with a tree stamp) | blocks |
| 2 | A commit after the last recorded review that changed what the review looked at, or reviewable commits on the branch and no review recorded | blocks |
| 3 | Code on the branch while `ACCEPTANCE.md` did not change, or changed test files with no `acNN` tag | advises |
| 4 | An `origin: agent` decision no human confirmed (ADR-044) | advises |
| 5 | Five commits on the branch (a constant) and the repo is not SEALED | advises |

*Code* (signal 1) is a tracked file, or an untracked one that git does not ignore, whose content differs from the run's
stamp: so a commit of exactly the tested tree is not a change. It excludes Markdown, the
ledger's own files, the run's `.uscha` state, the reports the run itself wrote and the `method_guard.ignore` globs (whose
changes are traced, above). It does NOT use the engine's shared skip list: code under `bin`, `out`, `build`, `vendor`,
`generated`, `testdata` or `coverage` counts when git tracks it or does not ignore it; a directory a repo does not want
counted is git-ignored or listed in `method_guard.ignore`. With
no witnessed run the baseline is the merge-base with the base branch (`origin/HEAD`, `origin/main`, `main`,
`origin/master`, `master`; HEAD when none resolves). `uscha.config.json` is code here (it carries the test command; the
acceptance file only when it is not Markdown) -- ADR-070 round 2. Limits, named: a run recorded since 2.25.0 carries the floor's
stamp (`floor_tree`: the commit plus the content of every changed code path, the config included), so a non-source file that was
dirty when it began is not "moved"; one recorded before that, or with no floor stamp, has no recorded content for such a file, so it
reads as moved until it is committed or listed in `method_guard.ignore`; a
baseline commit that is gone (rebased away and collected) makes the signal block, naming it. Signal 2 asks whether the
review's content stamp moved (`_review_moved`, as `phase` does), so a docs-only commit leaves a review current. Since 2.25.3 it also
excuses what the quality floor excuses: when the review's comparison finds moved paths, those the floor does not call moved (the release
ritual's recorded bump while a path still holds the bytes it wrote, and the ledger's own footprint) are dropped, so the ritual's X and X+1
commits no longer block every turn after a release; a recorded path edited after the record, a code edit or a new tracked file still blocks.

**Signal 1's quiet spots that stay limits**, named: a path the repo's COMMITTED `.gitignore` ignores after an honest `test-run` (the
engine does not list it, so a change there is not seen); code under `docs/adr/` (excluded as a method artifact); and the residuals below.
Since round 4 of the 2.25.0 reviews (ADR-070, owner decision A) signal 1 and the floor do NOT depend on what git is configured to see:
they take their own listing of untracked files (`git ls-files -c -o -v`, one launch per read command, no ignore source applied; untracked directories are
walked by the engine, a nested git repository like any other) and only a **committed `.gitignore`** (its text in HEAD, read with one
`git cat-file --batch`) hides a file -- never `.git/info/exclude`, `core.excludesFile`, the user-level ignore file, an untracked
`.gitignore` (even a self-hiding one with `*`) or a locally modified one, with ONE exception since 2.25.3: a directory named like a tool cache
(`.mypy_cache`, `.pytest_cache`, `.ruff_cache`) whose own untracked `.gitignore` holds only comments and the single
rule `*` AND in which every entry is what that tool writes is pruned (a self-hiding `*` anywhere else, another rule, no file, an unknown name, a link or junction, an unreadable entry, or `.hypothesis`/`.tox`/`.nox` still counts). The layouts: `.mypy_cache`: at the top `.gitignore`, `CACHEDIR.TAG`, `missing_stubs` (a plain file, at the TOP only: mypy's `missing_stubs_file(options.cache_dir)` in `build.py`, mypy 2.1.0; `3.13/missing_stubs` counts), `.worker_options.<8 lower-case hex digits>.data` (a plain file at the TOP only, written when mypy runs with workers: `build.py` builds it from `os.urandom(4).hex()`, mypy 2.1.0, 2.26.0; any other id shape, a suffix, or the name inside a version directory counts) and version directories (`3.13`; digits and dots only); below the version directories sub-directories and files ending `.json`, `.db`, `.db-journal`, `.db-wal` or `.db-shm` (a real cache here holds only `cache.N.db`; the journal and WAL names come from mypy's `metastore.py`); `.pytest_cache`: `.gitignore`, `CACHEDIR.TAG`, `README.md` and `v/cache/` holding only `lastfailed`, `nodeids` and `stepwise` (read from the source of `_pytest/cacheprovider.py`, pytest 9.0.3; no real cache was listed); `.ruff_cache`: `.gitignore`, `CACHEDIR.TAG` and `<version>/` directories (`0.15.20`) holding only flat files whose names are lower-case hex digits (190 files of 18 to 20 digits in a real cache, ruff 0.15.20). Left out on purpose, so they count: mypy's `.ff` files, pytest plugins' own files (`d/`, a `cache.mkdir`) and any case variant of a name. Residual, named: a file whose NAME fits the layout (a `.json` or a `.db*` file, or `missing_stubs`, `.worker_options.<id>.data`, `CACHEDIR.TAG`, under `.mypy_cache`; `CACHEDIR.TAG`, `README.md`, `lastfailed`, `nodeids` or `stepwise` under `.pytest_cache`; `CACHEDIR.TAG` or a hex name under `.ruff_cache`) is not read, so content an interpreter is told to run explicitly through such a file is not detected (an extensionless executable named `lastfailed`, `nodeids`, `stepwise` or `missing_stubs` is such a file, IM10-03). A cache bigger than the prune pool (200000 entries) is refused, i.e. counted like any untracked directory; if it also exceeds the main budget (200000 entries over every untracked directory that is walked) the listing, and so the guard's read, is UNMEASURED: commit `.mypy_cache/` (or the other cache) to `.gitignore`. The cache directory itself must be a plain directory (not a link or junction), and its `.gitignore` is read as bytes and must be exactly `*` (blank lines, `#` comments and a CRLF aside). Cost: one lazy `scandir` walk of the cache's own entries (names and entry types only, where the filesystem reports them; no open of a cache file, no hash), charged to a POOL of its own, one per listing, sized `_UNTRACKED_CAP` and shared by every prune walk of that listing; a pruned cache never touches the main walk's budget, a refused cache is charged to the main budget once, by the main walk, and its prune walk gives the pool back what it took, so a refused cache never starves a legitimate one later in the listing; only a pool that RAN OUT refuses the cache and stays spent (the cache is then counted; the listing fails, i.e. UNMEASURED, only if the main walk itself overflows). Against 2.25.2, which listed every cache file and then read and hashed each one in the stamps, a pruned cache costs less; no git launch. A file only your own global ignore hides (`.idea/`,
`.DS_Store`) and an untracked artifact a test run
rewrites (`.coverage`) therefore count as code: commit a `.gitignore` for them or list them in `method_guard.ignore` (signal 1; the floor's
definition is immune to that key). One predicate decides what is code, hidden or visible (`bin/`, `vendor/`, `build/`, `pytest.ini`,
`setup.cfg`, `tox.ini`...). Tracked files marked `--skip-worktree` or `--assume-unchanged` are compared by the bytes on disk, never by
the index's stat cache; a skip-worktree path absent from disk is a sparse checkout's and is neither deleted code nor stamped (the stamp
keeps a digest of that list: narrowing the cone after a pass drops it, and so does a PARTIAL widening; disabling the sparse checkout does not). Hashes are `git hash-object --no-filters`
(stamp) and the same bytes computed in the engine (comparison), so a clean filter cannot normalise an edit away and committing the tested
tree under `autocrlf` is no change. Every git read carries the hardened invocation: `GIT_*` dropped (but `GIT_TRACE*`),
`GIT_NO_REPLACE_OBJECTS=1` (a replace ref over the stamped commit), `--work-tree` found on the file system (`core.worktree` points git
at a clean copy and `-c core.worktree=` does not override it), `--ignore-submodules=none` (`submodule.<name>.ignore`),
`core.trustctime=true`, `core.checkStat=default`. Left out because no reproduction showed it matters: `core.fsmonitor`,
`core.untrackedCache`, `core.ignoreStat`. **Residual**, named: what a committed `.gitignore` hides; git's own stat check where the platform
has no ctime (a tracked file edited with size AND mtime put back, on Windows); an agent that replaces the git binary or `PATH`; a clean
filter for the files `git status` NAMES; the shapes of a bracket expression the differential does not cover (it reads a bracket as wildmatch does, never across a `/`, a backslash as an escape, `[b-a]` as `b`, an unterminated `[` as matching nothing; the pin is a set of probed shapes, not a proof); three exotic bracket shapes that differ in the SAFE direction (`[[:punct:]--b-x]`, `*[[:punct:].-[:foo:]`, `[:-[:punct:]`: the engine lists more); a bracket and a name are read as BYTES (UTF-8 as latin-1), as wildmatch does, pinned over nine non-ASCII shapes; `core.ignorecase` (the matcher is case-exact: it can only show more, EXCEPT under a NEGATED bracket class such as `[!a]x` or `[^[:lower:]]q.ini` when git runs with `core.ignorecase=true`, its default on Windows, where `Ax` is not ignored for git and is for the engine: it can hide a file git shows; found in 2.26.0, not fixed); the release record (the
engine cannot tell the ritual from an agent calling `release-bump`). Cost: one `git ls-files` plus one `git cat-file --batch` (none when
the repo tracks no `.gitignore`) per read command; the content hashes of the comparison launch nothing, but each untracked file a committed
`.gitignore` does not hide is read and hashed on every read and stamped one entry per file: ignore large generated trees in a committed file.

**The exit.** `method-exit --reason "..." --requested-by agent` records `ME-n` with `origin: agent`; it suspends
nothing until a human runs `method-exit --confirm ME-n --by NAME` in their own terminal. A request by any other name
(`--requested-by Ana`) is a human's and is in force at once, with no separate confirm. Both are HUMAN acts the agent
cannot run: `guard-pr-gate.py` (PreToolUse; it carries this guard because it is the same event and tokenizer, and a
second hook would run on every tool call) blocks a shell command naming the engine, `method-exit` and `--confirm` or a
`--requested-by` that is not exactly `agent` (prefixes, `=` forms, quoted and `bash -c` commands, a variable value),
before it looks for a ledger; and the engine refuses the same acts in a known agent shell (`CLAUDECODE`), like
`confirm-deferral`. The hook also blocks a command that runs the engine's `method-exit` while removing that marker
(`env -u`, `env -i`, `env --unset`, `unset`, an assignment of `CLAUDECODE` or `CLAUDE_CODE_ENTRYPOINT`) or while the shell
assembles anything after the verb (and a verb the shell builds, `$M` or `${M:-method}-exit`, is read as `method-exit`
intent: in a segment that runs the engine, any later token holding a dollar sign or a backtick is scanned for the
human-act flags, counts for marker removal, and is refused when it comes with another built token; a lone `$VAR` in
another engine verb passes; marker removal is read past an option argument, `env -C DIR -u CLAUDECODE`, and in
PowerShell, `$env:CLAUDECODE=` and `Remove-Item Env:CLAUDECODE`) -- also anything the shell
assembles (a token holding a dollar sign or a backtick: `--${X}confirm`, `${X}irm`, `$ARGS`,
`$(echo --confirm)`; unquoted it can word-split into flags and a quoted one cannot be told from it, so a reason that
holds a dollar sign is refused too: write it without one). A human whose terminal inherits `CLAUDECODE` from Claude Code is refused like the agent:
confirm from a terminal that was not started from Claude Code. An exit expires `exit_ttl_h` hours (default 8) after the REQUEST, not after the confirmation, and an
expired request cannot be confirmed; an unreadable `requested_at` reads as expired. `method-resume` ends the open exit
and lists the drift accumulated while it was in force. **An exit suspends only the turn-close block**: `pr-gate` and
`check-terminado` ask for exactly what they ask without it, and `OFF-METHOD: <reason> (requested by X, since T, expires
E; confirmed by Y)` shows in `readiness` (text and JSON), `drift`, `pr-gate` (a `method_guard` key present only when
there is something to show) and the PR guard's message.

**The `Stop` hook** (`hooks/stop-method-guard.py`, Claude Code only): with blocking drift, `mode: block` and no
confirmed unexpired exit, the first attempt to end the turn is blocked (exit 2, stderr names what is missing and the
ways out); the second passes and the engine records `drift_ignored` (`drift-record`; the hook never writes the ledger),
shown by `readiness` and `drift` until the repo is SEALED (`check-terminado` reads SEALED). The payload assumption: Claude
Code sends `stop_hook_active` true when it is already continuing because a Stop hook blocked it; that flag is the
"second attempt", and it is also true after another plugin's Stop hook forced a continuation, which errs toward letting
the agent through with a trace. No ledger up the cwd allows. An engine that is missing, fails or prints no verdict blocks
once naming the error, then passes recording `guard_error`; a payload that cannot be read passes with a note (it
cannot tell a first attempt from a second, and must not trap the agent). Cost: the read launches git only (a count the
suite bounds, AC-MG-10: the read is bounded by what it launches, not by a clock: a git-launch ceiling (16; 12 observed without a `method_guard` block and 15 with one) and a generous in-process wall net (3000 ms). Observed on Windows: about 0.3 s in-process, about 0.5 s for the `drift` process and 0.55 s for the Stop hook on a quiet box, about 0.8 s end to end as the owner saw it), and the hook runs once per turn.

**Where it does not apply.** Codex, pi and the other targets have no blocking hook: `doctor` reports `method_guard:
advisory` there (JSON key present only when advisory, so a healthy Claude target's shape is unchanged) and the drift is
shown in `uscha-status` and the breadcrumb. Like the other guards it reads text and the tree, and it is best effort:
a copied engine (a file the reader does not recognize as the engine), `python -c` or `node -e` that execs it, `xargs` or
`find -exec` building the command line, a script file that holds the call, an alias, or an indirect call gets through,
leaving the trace the exit always leaves in the ledger (a request, a confirmation, an event). A hand edit of the ledger
is another case, and it does NOT leave that trace: see the checksum paragraph below.

**What the ledger's integrity checksum does and does not do.** The engine stamps a sha256 of the ledger on every write
and refuses to load one that does not match, which catches an accidental edit or a half-written file. It is not a secret:
anyone who edits the ledger can recompute it, or delete the `integrity` key (a ledger without one loads, for the ledgers
older than 1.13.0). So a forged `method_exits` confirmation is not stopped by the checksum. What 2.23.0 adds is
visibility for the deletion: a ledger that carries `method_exits` or drift events and no `integrity` key shows an
`integrity_missing` warning (`readiness` text and JSON, `drift --json`, `pr-gate`, the PR guard's message). The warning
lasts until the next engine write re-stamps the file; a recomputed checksum is invisible, and `git log -p` of the ledger
is the audit. INV-METHOD-01 in the constitution is this claim.

## Quality floor (ADR-070, 2.25.0) - did the three quality tools review the code that ships?

A field project reached `readiness` 100/100 READY and a SEALED `check-terminado` without `judgment-day` or `improve` ever
running: the SKILL promised a default order the engine never applied, the per-cycle width was an agent flag, and the seal
read integrity, not quality. Since 2.25.0 the **completion floor** is the engine's. Per loop nothing changes
(`review_tiers`, `qa_tools_order` and the risk profile decide what runs per pass, cheap on purpose). At COMPLETION --
`readiness` READY, a `check-terminado` seal, `phase --require pr-ready` / `pr-gate` -- each of `code-review`,
`judgment-day` and `improve` (and any tool the project added to `qa_tools_order`: the project may raise the floor, never
lower it) needs a **real pass over the final code**, and the last witnessed `test-run` must be green and have run on that
code. Criteria AC-QF-01..12 (smoke T212); the design is model-checked (`docs/quality-floor/models/`, repo rule 12); since 2.28.0 the same model also reads the per-repo `static` condition of ADR-073 amendment D (property `StaticHolds`, three teeth, a vacuity and a reachability control, replayed by AC-SR-23, AC-SR-27 and AC-SR-28).

**A real pass** is witnessed (`review-start` ... `log-step --review RV-n`) AND carries `--findings <file>`: the report
that pass produced, a file under `.uscha/reviews/` next to the ledger. `review-start` records what that directory held
(hash, file id, mtime); `log-step` accepts a report that was absent then, or whose bytes, file id or mtime changed, that is
not empty and is not byte-identical to another pass's or to ANY file that directory held then -- the ADR-066 rule, never a
comparison with a clock -- and has the minimal structure below, and stores
its sha256 and size on the step (`findings`), or the reason it did not count (`findings_problem`, printed on stderr when
`--findings` was given). A step whose tool was MISSING, an unwitnessed one and one without the report count for the loop
and for nothing at completion. `.uscha/` is the profiler's directory: git-ignored by `init` and never tree content for
the seal, the reviews or signal 1 (only `reviews/` and the profiler log, and only in the `.uscha/` beside the ledger: anything else in it is code). **The pass is ATTESTED, not proven, and the report check is
shape-only.** A step that omits `--reported` is recorded (as 0) but never counts at completion: say the number. The structure (2.25.0 review fixes, ADR-070
amendment of 2026-12-02): at least 200 bytes; one heading or bullet per finding that starts with its id (`## CR-01 ...`,
`- JD-01 ...`), at least as many ids as `--reported`; and a counts line as its own line, `reported: N, gated
(BLOCKER+CRITICAL+HIGH): M`, equal to the step's `--reported` and `--gated-reported` (`log-step` names the first rule a
report breaks in `findings_problem`). Honest limit: this raises the cost of a fake report, it does not make one impossible --
a determined agent can write a report of that shape without reviewing anything; it cannot do so without leaving a hashed file
a human can open.

**A code commit invalidates a pass.** The floor has its OWN definition, which no config widens: the commit changes a
tracked file (or adds one git does not ignore) other than Markdown (`docs/adr/*.md` included; the acceptance file only when it is
Markdown), the ledger itself (its path, not its name) and its lock/tmp/recovery files (exactly the names the engine gives them), the
`.uscha/` beside the ledger (limited to what the engine writes there, see below) and the reports `test-run` wrote (so the release
ritual's evidence commit, ledger and JUnit, is not code). **`uscha.config.json` is code** (since round 2 of the 2.25.0 reviews): it
carries the test command "green" depends on. The carve-outs are exact: the ledger's tmp is `tempfile.mkstemp`'s 8 characters of
`[a-z0-9_]` and the `.uscha/` beside it is `reviews/<name>.md` one level deep, the profiler log and the scan's own
`sec-tmp-<pid>-<8>/report.json` (round 3); `src/.uscha/x.py`, `.uscha/reviews/evil.py`, `QA-LEDGER.json.Evil.tmp`, `QA-LEDGER.json.py`,
`QA-LEDGER.json.recovery-x.py`, a `QA-LEDGER.json` in another directory and `docs/adr/helper.py` are code, for the floor and for
ADR-069's signal 1 (one function, `_mg_is_code`). It reuses signal 1's predicate with an empty ignore list: `method_guard.ignore` keeps serving only ADR-069's turn
block, so `docs/**` ignored there is still code here. `review-start` records the floor's own tree stamp (`floor_tree`:
the commit plus the content of every changed code path), so a commit of exactly the reviewed tree is not a change.

**One definition of changed code (ADR-083).** "Did the code change since this pass?" has one answer, the floor's, over the pass's
`floor_tree`. The seal, the anchor of `converged` / `phase` / `pr-gate`, the per-file rule of `review_tiers`, the scope
`review-start` hands out and the currency of a `static-run` in `readiness` all read it. So a recorded release bump, or a new file committed as it
was read, asks for no other review anywhere, and `pr-gate` can be green after a release. Under `review_tiers` a review also counts prose; a path the
floor does not call code keeps the review's own comparison, so a bumped Markdown file still asks for a review there. So does a path with no file on disk at the pass that the
pass did not see removed (a submodule pointer, a file deleted without git): the floor reads it as "deleted" whatever it holds later.
The stamp also says what left and what entered git, by the index against the commit: `removed` (the commit has the path, the index does not) and
`added` (the index has it, the commit does not). Both lists are always written, empty included. Three rules read them, whatever the bytes on disk
say, and no release record excuses them:
- a path the pass saw removed and that git tracks again is a change; still out of git and absent from disk, it is not; present on disk but out of
  git, it compares by content;
- a path that was in git at the pass (its commit has it, or it was staged) and is out of git now is a change, unless the pass saw it removed or
  deleted. `git rm --cached` after a review is red with or without a copy on disk and an ignore rule;
- no `.gitignore` rule is read for either.

A stamp without both lists (or with an element in them that is no path), or a record without `floor_tree`, was written before ADR-083 and is read as 2.29.0 read it: the seal through the floor,
the other sites through their older comparison. A slice judged at its tip commit and a step carried from a slice keep the older comparison too.
Not part of this: the gated-finding debt (it compares two reviews with each other) and the currency of test reports.
**Limit:** a file that left git, is ignored, and is written again after the pass reads as changed on that machine and not in a clone.
**Limit:** a submodule pointer moved or added after the pass, and a file deleted on disk before it and hidden with `skip-worktree` after it, are red at
`pr-gate` / `phase` / `converged` and unseen by the seal and the static run. A pointer the pass saw moved asks for one more review once it is
committed; if that submodule is removed instead, no gate sees it.

Without a git work tree a pass counts by existence and `readiness` says the final code cannot be measured **only when the
pass never had git** (its stamp carries no commit). When the pass was taken in a git work tree (its stamp carries a commit) and
git cannot be read now -- `.git` moved, `GIT_DIR` pointing nowhere, a refusal such as dubious ownership -- the pass reads
`invalidated` and the tests `older` ("git cannot be read now"): fail closed. `readiness` resolves the configured repo paths from
the ledger's directory (as `pr-gate` does), so `readiness --ledger <abs>` from another directory reads the project's git.

**The release ritual's bump** is not code only in the paths the ritual recorded. `tools/release.py` runs, in step 2,
`qa_ledger.py release-bump --version X.Y.Z --version-path P ... --facts-path SYSTEM-FACTS.json --claims-path P ...` (the six
version surfaces, the derived facts file, the paths of `tools/facts-gated-files.txt`); the engine keeps no list of file names, it
stores that record in the ledger (`release_bumps`, the last 16, one per version) and the ledger lands in X+1, never in X. The verb
refuses (exit 2, nothing written) a path its kind may not name: `--claims-path` takes a document (`.md .html .htm .tex .txt`; a
`.json` only when the same call also lists it as a `--version-path`, as the two plugin manifests are), `--version-path` a `VERSION`
file or a JSON file, `--facts-path` the derived `SYSTEM-FACTS.json` at the project root. **The record is bound to the release step
that took it**: it stores the commit it was taken at (`head`) and the git blob of each recorded path as the ritual left it
(`blobs`), and a path is excused only while its content is still exactly those bytes -- an edit after the record, however small, is
code again, and a record never excuses a path it does not name. (The record is taken BEFORE X exists, so its commit is X's parent;
the bytes, not the sha of a commit that is not there yet, are what binds it.) While a record excuses at least one path, `readiness`
prints `--- release excuse: RB-n ...` and `--json --verbose` lists it under `completion.excused`; `release-bump` also writes a
`release_bump` event. A recorded path is compared masked and only then: the top-level `version` of a JSON file (and the `version` of the entries of its top-level `plugins` list) when it is a
strict semver on both sides; a `VERSION` file of ONE line, `<semver>` or `<word> <semver>` (the same word on both sides: the
kit's reads `uscha-kit X.Y.Z`); the derived facts file with the same top-level keys; and, only in a recorded claims file, the
claim tokens `facts --write` rewrites; `\r\n` is normalised on both sides first. Nothing else is masked: a `VERSION` payload, a
lockfile dependency pin, a toolkit URL, a nested-directory `SYSTEM-FACTS.json` or a version bump with no record drops the pass; the
kit-version claim (`vX.Y.Z` on a line that says "kit") needs a word boundary before the `v`; a JSON file with a duplicate key is never
masked (the mask re-dumps the parsed object, so the value parsing drops could change unseen). **Round 3 of the 2.25.0 reviews:** an
open excuse counts in the verdict -- `READY · N advisories open` in the text and the JSON, a `release-excuse` entry in `advisories`,
`completion.excused` naming exactly the recorded paths that moved; and `release-bump` for a version that already has a record is
REFUSED (exit 2, nothing written) when a path's bytes now differ from that record's and the last review of a tool or the last
test-run (their floor stamp) saw the path in other bytes: a re-record cannot re-bless (passes, record, edit `version`, record again);
re-recording the recorded bytes, or after a `test-run` and new passes over the current bytes, is accepted, and a byte-changing
re-run of the ritual under standing passes is refused too. **Residual, stated plainly:** the engine cannot tell the ritual from an agent calling
`release-bump` (the ritual runs in the agent's shell), so a first record, or one under a new version, named after an edit in an allowed
shape still excuses that edit when it is a strict-semver value in a manifest or a claim token in a document, in the bytes recorded;
the safeguards are the verdict advisory, the shape-limited masks and the human who reads them.

**The completion gate.** `readiness` is capped at 49 (NOT READY) -- an engine constant, not a `readiness_caps` key -- with a
named reason (`completion gate: judgment-day never ran on the final tree`; a pass that does not count reads `has no real
pass over the final tree (step #N: <why>)`; an old one `predates a code change (<paths>)`), `completion` in `--json --verbose` (the default JSON adds `verdict` only when it differs from `status`; `cap_reason` names the gate in every mode)
carries every reason and, per repo and per tool, `state` (`pass`, `missing`, `unreal`, `invalidated`, `exception`) and
`kind` -- `MEASURED` for an installed, hashed skill, `ASSUMED` for a harness command (`/code-review`) or a declared-external
tool, the engine cannot tell the difference between a real `/code-review` and a narration of one. Also blocking at
completion: a declared corpus never run (`corpus-run`) and unconfirmed `origin: agent` items. `phase --require pr-ready` and
`pr-gate` name the same facts (computed only when the loop would otherwise say pr-ready). `check-terminado` composes the
gate on top of the integrity seal: **SEALED means intact, fresh AND green** -- it does not seal with failing tests in the
snapshot, with an active readiness cap (read from a cap-only `readiness` child process, never recorded: asked with an internal
hidden flag, never an environment variable; a 120 s timeout, or `defaults.readiness_cap_timeout_s` of the config frozen in the
ledger -- a whole number of seconds from 1 to 3600, an unusable or clamped value is named in `completion.notes` and the seal's reason -- on a repo whose readiness is legitimately slower; asked only when nothing
else fails the seal, skipping the floor it already computed; a child that crashes, times out or answers with something else makes
the seal UNMEASURED, exit 2, never SEALED, and a timeout names the setting) or without the floor; each
reason is a `completion gate: ...` line in `reasons` (the JSON keeps its shape: no new key). `top --json` publishes the same composed seal (its DONE cap at 99 reads it, and it now
costs one `readiness` child process); `method_guard` signal 5 and the `drift_ignored` visibility still read the integrity
seal alone (`_sealed_state`), because a seal that read `readiness` from inside the Stop hook's drift read would recurse.

**A score is not the seal.** When the floor holds and the verdict is not READY, the text of `readiness` adds one line (ADR-083): `--- completion
floor holds and the verdict is <status>: the score is not the seal. It is lowered by: coverage 0.00`, naming each weighted dimension below 1 (or
that the cap alone does it). It changes no score, cap or exit code, and `--json` does not carry it.

**Tests and the cycle width are not agent data.** `log-step --tests-passed` is `true` or `false` and nothing else is
accepted (`485` used to be recorded as false in silence); once a `test-run` is witnessed the step records the run's verdict
(a claim of green over a red run is recorded red, a claim of red stays red; `tests_source` names which, and `tests_commit` (2.26.0) the commit
that run began on). `log-step` prints one stderr line naming the run when it STAMPS `tests_passed=False` from a run that is not green (an
explicit `--tests-passed false` is stored as `tests_claimed_red` and prints none). A step stamped red from a failed run `TR-n` stops counting once the
repo's latest run is a LATER green one that measured the code the work tree holds now (the floor's own content comparison; the red run's own code
does not matter, so failed run, fix, review steps, green run is the normal way out); a later red run, a green run before an edit, a claim of red
(over a green run or a failed one) and any missing evidence leave it red. The gate names the source: "the tests are red in the snapshot of R (N
failures)" against "the last agent step of R (iteration I, tool T, RV-n) was recorded red from test-run TR-n; a later green test-run on the current
code clears it, or log a step after one". The seal, the readiness cap, the derived phase, the convergence veto and `pr-ready` all read that one
predicate (so readiness stops reading `tests red` over a superseded step); the integration dimension and a slice's own ledger keep the raw flag
(no work tree to compare there; ADR-070 amendment of 2026-12-04). A step logged before 2.26.0 (no `tests_commit`) is never superseded. `tools_per_cycle`
is the config frozen in the ledger (`defaults.tools_per_cycle`, else 3); `--tools-per-cycle` is still parsed and ignored,
with a stderr note when it differs.

**Exceptions** are per tool and a human's act, the ADR-069 mechanism. `floor-exception --repo R --tool T --reason "..."
--requested-by agent` records `FE-n` with `origin: agent`: it counts for nothing until a human runs `floor-exception
--confirm FE-n --by NAME` in their own terminal; a request under any other name is a human's and is in force at once. The
engine refuses both in a known agent shell (`CLAUDECODE`) and a confirmation by `agent`. An exception binds to the code
state when it was requested and a later code commit invalidates it exactly like a pass (a request an agent made before a
commit cannot be confirmed after it). It does not expire on its own and does not share ADR-069's 8-hour TTL or one-open rule.
It shows in `readiness` (`exception FE-n (confirmed by X)`). Since 2.25.0 the PreToolUse guard names the verb too
(`HUMAN_ONLY_VERBS`): `floor-exception --confirm`, a `--requested-by` other than exactly `agent` and a verb or flag the shell
assembles are refused in the agent's shell on the command text, the engine refusal being the second layer. **Limit, stated**
(the one ADR-069 states for `method-exit`): all of this holds only where the agent marker (`CLAUDECODE`) and the Claude Code
PreToolUse hook exist. On Codex, pi and any surface without them an agent can request an exception in a human's name; it is in
force at once and waives a whole tool, and nothing in the engine can tell.

**The rest of decision 3.** `readiness` reads `READY · N advisories open` (`verdict` in every `--json` whenever it differs from `status`, always under `--verbose`, with the list in
`advisories` under `--verbose`) instead of a bare READY: a contradiction, gated findings deferred and not fixed, debts closed without a
tree or by an untyped deferral, QA steps that predate witnessed reviews, an operability check not `ok`, an advisory gate
record, a model advisory, a stalled repo. The operability line is measured on each `readiness` (the stored record keeps
gating, and a note that differs says `measured now; the stored record said: ...`). Deferred findings are counted
distinct: `log-step --deferred-ids a,b` (exactly `--deferred` distinct ids) joins a set per tool; a pass without ids
contributes only its largest count, a lower bound named in `by_tool.deferred_basis`, never a sum.

**`init`.** `uscha init` writes `defaults.qa_tools_order: ["code-review", "judgment-day", "improve"]` and
`method_guard.ignore: ["docs/**"]` (on screen through the 2.23 `config_notice`); a re-run keeps a `method_guard` block the
project already holds. The explicit order outranks a `risk_profile` (ADR-001): to give a project profile A's lighter loop,
remove that line. The floor applies either way. The discovery skill (per ADR) and the devloop skill (at start) ask the
model question whenever the project declares `model_check.from_adr`.

**No grace period.** A project READY today without the three tools reads NOT READY after the upgrade, by design; a
late fix re-runs the tools. INV-QUALITY-01 in the constitution is this claim.

## Executive acceptance view (ADR-072) - what does the acceptance report say, in one page?

`exec-view` turns the acceptance file, the JUnit report and the ledger into four small JSON datasets a non-engineer's
page can render. It never runs a test, takes no lock and changes no file of the repo, the ledger or the config: it writes
the four files into `--out` and, in a uscha project (a config or a ledger beside the ledger), like every engine call, one line to the profiler log (ADR-067; it creates `.uscha/` and
its `.gitignore` when missing).

```bash
python qa_ledger.py exec-view --ledger QA-LEDGER.json --out build/exec [--json]
#   [--acceptance FILE]   default defaults.acceptance_file, else ACCEPTANCE.md (relative to the ledger)
#   [--junit FILE ...]    repeatable, relative to the ledger; default reports/junit/*.xml beside the ledger
#   [--repo NAME]         which repo's measured block and test runs; default: the only one
#   --out is relative to the current directory
```

| File | Rows |
|---|---|
| `exec-acceptance.json` | one per criterion id: `ac`, `capability`, `area`, `status`, `criterion` |
| `exec-capabilities.json` | the groups: `capability`, `title`, `promise`, `order` |
| `exec-status.json` | one row from the ledger's `measured` block, `test_runs` and `release_bumps`, plus `readinessReasons`, `evidenceCurrent` and `evidenceReason` (below) |
| `exec-runs.json` | the repo's `test_runs`: `run`, `repo`, `at`, `status`, `minutes` |

`status` is `green` (a passing testcase carries the id and no failing one), `red` (any failing or erroring testcase does),
`unmeasured` (only skipped testcases, or no report at all), `not-reported` (listed in the acceptance file, named by no
testcase) or `unlisted` (named by a testcase, not listed). A value the ledger does not carry is `null`; a missing report or
ledger is UNMEASURED with the reason in the summary (`--json`) and in each file's `meta`. No acceptance file exits 2 and
writes nothing. The verb reads the report files as they are: it does not apply the witness or freshness rules of
`readiness`, so a hand-written report reads green here. With several repos and no `--repo` (or with none), the
repo-specific status fields (phase, loops, the last run) are `null` and `exec-runs.json` holds every repo's runs; a `--repo` the ledger does not name reads `null` with no
reason line.

The grouping is yours: `exec_view.capabilities` in `uscha.config.json`:

```json
"exec_view": {"capabilities": [
  {"id": "money", "title": "Money is right", "promise": "Totals add up.", "match": ["billing", "refund"]}]}
```

A section joins the first capability whose `match` keyword is a case-insensitive substring of the nearest header above the criterion (`##` or deeper; a `#` title is not a section); the rest are
`other`, and ids named only by a testcase are `unlisted`. With no block everything is one group, `all`. The block is checked
by `init` and by the verb (T228 measures both): an unknown key, a duplicate or reserved id (`all`, `other`, `unlisted`) or an empty `match` is refused
with the key named. Measured by T228 (AC-EX-01..07).

**Two fields for a client-facing page (ADR-074, T228 AC-EX-08/09).** Both come from the function `readiness` itself calls for its
completion gate; the view decides nothing and re-implements nothing.

- `readinessReasons` is a list of text: exactly `completion.reasons` of `readiness --json --verbose` over the same ledger, the reasons
  the completion floor (ADR-070) still holds open: a floor tool that never ran or ran before a code change, the static analyzers, the
  tests, a declared corpus, an unconfirmed `origin: agent` item. An empty list means the completion gate holds no reason; it does not
  say the score is uncapped, because the score can also be capped by other caps (open findings, an escalation) that `readiness` prints
  and this field does not carry.
- `evidenceCurrent` is `true` when the last witnessed `test-run` of the repo ran on the current code (the floor's tests rule: the run
  passed and no code file changed since its tree), `false` otherwise, and `evidenceReason` says which: no witnessed run, the last run
  failed, or code changed after `TR-n`. The JUnit files the rows were read from must also be the reports that run recorded, the same path
  and the same bytes (`--junit` may name only those): a hand-made file, a copy under another name or an edited report leaves it `false`. With no JUnit report it is `false` ("no test report"), because every row then reads
  `unmeasured`. With no readable ledger all three fields are `null` like every ledger field, and the reason is the `UNMEASURED` line of
  the file's `meta`. The repo is `--repo`, else the only one the ledger names; with several and no `--repo` the two evidence fields are
  `null` and `readinessReasons` still lists every repo's reasons.

**The deck (ADR-074, T230).** The `uscha-exec-deck` skill turns the four datasets into one self-contained HTML deck, and nothing else:
it runs `exec-view`, then `exec-deck-render.py`, then opens the file. The renderer reads only these datasets (and `language.artifacts`
of `uscha.config.json`) and writes `reports/exec/exec-deck.html`, or `--out`.

```bash
python .claude/skills/uscha-devloop/qa_ledger.py exec-view --ledger QA-LEDGER.json --out reports/exec
python .claude/skills/uscha-exec-deck/exec-deck-render.py [--data reports/exec] [--out reports/exec/exec-deck.html] [--config uscha.config.json] [--no-open]
```

Eight fixed slides: cover, at a glance, capabilities, the rule, what is open (12 criteria per slide; a message when none), run history
(red runs shown), the two numbers with `readinessReasons` (always present), how to read it. When `evidenceCurrent` is not `true` every
slide carries a "Draft: the evidence is not current" band with the reason. English and Spanish copy tables ship in the template, chosen
by `language.artifacts` (default English; an unknown tag falls back to English with a note). The deck is deterministic (no clock),
Python 3.8 standard library only, offline (no external resource of any kind), every dataset string HTML-escaped, and printable (with
JavaScript off, or when printed, the slides flow one under another). A field the datasets carry as `null` reads "not measured".
No acceptance dataset: exit 2, nothing written. Native PDF and PPTX export are not provided; the browser's "Print to PDF" is the PDF
path.

## Witnessed static evidence (ADR-073, 2.28.0) - who ran this analyzer?

`test-run` witnessed the tests (ADR-055); `static-run` witnesses the analyzers. `ingest-gate` reads whatever its globs find: no
commit, no tree, no run, no hash, so a report from any earlier build counted the same as a real run. `qa_ledger.py static-run
--repo R [--timeout S] [--json]` runs the analyzers the project DECLARED, inventories the report set between every command (the
ADR-066 born rule: a report is born when it was absent before, or its bytes, its file id or its `mtime_ns` changed) and ingests
only the reports the run wrote, with the same parsers `ingest-gate` uses (SpotBugs + FindSecBugs, PMD, Checkstyle, ruff, mypy,
ESLint, tsc, golangci, clippy, clang-tidy, detekt, swiftlint, SARIF for dotnet). It records `SR-n` in `static_runs` and links every
`static-gate` step it writes to it (`run_id`).

**What you declare** (`uscha.config.json`, per repo):

```json
{"name": "backend-api", "path": "backend-api", "type": "maven",
 "static_commands": ["mvn -B -q compile spotbugs:spotbugs"],
 "static_reports": {"spotbugs": "target/spotbugsXml.xml"}}
```

- `static_commands`: a nonempty list. A string runs through the platform shell (`cmd.exe` on Windows, `sh` elsewhere); a list of
  strings runs as argv, no shell, as `test_command`. EVERY entry runs, in order, every time: analyzers exit non-zero when they find
  something, so chaining with `&&` would skip the second one. There is no default by type: nothing declared prints UNMEASURED,
  exits 2 and records nothing that gates. The live `uscha.config.json` beside the ledger wins (only when it lists the repo), then
  the frozen copy; the origin (`live-config` / `frozen`) is recorded.
- `static_reports` (optional): `{tool: path}` when the project writes a report where the type globs do not look. The path is
  relative to the repo and replaces the globs for that tool. `init` and the verb refuse a malformed value with the key named, and
  refuse a path the engine counts as SOURCE for the repo type (its extension is a code extension, or it is a build file such as
  `pom.xml`): an override names the file an analyzer WRITES, never code the completion floor must keep watching.
- Commands run from the repo's `path`. No default timeout; `--timeout S` applies to each command.

**The status comes from the born reports, never from an exit code.**

| Situation | Status | Exit |
|---|---|---|
| at least one report born, with or without findings | `COMPLETED` | 0 |
| every command ran, no report born | `NO_REPORT` | 2 |
| nothing declared | UNMEASURED | 2 |
| a command timed out, or could not start (exit 127) | `TIMEOUT` / `FAILED` | 1 |

Each command's exit code is recorded. A command that wrote no report and either failed or ran in a run that wrote none is named
in `missing` with its `output_tail`; the reports the other commands wrote are still ingested. Findings never move the exit code:
they go through the severity gate (`gate-check`, `readiness`). A `TIMEOUT`, `FAILED` or `NO_REPORT` run is recorded but writes no
step. A born report a parser refuses (malformed) exits 2 and records nothing, as `ingest-gate` does. The steps join the repo's
latest iteration number (1 on a fresh repo).

**Fail closed.** `readiness`, `converged` and `phase` count a linter `static-gate` step only when it is linked to an `SR-n` since whose
tree no code changed, by the completion floor's own comparison (ADR-083: committing exactly the measured tree is not a change and neither is a
recorded release bump; an edit to any code path is, a config file included). A run recorded before ADR-083 compares the source tree as ADR-055 does. A run also counts only while the declaration it ran (`static_commands` + `static_reports`, recorded as `declaration_sha256`)
equals the declaration resolved now: a command swapped in the live config for one run and reverted leaves a run that is not current, and a run
recorded without the digest is not current either. With no git work tree at all, a COMPLETED run stands and never goes stale (as `test-run`),
as long as it is of the declaration resolved now and left no declared command missing. A step written by `ingest-gate` (no link) is shown as `unwitnessed` by `readiness` (the `top` step timeline and `summary` still render it by its gated count) and never counts as clean, and a repo whose linter records are all
unwitnessed or stale reads the static dimension UNMEASURED (0.0). A source edit after the run makes it stale, with no grace period.
**Amendment C (2026-12-07, owner decision): a red blocks, a green never counts.** An unwitnessed or stale linter record WITH findings at or
above the severity gate keeps blocking `converged`, `phase --require pr-ready` and the BLOCKER/CRITICAL cap exactly as before ADR-073,
with a reason naming the tool and the exit that exists for THAT red (a `static-run` that rewrites its report path clean, or a human `floor-exception --tool static`; a combined `ingest-gate --combined` record can only be suspended by the exception); a `static-run` at the current tree lifts the red of each report path it rewrote clean (amendment F). A red recorded by 2.27 or earlier without per-path results is not lifted by a `static-run` either (only the exception, or a later legacy clean record). A record with zero gated
findings never counts as clean. Per tool, only a record of the NEWEST run that still describes the code counts as evidence; an open red of an
older run is lifted only as amendment F says (below): a run that did not WRITE the tool, partial or complete, lifts nothing. A repo whose only static-gate records are fact gates
(`gate:qa-tools`, ...) reads static UNMEASURED: they say nothing about an analyzer. A SHELL entry's exit code (127, 9009, anything) is any other
non-zero exit; `FAILED` is only an argv entry `_run_declared` could not start. Fact-gate records (`gate:*`, `blocker:*`, `rubric:*`)
are not linter records and are not filtered. The reports `static-run` writes (`target/`, `reports/`) are not source for the tree
stamp, so `readiness` right after a run reads it as current. This covers the reports the LATEST run recorded (amendment A): any other untracked,
not ignored file there -- a report no parser read, one an older declaration wrote -- is code to the floor, so since ADR-083 `readiness` reads the
run as stale over it too, as the floor already did. Run `static-run` once more: the new run
has seen the file. If its bytes change in every run, that never settles: ignore it in git, declare it, or stop writing it. `check-terminado` (the seal) reads static findings through the readiness cap
(`BLOCKER/CRITICAL open`, `readiness --cap-only`), which follows the same filter, AND since amendment D (below) requires the completion-floor `static`
condition: a repo with no COMPLETED `static-run` at the final tree is not sealed unless a human `floor-exception --tool static` excuses it.

**Amendment D (2026-12-07, owner decision): static analysis is part of the ADR-070 completion floor.** At completion (`readiness` READY, `check-terminado`, `pr-gate` pr-ready) every repo of a lint-capable type needs a COMPLETED `static-run` current at the final tree (the floor's own code-change test, on the `floor_tree` the run records) with no gated finding open; an unwitnessed or stale red still blocks (amendment C). A repo with no `static_commands` fails with `static: no analyzer declared (static_commands) in R`. The only exit is the existing per-tool floor exception, here the pseudo-tool `static` (`floor-exception --repo R --tool static --reason ... --requested-by NAME`, human-only, invalidated by a later code commit). `readiness` shows `static pass | missing | invalidated | red | exception FE-n` in the `--- completion floor` line, and the cap-49 label names it. There is no per-turn method-guard signal: the control is at completion only. A project can no longer finish without a witnessed static run or a human exception. **Migrating an existing project:** a lint-capable repo that declares no `static_commands` now fails this floor, so a project that was READY before 2.28.0 reads not-READY until it declares `static_commands` and runs `static-run --repo R` at the final tree, or a human records `floor-exception --repo R --tool static`. The floor applies to the types in `STATIC_LINT_TYPES` only: `flutter` and `generic` are outside it (no floor condition, no `doctor` row, no UNMEASURED reading), and a `static-run` of one of them is a diagnostic.

**F. (2026-12-08, owner decision; reverses the first wording of AC-SR-21) An open gated red recorded for tool T by a static-run is lifted only by a newer static-run that is current, complete and WROTE a report for that same tool T this run with zero gated findings.** Current: its declaration digest equals the declaration resolved now and its tree is current; complete: empty `missing`; wrote: the report was born or rewritten by that run and freshly parsed. "Not written" never counts as clean: an analyzer that exits 0 and writes nothing, a report left unchanged by the run (the run records its sha256 in `unchanged_sha256`: it stays out of the code-moved test while the bytes hold, but it was not written), and a tool absent from the newer run (dropped from `static_commands`) all leave the older red blocking. **Round 3 re-keys the red by (repo, tool, report path)**: every run records `report_results` (path, kind, sha256, reported, gated) for each report it parsed, and each step records `report_gated` (path -> gated findings). The ONLY red -> clear transition for a path is a current, complete run that freshly parsed THAT EXACT path with zero gated findings; an unchanged report, a vanished path, a dropped tool, a re-pointed override (the old path keeps its red), a partial, stale or digest-changed run, and any report the engine rejected clear nothing, and a tool with an open red path the run did not rewrite gets no `fixed` credit. A run record without `report_results` is not complete (fail closed). A command whose report was rejected (empty from a failed command, zero findings from a failed command, mypy without a summary, a mypy summary claiming N errors with fewer than N parsed) is `missing` whatever its exit code and whatever the other commands wrote; the output names the file and the reason. A mypy line may carry `--show-error-end` positions or be module-level (`file: error:`). Old records with no per-path results keep their red under an unnamed path that NO run lifts (it names no report path a run could be shown to have rewritten): its exit is the human exception. A red lifted by a run that later goes stale (code or declaration changed) counts again, and the reason says the lifting run is no longer current. Every mypy report needs mypy's summary line, even one that holds findings (a truncated report is refused); a UTF-8 BOM is read through. **G. (2026-12-08, owner decision) A confirmed, in-force human `floor-exception --repo R --tool static` suspends the static reds of that repo everywhere**: `gated_open`, the readiness text (which names the exception id), the BLOCKER/CRITICAL cap, `converged` and `pr-ready`. "In force" is the completion floor's own rule (`_qf_exc_view`: confirmed by a human, granted on the current code, invalidated by a later code commit); an unconfirmed (agent) request suspends nothing, and the exception covers the static condition only, never a review-tool or tests condition. One predicate (`_static_last_and_open`) decides all of it, so the consumers cannot disagree, and a tool counts once even when a static-run record and an `ingest-gate` record of it are both red. **Rows 20 and 21 (2.28.0 round 5):** a red recorded by 2.27 or earlier without per-path results (no `report_gated`) is superseded only by a LATER legacy clean record of the same tool (no run id, gated 0), as 2.27 read it; a `static-run` and a 2.28 clean `ingest-gate` (it carries per-path data) never lift it, so its exits are that legacy clean record or the human `floor-exception --tool static`. A red path absent from disk is cleared by a declared command that writes it clean again, and the message says so while listing the other open paths. A lift recorded by a run that is no longer current reopens the red; a declaration change says to re-declare.

Two rules added by the ADR-073 amendment of 2026-12-07 (owner decisions). **A. The reports a `static-run` wrote are not code for the ADR-070 completion floor**, like the reports a `test-run` wrote: a static run that rewrites a tracked `reports/ruff.json` stales neither an earlier witnessed `test-run` nor a review pass. The exemption is bound to the recorded bytes (the sha256 in the latest COMPLETED `SR-n` of the repo): a later hand edit of that file is code again. `reports/` is evidence and is never git-ignored. **B. A report of 0 bytes counts only when the command that wrote it exited 0** (a clean `tsc --noEmit` writes nothing and succeeds). The report set is inventoried between commands, so a report is attributed to the command that wrote it; an empty report from a command that exited non-zero (a tool that never started, behind a shell redirect) is named in `missing` with that command's exit code and `output_tail`, and when no report remains the run is `NO_REPORT` (exit 2).

**E. (2026-12-08, owner decision) A born report of a TEXT kind (mypy, tsc, clang-tidy) that parses to zero findings counts only when the command that wrote it exited 0; a mypy report also needs mypy's own summary line at any exit.** Those parsers skip every line they do not recognize, so the shell's "not recognized" line of a tool that never started (`mypy src > reports/mypy.txt 2>&1`) or a crash traceback is a non-empty report with zero findings. From a non-zero command it is rejected like an empty one (listed in that command's `rejected_zero_findings`, the command becomes `missing`); a failing tool that DID report findings counts, and so does a clean tool that exited 0. JSON, XML and SARIF reports are untouched: a malformed file already makes the parser refuse. A report that vanishes between the inventory and the size read is not born (no abort). mypy ALWAYS prints a summary line (`Success: no issues found in N source files` or `Found N errors in M files`), so a mypy report with no finding and no summary line is not evidence at any exit code (the command becomes `missing`: `mypy . | tee reports/mypy.txt` with mypy missing exits 0 and leaves such a file), and `--no-error-summary` in a mypy `static_commands` entry is refused. `tsc` and `clang-tidy` can legitimately print nothing when clean, so a masked exit 0 (`| tee`) of those two stays a known residual: the kit cannot tell an empty clean report from an empty report of a tool that never ran. A `static_reports` override must be relative in every form (no leading slash or backslash, no drive such as `C:q.json`, no `..`) and two tools may not share one path.

**Fixes of the 2.28.0 review rounds.** A run counts for readiness and the floor only while its `declaration_sha256` equals the declaration resolved now (JD-01). A run is COMPLETE when it is `COMPLETED` and `missing` is empty; the completion floor passes only on the newest run of the current declaration when it is complete, else it reads `static missing` naming the command (JD-02). A red record of an older run keeps blocking unless a newer run that is current, complete AND wrote that tool clean exists (CR2-01, refined by amendment F); an `ingest-gate` red is unchanged (amendment C). A live declaration the engine refuses reads the floor as `static invalidated` with the refusal as the reason; it does not stop `readiness`. The static footprint never exempts a source-relevant path (JD-03).

`ingest-gate` stays as a manual and diagnostic verb: its records are parsed and diffed as before but never count as clean (a red one still blocks, amendment C).
`doctor` names every repo of a lint-capable type (maven, python, node, go, rust, dotnet, cpp, gradle, swift, ant) with no
`static_commands` in one `warn` row; it reads only the config, and the exit code does not move. Installing an analyzer is never
done (ADR-052). Measured by T229 (AC-SR-01..63). What stays trusted is the declared command: the engine proves "this command ran at
this tree and wrote these bytes", never that the command analyzes anything.

## Review precision (ADR-077) - which findings were wrong, per tool and per release?

Uscha measures how much each review tool reports (`review yield`, ADR-062); this adds how often it was right. Two numbers, each under
its own name, because the history only supports one of them.

- **`log-step --rejected-ids ID[,ID...]`** names the findings of THIS pass the author judged wrong. Every id must appear in the pass's
  `--findings` report (the ADR-070 format: a heading or bullet that starts with `XX-nn`); an id that does not is exit 2 and nothing is
  written, and so is `--rejected N` with a different number of ids. `--rejected N` alone keeps working as before; its pass says how many,
  not which, so it does not count toward precision. `--rejected-ids` on a pass with no counted findings report is exit 2 too (an empty list
  included: there is no verdict to record). A pass whose report counts records `rejected_ids` (an empty list when nothing was
  rejected) and `report_ids` (the ids that report names: the report file is git-ignored, so the ids precision is measured over travel on
  the step).
- **The verdict is narration.** It is the agent's own judgement, labelled so. A rejected gated id does NOT close its debt: the debt rule
  (ADR-056 / ADR-060) still needs a fix, or a deferral a human confirmed. `converged` and `phase --require pr-ready` keep naming it.
- **`qa_ledger.py review-precision [--repo R] [--json]`** is read-only. For each review tool (the `defaults.qa_tools_order` list, else the
  three floor tools; the linters that `static-run` runs are not review tools) and each period it prints:
  - **precision** = 1 - distinct rejected ids / distinct reported ids, over the passes that carry `rejected_ids`; `n/a` when no finding
    was reported, `UNMEASURED` when no pass of the period carries the field. An id counts once per tool and per period, so a finding id
    that restarts in a later pass of the same period (a second `CR-01`) is the same id: number findings uniquely within a release.
  - **action rate** = (fixed + deferred) / reported over EVERY pass of the period, labelled `action rate`, never `precision`.
  Periods are releases: a pass belongs to the first `release-bump` record at or after it (`release_bumps`), and the passes after the last
  one are `current`. Every pass written before the field existed lacks it, so its period reads precision `UNMEASURED` and shows only the
  action rate: the history never reads as a 100 % nobody measured.
- **`readiness`** prints one advisory line, `--- review precision (current, advisory): ...`, and carries `review_precision` in `--json`,
  only when a measured review pass is in `current`. Neither verb changes a score, a cap or an exit code.

Measured by T233 (AC-PR-01..10). A human-signed verdict, a gate on precision and precision per severity are out of scope.

## Architecture fitness (ADR-078) - does the declared boundary hold?

`test-run` witnesses behaviour, `static-run` the analyzers, `security-scan` the secrets; `arch-run` witnesses the module boundaries a
project declares. The engine does not parse imports and installs nothing: it runs the commands the project wrote and reads their exit
codes, the one contract every architecture tool honours.

**What you declare** (`uscha.config.json`):

```json
{"repos": [{"name": "backend-api", "path": "backend-api", "type": "maven",
            "architecture_commands": ["mvn -B -q test -Dtest=ArchitectureTest"]}],
 "architecture": {"timeout_s": 300}}
```

- `repos[].architecture_commands`: a nonempty list, each a string (platform shell) or a list of strings (argv), as `static_commands`. The
  live `uscha.config.json` beside the ledger wins (only when it lists the repo), then the frozen copy. A malformed value is refused with
  its key named.
- `architecture.timeout_s` (default 300): bounds each command.

Examples, one per stack (none is installed by the kit):

| Stack | Tool | Declaration |
|---|---|---|
| Java | ArchUnit, run through the test runner | `"architecture_commands": ["mvn -B -q test -Dtest=ArchitectureTest"]` |
| Python | import-linter | `"architecture_commands": ["lint-imports"]` |
| JavaScript | dependency-cruiser | `"architecture_commands": ["npx depcruise src --config .dependency-cruiser.cjs"]` |

**`qa_ledger.py arch-run --repo R [--json]`** runs every declared command in order, in the repo's `path`, whatever the earlier ones exit,
and records each command's exit code and duration as `AR-n` in `arch_runs`.

| Situation | Verdict | Exit |
|---|---|---|
| every command exits 0 | `HOLDS` | 0 |
| any command exits non-zero | `BROKEN`, naming the command | 1 |
| a command times out or cannot start (argv or a shell string; a missing tool is `could not start` on every platform, `cmd.exe` included) | `UNMEASURED`, naming the command and the cause | 2 |
| nothing declared | UNMEASURED; nothing is written | 2 |

A run with a non-zero command and a command that could not run is `BROKEN`: a measured break is never masked. `UNMEASURED` is never read
as holding or as broken. The combined output of a run is written to `.uscha/arch/AR-n.log` beside the ledger (the directory ignores
itself); the record keeps the path, its sha256, the exit codes and the durations, never the text, so a secret a tool prints cannot enter
the committed ledger. A log is not a code change: it is outside the completion floor's code predicate, like `.uscha/reviews/`. A log is
kept to 8 MiB; past that the rest is cut and the log says so with a `[the log is cut here` line.

**Declared means fact.**

- A `BROKEN` latest run writes a `gate:architecture` record, the plumbing `smoke-ingest` uses: it caps `readiness` at 65 and blocks
  `converged` and `phase --require pr-ready`, each naming the command. A later `HOLDS` run clears it (latest per tool wins); an
  `UNMEASURED` run does not.
- A repo that declares the check and has no run, whose latest run is `UNMEASURED`, or whose `HOLDS` run is stale makes
  `phase --require pr-ready` refuse, naming why. Stale is the completion floor's own code predicate, reused: a code path that differs
  now from the tree the run began on. A Markdown-only change, the ledger and the engine's `.uscha` state are not code, and neither is a file
  the declared commands themselves wrote (a report they leave in the tree is the run's own footprint, until someone edits it). A `HOLDS` run
  is also stale when the commands declared now differ from the ones it ran (added, removed or changed), and when it was recorded with no git
  stamp but git can be read now.
- A repo that declares nothing reads `architecture: not declared` and is never blocked by it.
- `readiness` prints one `--- architecture:` line per repo (`holds AR-n`, `broken AR-n: <command>`, `stale (...)`, `unmeasured (...)`,
  `not declared`) and carries an `architecture` object per declaring repo in `--json`; the gates rollup counts the broken record like
  any fact gate. It is NOT part of the completion floor, so a project that declares nothing is unchanged.

Measured by T234 (AC-AF-01..11). The ledger holds no finding-level detail: the verdict is per command, the details are in the log file.

## Environment problems (ADR-084) - what did the environment keep from being verified?

An agent meets problems that are not defects of the code and not doubts about the SPEC: a missing file, a credential nobody gave it, a tool
that fails without saying so. `escalate` and `flag-blocker` stop the work; the chat is lost in a run with nobody in front of it.
`environment-problem` is the third place: a record that says what went wrong and what it left unverified, and nothing stops.

```bash
qa_ledger.py environment-problem --repo R --title T --evidence E --unverified U     # records EP-nnn, open
qa_ledger.py environment-problem --id EP-nnn --resolve --note N                     # closes it; an agent may run it
```

- **Required.** The four of a report (`--repo`, `--title`, `--evidence`, `--unverified`) are nonempty; `--unverified nothing` is how a report
  says it affected nothing. A close needs `--id` and `--note` (how it was solved). A missing or empty one, an unknown repo or id, a close of a row
  that is not open, or `--id` / `--note` on a report is **exit 2** and nothing is written. Success is exit 0.
- **One row per open problem.** A report with the repo and the title of an open row (the title compared without case or extra spaces) writes
  nothing, names the open id and exits 0. After the close, or in another repo, the same title is a new row.
- **Closing is not a human act.** The closed row stays in the ledger (`status: closed`) with the note and `resolved_at`. No gate reads
  the rows: not `readiness`'s score or caps, `pr-gate`, `converged`, `phase`, `check-terminado`, nor the method guard. The verb adds no step to the
  event feed.
- **`readiness`** prints, only while a row is open, one line `! environment problems open: N` and under it `EP-nnn repo/title -- unverified: ...`
  per row, and carries the open rows as `environment_problems` in `--json`. With none open the text and the payload are the ones from before the
  verb. The rows appear nowhere else by default: not in `exec-view` and the client deck (a path or the name of a credential is not for a client),
  `dashboard`, `top` or `summary`.
- **The devloop skill** is the only one told to use it. It reports when something in the environment left work undone or unverified, does not
  report what the engine already records (a tool `qa-tools-check` found missing, a `test-run`, `static-run`, `arch-run` or `security-scan` that timed
  out or could not be measured; the skill says it, the engine does not check it), and lists the open rows in the PR body under **Environment
  problems, open** (`none` when empty).
- **The refusal of secrets does not catch everything.** The ledger is committed with the project, so a report or a note with text shaped like a secret
  is refused (exit 2, nothing written; the message names the kind and the argument, never the text): a private key, an AWS, GitHub, Slack, Google,
  Anthropic, OpenAI or live Stripe key, a JWT, a bearer token with a digit or a capital in the middle, a password inside a URL, and an assignment
  (`name = value`, `name: "value"`, `"name": "value"`, `--name value`) to a name with `password`, `passwd`, `secret`, `token`, `api_key` or `credential` in it, or to
  `pass` or `pwd` when it is `=`, a quoted key or a flag. The value has 8 or more characters; a quoted one is read whole, spaces included. It passes when the WHOLE
  value says there is none (`missing`, `unset`, `none`...) or only names where it is (`<redacted>`, `$VAR`, `${VAR}`, `$(command)`, `%VAR%`), when the name is a
  file (`secrets.py: ImportError`), when `pwd` is a folder, and when an unquoted word of letters alone follows `name: ` (`token: unauthorized`, `password: authentication failed`).
  It is a list of shapes, not a detector. It misses a value of fewer than 8 characters, a password made of letters alone, or of words joined by hyphens, written as `password: value`, a secret told in words (`the password is ...`), a bare random string, HTTP
  `Basic`, a URL with a password and no user, and a key of another vendor. It has false positives (`--token authentication`, `token: ECONNREFUSED`, `token: ********`): write the sentence another way, never
  paste a value into a report, and look before you commit the ledger.

Measured by T237 (AC-EV-01..10). Narrative: ADR-084. No measurement of ours says how often the problems happen; the rows are the first.

## Rules without a test (ADR-086) - which rules of the CONSTITUTION does no measured criterion cover?

`CONSTITUTION.md` holds what may never be violated, but the engine learns of a breach only when someone records it with `flag-blocker`: a rule that
nothing checks can sit in the file for years and nobody sees it. `readiness` now reads the file and says which rules a measured criterion covers.
Nothing blocks: the block is advisory and no verb reads it.

- **What is a rule.** A list item whose id is `INV-<NAME>-<nn>`: `- **INV-VERSION-01 -- Title.**` or the same as a
  checkbox, `- [ ] **INV-SEC-01 -- Title.**` (the shape of the template). In a checkbox the id can be followed by anything
  (`**INV-SEC-01: Title.**`, `**INV-SEC-01** Title`, no bold at all); a plain bullet is seen only when its id is in bold and is followed by a dash, a
  colon, a full stop (a space may come before it) or the closing `**` (`- **INV-SEC-01:** t`, `- **INV-SEC-01.** t`, `- **INV-SEC-01** t`), and the id is read whole. `ir-extract` takes its `INV` nodes from the
  same reader, so it reads the same rules and ids (a title that wraps is joined with single spaces into its statement). A checkbox item with no
  such id is counted as a rule **without an id**. A plain bullet with no such id, a paragraph, a fenced block and an HTML comment are not rules. A rule is its line and the lines that wrap it (up to a blank line, a heading,
  a fence or the next list item). The same id declared twice is one rule (the first declaration speaks) and is named.
- **How a rule gets a test.** A criterion of the acceptance file *names a rule* by writing its id in its line or in the lines that wrap it
  (`- [ ] AC-02 - ... (INV-VERSION-01)`). Only a criterion with an `AC` id counts, since only it has a measured result; a mention in a test file, in
  prose, in a heading, in a fenced block or in a comment does not. The class comes from the result `readiness` already computed for that
  criterion: `tested` (measured green), `failing` (measured red), `unmeasured` (named, never measured, or its evidence is stale), `no test` (no
  criterion names it) or `not testable`. With several criteria the worst answer wins: red, then unmeasured, then green. The checkbox of the criterion
  changes nothing, and the criteria are read whole whatever `--section` asks.
- **A rule nobody can test.** `(not testable: <reason>)` on the rule puts it in its own class; without a reason it does not count. Written by an
  agent it carries `(origin: agent)` and counts only with `confirmed: YYYY-MM-DD` (ADR-044): an unconfirmed or malformed one counts for nothing, so
  the rule stays `no test`. A criterion that names the rule wins over the mark, so a red never hides behind it.
- **`readiness`** prints, only when the project has a `CONSTITUTION.md`, one header line -- `rules without a test (CONSTITUTION.md, ADR-086): N with
  an id -- n tested, n failing, n unmeasured, n no test, n not testable; n without an id` -- and under it the ids of the `failing`, `unmeasured` and
  `no test` rules and the ids declared twice (12 ids per line, then `+N more`). The header starts with `!` when something needs an answer and with a
  dot when nothing does. `--json` carries the same as `constitution_rules` (the ids of every class, `total`, `without_id`, `duplicate_ids`). With no
  `CONSTITUTION.md` the text and the payload are the ones from before; a file that cannot be read prints `UNMEASURED` and breaks nothing. The score,
  the caps and every exit code of `readiness`, `pr-gate`, `converged`, `phase` and `check-terminado` are the same with or without it.
- **The template** gives every checkbox rule a unique id. `init` never edits an existing `CONSTITUTION.md` (a differing one is reported as a
  conflict and left as it is), so a project written before the ids sees only the count of rules without an id until someone gives them one.
- **What it does not do.**
  - A criterion *names* a rule; the engine does not judge whether the criterion covers it. A criterion can name a rule and test something else: whether
    the link is honest is for the person who wrote it and the one who reviews it.
  - Rules written as prose (a plain bullet without a bold id, a paragraph) are not seen, not even as rules without an id.
  - `no test` and the count without an id read the two documents and nothing else, so they do not depend on whether the ledger is fresh; `tested`,
    `failing` and `unmeasured` are as fresh as the evidence of the criterion that names the rule.
  - It does not detect a breach of a rule: that is still `flag-blocker`.

Measured by T239 (AC-UT-01..10). Narrative: ADR-086.
