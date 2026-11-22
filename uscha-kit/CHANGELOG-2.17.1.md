# uscha-kit 2.17.1 -- the guard hooks now run on Windows, and `doctor` proves it

A field bug, not a feature. No new subcommand, no schema change.

## What changed

- **`install` writes a bash-safe hook command.** On Windows the command was
  `C:\Python\Python313\python.exe C:\Users\x\.claude\hooks\guard-pr-gate.py`. Claude Code runs command
  hooks through bash (Git Bash on Windows), and bash strips the backslashes:
  `C:PythonPython313python.exe: command not found`, exit 127 -- a non-blocking hook error. Both
  PreToolUse guards (the golden-write guard and `guard-pr-gate.py`) therefore never ran on Windows,
  while `doctor` said OK. The command is now built with forward-slash paths and POSIX quoting on every
  platform, so an interpreter or a user directory with spaces stays one word
  (`'C:/Program Files/Python313/python.exe' ...`). The POSIX output is byte-identical to before.
- **The installer's `doctor` (`install-uscha.py doctor`) executes each registered hook.** For the Claude target it runs the registered command
  string the way the host does (`bash -c`, Git Bash located from `CLAUDE_CODE_GIT_BASH_PATH`, the
  standard Git install folders, `git`'s own folder, then `PATH` excluding the WSL launcher; `sh -c` on
  POSIX) with a harmless PreToolUse `Read` payload and a timeout. A non-zero exit makes the target not
  healthy (exit 1), naming the hook, the exit code and the first stderr line. The new `checks`
  `hook_runs` / `pr_hook_runs` and the `hook_run_detail` field carry it in `--json`.
  `golden_guard` and `pr_guard` read `enforced` only when the hook is registered AND ran.
- **Re-running `install` replaces the broken entry.** The old backslash form was already pruned by the
  hook script's basename and `doctor` still recognises it as registered (so it reports it as broken, not
  as missing); install now rewrites it in the new form without a duplicate.
- Codex and the Agent-Skills targets (pi and the rest) register no shell command, so they had nothing
  to fix.

## Behavior changes on upgrade (read before upgrading)

- **Re-run `uscha install` on Windows to rewrite the hooks.** Until then `doctor` now reports the old
  entries as not healthy (exit 1) instead of OK; that is the point.
- The installer's `doctor` now executes each registered hook (one short subprocess per hook, 20 s timeout).
- On Windows with no Git Bash found, the hook run reads `unmeasured`: the target is not healthy and the
  guards read `advisory`. It is never reported OK without a real run.

## Why the suite missed it

The installer tests checked registration by string -- the command contained the hook's name -- and never
executed the hook through the shell that hosts it. A command that cannot run and one that can are
identical to a substring match. T182 (AC-HK-01..05) now executes the formatted command through the host
shell, shows the previous form failing there, and makes `doctor` do the same.

## Honest limits

- The engine's own `qa_ledger.py doctor` (the project-level diagnosis) still reads the golden hook by
  registration only (`_doctor_hook_registered`); it does not execute it. Only the installer's doctor does.
- `doctor` runs the command with a benign `Read` payload: it proves the command starts and the guard
  allows a harmless call, not that the guard blocks what it should (the guards have their own cases).
- It reproduces the host's shell, not the host: a Claude Code that changes how it runs hooks is outside
  what a script can measure.
- The Windows red case runs only on Windows; on POSIX the old form was already bash-safe, so AC-HK-02
  checks the new form runs and does not claim the old one failed there.

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
