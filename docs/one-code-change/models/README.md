# Model check of ADR-083 (one definition of changed code) -- input for its implementation

A TLA+ model of `../../adr/ADR-083-one-definition-of-changed-code.md`, written before any engine code (repo rule 12). It is a design artifact: nothing
here ships and nothing here is a claim about the engine (repo rule 2). **A green config proves no violation OF THE MODEL at its bounds -- not that the
engine is correct.** Each tooth becomes a RED case in the suite; until those cases exist, `python tools/model-check.py check` reports each replayed
`AC-OC` id as not measured.

## The shape

- **Two paths.** `src` is a source file with a version value. `data` has no source extension, may be hidden by a committed ignore rule and may sit in git
  by mistake. Per path: the content in HEAD, whether the index has it, the content on disk.
- **Actions**: edit, delete, untrack (the copy stays on disk), add back, commit one path, bump (the ritual writes the version value and records the bytes),
  review.
- **What the engine records** (`rec`, `rel`) is kept apart from **what truly happened** (`saw`, `rit`). The reads use only the first; `NoUnseenChange` uses
  only the second. That is what lets a tooth break.
- **Reads** are functions of the state: the seal, the merge gate and the static dimension, each in the work tree and in a clean clone.

## Properties

| Property | Says |
|---|---|
| `NoUnseenChange` | no read is green when the code there differs from what the last pass truly saw, apart from the recorded bump's version value |
| `OneAnswer` | the three reads agree |
| `CloneAgrees` | with everything committed, a clean clone answers what the work tree answers |

The bump exemption of `NoUnseenChange` also covers a copy that is out of git. The first deep run broke a stricter wording: the pass sees `src` removed,
`src` is added back, the ritual bumps it, and it leaves git again. The copy on disk differs by the recorded version value alone and reads green. The
property now allows that; the other choice is to excuse a bump only for a path that is in git.

`OneAnswerAfterRelease` and `OneAnswerAfterNewFile` are `OneAnswer` at the two moments the ADR measured. They follow from it and exist for the teeth.

## Two rules the model added to the ADR

The first ADR text did not state them and the shipped config needs them. The owner accepted both on 2026-12-13 and they are now in decision 2. Each is a
switch with its own tooth.

1. **`LeftGitRule`: a path that was in git at the pass and is out of git now is a change, whatever is on disk.** Decision 2 covers only a path the pass
   saw removed. For any other path the content comparison finds the same bytes on disk and reads green. Trace: review, `git rm --cached`. "What must
   never pass", item 2, forbids it.
2. **`AddedMark`: the stamp also marks a path the index had and the commit did not.** Trace: a new ignored file is added with `git add -f`, reviewed, then
   taken out of the index. The work tree reads green, `git status` prints nothing, and the clone reads red.

## The precondition of `CloneAgrees`

1. `git status` prints nothing.
2. An ignored copy the pass listed still holds the bytes the pass saw.

Point 1 alone is not enough, and `ci-limit-ignored-copy-rewritten` shows it: the pass sees a removal, it is committed, and then a tool writes the ignored
file on disk again. The work tree reads red and the clone green. Nothing unseen passes, but the answer depends on the machine, and a coverage data
file is exactly the kind of file that a tool writes again.

## Configs

Measured with TLC 1.7.4 on 2026-12-13 through `python tools/model-check.py run --tier ci` (`ci`) and by hand with 4 workers (`deep`). Seconds include
the start of the JVM.

| Config | Tier | Expect | Switched off | Replays | Seconds |
|---|---|---|---|---|---|
| `ci-shipped` (471,744 distinct states) | ci | no-error | -- | -- | 6.2 |
| `deep-shipped` (4,595,400 distinct states) | deep | no-error | -- (both paths may leave git) | -- | 85 |
| `ci-vacuity-no-comparison` | ci | violated: NoUnseenChange | the comparison itself | -- | 0.9 |
| `ci-vacuity-merge-gate-apart` | ci | violated: OneAnswer | the merge gate's share in the one comparison | -- | 0.9 |
| `ci-vacuity-no-removed-mark` | ci | violated: CloneAgrees | decision 2 and the two rules above | -- | 0.9 |
| `ci-limit-ignored-copy-rewritten` | ci | violated: CloneAgreesAnyCopy | point 2 of the precondition | -- | 1.0 |
| `ci-reachable-green-after-bump` | ci | violated: NeverGreenAfterBump | (reachability control) | -- | 1.0 |
| `ci-reachable-green-after-seen-removal` | ci | violated: NeverGreenAfterSeenRemoval | (reachability control) | -- | 0.9 |
| `ci-reachable-green-after-new-file` | ci | violated: NeverGreenAfterNewFileCommitted | (reachability control) | -- | 0.9 |
| `tooth-edit-excused-as-bump` | ci | violated: NoUnseenChange | the excuse covers a version value only | AC-OC-03 (1) | 1.0 |
| `tooth-removal-after-pass-unnoticed` | ci | violated: NoUnseenChange | `LeftGitRule` | AC-OC-03 (2) | 1.0 |
| `tooth-staged-file-left-git` | ci | violated: CloneAgrees | `AddedMark` | AC-OC-03 (2) | 0.9 |
| `tooth-seen-removal-came-back` | ci | violated: NoUnseenChange | a marked path back in git is a change | AC-OC-03 (3) | 0.9 |
| `tooth-bump-path-other-bytes` | ci | violated: NoUnseenChange | the excuse covers only the recorded bytes | AC-OC-03 (4) | 0.9 |
| `tooth-bump-path-not-recorded` | ci | violated: NoUnseenChange | the excuse covers only a recorded path | AC-OC-03 (4) | 1.0 |
| `tooth-merge-gate-red-after-release` | ci | violated: OneAnswerAfterRelease | the merge gate's share in the one comparison | AC-OC-01 | 1.0 |
| `tooth-merge-gate-red-after-new-file` | ci | violated: OneAnswerAfterNewFile | the same | AC-OC-02 | 1.1 |
| `tooth-static-stale-after-release` | ci | violated: OneAnswerAfterRelease | the static dimension's share in the one comparison | AC-OC-05 | 1.0 |
| `tooth-today-three-answers` | ci | violated: OneAnswer | decisions 1 and 2 and the two rules: the engine as of 2.29.0 | AC-OC-05 | 1.0 |
| `tooth-today-clone-disagrees` | ci | violated: CloneAgrees | the same | AC-OC-04 | 1.1 |

In the shipped config the three reads are the same function, so `OneAnswer` holds by construction. Its value is in the configs that break it.

## Out of the model

- A path the review counts and the floor does not call code: decision 1 keeps today's comparison there, so the merge gate may be red alone.
- Records without `floor_tree` or without the mark (decision 4, AC-OC-07).
- Line endings and clean filters. The stamp hashes the bytes on disk, so a clone that checks out other line endings can read red.
- Staged bytes that differ from the bytes on disk, an ignore rule that changes after the pass, the scope handed to the next review (AC-OC-06), and the
  several passes a real seal asks for.
