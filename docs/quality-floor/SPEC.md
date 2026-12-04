# Quality floor -- SPEC (ADR-070)

Narrative spec and acceptance criteria for ADR-070. The criteria are in `ACCEPTANCE.md` since 2.25.0 (repo rule 8)
and measured by T212; the model lives in
`models/`.

## The floor

At completion -- `readiness` READY, a `check-terminado` seal, `pr-gate` pr-ready -- each of the three tools
`code-review`, `judgment-day` and `improve` has at least one **real** pass over the branch's **final** code:

- witnessed: `review-start` ... `log-step --review RV-n`;
- carrying `--findings <file>`, a report born inside that window (the ADR-055 / ADR-066 born-of-the-run rule), its
  hash stored. As implemented: the file lives under `.uscha/reviews/` next to the ledger; `review-start` records what
  that directory held (hash, file id, mtime) and `log-step` accepts a report that was absent then, or whose bytes, file
  id or mtime changed, that is not empty and is not byte-identical to another pass's -- never a comparison with a clock;
- after the last code commit: a code commit after a tool's pass invalidates that pass.

A **code commit** is the floor's own engine definition, which no config can widen: a commit that changes any tracked
file except Markdown, the method's artifacts and `docs/adr/`. `method_guard.ignore` serves only ADR-069's turn block. Since
round 3 the floor reads what `git status` hides: a tracked file marked `--skip-worktree` or `--assume-unchanged` is compared by
content (a flag alone is no change), and a source-like new file hidden only by `.git/info/exclude` counts (the committed
`.gitignore` is honoured; the user-level excludes file and hidden non-source files are the stated residual).

During the work (each loop, each slice) nothing changes: `review_tiers` decide what runs per pass, and a risk profile
that relieves each loop (profile A, `code-review` only) keeps that relief while working. The floor is the engine's:
a project may add tools, and an added tool joins the floor; it never removes one of the three, whatever its profile.

