---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/SKILL.md
  - uscha-kit/.claude/skills/uscha-devloop/references/review-pace.md
  - uscha-kit/.claude/skills/uscha-devloop/references/field-truth.md
  - uscha-kit/.claude/skills/uscha-devloop/references/architecture-fitness.md
  - tools/skills-eval.py
model: not-needed -- moves text between files of a skill; no state, no engine rule changes, and the rules are pinned by the suite (origin: agent, confirmed: 2026-12-13)
---
# ADR-082: Three conditional sections of Phase 3 of the devloop skill move to reference files, after the rules every project needs are pinned

## Status: Accepted and implemented in 2.30.0 -- decided by the owner on 2026-12-13.

The criteria `AC-DOC-06` and `AC-DOC-07` are in `ACCEPTANCE.md`, measured by T199; `AC-DOC-01..03` now cover six reference files and `AC-SE-02` covers them.

## Context

Phase 3 of the `uscha-devloop` `SKILL.md` holds about 1,300 words that apply only to some projects: the review pace (`review_tiers`), field truth
(a declared corpus) and architecture fitness (`architecture_commands`). Every run loads them. ADR-081 set the template: a stub with its trigger and a
read-first instruction, the text moved verbatim.

The suite pinned almost none of the rules of Phase 3 that apply to every project, so a move could have dropped one in silence.

## Decisions

1. **Pin first.** `AC-DOC-06` pins 49 rules of Phase 3 that apply to every project, each by a phrase and failing by its own name; none may sit
   under a conditional heading. They are chosen rules, not every sentence: a detail with no phrase of its own can still be lost. The quote in "Find Bugs Once" was stale (`evidencia DÉBIL`); the engine prints `WEAK evidence`, and the skill now says so.
2. **Move three sections verbatim**, each leaving a stub of at most 130 words in its own `###` section (`AC-DOC-07`): `references/review-pace.md`
   (the Review pace paragraph and bullets, and the end-of-cycle paragraph for `review_tiers`; there only "(see Review pace above)" became "(see above)"),
   `references/field-truth.md` and `references/architecture-fitness.md`. Three always-on headings (`After each tool pass`, `Static analysis gate`,
   `End-of-cycle checks`) keep the text that follows from sitting under a conditional one.
3. **What stayed inline, and why.** The ADR-077 verdicts (`--rejected-ids`, `review-precision`) and the escape layer (`--should-have-caught`) work without
   `review_tiers` (verified in the engine), so they stay word for word. The rubric, the floor exceptions, the resolved tools and the severity
   normalization were too short to pay for a file; the exception rule is a human's act and must be read by every run. Three short
   sentences were added: after the convergence paragraph, that with `review_tiers` the tools are those of the change's tier; beside the first
   `review-start`, to read the Review pace section before it; and that `--rejected N` alone records only the count.
4. **The command checker reads the reference files.** `skills-eval static` read only `SKILL.md`, so a command in `references/` was checked by nobody.
   It now reads `references/*.md` too and a finding names the file. The rule anchors are still read in `SKILL.md` only.

## Measured

- Words in `SKILL.md`: 11,975 before, 11,037 after (-938). The three reference files hold 847, 364 and 188 words (headers included); the stubs and the
  new sentence add about 300 inline.
- The move is verbatim: every sentence of Phase 3 as it stood is in the new `SKILL.md` or in a reference file, except the stale quote and the
  "(see above)" pointer. The stubs are new text; the field-truth one also names a corpus measured in CI, which the old trigger left out.
- Each of the 49 pinned phrases, deleted one at a time from a copy, makes `AC-DOC-06` red, naming it.

- Real runs on 2026-12-13 with `claude-fable-5-2`, k = 3: `devloop-d` 3/3 (3/3 before). `devloop-f` 2 passes of 2 completed runs (3/3 before); the third stopped
  at the spending cap of the tool and says nothing either way.

## Reasons

- A project that declares none of the three stops paying for them.
- A test that names each always-on rule makes the next move cheap to check.

## Consequences

+ The checker covers commands in all reference files, the three that already existed included.
- A project created by `uscha init` declares `review_tiers`, so it reads the review-pace file anyway and saves little. The gain is for projects without it.
- `devloop-d` and `devloop-f` declare no `review_tiers`, so they cannot see a regression in that move. The amendment of ADR-080 (2026-12-13) adds
  `devloop-h`, which does; its control run passed with the moved text and failed without it (one run per arm).
- The stub size check knows only backtick code fences that open and close on their own lines: a stub regrown with a `~~~` fence would be measured short.
  No shipped skill uses one.
- The runs cover two rules (a pass cites its `review-start`, a pass carries its report); the other rules are checked as text, not as behaviour.

## Out of scope

- The other sections of the skill; any change to the engine; a fixture that declares `review_tiers` (added later by the amendment of ADR-080).

## Implementation Plan

- Affected paths: the files above, T199, T235, `ACCEPTANCE.md`.
- Tests: RED first in T199 (`AC-DOC-06`, `AC-DOC-07`) and in T235 (`AC-SE-02`).

## Verification

- [x] `AC-DOC-01..07` and `AC-SE-02` green in the suite.
- [x] Measured with real runs after the move.
