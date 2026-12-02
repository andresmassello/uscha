---
governs:
  - .github/workflows/smoke.yml
  - .github/workflows/publish.yml
  - tools/release.py
  - docs/CROSS-PLATFORM.md
model: not-needed -- a CI grid and the claims that describe it; no state, lifecycle or gate of the engine changes (origin: agent, confirmed: 2026-12-02)
---
# ADR-071: macOS is unsupported from 2.25.1 -- the CI grid loses its two macOS cells and the docs stop claiming it

## Status: Accepted and implemented in 2.25.1 — decided by the owner on 2026-12-02.

The decision is the owner's: uscha no longer supports macOS. The coordinator read that as "stop measuring it and stop
claiming it", which is what this ADR does. The `model:` line above was the agent's reading; the
owner confirmed it on 2026-12-02 (ADR-044).

## Context

The `v2.25.0` tag was red on both macOS cells of the six-cell grid. The failing criterion was AC-TM-01: after a suite
run, three bare `mktemp -d` directories were left in the system temp, outside the per-run root the suite exports as
`TMPDIR` / `TEMP` / `TMP`. The working hypothesis is that macOS `mktemp` does not honour `TMPDIR` the way the GNU one
does. **That cause was NOT verified on a Mac**; it is a belief from the shape of the failure. `publish.yml` waits for the
tag's own run and refuses on red, so **v2.25.0 was never published to npm**; 2.25.1 is the first npm release of the 2.25
line.

## Decision

1. **The grid loses both macOS cells.** The full grid (tag, manual dispatch) is four cells: ubuntu-22.04/py3.8 with
   `jobs: 1`, ubuntu-latest/py3.13, windows-latest/py3.8, windows-latest/py3.13. The reduced grid (branch push, PR) is two:
   ubuntu-latest/py3.13 and windows-latest/py3.8. The matrix variables are renamed `GRID_FULL` and `GRID_REDUCED`, because
   `SIX` and `THREE` would now be false names.
2. **The claims go with the cells.** README, CONTRIBUTING, SECURITY, CLAUDE.md, `docs/CROSS-PLATFORM.md`, the site and
   `llms.txt` say, where they name the last measurement, that macOS was measured up to 2.25.0 (whose tag was red on it) and is unsupported since 2.25.1 (rule 2: under-claim). A line that
   merely describes how a tool behaves on macOS stays.
3. **Nothing that works is removed.** The darwin branch of `install-uscha.py`, the `open` fallback and its T108 tests stay;
   they are not a promise of support. No `os` block is added to `package.json`, and `mktemp` is not fixed.
4. **The CI-grid criteria are amended**, not deleted: AC-PD-05 (four and two cells, no macOS cell in either) and AC-SM-12
   (the release docstring and rule 9 name the two-cell/four-cell split).

## What is given up

- **bash 3.2 is no longer measured.** It was the one thing only the macOS cell could see (a quote in a character class, a
  backtick in a comment, a literal `${` inside a heredoc). The writing rules in `CLAUDE.md` stay; the static checks
  (AC-PJ-03, `bash -n`) stay and must stay green; the run that caught a violation is gone, so a violation can now ship.
- **The user temp-dir behaviour of a macOS `mktemp` is no longer measured**, which is exactly where v2.25.0 went red. Whether
  the suite's temp root holds on a Mac is now unknown, not known-good.
- No supported platform has a native macOS runner behind it. A user on macOS is on their own; nothing in the kit says
  otherwise.

## Consequences

The grid is cheaper and the tag can go green. The cost is the two items above. Re-adding macOS is a decision of its own: it
needs a cell, a fix for the leak, and a new ADR that supersedes this one.

## Acceptance

AC-PD-05 and AC-SM-12 (amended in 2.25.1; measured by T172 and T196). No new criterion: the decision removes a measurement.
