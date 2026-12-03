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
`.ruff_cache`, `.hypothesis`, `.tox`, `.nox`) whose own `.gitignore` holds only comments and the single rule `*`. It does not ask git:
git reads every untracked `.gitignore`, which is the agent-writable hiding JD4R-04 closed. A self-hiding `*` elsewhere, another rule or
no file still counts; a committed nested `.gitignore` was always honoured. Cost: one `open()` per untracked cache directory, no git launch.

## c. Limits of 2.25.2 closed (AC-TM-04 amended, AC-TM-05)

- `ensure_block_root()` acts only in a process given its program on stdin (`python - <args> < block.py`, `-c`): `tools/model-check.py` and
  the witness helper import `_harness` as scripts and make no root.
- A block run alone sweeps `uscha-block-*` roots older than 24 h (a hard kill leaves one). Age only, never a pid probe: on Windows
  `os.kill(pid, 0)` terminates the process.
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

- An agent can put code in a directory named like a tool cache beside a `*` `.gitignore`; the reviewer of the diff is the check (b).
- The sweep of `uscha-block-*` is by age (24 h): a root of a run that lasts longer would be swept (no block runs that long).
- The tracked-file test of the stamp's skip is not in `_footprint_in`; a tracked, modified footprint-named file at the ledger's own
  directory is excused by the four callers as before.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
