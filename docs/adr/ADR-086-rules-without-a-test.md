---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/templates/CONSTITUTION.md
  - uscha-kit/REFERENCE.md
  - CONSTITUTION.md
model: not-needed -- a read-only classification of text against results already measured; it opens and closes nothing and no gate reads it (origin: agent, confirmed: 2026-12-13)
---
# ADR-086: `readiness` lists the rules of `CONSTITUTION.md` that no measured criterion covers

## Status: Accepted -- decided by the owner on 2026-12-13 (an `adr-refine` interview, four questions); not released yet.

## Context

`CONSTITUTION.md` holds what may never be violated. The engine does not read it to judge anything: a breach is known only when an agent or a
human records one with `flag-blocker`. So a project can carry a rule that nothing checks and never learn it. Measured on this repo on
2026-12-13: 16 rules, 2 named by some criterion of `ACCEPTANCE.md`. Others are tested (the six equal version values, for one) and nothing says
that the test belongs to the rule.

The template the kit installs makes it worse: its rules are sentences with no id, so no criterion can name them.

Options considered:

- **What counts as tested.** A) A criterion of the acceptance file names the rule and its test was measured green. B) The id appears in a test
  file, where a comment would be enough. **Chosen: A.**
- **Rules nobody can test.** A) A mark beside the rule with the reason, counted apart. B) No mark: the list never reaches zero and is ignored.
  **Chosen: A.**
- **Rules with no id.** A) Ids in the template, and a count of the rules without one in the projects that exist. B) Only rules with an id, where
  an empty list would look like good news. **Chosen: A.**
- **The rules of this repo.** A) Linked to their criteria in the release that ships this. B) Later. **Chosen: A.**

## Decisions

1. **`readiness` reads the project's `CONSTITUTION.md`** and puts each rule with an id (`INV-<NAME>-<nn>`) in one class: `tested` (a criterion
   that names it was measured green), `failing` (one was measured red), `unmeasured` (named, never measured), `no test` (no criterion names
   it) or `not testable`.
2. **A rule is marked by hand** with `(not testable: <reason>)` on the rule. Without a reason it does not count. Written by an agent it carries
   `(origin: agent)` and does not count until a human confirms it, as in ADR-044.
3. **`readiness` prints one block**: the count per class, the ids of `failing`, `no test` and `unmeasured`, and how many rules have no id. `--json`
   carries the same. With no `CONSTITUTION.md` it prints nothing. The score, the caps and every exit code do not change.
4. **The template gets ids.** An existing `CONSTITUTION.md` is never edited: the count of rules without an id is the only notice. The sentence of
   the template that says that the engine does not read the file is corrected.
5. **The rules of this repo are linked** in the same release: the criterion that already measures a rule names it, a rule nobody can test is
   marked one by one with the owner, and one that needs a new test is put to the owner.
6. **With several criteria, the worst answer wins**: one red makes the rule `failing`; with none red, one never measured makes it `unmeasured`.
   (origin: agent, confirmed: 2026-12-13)
7. **A rule without an id is a checkbox item** of the file with no `INV-` id; a plain bullet or a line in a code block is not counted, since a
   sentence in prose cannot be told from a rule. (origin: agent, confirmed: 2026-12-13)

## Consequences

+ A rule that nothing checks is seen in the command everyone reads.
+ The link between a rule and its test is written once, where the criteria already are.
- A criterion can name a rule and test something else: the engine sees the name, not the meaning.
- Projects with a file from the older template see only a count until someone gives the rules an id.

## Out of scope

- A gate on rules without a test; judging whether a criterion really covers the rule; editing a project's `CONSTITUTION.md`.

## Implementation Plan

- Affected paths: the engine (`readiness` text and JSON), `uscha-kit/templates/CONSTITUTION.md`, `REFERENCE.md`, this repo's `CONSTITUTION.md` and
  `ACCEPTANCE.md`.
- Patterns: `_ut_rule_items` (which `ir-extract` reads too) and `_IR_INV_REF` for the ids, the acceptance parser and its measured results, ADR-084's conditional block.
- Tests: RED first, one block (T239), one case per criterion.

## Verification

- [ ] `AC-UT-01..10` green in the suite (T239).
