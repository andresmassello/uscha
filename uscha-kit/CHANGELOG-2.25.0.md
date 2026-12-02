# uscha-kit 2.25.0 -- a quality floor at completion

## The quality floor (ADR-070)

A field project reached `readiness` 100/100 READY and a SEALED `check-terminado` without `judgment-day` or `improve` ever
running, with 29 passes logged as `code-review` that were ad hoc reviewers. The engine had no default QA order, the cycle
width was an agent flag, `log-step` took `--tests-passed 485` as false in silence, and the seal read integrity, never
quality. Since 2.25.0 the **completion floor** belongs to the engine. Per loop nothing changes (`review_tiers`,
`qa_tools_order` and the profile decide what runs per pass); at completion -- `readiness` READY, a `check-terminado` seal,
`pr-gate` pr-ready -- the floor applies, and no config key or flag lowers it.

### What changed

- **Three real passes over the final code.** `code-review`, `judgment-day` and `improve` (and any tool a project adds to
  `qa_tools_order`) each need a pass that is witnessed (`review-start` ... `log-step --review`) AND carries `--findings
  <file>`: a report under `.uscha/reviews/` that was absent, or changed, when `review-start` ran (the ADR-066 rule, no
  clock), stored with its hash. A code commit after a pass invalidates it, by the floor's own definition (any tracked or
  new file except Markdown, `docs/adr/`, a Markdown acceptance file, the ledger and the test reports; `uscha.config.json` is
  code since the second real passes), which `method_guard.ignore` does not change. A profile-A project passes the same floor at completion.
- **Green means green on the final code.** The last witnessed `test-run` must be PASSED and must have run on that code,
  for READY, the seal and pr-ready alike. `--tests-passed` takes `true` or `false` only and, with a witnessed run, records
  the run's verdict; `tools_per_cycle` is the config frozen in the ledger (the `--tools-per-cycle` flag is parsed and
  ignored).
- **`check-terminado`: SEALED means intact, fresh and green.** It refuses failing tests in the snapshot, an active
  readiness cap and a missing floor, each with a named reason. `top --json` publishes the same seal.
- **`readiness`.** (`--json --verbose` adds `completion`, `verdict`, `advisories` and `cap_key`; the default JSON keeps
  the shape the entry golden pins.) Capped at 49 with `completion gate: <what is missing>`; one `--- completion floor` line per repo shows
  each tool `pass`, `missing`, `unreal`, `invalidated` or `exception` and `MEASURED` or `ASSUMED`; a declared corpus never
  run and unconfirmed `origin: agent` items block completion; the verdict reads `READY · N advisories open`; the
  operability line is measured on each run; deferred findings are counted distinct (`log-step --deferred-ids`).
- **`floor-exception`**, the ADR-069 mechanism for ONE tool: an agent request counts for nothing until a human runs
  `--confirm ID --by NAME` in their own terminal, a human's own request is in force at once, both are refused in an agent's
  shell, and a later code commit invalidates it like a pass. The PreToolUse guard refuses the verb's human acts too (below, AC-MG-23).
- **`init`** writes `defaults.qa_tools_order` (the three tools) and `method_guard.ignore: ["docs/**"]`; the discovery skill
  (per ADR) and the devloop skill (at start) ask the model question; the devloop SKILL stops promising an engine default
  order.
- **Model.** `docs/quality-floor/models/` (written before the code, repo rule 12): eight teeth and the agent-confirms
  config are replayed by AC-QF-01, 02, 03, 05, 07 and 08 of the smoke unit T212 against the real engine.

### The floor survives the release ritual (ADR-070 amendment, 2026-12-01)

`tools/release.py` commits the working tree and the version bump as X after the review passes; read literally the floor
counted that commit as code and no pass could outlive it. A pass was already compared by content, not by commit; now a
path that differs from the stamp is not moved when it differs only by what the ritual writes -- the `"version"` value of a
JSON file or a one-line `VERSION`, the engine's derived `SYSTEM-FACTS.json` (same keys, with its `_derivation`), or the claim
tokens `facts --write` rewrites. Any other edit still drops the pass (AC-QF-13..17, smoke T215; AC-QF-17 runs the real release script over its fixture). No config list names the
files. Cost: the stamp is written with `git hash-object -w`; a comparison runs only for paths that already differ and could
be exempt by shape, with one `git cat-file --batch` per command; a clean tree, an unchanged tree and a plain code edit launch
nothing more (readiness: 5 git launches clean, 10 after the ritual). The masks apply only to the paths a recorded release names,
and only to version-shaped values (amendment of 2026-12-02, next section).

