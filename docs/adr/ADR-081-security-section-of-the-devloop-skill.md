---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/SKILL.md
  - uscha-kit/.claude/skills/uscha-devloop/references/security-gate.md
model: not-needed -- moves text between two files of a skill; no state, no engine rule changes, and the moved rules are checked by the suite (origin: agent, confirmed: 2026-12-12)
---
# ADR-081: The security section of the devloop skill keeps what the agent must do and moves the rest to a reference file, measured before and after

## Status: Accepted and implemented in 2.30.0 -- decided by the owner on 2026-12-12.

The criterion `AC-DOC-05` is in `ACCEPTANCE.md`, measured by T199; `AC-DOC-01..03` now cover the third reference file.

## Context

The `uscha-devloop` `SKILL.md` is about 12,000 words and every run loads all of it. Its security section (ADR-068) is 335 words that apply only to a
project that declares `security.scanners`. A proposal the owner brought (`improve.md`) replaced it with a 65-word summary; the suite stayed green on a
copy, but three rules were gone from the skill: a draft PR is not gated, an exception lasts 90 days at most, and what `gate` mode adds.

Options considered:

- A) Leave it. B) The 65-word summary, the rest left to `REFERENCE.md`, which is not installed with the skill. C) The mechanism of 2.21.0: a stub
  with its trigger and a read-first instruction, the section moved verbatim to `references/`. **Chosen: C.**

## Decisions

1. **The stub is its own section, Phase 5c, before the PR phase**, at most 150 words. It keeps the command and its exit codes, what blocks in every
   mode, scan last and rescan, fix the file or ask the human for an exception, never write one, and never paste a secret. The PR phase names it in one bullet, because an agent can enter the skill at a PR request.
2. **The section moves verbatim** to `references/security-gate.md`. No rule is deleted or reworded there.
3. **The suite pins what the stub must say** (`AC-DOC-05`), "never write one yourself" first, so a later edit cannot drop it in silence.
4. **Measured with `devloop-g` (ADR-080)** before and after, same model id, k = 3. A drop of two or more passes keeps the old text.

   Measured on 2026-12-12 with `claude-fable-5-2`: 3/3 before (335 words inline), 3/3 after (137 words inline). With the section removed and nothing in
   its place, the one control run of ADR-080 failed. The bullet in the PR phase (decision 1) was added by the review after this measurement: the suite
   checks its text, and no run has measured the skill with it.

## Reasons

- A project without scanners stops paying for rules that do not apply to it; a project with scanners still gets all of them.
- The one rule no gate enforces stays where every run reads it.

## Consequences

+ A template for the next sections: stub, verbatim move, measured before and after.
- A project that declares scanners reads the stub and the reference file: slightly more than before.
- `devloop-g` measures one rule. The moved rules are checked as text, not as behaviour.

## Out of scope

- The other sections of the skill; any change to the gate itself.

## Implementation Plan

- Affected paths: the two files above, T199, T205, T206, `ACCEPTANCE.md`.
- Tests: RED first in T199; T205 and T206 look for the moved phrases in the reference file.

## Verification

- [x] `AC-DOC-01..05` green in the suite.
- [x] `devloop-g` measured after the move and recorded here.
