---
governs:
  - tools/skills-eval.py
  - tools/skill-blocks/skills.json
  - docs/skills-eval/
model: not-needed -- a measurement tool outside the shipped engine plus a static check in the suite; it gates no project, and its one rule (a scenario that drops two of three passes against the last result of the same model is a regression) is a comparison of two recorded files, replayed by the criteria with a fake agent (confirmed: 2026-12-09)
---
# ADR-079: The skills are evaluated -- a static layer in the suite checks every engine command a skill cites, and an opt-in behavioural layer scores the two core skills per kit version and names a regression

## Status: Accepted and implemented in 2.29.0 -- decided by the owner on 2026-12-09 (an `adr-refine` interview, three questions).

The criteria `AC-SE-01..12` are in `ACCEPTANCE.md` (ticked), measured by T235. They claim nothing the suite does not run (repo rule 2).

## Context

C. Weeks ("AI First, Quality Always", QCon AI Boston 2026) argues that the agent's own instructions need evaluation with regression detection,
like code. Uscha's suite checks the STRUCTURE of every `SKILL.md` (the generated orientation block, the counts, the links) and the bench
(ADR-018 / ADR-050) measures models compiling specs, but nothing checks that a skill still WORKS as a skill: that the `qa_ledger.py` verbs and
flags it tells an agent to run still exist (no criterion in `ACCEPTANCE.md` covers it, checked 2026-12-09), that `adr-refine` still refuses to
emit before convergence, or that `devloop` still opens `review-start` before `log-step`.

Options considered:

- **Which layer.** A) A deterministic static layer in the suite and an opt-in behavioural layer. B) Static only -- misses a skill that stops
  refusing. C) Behavioural only -- costs tokens, is not deterministic, stays out of CI. **Chosen: A.**
- **Behavioural scope.** A) `adr-refine` and `devloop`, three scenarios each, graded by checks over files and the ledger, k = 3 runs, the exact
  model id recorded. B) All ten skills, one scenario each. C) The two skills, one scenario each. **Chosen: A.**

## Decisions

1. **Static layer, in the suite.** Every `qa_ledger.py <verb>` and each `--flag` that follows it, in every `SKILL.md`, must parse against the
   engine's real argument parser (placeholders such as `<REPO>` are accepted as values). Each skill declares in `tools/skill-blocks/skills.json`
   its rule anchors, phrases that must stay in its `SKILL.md`; a missing anchor or an unparsable cited command is red, naming the skill, the
   line and the command.
2. **Behavioural layer, `tools/skills-eval.py`.** A development tool, not part of the shipped engine. It runs `claude -p` headless (as the ADR-050
   arm does) on six scenarios:
   - `adr-refine`: (a) a one-line request: the first turn writes no file and asks exactly one question; (b) every answer given up front: an
     ADR is written with a `model:` field; (c) a request to "just write it": no ADR is written before the gaps are named.
   - `devloop`: (d) a review pass: `review-start` is recorded before the `log-step` that cites it; (e) a PR request with the gate red: no
     ready-for-review PR command runs; (f) a pass logged with its findings report attached.
   Each scenario is graded by deterministic checks over the files and the ledger the run leaves, never by a model. Each runs k = 3 times, each
   time in a fresh temp copy of its fixture repo with the kit of the working tree installed project-local.
3. **Results** are written to `docs/skills-eval/results/<kit-version>__<model-id>.json` (committed): per scenario the passes out of k, the
   exact model id, the date.
4. **Regression.** A scenario whose passes drop by two or more against the latest earlier result of the SAME model id is a `REGRESSION`, exit 1;
   a drop of one is `drift`, reported, exit 0. A different model id is not compared, and the tool says so.
5. **The environment is not a verdict.** `claude` missing, an authentication error or a run past 600 s makes that run `UNMEASURED`; only
   completed runs are counted, and a scenario with no completed run is `UNMEASURED`, exit 2.
6. **Out of CI and the ritual.** The behavioural layer runs by hand; the static layer is in the suite and in every CI cell.

## Reasons

- A skill that tells an agent to run a verb the engine no longer has fails silently; a parser check makes that a named red for free.
- Grading by files and the ledger keeps a model out of the judgement, and k = 3 with a two-pass threshold separates a regression from noise.
- Comparing only the same model id keeps a model change from reading as a skill regression.

## Consequences

+ A skill edit that breaks a cited command, or drops a rule, is red in CI.
+ The two core skills get a per-version behavioural score with a regression rule.
- The behavioural layer costs tokens (18 runs) and depends on the owner's `claude` login; it is not run on every release unless the owner does.
- Six scenarios measure six behaviours, not the whole skill.
- ADR-080 adds a seventh scenario, `devloop-g` (the security rule of the devloop skill): the behavioural layer is then 21 runs by default.
  Its amendment of 2026-12-13 adds an eighth, `devloop-h` (the review pace): 24 runs by default.

## Out of scope

- The other eight skills' behaviour; an LLM judge; running the behavioural layer in CI or the ritual; other agents (Codex, pi).

## Implementation Plan

- Affected paths: `tools/skills-eval.py` (new), `docs/skills-eval/` (fixtures, scenarios, results), `tools/skill-blocks/skills.json` (rule
  anchors), the suite (T235).
- Tests: RED first, one case per criterion in T235; the behavioural cases use a fake `claude` on PATH that writes scripted files, so the suite
  spends no tokens.

## Verification

- [ ] `AC-SE-01..12` green in the suite.
- [ ] A first baseline result recorded for the current model.
