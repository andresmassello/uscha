---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - docs/one-code-change/models/models.json
model: required
model_manifest: docs/one-code-change/models/models.json
---
# ADR-083: The seal, the merge gate and the static dimension answer "did the code change since?" with one definition

## Status: Accepted and implemented in 2.30.0 -- decided by the owner on 2026-12-13.

The criteria `AC-OC-01..10` are in `ACCEPTANCE.md`; none is measured yet.

## Context

Measured on clean clones of the last two published versions:

| Command | 2.28.2 | 2.29.0 |
|---|---|---|
| `check-terminado` | SEALED | not sealed |
| `pr-gate` | red | red |
| `readiness` | 38 | 49 |

1. **`pr-gate` is red after every release.** The completion floor (ADR-070) compares the reviewed tree with the tree now through `_qf_moved`. It
   excuses the version values the ritual wrote (`release-bump`). The convergence anchor (ADR-056 R2') compares through `_review_moved`, which knows
   no such excuse. It also never recorded new non-source files that were untracked at review time, so committing them reads as a change: on
   2.29.0, 8 files beyond the 17 of the bump. The floor's stamp holds those 8.
2. **`readiness` reads the static run through a third comparison** (`_src_moved`, in `_static_current_runs`). On 2.28.2 it prints "no witnessed
   static run" beside the floor's own `static pass`: again the version bump.
3. **The 2.29.0 seal depends on the machine.** Two coverage data files, committed by mistake in 1.90.0, were removed from git with
   `git rm --cached` before the last reviews and stayed on disk. The stamp recorded their disk content instead of the removal. With the two ignored
   files present the tree is SEALED; without them it is not. Both answers were reproduced in one clone by adding and deleting the files.
4. **A low score beside a seal has no explanation.** Both versions score coverage 0.0 because the last `test-run` did not write
   `reports/coverage.xml`. That is correct, and nothing says why the same tree is sealed.

Options: A) teach each comparison the release excuse; B) make the floor's comparison the only one for "the code now against what a pass saw";
C) document the difference. A keeps three definitions that will diverge again. C leaves a red that people learn to ignore.

## Decision

Option B, in four parts.

1. **One comparison.** These four sites answer from the pass's `floor_tree` through `_qf_moved`: the anchor, ADR-062's SameTool, the scope handed to
   the next review (`_assign_scope`; it must name every file SameTool will ask for), and the static run's currency in `readiness`.
   A path the review counts and the floor does not call code keeps today's comparison, so nothing leaves the gate. So does a path the floor
   cannot see move: one with no file on disk at the pass that the pass did not see removed (a submodule pointer, a file deleted without git).
   `ISSUES-DEFERRED.md` keeps its own check. A slice is judged at its tip commit, not on disk, so it keeps today's comparison; so does a step
   carried from a slice, which has no `floor_tree`.
2. **A review that saw a removal recorded a removal.** The stamp marks a path that the commit has and the index no longer has (`removed`). Later:
   still out of git and absent from disk is NO change; tracked again is a change, whatever its bytes; present on disk but out of git compares by
   content as today. No `.gitignore` rule is read for this, so an ignore rule can never excuse a deletion.
   Two rules the model asked for, accepted by the owner on 2026-12-13:
   - **Left git after the pass.** A path that was in git at the pass and is out of git now is a change, whatever is on disk. A path the pass
     already saw removed or deleted is exempt. Without this rule, decision 1 would turn `pr-gate` green over `git rm --cached` made after the review.
   - **Staged at the pass.** The stamp also marks a path that the index has and the commit does not (`added`). Without it, a file staged with
     `git add -f`, reviewed and then unstaged reads green on the machine and red in a clone.
   A new stamp always writes both keys, empty lists included: an absent key means an old record, never "nothing removed".
3. **`readiness` explains itself.** When the completion floor holds and the verdict is not READY, one line says that the score is not the seal and
   names the dimensions that lower it. No score, cap or exit code changes.
4. **Old records get no benefit of the doubt.** A review without `floor_tree`, or whose `floor_tree` lacks the two marks, is read at every site as
   2.29.0 reads it: the seal through the floor, the other sites through today's comparison. Reading a markless stamp through the one comparison at
   `pr-gate` would turn it green over a removal made after the pass. The 2.29.0 ledger therefore stays unsealed in a clean clone and red at
   `pr-gate`.

Out of these rules: the gated-finding debt (it compares two reviews with each other, never with the tree now) and the currency of test reports
(stricter, and the ritual runs the suite after the bump).

## What must never pass

- A source edit, however small, made after the last pass, alone or together with a version bump.
- A file removed from git AFTER the last pass, whether or not an ignore rule hides it or a copy stays on disk.
- A file whose removal the pass saw and that came back to git.
- A path outside the recorded release, or inside it with other bytes than the ritual wrote.

Each is a RED case first, and a tooth of the model.

## Model

`docs/one-code-change/models/OneCodeChange.tla`, written before the code. State: per path, its content in git and on disk; what each pass recorded;
the release record. Actions: edit, commit, untrack, re-add, delete from disk, bump, review, read in the work tree, read in a clean clone.
Properties: `NoUnseenChange` (no gate is green over code the last pass did not see), `OneAnswer` (seal, merge gate and static agree on "changed") and
`CloneAgrees` (a clean clone of a committed tree answers what the machine answers). One vacuity config per property and one tooth per item above.

## Consequences

+ `pr-gate` can be green after a release, so its red means something again.
+ A clean clone and the release machine give the same answer when both use the same end-of-line settings (the floor hashes the bytes on disk).
+ The anchor gets wider: over the 1,283 tracked files of 2.29.0 the review counts 804 and the floor counts those 804 plus 28 more (mostly `.txt`).
- A file that left git, is ignored, and is written again by a tool after the pass reads as changed on that machine and not in a clone. It errs on the
  safe side; the limit is pinned by `ci-limit-ignored-copy-rewritten.cfg`.
- The bump excuse also covers a copy of a version file that left git, for the recorded version value alone.
- An untracked report under `reports/` that no parser read (another tool's, or one an older `static_reports` left) is code, so `readiness` now reads
  the static run as stale over it. The seal already did. One more `static-run` settles it while the file keeps its bytes; a file whose bytes change
  in every run never settles and has to be ignored in git, declared, or no longer written. The owner accepted this on 2026-12-13; AC-SR-10 and
  AC-SR-48 (ADR-073) were amended to say it.
- An edit to one of those 28 now asks for another review at `pr-gate`. The seal already asked for it.
- This is the control that decides completion: the model and the RED cases are the price.

## Out of scope

- Re-sealing 2.28.2 or 2.29.0, or editing their ledgers.
- Measuring coverage in every release (a separate decision).
