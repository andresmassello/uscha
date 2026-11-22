# uscha-kit 2.18.0 -- project language: one setting for what the agent says, one for the method's documents (ADR-064)

A team that does not work in English got a mix: the agent mirrored whoever wrote to it, and the
method's documents came out in whatever language the session happened to be in. No new subcommand.

**v2.17.1 was tagged but never published**: its tag CI was red on windows/py3.8 (see the installer fix
below). Its content (the hook-through-the-host-shell fix and the `doctor` that executes each hook)
ships in 2.18.0, together with that fix.

## What changed

- **Two live settings in `uscha.config.json`**: `"language": {"conversation": "es", "artifacts": "en"}`.
  Each value is a language tag (a primary subtag of 2-3 letters, then optional subtags: `en`, `es`,
  `pt-BR`, `zh-Hans`). A missing key, or a missing setting inside it, means `en`. Read LIVE like
  `review_tiers`: a change needs no re-init and the ledger is kept; it is never frozen into the ledger.
- **Validated on every command.** A value of the wrong shape (`"spanish"`, `""`, a number, a
  non-object `language`, an unknown key inside it) makes the command exit 2, naming
  `uscha.config.json` and the key (`language.conversation`, `language.artifacts`, the offending key,
  or `language`). `init --config` refuses the same block.
- **`install-uscha.py init`** gains `--language X` (both settings), `--conversation-language X` and
  `--artifacts-language X` (one each, overriding `--language` for that one). With no flag no key is written.
- **`doctor` always prints one line**: `[OK] language: conversation=<tag> (<origin>), artifacts=<tag>
  (<origin>)`, origin `live-config` or `default` (`en`). A valid setting never changes its exit code; an invalid one blocks every command, `doctor` included (below).
- **The orientation block** (18 generated regions) tells the agent the precedence (an explicit request
  in the session wins over `language.conversation`; with no setting, mirror the operator) and the scope
  (`language.artifacts` covers only the method documents, forward only; code, comments, commits and test
  names stay English; engine output and parsed tokens stay English).

- **Installer: a relative, not-yet-created `--home` (or `--repo`) now resolves to an absolute path**
  (AC-HK-06). On Windows with Python 3.8 `Path.resolve()` of a path that does not exist yet returns it
  relative (a CPython bug fixed in 3.10), so `install --home ci-install-home` wrote a hook command with a
  relative hook path into `settings.json`; the new `doctor` ran it from another directory and failed, and
  Claude Code, which runs hooks from the project directory, would have found it dead too. The path is now
  made absolute with `os.path.abspath` before resolving. The case installs with a relative missing home from
  another cwd and checks the registered hook paths are absolute (every platform) and that `doctor` runs them;
  it can only go red on Windows/py3.8, where it is measured by that CI cell.

## Behavior changes on upgrade (read before upgrading)

- `doctor` gains one line, and its `RESULT:` count of ok checks goes up by one. Nothing else any command
  prints changes for a project with no `language` block.
- An invalid `language` value blocks every command until it is fixed, `doctor` included (exit 2 naming
  the file and the key). It is the `uscha.config.json` in the CURRENT directory that is read, before any
  subcommand runs, so a bad block also blocks `facts`, `model-check` and `init --out elsewhere` run from
  that directory. A project that never declared the block is unaffected.
- `init --config` validates a `language` block but does not freeze it into the ledger: it stays live.
- Re-run `uscha install` to refresh the installed skills (the orientation block changed).

## Honest limits

- The language is an instruction, not a fact gate: narrated, not measured. The engine validates the
  shape of the tag and shows it; it cannot see which language the agent replied in or a document was
  written in. An agent that ignores the setting is caught by the human.
- Tags are not case-normalized: `EN` is accepted and shown as `EN`.
- A well-formed tag the agent does not speak (`eu`, `sw`) is accepted: the engine checks shape, not fluency.
- Forward only: documents written before a change stay in the old language; a project can hold two.

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
