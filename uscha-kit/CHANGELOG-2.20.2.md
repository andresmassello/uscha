# uscha-kit 2.20.2 -- the round trip reads an oracle child the machine could not run as UNMEASURED, and twelve simplifications from the second audit

A measurement-integrity patch in the engine plus simplifications from a second audit. No new subcommand. A
healthy `bench-roundtrip` run prints and records exactly what 2.20.1 did; the other user-visible changes are
listed in their sections below (two additive `test_runs` fields, a BOM'd config read alike everywhere, the
installed Codex manifest text, AC-05 covering `docs/*.md`).

## What changed

- **`bench-roundtrip` tells a fault of the machine from a miss of the program.** The behaviour footing runs each
  tagged withheld-oracle case as a child process (`_run_oracle_case`). A child that could not start (`OSError`),
  timed out (`_BOOTSTRAP_CASE_TIMEOUT`) or died with Windows STATUS_DLL_INIT_FAILED (exit 3221225794, or -1073741502
  signed) was counted as `ok: False` -- a behaviour miss -- so a loaded machine could turn the pinned mean 0.815
  into 0.498 (the red recorded in `CHANGELOG-2.18.1.md`, "A red that was not this change"). The round trip now
  classifies those three outcomes as an infrastructure fault (`_rt_infra_fault`) and runs the case once more
  (`_rt_run_case`, bounded: two runs at most). If the case still cannot be started or dies with the DLL code,
  the compilation's `behaviour` is the existing word `UNMEASURED` instead of a lower count, its per-node
  `behaviour` is `null`, and its recoverability rests on static footing alone. **A case that times out on both
  runs is NOT a fault**: the committed bench has a compiled implementation that really hangs
  (`scheduler/c-haiku`, case `zero-duration`, never returns), every pinned number already counts it as a miss, and
  reading it as UNMEASURED would have moved a healthy run. A first timeout that the retry clears is absorbed.
- **The faults are counted, and only when there are any.** A compilation carries `behaviour_infra_faults` (the
  number of cases the machine could not run) and the aggregate carries the total, both emitted ONLY when
  non-zero. That is the design choice that keeps a healthy run byte-identical: no key, no new line in the
  rendered report, no change in the human-readable output. When there are faults the report's aggregate line and
  the console say so and call the aggregate not comparable with a healthy run. The alternative -- excluding the
  faulted compilation from the means -- would have changed which compilations an entry averages and left the
  entry's own `recoverability_mean` describing fewer compilations than it lists; static-only plus an explicit
  count keeps the shape and puts the doubt next to the number.
- **The suite reads such a run as UNMEASURED, not red.** When this interpreter's `bench-roundtrip` aggregate or the
  Python 3.8 rerun carries `behaviour_infra_faults`, AC-RT-03 -- and AC-RT-02 and AC-RT-04, which read the same
  measurement -- are written as `null` in their sidecar, which the acceptance emitter already reports as a
  `<skipped>` testcase (UNMEASURED) with a reason naming the fault. The AC-RT-03 decision moved to
  `tests/_harness.rt03_decide` so its outcomes can be driven by a test; with zero faults a moved mean is RED
  exactly as before.
- **`bootstrap-oracle` is untouched.** It still reports a timeout as a failed case, its verdict is `ORACLE RED`
  and its exit code is 1. That command gates a compilation; only the advisory round trip changed.

## Behavior changes on upgrade

None for a healthy run: `bench-roundtrip --json` on the committed bench is byte-identical to the 2.20.1 engine's
(AC-RT-09, 102,651 bytes). A run with an unrunnable oracle child now prints `behaviour: "UNMEASURED"` and
`behaviour_infra_faults` where 2.20.1 printed a low count.

## Honest limits

- A timeout cannot be told from a loaded machine, and a genuine hang cannot be told from a timeout: the retry
  resolves only a timeout that does not repeat. A machine loaded enough to time the same case out twice still
  reads a miss there, as in 2.20.1. The two child failures with no such ambiguity (cannot start, the DLL code)
  are the ones that become UNMEASURED. A healthy run now also pays the retry for the one real hang (about 15 s
  more per `bench-roundtrip` over the committed bench).
- One retry is a bound, not a cure: a machine that keeps refusing to start (or to initialise) the child for both
  runs yields UNMEASURED, which is the honest result, but it also means the pinned criteria cannot be measured in
  that run.
- A compilation with any unrunnable case withdraws its whole behaviour footing rather than counting the cases that
  did run; a partial count would be a low number that looks like a measurement. The entry's mean and the
  aggregate then mix static-only compilations with measured ones -- the count of faults is the flag.
- The faults are injected (`subprocess.run` patched in-process, T193); no real machine load was used. The
  classification is read off the result `_run_oracle_case` already returns (`got`, `error`), so a `.js`
  implementation with no `node` on PATH (`unmeasured: true`, a different, pre-existing path) is not part of this
  change and still counts as a miss in the round trip.

