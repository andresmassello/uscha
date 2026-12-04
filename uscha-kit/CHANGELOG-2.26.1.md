# uscha-kit 2.26.1 -- check-bare-shell reports a file on another drive

**v2.26.0 was sealed and pushed but never tagged.** Its push to `main` went red on the Windows cell (py3.8, GitHub run 47420984489),
so 2.26.1 ships 2.26.0's content (see CHANGELOG-2.26.0.md) plus this one fix. 2.25.4 is the last published kit.

## The fix (AC-SM-31)

`tools/check-bare-shell.py` printed each finding with `os.path.relpath(path, ROOT)`. On the runner the repo sits on `D:` and T226 plants its
bad file in a temp dir on `C:`; `relpath` across Windows drives raises `ValueError: path is on mount 'C:', start on mount 'D:'`, so the tool
died with a traceback (rc 1, no finding printed) instead of reporting the file. Locally repo and temp share a drive, which is why it passed.

The tool now prints through a small `display()` helper: the repo-relative path when `relpath` works, the absolute path with forward slashes
when it raises. T226 gains a tooth that reproduces the crash on any OS (it makes `os.path.relpath` raise that `ValueError`, then runs `main`
on a planted bad file and requires rc 1 with the file and line named); it failed before the fix and passes after.

The other `relpath` calls in `tools/*.py` and `tests/blocks/*.py` compare paths inside one tree (a walk root against its own files, the kit
against its own files), so they cannot straddle drives in what CI runs; none was changed. One exception, outside CI: `tools/extract-heredocs.py`
prints `relpath(--blocks)` against the cwd on its extract path, which raises for a `--blocks` on another drive (CR22-01, IM22-01; Known limits).

## Known limits

- The tooth simulates the cross-drive error; only the Windows CI cell with the repo and the temp on different drives measures the real thing.
- Review notes left: the tooth asserts the file and line, not the absolute forward-slash form (JDA14-01, IM22-02); it patches the shared
  `os.path.relpath` and restores it in `finally` (CR22-02, IM22-03); printing a non-cp1252 path to a cp1252 console can raise, pre-existing,
  runner paths are ASCII (JDA14-02); the docstring names the CI layout, not every cross-mount case (IM22-04).

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