### Fixed: the smoke suite no longer leaves its temp directories behind (AC-TM-01..03)

A field report: a Windows logon got slower every day because `%TEMP%` held about 49,000 top-level directories
(`uscha-ff-*`, `uscha-mg-c-*`, `uscha-fr-*`, `uscha-tlc-*`, `pf4-*`, bash `tmp.XXXXXXXXXX`...). Every block made its own
temp directories with `tempfile` / `mktemp` and nothing swept them: a full run left about 530 top-level directories.

- **One per-run root.** `smoke-engine.sh` creates `<system temp>/uscha-suite/<run-id>/` (`tests/_suite_tmp.py`) and exports it as
  `USCHA_SUITE_TMP` and as `TMPDIR` / `TEMP` / `TMP`, so every `tempfile` call and every `mktemp` in every block, parallel
  unit, helper and child process lands inside it. The root is removed on EXIT, INT and TERM (the traps survive
  `pj_finish`), after the barrier, with read-only files made writable and locked ones retried. The start sweep lists ONE
  directory (`uscha-suite`) and removes only run roots older than 24 hours; nothing else in `%TEMP%` is touched.
- **Engine.** model-check (`uscha-tlc-*`), security-scan (the report folder), the coverage map (`uscha-gc-*`) and the clean-room
  (`uscha-cleanroom-*`) removed their directories with `ignore_errors=True`, which on Windows leaves them behind in silence when a
  JVM or a scanner still holds a file; they use `_rmtree_robust` now (read-only chmod, bounded retry), and model-check
  makes its directory inside the `try`. The other engine temp files (`tempfile.mkstemp` beside the ledger, `TemporaryDirectory` in
  `doctor`) already cleaned up in `finally` / a context manager. No other engine code leaves temp directories in normal use.
- **Measured** on this machine, one full run: top-level entries of the real `%TEMP%` 9,541 before, 9,561 after; the
  +20 are the empty `uscha-suite` base directory (reused by every later run) and 19 files and directories of other
  processes (Java, Procmon); **0 new suite-made `uscha-*`, `pf4-*` or `tmp.*` directories** (before this change: about 530 per run).
  AC-TM-01 measures it at the end of every run; AC-TM-02 / 03 cover the helper and the engine.
- The 24 hour sweep is the only thing that touches an older run; the directories already in `%TEMP%` from earlier
  runs are for the owner to remove.

### The first real passes over 2.25.0 and what they changed (ADR-070 amendment, 2026-12-02)

`code-review`, `judgment-day` (two blind judges) and `improve` ran for real over this very release and found what the
owner approved fixing before it ships (AC-QF-18..26, AC-MG-24, smoke T218):

- **Fails closed without git.** A pass stamped in a git work tree reads `invalidated` (and the tests `older`) when git cannot
  be read now (`GIT_DIR` nowhere, `.git` moved, dubious ownership); a project that never had git keeps its note-only pass.
  `readiness --ledger <abs>` resolves the repo from the ledger's directory, as `pr-gate` does.
