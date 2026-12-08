# uscha-kit 2.28.2 -- the slowest CI cell gets the time T229 added

**v2.28.1 was tagged but never published.** Its tag run (GitHub run 48180190280) was green on six of seven jobs -- `lint`, `models`,
ubuntu py3.8 and py3.13, windows py3.13, the grid -- and the windows py3.8 cell was CANCELLED at its 35-minute job limit, three
minutes into T229, the last block of the suite. `publish.yml` read the cancelled run as not green and refused. 2.28.2 ships 2.28.1's
content (see CHANGELOG-2.28.1.md and CHANGELOG-2.28.0.md) plus this change. 2.27.0 is the last published kit.

## The change (CI only; no engine, test or doc change)

That cell took 19 minutes on the v2.27.0 tag and 29 on v2.28.0, whose new T229 block carries 63 cases; on v2.28.1 it passed 35.

- `smoke.yml`: the smoke job's `timeout-minutes` goes from 35 to 45, with the measurement in its comment.
- `publish.yml`: the wait for the tag's smoke run goes from 40 to 55 polls of a minute, so the publish job outlasts the slowest cell it
  gates on, and the job's own `timeout-minutes` from 80 to 95 (the wait plus the one-cell fallback suite). The fail-closed outcomes are
  unchanged: a run that completes anything but `success` still refuses, and so does one that never completes inside the window.

`actionlint` and the ShellCheck baseline pass over both workflows.

## Known limits

- The limit is a measured margin, not a bound: the windows py3.8 cell's time varies between runs (29 and 35+ minutes on the same suite
  content). The cell can still be cancelled at 45 minutes, and publish then refuses again. Making T229 cheaper on that cell is the
  durable fix and is left for a later release.
- `tools/release.py --wait-ci` (not used by the default ritual, which tags right after the push) still polls for 45 minutes, now equal to
  the cell's limit and shorter than `publish.yml`'s 55: a queued matrix makes it refuse with I8 while publish would still wait; it fails
  closed and resumes with `--from-step 6`. To be aligned in a later release.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
