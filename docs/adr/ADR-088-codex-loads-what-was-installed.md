---
governs:
  - uscha-kit/install-uscha.py
  - uscha-kit/INSTALL.md
  - uscha-kit/.claude/skills/uscha-characterize/SKILL.md
  - uscha-kit/.claude/skills/uscha-reverse-discovery/SKILL.md
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
model: not-needed -- an install path, two checks of files on disk and text of two skills; no lifecycle and no concurrent writers (origin: agent, confirmed: 2026-12-14)
---
# ADR-088: Codex loads the version that was installed, and a human approval leaves a file

## Status: Accepted -- decided by the owner on 2026-12-14 (the three fixes and the install path); not released yet.

## Context

A real migration run with Codex showed three gaps of the kit, measured on the machine where it happened:

- **Codex ran an old version and nothing said so.** `install --target codex` stages `~/plugins/uscha` and registers it in the personal marketplace as
  `AVAILABLE`. Codex does not load a plugin until it is added (`codex plugin list` read `uscha@personal  not installed`). It loaded a 2.16.0 copy
  from `~/.agents/skills`, left by `--target pi` or `--target all`, while `doctor --target codex` read OK for 2.30.0.
- **An approval given in the chat left no approved file.** Phase 4 of `uscha-characterize` says to return control to the human and not what the human
  has to do. The agent noted the "yes" in its report and `golden-diff` read ten captures without a reference.
- **Nobody knew when the project had to be initialised.** The two brownfield skills do not say it, and `uscha init` in a folder with no build file it knows
  writes a config with no repos and does not say so.

What Codex loads was measured with `codex debug prompt-input` (codex-cli 0.137.0): every skill under `~/.agents/skills` and `~/.codex/skills`, plus the added plugins.
The same skill in two of them is listed twice. Its documentation names `$HOME/.agents/skills` as the user's folder and says that equal names are not merged.

Options considered for the install path:

- A) Install in `~/.agents/skills`, which Codex reads with nothing to activate. **Chosen.**
- B) Keep the plugin and run `codex plugin add` from the installer. It has to be repeated on every update, because Codex keeps its own copy per version, and
  it needs the `codex` command, which a user of the app alone may not have.

## Decisions

1. **`install --target codex` puts the ten skills in `~/.agents/skills`** and retires the plugin tree and its marketplace entry that an earlier version left, only
   when their marker and entry prove that uscha wrote them.
2. **`codex` and `pi` share that folder.** The marker records both names; each target reads it as its own, installing one updates the copy of both, and
   uninstalling one removes the files only when the other is not recorded. (origin: agent, confirmed: 2026-12-14)
3. **`doctor --target codex` checks what Codex would load**: the shared folder, `~/.codex/skills` and an added `uscha` plugin. A uscha skill of another version in any
   of them is a WARN that names the path, the version and the command that removes it. A second copy of the same version is a note, not a WARN. (origin: agent, confirmed: 2026-12-14)
4. **The installer never touches Codex's own files**: it does not edit `config.toml` nor delete the plugin copy in Codex's cache. It prints
   `codex plugin remove uscha@personal` for the human to run. (origin: agent, confirmed: 2026-12-14)
5. **The skills look for the engine in `~/.agents/skills` too.** Today none does, so without another install beside it the engine is not found.
   The engine in the folder the skill was loaded from comes first, and `~/.agents/skills` is the last of the list, so a machine that found the right engine with 2.30.0 still does.
6. **An approval is a file.** Phase 4 of `uscha-characterize` shows each capture, gives the exact command the human runs in their own terminal and says that a "yes" in the
   chat approves nothing; after it, the agent runs `golden-diff` and reports what is missing. `golden-diff` prints that same explanation when a reference is missing.
   The agent never runs the command. (origin: agent, confirmed: 2026-12-14)
7. **The brownfield skills say when the project is initialised**: capturing needs no ledger; `uscha init` and the engine's `init` come before `discover`, `curate` and the
   devloop. `uscha init` says when it found no build file it knows, and what to declare by hand. (origin: agent, confirmed: 2026-12-14)

## Consequences

+ Codex runs what was installed, and an old copy has a name in `doctor`.
+ The human knows what to run to approve, on any agent and with no hook.
- A machine that installed the plugin by hand keeps it until its owner removes it; `doctor` says so.
- `doctor --target codex` can be WARN on a machine where it was OK. That OK was false.
- An agent without the golden hook can still run the command itself. The rule forbids it; only Claude Code has the hook that blocks it.

## Out of scope

- Publishing uscha in a public Codex marketplace; a check that another agent (cursor, copilot, gemini, cline) loads its copy; new `init` detection of old C++ toolchains.

## Implementation Plan

- Affected paths: `install-uscha.py`, the engine's table of skill roots and `golden-diff` text, the engine lookup of five skills, the two brownfield skills, `INSTALL.md`,
  README target table, the docs that name the plugin path (both languages), and the suite blocks that pin the plugin layout.
- The shipped `.codex-plugin/plugin.json` stays: it is a version surface and the manifest of whoever adds the kit as a plugin.

## Verification

- [ ] `AC-LD-01..10` green in the suite (T240).
- [ ] On a real machine, `codex debug prompt-input` lists the ten skills once, from `~/.agents/skills`, with the new version.
