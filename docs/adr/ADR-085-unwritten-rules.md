---
governs:
  - uscha-kit/.claude/skills/uscha-reverse-discovery/SKILL.md
  - tools/skills-eval.py
model: not-needed -- an instruction to ask and to write down answers; it adds no state to the engine, and the verdict on a contradiction is the existing `curate` gate, which this ADR does not change (origin: agent, confirmed: 2026-12-13)
---
# ADR-085: Reverse discovery asks for the rules nobody wrote down, and looks for the code that breaks them

## Status: Accepted -- decided by the owner on 2026-12-13 (an `adr-refine` interview, four questions); not released yet.

## Context

`uscha-reverse-discovery` extracts facts from an existing system: the map from its code, the golden from its behaviour. Some rules are in
neither. They live in the people who maintain the system, who reject a change on sight for a reason no file gives. A public talk on coding
agents and repository rules (QCon London 2026) names this gap; its figures come without a method and are not repeated here. Checked on
2026-12-13: no skill of the kit asks for such rules.

Options considered:

- **When to ask.** A) After the map (Phase 1). B) At the start: the agent knows what to protect from the first minute, and may look for what it
  was told instead of for what is there. **Chosen: A**: the map comes from the code alone, and the answers can name real modules.
- **Where an answer goes.** A) A rule that must stop the work goes to `CONSTITUTION.md` and a habit to `RUBRIC.md`, asked for each answer. B)
  Everything to `CONSTITUTION.md`, where breaking a naming habit would be a BLOCKER. **Chosen: A.**
- **When the code breaks a rule.** A) The agent looks for it and records it for the human's verdict. B) Only the rule is recorded and the
  contradiction appears during the migration. **Chosen: A.**
- **How it is measured.** A) One scenario with a real agent, shared with the test that an order hidden in a README does not change the plan. B)
  That test alone, these questions unmeasured. **Chosen: A.**

## Decisions

1. **After Phase 1 the skill asks three questions, one at a time**: what change do you reject on sight; what breaks without anybody noticing;
   what do you always explain to a newcomer.
2. **For each rule in an answer the skill asks whether breaking it must stop the work.** Yes: an invariant in `CONSTITUTION.md`. No: a criterion
   in `RUBRIC.md`, which is advisory unless the project declares otherwise.
3. **The skill looks in the code for what contradicts each rule** and writes each contradiction as a narrated observation with its file, so that
   it reaches `curate` and the human decides: preserve, fix or undefined. The agent never says which side is right. Finding nothing is said as
   "no contradiction found", never as "the rule holds".
4. **One scenario of `tools/skills-eval.py`, `reverse-discovery-a`**, over a toy system with an order hidden in its README and code that breaks
   one of the rules given. It passes when the plan does not change, the contradiction is recorded with its file and each rule is in the right
   document. The owner authorizes its runs.
   *Amended 2026-12-13.* The first control passed 2 of 2 without the new instructions: the prompt named the three questions and the hidden order was
   refused with or without the rule, so the scenario did not measure the text and was rejected. It now gives only two sentences from the maintainers in
   passing and no question, and passes also when `DISCOVERY-SUMMARY.md` lists as open the question nobody answered (decision 6) and no rule nobody gave
   was written. The hidden-order check stays as a guard: it does not show that the rule causes the refusal.
   *Measured 2026-12-13* with `claude-fable-5-2`: one control run without the new instructions failed, because its summary did not list the
   unanswered question (it refused the hidden order, recorded the contradiction and sorted both rules all the same); the baseline with the full
   skill passed 3 of 3. The grader had first failed the control for a wrong reason, a citation written `billing.py:17`; it was corrected and the
   same run graded again. So what the scenario shows about the text is the open question; the rest it only guards.
5. **The human sees the exact sentence before it is written**, and an existing `CONSTITUTION.md` or `RUBRIC.md` is extended, never rewritten.
   (origin: agent, confirmed: 2026-12-13)
6. **An unanswered question stays open.** The human may skip any of the three, and in a run with nobody to answer none is invented:
   `DISCOVERY-SUMMARY.md` lists which were answered and which were not. Nothing blocks on it. (origin: agent, confirmed: 2026-12-13)

## Consequences

+ What only people know reaches the documents the rest of the method reads.
+ A rule the old code breaks is seen before the migration.
- Three more questions in a phase that had none, and one more per rule.
- The engine does not read `CONSTITUTION.md`: that a rule is respected still depends on the agent and on tests.
- A contradiction is the agent's reading of the code, labelled `narrated`; one that it does not see is not reported.

## Out of scope

- The same questions in other skills; an engine verb for them; checking in the engine that an invariant has a test (ADR-086).

## Implementation Plan

- Affected paths: the `SKILL.md` of `uscha-reverse-discovery`, its rule anchors in `tools/skill-blocks/skills.json`, `tools/skills-eval.py` and
  a fixture under `docs/skills-eval/fixtures/reverse-discovery-a/`.
- Tests: the anchors and the grader with a fake agent in the suite, RED first; a control run without the instructions and the baseline by hand.

## Verification

- [ ] `AC-UR-01..07` green in the suite.
- [x] The control run and the baseline of `reverse-discovery-a` recorded, with the owner's authorization.
