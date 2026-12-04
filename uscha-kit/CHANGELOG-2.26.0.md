# uscha-kit 2.26.0 -- a step stamped red from a failed run stops blocking the seal; the 2.25.x follow-ups, closed

Everything pending after 2.25.3, in one cycle: the owner's decision on the 2.25.3 seal scenario (a), the static check against bare shells (b1), the
round-3 notes of T222 (b2), the copy and temp-root hygiene of the fixtures (b3), the mypy cache layout (b4) and the triaged older findings (b5).

## a. A red step no longer blocks the seal once a later green run measured the same code (AC-QF-59, AC-QF-60, ADR-070 amendment of 2026-12-04, option a)

`log-step` stamps `tests_passed` from the last witnessed run at log time. A step logged between a failed `test-run` and the green re-run kept
`tests_passed=false` for good, and the completion gate refused to seal a tree that the latest green run had measured (the 2.25.3 scenario).

- A step the engine STAMPED red from a test-run that is not PASSED is superseded when the repo's latest run is PASSED, LATER than that run, and
  measured the code the work tree holds now (`_qf_moved` of the latest run's stamp is empty). The red run's own code does not matter (round 1: the
  first binding also asked for it and left the real 2.25.3 case red: failed run on 889b3ea, a test fix, the review steps over the stale red
  run, a green run on the fixed tree). It fails closed in every other case: a latest run that is not green (red, green, red), a green run before an
  edit, a missing stamp, git unreadable, a step with no run, and an explicit `--tests-passed false`, now stored as `tests_claimed_red`.
- One truth for the readers (round 1): the seal, the readiness cap, the derived phase, the convergence veto and `pr-ready` read the same predicate.
  **Readiness changes**: a project whose only red is a superseded step is no longer capped by `tests red` and reads converged. The integration
  dimension and a slice's own ledger keep the raw flag (no work tree to compare there).
- `log-step` prints one neutral line to stderr when it STAMPS red from a failed run ("stamped red from test-run TR-n (FAILED)"), never for a claim.
- The gate message names its source (snapshot with the failure count, the last agent step with iteration, tool, RV-n and run, or a claim).
- IM15-03: the `tests_claimed` condition is written readably. IM15-04: the run's commit is recorded beside `tests_source` as `tests_commit`.
- Rule 12: the TLA model (`QualityFloor.tla`) has no steps; its tests verdict is `EngineGreen = recGreen /\ recVer = code`. The model is unchanged;
  a superseded step can be sealed only when `EngineGreen` holds (the supersession needs the latest run PASSED on the current code). That decision is
  written in the ADR amendment, point 5, marked `(origin: agent, confirmed: 2026-12-04)`: the owner confirmed the model stays unchanged.

RED first: the faithful 2.25.3 replay (failed run, fix, steps, green run) did not seal before the fix and seals after it, with readiness, the phase
and `converged` agreeing; the fail-closed cases (an edit after the green run, red-green-red, a claim over a green run and over a failed one, a
failing snapshot, and eight literal-ledger cases) still refuse.

## b1. No block or tool launches a bare `bash` or `sh` (AC-SM-31, IM16-04)

`tools/check-bare-shell.py` (a best-effort check, not a proof) reads every `uscha-kit/tests/blocks/*.py` and `tools/*.py` with `ast` and names any `subprocess.*`, `Popen`, `os.system`
or `os.exec*` call whose program is the literal `bash` or `sh` (resolved through PATH, where a Windows box finds the WSL stub). The escape hatch is a
`# bare-shell: ok -- <why>` comment on the call or the line above. String fixtures of the guard tests (t209, t214) are not calls and are not flagged. Import aliases and `from subprocess import run` are followed and
`bash.exe` / `sh.exe` count. Blind spots, named: a program in a variable, `env bash`, another helper's launch, and the files outside those two
globs (the `tests/*.py` helpers, `install-uscha.py`).
Mutation tooth: a planted call is found, the same call with the hatch is not.

## b2. T222, round-3 notes (AC-TM-04 amended)

JDA10-01/02, CR18-01, IM18-01/02, CR18-02, IM18-04: the installer module is loaded once and registered in `sys.modules`; `CI` counts only as `1` or
`true`; the bash leg is a pure `bash_leg_verdict(have_bash, osname, ci)`; the refusal tooth also covers `CLAUDE_CODE_GIT_BASH_PATH`, ProgramFiles and
LOCALAPPDATA candidates; the error tail is bounded. AC-TM-04 now reads UNMEASURED, with the reason, where no Git Bash resolves.

## b3. A fixture copy is dated in the temp root (AC-TM-10)

`_harness.copytree_fresh` copies and then sets the mtime of the copy, so a copy of an old fixture cannot be swept as stale (CR14-01, JDA6-01/02,
IM14-01). t137 and t151 use it; t201 case21 no longer plants an aged directory in the shared root (IM14-02). Mutation tooth: reverting t151 fails.

## b4. The mypy cache layout (AC-MG-26 extended)

- JDA5-03/IM13-01: the top of a mypy cache may hold `.worker_options.<8 hex>.data` (mypy writes it from `os.urandom(4).hex()`, verified in mypy 2.1.0
  `build.py`). The layout and REFERENCE say so.
- IM13-02, JDA5-02: the scandir count is pinned by a spy; an overrun path keeps its charge (plain refusals refund), pinned with a control.
- IM10-05, JDB3-04: an unreadable cache and case variants of the names are pinned. IM11-01/08: a redundant branch dropped, the walk's comment says why.

## b5. Older findings, triaged

Fixed or pinned (AC-QF-61, AC-MG-30, AC-SM-32):

- CR5-02: the committed `.gitignore` matcher reads POSIX bracket classes (`[[:alpha:]]` and the rest; an unknown class matches nothing). Round 1
  rewrote the bracket reader after probing git: a bracket never matches `/` (the first fix let `x/a[[:punct:]]b`, `src/a[!x]b`, `src/a[^x]b` and
  `src/a[--0]b` hide `x/a/b`, which fails open), a backslash inside it is an escape, `[b-a]` is `b` (the rule is kept), an unterminated `[` matches
  nothing. Differential against `git ls-files -o --exclude-standard` over the probed shapes; not a proof for every shape. Round 2 reads a rule and a name as bytes, as wildmatch does.
- IM9-03, IM9-11: the origin dirt check in a subdirectory (prefix branch) and `_footprint_in` with a custom ledger name are pinned.
- IM9-05: the bare `.uscha/` walk is bounded by the untracked cap (fails closed). IM9-06: one stale-sweep core for both sweeps.
- IM6-05: published claims do not drift back to macOS; the publish receipt lines are pinned. IM6-04 is covered by T223 (AC-MG-27).
- IM10-03: documented in REFERENCE (an extensionless executable in a cache is not on the allow-list).
- IM9-13: the git-launch counts (11/15/17) are measured by AC-QF-26; 17 is its ceiling for `drift`.

## Round 2 (reviewer findings)

- **The matcher reads bytes** (JDA12-01 / CR20-01, fails open): `a?b`, `a[^x]b` and `a[!x]b` hid `aéb` and `?.txt` hid `é.txt` while git lists them; the
  rule and the name are now both UTF-8 bytes as latin-1. Nine non-ASCII shapes in AC-QF-61, RED before the fix and GREEN after.
- A pre-2.26.0 red step is never superseded (JDA12-02); `converged` makes one git comparison per command (CR20-03); the bare-shell check lower-cases the
  program and follows star imports (CR20-04); the ADR names the integration reader, the scope difference of `_converged` and the three safe-direction shapes.

## Known limits (what 2.26.0 consciously leaves)

- The integration dimension of readiness and a slice's own ledger still read a step's raw `tests_passed` (no work tree to compare there); they
  move a score or a slice verdict, never the seal.
- A step logged before 2.26.0 (no `tests_commit`) is never superseded: it cannot say stamp from claim, so it stays red until a step is logged after a green run.
- Three exotic bracket shapes (`[[:punct:]--b-x]`, `*[[:punct:].-[:foo:]`, `[:-[:punct:]`) differ from git in the safe direction (the engine lists more).
- The bare-shell check does not see `asyncio.create_subprocess_exec`, `pty.spawn`, `os.system(command=...)`, a module held in a variable or an attribute chain.
- Under `core.ignorecase=true` (the Windows default) a negated bracket class can hide a file git shows. Named in REFERENCE, not fixed.
- Left out, not actionable or deliberate: JDB2-04 (anchoring by the loaded ledger's basename is a design choice); IM11-02 (a per-tool table
  refactor, optional); IM11-07 (follow-up that matches the docs); IM9-04 (a no-commit repository's prefix has no observable effect: any status
  line there is dirt anyway; the engine change was tried and reverted); IM9-08 (`_TOOL_CACHE_DIRS` does not exist, the list is three names);
  CR10-07 (the skip reason is on the OK line and AC-TM-09 already reads UNMEASURED with it); CR11-06 and mypy `.ff` / pytest plugin files (fail closed on purpose); IM9-04/AC-MG-29/AC-TM-09 platform UNMEASURED.
- Round 3 (0 gated; the matcher agreed with git over about 250 non-ASCII rule/name pairs, root and nested), left as notes:
  - JDA13-01, CR21-02: a name that is not valid UTF-8 (possible on Linux only) reaches the matcher from `git ls-files` decoded with
    `errors="replace"`, and a directory with such a name is skipped by the walk. That can hide such a file, so it fails open on that platform only.
  - JDA13-02, CR21-01: a leading UTF-8 BOM in a `.gitignore` is not stripped, while git strips it. This fails closed.
  - JDA13-03: a name holding a newline is not matched by `**`. This fails closed.
  - JDA13-04: the trailing-space trim after an escaped backslash differs from git's. This was reasoned from git's source, not reproduced.
  - CR21-03: a comment in `t227_1.py` says the names are written as `\u` escapes, but they are raw UTF-8.
  - CR21-04: `_ig_b` is recomputed per rule.
  - IM21-05: optional wording.
- AC-DF-01 and AC-TM-09 read UNMEASURED by design; AC-TM-04, AC-SM-32 and AC-MG-30 can too on a box without Git Bash, a symlink or the workflows.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
