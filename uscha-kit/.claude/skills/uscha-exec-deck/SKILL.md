---
name: uscha-exec-deck
description: >
  Executive acceptance deck for a client, a manager or a steering group: ONE self-contained
  HTML deck (eight fixed slides, offline, printable to PDF) built from the four `exec-view`
  datasets. Runs `qa_ledger.py exec-view`, then the standalone renderer `exec-deck-render.py`,
  writes reports/exec/exec-deck.html and opens it. The skill WIRES, it does not calculate: every
  figure comes from the datasets, a field with no source reads "not measured", and a deck whose
  evidence is not the latest witnessed test-run over the current code carries a draft band on
  every slide. English or Spanish by `language.artifacts`. Invoke for "exec deck", "informe de
  aceptacion", "deck para el cliente", "acceptance report for the client".
allowed-tools: Read, Write, Glob, Grep, Bash
---

# uscha-exec-deck — executive acceptance deck

Turns what the engine measured about acceptance into one file a non-engineer can open anywhere.
It does not narrate, estimate or summarise: it wires the JSON of `exec-view` into a fixed
template. A deck built by hand passes every number through the person who typed it; this one
cannot. Read-only: it writes the datasets and the deck, nothing else.

<!-- uscha:orientation-block:begin -->
<!-- uscha kit: 2.31.0 -- generated region: edit tools/skill-blocks/, then run `python tools/gen-skill-blocks.py` (never this block by hand) -->

## Orientation markers (non-negotiable)

The operator must never have to ask "where am I?" or "what happens now?".

This skill is a **one-shot read-only readout**: its block IS the answer. It therefore does NOT
take the conversational close block — that would be exactly the padding this skill forbids.
It carries the two minimal markers instead.

**No statusline (kit 2.4.0): the visible reply IS the statusline.** On a surface with no live
statusline — Codex, pi, a plain terminal — this readout IS the operator's only signal, so it
MUST appear in the visible reply text, never only inside a collapsed tool-call log.

**Open with a breadcrumb:**

`[uscha · exec-deck · step <n> → <target>]`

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
<!-- uscha:orientation-block:end -->

## Contract

- **Source of truth:** the four datasets `qa_ledger.py exec-view` writes: `exec-acceptance.json`,
  `exec-capabilities.json`, `exec-status.json`, `exec-runs.json`. The deck reads ONLY these (and
  `language.artifacts` of `uscha.config.json`). It never reads `readiness` or the ledger itself:
  the readiness reasons and the freshness of the evidence arrive as `readinessReasons`,
  `evidenceCurrent` and `evidenceReason` in `exec-status.json`.
- **Template:** `exec-deck.template.html` (this folder): the page shell, the styles, the
  navigation and the English and Spanish copy tables. **Renderer:** `exec-deck-render.py`
  (Python 3.8, standard library only). The same datasets give the same bytes.
- **Eight fixed slides:** cover, at a glance, capabilities, the rule, what is open (12 criteria
  per slide; a message when none), run history (red runs shown), the two numbers (acceptance and
  readiness, with readiness's reasons: ALWAYS present), how to read it.
- **Evidence not current is shown, not hidden:** when `evidenceCurrent` is not `true`, every
  slide, the cover included, carries a "Draft: the evidence is not current" band with the
  reason. Never polish it away before handing the deck over: re-run the tests on the final
  code (`qa_ledger.py test-run`), then render again.
- **Nothing invented:** a field a dataset carries as `null` reads "not measured". No ledger
  means slides 2, 6 and 7 say so. No `ACCEPTANCE.md`: `exec-view` exits 2 and nothing is written.
- **Offline and safe to send:** no external resource of any kind (system fonts, inline CSS and
  JS), every dataset string HTML-escaped, arrow keys and buttons to navigate, and with
  JavaScript off or when printed the slides flow one under another (the browser's "Print to PDF"
  is the PDF path; no native PDF or PPTX).

## Flow

1. **Resolve the engine.** Use the first one that exists. `<skill-dir>` is the folder this SKILL.md was loaded from; its engine
   comes first because another copy can be older:
   - `<skill-dir>/../uscha-devloop/qa_ledger.py`
   - `./.claude/skills/uscha-devloop/qa_ledger.py` (per-project install)
   - `~/plugins/uscha/skills/uscha-devloop/qa_ledger.py` (Codex plugin, up to 2.30.0)
   - `~/.codex/skills/uscha-devloop/qa_ledger.py` (Codex raw-skills install)
   - `~/.claude/skills/uscha-devloop/qa_ledger.py` (Claude global install)
   - `~/.agents/skills/uscha-devloop/qa_ledger.py` (Codex / pi global install)

   (`<skill-dir>` below = the same folder, for example `.claude/skills/uscha-exec-deck/` per-project, or
   `~/.agents/skills/uscha-exec-deck/` / `~/.codex/skills/uscha-exec-deck/` /
   `~/plugins/uscha/skills/uscha-exec-deck/` / `~/.claude/skills/uscha-exec-deck/` global.)

2. **Derive the datasets**, from the project root (the ledger is `QA-LEDGER.json`, or the one the
   user points to):
   ```bash
   python3 <engine> exec-view --ledger QA-LEDGER.json --out reports/exec
   ```
   Exit 2 means there is no acceptance file: say so, write nothing and stop. A malformed
   `exec_view.capabilities` block is refused naming the key: show it and stop; do not render.
   To group the criteria into a client's promises, the project declares `exec_view.capabilities`
   in `uscha.config.json` (see `REFERENCE.md`); this skill never invents a grouping.

3. **Render the deck:**
   ```bash
   python3 <skill-dir>/exec-deck-render.py --data reports/exec
   ```
   It writes `reports/exec/exec-deck.html` (`--out` overrides), prints its absolute path on the
   `OPEN IT:` line and opens it in the default browser (`--no-open` suppresses that). Exit 2
   means a dataset is missing or malformed: nothing was written.

4. **Say what you rendered.** Surface the printed path and, if the deck is a draft, its reason
   (the band says it). Do not edit the HTML by hand and do not summarise its numbers in your own
   words: point the reader at the file.

## Rules

- **Zero computation in the skill.** If a slide looks empty, the datasets do not carry that
  source yet (truth-pass); it is not a gap to fill by hand.
- **`exec-deck.html` is a generated artifact.** Suggest adding `reports/exec/` to the project's
  `.gitignore` unless the project chooses to commit its client reports.
- **The deck is a view, not a gate.** It approves nothing; the human decides what a client
  receives.
