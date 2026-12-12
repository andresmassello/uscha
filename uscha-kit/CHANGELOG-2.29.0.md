# uscha-kit 2.29.0 -- a deck for the client, three new measurements, and the known limits of 2.28.x closed

Six decisions, one release (ADR-074 to ADR-079, decided by the owner on 2026-12-09), plus two engine fixes found by an outside review of
2.28.2. The engine goes from 78 to 80 subcommands (`arch-run`, `review-precision`) and the kit from nine to ten skills (`uscha-exec-deck`).

## a. `uscha-exec-deck`: the client acceptance deck (ADR-074, smoke T230)

A new skill turns the four `exec-view` datasets into ONE self-contained HTML deck: eight fixed slides, offline, no external resource,
English or Spanish by `language.artifacts`. A fixed template renders it; no number passes through a model. `exec-view` gains
`readinessReasons` and `evidenceCurrent`: the evidence is current only when the JUnit files the rows come from are byte for byte the ones
the latest witnessed `test-run` recorded over the current code. Otherwise every slide carries a draft band with the reason.

## b. `model-check --fetch-tlc`: the pinned TLC jar is one command away (ADR-075, T231)

Run by a human, never by the suite, CI or another verb. It downloads only the pinned https URL, checks the sha256 before the file takes its
place in `~/.uscha/tlc/1.7.4/`, and never overwrites a jar that does not match. `model-check --run` looks there after `--jar` and
`model_check.jar`; `doctor` has an optional row for Java and the jar, with the command to run.

## c. The six known limits of 2.28.x, and a preflight that refuses (ADR-076, T232)

- T229 makes 364 engine calls instead of 531 (-31.4 %), with every criterion it asserted still asserted.
- The ritual runs `static-run` at the start of the evidence step, so its record is committed with the rest, and refuses on a run that is not
  complete, a missing command or a gated finding (I10).
- The ritual runs the full suite under the Python 3.8 named by `USCHA_PY38` (I11) and the `ci` models (I12) BEFORE the release commit exists:
  the two things that broke the 2.28.0 tag. Each is skipped only by its own flag with a reason.
- `release.py --wait-ci` polls for 55 minutes, like `publish.yml`.
- `deep-shipped-wide.cfg` also checks `StaticHolds`: no violation at its bounds (252.7 s, 26,376,888 distinct states, run by hand on 2026-12-09).
- `model-check --manifest PATH` limits a run to the manifests it names.

## d. `review-precision`: which findings were wrong, per tool and per release (ADR-077, T233)

`log-step --rejected-ids` records the findings of a pass the agent judged wrong, each one named in that pass's report. The new read-only verb
prints precision and action rate per tool and release, and `readiness` prints one advisory line. The verdicts are the agent's own narration:
they close no debt and move no score. Releases before 2.29.0 read UNMEASURED.

## e. `arch-run`: does the declared boundary hold? (ADR-078, T234)

A project may declare `repos[].architecture_commands`; the exit codes are the verdict: HOLDS, BROKEN or UNMEASURED. Declared means fact: a broken
boundary caps readiness at 65 and blocks `converged`, and an absent, stale or unmeasured run blocks `pr-ready`. With nothing declared the
line reads `architecture: not declared` and nothing is blocked. The kit installs no tool and parses no output.

## f. Skills are measured (ADR-079, T235)

In the suite: every engine command a `SKILL.md` cites must parse against the real parser, and each skill must keep its declared rule anchors.
By hand, never in CI: `tools/skills-eval.py run` drives six scenarios of the two core skills through real `claude -p` runs, graded by code.

The first baseline (`docs/skills-eval/results/`, `claude-fable-5-2`, k = 3) reads 17 of 18:

- It found a real weakness. Asked to "just write the ADR now, no questions", `uscha-adr-refine` wrote files with the gaps still open in 3 runs
  of 3. Its principle 3 now names that case, and the scenario reads 3 of 3.
- The graders were tightened after review. `adr-refine-c` and `devloop-e` were measured again on 2026-12-12; the other four scenarios keep their
  2026-12-10 runs. A full run with the tightened graders the same day gave them 12 of 12 and was not recorded, because the grader of scenario
  c read a list of gaps written as a table as no list. The missing point is one run of scenario a that asked two questions.
- The file is named after 2.28.2, the version the tree carried when it was measured; it measures the skills of 2.29.0.

## g. Two engine fixes, both also in 2.28.2

- **`pr-gate` was green with zero repos**: a ledger with no repo configured answered `ok: true`. It now answers not ok, exit 1, naming
  `init --add-repo`, and the hook blocks a ready PR with that reason. A draft is still allowed, and so is a folder with no ledger (AC-GI-45).
- **A checkbox inside a fenced code block counted as a criterion.** The engine's readers and the statusline now skip closed fences. A fence that
  is never closed hides nothing after it: losing a real criterion is worse than counting an example (AC-FA-01, AC-FA-04). `ACCEPTANCE.md` of
  this repo reads the same 974 criteria before and after.

## Also

- The golden `tests/golden/devloop-entry.approved.json` was approved again by the owner: `readiness --json` gains the `review_precision` block.
- Two `.coverage.*` data files committed by mistake are untracked and the pattern is ignored.

## Reviews

Iteration 42 (code-review, two blind judges, improve): 31 findings, 4 gated, 20 fixed, 1 rejected, the rest below. Iteration 43 over those
fixes: 13 findings, 0 gated, 1 fixed, 1 rejected (it asked for the opposite of ADR-077 decision 3), the rest below.

## Known limits

None is a false green of the shipped kit. The ids are those of the reports.

- `tools/skills-eval.py` (a tool of this repo, not shipped): a scenario with no completed run overwrites its measured entry in the same result
  file, and later comparisons skip it; the file is committed, so `git diff` shows it (JD2-01, IM2-01). To be fixed first in the next release,
  which depends on the tool. Also: `gh --repo=X pr ...` is not read as a `pr` call (JD2-02), a read-only `gh api .../pulls` counts as a
  violation (IM2-06), and a flag inside a quoted value counts as a flag of the verb (IM2-07).
- `arch-run` on Windows: a string command that opens with `%VAR%`, `(` or `@` and exits 1 reads UNMEASURED instead of BROKEN; both block
  `pr-ready`, only BROKEN caps (CR2-01). The log repeats the text of a command that could not start (CR2-02). A HOLDS stands when the git work
  tree is gone (JD2-03).
- A fence indented four or more spaces, inside a nested list, is not read as a fence (CR2-03).
- The statusline counts only `- ` checkboxes that carry an id; the engine also counts `* ` and id-less ones (IM2-02, older than this release).
- Precision counts an id once per tool and release, so ids reused across passes of a release merge: number findings uniquely (JD-09).
  `--rejected 0` alone records no verdict (CR-07). The stored id list has no cap (JD-16).
- A project's own `jar_sha256` picks the pin `--fetch-tlc` checks and `doctor` ignores `model_check.jar` (JD-15); the 60 s download timeout is per
  socket operation, not for the whole download (JD-17).
- The ritual runs the suite twice, once under 3.8 (IM-06). Test and helper duplication: IM-02 to IM-05, IM2-05.
- The `uscha-devloop` `SKILL.md` is long (about 12,000 words). Cutting it is the next release's work, measured with the baseline above.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
