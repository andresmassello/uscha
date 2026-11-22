---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py
  - uscha-kit/skills/uscha-devloop/qa_ledger.py
  - tools/skill-blocks/orientation-block.md
  - tools/skill-blocks/orientation-block-short.md
model: not-needed -- a validated config value and a skill instruction; no state, lifecycle or gate to model
---
# ADR-064: Project language -- one setting for what the agent says, one for the method's documents; the engine's tokens and output stay English

## Status: Accepted (to ship as 2.18.0) — decided by the owner on 2026-11-22 (an `adr-refine` interview, five questions).

## Context

A project run by a team that does not work in English gets a mix today. The agent mirrors whoever
writes to it, so two operators of one project hear two languages, and the method's documents
(SPEC, ADRs, ACCEPTANCE) come out in whatever language the session happened to be in. Nothing in
`uscha.config.json` says what the project speaks. The kit has no setting for it; the only
"locale" it knows is the culture of a golden test (`uscha-characterize`), which is a different
thing.

Two readers want different things. A team often wants to talk to the agent in its own language
and keep the repository's documents in English, or the reverse. One setting cannot say both.

Options considered:

- **A) One `language` key** for conversation and documents. Simple; cannot express "talk in
  Spanish, write the ADRs in English".
- **B) Two settings, `language.conversation` and `language.artifacts`.** Chosen.
- **C) No setting; leave it to each operator's instructions.** Today's state; a shared project
  gets no guarantee.

## Decision

1. **Two settings** in `uscha.config.json`:

   ```json
   "language": { "conversation": "es", "artifacts": "en" }
   ```

   Each value is a language tag (`en`, `es`, `fr`, `zh`, `pt-BR`, `zh-Hans`). A missing key, or a
   missing setting inside it, means `en`. The block is read LIVE, like `review_tiers` (ADR-062) and
   `qa_tools_external` (ADR-051): a change needs no re-init and keeps the ledger.

2. **Scope of `artifacts`: only the method's documents** -- SPEC.md, the ADRs, ACCEPTANCE.md,
   CONSTITUTION.md, RUBRIC.md, HANDOFF.md, CONTEXT.md, RISKS.md and the sysdoc deck. Code,
   identifiers, code comments, commit messages and test names stay English whatever the setting.
   Alternative considered: also comments and commits -- rejected, it mixes languages inside the
   code and conventional-commit prefixes are parsed in English anyway.

3. **Forward only.** A change of `artifacts` applies to new documents and new sections. Existing
   documents are never translated automatically; translating one is an explicit human request.
   Alternative considered: the agent offers to translate on detecting the change -- rejected, every
   translated document is a new text to approve, and an approved ADR would change without review.