## Simplifications (from a simplicity audit; AC-SM-01..04, smoke T194)

Four small removals of duplicated or dead code. No engine verdict changes.

- **A name defined twice.** `_sha256_file` was defined twice in `_qa_ledger_impl.py`, byte-identical, and the
  second silently won. The second copy is gone. T194 parses both engine twins with `ast` and refuses any
  top-level function or class defined more than once; it flags the v2.20.1 engine. `_mk_sha256_file` stays: it
  raises on error and this one returns `None`.
- **A dead helper and an ADR that promised it.** `_ir_node_id` had no caller anywhere (engine, tests, tools,
  skills). It is removed. ADR-015 option B said an ID-less node would get `NODE-sha256(...)[:12]`; `_extract_ir`
  never emitted one (an untypeable line goes to `untyped[]`). ADR-015 keeps its text and gains a dated amendment
  saying so and naming what ships: native ids, file names, `CUR-` hashes, `untyped[]`.
- **Twin advice functions.** `_lock_ignore_advice` and `_profile_ignore_advice` were the same
  `git check-ignore -q` probe. Both now call one `_ignore_advice(path, is_dir, probe, title, detail)`. Their
  output is unchanged: T194 compares both with the v2.20.1 engine for ignored, not ignored and not a git repo.
- **Installer manifest drift.** `plugin_manifest()` in `install-uscha.py` hard-coded a copy of the Codex
  manifest whose `longDescription` had lost the status skill. It now reads the shipped
  `.codex-plugin/plugin.json`; the one declared override is `version`, taken from `VERSION`. T194 asserts the
  produced manifest equals the shipped one apart from that.

### Behavior change on upgrade

The installed Codex `plugin.json` text changes: `longDescription` now names the status skill, and
`description` gains the shipped sentence "Includes npm/npx router." The installed file is rewritten by the next
`install-uscha` run; nothing else reads those two strings.

### Limits

AC-SM-01's RED half and AC-SM-03's byte comparison need the `v2.20.1` tag in git: from an extracted kit they
read UNMEASURED (the not-ignored advice texts are still asserted). The duplicate-name check covers top-level
`def`/`class` only, not names assigned twice or defined inside `if` blocks.

## One config reader (from a simplicity audit; AC-SM-05..08, smoke T195)

