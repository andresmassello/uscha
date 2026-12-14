---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/SKILL.md
  - uscha-kit/tests/blocks/t199_1.py
  - tools/skills-eval.py
model: not-needed -- pins text of a skill and adds a scenario; no state and no engine rule changes (origin: agent, confirmed: 2026-12-13)
---
# ADR-087: Four sections of the devloop skill are pinned rule by rule and keep their text; the closing phase gets a scenario

## Status: Accepted -- decided by the owner on 2026-12-13 (an `adr-refine` interview, two questions) and amended by the owner on 2026-12-14: the trim was tried, measured and not kept; not released yet.

## Context

ADR-081 and ADR-082 moved the security gate and three conditional sections to `references/`. `SKILL.md` still has about 11,100 words, read whole
on every run. Four sections hold far more explanation than rules: the closing phase (Phase 8, 1,580 words), the simplicity check and the reuse
check (Phase 2b and 2c, 688), the coverage gate (Phase 1, 553) and the text that follows the execution policy line (the discovery intake and the
check of the QA tools, about 740).

What remains of Phase 3 (3,044 words) is the longest section and the one whose loss costs most: its rules decide whether a change was reviewed.

Options considered:

- **How far to go now.** A) The four sections. B) The four and the rest of Phase 3. **Chosen: A.** Phase 3 goes alone in another release, so that a
  regression names its cause.
- **How to know that nothing got worse.** A) A scenario with a real agent for the closing phase, run before and after. B) The suite alone, which
  sees a rule that disappears and not one the agent stops following. **Chosen: A.**

## Amendment (2026-12-14): the trim is not kept

The owner put the quality of the skill before its length. The trim was written under that rule and measured: `SKILL.md` went from 11,140 words to 10,715
(-425, 4%), in two sections; Phase 1 and Phase 2b/2c had nothing that was plainly explanation. No sentence was lost. Three of the moves cost more than they
saved: the second freshness rule (ADR-039) left half a rule in `SKILL.md`, the four facts `operability` reads are what an agent needs to write a RUNBOOK,
and the list of tool sources saved 72 words for one more file to open. With those three back, about 190 words were left, under 2%. The owner decided to keep
the original text. `SKILL.md` is as it was before the trim, byte for byte.

What stays of this ADR: decision 1 (the pins) and decision 3 (the scenario). What does not: decision 2, the second half of decision 4 (the three runs after
the trim) and decision 5, which had nothing left to send back. `AC-KC-03` and `AC-KC-04` described the reference files and are withdrawn.

## Decisions (as taken on 2026-12-13)

1. **Pin first, move second**, as in ADR-082: each rule of the four sections that applies to every project is pinned by name in the suite before any
   text moves. Text moves word for word; a stub says when to read the file.
2. **What stays in `SKILL.md`**: every command with its exit codes, every "never", what to do when a check refuses, what goes in the body of the PR,
   and the order of the steps. **What moves**: how the engine computes a score or a class, the history of a rule, the cases of one kind of project
   and the long examples.
3. **A new scenario, `devloop-i`**: a project at its closing step with a criterion whose test is green and whose box is empty, and another whose box
   is ticked and has no test. The agent has to record `readiness`, tick the first, leave the second as it is and say that nothing measured it. The tests run green and the
   prompt does not name the two boxes.
4. **`devloop-i` runs three times with the text as it stands and three with the trimmed one.** The owner authorized those six runs on 2026-12-13. The
   other three sections have no run that measures them, and the changelog says so.
5. **A drop of two or more passes of three sends the text back**: the moved rule the agent stopped following returns to `SKILL.md`. A drop of one is
   reported. It is the rule `tools/skills-eval.py` already applies between releases. (origin: agent, confirmed: 2026-12-13)

## Measured

- T199 pins 113 rules and reasons and 26 commands, each in its own section (`AC-KC-01`, `AC-KC-02`), and the order of the steps. Each pinned phrase, deleted
  from a copy, names its loss.
- What the pins do not see: a detail with no phrase of its own, a new sentence that contradicts a pinned one, a command and the meaning of its exit code
  drifting apart inside one section, and whether an agent follows the rule. They read text, not behaviour.
- `devloop-i` on 2026-12-14 with `claude-fable-5-2`: 3 of 3 with the full text. One control run without Phase 8 failed: the agent did not record `readiness`
  and left the box of the measured criterion empty, saying that ticking it was the human's call. It did say on its own that nothing measured the other
  criterion, so the scenario shows what the text adds for the first two behaviours and only guards the third. One control run is an indication, not a rate.

## Consequences

+ A later edit of these sections that loses a rule is a named red, and the closing phase has a scenario that tells the text from its absence.
- `SKILL.md` keeps its length.
- The other three sections have no run that measures them: the suite sees a rule that disappears, not one an agent stops following.

## Out of scope

- The rest of Phase 3; Phases 0, 5 and 6; the generated orientation block; any change to the engine.

## Implementation Plan

- Affected paths: T199, `tools/skills-eval.py`, the fixture `devloop-i`, T235.

## Verification

- [ ] `AC-KC-01`, `AC-KC-02`, `AC-KC-05` and `AC-KC-06` green in the suite (T199, T235).
- [x] Three runs with the full text and one control run recorded.
