# uscha-kit 2.25.3 -- the ritual stops blocking its own turns, temp hygiene measured, B2 closed

**2.25.2 was never tagged.** It was sealed and pushed (f2a63ed) but its content ships here: the block-root cover of a smoke block
run alone (AC-TM-04, see CHANGELOG-2.25.2.md) is part of 2.25.3, together with the seven items below. 2.25.1 is the last published kit.

## a. Signal 2 excuses the ritual's own commits (AC-MG-25, ADR-069 amendment of 2026-12-03)

After every release the Stop hook blocked every turn: the bump commit X rewrites the version surfaces the quality floor already excuses
through the RB-n record (ADR-070), and X+1 carries the ledger. Signal 2 now asks the floor (`_qf_moved`, from the review's `floor_tree`)
whenever the review's own comparison finds moved paths, and drops the ones the floor does not call moved. Not duplicated logic: the same
function the floor uses. Anything else still blocks (a recorded path edited after its record, a code edit, a new tracked file). The floor
is read only when the review comparison already found a difference; an unreadable floor keeps the review's answer.

## b. A tool cache that ignores itself is not changed code (AC-MG-26, ADR-070 amendment)

`.mypy_cache/` holds its own untracked `.gitignore` of `*`; git ignores it and the engine counted 220 cache files as code (JD5R-01 of
2.25.0 had named this a limit). The untracked walk now prunes a directory named like a tool cache (`.mypy_cache`, `.pytest_cache`,
`.ruff_cache`) whose own `.gitignore` is a regular file (not a link) holding only comments and the single rule `*`, AND in which EVERY entry is what that tool writes. It does not ask git:
git reads every untracked `.gitignore`, which is the agent-writable hiding JD4R-04 closed. A self-hiding `*` elsewhere, another rule or
no file still counts; a committed nested `.gitignore` was always honoured. An unknown name, a link, a Windows junction or any reparse point, a FIFO, an unreadable entry or a cache bigger than the prune pool keeps the whole directory counted. `.hypothesis`, `.tox` and `.nox` are no longer named (a `.tox` is a virtualenv; nothing there prunes). Round 2 replaced a source-name classifier, which hid extensionless shebang scripts, `.pth`, `.html`, `.mts` and `Dockerfile`, by this whitelist. The prune walk has a pool of its own, so a pruned cache never counts against the listing cap (round 3), and a walk that ends in a refusal (not an overrun) gives its charge back, so it cannot starve a later cache (round 4). `missing_stubs` is allowed only as a plain file at the TOP of `.mypy_cache`, where mypy writes it (`3.13/missing_stubs` counts). The exact layouts, the residual and the cost are in `uscha-kit/REFERENCE.md`.

## c. Limits of 2.25.2 closed (AC-TM-04 amended, AC-TM-05)

- `ensure_block_root()` acts only in a process given its program on stdin (`python - <args> < block.py`; argv[0] `-`, `-c` or empty): `tools/model-check.py` and
  the witness helper import `_harness` as scripts and make no root.
- A block run alone sweeps `uscha-block-*` roots older than 24 h (a hard kill leaves one). Age only, never a pid probe: on Windows
  `os.kill(pid, 0)` terminates the process.
- T222 also plants a link named like a stale root: neither the link nor its target is removed (AC-TM-09; UNMEASURED, with the reason, where no symlink with an old mtime can be made).
- T222's OK line counts the probes that ran (two on Windows, three on POSIX, plus the control, the importer script and the sweep).
- T222 takes an absolute kit path (a relative one made `dirname()` empty, an empty cwd).

## d. `.claude/worktrees/` stays hidden (AC-MG-27)

A test reads the committed `.gitignore` from HEAD and checks, through the engine, that an untracked file in an agent worktree is not changed
code; the same project without the line shows it (the teeth). UNMEASURED from an extracted kit.

## e. B2 closed in the other callers (AC-SEC-32, ADR-068)

`_is_ledger_footprint` skipped any `.uscha` component or footprint name at any depth. The origin dirt check, the small-change file count,
the seal's dirt check and the slice path check now use `_footprint_in(path, dirs, ledger_path)`, anchored to the directories a ledger lives
in, with the engine's own tmp and recovery shapes; `any/.uscha/x.py`, `sub/QA-LEDGER.json.lock` and `QA-LEDGER.json.evil.tmp` count. The
stamp's own skip keeps its extra tracked-file test. The origin check lists untracked directories as one entry, so a bare `.uscha/` entry is
the engine's footprint only while every file in it is state the engine writes (read from disk, no git launch); any other file or a link makes it dirt.

## f. Engine temp hygiene, measured (AC-TM-07)

T224 runs `security-scan` (and checks `.uscha/` holds no `sec-tmp-*`), `cleanroom`, `golden-coverage`, `model-check` (TLC stand-in) and
`doctor`'s hook probe with TEMP / TMP / TMPDIR at a fresh empty directory, with a control process that does leave one. Result: no engine
leak found; the check pins it. A verb whose tool is absent (coverage.py, the manifests, a shell) makes the criterion UNMEASURED and names it.

## g. `doctor` reports stale temp entries (AC-TM-08)

One advisory `warn` row when the system temp holds top-level `uscha-*` entries untouched for over 24 h (not `uscha-suite`): the count and a
few names. Exit code unchanged, nothing deleted, one directory listing.

## Git launches and cost

`drift` (the Stop hook's read): clean turn 11 -> 11; ritual state (X and X+1 committed after a review, which blocked before) 15 -> 17, because
the floor is now consulted; a real code commit after a review 15 -> 16. No other read path gains a launch: the origin dirt check reads the
repo prefix from the `rev-parse HEAD` launch it already made (`--show-prefix`). The 17 equals the ceiling AC-QF-26 already carries for
`drift`; no ceiling moved.

## Known limits

- Tool-cache prune (b): a file whose name fits a tool's layout is not read (the residual above); no human check is claimed. A cache bigger than the prune pool (200000 entries) is refused and counted like any untracked directory; if it also exceeds the main budget (200000 entries over the walked untracked directories) the untracked listing, and so the guard's read, is UNMEASURED; the remedy is to commit `.mypy_cache/` (and the other cache) to `.gitignore`.
- JDB2-04: the footprint names are anchored by name to the ledger's folder, not by the loaded ledger's own basename.
- CR10-07, IM10-03, IM10-05: round-2 review notes deferred past 2.25.3 (what the new tests do not cover). IM10-01 (the source classifier's
  extension list) is moot: the classifier is gone.
- AC-MG-29 (junctions) is measured on Windows and UNMEASURED elsewhere; AC-MG-28 (symlinks) reads UNMEASURED, with the reason, where a symlink
  cannot be made, and AC-TM-09 where `os.utime(follow_symlinks=False)` is unsupported (it is, on Windows with Python before 3.13 and in some builds).
- IM11-01, IM11-02, IM11-07, IM11-08, CR11-06: round-3 review notes deferred past 2.25.3; CR11-06 and the mypy `.ff` and pytest plugin files stay
  OUT of the layouts on purpose (they count, fail closed).
- IM13-01, IM13-02, JDA5-02, JDA5-03: round-5 review notes deferred past 2.25.3: the prune docstring still describes the charge before
  the refund; the overrun path (the pool stays spent) is pinned only through the two-cache case; the nested-cache case asserts the listing,
  not the number of walks; mypy's `.worker_options.<id>.data` at the cache top is not in the layout (it counts, fail closed).
- CR14-01, JDA6-01, JDA6-02, IM14-01..05: round-6 review notes deferred past 2.25.3: T201 case21 plants its aged entry in the
  suite's shared temp root (no block reads it today), and its comment overstates what the plant proves (the advisory is measured by
  AC-TM-08); T151's `fork()` copy keeps the fixture's mtime like T137 did (harmless while T201 is isolated).
- JDB3-04: case variants of the layout names (`CACHEDIR.tag`, `Lastfailed`) are not tested; on a case-insensitive filesystem a name
  that differs only in case is the layout's own file.
- IM9-03: the origin dirt check's `--show-prefix` in a subdirectory of the repo and the symlink branch of the bare `.uscha/` rule are untested.
- IM9-04, IM9-05, IM9-06, IM9-08, IM9-11, IM9-13: review notes of round 1 deferred past 2.25.3 (no behaviour change claimed here).
  The three `_evidence_origin` callers now pass the ledger they work on (round 2, CR10-04); the global stays the last resort.
- The origin check and the fast-path count anchor the footprint to the ledger's folder; `_evidence_origin` takes an optional `ledger_path`
  (default: the last ledger the process used).
- The sweep of `uscha-block-*` is by age (24 h): a root of a run that lasts longer would be swept (no block runs that long).
- The tracked-file test of the stamp's skip is not in `_footprint_in`; a tracked, modified footprint-named file at the ledger's own
  directory is excused by the four callers as before.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
