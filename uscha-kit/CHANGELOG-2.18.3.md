# uscha-kit 2.18.3 -- the engine is cached bytecode, not recompiled on every call

A performance fix in the engine's launcher. No new subcommand, no schema change, no change to any
verdict or to any line the engine prints.

## What changed

- **The engine body moved from `qa_ledger.py` to `_qa_ledger_impl.py`, and `qa_ledger.py` is now a
  32-line shim that imports it.** CPython never caches the bytecode of the script it is asked to run,
  only of what that script imports, so every call of the 19.7k-line engine -- a hook, a statusline
  refresh, a `phase`, a `--help` -- compiled the whole file before it did anything. The compiled module is
  now written once to `__pycache__/_qa_ledger_impl.cpython-XY.pyc` and read on every later call. The
  entry name is unchanged (`python qa_ledger.py ...`), so every hook, skill, doc and CI command keeps
  working and argparse still prints `usage: qa_ledger.py` (its `prog` comes from the script name). Both
  skill trees (`.claude/skills/uscha-devloop/` and the Codex twin `skills/uscha-devloop/`) carry the two
  files, byte-identical.
- **The shim turns the cache on, for a script run only.** An environment that sets
  `PYTHONDONTWRITEBYTECODE=1` (this repository's maintainer machine does, and so do many CI images) would
  otherwise never write the cache and pay the import on top of the compile. When `qa_ledger.py` runs as
  `__main__` the shim sets `sys.dont_write_bytecode = False` before the import. That overrides `-B` and
  `PYTHONDONTWRITEBYTECODE` for the engine, because the two are indistinguishable from inside the process
  (`sys.flags` carries only the merged result). A plain `import qa_ledger` from a harness or an app does not
  touch the importer's state at all.
- **A read-only install caches in a per-user directory.** When the cache is not there yet and the shim
  cannot create `__pycache__` in the engine directory and a file inside it (a real write probe, because
  `os.access` answers True for almost every directory on Windows) -- an npm global install under a
  root-owned prefix, a read-only container layer -- the shim sets `sys.pycache_prefix` to `~/.cache/uscha/pycache`, one stable place, so
  the compile is paid once per user and not once per call. A prefix redirects the cache of every module
  imported after that point, the standard library included, which is why it must be stable. An explicit
  `PYTHONPYCACHEPREFIX` or `-X pycache_prefix` is respected and left alone.
- **`import qa_ledger` still works.** The shim replaces itself in `sys.modules` with the impl, so
  `import qa_ledger as q` gives the full module and an attribute patched through `q` changes what `main`
  does (AC-PF-21). A loader that reads the file BY PATH (`importlib.util.spec_from_file_location`) must now
  point at `_qa_ledger_impl.py`: `tools/release.py`, both bench arms, the installer's extras check and the
  suite's witness helper were repointed.
- **`doctor` and the install-shape logic start from the entry the user ran.** The shim imports the impl
  through its realpath, which would have made a link or junction install look like a per-project install
  of the kit; it now hands the impl its own entry path (`_ENTRY`) and `doctor` (and the rubric-template
  hint) derive the engine directory from it. `doctor` through a link install classifies it as global and
  reports `engine: <link>/qa_ledger.py`, as 2.18.2 did (AC-PF-22).
- **The dogfood criterion follows the move.** AC-DF-01 asks whether the root ledger was recorded after
  the last engine change; the engine is now two files, so it must postdate the last commit of BOTH
  (green only if both are, red if either history diverged, otherwise UNMEASURED).

Measured on one machine (Windows, medians of nine runs, `PYTHONDONTWRITEBYTECODE=1` in the
environment, including interpreter start-up):

| call | 2.18.2 script | 2.18.3 warm cache | first call after install |
|------|---------------|-------------------|--------------------------|
| `--help`, Python 3.13 | 289 ms | 109 ms | 801 ms |
| `phase`, Python 3.13 (this repository) | 445 ms | 268 ms | 963 ms |
| `--help`, Python 3.8 | 308 ms | 170 ms | 347 ms |
| `phase`, Python 3.8 (this repository) | 473 ms | 336 ms | 494 ms |

## Behavior changes on upgrade (read before upgrading)

- **Two files instead of one in the skill directory, and a `__pycache__/` next to them** (or the
  per-user cache above when the directory is not writable). `uscha install` copies the new file with the
  rest of the skill and still skips `__pycache__`, `*.pyc` and `*.pyo`; the npm package ships both
  files (`npm pack --dry-run` lists them) and never a pyc. `__pycache__/` is already in `.gitignore`.
- **The first call after an install or an upgrade is slower, once**: it compiles the engine and writes the
  cache (about +0.5 s on Python 3.13, +0.04 s on 3.8, measured above). Every call after it is faster.
- Anything that copied only `qa_ledger.py` somewhere else must now copy `_qa_ledger_impl.py` with it,
  and anything that loaded the engine by path must load the impl (see above). What was
  measured to be unchanged is the stdout, stderr and exit code of `--help`, `phase`, `dashboard --json`
  (its `generated` second masked), `facts`, three calls that fail and `doctor` through a link install:
  T186 (AC-PF-19, AC-PF-22) compares the shim with the impl run as `__main__`, and with the 2.18.2 engine
  in this release. The other subcommands were not sampled. The one known difference is that an uncaught
  exception now shows `_qa_ledger_impl.py` in its traceback, not `qa_ledger.py`.

## Why the suite missed it

Nothing in the suite measured the cost of a call: T184 and T185 count `git` processes inside one
process, where the compile is paid once and never shows. T186 (AC-PF-16..22) measures the cache itself,
deterministically and without a clock: it runs the engine in a sandbox with `PYTHONDONTWRITEBYTECODE=1`
and counts compiles of the impl source through a `sitecustomize` hook (1 on the first call, 0 on the
second, 1 after the source is edited, then 0), checks the pyc exists and is not rewritten, simulates an
unwritable directory by making the shim's directory creation and the importer's pyc write fail (which
binds on Windows, where `chmod` does not), compares the shim with the impl run as `__main__` byte for
byte (and with the v2.18.2 engine while `VERSION` is 2.18.3), and runs `doctor` through a junction or
symlink install. AC-PF-16 to 21 are red against the 2.18.2 layout (no impl file, nothing cached, a
19,760-line `qa_ledger.py`); AC-PF-22 asserts a property the old layout also had, so it guards the
regression rather than reproducing it.

## Honest limits

- **When neither the engine directory nor `~/.cache/uscha/pycache` is writable, the engine still runs but
  compiles on every call (T186 asserts the compile count on each call)** -- and slower than 2.18.2 did (about 745 ms against 290 ms for `--help` on
  Python 3.13 in the design study), because an import that cannot write its cache still pays the import
  machinery. T186 pins that it works and prints the same bytes (AC-PF-20); it does
  not claim it is fast. Set `PYTHONPYCACHEPREFIX` to a writable directory to fix it.
- **A stale pyc is possible in one contrived case**: CPython validates a pyc against the source's
  size and mtime, and npm normalises file mtimes, so a new `_qa_ledger_impl.py` with the SAME size as the
  one a leftover `__pycache__` was built from would be taken for unchanged. An upgrade replaces the
  package directory (and `uscha install` copies into a fresh one), so the leftover does not survive; the
  case needs an in-place overwrite of the impl with an equal-length edit and an identical mtime. It is
  documented, not guarded: a hash check on every call would spend the time this release saves.
- `sys.pycache_prefix` is read at the first import after the shim sets it, so modules the interpreter
  imported at start-up (the `site` machinery) keep their normal location; the standard-library modules the
  engine imports later (argparse, json, subprocess...) are cached under the prefix.
- **A project's `golden.coverage.json` must be regenerated after upgrading.** That map is derived by
  measurement (`golden-coverage`) and regenerating it is the maintainer's step, not an agent's: the command
  runs through the protected golden file, which the golden hook refuses to let an agent touch. A map
  measured before 2.18.3 names `qa_ledger.py`, now the shim, so until it is regenerated the fast-path
  golden veto (`forbid_when_golden_touched`) does not see edits to `_qa_ledger_impl.py`. This repository's
  map was regenerated by the maintainer in this release and names both files.
- **The fallback cache trusts the user's home.** `~/.cache/uscha/pycache` holds bytecode that Python will
  execute, so anyone who can write to that directory can run code as that user. It is created with the
  default umask and is as private as the home it lives in; on a shared, writable HOME set
  `PYTHONPYCACHEPREFIX` to a private directory.
- The seconds are narrated from one machine with other work running; the gates are the compile counts and
  the byte comparisons above. The cost of the first call grows with the Python version's compile time
  (Python 3.13 measured slower than 3.8 here).
- Out of scope, by design: a `.pyc`-only launcher, precompiling at install time, and moving any other module.

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
