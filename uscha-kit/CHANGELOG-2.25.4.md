# uscha-kit 2.25.4 -- T222 probe a runs the resolved Git Bash

**v2.25.3 was tagged but never published.** Its tag run went red on the Windows cells with the failure below (as v2.25.0 had on macOS),
so 2.25.4 ships 2.25.3's content (see CHANGELOG-2.25.3.md) plus this one fix. 2.25.1 is the last published kit.

## The fix (AC-TM-04)

T222 probe a ran `subprocess.run(["bash", "-c", "mktemp -d > /dev/null"])`. On Windows CreateProcess searches `C:\Windows\System32`
BEFORE `PATH`, so a bare `bash` launched WSL's `bash.exe`, not Git Bash. On the GitHub runner WSL has no distro and exited 1
(`FAIL BAD AC-TM-04 | probe a: exited 1`); on a machine whose WSL has a distro the probe passed without measuring anything: the `mktemp`
landed in WSL's `/tmp`, never in `TMPDIR`.

Probe a now runs the Git Bash the installer resolves (`find_git_bash` from `install-uscha.py`, loaded by path; elsewhere `shutil.which`) by
its full path, and measures: bash's `mktemp -d` is printed as a native path (`cygpath -w` where it exists), the directory is removed again,
and its parent must be the probe's own `TMPDIR`, `realpath` + `normcase` on both sides.

What each environment measures now: Git Bash is green; a WSL-only Windows resolves to "nobash", which the OK line names (the bash leg and
the tooth did not run) and which is red under `CI`. Two teeth stay in T222: a fake bash whose `mktemp` prints a path outside the probe's temp
must turn probe a red, and `find_git_bash` must refuse `C:\Windows\System32\bash.exe` and the WindowsApps one and accept Git's, on literal strings.
Probes: three on POSIX, two on Windows, plus the tooth where a bash resolves, the control, the importer script and the sweep.

## Known limits

- Nothing yet stops a future block from calling a bare `bash` as argv[0] (an AST check was proposed; follow-up for the next release).
- Round-3 review notes deferred (CR18-01/02, JDA10-01..03, IM18-01..05): outside CI a Windows box with no Git Bash reads AC-TM-04 green
  with the bash leg skipped and named on the OK line, not UNMEASURED; the refusal tooth exercises the installer's PATH-fallback filter,
  not its ProgramFiles / LOCALAPPDATA / git-derived candidates; `CI` is read for truthiness; the installer module is loaded once per use.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
