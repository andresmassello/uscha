---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/.claude/skills/uscha-devloop/SKILL.md
  - uscha-kit/REFERENCE.md
model: not-needed -- a record that is open or closed and that no gate reads; the one rule an agent could walk around (closing a problem it did not solve) changes no verdict, and the closed row keeps its explanation (origin: agent, confirmed: 2026-12-13)
---
# ADR-084: An agent records a problem of the environment, with what it left unverified, and nothing stops

## Status: Accepted -- decided by the owner on 2026-12-13 (an `adr-refine` interview, four questions); not released yet.

## Context

While it works, an agent meets problems that are not defects of the code and not doubts about the SPEC: a missing file, a credential nobody
gave it, a tool that fails without saying so. Today it has two places for them. `escalate` and `flag-blocker` stop the work, which is too
much for a problem it can go around. The chat is lost: in a run with nobody in front of it, no one reads it. So a test that never ran for lack
of a key can reach a merge with no trace.

The idea comes from a public write-up on agent harnesses (a channel to report problems of the harness itself). No measurement of ours says how
often this happens; the records this decision creates are the first.

Options considered:

- **Who closes a problem.** A) The agent, saying how it was solved. B) A human only: the agent cannot hide what it did not fix, and the list
  grows until someone looks at it. **Chosen: A**, because the record is an advice and no gate reads it.
- **What a report must say.** A) What was left unverified because of it, always, `nothing` written out when it affected nothing. B) The same
  field, optional. **Chosen: A**: the missing key matters less than the tests that did not run.
- **Where a human sees it.** A) `readiness` and the body of the PR. B) `readiness` only. **Chosen: A**: the merge is decided in the PR.
- **Secrets.** A) Refuse a report that holds text shaped like a key or a password. B) A warning in the help, as `production-finding` does.
  **Chosen: A**: these reports are about credentials, and the ledger is committed with the project.

## Decisions

1. **`environment-problem --repo R --title T --evidence E --unverified U`** records an open problem with an id `EP-nnn`. The four are required
   and nonempty; a report without one is exit 2 and writes nothing. `--unverified nothing` is how it says that it affected nothing.
2. **`environment-problem --id EP-nnn --resolve --note N`** closes it. The agent may run it; the note is required and says how it was solved.
   The closed row stays in the ledger with the note and the date.
3. **A report or a note with text shaped like a secret is refused** (exit 2, nothing written): the patterns of `gate-check` that block there
   (private keys, AWS, GitHub, Slack and Google keys), Anthropic and OpenAI keys, a password inside a URL, and an assignment to a name such as
   `password`, `token` or `api_key`. The message names the kind and the argument, never the text. It does not catch everything, and
   `REFERENCE.md` says so.
4. **`readiness` lists the open problems** with their id, title and what each left unverified, and carries them in `--json`. With none open it
   prints nothing. The score, the caps, every exit code, `pr-gate`, `converged`, `phase` and `check-terminado` do not change.
5. **The devloop skill lists them in the body of the PR** under **Environment problems, open**; an empty list is written as "none".
6. **The same problem is recorded once**: a report with the repo and the title of an open one writes nothing, names the open id and exits 0.
   (origin: agent, confirmed: 2026-12-13)
7. **What the engine already records is not reported again**: a tool `qa-tools-check` found missing, a run of `test-run`, `static-run`,
   `arch-run` or `security-scan` that timed out or could not be measured. The skill says it; the engine does not check it. (origin: agent, confirmed: 2026-12-13)
8. **`exec-view` and the client deck do not carry them**: a path or the name of a credential is not for a client. (origin: agent, confirmed: 2026-12-13)
9. **Only the devloop skill is told to use it** in this version. (origin: agent, confirmed: 2026-12-13)

## Consequences

+ What an agent could not verify reaches the person who decides the merge.
+ No gate, no new ceremony: one command the agent runs when something in the environment fails.
- It depends on the agent reporting. Nothing in the engine can tell that a problem was met and not recorded.
- A problem that should have stopped the work can be recorded here instead. The skill keeps `escalate` and `flag-blocker` for those.
- The refusal of secrets has false positives (the agent writes the sentence another way) and misses what has no known shape.

## Out of scope

- A gate on open problems; a severity; detecting them without a report; sending them anywhere outside the ledger.

## Implementation Plan

- Affected paths: the engine (the verb, one `readiness` line and its JSON key), the devloop `SKILL.md` (when to report, the PR list),
  `REFERENCE.md`.
- Patterns: `cmd_production_finding` for the record, `_GC_SECRETS_HARD` for the refusal.
- Tests: RED first, one block (T237), one case per criterion.

## Verification

- [ ] `AC-EV-01..10` green in the suite (T237).
