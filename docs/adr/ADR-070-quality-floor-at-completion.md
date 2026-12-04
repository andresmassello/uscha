---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py
  - uscha-kit/.claude/skills/uscha-devloop/SKILL.md
  - uscha-kit/.claude/skills/uscha-discovery/SKILL.md
  - uscha-kit/hooks/
  - CONSTITUTION.md
model: required
model_manifest: docs/quality-floor/models/models.json
---
# ADR-070: A quality floor at completion -- nothing is complete until code-review, judgment-day and improve reviewed the final code

## Status: Accepted and implemented in 2.25.0 — decided by the owner on 2026-12-01 (an `adr-refine` interview, five questions).

Every decision below was confirmed by the owner in the interview, including the model decision
(`model: required`), so none carries `(origin: agent)`. The points the model surfaced as assumptions were decided by
the owner the same day (decision 7). The narrative SPEC is in `docs/quality-floor/` (repo rule 8, because the model
lives there); the criteria AC-QF-01..12 are in `ACCEPTANCE.md` and measured by T212 (a claim about the engine only as
far as that suite measures it, repo rule 2). Implementation notes that the decisions left open: a findings report must
live under `.uscha/reviews/` next to the ledger, because the engine can only observe a directory around the review (the
ADR-066 rule) and not a clock; an exception binds to the code state at its request, and the guard rule for the
`floor-exception` verb lives in the PreToolUse hook, a second layer behind the engine's own refusal in an agent's shell.

## Context

A field project reached `readiness` 100/100 READY and a SEALED `check-terminado` without judgment-day or improve
ever running, with 29 passes logged as `code-review` that were ad hoc reviewers. A read-only verification of the
engine found why:

- The engine has no default QA tool order (`ENGINE_DEFAULTS["qa_tools_order"] = None`), `init` writes none, and the
  devloop SKILL promises a default `code-review -> judgment-day -> improve` the engine does not apply.
- With neither an order nor `review_tiers` (an init'd config writes tiers since 2.16; the field project had none),
  convergence falls into a window mode where `--tools-per-cycle` -- an agent flag, default 3, not frozen -- decides.
- `log-step` accepts `source=builtin-assumed` passes, and `readiness` never shows measured against assumed.
- `--tests-passed 485` is silently recorded as false.
- `check-terminado` seals evidence integrity and never reads readiness caps or snapshot failures: SEALED while
  `readiness` read 35 with tests red.
- `readiness` prints advisories under a bare READY, and the operability note is the stored one, not re-measured.
- `by_tool.deferred` sums per-pass narrated counts (169 against 61 distinct).
- ADR-069 signal 1 counts HTML under `docs/` as code.
- The model question lives only in `adr-refine` step 9 (gated by `model_check.from_adr`), not in discovery or devloop.

Options considered:

- **A) Quality first: a fixed completion floor owned by the engine, per-loop economics untouched.** *(chosen)*
- **B) Make `review_tiers` mandatory and let the standard tier carry the floor.** Rejected: the tiers are per-pass
  economics a project tunes on purpose; the field project had no tiers at all, and a config the project writes is a
  floor the project can lower.
- **C) Keep the floor in the SKILL prose.** Rejected: the field project had the prose; the engine sealed anyway.

## Decision