**Exceptions** are per tool, never one switch for the whole floor. One counts only when a human confirmed it from
their own terminal (the ADR-069 `method-exit --confirm` mechanism, the agent's shell blocked); a human-requested
exception is in force at once, with no separate `--confirm`. It does not expire on its own, but a later code commit
invalidates it exactly like a pass. It shows in `readiness`.

**Green** means the last witnessed `test-run` is green and ran on the final code; it applies to READY, the seal and
pr-ready alike. (2.26.0) A step stamped red from a failed run stops blocking the seal (and readiness, the phase and
pr-ready) once a later green run measured the code the tree holds now; the gate names whether the red is the snapshot's or a step's (ADR-070, amendment of 2026-12-04).

Without the floor, `readiness` is capped with a named reason, for example
`completion gate: judgment-day never ran on the final tree` (the exact wording is the implementation's), and nothing
seals.

## Configuration written by `init`

```json
"defaults": { "qa_tools_order": ["code-review", "judgment-day", "improve"] },
"method_guard": { "ignore": ["docs/**"] }
```

The `ignore` is visible through the 2.23 `config_notice`. The engine rule for ADR-069 signal 1 does not change.

## Acceptance criteria

- [ ] AC-QF-01 - no READY, no seal and no pr-ready without a real pass of each of code-review, judgment-day and
  improve (and of any tool the project added) over the final code; a later code commit -- by the floor's own
  definition, which `method_guard.ignore` does not change -- invalidates a pass; a profile-A project is held to the
  same floor at completion.
- [ ] AC-QF-02 - neither the config nor a flag lowers the floor; an exception counts only when a human confirmed it
  from their own terminal (the agent's shell is blocked) or was requested by a human (in force at once); it covers
  one tool, never the whole floor; a later code commit invalidates it like a pass; it shows in `readiness`.
- [ ] AC-QF-03 - a pass without `--findings`, or with a report not born in the review window, does not count.
- [ ] AC-QF-04 - `readiness` shows each tool as MEASURED (an installed, hashed skill) or ASSUMED (a harness
  command such as `/code-review`).
- [ ] AC-QF-05 - `--tests-passed` refuses any value other than true/false; the tests verdict comes from the last
  witnessed `test-run`.
- [ ] AC-QF-06 - `tools_per_cycle` comes from the config frozen in the ledger; the `--tools-per-cycle` flag does not
  change it.
- [ ] AC-QF-07 - `check-terminado` does not seal with failing tests in the snapshot, with an active readiness cap, or
  without the floor: SEALED means intact, fresh and green; READY and pr-ready likewise need the last witnessed
  `test-run` green on the final code.
- [ ] AC-QF-08 - at completion, a declared corpus never run (`corpus-run`) and unconfirmed `origin: agent` items
  block.
- [ ] AC-QF-09 - the verdict reads `READY · N advisories open`, never a bare READY over open advisories; operability
  and the other advisory checks are recomputed on each `readiness`, not read from a stored note.
- [ ] AC-QF-10 - deferred findings are counted distinct, not summed per pass.
- [ ] AC-QF-11 - `init` writes `method_guard.ignore: ["docs/**"]` and the explicit
  `qa_tools_order: ["code-review", "judgment-day", "improve"]`; the discovery skill (per ADR) and devloop (at start)
  ask the model question when the project declares `model_check.from_adr`.
- [ ] AC-QF-12 - the model is green at its `ci` tier and its vacuity config breaks; INV-QUALITY-01 is in
  `CONSTITUTION.md`; the devloop SKILL says exactly what the engine does (the order is the config's, `init` proposes
  it -- no engine default is promised).

- [ ] AC-QF-18 - the floor and the green-tests rule fail closed when git cannot be read and a stamp carrying a commit exists
  (GIT_DIR pointing nowhere, a moved `.git`); a project that never had git keeps the note-only pass; `readiness --ledger <abs>`
  from a non-git directory resolves the repo from the ledger's directory.
- [ ] AC-QF-19 - the release exemption covers exactly the paths a recorded release names (`release-bump`) and only version-shaped
  values: a `VERSION` payload, a lockfile dependency pin, a toolkit URL, a nested-directory `SYSTEM-FACTS.json`, a release with
  no record and a non-semver version each drop the passes; the real release script records its paths.
- [ ] AC-QF-20 - CRLF is normalised on both sides of a masked comparison and nowhere else.
- [ ] AC-QF-21 - a real pass is ATTESTED, with a minimal structure: a counts line equal to `--reported` / `--gated-reported`,
  finding ids when N > 0, a minimum size and bytes never seen in `.uscha/reviews/` before the review began. The check is
  shape-only (it never proves the review happened), and a step that omits `--reported` does not count.
- [ ] AC-QF-22 - the seal's readiness cap check has a timeout, every failure is a named reason that makes the seal UNMEASURED,
  and a seal that already fails spawns no child.
- [ ] AC-QF-23 - the floor's code definition has narrow carve-outs (the `.uscha/` beside the ledger, the one ledger, `docs/adr/*.md`);
  signal 1 reads the same function.
- [ ] AC-QF-24 - the default `readiness --json` carries `verdict` whenever it differs from `status` (`READY . N advisories open`); `--verbose` always.
- [ ] AC-QF-25 - a failed removal of the secret-scan temp directory is named on stderr; robust removal chmods the parent and never
  a symlink; the suite root is made by `mkdtemp` under an owner-checked private base.
- [ ] AC-QF-26 - git launches (whole process tree) of `readiness`, `pr-gate` and `check-terminado` stay at or under their ceilings.
- [ ] AC-QF-27 - `release-bump` accepts documents as claims paths (JSON only when also a version path), `VERSION` / JSON files as version
  paths and the root `SYSTEM-FACTS.json` as the facts path; the kit-version claim pattern has a word boundary.
- [ ] AC-QF-28 - a record carries the commit it was taken at and the blob of each path as the ritual left it; a path is excused only
  while its content is still those bytes; one record per release, the last 16 kept.
- [ ] AC-QF-29 - readiness lists a record (`--- release excuse`, `completion.excused`) while it excuses a path; `release-bump` writes an event.
- [ ] AC-QF-30 - `uscha.config.json` is code for the floor and signal 1; `acceptance_file` is excused only when Markdown; a
  `test-run` carries the floor's stamp, so a config untracked when it began does not read as moved.
- [ ] AC-QF-31 - a step that omits `--reported` is not a real pass; the report check is shape-only (attested, not proven).
- [ ] AC-QF-32 - the footprint carve-outs are anchored: the one ledger, exact lock/tmp/recovery names (the tmp is `mkstemp`'s 8
  characters of `[a-z0-9_]`), the `.uscha/` beside the ledger limited to `reviews/<name>.md`, the profiler log and the scan's own
  `sec-tmp-<pid>-<8>/report.json`.
- [ ] AC-QF-33 - the cap-only readiness is a hidden internal flag, never an environment variable.
- [ ] AC-QF-34 - the cap child's timeout is `defaults.readiness_cap_timeout_s` (1..3600, default 120); a timeout fails closed and names it.
- [ ] AC-QF-35 - release step 3 refuses on a failed `git reset` or a staged ledger.

### Round 3 (the third real passes; ADR-070 amendment of 2026-12-02)

- [ ] AC-QF-36 - the floor and signal 1 see an edit or deletion of a `--skip-worktree` file (`git status` and `git diff` skip it).
- [ ] AC-QF-37 - the same for `--assume-unchanged` (a swapped test command in the config; content is hashed, never the stat cache).
- [ ] AC-QF-38 - (amended by round 4) a source-like new file hidden only by `.git/info/exclude` is code; the committed `.gitignore` still hides;
  a hidden source file that existed when the passes began does not move them; linked worktrees resolve the common dir.
- [ ] AC-QF-39 - a flag alone is no change; a pass taken over a flagged edit holds until the next edit.
- [ ] AC-QF-40 - git launches stay at their ceilings with one `git ls-files` per command (the flags and, since round 4, the untracked files).
- [ ] AC-QF-41 - an open release excuse counts in the readiness verdict (`READY . N advisories open`); the exact recorded paths are named.
- [ ] AC-QF-42 - a same-version re-record that moves a path's bytes since the last passes saw it is refused; re-recording the recorded bytes, or after a test-run and new passes, is accepted.
- [ ] AC-QF-43 - the ledger's tmp footprint is exactly `mkstemp`'s shape.
- [ ] AC-QF-44 - the release mask refuses a JSON file with a duplicate key.
- [ ] AC-QF-45 - the `.uscha` carve-out is `reviews/*.md` at depth 1, the profiler log and the scan's `sec-tmp` report.
- [ ] AC-QF-46 - an unusable or clamped `readiness_cap_timeout_s` is named (notes, readiness line, the seal's reason).
- [ ] AC-QF-47 - the ledger path is resolved once per caller (`realpath` calls constant in the number of candidate paths).
- [ ] AC-QF-48 - the docs state round 3, the release record's residual and the deferred list.

### Round 4 (the fourth real passes; ADR-070 amendment of 2026-12-02, owner decision A)

The class "git has agent-writable ways not to look" is closed at its root, not instance by instance: the floor, the stamps and signal 1
read git through ONE hardened entry point (the environment's `GIT_*` dropped, `GIT_NO_REPLACE_OBJECTS`, `--work-tree` from the file system
because `core.worktree` redirects git, `--ignore-submodules=none`, `core.trustctime=true`, `core.checkStat=default`), list the untracked
files themselves (only a COMMITTED `.gitignore`, read from HEAD, hides one; nested repositories are walked), hash with `--no-filters`,
and keep sparse checkouts out of the stamps. Residuals, named in the ADR: what a committed `.gitignore` hides, git's own stat check where
there is no ctime (Windows), a replaced git binary or PATH, filters for which files git NAMES, `core.ignorecase`, the release record.

- [ ] AC-QF-49 - config-, user-level-, untracked- and locally-modified-`.gitignore`-hidden files drop the passes; the committed one hides.
- [ ] AC-QF-50 - an untracked nested git repository is walked and its files stamped one by one.
- [ ] AC-QF-51 - one code predicate, hidden or visible (`vendor/`, `build/`, `bin/`, `pytest.ini`, `setup.cfg`, `tox.ini`).
- [ ] AC-QF-52 - hashes ignore clean filters; autocrlf commit of the tested tree is no change; unreproducible stamps fail closed.
- [ ] AC-QF-53 - out-of-cone sparse paths are neither deleted code nor stamped; narrowing after a pass drops it.
- [ ] AC-QF-54 - env redirects, `core.worktree`, replace refs and submodule ignore do not hide a change; the overrides are on every launch.
- [ ] AC-QF-55 - RecursionError in the mask, one report shape, a record names the version a moved path holds, stamps resolved per repo.
- [ ] AC-QF-56 - git launches within the owner's budget (one more per read), one `ls-files` and at most one `cat-file`.
- [ ] AC-QF-57 - the engine's `.gitignore` matcher agrees with git over 28 paths and 14 rule shapes.
- [ ] AC-QF-58 - the docs state round 4, its residuals and the moved ceilings.

## How we measure success

- A replay of the field project (readiness 100/100 READY and a SEALED `check-terminado` with no judgment-day and no
  improve, ad hoc reviewers logged as `code-review`) reads NOT READY with the named reason and does not seal.
- A replay of the second observation (`check-terminado` SEALED while `readiness` read 35 with tests red) does not
  seal.
- The model's properties hold at their bounds.

## Model (rule 12)

Properties checked, at small bounds (`models/README.md`):

- P1 -- never complete while any of the three tools lacks a witnessed pass after the last code commit.
- P2 -- an exception to the floor never counts without a human confirmation.
- P3 -- never SEALED with tests red; widened by the owner's decision on "green" to every completion (READY, seal,
  pr-ready).
- An exception granted before a code commit no longer counts after it.
- Vacuity config that MUST break: an agent confirming its own exception.