- **The ritual exemption is recorded, not guessed.** New subcommand `release-bump` (76 subcommands): `tools/release.py` tells
  the engine, in step 2, which paths it wrote; only those paths are compared masked, and only a strict-semver value (the
  top-level `version`, a marketplace manifest's `plugins[].version`, a `VERSION` of `<semver>` or `<word> <semver>`), the
  derived facts file's shape and, in a recorded claims file, the claim tokens. A `VERSION` payload, a lockfile pin, a toolkit
  URL and a nested `SYSTEM-FACTS.json` no longer keep a seal. CRLF is normalised on both sides.
- **A real pass has a structure** -- and is ATTESTED, not proven: at least 200 bytes, a counts line equal to
  `--reported` / `--gated-reported`, finding ids when N > 0, bytes never seen in `.uscha/reviews/` before the review began.
  The three one-line files that used to read `100/100 READY` now read `unreal`. The devloop SKILL documents the format and its
  `log-step` example no longer hides its continuation behind a comment.
- **The seal's cap check is bounded:** one child with a 120 s timeout, asked only when nothing else already fails the seal,
  skipping the floor the seal computed itself; a crash, timeout or unparseable answer makes the seal UNMEASURED, never SEALED.
- **Narrow carve-outs** in the code definition (root `.uscha/`, the exact ledger names, `docs/adr/*.md`), shared with ADR-069's
  signal 1. `verdict` is in the default `readiness --json` when it differs from `status` (a READY over an open advisory); the entry golden is untouched. The PreToolUse guard reads the verb through a bare flag and refuses
  a built verb. A removal that fails to delete the security scan's temp directory is named on stderr; robust removal chmods the
  parent and never a symlink; the suite root is made by `mkdtemp` under an owner-checked private base.
- Stated limits: `floor-exception` is human-only only where the `CLAUDECODE` marker and the Claude hook exist (not Codex, pi);
  a record can be extended with a path, so it excuses at most a semver value or a claim token there.
- Git launches (whole process tree, `GIT_TRACE2_EVENT`), three real passes, before -> after: `readiness` 5 -> 5, `pr-gate` 6 -> 6,
  `check-terminado` 9 -> 8 (4 for one that already fails, was 9). Ceilings of AC-QF-26: 6, 7, 9, 5; none moved up.
- Left for later: JD-13 (loose objects of `hash-object -w`, `review-start` re-hashing the reports directory), JD-14 (`init` writes
  `method_guard.ignore: ["docs/**"]` unconditionally), IM-04 (`findings_before` growth), IM-05 (git launches per floor read),
  IM-07 (the weaker-stamp fallback), IM-08 (hand-edited ledger fields), IM-09 (Markdown skills as code), IM-10 (three copies of
  the moved-paths routine), IM-11 (`onerror` deprecation), IM-12 (collectable blobs), CR-03 (the test-run stamp's dirty set),
  CR-05 (a pass compared with the review-start tree), CR-07 (`--tools-per-cycle` in `phase`/`dashboard`), CR-08 (AC-TM-01's
  attribution).

### The second real passes and what they changed (ADR-070 amendment, 2026-12-02, round 2)

The three tools ran again over the round-1 fixes (two HIGH, a few residuals); the owner approved this package (AC-QF-27..35, smoke
T219):

- **`release-bump` cannot excuse code.** It stays callable by the agent (the ritual runs in its shell) but is bounded: a claims path is a
  document (`.md .html .htm .tex .txt`, or a `.json` that is also a version path), a version path a `VERSION` or JSON file, the facts path
  the root `SYSTEM-FACTS.json`; an `install.sh` URL, a CI `uses:` pin, a claim token in `a.py`, a nested facts file and a CRLF-only
  change of a script are refused and drop the passes. The kit-version claim pattern has a word boundary (`xv1.0.0` is not a claim).
  A record is bound to the release step: it stores the commit it was taken at and the git blob of each path as the ritual left it, and
  excuses a path only while it still holds those bytes (a later edit is code). One record per release, ids unique, the last 16 kept.
  While a record excuses a path, `readiness` prints `--- release excuse: RB-n ...` (and `completion.excused`); `release-bump` writes a
  `release_bump` event. `tools/release.py` step 3 checks the return code of `git reset -- QA-LEDGER.json` and refuses when the ledger is
  still staged.
- **`uscha.config.json` is code for the floor** (it carries the test command): swapping it after the passes drops them. The acceptance
  file is excused only when it is Markdown. ADR-069's signal 1 reads the same predicate and moved with it.
- **A `test-run` carries the floor's stamp** (`floor_tree`): with the config counted as code, a fresh project whose config was untracked
  when its first run began would have read `tests older` until a commit. The floor's green-tests rule and signal 1 read the stamp.
- **An omitted `--reported` is not a real pass** at completion; the docs now say the report check is shape-only (attested, not proven).
- **The footprint is anchored**: the one ledger path, exact lock/tmp/recovery names, and in the `.uscha/` beside the ledger only `reviews/`,
  and the profiler log.
- **The seal's cap-only readiness is a hidden `--cap-only` flag**, no longer an environment variable (an exported
  `USCHA_READINESS_CAP_ONLY` changes nothing), and **its wait is configurable**: `defaults.readiness_cap_timeout_s` (1..3600 s, frozen in
  the ledger; default 120). A timeout still fails closed and names the setting.
- Git launches (whole process tree, `GIT_TRACE2_EVENT`, three real passes), before -> after this package: `readiness` 5 -> 5, `pr-gate` 6 -> 6, `check-terminado` 8 -> 8 (4 -> 4 for one that already fails). The release record
  adds no launch on any of the three (the bytes are compared with hashes the floor already takes); ceilings of AC-QF-26 (6, 7, 9, 5) did not move.
- Deferred (named, not fixed): JD2R-05 (an engine run under a bogus `GIT_DIR` mints commit-less stamps that read pass in that same
  environment; a real-environment reader is safe, `check-terminado` reads UNMEASURED), IM2-01 (the healthy seal still starts one child
  interpreter to read the cap), IM2-03 (the `.uscha` / ledger-name heuristics when no work tree is known), IM2-04 (the mask names
  `plugins`, `VERSION` and the facts file; the shape could live in the record) and CR2-02 beyond what the anchoring covers.

### The third real passes and what they changed (ADR-070 amendment, 2026-12-02, round 3)

The three tools ran a third time over the round-2 fixes: no BLOCKER or CRITICAL, one HIGH that gated (JD3R-01). The package (AC-QF-36..48,
smoke T220):

- **The floor and ADR-069's signal 1 see what `git status` hides** (JD3R-01). A tracked file marked `git update-index --skip-worktree` or
  `--assume-unchanged` is read from `git ls-files -v` and compared BY CONTENT (the file is hashed; the index's stat cache is never used,
  so a flag alone is no change); a source-like new file hidden only by `.git/info/exclude` counts (the engine's own source-extension
  set; the committed `.gitignore` stays honoured; local junk such as `.env` or swap files does not invalidate a pass). Reproduced and
  closed: an `os.system` in a skip-worktree `a.py`, a test-command swap in an assume-unchanged config, a new `new.py` in
  `info/exclude`. Residual: a hidden NON-source file, an untracked `.gitignore` and the user-level excludes file while `info/exclude` holds no pattern.
- **The release record is in the verdict** (JD3R-02): an open excuse reads `READY · N advisories open` (`release-excuse` in `advisories`);
  a same-version `release-bump` that moves a recorded path's bytes is refused while the last passes saw it in other bytes (a re-record
  cannot re-bless: passes, record, edit `version`, record again; re-recording the recorded bytes, or after a `test-run` and new passes, is
  accepted; a byte-changing re-run of the ritual under standing passes is refused too); the record names exactly the paths `tools/release.py` gives and `completion.excused` lists those that moved.
  Residual, stated in REFERENCE and the ADR: the engine cannot tell the ritual from an agent calling `release-bump`.
