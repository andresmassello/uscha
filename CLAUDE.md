# CLAUDE.md — SpecLoop (development of the method and the kit)

This repo is the **home of the Uscha project**: the source of the `uscha-kit` and its
documentation artifacts. THE METHOD is developed here — and the method applies to
itself.

## Repo rules

1. **The canonical source of the kit is `uscha-kit/`.** The zips in Downloads are builds;
   the docs in Downloads are snapshots. In case of conflict, this repo wins.
2. **Mandatory truth-pass**: no doc in `docs/` may claim anything that
   `uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py` does not do. If you change the engine,
   you update the docs in the SAME change (or you mark the claim as `proposal`).
   *Under-claim, then wire, then re-claim.*
3. **The twins travel together**: every ES doc has its -EN. An edit in one requires the
   equivalent edit in the other.
4. **Zero references to projects/clients**: the kit and the docs are generic
   (example repos: `backend-api`/`mobile-app`). Verify with grep before committing
   (note: `rg` needs `--hidden` to see `.claude/`). AC-03 automates this. The list ships as
   **SHA-256 hashes** in `.uscha-private-names.sha256` (COMMITTED — regenerate with
   `python uscha-kit/tests/private-names-hash.py`), so CI measures the criterion without
   publishing the names it exists to keep out. The plaintext **`.uscha-private-names`** stays
   UNTRACKED as the release machine's stricter superset: it can carry prefixes/regexes, which a
   hash cannot express. With neither list AC-03 emits `<skipped/>` → **UNMEASURED**, never a
   silent pass. Two lessons paid for in production (2026-07-26): the scan must cover **every
   tracked file**, not just `uscha-kit/` + README — that blind spot let names sit in `audits/`
   and `formats/` for weeks — and a gate whose list nobody can see is a gate nobody can verify
   is complete.
5. **Changes to the engine carry a smoke test**: `bash uscha-kit/tests/smoke-engine.sh`
   must exit 0 BEFORE committing any change to `qa_ledger.py`. If the change
   adds behavior, its check is added to the suite in the same commit.
6. **Versioning**: bump all **six** version surfaces + a `CHANGELOG-X.Y.Z.md` in the same
   commit: `uscha-kit/VERSION`, `uscha-kit/uscha.config.json`, `uscha-kit/.claude-plugin/plugin.json`,
   `uscha-kit/.codex-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `package.json`.
   All six must match (smoke T44 verifies it).
7. **Conventional commits** (`feat:`, `fix:`, `docs:`…), small and atomic.
8. **Multi-ADR features get a `docs/<feature>/`** (curated 2026-08-17 with `uscha top`): the
   narrative SPEC + FIXTURES live there while the ADRs are `Proposed`; the ACs are promoted into
   `ACCEPTANCE.md` on acceptance. Single-ADR changes keep the plain `docs/adr/` + `ACCEPTANCE.md` path.
   `docs/adr/INDEX.md` is the READING ORDER over the ADRs -- three groups plus a five-ADR entry
   path for a newcomer; a new ADR is added to it in the same change that writes it.
9. **Dogfooding is measured, not narrated** (curated 2026-08-17; a SCRIPT since 1.96.0 / ADR-041):
   the root `QA-LEDGER.json` is this repo's own truth, and every kit release runs the ritual on
   itself. Do NOT perform it by hand. Leave the work UNCOMMITTED, write the changelog prose keeping
   the line `Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.`, update the published version
   claims, then run

       python tools/release.py X.Y.Z --message-file <msg> [--tag]

   The script performs the six steps (preflight; bump the six surfaces + regenerate
   `SYSTEM-FACTS.json`; commit the working tree AND the bump as X; run the suite as
   `qa_ledger.py test-run --repo uscha`; record the evidence as X+1; seal, push, tag) and every
   refusal names the invariant it protects. **I1-I8 are defined in the docstring of
   `tools/release.py` -- read them there, not here.** The gated published claims are ONE list,
   `tools/facts-gated-files.txt` (its header explains the `# canonical` / `# deployed` halves;
   both are written, and an unreadable gated file is a refusal). Two facts the script cannot
   enforce: **never amend X after the record** (an amend re-dates X and orphans the snapshot's
   commit), and the tag needs CI -- `publish.yml` waits for the 6-cell run the tag itself
   triggers and refuses on red, so a red tag is a wait, never a publish.
   `AC-DF-01` is decided by git ANCESTRY, never by a clock (ADR-041): it reads **UNMEASURED** at X
   when X touches the engine (the ledger lands in X+1) and measured at the tagged X+1 that
   `publish.yml` gates on. There is no pre-suite `readiness --record`, so `readiness_history`
   records measurements, not the ritual. At session start the `uscha-status` skill is shown first,
   from the ledger. When the number is ugly, fix the instrument or leave the number ugly
   (1.87.0 shipped the widened instrument as its own release, never as a hand-edit).
