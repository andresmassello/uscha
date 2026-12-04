# uscha-kit 2.26.0 -- a step stamped red from a failed run stops blocking the seal; the 2.25.x follow-ups, closed

Everything pending after 2.25.3, in one cycle: the owner's decision on the 2.25.3 seal scenario (a), the static check against bare shells (b1), the
round-3 notes of T222 (b2), the copy and temp-root hygiene of the fixtures (b3), the mypy cache layout (b4) and the triaged older findings (b5).

## a. A red step no longer blocks the seal once a later green run measured the same code (AC-QF-59, AC-QF-60, ADR-070 amendment of 2026-12-04, option a)

`log-step` stamps `tests_passed` from the last witnessed run at log time. A step logged between a failed `test-run` and the green re-run kept
`tests_passed=false` for good, and the completion gate refused to seal a tree that the latest green run had measured (the 2.25.3 scenario).

- `_tests_red`, branch 2, now ignores a red-stamped step when the step's `tests_source` names a run that is not PASSED, the repo's latest run is a
  LATER PASSED one, and `_qf_moved` is empty for both the red run's stamp and the latest run's stamp (the `floor_tree`, else the `tree`). It
  fails closed in every other case: green on other code, red-green-red, a red claim over a green run, a failing snapshot.
- `log-step` prints one line to stderr when it stamps red from a failed run, naming the run and saying that a later green run on the same code clears it.
- The gate message names its source: the snapshot (with the failure count), the last agent step (iteration, tool, RV-n, run), or the step's own
  `--tests-passed false` over a green run.
- IM15-03: the `tests_claimed` condition is written readably. IM15-04: the run's commit is recorded beside `tests_source` as `tests_commit`.
- Rule 12: the TLA model (`QualityFloor.tla`) has no steps; its tests verdict is `EngineGreen = recGreen /\ recVer = code`. The model is unchanged
  and does not reach the step rule. That decision is written in the ADR amendment, point 5, marked `(origin: agent)`: **the owner confirms it**.

RED first: the 2.25.3 scenario replayed before the fix sealed nothing; after it, it seals, and the five fail-closed cases still refuse. Mutation
teeth: dropping the same-code check fails the 60a case.

## b1. No block or tool launches a bare `bash` or `sh` (AC-SM-31, IM16-04)

`tools/check-bare-shell.py` reads every `uscha-kit/tests/blocks/*.py` and `tools/*.py` with `ast` and names any `subprocess.*`, `Popen`, `os.system`
or `os.exec*` call whose program is the literal `bash` or `sh` (resolved through PATH, where a Windows box finds the WSL stub). The escape hatch is a
`# bare-shell: ok -- <why>` comment on the call or the line above. String fixtures of the guard tests (t209, t214) are not calls and are not flagged.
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

- CR5-02: the committed `.gitignore` matcher reads POSIX bracket classes (`[[:alpha:]]` and the rest; an unknown class matches nothing). Differential
  against `git ls-files -o --exclude-standard`.
- IM9-03, IM9-11: the origin dirt check in a subdirectory (prefix branch) and `_footprint_in` with a custom ledger name are pinned.
- IM9-05: the bare `.uscha/` walk is bounded by the untracked cap (fails closed). IM9-06: one stale-sweep core for both sweeps.
- IM6-05: published claims do not drift back to macOS; the publish receipt lines are pinned. IM6-04 is covered by T223 (AC-MG-27).
- IM10-03: documented in REFERENCE (an extensionless executable in a cache is not on the allow-list).
- IM9-13: the git-launch counts (11/15/17) are measured by AC-QF-26; 17 is its ceiling for `drift`.

## Known limits (what 2.26.0 consciously leaves)

- The convergence veto, the derived phase and `pr-ready` still read the step's own `tests_passed`; AC-QF-59 covers the SEAL only. After the replay
  those readers stay red until a step is logged after the green run. An owner decision whether they follow the seal.
- A step that claims red on purpose over a failed run is indistinguishable from the stamped one.
- Under `core.ignorecase=true` (the Windows default) a negated bracket class can hide a file git shows. Named in REFERENCE, not fixed.
- Left out, not actionable or deliberate: JDB2-04 (anchoring by the loaded ledger's basename is a design choice); IM11-02 (a per-tool table
  refactor, optional); IM11-07 (follow-up that matches the docs); IM9-04 (a no-commit repository's prefix has no observable effect: any status
  line there is dirt anyway; the engine change was tried and reverted); IM9-08 (`_TOOL_CACHE_DIRS` does not exist, the list is three names);
  CR10-07 (the skip reason is on the OK line and AC-TM-09 already reads UNMEASURED with it); CR11-06 and mypy `.ff` / pytest plugin files (fail closed on purpose); IM9-04/AC-MG-29/AC-TM-09 platform UNMEASURED.
- AC-DF-01 and AC-TM-09 read UNMEASURED by design; AC-TM-04, AC-SM-32 and AC-MG-30 can too on a box without Git Bash, a symlink or the workflows.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
