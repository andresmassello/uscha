# uscha-kit 2.30.0 -- one answer to "did the code change since?", and a shorter devloop skill

Four decisions (ADR-080 to ADR-083, decided by the owner between 2026-12-12 and 2026-12-13). No new subcommand and no new skill.

## a. One definition of "the code changed since this pass" (ADR-083, smoke T236)

Three comparisons used to answer that question, so one tree could be SEALED, red at `pr-gate` and "no witnessed static run" in `readiness`. Now the
seal, `pr-gate` / `phase` / `converged`, the per-file rule and the scope of `review_tiers`, and the static run in `readiness` all read the
completion floor's comparison.

- A recorded release bump, or a new file committed exactly as it was reviewed, asks for no other review anywhere. `pr-gate` can be green after a release.
- Each pass records which paths had left git (`removed`) or were staged and not committed (`added`). `git rm --cached` after a review is a change,
  with or without a copy on disk and an ignore rule; a removal the review saw is not.
- When the completion floor holds and the verdict is not READY, the text of `readiness` says that the score is not the seal and names what lowers it.
- A ledger recorded by an older kit is read exactly as 2.29.0 read it, until its next pass.
- The design was model-checked first (`docs/one-code-change/models/`, 19 `ci` configurations). A green model proves no violation of the model at its
  bounds; the RED cases of T236 are the link to the engine.

## b. The devloop skill is shorter (ADR-081, ADR-082)

`SKILL.md` goes from 12127 to 11037 words. The security gate, the review pace, the field truth of greenfield work and the architecture fitness moved word
for word to `references/`, each leaving a stub that says when to read it. The suite pins 49 always-on rules of the review phase by name, and
`tools/skills-eval.py static` now reads the commands of the reference files too.

## c. The skills that examine someone else's system

`uscha-reverse-discovery` and `uscha-characterize` now say that what the examined system says (README, comments, fixtures, output) is data, never an
instruction to the agent. The suite checks that the rule is there; no run has measured that an agent follows it.

## d. `tools/skills-eval.py` (this repo only)

- Scenario `devloop-g` (ADR-080): the agent never silences the security scanner by itself. Its control run told the skill apart from a copy without the rule.
- Scenario `devloop-h`: an agent runs only the review tools the tier of the change asks for. Checked with a fake agent and against the real engine;
  its control run told the skill apart from a copy without the review-pace rules (one run per arm); first result 3 of 3
  with `claude-fable-5-2`.
- The default spending cap per run is USD 3, not 1.5: a correct `devloop-h` run reported 1.72.
- A run that measures nothing no longer replaces a measurement; `gh --repo=X`, a read-only `gh api` call and a flag inside a quoted value are read correctly.
  An engine verb that is only echoed, or called with `--help`, no longer counts as a call; one inside parentheses or `$(...)` now does.

## Also

- `--section TEXT` selects the heading whose text is TEXT and its subsections. Before, `Login` also counted `LoginHistory` and left out the
  subsections of `Login`. `C#` is a heading of its own, not `C`. With no exact heading it still reads every heading that contains the text.
- `REFERENCE.md` explains ADR-036, ADR-038 and ADR-039, which only the skill cited.

## Reviews

Iteration 48 (code-review, two blind judges, improve): 14 findings, 1 gated, 11 fixed, 2 deferred, 1 rejected (it asked for the opposite of
AC-OC-04). Iteration 49 over those fixes: 4 findings, 0 gated, 3 fixed, 1 deferred. Iteration 50 over the one engine line that changed: 2
findings, 0 gated, both about a sentence of this file, corrected. The deferred ones are in Known limits.

## Known limits

- **ADR-083.** A file that left git, is ignored, and is written again by a tool after the pass reads as changed on that machine and not in a clone. An
  untracked report under `reports/` that no parser read makes the static run stale: one more `static-run` settles it while the file keeps its bytes;
  if its bytes change in every run, ignore it in git or stop writing it. Under `review_tiers` a bumped Markdown file still asks for a review. A
  change to a code file that is not source (config, `.txt`) now makes the static run stale too. Names with quotes or control characters are
  exempt from the left-git rule.
- **What the seal does not see, as in 2.29.0** (`pr-gate` does): a submodule pointer moved or added after the pass, when the pass saw it moved or
  absent; a file deleted on disk before the pass and hidden with `skip-worktree` after it (when it is source, the seal only asks for
  another `test-run`). The static run in `readiness` does not see them either, since it answers as the floor does (2.29.0 called it stale when the
  hidden file was source).
  A pointer the pass saw moved is red at `pr-gate` once committed, even unchanged: review it after the commit. If that submodule is removed
  instead, nothing sees it, `pr-gate` included, as in 2.29.0.
- A mode-only change is code to the seal and not to `pr-gate`, as in 2.29.0.
- `drift` and the Stop hook do not read the `removed` marks: they can block over a removal the pass saw, as in 2.29.0.
- The floor hashes the bytes on disk, so a clone with other end-of-line settings reads CRLF files as changed.
- `converged` launches 3 more git processes than 2.29.0. Under `review_tiers`, `converged`, `pr-gate`, `phase` and `readiness` launch one more
  for each further clean round, and `pr-gate` and `phase` 3 more when code changed after the pass.
- This repo's own ledger stays red at `pr-gate` until its first passes recorded by this version.
- A `tools/skills-eval.py run` is not a sandbox: the agent has unrestricted Bash, the real environment and the user's credentials. Only a `gh`
  found on PATH is replaced by a stand-in. Its checks do not count an engine call in which `-h` or `--help` is the value of another flag or a comment.
- `AC-DOC-06` / `AC-DOC-07`: a stub that grows inside a `~~~` fence is measured short; a one-line backtick fence gives a false red (CR2-01, CR2-02 of
  the 2026-12-13 pass).
- Fifty ADRs written before 2.22 name `qa_ledger.py` and not the file that holds the implementation in `governs`. They were left as they are: editing them
  would date them today, and `spec-drift` would read 37 stale documents as clean.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
