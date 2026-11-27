# uscha-kit 2.21.0 -- a malformed config is refused everywhere, `--json` on the read verbs, and the two rungs of the `top` ladder nobody could reach are gone

Three owner decisions in the engine. No new subcommand. A project whose `uscha.config.json` is valid, or absent,
prints what 2.20.2 printed; the user-visible changes are listed per section under "Behavior change on upgrade".

## Config refusal (one posture for a malformed `uscha.config.json`; AC-UX-01..02, smoke T198)

In 2.20.2 every consumer read the project config through one reader (`_live_doc`), but each kept its own posture
on a file that was not JSON: the test command and `qa_tools_external` refused with the message of `_load`,
`slices` refused naming the file, `fidelity` exited 2 "unreadable", and language, `review_tiers`, `slices`
declared, `model_check` and the `profile` wait threshold read it as "not declared". A syntax slip therefore
turned a declared gate, a declared review pace or a declared language into silence, in the commands that did not
happen to refuse.

- **One posture: refuse.** A config that exists and cannot be parsed is refused by every consumer (`doctor` excepted,
  below), naming the file
  and the JSON error with its line and column, with the message the refusing consumers already gave
  (`[qa_ledger] <file> corrupto (JSON invalido: <error>). ...`) and **exit 1**, the exit code of those consumers.
  The helper is `_live_doc_strict` (a `SystemExit` subclass, `_MalformedConfig`, so `main` lets it through where it
  turns an invalid `language` block into exit 2). Because language is read first, by `main`, for every command, the
  commands themselves refuse before they run; each consumer also refuses on its own when reached directly
  (AC-UX-01 switches that preflight off to prove it for `profile`, `fidelity`, `model-check` and `slice-plan`).
- **`fidelity` is aligned.** It exited 2 with its own message; it now exits 1 with the shared one. Exit 2 stays
  for a config that exists and cannot be read at all (permissions), which is not malformed.
- **A MISSING config is not malformed.** Language reads `en`, `review_tiers`, `slices` and `model_check` read as not
  declared, `profile` uses its default threshold, and `profile`, `fidelity`, `phase` and `converged` print the
  same stdout, stderr and exit code as 2.20.2 (AC-UX-02).
- The refusal message also covers a config whose bytes are not UTF-8 (`UnicodeDecodeError` is a `ValueError`):
  2.20.2 raised it as a traceback from the refusing consumers.
- AC-SM-06 (2.20.2) described the per-consumer postures; it now says the consumers refuse, and points here.

### Behavior change on upgrade

