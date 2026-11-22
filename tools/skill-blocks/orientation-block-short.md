<!-- uscha kit: {{version}} -- generated region: edit tools/skill-blocks/, then run `python tools/gen-skill-blocks.py` (never this block by hand) -->

## Orientation markers (non-negotiable)

The operator must never have to ask "where am I?" or "what happens now?".

This skill is a **one-shot read-only readout**: its block IS the answer. It therefore does NOT
take the conversational close block — that would be exactly the padding this skill forbids.
It carries the two minimal markers instead.

**No statusline (kit 2.4.0): the visible reply IS the statusline.** On a surface with no live
statusline — Codex, pi, a plain terminal — this readout IS the operator's only signal, so it
MUST appear in the visible reply text, never only inside a collapsed tool-call log.

**Open with a breadcrumb:**

`[uscha · {{skill}} · step <n> → <target>]`

**End with the two routing lines, and nothing else:**

```
Next: <the next action, derived from what this readout just showed>
Run:  <the exact command or skill to invoke>
```

`Next` is **derived** from the state you just read — never copied from a fixed route,
including any `Flow:` line in this file. If nothing is actionable, say that plainly rather
than inventing a step. Keep the CONTENT in the conversation's language and the labels
(`Next`, `Run`) verbatim — the smoke suite checks for them.

**Project language (ADR-064).** Read `language` from `uscha.config.json`. Reply in `language.conversation`;
an explicit request in the session wins over language.conversation, and with no setting, mirror the operator.
New method documents (SPEC, ADRs, ACCEPTANCE, CONSTITUTION, RUBRIC, HANDOFF, CONTEXT, RISKS, the sysdoc deck)
follow `language.artifacts`, forward only -- never translate an existing one unasked; language.artifacts covers
only the method documents, never code, comments or commits. Engine output and every token it parses stay English.
