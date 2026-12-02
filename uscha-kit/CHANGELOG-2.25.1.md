# uscha-kit 2.25.1 -- macOS is unsupported; the first npm release of the 2.25 line

2.25.0 was tagged but never published to npm: the tag was red on both macOS cells of the CI grid, and `publish.yml`
refuses on red. **2.25.1 is the first npm release of the 2.25 line**; everything in `CHANGELOG-2.25.0.md` (the quality
floor, the per-run suite temp root, the ritual-safe floor) ships in it.

## macOS is unsupported (ADR-071, the owner's decision of 2026-12-02)

- **CI grid.** The full grid (tag, manual dispatch) is **four** cells -- ubuntu-22.04/py3.8 with `jobs: 1`,
  ubuntu-latest/py3.13, windows-latest/py3.8, windows-latest/py3.13 -- and the reduced grid (branch push, PR) is **two**
  -- ubuntu-latest/py3.13 and windows-latest/py3.8. Both macOS cells are gone; the matrix variables are `GRID_FULL` and
  `GRID_REDUCED` (were `SIX` / `THREE`). `publish.yml`, `tools/release.py`, `CLAUDE.md` and `docs/CROSS-PLATFORM.md` say
  four and two; the gate logic is unchanged and still fails closed.
- **Claims.** README, CONTRIBUTING, SECURITY, `site/` and `llms.txt` say macOS is unsupported since 2.25.1;
  where they name the last measurement it is 2.25.0, whose tag was red on both macOS cells.
- **Given up, said out loud.** bash 3.2 and the user temp-dir behaviour of a macOS `mktemp` are no longer measured. The
  bash 3.2 writing rules in `CLAUDE.md` stay; the static checks (AC-PJ-03, `bash -n`) stay.
- **Why 2.25.0 went red.** AC-TM-01 found three bare `mktemp -d` directories outside the suite root on macOS, where
  `mktemp` is believed to ignore `TMPDIR`. This cause was NOT verified on a Mac.
- **Kept on purpose.** The darwin branch of `install-uscha.py`, the `open` fallback and its T108 tests are untouched; no
  `os` block in `package.json`; `mktemp` is not fixed.
- **Criteria amended** (not removed): **AC-PD-05** (four and two cells, no macOS cell) and **AC-SM-12** (release docstring
  and rule 9 name the two/four-cell split); pinned by T172 and T196.

## Repo hygiene

- `.claude/worktrees/` is now in the committed `.gitignore`. Since round 4 of 2.25.0 the engine walks untracked directories
  that only a local git rule hides, so an agent worktree under it read as hundreds of changed code files (787 measured).
  This is the cure the ADR-070 round-5 limits describe.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