1. **A completion floor (quality first).** During the work -- each loop, each slice -- nothing changes:
   `review_tiers` decide what runs per pass, cheap on purpose. At COMPLETION a fixed floor: for `readiness` READY, a
   `check-terminado` seal or `pr-gate` pr-ready, ALL THREE tools -- `code-review`, `judgment-day` and `improve` --
   must each have at least one witnessed pass over the branch's FINAL code; a code commit after a tool's pass
   invalidates that pass.
   - The floor belongs to the ENGINE, not the config: a project may ADD tools but never remove any of the three.
   - An exception is confirmed only by a human from their own terminal -- the same mechanism as ADR-069's
     `method-exit --confirm`, the agent's shell blocked -- and is visible in `readiness`.
   - Without the floor, `readiness` is capped with a named reason (for example "completion gate: judgment-day never
     ran on the final tree") and nothing seals.
2. **A REAL pass.**
   1. Witnessed (`review-start` ... `log-step --review RV-n`) AND carrying `--findings <file>`, a report born inside
      that window, its hash stored (the ADR-055 / ADR-066 born-of-the-run rule).
   2. `readiness` shows per tool whether it is MEASURED (an installed, hashed skill such as judgment-day or improve)
      or ASSUMED (the harness `/code-review`).
   3. `--tests-passed` stops being agent data: the verdict comes from the last witnessed `test-run`, and any value
      other than true/false is refused.
   4. `tools_per_cycle` comes from the config frozen in the ledger, not from a flag.

   Honest limit: a determined agent can still write a fake report; it cannot do so without leaving a hashed file a
   human can open.
3. **Closing.**
   1. `check-terminado` does not seal with failing tests in the snapshot, without the floor, or with any active
      readiness cap: SEALED means intact, fresh AND green.
   2. At completion these advisories BLOCK: a declared corpus never run (`corpus-run`), unconfirmed `origin: agent`
      items.
   3. The other advisories show in the verdict: `READY · N advisories open`, not a bare READY.
   4. Nothing from memory: operability and the other advisory checks are recomputed on each `readiness` instead of
      printing a stored note.
   5. Deferred findings are counted DISTINCT, not summed per pass.
4. **Rollout and loose ends.**
   1. The floor applies from day one, with no grace period: a project now READY without the three tools reads NOT
      READY with the named reason.
   2. `init` writes `method_guard.ignore: ["docs/**"]` (visible through the 2.23 `config_notice`) and the explicit
      order `qa_tools_order: ["code-review", "judgment-day", "improve"]`. The engine rule for ADR-069 signal 1 does
      not change.
   3. The model question is also asked by the discovery skill (when writing each ADR) and by devloop at start,
      whenever the project declares `model_check.from_adr`. The devloop SKILL stops promising an engine default and
      says the order is the config's, which `init` proposes.
5. **Model: required.** Properties: (P1) never complete while any of the three tools lacks a witnessed pass after the
   last code commit; (P2) an exception to the floor never counts without a human confirmation; (P3) never SEALED with
   tests red (widened by decision 7.5 to every completion). Vacuity config that MUST break: an agent confirming its own exception. The model
   (`docs/quality-floor/models/`) is written before any engine code.
6. **Invariant.** INV-QUALITY-01 in `CONSTITUTION.md`: nothing is declared complete unless the three quality tools
   reviewed the final code; the project cannot lower that floor, only a human-confirmed exception can.
7. **The points the model surfaced** (decided by the owner on 2026-12-01, after the model was written):
   1. **What a "code commit" is.** The floor uses its OWN engine definition, which no config can widen: a commit that
      changes any tracked file except Markdown, the method's artifacts and `docs/adr/`. `method_guard.ignore` keeps
      serving only ADR-069's turn block; it never decides which commits invalidate a pass.
   2. **An exception is invalidated like a pass.** It does not expire on its own, but a later code commit invalidates
      it exactly as it invalidates a pass: after a code commit the tool needs a new pass or a new exception.
   3. **An exception is per tool** (e.g. "no improve on this branch"), never one switch for the whole floor.
   4. **A human-requested exception is in force at once**, with no separate `--confirm`, as in ADR-069 decision 3;
      the agent's shell is blocked from requesting one in a human's name.
   5. **"Green" means the last witnessed `test-run` is green AND ran on the final code**, and it applies to every
      completion: `readiness` READY, the seal and pr-ready.
   6. **A tool a project adds joins the completion floor**: the project may raise the floor, never lower it.
   7. **Risk profiles.** A profile that relieves each loop (profile A: `code-review` only while working) keeps that
      relief per loop, but at completion it passes the floor like any project: one judgment-day and one improve pass
      over the final code.

## Reasons

- The field failure was a floor nobody owned: the order lived in prose, the per-cycle width in an agent flag, and the
  seal read integrity, not quality. A floor the engine owns cannot be configured away.
- Per-loop economics stay cheap because the expensive tools run once, at the end, over the code that ships.
- A pass that needs a report born in its window turns "a reviewer ran" from a narration into a hashed file.
- SEALED that can coexist with red tests is a word, not a seal.

## Consequences

+ READY, SEALED and pr-ready mean the three tools reviewed the code that ships, with green tests and no active cap.
+ measured against assumed tools, distinct deferred findings and recomputed advisories make `readiness` say what it
  measured.
- every completion costs one judgment-day and one improve pass over the final code; a late fix re-runs them.
- projects READY today without the three tools read NOT READY on upgrade, by design (no grace period).
- a risk profile that runs `code-review` only per loop still needs the other two at completion (decision 7.7).
- an exception does not outlive the code it was granted on: a late fix needs a new pass or a new exception.
- the floor raises the cost of a fake report, not its possibility: the human reviewer of the hashed report is the
  check out of the agent's reach.

## Out of scope

- Proving a reviewer was really the named skill beyond the hashes and the born-in-window reports.
- Changing the per-loop tier economics (`review_tiers`).
- Changing the engine rule for ADR-069 signal 1 (only `init` writes the `docs/**` ignore).

## Dependencies

ADR-044 (agent origin markers), ADR-051 / ADR-052 (declared QA tools), ADR-055 / ADR-066 (born of the run),
ADR-058 (the PR guard), ADR-061 (model-check), ADR-063 (slices, review tiers), ADR-069 (method guard; the human
confirmation mechanism).

## Implementation Plan

- Affected paths: the engine (`readiness`, `check-terminado`, `pr-gate`, `log-step`, `review-start`, `converged`,
  `init`, the deferred count, the floor exception and its PreToolUse guard), the devloop and discovery SKILLs, README /
  REFERENCE, `CONSTITUTION.md`.
- The devloop SKILL is corrected in the same change: profile A runs `code-review` only per loop, and at completion
  passes the floor like any project (decision 7.7) -- it stops telling a profile-A project never to invoke
  judgment-day or improve.
- The floor's code-commit definition (decision 7.1) is its own function in the engine, not ADR-069 signal 1 reading
  `method_guard.ignore`.
- Model first: `docs/quality-floor/models/`, then the RED cases AC-QF-nn that replay its teeth, then the code.
- Patterns: the born-of-the-run report (ADR-055/066), the human-only confirmation (ADR-069), the frozen config in the
  ledger.

## Verification

- [ ] The criteria AC-QF-01..12 in `docs/quality-floor/SPEC.md` and `ACCEPTANCE.md` are green in the suite.
- [ ] The model is green at its `ci` tier, its vacuity config breaks, and every counterexample has its RED case.

## Amendment (2026-12-01, owner decision) -- the release ritual's own commit is not a code change

*Scope of items 2 and 3 narrowed by the amendment of 2026-12-02 below: the masks apply only to paths a recorded release names.*

`tools/release.py` commits the working tree AND the version bump as X after the review passes. Read literally, the floor's
code definition counted that commit, no pass could survive it and this repo could never seal. Decided by the owner on
2026-12-01, kept narrow and generic (the code definition stays the engine's, immune to the config, decision 7.1):

1. **Content, not commits.** A pass was already compared by content (the stamp holds the blob of every code path that
   was dirty, the commit holds the rest): committing exactly the reviewed tree leaves a pass valid, an empty commit leaves
   it valid, one changed byte of code drops it. Unchanged; AC-QF-13 measures it.
2. **The bump is not a code change.** A path that differs from the stamp is still not moved when the difference is only
   what the ritual writes: the value of a `"version"` string in a JSON file, a `VERSION` file that is one line, or the
   engine's own derived-facts file (`SYSTEM-FACTS.json` with a `_derivation` object) with the same top-level keys. No
   config list names them. A second line in `VERSION`, another JSON key, a facts file without its derivation are code.
3. **A claims-only rewrite is not a code change.** The tokens `facts --write` rewrites (the engine's one recogniser,
   `_iter_claims`) are masked on both sides; a file equal after masking is not moved. A prose edit beside the claim, or a
   new line carrying a claim, is code. Limit, stated: the rule cannot tell a hand edit of a claim token from the
   writer's rewrite, because both are the same bytes.
4. **Cost.** No file is hashed on a read. The stamp is written with `git hash-object -w` so the old bytes stay in the
   object database; a comparison runs only for paths that already differ and could be exempt by shape (a version
   file, the facts file, a JSON file, or a text file that carries a claim token) and costs ONE `git cat-file --batch`,
   memoised for the command. A clean tree, an unchanged tree and a plain code edit launch nothing more (AC-QF-16). A
   pass stamped by an engine older than this amendment has no kept bytes and is treated as moved (fail closed).

Criteria AC-QF-13..17 (AC-QF-17 drives the real release script on its fixture: three passes on the reviewed tree, then X, then SEALED), smoke unit T215.

## Amendment (2026-12-02, owner decision) -- the three real passes of 2.25.0 and what they found

The first real `code-review`, `judgment-day` (two blind judges) and `improve` over 2.25.0 found nine defects the owner approved
fixing before the release (reports in `.uscha/reviews/`: JD-01..09, IM-01/02/03/06, QF-H1/H2, CR-01/02/06). Decided, in the
order of the review:

1. **Fail closed when git cannot be read.** `_qf_work` used to treat any failed `git rev-parse` ("dubious ownership", a lock,
   a moved `.git`, `GIT_DIR` pointing nowhere, `readiness --ledger <abs>` from a non-git directory) as "no git" and every
   pass read `pass`, the tests `green`. Now "never had git" and "git unavailable now" differ: when git cannot be read and the
   pass's floor stamp (or the last test-run's tree) carries a COMMIT, the pass is `invalidated` / the tests `older`, with the
   reason "git cannot be read now". A repo whose stamps carry no commit (it never had git) keeps today's behavior: pass, with
   the note. `readiness` also resolves the configured repo paths from the ledger's directory (as `pr-gate` does) instead of
   from wherever it ran. AC-QF-18.
2. **The release exemption is recorded, not guessed.** The 2026-12-01 masks applied to ANY file named `VERSION`, ANY JSON
   `"version"`, ANY line with a `vX.Y.Z` and the word "kit", `SYSTEM-FACTS.json` in any directory: a payload in `VERSION`, a
   lockfile dependency pin, a toolkit URL and a nested facts file kept a seal. The engine stays generic (decision 7.1: no config
   list) and still knows "the paths the ritual writes" because the RITUAL TELLS IT: `tools/release.py` calls the new
   `qa_ledger.py release-bump --version X.Y.Z --version-path P... --facts-path P --claims-path P...` in its step 2 and the
   engine stores the record (`release_bumps`) in the ledger the X commit carries. A path is compared masked only when a record
   names it, and the mask is shape-limited: the top-level `version` of a JSON file (and the `version` of the entries of its
   top-level `plugins` list: a marketplace manifest's own field, the one place the kit keeps a version below the top) when it
   is a strict semver on BOTH sides; a `VERSION` file that is ONE line, `<semver>` or `<word> <semver>` (the kit's reads
   `uscha-kit X.Y.Z`; the word must be the same on both sides); the derived facts file with the same top-level keys; and, only
   in a path recorded as a claims file (the paths of `tools/facts-gated-files.txt`), the claim tokens `facts --write` rewrites.
   Residual, named: a project (or an agent) can add a path to a record, so the widest thing a record can excuse is a semver
   value or a claim token in that path; it cannot make a mask accept anything else, and the verb refuses a path that is not
   inside the project. AC-QF-19.
3. **CRLF** is normalised on both sides before a masked comparison (`core.autocrlf` rewrote the ritual's own bump as
   different bytes). Nowhere else: a CRLF-only edit of ordinary code is still a change. AC-QF-20.
4. **A real pass has a minimal structure.** The pass is ATTESTED, not proven. The report needs at least 200 bytes, a counts
   line as its own line (`reported: N, gated (BLOCKER+CRITICAL+HIGH): M`) equal to the step's `--reported` / `--gated-reported`,
   at least N finding ids (`## CR-01 ...`, `- JD-01 ...`) when N > 0, and bytes that were not already in ANY file of
   `.uscha/reviews/` when the review began (a copy of an old report under a new name no longer counts). This raises the cost
   of a fake report; it cannot prove a review happened, and the three one-line files that read `100/100 READY` before the
   amendment now read `unreal`. AC-QF-21.
5. **The seal's readiness cap is bounded and fails closed.** `_readiness_cap` ran a second full `readiness` process with no
   timeout, silently passed when that child crashed, and recomputed the floor the seal had just computed. Now the cap is asked
   only when nothing else already fails the seal; the child runs in cap-only mode (an internal environment variable: it skips
   the floor, prints the cap alone and no verdict) with a 120 s timeout; a crash, a timeout, unparseable output or an answer
   that is not the cap makes the seal UNMEASURED (exit 2) with the named reason, never SEALED. A reader still never reaches a
   writer (AC-PF-30): it remains a child process. AC-QF-22.
6. **The code definition's carve-outs are narrow** (`_mg_is_code`, shared with ADR-069's signal 1, so signal 1 changed with
   it and its tests with it): only a `.uscha/` at the work tree root (or the one beside the ledger), the exact ledger's own
   name and its lock/tmp/recovery files, and `docs/adr/*.md` are excluded. `src/.uscha/x.py`, `QA-LEDGER.json.py` and
   `docs/adr/helper.py` are code. AC-QF-23.
7. **Limit, stated (like ADR-069):** `floor-exception` is human-only where the agent marker (`CLAUDECODE`) and the Claude
   Code PreToolUse hook exist. On a surface with neither (Codex, pi) nothing stops an agent from naming a human in
   `--requested-by`: the exception is in force at once and waives a whole tool. A token outside the agent's reach is the only
   real answer and is not built here.
8. **`verdict` is in the default `readiness --json` whenever it differs from `status`** (`READY . N advisories open`; adding
   it unconditionally changes the default payload the human-approved entry golden pins and needs the owner's re-approval of
   that golden -- the received file differs by `,\n  "verdict": "NOT READY"` after `by_repo`; not done): a bare READY over an open advisory is
   never printed in any mode. AC-QF-24.
9. **The guard** reads the verb position through a bare flag (`--json facts --check $(cat list)` passes; only an option that
   takes a value -- `--ledger`, `--cwd`, `--repo`, `--config` -- consumes the next token) and refuses a built token at the verb
   position of an engine segment even with no `--confirm` / `--requested-by` (`qa_ledger.py $V`). AC-MG-24.

Also: a failed removal of the security scan's temp directory (it may hold a plaintext secret) is named on stderr; the engine's
and the suite's robust removal chmod the parent directory and never a symlink; the suite root is made by `mkdtemp` under an
owner-checked, private base directory (AC-QF-25). Git launches of the three gates are measured as a whole process tree and
stay at or under their ceilings (AC-QF-26).

The model (`docs/quality-floor/models/`) is unchanged: its assumptions (a pass is real iff witnessed with a born report, a
code commit invalidates it, an exception needs a human) hold as written; the amendments narrow what "code commit" and "real"
mean in the engine and add a fail-closed branch, none of which the model's bounded state space distinguishes. Smoke unit T218.

## Amendment (2026-12-02, round 2, owner-approved review-fix package) -- the second real passes over the fixes

`code-review`, `judgment-day` (two blind judges) and `improve` ran again over the round-1 fixes (reports under
`.uscha/reviews/*-2.25.0-r2.md`). No BLOCKER or CRITICAL; two HIGH and a handful of residuals. This amendment fixes the package the
owner approved and lists the rest as deferred. AC-QF-27..35, smoke unit T219.

1. **`release-bump` cannot excuse code** (JD2R-01, IM2-02, CR2-01). It is not made human-only: `tools/release.py` runs in an
   agent's shell and calls it. It is bounded instead, in three layers.
   (a) *What it may name.* `--claims-path` takes a document (`.md .html .htm .tex .txt`), or a `.json` that the same call also
   lists as a `--version-path` (the two plugin manifests are both a version surface and a gated claims file); `--version-path`
   takes a `VERSION` file or a JSON file; `--facts-path` takes the derived `SYSTEM-FACTS.json` at the project root, not a nested
   one. The engine re-checks the same rule when it reads a record, so a record that names a shell script, a workflow or a source
   file contributes nothing. (b) The kit-version claim pattern (`\bv<semver>` on a line that says "kit") has a word boundary, so
   `xv1.0.0` is not a claim; it is the pattern `facts --check` / `--write` share, so the facts gate and the mask stay one rule.
   (c) *Binding.* The narrowest sound rule found: a record stores the commit it was taken at (`head`, shown by readiness) AND the
   git blob of each recorded path as the ritual left it (`blobs`), and a path is excused only while its current content is
   exactly those bytes, and only for the difference between the pass's stamp and those bytes. An edit after the record, however
   small, is code again; a record never excuses a path it does not name. Binding to the commit alone was rejected: the record is
   taken in step 2, BEFORE X exists, so its HEAD is X's parent and says nothing about what X will carry; the bytes are what
   the ritual wrote and what X will contain. Ancestry (`git merge-base`) per stamp was rejected too: one more launch per stamp for an
   ordering the bytes already give. Residual, named: a record written after an edit of its own path, in an allowed shape, still
   excuses that edit when it is a semver value in a manifest or a claim token in a document -- the rest is bounded by (a) and the
   shape-limited masks. (d) *Visible.* While a record excuses at least one path, `readiness` prints `--- release excuse: RB-n
   (release X, taken at <head>) ...` and `--json --verbose` lists it under `completion.excused`; `release-bump` also writes a
   `release_bump` event. (e) One record per release (a second call for the same version replaces the first and keeps its id; ids
   are derived from the highest existing suffix; the list keeps the last 16), and `tools/release.py` step 3 checks the return code
   of `git reset -- QA-LEDGER.json` and refuses when the ledger is still staged (the record would ship in X). AC-QF-27, 28, 29, 35.
2. **`uscha.config.json` counts as code for the floor** (JD2R-02). It carries the test command "green" depends on; swapping it after
   the passes kept all three. `_MG_ARTIFACTS` no longer lists it, and `defaults.acceptance_file` is excused only when it is Markdown
   (`_mg_artifact_set`). ADR-069's signal 1 reads the same predicate and moved with it. The ritual's own bump of
   `uscha-kit/uscha.config.json` is a recorded version surface (its top-level `version`), so the version-only rule already covers
   it; a recorded bump hides nothing else in the same file. AC-QF-30.
3. **An omitted `--reported` is not a real pass** (JD2R-03). `log-step --reported` defaults to "not stated"; the step is recorded
   with 0 but its report has nothing to agree with, so it does not count at completion (`findings_problem` says why). ADR-070
   decision 2.1 and item 4 of the first amendment already called the pass attested; REFERENCE, SPEC and the SKILL now say in
   so many words that the report check is SHAPE-ONLY: attested, not proven. AC-QF-31.
4. **The footprint is anchored** (JD2R-04, CR2-02, part of IM2-03). With the work tree known (`work=`), the ledger is compared by
   path, never by basename; its lock/tmp/recovery files by their exact names (`<ledger>.lock`, `<ledger>.<token>.tmp`,
   `<ledger>.recovery-<command>-<stamp>-<pid>.json`); and the `.uscha/` only when it is the one beside the ledger and only for
   `reviews/` and the profiler log (and its rotated generation).
   `.uscha/notes.txt` is code (the engine git-ignores its own `.uscha/`, so this bites only where that ignore is missing).
   Without a work tree to compare with the ledger is taken to be at the root. AC-QF-32 (and AC-QF-23, amended).
5. **The cap-only mode is no longer an environment variable** (JD2R-06, CR2-03). The seal's child is launched with a hidden
   `--cap-only` flag (`argparse.SUPPRESS`, not in `--help`); an exported `USCHA_READINESS_CAP_ONLY` changes nothing. AC-QF-33.
6. **The cap child's wait is configurable** (JD2R-07). `defaults.readiness_cap_timeout_s` of the config frozen in the ledger (a
   whole number of seconds from 1 to 3600; anything else is ignored) replaces the 120 s default. Failing closed is unchanged: a
   timeout is UNMEASURED, never SEALED, and the reason names the setting. AC-QF-34.

