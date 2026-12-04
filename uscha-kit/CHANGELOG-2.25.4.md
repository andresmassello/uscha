# uscha-kit 2.25.4 -- T222 probe a runs the resolved Git Bash

**v2.25.3 was tagged but never published.** Its tag run went red on the Windows cells with the failure below (as v2.25.0 had on macOS),
so 2.25.4 ships 2.25.3's content (see CHANGELOG-2.25.3.md) plus this one fix. 2.25.1 is the last published kit.

## The fix (AC-TM-04)

T222 probe a ran `subprocess.run(["bash", "-c", "mktemp -d > /dev/null"])`. On Windows CreateProcess searches `C:\Windows\System32`
BEFORE `PATH`, so a bare `bash` launched WSL's `bash.exe`, not the Git Bash that `shutil.which("bash")` had found. On the GitHub runner WSL
has no distro and exits 1 (`FAIL BAD AC-TM-04 | probe a: exited 1`). On a machine whose WSL has a distro the probe passed without measuring
anything: the `mktemp` landed in WSL's `/tmp`, never in `TMPDIR`.

Probe a now runs the bash that `shutil.which` resolved, by its full path, and measures: bash's `mktemp -d` is printed as a native path
(`cygpath -w` where it exists) and must be inside the probe's own `TMPDIR`, `realpath` on both sides. With the bare `bash` this check is
red on a WSL machine (the RED run named the path outside the probe temp); with the resolved path it is green.

## Known limits

- Other blocks may still call a bare `bash`; none was changed here (only T222 probe a was in scope).

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