`uscha.config.json` was opened and parsed at eight separate sites with three error postures and two encodings.
There is now one reader, `_live_doc(path)`: it decodes `utf-8-sig`, parses once, and keeps the result for the
length of ONE command (`_main_run` opens the memo, the end of the command drops it). Each consumer keeps its
own posture on malformed JSON and its own message: the test command and `qa_tools_external` refuse (the
refusal goes through `_live_doc_refusing`, which shares `_load`'s message and integrity check), `slices` and
`fidelity` refuse in their own words, language, `review_tiers`, `slices` declared and `model_check` read it as
"not declared". Making the postures uniform is a separate decision.

`_TIERS_LIVE`, a process-lifetime cache of the validated `review_tiers`, is gone: it answered a second command
in the same process from the file as it was at the first. `main()` no longer parses the config on every call
only to validate `language` and throw the result away; that validation shares the command's single read.
`doctor` opened the file six times; it opens it once.

### Behavior change on upgrade

A config saved with a UTF-8 BOM (Notepad, PowerShell 5.1) reads the same as one without, in every consumer.
On 2.20.1 `fidelity` accepted it, `test-run` and `qa-tools-check` refused it, and language, `review_tiers`
and `slices` silently read it as absent. Nothing else changes: every message and exit code for a missing,
well-formed or malformed config is the one 2.20.1 printed (T195 compares them with the v2.20.1 engine).

### Limits

`init --config` and `init --add-repo` still read the file themselves as plain UTF-8, so a BOM'd config is
still refused there while every other command now accepts it (`init` freezes it into the ledger; the add-repo
write clears the memo). `profile` also reads its wait threshold through the shared reader; T195 does not list it
among the consumers it compares. `doctor` no longer loads the config as if it were a ledger, so it no longer
sets the engine's last-ledger path to the config file; nothing after that point read it. The two locators stay two: `_live_project_config` skips the kit's own
reference config and `_config_beside_ledger` (fidelity, `--config` as given) does not, so merging them would
change which file a project that points `--config` at the reference reads. T195's RED half needs the
`v2.20.1` tag in git: from an extracted kit it reads UNMEASURED.

## Test harness

- `uscha-kit/tests/smoke-engine.sh`: the runner helpers that were copied AST-identically into many
  heredocs (`sh`, `eng`, `run`, `q`, `ledger`; about 70 copies in 11 shapes) now live once in
  `_harness.py` (`run_in`, `run_in_utf8`, `run_in_text`, `run_engine`, `run_engine_text`, `run_py`,
  `run_q`, `run_q_prof`, `read_ledger`). Each block binds its own engine path / env / cwd with a
  one-line lambda, so call sites are untouched. Helpers whose AST differs were left alone (1.95.0
  lesson). No criterion added or removed; test-only.

## Twins gate widened to `docs/*.md`

AC-05 claimed every published ES document under `docs/` has its `-EN` twin, but the suite's
`doc_twins()` only listed top-level `docs/*.html`, so `docs/casos-reales.md` had no twin and
nothing noticed. The instrument now pairs top-level `docs/*.md` the same way (`X.md` <->
`X-EN.md`); subfolders are not covered, and the claim now says so. One named exemption,
`docs/CROSS-PLATFORM.md` (English-only audit, no ES original), is stated in AC-05. Added
`docs/casos-reales-EN.md` and the twin cross-links.

## Four more simplifications (AC-SM-09..12, smoke T196)

- **`test-run` records the jobs mode.** Every `test_runs` record now also stores `env_jobs` (the `USCHA_JOBS`
  the run saw, or `default`) and `cores` (`os.cpu_count()`), so a `wall_ms` can be compared with another run on
  the same machine; the repo's suite-time claim (17.7 min serial -> 7.5 min, measured once in 2.8.0) could not be
  checked because the record did not say how it ran. Additive: older records carry neither field, load as
  before, and are not rewritten. The field names are generic; `USCHA_JOBS` is the suite's switch.
- **One memo layer.** `_tree_stamp` and `_review_stamp` hand-rolled a copy of the per-command read memo with
  different rules; both now go through `_scope_memo` (new `keep_none=False`: a "git cannot say" answer is asked
  again, as before). The one behavior change is the intended one: `_NO_MEMO`, which `test-run` raises so its
  before/after comparison reads the disk, now also disables the stamps (only `test-run` and the suite probes
  set it). Git processes and directory listings of `readiness`, `dashboard`, `phase`, `check-terminado` and
  `pr-gate` are identical to 2.20.1 (T196 compares them with the tag); output is byte-identical.
- **`_oracle_hash` is gone.** It was a one-line alias of `_sha256_file`; `lang-compare` calls `_sha256_file`
  on the arm's `oracle/ORACLE.json` directly, with the same refusals.
- **Repo rule 9 is a paragraph.** `CLAUDE.md` re-narrated the invariants I1-I8 that `tools/release.py` enforces
  and prints when it refuses; the rule now says what to do and points at the script's docstring. Three details
  that lived only in the prose moved into that docstring (a dirty tree is not an I1 refusal and the local tag
  re-point; the branch-3 / tag-6 smoke cells and `publish.yml` selecting the tag's run by `head_branch`; the
  `HEAD:main` push). The gated-claims explanation now points at `tools/facts-gated-files.txt`, whose header
  carries it; the `readiness_history` and session-start `uscha-status` sentences were kept.

### Limits

`env_jobs` reads `USCHA_JOBS` for any repo, whether or not its test command honors it. Process-lifetime caches
that remain are keyed by immutable git objects (`_TREE_CACHE`, `_DIFF_CACHE`) or compiled globs (`_GLOB_CACHE`);
none holds a live, editable file. T196's comparisons with the v2.20.1 engine read UNMEASURED without the tag in
git.

## Repo tools (AC-SM-20..24, smoke T197)

Two simplifications of the repo-root `tools/`. Neither tool ships in the kit; no engine verdict changes.

- **One module under the two bench arms.** `bench-compile-claude.py` and `bench-compile-codex.py` carried about
  450 identical lines. The eight functions that are byte-identical (or differ only in a docstring) now live once
  in `tools/_bench_common.py`: `_sha256_bytes`, `_read_text`, `_write_lf`, `ir_node_ids`, `render_prompt`,
  `output_schema`, `oracle_strings`, `leaks`, plus `load_engine` behind each arm's `_engine()`. Each arm puts its
  own directory on `sys.path` before importing it, so the suite's load-by-path (`importlib`) keeps working from
  any working directory. Both arms keep their CLI, `--help`, output files, printed lines and exit codes:
  `--help` and `--dry-run` were compared byte for byte (run-stamp normalised) before and after, and an `ast`
  comparison shows every remaining function unchanged. Net: 1686 lines in the two arms become 1376 plus 171 in the
  common module. The Codex arm's three docstrings that differed from the Claude arm's wording are now the Claude
  arm's.
- **`ledger-pace.py` is tested.** It was cited by ADR-062 as its measurement instrument and nothing ran it. T197
  builds a fixture ledger in a temp directory and asserts the numbers worked out by hand (sessions, QA yield,
  test median / p90, escapes, telemetry), proves the checks go red on temp copies with a function removed, a
  counter changed and the session gap widened, and that a run writes nothing. It is not folded into `profile`.

### Limits

T197 reads the tools at the repo root: from an extracted kit it reads UNMEASURED. AC-SM-24 compares the prompt
the two arms render, not what either model CLI does with it; the CLIs are not run.

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