- **Narrowings:** the ledger's tmp is exactly `tempfile.mkstemp`'s shape (JD3R-04); the release mask refuses a JSON file with a duplicate
  key (JD3R-05); `.uscha/reviews/` is `*.md` at depth 1 (JD3R-06); the engine's own `.uscha/sec-tmp-<pid>-<8>/report.json` is non-code
  without `.uscha/.gitignore` (JD3R-07); an unusable or clamped `readiness_cap_timeout_s` is reported (CR3-03); the ledger path is
  resolved once per caller, not twice per candidate path (IM3-01).
- Git launches (whole process tree, `GIT_TRACE2_EVENT`, three real passes), before -> after: `readiness` 5 -> 6, `pr-gate` 6 -> 7,
  `check-terminado` 8 -> 9 (4 -> 5 for one that already fails), `drift --json` (the Stop hook's read) 9 -> 10, with an active
  `info/exclude` `readiness` 7. The one added launch is `git ls-files -v` for the flags (`git status` does not print them; a hand parse
  of `.git/index` was rejected); the `info/exclude` read adds a second only when the file holds a pattern. The ceilings of AC-QF-26 (6, 7, 9, 5) and AC-MG-10 (16)
  did not move; the ceilings that were measured at the previous value moved by exactly that one launch, named:
  AC-PF-09 phase clean 7 -> 8, AC-PF-10 readiness 10/14 -> 11/15, AC-PF-11 dashboard 12/15 -> 13/16 (T185, one launch per git work tree,
  shared by every configured repo in it) and AC-QF-16 readiness after the ritual 10 -> 11 (T215); the `_qf_own` call that lacked `work` now passes it, which takes one `rev-parse
  --show-toplevel` out of `test-run` and `review-start`. `realpath` calls of the floor and the drift read: 2 per candidate path before,
  a constant 18 and 16 now (from 56 and 98 for 20 files and 416 and 818 for 200) (the same for 20 and for 200 untracked files).
- Deferred (named, not fixed): JD3R-03 (the facts file's mask compares keys only: a value can change), JD3R-08 (a claims path may be `.html
  .htm .tex .txt`), IM3-04 (the rest: sharing a status read between the floor stamp and `_tree_stamp`, a timeout on `release-bump`'s
  `hash-object`), IM3-06 (a cap wait of up to 3600 s), CR3-01 (a `log-step` without `--reported` says nothing at call time), CR3-04 (the
  `.uscha` carve-out still leans on the self-ignore beyond the exact shapes) and CR3-05 (`uscha-kit_v2.3.0` is not a version claim).

### The fourth real passes and what they changed (ADR-070 amendment, 2026-12-02, round 4, owner decision A)

Round 4 (`.uscha/reviews/*-2.25.0-r4.md`: JD4R-01..08, IM4-01..06, CR4-01..03) found a fourth way to hide a file from the floor in the
same family (agent-writable git configuration), so the owner chose to fix the CLASS. AC-QF-49..58, smoke T221.

- **One hardened git entry point** (JD4R-01, IM4-03). Every git read overrides what an agent can write: `GIT_*` dropped from the
  environment but `GIT_TRACE*`, `GIT_NO_REPLACE_OBJECTS=1`, `--work-tree` found on the file system, `--ignore-submodules=none` on
  `status`/`diff`, `core.trustctime=true`, `core.checkStat=default`. Each has a reproduction in T221 except the stat flags on Windows
  (where git does not compare ctime and a size+mtime forgery hides a tracked edit whatever the flags: a named residual). Left out for want
  of a reproduction: `core.fsmonitor`, `core.untrackedCache`, `core.ignoreStat`.
- **The engine's own untracked listing; only a COMMITTED `.gitignore` hides a file** (JD4R-01, JD4R-04, IM4-02). One `git ls-files -c -o
  -v` per work tree gives the index flags and the untracked entries together; the committed `.gitignore` files are read from HEAD
  (one `git cat-file --batch`) and evaluated by the engine, compared with git over 28 paths and 14 rule shapes (AC-QF-57). The
  conditional `info/exclude` read, `_git_info_hidden` and `_src_relevant` are gone from this path. An untracked nested git repository is
  walked and stamped file by file. Consequence: a file only a personal ignore hides now counts as code (commit a `.gitignore`).
- **One definition of code** (JD4R-02), **hashes of the bytes on disk** (JD4R-03: `--no-filters` on the stamp, the same bytes computed
  in the engine for the comparison; a stamp or record written by an older engine with a filter reads as moved), **sparse checkouts** (IM4-01,
  CR4-02, JD4R-07: out-of-cone paths are neither deleted code nor stamped; the stamp's `skip_absent` digest tells narrowing from disabling it; a partial widening drops the passes),
  and the small findings: the mask catches `RecursionError` (JD4R-06), `--findings` takes only `reviews/<name>.md` at depth 1 (CR4-01,
  JD4R-08), a release record naming a version path whose version value changed since a pass to something other than `--version` is refused (JD4R-05), `_rb_rebless` resolves
  stamps per repo (CR4-03). In signal 1 the floor stamp's raw hashes win over the tree stamp's filtered ones.
- **Launches (whole tree, clean fixture, three passes; before = 5fdac22 -> after):** `readiness` 6 -> 7, `pr-gate` 7 -> 8,
  `check-terminado` 9 -> 10, already failing 5 -> 6, `drift` (the Stop hook's read) 10 -> 11, `dashboard` 7 -> 8; dirty `readiness` 10 -> 10,
  `info/exclude` active 7 -> 7, sparse 7 -> 8. The owner's budget (one more per read) holds; the added launch is the one `git cat-file
  --batch` of the committed `.gitignore` files. **Ceilings that moved by exactly that launch, named:** AC-QF-26 and AC-QF-40 (7, 8, 10,
  6, 17), AC-PF-09/10/11 (phase clean 8 -> 9, readiness clean 11 -> 12, dashboard clean 13 -> 14; the dirty ceilings did not move) and AC-QF-16
  (readiness after the ritual 11 -> 12; the `--buffer` read of the `.gitignore` files is not "the batch read of the old bytes").
- **Residuals:** what a committed `.gitignore` hides; git's stat check on a platform with no ctime; a replaced git binary or `PATH`; a
  clean filter for the files `git status` names; `core.ignorecase` (case-exact matcher: only shows more); the release record (the engine
  cannot tell the ritual from an agent). The model's assumptions did not change; `model-check` stays at 0 findings.
- **Criteria amended (named):** AC-QF-18 (T218) breaks git with a garbage `.git/HEAD` because the engine now drops `GIT_DIR`; AC-QF-23
  (T218) and AC-QF-32 (T219): `.uscha/reviews/notes.txt` and `later.txt` are code (only `reviews/<name>.md` is not; the directory's
  self-ignore hid them before); AC-QF-38 (T220): local junk in `info/exclude` counts, the linked-worktree `info/exclude` lookup is gone;
  AC-QF-40 (T220) one `ls-files` with or without an `info/exclude`; AC-SM-10 (T196): a command may scan ONE directory more than v2.20.1
  (the engine walks untracked directories itself, one `os.scandir` per untracked directory the committed `.gitignore` does not prune;
  the fixture has one).
- **Deferred (named, not fixed):** JD3R-03, JD3R-08, IM3-04, IM3-06, CR3-01, CR3-05 (as in round 3), the unmeasured Linux/macOS behaviour
  of `core.trustctime` (T221 asserts the flag on every platform and the behaviour on POSIX only), and a cheaper cone test than one
  `lexists` per skip-worktree path on a very large sparse checkout.

### The fifth real passes (2026-12-02): no gated finding

`code-review`, `judgment-day` (two blind judges) and `improve` ran over the round-4 fixes: no BLOCKER, CRITICAL or HIGH (16 findings, 7
judgment-day, 3 code-review, 6 improve). No code changed; the docs lost the claims they contradicted. Deferred, named:

- **CR5-02, fails open:** the engine's `.gitignore` matcher has no POSIX bracket class, so a NEGATED committed rule such as
  `![[:alpha:]]*.py` can hide a file git shows (and any such rule prints a Python 3.13 `FutureWarning`, JD5R-06).
- **CR5-01 / IM5-01:** a partial sparse widening drops the passes (fails closed).
- **JD5R-01 / JD5R-02:** `.pytest_cache`, `.mypy_cache`, `.ruff_cache` and a rewritten `.coverage` count as code unless a committed
  `.gitignore` hides them; commit one.
- **IM5-02 / JD5R-05:** the untracked cost is O(files), read and hashed on each read verb, one stamp entry per file.
- IM5-03 (three listings in `test-run` / `review-start`), IM5-04, IM5-05 (backtracking on many stars), CR5-03 / IM5-06 (whole file in
  memory), JD5R-03, JD5R-04 (junctions followed) and JD5R-07.

### What the suite had to say about it (amended criteria, named)

- Fixtures that stand for a finished project now have the floor (`_witness.floor_complete`, and `rstep_argv` /
  `rstep` attach the born report); the `--tests-passed yes` of one block is `true`.
- "Unchanged since vX" guards (AC-MK-01, AC-RP-04/16, AC-SL-01, AC-PF-02/13/14/27/33, AC-FR-06, AC-FA-03, AC-LG-02,
  AC-SEC-10) normalise exactly the floor's own additions (`_harness.qf_norm`), as 2.22.0 did for the security line.
- AC-RP-06 no longer lists `qa_tools_order` among the keys a generated config must not declare (ADR-070 decision 4.2 writes it).
- The git-launch ceilings of AC-PF-09/10/11 moved by what the floor measured (phase 6 to 7, readiness 9 to 10, dashboard 9
  to 12; a constant per repo, no listing), and AC-SM-10 allows up to 10 more launches than v2.20.1 and no more listings.
- `check-terminado` over a seal that is UNMEASURED (no git, no snapshot) stays UNMEASURED (exit 2); the floor's reasons are
  added to a MEASURED seal only, and `top --json` publishes the same composed seal.

### Criteria amended by the second passes (named, not silent)

- AC-QF-01 (T212): "committing the config (a method artifact) invalidated a pass" became "committing the config keeps no pass"
  (`uscha.config.json` is code); the block then takes a fresh pass and keeps checking that a code commit under a
  `method_guard.ignore` of `**` invalidates it.
- AC-QF-23 (T218): `.uscha/notes.txt` is no longer in the "not code" list (only `reviews/` and the profiler log are, in the `.uscha/`
  beside the ledger); the cap child's stand-in in AC-QF-22 takes the new `timeout` argument.
- AC-QF-28 (T219, round 3): the "re-run of the same release" case records the same bytes twice (one record, same id); a re-record that
  rewrote the claims under standing passes is now refused (AC-QF-42), so the second rewrite is no longer accepted.
- AC-QF-32 (T219, round 3): `.uscha/reviews/r.txt` and `reviews/sub/r.txt` are no longer in the "not code" list (`reviews/<name>.md` at depth 1 is
  the carve-out) and the ledger's tmp case uses an 8-character `mkstemp` name (`ab12_cd3.tmp`, was the 7-character `ab12_cd.tmp`).
- AC-MG-20 (T211): the `passes` list held `qa_ledger.py $M --reason x --requested-by agent`, which AC-MG-24 (round 1, "a built verb
  is refused at the verb position") blocks; it was red at the round-1 candidate itself. It moved to the `blocked` list. The guard was
  not touched.
- The suite helpers that log a witnessed step (`rstep`, `rstep_argv`, T151's fixture, T173, T185, T189, T192) now pass `--reported` with
  the count their report carries: an omitted `--reported` is no longer a real pass.

### Upgrade note

There is no grace period: a project READY today without the three tools reads NOT READY, with the reason named. A late fix
re-runs them. The explicit order `init` now writes outranks a `risk_profile`; remove that line for a lighter loop.

## `site/docs/` is not committed any more (simplicity audit item 17)

`site/docs/` was committed build output: `site/sync-docs.sh` deletes it with `rm -rf site/docs` and regenerates it from
`docs/`. The Cloudflare Pages project builds from the repo with `PYTHON=python3 bash site/sync-docs.sh` (output
directory `site`) and two production deploys have run it, facts gate included, so the committed copy was a second
source that could only drift. It is now git-ignored and untracked.

- **The gated list names tracked files only.** `tools/facts-gated-files.txt` lost its six `site/docs/` entries; the
  `# deployed` half keeps the two committed field-note pages the deploy re-renders. The deploy's own gate
  (`sync-docs.sh`) measures the canonical twins in `docs/`, which stay listed, so the claims are still measured on the
  source and in CI. `facts --write` has nothing left to write into build output.
- **`tools/narrated-claims.txt`** dropped its four `site/docs/` rows (a row for a file a clean checkout lacks would
  fail AC-VC-01); the canonical rows stay.
- **AC-FW-09 / AC-FW-10** (smoke T213): `git ls-files site/docs` is empty and the directory is ignored and still
  regenerated by the script; no gated path sits under `site/docs/`, every gated path is tracked, every doc the script
  copies has its `docs/` twin gated. AC-FW-04 now asks for the paper's two canonical paths.
- `CLAUDE.md` rule 9, `site/README.md`, the comments in `site/sync-docs.sh` and the `tools/release.py` docstring say so.

## The ADR-069 PreToolUse guard no longer refuses a legitimate engine command

Since 2.23.0 any `$` or backtick token after the engine word counted as `method-exit` intent, so
`qa_ledger.py facts --check $(cat list)` or two variables in one command was refused. A shell-built token now counts
as that intent only at the VERB position (the first token after the engine word that is not an option and not the value
of a bare option such as `--cwd DIR`), or when the literal verb is human-only. A `$` in a later argument of another
literal verb passes. Every form AC-MG-06, -16 and -20 blocked stays blocked (AC-MG-21 / AC-MG-22, smoke T214).

- The human-only verbs are one constant, `HUMAN_ONLY_VERBS` in `uscha-kit/hooks/guard-pr-gate.py`. It holds
  `method-exit` and `floor-exception` (ADR-070's per-tool exception): `--confirm`, a `--requested-by` other than exactly
  `agent`, a flag or verb the shell assembles, and a removed agent marker are refused for both (AC-MG-23, smoke T214).

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