7. **A `test-run` carries the floor's stamp** (a consequence of item 2, found by probing it). With `uscha.config.json` counted as
   code, a fresh project whose config is still untracked when its first `test-run` begins read `tests older` until the config was
   committed: the run's stamp (`_tree_stamp`) records the content of source-relevant paths only. The run record now also carries
   `floor_tree` (the floor's own stamp, as a review does), and both the floor's green-tests rule and ADR-069's signal 1 read it,
   so a config that was untracked at the start of the run is not "moved". Records written before this carry none and behave as
   before. AC-QF-30.

Left for later (named, not fixed): JD2R-05 (an engine run under a bogus `GIT_DIR` mints commit-less stamps that read pass in that
same environment; a real-environment reader is safe and `check-terminado` reads UNMEASURED), IM2-01 (the healthy seal still starts
one child interpreter to read the cap; extracting the cap computation needs AC-PF-30's rule on readers and writers revisited),
IM2-03 (the `.uscha` and ledger-name heuristics when no work tree is known), IM2-04 (the mask names `plugins`, `VERSION` and the facts
file; moving the shape into the record is a pure refactor) and the rest of CR2-02 beyond what item 4 anchors.

The model is unchanged: its assumptions hold as written (a pass is real iff witnessed with a born report, a code commit
invalidates it, an exception needs a human); the amendment narrows what "code" and "excused" mean in the engine, none of which
the bounded state space distinguishes (rule 2: under-claim, then wire, then re-claim).

## Amendment (2026-12-02, round 3, owner-approved review-fix package) -- the third real passes over the round-2 fixes

The three tools ran a third time over the round-2 fixes (`.uscha/reviews/*-2.25.0-r3.md`): no BLOCKER or CRITICAL, one HIGH that gates,
and a handful of narrower findings. This amendment is the package that fixes them; AC-QF-36..48, smoke T220. The model is unchanged
(a pass is real iff witnessed with a born report, a code commit invalidates it, an exception needs a human): what changed is what
the engine can SEE of "a code commit".

1. **The floor and signal 1 read git's index flags and the excludes only the committer controls** (JD3R-01, HIGH; the class
   predates the diff and also reached ADR-069's signal 1). `git status` and `git diff <commit>` trust the index: a file marked
   `--skip-worktree` or `--assume-unchanged` is skipped without a look at its bytes, and a new file named in `.git/info/exclude` is
   not listed. Reproduced after a green test-run and three passes, each keeping pass/pass/pass: an `os.system` added to a
   skip-worktree `a.py`, a `test_command_python` swap in an assume-unchanged `uscha.config.json`, a new `new.py` in `info/exclude`.
   *Flags.* The tagged entries of `git ls-files -v` (`h` assume-unchanged, `S` skip-worktree, `s` both) are candidates for the
   floor and for signal 1 like any listed path, and the comparison hashes the file (`git hash-object --stdin-paths` reads the bytes; the
   index's stat cache is never consulted), so a flag alone is no change and only a different blob is. They enter the stamps a review
   and a test-run take (`floor_tree`), so a pass taken over a flagged edit holds until the next edit. Cost: ONE `git ls-files -v`
   launch per command (per-command memo shared by the floor and signal 1); folding it into `git status` was not possible (status
   does not print the flags) and parsing `.git/index` by hand was rejected (extension and version zoo). The ceilings of AC-QF-26 and
   AC-MG-10 did not move: `readiness` 5 -> 6 (ceiling 6), `pr-gate` 6 -> 7 (7), `check-terminado` 8 -> 9 (9; 4 -> 5 of 5 when it already
   fails), `drift` 9 -> 10 (16). The list is of the whole git work tree and each configured repo takes its prefix, so it is ONE launch per tree
   however many repos live in it. Two older ceilings were set at the value they measured and move by exactly that launch, named in
   CHANGELOG-2.25.0 and ACCEPTANCE: AC-PF-09/10/11 (phase clean 7 -> 8, readiness 10/14 -> 11/15, dashboard 12/15 -> 13/16) and AC-QF-16
   (readiness after the ritual 10 -> 11). A further saving was left on the table: one `rev-parse --show-toplevel HEAD` for the two
   reads every command makes would take a launch out of all of them (not done: it changes a primitive every reader shares). (The same change passes `work` to the one `_qf_own` call that lacked it, which removes a
   `rev-parse --show-toplevel` from `test-run` and `review-start`.)
   *Excludes.* The narrowest sound rule found: a SOURCE-like untracked file hidden ONLY by `.git/info/exclude` counts, "source-like"
   being the engine's own `_src_relevant` definition (source extensions, build and harness files, generated trees pruned). The repo's
   committed `.gitignore` files stay honoured (a repo that ignores `build/` says so in the open) and local junk named in
   `info/exclude` (`.env`, editor swap files, `.idea/`) does not invalidate a pass, which a rule that counted every hidden file would
   do to every developer with a personal exclude. The extra read is one `git ls-files -o --exclude-per-directory=.gitignore` launch (the untracked listing with ONLY the
   `.gitignore` files applied, minus what `git status` printed; git does not walk a directory a committed `.gitignore` prunes, so
   `node_modules` and `.venv` are never read, and `_src_relevant` prunes them again) and only when `.git/info/exclude` holds a pattern
   (git's template ships it with comments only); the file is located on disk, through the common git dir for a linked worktree.
   The same listing also surfaces source files the user-level excludes file hides, while `info/exclude` is active. Rejected: counting every file hidden by `--exclude-standard`'s other sources (noise that
   teaches people to ignore the floor), and an advisory line alone (a line is not a gate). Residual, named: a hidden NON-source
   file (a data file a program reads), a path hidden by the user-level excludes file while `info/exclude` holds no pattern, and an
   untracked `.gitignore` the committer writes (git honours it while it is untracked) are not seen. In a sparse checkout every
   out-of-cone file is skip-worktree and absent: the stamps record those as deleted on both sides, so it stays consistent.
2. **The release record's authority** (JD3R-02, MEDIUM, four reviewers). (a) *Visible in the verdict.* A path the record excuses is
   excused only while that is in the readiness VERDICT: each open excuse is an advisory (`release-excuse`), so a READY over one reads
   `READY · N advisories open` in the text, the default JSON and `--verbose` (the `--- release excuse` line stays). (b) *A re-record
   cannot re-bless.* `release-bump` for a version that already has a record is refused (exit 2, nothing written) when a path's bytes
   now differ from what that record holds AND the last review of any tool or the last test-run of any repo (their `floor_tree`)
   saw the path in other bytes than it holds now: that is the move a new record would excuse (the reviewers' reproduction: passes,
   record, edit `version` to another semver, record again). A re-record of the bytes the first one holds (the ritual run again, an
   idempotent call) and one taken after a `test-run` and new passes over the current bytes are accepted. Residual: a byte-changing
   re-run of the ritual under standing passes is refused as well; the reason names the way out. (c) *The exact path set.* The record stores the paths `tools/release.py` names, `completion.excused`
   lists exactly those that moved, and a path outside the version-surface / facts / claims shapes is refused as before.
   **Residual, stated plainly:** the engine cannot tell the ritual from an agent calling `release-bump`. A FIRST record (or one under
   a new version) named after an edit, in an allowed shape, still excuses that edit when it is a strict-semver version value in a
   manifest or a claim token in a document, in the bytes recorded; what stops it from being silent is (a), the shape-limited masks and
   the human who reads the verdict. Making the verb human-only was not done: the ritual runs in the agent's shell.
3. **Cheap narrowings** (JD3R-04..07, CR3-03, IM3-01). The ledger's tmp footprint is exactly `tempfile.mkstemp`'s shape (`_SEC_TMP_RX`: 8
   characters of `[a-z0-9_]`), not `[A-Za-z0-9_]+`. The release mask refuses a JSON file with a duplicate key (it re-dumps the parsed
   object, so the value parsing dropped could change unseen). The `.uscha/reviews/` carve-out is `*.md` one level deep, and the
   engine's own `sec-tmp-<pid>-<8>/report.json` is non-code even where `.uscha/.gitignore` does not exist yet. An unusable or
   clamped `defaults.readiness_cap_timeout_s` is named in `completion.notes`, on a readiness line and in the seal's UNMEASURED
   reason. The ledger's path is resolved once per caller instead of two `realpath` calls per candidate path (a constant 18 + 16
   calls whatever the number of untracked files).

Left for later (named, not fixed): JD3R-03 (the facts file's mask compares keys only, so a value can change), JD3R-08 (a claims path may
be `.html .htm .tex .txt`), IM3-04 (the rest: the floor stamp shares no read with `_tree_stamp`, and `release-bump` runs `hash-object`
without a timeout), IM3-06 (a cap wait of up to 3600 s), CR3-01 (a `log-step` without `--reported` is silent at call time), CR3-04
(the `.uscha` carve-out relies on the self-ignore beyond the shapes above) and CR3-05 (`uscha-kit_v2.3.0` is not a version claim).

## Amendment (2026-12-02, round 4, owner decision A) -- the floor stops depending on what git is configured to see

Round 4 of the real passes (`.uscha/reviews/*-2.25.0-r4.md`: JD4R-01..08, IM4-01..06, CR4-01..03) found three HIGH issues in one family
for the fourth time running: each round closed one way of hiding a file from `git status` and the next reviewer found another
(`.git/config`, `.git/info/exclude`, an untracked ignore file, a clean filter, a nested repository, the index flags). The owner decided
(option A) to fix the CLASS, not the instances: **the floor, the stamps (a review's and a test-run's `floor_tree`) and ADR-069's signal 1
no longer depend on what git is CONFIGURED to see.** AC-QF-49..58, smoke T221. The model is unchanged (a pass is real iff witnessed with a
born report, a code commit invalidates it, an exception needs a human); what changed is what the engine can OBSERVE of "a code commit",
which is the model's input and not one of its states or rules: no assumption of the TLA+ model moved, and `python tools/model-check.py
check` stays at 0 findings.

1. **One hardened entry point for every git read** (`_git_cmd` / `_git_env`, used by `_seal_git`, so the seal, the stamps and the floor
   share it and every launch carries it). It overrides agent-writable configuration on the command line and in the environment instead
   of trusting it. Each entry has a reproduction in T221 (AC-QF-54) and was checked against git's documented behaviour:
   - every `GIT_*` variable except `GIT_TRACE*` is dropped from the child's environment (`GIT_DIR`/`GIT_WORK_TREE` made the engine read
     a clean clone, reproduced; `GIT_INDEX_FILE`, `GIT_OBJECT_DIRECTORY`, `GIT_CONFIG_*`, `GIT_EXEC_PATH` and the rest redirect git the
     same way);
   - `GIT_NO_REPLACE_OBJECTS=1` -- a replace ref makes the stamped commit read as other bytes (`git replace <stamped> <commit holding the
     edit>`: the compare found nothing moved; reproduced);
   - `--work-tree=<the directory holding .git>`, found by walking up the file system and not by asking git -- `core.worktree` in the
     repo config points git at a clean copy and `-c core.worktree=` does NOT override it (shown: status stayed clean over an edit with the
     `-c` form, in both the empty and the real-path variants), the command-line option does;
   - `--ignore-submodules=none` on `status` and `diff` -- `submodule.<name>.ignore=all` (config or `.gitmodules`) hid a moved gitlink
     from both (reproduced);
   - `core.trustctime=true` and `core.checkStat=default` -- per git's documentation a config that stops git comparing ctime lets a
     same-size edit with the mtime put back pass as unchanged where the platform has a ctime. NOT reproducible on Windows, where it hides
     the edit whatever the flags (see the residual); T221 shows the flags on every launch on every platform (`GIT_TRACE2_EVENT`) and the
     behaviour on POSIX.
   Looked at and LEFT OUT because no reproduction showed it matters: `core.fsmonitor` (the hook did not run on the Windows box),
   `core.untrackedCache` (a restored directory mtime did not hide a new file), `core.ignoreStat` (an edit without `git add` still shows
   and `git add` set no assume-unchanged bit), and the ignore sources (`core.excludesFile`, the user-level file, `info/exclude`), which
   need no override because the engine's own listing (2) never reads them.
2. **The engine takes its own listing of untracked files; only a COMMITTED .gitignore may hide one.** Replaces the conditional
   `info/exclude` read (JD3R-01's fix, JD4R-01). ONE `git ls-files -c -o -v -z --directory` launch per work tree per READ command
   (`test-run` and `review-start` take it three times, round 5) lists the index
   flags AND the untracked entries together (`-o` without an exclude option applies no ignore source; `--directory` stops at an untracked
   directory, so a dependency tree is one entry that git never walks). The committed `.gitignore` files (the tracked ones, from the same
   listing) are read from HEAD with ONE `git cat-file --batch` and evaluated by the engine (`_ig_*`: git's documented rules, deeper file wins,
   last line wins, nothing below an ignored directory is re-included; compared with `git ls-files -o --exclude-standard` over 28 paths and
   14 rule shapes in AC-QF-57; case is matched exactly, which can only show MORE files;
   POSIX bracket classes are read since 2.26.0, CR5-02, AC-QF-61). `.git/info/exclude`, `core.excludesFile`, the
   user-level ignore file, an untracked `.gitignore` (self-hiding with `*`, JD4R-04) and a locally modified or staged-only `.gitignore` hide
   nothing. Untracked directories the committed rules do not prune are walked by the engine (never a pruned one: `node_modules`, `.venv`
   stay unread, capped at 200000 entries, over which the read answers "cannot list" and the floor fails closed). An untracked NESTED git
   repository is walked like any directory: its files are stamped one by one, never recorded as a directory that reads "deleted"
   (JD4R-04). The early return and `_src_relevant` are gone from this path. Consequence, named: a file only a developer's own
   global or `info/exclude` ignore hides (`.idea/`, `.DS_Store`), and a tool cache that hides itself with its own untracked `.gitignore`
   (`.pytest_cache`, `.mypy_cache`, `.ruff_cache`), now counts as code; commit a `.gitignore` for it or list it in
   `method_guard.ignore` (signal 1 only: the floor's definition is immune to that key, ADR-070 A6). The engine's own `.uscha/.gitignore`
   (its self-ignore) is now an engine-state name in the carve-out beside the profiler log.
3. **One definition of code** (JD4R-02). Hidden and visible paths take the same `_mg_is_code`: `bin/`, `vendor/`, `build/`, `testdata/`,
   `pytest.ini`, `setup.cfg`, `tox.ini`, `data.json` and `*.pth` count hidden or not.
4. **Hashes ignore clean filters on both sides** (JD4R-03). The stamp is taken with `git hash-object -w --no-filters`; the comparison
   is computed in the engine (no launch): the blob id of the bytes ON DISK, the same ones. A path is unmoved iff its stamp holds that id.
   Under `core.autocrlf=true` the working file is hashed as it is on both sides, so committing exactly the tested tree is no change
   (T221 AC-QF-52), and a CRLF-only edit of code is a change, as AC-QF-20 always said (a line-ending-only normalisation was tried and
   rejected: under `autocrlf=false` it would excuse a committed CRLF rewrite). A stamp or a release record written by an older engine
   WITH a filter, and any hash this engine cannot reproduce, reads as moved (fails closed: re-run the test-run). In signal 1 the test-run's
   floor stamp (raw hashes) now wins over the tree stamp's filtered ones where both name a path. A clean filter that prints the committed
   bytes no longer hides an edit from the comparison.
5. **Sparse checkout** (IM4-01, CR4-02, JD4R-07). A skip-worktree path absent from disk is a sparse checkout's, not deleted code: it is not
   a candidate and not in a stamp. The stamp keeps `skip_absent`, a count and a digest of that list. A comparison that finds the same digest
   treats those paths as unchanged; a different one (the cone was NARROWED, or an agent marked a file skip-worktree and deleted it, which is
   the same observation) compares every absent path as deleted and so drops the passes. Disabling the sparse checkout
   is harmless (nothing is absent); a PARTIAL widening changes the digest and drops the passes (fails closed, round 5). A stamp with no digest
   (an older engine) in a sparse checkout therefore reads as moved. Signal 1 against the merge-base (no witnessed run) never sees a work
   tree and ignores the digest.
6. **The small findings.** JD4R-05: `release-bump` refuses a record whose version path holds another strict-semver version than
   `--version` when that path's version value was CHANGED since a pass (the stamps and the old bytes are asked, as `_rb_rebless` does): a
   record names the version the files were bumped TO, so a value changed after the passes cannot hide under a different version string;
   a path whose version value did not change (a lockfile pin that moved, an unbumped file) is not asked and the mask decides it. JD4R-06: `_qf_mask` catches `RecursionError` and treats the file as never
   exempt. CR4-01: `_qf_findings` accepts only `.uscha/reviews/<name>.md` one level deep, the one shape the carve-out knows. CR4-03:
   `_rb_rebless` resolves a stamp in ITS repo's work tree and skips another repo's (`_rb_stamps`). IM4-05/06: the listing is parsed with
   three compiled regexes (the read-scope memo, the listing memo and `_qf_code_moved`'s own remain).
7. **Residuals, stated plainly** (the class is not claimed closed beyond what T221 shows):
   - what a COMMITTED `.gitignore` hides (the repo says so in the open; a pruned directory is never read);
   - git's stat check itself: a TRACKED file edited with its size AND mtime put back is invisible to `git status` and `git diff` on a platform
     that does not compare ctime (Windows, reproduced here whatever the flags) -- the floor does not hash the tracked tree (O(repo));
   - an agent that replaces the git binary or `PATH`, or `core.hooksPath`/filter drivers that run code (the engine still launches git);
   - a clean/smudge filter for which files `git status` and `git diff` NAME (only the hashes are filter-free);
   - `core.ignorecase`: the matcher is case-exact, so on a case-insensitive repo it can show a file git hides (never the other way);
   - the release record: the engine cannot tell the ritual from an agent calling `release-bump` (round 3's residual). A version value changed
     after the passes and recorded under the version the file NOW holds is still excused (it is what the ritual does); what stops it from
     being silent is the readiness verdict and the shape-limited mask;
   - sparse stamps: narrowing, widening and restoring the cone are told apart only by the digest of absent paths;
   - the `.gitignore` matcher had no POSIX bracket class (`[[:alpha:]]`): a NEGATED rule that used one could hide a file git shows (round 5; fixed in 2.26.0, AC-QF-61).

**Launches** (whole process tree, `GIT_TRACE2_EVENT`; clean fixture, three passes; before = 5fdac22, after = this change): `readiness`
6 -> 7, `pr-gate` 7 -> 8, `check-terminado` 9 -> 10, `check-terminado` already failing 5 -> 6, `drift` (the Stop hook's read) 10 -> 11,
`dashboard` 7 -> 8; dirty tree `readiness` 10 -> 10 (the hash launch is gone), info/exclude active 7 -> 7 (the second `ls-files` is gone),
sparse 7 -> 8. The owner's budget was ONE more launch per read; none exceeds it. The one added launch is the `git cat-file --batch` for the
committed `.gitignore` files (none when the repo tracks none); the flags read and the untracked read are ONE `git ls-files`, and the content
hashes of the comparison are computed in the engine. Ceilings that moved by exactly that launch are named in ACCEPTANCE and
CHANGELOG-2.25.0: AC-QF-26 and AC-QF-40 (readiness 7, pr-gate 8, check-terminado 10, failing 6, drift 17), AC-PF-09/10/11, AC-QF-16.

Left for later (named, not fixed): the unmeasured Linux/macOS cells for `core.trustctime` (T221 asserts the flag on every platform and the
behaviour on POSIX only), JD3R-03, JD3R-08, IM3-04, IM3-06, CR3-01, CR3-05 (as in round 3), and a cheaper cone test than `lexists` per
skip-worktree path on a very large sparse checkout.

### Round 5 of the real passes (2026-12-02): no gated finding, limits documented, no code change

The three tools ran over the round-4 fixes (`.uscha/reviews/*-2.25.0-r5.md`: JD5R-01..07, CR5-01..03, IM5-01..06): no BLOCKER, CRITICAL or
HIGH. The claims above that they contradicted were corrected in place. Named limits, not fixed in 2.25.0:

- CR5-02 (fails open): the matcher does not know POSIX bracket classes. With a committed `.gitignore` of `*.py` plus `![[:alpha:]]*.py` an
  untracked `evil.py` that git lists is hidden from the floor and signal 1. Positive rules only show more; the regex prints a
  `FutureWarning` on Python 3.13 (JD5R-06).
- CR5-01, IM5-01 (fails closed): a partial widening of a sparse cone drops the passes.
- JD5R-01, JD5R-02: self-ignoring tool caches, and an untracked artifact a test run rewrites (`.coverage`), count as code and can keep
  signal 1 blocking or drop the passes. The cure is a committed `.gitignore`.
- IM5-02, JD5R-05: the cost is O(untracked files not hidden by a committed `.gitignore`): each is read and hashed on every read verb and
  stamped one entry per file (100,000 files: `readiness` 13 to 15 s against 11.5 s at 5fdac22, a `test-run` 43 s, a ledger of 8 MB).
  `_UNTRACKED_CAP` bounds the walk, not the stamp.
- IM5-03 (three listings in `test-run` and `review-start`), IM5-04 (`lexists` twice per skip-worktree path), IM5-05 (a pattern with many
  stars backtracks), CR5-03 and IM5-06 (a file is hashed whole in memory), JD5R-04 (the walk follows Windows junctions), JD5R-07 (the
  mask sorts JSON keys).

### Amendment of 2026-12-03 (2.25.3): one untracked `.gitignore` is read, and the other callers of the footprint predicate are anchored

- **JD5R-01 narrowed.** A tool cache that ignores itself was a named limit (counted as code, cure: a committed `.gitignore`). A real case
  showed the cost: `.mypy_cache/` holds its own untracked `.gitignore` of `*`, git ignores it, and the engine counted 220 cache files as
  changed code. The walk now prunes a directory when its NAME is a tool cache (`.mypy_cache`, `.pytest_cache`, `.ruff_cache`)
  AND its own `.gitignore` is a regular file holding nothing but comments and the single rule `*` AND every entry under it is exactly what that
  tool writes (round 2 of the reviews inverted a source-name test that was far narrower than `_mg_is_code`; `.hypothesis`, `.tox` and `.nox` left the list). A link, a junction or reparse point (also as the cache directory itself), a special file, an unknown name, an unreadable entry or a cache over the prune pool counts. Why not "ask git": git reads
  every untracked `.gitignore`, which is exactly the agent-writable hiding JD4R-04 closed; the name plus the exact content bounds the
  exception to what the tools write. The prune walks share a pool of their own, separate from the main walk's budget (round 3); a walk that ends in a plain refusal gives its charge back to the pool, an overrun leaves it spent, and mypy's `missing_stubs` is accepted at the cache top only (round 4; 2.26.0 adds mypy's `.worker_options.<8 hex>.data`, a plain file at the cache top only, read from `build.py` of mypy 2.1.0). The exact layouts, the residual and the cost are in `uscha-kit/REFERENCE.md`. A self-hiding `*` anywhere else (`pay/.gitignore`), another rule, or a cache with no `.gitignore`
  still counts. AC-MG-26. `.coverage` (an artifact a run rewrites) still counts.
- **B2 in the other callers (ADR-068).** `_is_ledger_footprint` skipped any path with a `.uscha` component or a footprint file name at any
  depth. It is replaced by `_footprint_in(path, dirs, ledger_path)`, anchored to the directories a ledger lives in (the repo root of the
  caller, the ledger's own folder), with the tmp and recovery shapes the engine writes (`_SEC_TMP_RX`, `_SEC_RECOVERY_RX`) and `.uscha`
  only as the exact state `_uscha_dir_is_ours` lists. The origin dirt check reads the repo's prefix from the launch it already made
  (`rev-parse HEAD --show-prefix`), so no caller gains a git launch; a bare untracked `.uscha/` entry there counts as footprint only while every
  file in it is engine state (read from disk). Not changed: the stamp's own skip (`_sec_skip_factory`) keeps its
  additional tracked-file test. AC-SEC-32.

### Amendment of 2026-12-04 (2.26.0, owner decision, option a): a step stamped red from a failed run no longer blocks the seal for ever

Decision 2.3 made `--tests-passed` the witnessed run's verdict, stamped on each step at LOG time. The 2.25.3 release showed the cost: a
review step logged right after a FAILED run keeps `tests_passed: false` after a later green run, and `check-terminado` refused with "the
tests are red in the snapshot" (a green snapshot, so the message blamed the wrong thing) until another step was logged. The owner chose to
fix the reader, not the stamp (IM15-02, option a):

1. **Supersession (round 1 of 2026-12-04 replaced the first binding).** A step the engine STAMPED red from a test-run `TR-n` of the same repo
   that is NOT `PASSED` is superseded when the repo's latest test-run is `PASSED`, is LATER than `TR-n`, and measured the code the work tree holds
   NOW: `_qf_moved` of the latest run's stamp (its `floor_tree`, else its `tree`) is empty. That is the floor's own content comparison (content, not
   commit, so AC-QF-13/14 hold), not a new stamp and not the step's `reviewed`/`logged` tree. The red run's own code does NOT matter: the first
   binding also asked the red run to have measured the current code, which left the real 2.25.3 case red (the red run TR-35 was on 889b3ea, a test
   fix followed, the review steps were logged over the stale red run, and the green run TR-36 was on the fixed tree), the very trap the owner's
   option (a) meant to remove. Fails closed (the step stays red) for: a step with no `test-run` source, a source run that is gone, was green or
   is itself the latest, a latest run that is not green (red, green, red), a latest run without a stamp, an unreadable work tree, code that moved since
   the green run (red, green, then an edit), and an explicit `--tests-passed false` (point 3). The lookup is lazy (only for a step that is red from
   a failed run), and one git memo per command (the seal, readiness, the phase and `converged` each make one) serves every step, so a green project pays nothing and a red one pays one comparison.
2. **The gate names its source.** One predicate (`_red_step_superseded`, through `_tests_red_why`) feeds every reader. "the tests are red in the
   snapshot of R (N failures)" is the snapshot's own; "the last agent step of R (iteration I, tool T, RV-n) was recorded red from test-run TR-n; a
   later green test-run on the current code clears it, or log a step after one" is a stamped step's; a red claim says "own --tests-passed false"
   (over green test-run TR-n, or over test-run TR-n with its status).
3. **`log-step` says it at once** (stderr, one line, neutral wording) when it STAMPS `tests_passed=False` from a run that is not green: "stamped red
   from test-run TR-n (FAILED)", naming what clears it. An explicit `--tests-passed false` is stored on the step as `tests_claimed_red: true`; it
   is never superseded and prints no stamp line. A step also records `tests_commit`, the commit the source run began on, next to `tests_source`
   (informational: NOT the supersession's binding). `tests_claimed` keeps its name and meaning (a claim of green that a run which is not green
   overruled); only the code that sets it was made readable (IM15-03). A step logged before 2.26.0 carries neither `tests_claimed_red` nor `tests_commit`, so it cannot say stamp
   from claim: it is NEVER superseded (fails closed; a legacy red step stays red until a step is logged after a green run), and a red step over a
   green run is still read as a claim by the run's status.
4. **One truth for the readers (round 1).** The seal, the readiness cap (`tests red`), the derived phase, the convergence veto (`tests_ok` over
   the cycle's steps, `converged` and `readiness`' convergence dimension) and `pr-ready` all read the one predicate, so none says "not converged"
   over a step the seal no longer counts. `_converged` supersedes ANY red step of the cycle, while the seal, the readiness
   cap and the phase test the LAST agent step: the scopes differ and the divergence is harmless, because the seal still needs the latest run green. **Readiness changes** with it: a project whose only red is a superseded step is no longer capped by `tests
   red` and its convergence dimension reads green. Two readers keep reading the raw step flag, on purpose: the integration dimension (the
   feature-level `integration` node has no work tree or scope of its own, so "the same code" cannot be measured there; its steps carry no `test-run`
   source, so the predicate would fail closed on them anyway; it moves the score, never the seal) and the slice review's own `_converged` call on a slice's separate ledger (same reason).
5. **Model (repo rule 12).** The model is UNCHANGED and `model: required` stands. `QualityFloor.tla` has no steps: its tests verdict is
   `EngineGreen` (the latest run green on the final code, `recGreen /\ recVer = code`), which every completion must hold, and `NeverCompleteRed`
   is measured on that. With the binding of point 1 a superseded step can be sealed only when the model's own `EngineGreen` holds: the
   supersession itself requires the latest run PASSED on the code the tree holds, and `_qf_completion` requires the same of the final code. It never
   lets through a completion `EngineGreen` refuses, so there is no tooth to add: a config that dropped the condition could not break
   `NeverCompleteRed`, it would be vacuous. The link to the engine is the replays, measured against the real engine: AC-QF-59 seals the faithful
   2.25.3 case (a failed run, the fix, the steps, a green run) and refuses once the tree moves again; AC-QF-60 refuses over a latest red run, a
   tree that moved after the green run, a claim (over a green run and over a failed one), a failing snapshot and every missing piece of evidence.
   `(origin: agent, confirmed: 2026-12-04)` -- the reasoning that the model does not reach this rule was written by the agent; the owner
   confirmed it on 2026-12-04: the model stays unchanged.

AC-QF-59 (the 2.25.3 scenario seals), AC-QF-60 (what it does not supersede, and the wording), smoke T225.

### Amendment of 2026-12-04 (2.26.0): the committed `.gitignore` matcher reads POSIX bracket classes (CR5-02) and the older pins

- **CR5-02 fixed.** `[[:alpha:]]`, `[![:digit:]]`, `[[:upper:][:digit:]]`, `[a-c[:digit:]]` and the other named classes (`alnum`, `blank`, `cntrl`,
  `graph`, `lower`, `print`, `punct`, `space`, `xdigit`) are read as wildmatch reads them (ASCII, as wildmatch). Before, the class body stopped at the first `]`, so
  `![[:alpha:]]*.py` over `*.py` left `a1.py` and `B2.py` hidden although git lists them (fails open), and Python 3.13 printed a `FutureWarning`
  (JD5R-06) at every compile. The characters Python reads as set operations (`[`, `&`, `~`, `|`) are escaped in a class, a class name wildmatch does
  not know matches nothing (as there). Measured against `git ls-files -o --exclude-standard` over 12 rule shapes and 31 paths (AC-QF-61), with
  `core.ignorecase=false` on the oracle.
- **Round 1 (2026-12-04, JDA11-01/02/03, CR19-01/03; one rewrite of the bracket reader, `_ig_bracket`).** The first fix still let a translated class
  match `/`: wildmatch never lets a bracket match it, so `x/a[[:punct:]]b`, `src/a[!x]b`, `src/a[^x]b` and `src/a[--0]b` made the engine treat `x/a/b`
  as ignored while git lists it (fails open). Every class now carries `(?!/)`. A backslash inside a bracket makes the next character literal (also as the
  end of a range), a range whose low end is above its high end is just its low end (`[b-a]` is `b`: the rule is NOT dropped, because a dropped
  negation fails open), and a `[` without its closing `]` (`a[abc`, `a[]b`) matches nothing, as wildmatch aborts. Each shape was probed against git
  first and is pinned in AC-QF-61 as a differential. What this does NOT claim: git's own reading of every shape (the pin is nineteen shapes and the
  older twelve, plus nine non-ASCII shapes in round 2; not a proof), and `core.ignorecase=true` (below). Three exotic shapes differ from git in the SAFE direction (the engine lists more): `[[:punct:]--b-x]`, `*[[:punct:].-[:foo:]` and `[:-[:punct:]` (CR20-02), named and not fixed.
- **Round 2 (2026-12-04, JDA12-01 / CR20-01, fails open): the matcher reads BYTES, as wildmatch does.** It matched decoded characters, so `?`, `[^x]`,
  `[!x]` and `*` consumed one CHARACTER where git consumes one BYTE: `a?b`, `a[^x]b` and `a[!x]b` hid `aéb` (two bytes between `a` and `b`) and `?.txt` hid
  `é.txt`, while git lists them; `a[é]b` and `a[à-ÿ]b` diverged the other way. Both the rule text (the committed blob, read as bytes) and every name are now
  put in one alphabet, the UTF-8 bytes decoded as latin-1 (`_ig_b`), so one character is one byte and `[^/]` and `(?!/)` stay exact. Pinned in AC-QF-61
  with nine non-ASCII shapes against git first (RED before, GREEN after). A name that is not valid UTF-8 round-trips through `surrogateescape` only when it comes from `os.scandir`; a name from `git ls-files` is decoded with `errors="replace"` (Known limits).
- **A residual the fix found, not fixed.** The matcher is case-exact; against git with `core.ignorecase=true` (the default on Windows) a NEGATED
  bracket class (`[!a]x`, `[^[:lower:]]q.ini`) hides a name git shows (`Ax`). The claim "case-exact can only show more" held for every shape but
  this one.
- The pins of the older rounds that were missing are in T223 and T227 (AC-MG-26, AC-MG-30): the `--show-prefix` branch of the origin dirt check, the bare
  `.uscha/` rule with a link, a custom ledger's own basename in `_footprint_in`; the `.uscha/` walk of `_uscha_tree_is_ours` is bounded by the untracked
  cap (IM9-05: past it the directory counts as content).