A project whose `uscha.config.json` is malformed now fails every engine command except `doctor` with exit 1 and
the message above (2.20.2: most commands ran and ignored the file). `doctor` is the one exception: it reports the
file as a failed check, keeps running the other checks and exits 1 (see "`doctor`: a malformed config is a
finding" below). Fix the file (the message gives the line and column), then re-run. `fidelity` on a malformed
config exits 1 where it exited 2.

### Limits

The refusal is for a file that is not JSON. A config that parses but has a wrong shape is still judged where it
always was (language and `review_tiers` shape checks, exit 2; `slices`, `model_check` and the QA-tool list
refuse naming the key). `doctor` does not refuse on a malformed config: it is the diagnostic tool, so it reports
the file as a failed check and runs everything that does not need the parsed config.

## `--json` on the read verbs (AC-UX-03..08, smoke T198)

Five read verbs lacked `--json`. Each now prints one JSON document (`indent=2`, `ensure_ascii=False`, as the other
verdict verbs), nothing else on stdout, with the exit code of its text mode; the text output is byte-identical to
2.20.2. Like `check-terminado`, `phase` and `rubric`, the documents carry no timestamp (they are verdicts over
recorded state, not dashboards).

| Verb | `--json` carries |
|---|---|
| `converged` | `repo`, `verdict` (`CONVERGED` / `NOT-CONVERGED`), `converged`, `reasons[]` |
| `oscillation` | `repo`, `tool`, `verdict` (`OSCILLATING` / `CLEAR` / `UNMEASURED`), `oscillating`, `detail` |
| `check-coverage` | `repo`, `verdict` (`OK` / `BELOW`), `coverage_pct`, `threshold`; or `verdict: UNMEASURED` and `reason` (exit 2) |
| `model-check` | `verdict` (`OK` / `FAIL` / `NOT-DECLARED` / `BLOCKED`), `from_adr`, `manifests`, `adrs`, `findings[]`, `advisories[]` |
| `facts --check` | `verdict` (`OK` / `DRIFT`), `files_checked`, `problems[]` (`file`, `line`, `claim`, `claimed`, `actual`) |

Skipped, with the reason:

- **`pr-gate`** already prints one JSON document and nothing else: there is no text mode to mirror, so no flag.
- **`cycle`** appends a marker line to `.uscha/profile.jsonl` and **`review-tier`** raises or lowers a tier: both
  write, neither is a read. They take no `--json` (T198 asserts the parser still refuses it).
- **`model-check --run`** runs TLC and records the result; **`facts` without `--check`** derives the facts file and
  `facts --write` rewrites claims. These are writes: `--json` with any of them is refused with exit 2 and a
  message, rather than printing JSON beside a write.

The subcommand tables of both language twins of `docs/uscha-claude-code-doc` gain a sentence on `--json` for the
five verbs (the facts gate is unchanged: no count moved).

### Behavior change on upgrade

None for a call without `--json`. `--json` was an unrecognised argument (exit 2) on these five verbs; it is now
accepted.

### Limits

`converged`'s `reasons[]` and `model-check`'s `findings[]` are the lines the text prints, split, not a new
taxonomy; a script keying on a reason's wording is keying on prose, as it would from the text.

## The `top` ladder is four states (AC-UX-09, AC-T-08 rewritten, smoke T137/T138/T198)

`TOP_STATES` declared `TRACED` and `TAGGED` and nothing could reach either: `cmd_top` assigns exactly
`UNMEASURED`, `MEASURED_PASS`, `MEASURED_FAIL` and `QUARANTINE`, and the always-zero `traced` count was already
a constant. They are removed instead of kept gray: from the ladder, the palette and the row hints of
`uscha_top.py` (both twins), from `counts` in `top --json`, from the docs (`docs/uscha-top/SPEC.md`,
`FIXTURES.md`, ADR-032 and ADR-035 carry dated amendments) and from the fixtures (the forced
`state-traced-tagged.json` and its two golden frames; the other frozen states lose the two zero keys).
AC-T-08, which pinned "those two rungs render gray", now pins the ladder that remains: the palette and the hints
are exactly the four states, and an UNMEASURED row renders gray, never the PASS green.

### Behavior change on upgrade

`top --json` output changes: `counts` no longer has `traced` and `tagged` (it is `measured_pass`,
`measured_fail`, `quarantine`, `unmeasured`, `total`), and the set of states an obligation can carry is four
where the contract listed six. A consumer that read either key reads `undefined`/absent; nothing could ever have
read a non-zero. The frames `uscha top` renders are unchanged for every state it could actually emit.

### Limits

The null `spec_pin` the removed fixture also exercised is still covered by `state-empty.json`. If a source that
can reach an intermediate rung is ever built (ADR-035 item 5), the rung comes back with it.

## Engine messages in English (AC-UX-10..12, smoke T200)

The kit's default language is English, but the engine printed a share of its messages in Spanish. Every
user-visible string the engine and the shipped scripts print is now English; structure, exit codes and JSON keys
do not move. About a hundred messages in `_qa_ledger_impl.py` (both twins) changed: the load and integrity refusals
(`is corrupt (invalid JSON: ...)`, `does NOT pass the integrity checksum`), the derived-phase evidence, the
convergence reasons (curation, CANDIDATE-DELTA, clean-room), the golden-required cap and `cap_source`
(`requirement (profile X)`, `requirement (config)`, `kit default`), the readiness acceptance line
(`acceptance measured: ...`), the simplicity, waste and pit-check flags, the spec-check and rubric blockers and
refusals, the secrets-gate key-container message, the golden-diff lines, and the `doctor` lines. Also English now:
the mirador data (`dashboard --json`: the phase label `Production`, the invariant names `Security`, `Domain`,
`Simplicity`, `Reuse`, `Golden`, `Effective tests`, `Gate integrity`, the status bits and the evidence receipts)
and `mirador.template.html` (labels, hints and the embedded sample), `workbench-doctor.sh`, and the statusline
tags (`progress n/a`, `narrated`).

The suite's summary lines changed with them: `RESULT: N ok · M fail`, `RESULT BASE: ...`, and
`ACCEPTANCE: n/m criteria measured green` followed by ` · UNMEASURED: AC-...` and ` · RED: AC-...` (it was
`RESULTADO`, `criterios medidos en verde`, `SIN MEDIR`, `ROJO`).

### Parsers (updated in the same change)

- `tools/release.py` reads the suite output through `suite_counts` and `suite_notes`. Both accept the English line
  AND the legacy Spanish one (`RESULTADO:`, `SIN MEDIR:`), so an older log or a checkout from before 2.21.0 still
  yields the same counts and the same "acceptance is not n/n" warning. The `__SUITE__` / `__ACC__` placeholder fill
  is unchanged.
- The engine's `test-run` parses no printed summary line: it runs the declared command and ingests what the run
  wrote (JUnit reports and sidecars), so there was no regex to migrate; AC-UX-11 pins that.
- The suite's own mini-suites and assertions read the new text; the equality halves of T198 compare the v2.20.2
  engine through a translation table for the derived-phase messages.
- CI workflows grep no suite line (they judge by exit code). Docs that quote a changed line were updated (the
  FIRST-USE pair, the devloop and discovery skills in both trees, README, ACCEPTANCE, ADR-001/002/053).
- History is left as written: older `CHANGELOG-*.md`, plans and the Spanish site pages keep the old lines.

### Behavior change on upgrade

Any script that matches the Spanish wording of an engine message, of the suite's summary lines, or of
`dashboard --json` labels (the phase label `Production` was `Produccion`, the invariant names above) must read the English
wording. Exit codes and JSON keys are unchanged. Input vocabulary is unchanged: the engine still recognises the
Spanish headings and spec prose it matched before (ADR experiment fields, out-of-scope and EARS keywords).

### Limits

- The scanner (`tests/_spanish_scan.py`) is a word list over printed-string literals, not language detection: a
  Spanish message made only of unlisted, unaccented words passes. Comments, docstrings and the Spanish test
  descriptions inside `smoke-engine.sh` are not scanned (only its summary and acceptance emitter lines are).
- One message stays Spanish on purpose: `falta evidencia medida de tests` (the derived phase of a repo with no
  test evidence). The human-approved `devloop-entry` golden pins it byte for byte (INV-GOLDEN-01: an agent may not
  re-approve it). The scanner allows it only while the golden still holds it. To finish: translate the string to
  `no measured test evidence` in the engine and the suite grep at T68, run
  `tests/golden/harness-devloop-entry.py`, and let a human approve the new `.received`.
- The words `terminado`/`TERMINADO` (the `check-terminado` verb and the ledger key) are product vocabulary and stay.

## `doctor`: a malformed config is a finding, and the hooks are run

Two owner decisions about the diagnostic tool (T201, AC-UX-20..26).

- **A config that is not JSON no longer silences `doctor`.** Every other command refuses on it (exit 1, one
  message); `doctor` is the exception. It reports the file as a failed check (`<file> invalid`, the JSON error with
  its line and column, the refusal's own wording), skips only the checks that need the parsed config (project,
  effective settings, language, the model-check and review-tiers advice), runs every other one (Python, git, engine,
  skills, installed-skill freshness, hooks, QA tools) and exits 1. Before this, `doctor` printed the refusal and ran
  no check, so the tool you reach for when something is wrong went blind on the first bad file.
- **`doctor` executes the hooks it finds registered.** The field bug behind it: a hook command with backslash paths
  made bash exit 127 and the guards were silently dead, while `doctor` said "registered" because it read the
  configuration and never ran the command. It now runs each guard the installer registers
  (`block-approved-writes.py`, `guard-pr-gate.py`), read from `settings.json` and, in a plugin install, from
  `hooks.json`, the way the host does (`bash -c`, Git Bash on Windows; `sh -c` elsewhere), with a PreToolUse `Read`
  call on stdin, from an empty temp directory, under a 20-second timeout. `hook <name>: runs (probe exit 0)` when it
  allows the call; `hook <name>: NOT RUNNABLE` (an ERROR, exit 1) when it exits non-zero, is not found, cannot start
  or times out, naming the exit code and the first stderr line; a hook that hangs is killed with everything it
  started, so `doctor` is back within the timeout. Doctor runs only a plain `[interpreter] <script>` whose script
  is a shipped guard under `~/.claude/hooks` or the kit's `hooks/`: both shipped guards allow a `Read` without
  touching anything (measured by AC-UX-26, which also pins that the probed guards are exactly the `*.py` files of
  `hooks/`), and a registered command with a shell operator, extra arguments (`python -c ...`), a relative path or
  a script elsewhere is reported `not probed` and never run, as is a command that names no guard. With no
  registered hook, and with a healthy config,
  `doctor`'s output is byte-identical to what it printed before this change (AC-UX-21).

## Documentation: progressive disclosure of the two longest documents

Nothing in the engine changed. Two documents that were loaded whole now load in parts, moved verbatim.

- **Kit README** (`uscha-kit/README.md`): 12,912 words -> 5,680. The 20 per-ADR feature sections (fast-path,
  golden coverage, spec-drift, operability, QA-tool readiness, witnessed evidence and reviews, review pace,
  parallel slices, project language, model-checked designs, human acts and the PR gate, evidence origin,
  clean-room, curation, oracle divergences, agent-origin markers, `corpus-run`, `smoke-ingest`, the profiler)
  moved, text untouched, into the new `uscha-kit/REFERENCE.md` (7,806 words), which ships in the same package.
  The README keeps what the kit is, install, configure, first use, the readiness KPI, the simplicity and
  rebuild gates, the subcommand table and the suite notes, plus a `Feature reference` section linking every
  moved heading. `REFERENCE.md` is claim-gated (`tools/facts-gated-files.txt`), and is linked from the root
  README, `SUPPORT.md` and `docs/adr/INDEX.md`.
- **Devloop skill** (`uscha-devloop/SKILL.md`): 1,075 lines -> 1,021. The two rare-phase sections (parallel slices,
  only with a `SLICES.md`; the optional rebuild test 5b) moved verbatim into `references/slices.md` and
  `references/rebuild-5b.md`, in both skill trees. Each leaves a stub with a `WHEN THIS APPLIES:` line (the exact
  trigger) and a `STOP and READ` instruction naming its file. Phases 7 (smoke) and 8 (retrospective) run on every
  change or every run, so they stay inline. The installer already copies the whole skill folder, so `references/`
  travels with the skill (measured by AC-DOC-03).
- Existing suite check AC-LG-07 follows the moved text: it looks for the project-language phrase in the README plus
  `REFERENCE.md`.
- New smoke block **T199**, AC-DOC-01..04: the two reference files exist in both trees and match, every stub names
  its trigger and its file and stays short, the installer carries `references/`, and every README link into
  `REFERENCE.md` resolves with no heading left in both pages.

## The Codex skills mirror is gone (AC-UX-30..35, AC-01 rewritten, smoke T202)

`uscha-kit/skills/` was a committed, byte-identical copy of `uscha-kit/.claude/skills/` (24 files, the engine and
its shim among them), kept only because the Codex manifest said `"skills": "./skills/"`. Codex resolves a plugin
component path by three rules and none of them bans a dot directory: it starts with `./`, it has no `..`
component, and it stays under the plugin root. The Claude manifest already pointed at `./.claude/skills/`; the
Codex one now does too, so there is one skill tree and the copy is deleted.

- **One tree.** `uscha-kit/.codex-plugin/plugin.json` says `"skills": "./.claude/skills/"`. `git rm -r uscha-kit/skills`.
  `npm pack` ships the same `.claude/skills` files it always shipped and no `uscha-kit/skills/` path.
- **The staged Codex layout is unchanged.** `install-uscha.py install --target codex` still stages
  `~/plugins/uscha/skills/<skill>` and writes the manifest there; `plugin_manifest()` now overrides `skills` to
  `"./skills/"` next to `version`, because the staged tree sits at `skills/`, not `.claude/skills/`. Every other
  field of the shipped manifest is copied as before. `--target claude|codex|all` behaves as in 2.20.2.
- **One runtime reader of the mirror, found in review and fixed.** `hooks/guard-pr-gate.py` (`engine_path()`) looked
  only at `<root>/skills/uscha-devloop/qa_ledger.py`. In the Claude plugin installed from the marketplace (source
  `./uscha-kit`, plugin root = kit root, the guard registered through `hooks/hooks.json`) that path no longer exists,
  so every ready-for-review `gh pr create` in a uscha project would have been refused fail-closed ("engine was not
  found"). It now tries `<root>/skills/` (installed and staged-Codex layouts) and then `<root>/.claude/skills/` (the
  plugin and the checkout). T203 measures both layouts and replays the old guard red (AC-UX-40..43). The sweep of
  every other shipped runtime file found no further reader of the mirror: the mirador scripts resolve the engine
  as a sibling skill, `uscha_top.py`, the installer and the engine's `_kit_root` already try both layouts, and
  `workbench-doctor.sh` and the plugin manifests read `.claude/skills`. The engine's root walk (`_kit_root`, the facts' skill inventory,
  `uscha_top.engine_path`, `doctor`'s install roots) keeps accepting both layouts, because an INSTALLED Codex
  plugin is laid out as `skills/` under the plugin root; only the checkout no longer carries a second copy.
- **Orientation blocks: 18 regions -> 9.** `tools/gen-skill-blocks.py` walks one tree; `tools/release.py` says 9;
  `--check` is green. Repo rule 11 and `AC-DC-01`, `AC-SK-01..02` say 9.
- **Suite.** The `diff -qr` drift check is gone (T202 measures the layout instead); `AC-01` now reads: the Codex
  manifest points at the canonical tree, that tree holds every skill's `SKILL.md`, and `uscha-kit/skills` does not
  exist. AC-SF-05 is now measured over a Codex layout the suite stages in a temp dir, and the
  other checks that compared the two copies (AC-PF-21, AC-SM-01 and -11, AC-GI-47, AC-MK-08, AC-TP-01..02,
  AC-DOC-01) read the one file or tree.
- **AC-UX-40..43 (T203).** (40) in the plugin layout (`hooks/` beside `.claude/skills/`, no `skills/`) the PR-gate
  guard locates the engine and allows a ready PR on a green gate; (41) the same in the staged Codex layout; (42) RED:
  the guard of commit 65955cc refuses in the plugin layout with "engine was not found" (UNMEASURED without git);
  (43) with the engine in neither tree the guard stays fail-closed.
- **AC-UX-30..35.** (30) no tracked file under `uscha-kit/skills/`; (31) the shipped manifest's `skills` passes the
  Codex path rules and the directory holds every `SKILL.md`; (32) the installer's staged manifest says `./skills/`,
  passes the same rules in the temp HOME and holds the skills, the rest of the manifest equal to the shipped one;
  (33) `npm pack --dry-run` lists the `.claude/skills` `SKILL.md` files and no `uscha-kit/skills/` path; (34) the
  generator's `TREES` is the one tree and `--check` is green; (35) the path rules reject what Codex rejects.
  30, 33 and 34 read git, npm and `tools/` and read UNMEASURED without them.

### Limits

No end-to-end Codex load was run: the manifest path is checked against the rules read in the Codex source, not by
starting Codex. Historical documents (ADRs, older changelogs, the ledger's recorded evidence paths) still name
`uscha-kit/skills/`; they describe what was true when they were written.

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
