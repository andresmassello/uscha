# uscha-kit 2.24.0 -- the smoke suite's Python lives in files, not in heredocs

Simplicity audit item 10, tests only: no engine behavior changes. `uscha-kit/tests/smoke-engine.sh` drove the engine from
about 125 Python programs written inline as `<<'PY'` heredocs, which is where every bash 3.2 trap in `CLAUDE.md` came
from and why a 37,000-line shell file could not be read, linted or diffed as Python. `python tools/extract-heredocs.py`
moves each quoted Python heredoc to `uscha-kit/tests/blocks/<id>_<n>.py` and leaves the shell reading it with
`< "$KIT/tests/blocks/<id>_<n>.py"`: same stdin, argv, environment, cwd and capture, so a block measures what it measured.
The suite shrinks from 37,386 to about 5,200 lines of shell skeleton.

## What changed

- **`tools/extract-heredocs.py`** is the whole transformation and is re-runnable; `--check` is red over an inline quoted
  Python heredoc and over a referenced block file that is gone (smoke T210, AC-SM-30). Heredocs it skips (unquoted ones,
  `cat > file <<'EOF'` fixtures) stay bash 3.2 text.
- **`_harness.inflated_suite(kit)`** puts the blocks back into a temp copy of the suite, line for line. The blocks that
  scan the suite's own text (AC-AU-01, AC-PJ-03..07, AC-PD-06/09, AC-UX-10..12) and `tools/model-check.py` (whose replays
  must find the quoted `res["AC-..."]` literals) read that copy, so they keep measuring what they always measured.
- **`CLAUDE.md`** says where a suite block's Python goes and which traps the move retires.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
