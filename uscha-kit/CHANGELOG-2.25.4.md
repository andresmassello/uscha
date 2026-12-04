# uscha-kit 2.25.4 -- T222 probe a runs the resolved Git Bash

**v2.25.3 was tagged but never published.** Its tag run went red on the Windows cells with the failure below (as v2.25.0 had on macOS),
so 2.25.4 ships 2.25.3's content (see CHANGELOG-2.25.3.md) plus this one fix. 2.25.1 is the last published kit.

## The fix (AC-TM-04)

T222 probe a ran `subprocess.run(["bash", "-c", "mktemp -d > /dev/null"])`. On Windows CreateProcess searches `C:\Windows\System32`
BEFORE `PATH`, so a bare `bash` launched WSL's `bash.exe`, not the Git Bash that `shutil.which("bash")` had found. On the GitHub runner WSL
has no distro and exits 1 (`FAIL BAD AC-TM-04 | probe a: exited 1`). On a machine whose WSL has a distro the probe passed without measuring
anything: the `mktemp` landed in WSL's `/tmp`, never in `TMPDIR`.

Probe a now runs the bash the engine would use (a `shutil.which` result under System32 or WindowsApps is refused, the Git candidates the
installer tries come first, "nobash" when none is found) by its full path, and measures: bash's `mktemp -d` is printed as a native path
(`cygpath -w` where it exists), the directory is removed again, and its parent must be the probe's own `TMPDIR`, `realpath` + `normcase` on
both sides. A tooth stays in T222: a fake bash whose `mktemp` prints a path outside the probe's temp must turn probe a red.

What each environment measures: with WSL's bash and a distro installed, the containment check is red (the mktemp lands in `/tmp`);
with WSL's bash and no distro (the CI runner), the process exits 1 before the check; with Git Bash it is green.

## Known limits

- Nothing yet stops a future block from calling a bare `bash` as argv[0] (an AST check was proposed and deferred).

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