10. **INV-GOLDEN-01 governs here too**: never write/rename a `.approved`
   (the kit's hook applies to this repo like any other).
11. **The orientation block of every `SKILL.md` is a GENERATED region** (1.97.0). Seven of the
   nine skills carry a byte-identical "First contact" + "Orientation markers" block and the two
   short ones a second copy: 9 runtime files in the one skill tree (18 across two until 2.21.0 removed
   the Codex mirror `uscha-kit/skills/`; the manifest now points at `.claude/skills/`). They must stay whole --
   an agent loads one `SKILL.md` and nothing else, so there is no include to lean on -- but the
   SOURCE lives once in `tools/skill-blocks/` (`orientation-block.md`, `orientation-block-short.md`,
   `skills.json`). Edit the TEMPLATE, run `python tools/gen-skill-blocks.py`, never the block by
   hand; `--check` is what smoke **T152** runs, and a hand-edited region is a named red naming the
   file. Everything OUTSIDE the two markers is still per-skill prose, edited normally.
   Since 2.2.0 (ADR-045) the block also carries `<!-- uscha kit: X.Y.Z -->` rendered from
   `uscha-kit/VERSION`, so an installed skill can be DATED (`doctor` compares it against the kit
   and reports `current` / `outdated` / `not installed` -- advisory, exit code unchanged). A bump
   therefore drifts all 9 regions: `tools/release.py` re-renders them in step 2, right after the
   six surfaces move and before the facts gate, and `--check` stays red until it has.
12. **A design with state and rules is model-checked, and the decision is written** (2.13.0,
   ADR-059). Every ADR numbered 059 or higher declares in its frontmatter `model: required` (with
   `model_manifest:` pointing at the feature's `docs/<feature>/models/models.json`) or
   `model: not-needed -- <reason>`; written by the agent, the latter carries `(origin: agent)`
   until the human confirms it (ADR-044). `/uscha-adr-refine` asks the question because THIS file
   requires it -- the shipped skill is not changed until a later ADR promotes the rule into the
   kit. A manifest declares per `.cfg` the expected verdict, a `ci` or `deep` tier, a vacuity
   config that MUST break, and the AC id of the RED case that replays each counterexample.
   Since 2.15.0 (ADR-061) the logic lives in the engine (`qa_ledger.py model-check`) and
   `tools/model-check.py` is a thin wrapper passing this repo's boundary and suite.
   `python tools/model-check.py check` (no Java, smoke T176, all six cells) refuses a missing
   field, a broken manifest, or a replayed AC id that ACCEPTANCE or the suite does not carry; the
   CI `models` job runs the `ci` tier with TLC v1.7.4 pinned by sha256 (60 s per config, 120 s
   timeout) and is part of the smoke run, so a red model blocks the publish. The `deep` tier is run
   by hand and recorded in the manifest (`measured`, with the sha256 of the module and its `.cfg` -- a
   newer one is an advisory). A green model proves no violation OF THE MODEL at its bounds; the RED replays are the
   only link to the engine, and every claim says so (rule 2).

## Running the suite fast (2.8.0, ADR-053; parallel by default since 2.9.0, ADR-054)

- The suite is a shell skeleton (about 5,200 lines) plus `uscha-kit/tests/blocks/*.py`, one file per Python block (2.24.0;
  see the first bullet under Known gotchas). Read a block there; to scan the suite's text as a whole use
  `_harness.inflated_suite(kit)`, not the raw `.sh`.
- `bash uscha-kit/tests/smoke-engine.sh` runs the self-contained blocks as `min(cores, 8)`
  background units (`uscha-kit/tests/_jobs.sh`): the three bench-cache passes overlap the serial
  prefix, and T128–T162 and T163–T172 run as units whose output is replayed in the original order
  at a barrier. `USCHA_JOBS=1` is the serial escape hatch (so are `0`, a non-number and
  `USCHA_COVERAGE=1`; a one-core machine is serial by itself); an explicit `USCHA_JOBS=N` is
  capped at the cores. The suite prints `suite mode: ...` once, on stderr: a merged `2>&1` log
  differs between modes by that one line (a unit's stderr lands in its log in parallel and goes
  straight to stderr in serial). How long it takes
  is read from the ledger, not from a number frozen here: every `test_runs` record stores `wall_ms`,
  `env_jobs` (the `USCHA_JOBS` the run saw, or `default`) and `cores`, so serial and parallel runs on a
  given machine compare directly (2.8.0 measured 17.7 min serial -> 7.5 min with 8 jobs on a 16-core
  Windows box; a 2–4-core CI runner gains much less). The serial prefix (T1–T127) bounds it.
- **The ritual runs the default**: `tools/release.py` passes the environment through and sets no
  `USCHA_JOBS` (export `USCHA_JOBS=1` first for a serial ritual). CI runs the default in every
  cell except ubuntu/py3.8 of the six-cell grid, whose `jobs` matrix field sets `USCHA_JOBS=1`, so
  the escape hatch is measured on every tag. A red that shows only in parallel is a finding about
  state shared between units: reproduce it with `USCHA_JOBS=1`, then fix the sharing. Two blocks
  that write the same `.xxx-cases.json` must BOTH pass `merge=True` to `sidecar()` (T137 did not,
  and a 4-job CI run lost 9 criteria while staying green; AC-PD-09 scans for it). The ritual warns
  when `ACCEPTANCE` is not n/n; read that line.
- A block becomes a unit by wrapping it, body untouched, as `pj_tNNN() { ... }` +
  `pj_unit TNNN pj_tNNN`, ONLY if it shares no file with a concurrent unit: its own temp dirs, its
  own sidecar (a merged sidecar goes through `_harness.sidecar(merge=True)`, which locks), nothing
  fixed under `$SB`. A unit's variables die with its subshell, so a later block may not read them.
  T171 (AC-PJ-07) refuses a unit still running at the T128 header, the T112 header, the teardown or
  the acceptance emitter, and (AC-PJ-03) any bash-4-only construct in the suite or the library.

## Known gotchas

- **A suite block's Python goes in `uscha-kit/tests/blocks/<id>_<n>.py`, never in a heredoc.** The shell
  reads it with `< "$KIT/tests/blocks/t210_1.py"` in the place of the old `<<'PY'` (same stdin, argv,
  environment, cwd and capture: the interpreter still reads the program from stdin, so `sys.argv[0]` is
  `-` and `__file__` is undefined, as before). `python tools/extract-heredocs.py --check` (smoke T210,
  AC-SM-30) is red over an inline quoted Python heredoc; running it without `--check` extracts it. A block
  that scans the suite's own text uses `_harness.inflated_suite(kit)`, which puts the blocks back. What
  the move retires: every trap in the next bullet that is about Python text INSIDE a heredoc (a quote in a
  character class, a backtick in a comment, a literal `${`, a body line starting with the delimiter word)
  cannot happen in an extracted block -- the shell never parses it. What stays: the shell skeleton and the
  few heredocs the tool skips (unquoted ones, `cat > file <<'EOF'` fixtures) are still bash 3.2 text,
  `bash -n` still applies, and the macOS cell is still the instrument for them.
- **The smoke suite must parse under bash 3.2** — the one macOS still ships (2007, GPLv3).
  Inside a `VAR=$(... <<'PY' ... PY )` block, a **literal `'` or `"` in a Python character
  class** (e.g. `['"]`) makes bash 3.2 hunt for a matching quote to the end of the file and die
  with `unexpected EOF while looking for matching`. Bash 4/5 (Linux, git-bash) parse it fine, so
  it is invisible locally — only the macOS CI cell catches it. Write the quotes as `\x27` /
  `\x22`. Same family: **no backticks in comments inside those heredocs** — the shell runs them
  as command substitution and silently truncates the code. Also same family, paid for on
  2026-08-01: **a literal `${` inside those heredocs** (e.g. matching the GitHub Actions
  `${{ secrets.` syntax) makes bash 3.2 open a parameter expansion while hunting for the closing
  paren, lose track of where the heredoc ends, and parse the following Python line as a shell
  command — `syntax error near unexpected token '('`, reported on a line that is not the cause.
  Build it as `chr(36) + "{..."`. Note what is NOT the trap: a bare `$"` is fine (a `$` regex
  anchor before a closing quote has shipped green for many releases) — the opener `${` is.
  General rule for these heredocs: the shell must never see `${` or a backtick, and a bracket
  expression must never contain a quote. One more, paid for on 2026-10-29 and NOT a 3.2-only trap
  (bash 5.2 does it too): inside `$(... <<'PY' ... )`, a body line that merely STARTS with the
  delimiter word (`PYX = ...`) ends the heredoc there. Never begin a line with `PY` in those
  blocks; `bash -n` catches it. A text scanner for this is NOT worth writing — the
  obvious one flags every `d["key"]` subscript in the suite (211 false positives when tried);
  the macOS cell is the measurement.

- **Windows 8.3 short paths break path comparison in CI, not locally** (paid for on
  2026-08-02). A temp dir under a username longer than 8 chars is reported in short form
  (`RUNNER~1`) by one API and long form by another; `os.path.relpath` between the two yields
  `..\..` and a file INSIDE the tree is judged outside it. The GitHub runner user is
  `runneradmin` (mangles); a typical local user like `Usuario` does not — so the Windows CI
  cells went red while local Windows stayed green, the mirror image of the bash 3.2 trap.
  **Always `os.path.realpath` BOTH sides before comparing paths.** Same lesson, different
  platform: the matrix cell is the instrument, not the dev box.

- The PNGs in `docs/` are regenerated from `docs/diagram-sources/*.html` with headless Edge
  (`--force-device-scale-factor=2`) + PIL autocrop (the render clips ~70px at the bottom if the
  window is too short).
- The HTML decks are paginated by JS (`querySelectorAll('.slide')`): inserting a
  `<section class="slide">` auto-integrates into the navigation; the `#NN` deep-links
  shift when slides are inserted.
- PowerShell 5.1 breaks with em-dashes/emoji in `.ps1` — the shipped `.ps1` (`mirador-watch`)
  stays ASCII. The INV-GOLDEN hook is now the portable `.py`; the `.ps1` was removed in 1.50.2
  (PowerShell is absent on macOS/Linux), and the plugin `hooks.json` invokes the `.py` directly.

> The tool executes · the method governs · evidence decides · the human approves.
