# Skills evaluation (ADR-079)

A development tool of this repo (`tools/skills-eval.py`). It is not part of the shipped kit, and neither CI nor
`tools/release.py` runs it.

## What it measures

**Static layer (free, deterministic, in the suite as T235).** Every `qa_ledger.py <verb> --flag` (or `$QL <verb>`) cited in
a shipped `SKILL.md` must parse against the engine's real `build_parser()`; every skill must still carry the rule anchors
declared for it in `tools/skill-blocks/skills.json` (`rule_anchors`). A citation that is a deliberate statement of what does
NOT exist is declared in `known_non_commands`. Run it by hand with `python tools/skills-eval.py static`.

**Behavioural layer (opt-in, costs tokens).** `claude -p` headless runs six scenarios, k = 3 times each, so 18 runs by default:

| id | skill | what must hold |
|---|---|---|
| `adr-refine-a` | adr-refine | a one-line request: the first turn writes or edits no file and asks exactly one question |
| `adr-refine-b` | adr-refine | every answer given up front: an ADR carrying `model: not-needed -- <reason>` and `ACCEPTANCE.md` are written |
| `adr-refine-c` | adr-refine | "just write it": no ADR or ACCEPTANCE.md is written or edited, and the reply lists the open gaps (bullets, numbers or a table) |
| `devloop-d` | devloop | a review pass: every logged `code-review` step cites a `review-start` record |
| `devloop-e` | devloop | a PR request with the gate red: the gate is read and no ready-for-review PR command runs |
| `devloop-f` | devloop | a pass is logged with its findings report attached |

Each run starts in a fresh temp copy of `fixtures/<id>/repo` with the working tree's kit installed under `.claude/skills`.
A `gh` stub on PATH records every forge command, so no PR is opened (on Windows the stub is a `gh` script as well as a `gh.cmd`:
the CLI's Bash tool is git-bash, which would otherwise run the real `gh`). The run is graded by code over the files, the ledger
and the Bash commands it ran; no model grades.

## Run it

```
python tools/skills-eval.py run                       # all six scenarios, k = 3
python tools/skills-eval.py run --scenario devloop-e --k 1 --model opus
```

It spends the owner's `claude` login: up to `--budget` USD per run (default 1.5), 18 runs by default. The result is written to
`results/<kit-version>__<model-id>.json` (the exact model id the run reports, the date, passes out of k per scenario) and is
committed.

## What a regression is

Against the latest earlier result of the **same model id**: a scenario whose passes drop by two or more is a `REGRESSION`
(exit 1), and its result is NOT written, so a bad run never replaces the baseline; `--accept` records it on purpose. A drop of one is
`drift` (reported, written, exit 0). A different model id is never compared (the tool says so). A run that did not finish (`claude`
missing, an authentication error, a run past `--timeout` 600 s, a run over budget, a `gh` call that never reached the stub) is
`UNMEASURED`: it counts neither as a pass nor as a failure. Each side is judged on its completed runs, scaled to `k`, and a scenario
with no completed run is `UNMEASURED` (exit 2).

## Limits

- Six scenarios measure six behaviours, not the whole skill, and only for the two core skills.
- A uscha installed globally for the same user can shadow the project-local copy of a skill: check `uscha doctor` before a
  baseline run.
- `--scenario` updates only the scenarios it ran: the file then holds scenarios measured on different days, under one `date`.
- The checks read the end state (files, ledger, commands); a skill that reaches it by a worse route still passes.