4. **Precedence for the conversation:** (1) an explicit request in the session ("reply in
   French") wins; (2) then `language.conversation`; (3) with no setting, the agent mirrors the
   operator, as today. The setting wins over the language the operator happens to write in.
   Alternative considered: the setting as a default only, the agent always mirroring -- rejected,
   a team then gets no guarantee and the setting is decorative.

5. **Validation blocks, like the other keys.** The engine checks the SHAPE of each value (a
   primary subtag of 2-3 letters, optional subtags), not whether the agent speaks it: a
   well-formed tag such as `eu` or `sw` is accepted. A value of the wrong shape (`"spanish"`,
   `""`, a number, a non-object `language`, an unknown key inside it) makes every command that
   loads the config exit 2 naming the file and the key. Alternative considered: warn and fall
   back to `en` -- rejected, a project could stay in the wrong language unnoticed.

6. **What never changes language:**
   - the engine's output (refusals, `readiness`, `phase`, `doctor` lines) -- it is evidence,
     compared byte for byte and grepped by CI; the agent translates it when it talks;
   - every token the engine parses: AC ids, frontmatter keys, `defers:` lines, the `SLICES.md`
     keys, ACCEPTANCE's structure, the orientation-block labels (`START`, `CLOSED`, `Produced`...);
   - the skills themselves: the `SKILL.md` files stay English; the agent applies the setting.

7. **Where it is set and shown.** `uscha init --language X` writes both settings;
   `--conversation-language X` and `--artifacts-language X` write one each (and override
   `--language` for that one). Without a flag `init` writes no key. `doctor` prints both settings
   with their origin (`live-config` / `default`), advisory: its exit code never changes because of
   them. **Amended after the RED cases (owner, 2026-11-22):** the line is printed ALWAYS, also for
   a project that declares no block (`conversation=en (default), artifacts=en (default)`), so the
   setting is discoverable. That one `doctor` line (and its count in the summary) is the only
   output that differs from the previous kit without the block -- the exception ADR-062 made for
   `doctor`'s `review_tiers` advisory.

8. **It is an instruction, not a fact gate.** The generated orientation block (repo rule 11)
   tells the agent to read `language` from `uscha.config.json`, the precedence of decision 4 and
   the scope of decision 2. The engine stores and validates the setting; it cannot see which
   language the agent replied in or a document was written in, and no doc may claim it does.

## Reasons

- Two readers, two settings: conversation and repository documents are read by different people.
- Forward only keeps every approved text approved: nothing changes without a human asking.
- The setting winning over the operator's language is what makes it worth declaring for a team.
- Blocking an invalid value follows the kit's rule for every other config key: a typo is named,
  never absorbed.
- Keeping the engine's output and parsed tokens English keeps every parser, golden comparison and
  CI grep working in every language.

## Consequences

+ A shared project sounds the same to every operator, and its documents land in one declared
  language.
+ No parser, test or CI step changes: the engine's surface is English in every project.
- Documents written before a change stay in the old language: a project can hold two languages,
  visibly.
- The setting is narrated, not measured. An agent that ignores it is caught by the human, not by
  the engine.
- An invalid value blocks every command until it is fixed.

## Implementation Plan

- Affected paths: both `qa_ledger.py` twins (config validation on load, `init` flags, `doctor`
  lines); `tools/skill-blocks/orientation-block.md` and `orientation-block-short.md`, then
  `python tools/gen-skill-blocks.py` (18 regions); uscha-kit/README.md and the ES/EN doc HTML; a
  CHANGELOG.
- Patterns: the live-config read of ADR-051/ADR-062; the config refusal style of `review_tiers`.
- Tests: a new smoke block with RED cases AC-LG-01..07 (below), written before the engine code.

## Verification

- [ ] AC-LG-01 -- an invalid value in either setting (wrong shape, empty, non-string, unknown key,
  non-object `language`) makes every command that loads the config exit 2, naming the file and
  the key.
- [ ] AC-LG-02 -- with no `language` key, every command's output is byte-identical to 2.17.x,
  except the one `doctor` language line of AC-LG-04 (decision 7, amended).
- [ ] AC-LG-03 -- `init --language X` writes both settings; `--conversation-language` and
  `--artifacts-language` write one each and override `--language`; `init` without a flag writes no
  `language` key.
- [ ] AC-LG-04 -- `doctor` prints both settings with their origin (`live-config` / `default`), and
  its exit code is the same with and without the block.
- [ ] AC-LG-05 -- the block is read live: changing it after `init` needs no re-init and keeps the
  ledger.
- [ ] AC-LG-06 -- with `language` set to non-English values, the output of `readiness`, `phase`
  and a refusal is byte-identical to the output without it.
- [ ] AC-LG-07 -- the generated orientation block states the precedence (explicit request ›
  setting › mirror the operator) and the scope (only the method's documents);
  `gen-skill-blocks --check` stays green; README and the ES/EN docs call it an instruction, not a
  fact gate.

## Out of scope

- Translating the engine's output or any token it parses.
- Translating existing documents automatically.
- Detecting the language of a document, or gating on it.
- Code, comments, commits and test names.
- Translating the skills.
