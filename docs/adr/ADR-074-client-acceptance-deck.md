---
governs:
  - uscha-kit/.claude/skills/uscha-exec-deck/SKILL.md
  - uscha-kit/.claude/skills/uscha-exec-deck/exec-deck.template.html
  - uscha-kit/.claude/skills/uscha-exec-deck/exec-deck-render.py
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - tools/skill-blocks/skills.json
model: not-needed -- a read-only view with no lifecycle and no gate; its two new engine fields reuse predicates the engine already has (readiness's reasons and the evidence-freshness rule of readiness and the floor), and drift between the deck and the engine is covered by T228 assertions that compare against readiness, not by a model (confirmed: 2026-12-09)
---
# ADR-074: An executive acceptance deck -- a fixed-template skill renders the four `exec-view` datasets into one self-contained HTML deck

## Status: Accepted -- decided by the owner on 2026-12-09 (an `adr-refine` interview, nine questions); not yet implemented.

The criteria `AC-ED-01..11` and `AC-EX-08..09` are in `ACCEPTANCE.md` (unchecked), to be measured by T230 (the deck) and T228 (the two engine fields).
They claim nothing the suite does not yet run (repo rule 2). Narrative for the datasets: ADR-072, amended by this ADR.

## Context

ADR-072 gave a non-engineer's view of acceptance as four JSON datasets and left rendering to the consumer. The consumer that matters is a client,
a manager or a steering group, and what they receive is a deck. A manual demo deck built on 2026-12-09 from this repo's own `exec-view` output
served as the design reference; it was hand-made, so every number in it passed through the person (or model) that made it. That is the failure
the method exists to prevent: the deck must be derived, not narrated.

Options considered for who renders:

- **A) A fixed template and a script** that injects the four datasets into one HTML file, as `uscha-mirador` does.
- **B) A skill that instructs the agent to build a claude.ai Slides artifact.** Rejected: it depends on claude.ai, does not run on Codex or pi,
  and the numbers pass through the model (narration).
- **C) Both.** Rejected: double maintenance for the same output.

## Decisions

1. **Who renders: a fixed template (option A).** `exec-deck-render.py` injects the four `exec-view` datasets (`exec-acceptance`, `exec-capabilities`,
   `exec-status`, `exec-runs`) into `exec-deck.template.html` and writes one self-contained HTML deck. It is deterministic, offline and uses only the
   Python 3.8 standard library; no number passes through a model. It follows the mirador precedent (`mirador.template.html` + `mirador-render.py`:
   the skill wires, it does not calculate). Rejected: B and C above.
2. **Where it lives: a new skill, `uscha-exec-deck`**, a sibling of mirador, holding `exec-deck.template.html` and `exec-deck-render.py`. The skill
   runs `exec-view`, injects, writes and opens the file. It is the tenth skill: it needs an entry in `tools/skill-blocks/skills.json`, the generated
   orientation blocks (`python tools/gen-skill-blocks.py`, T152), the ADR-045 version marker, and the published "nine skills" counts moved to ten
   (truth-pass, facts gate). Rejected: a deterministic mode inside `uscha-sysdoc` (sysdoc is agent-authored narrative; mixing the two breaks "wires,
   not calculates"), and an engine flag `exec-view --render deck` (it contradicts ADR-072 and puts HTML in the engine).
3. **The slide set is fixed, eight slides.** (1) Cover: the result in one line and the report's date. (2) At a glance: green, not green, last run,
   last release. (3) Capabilities: a bar per capability with its title and promise, from the project's `exec_view.capabilities`. (4) The rule: green
   means a test names the criterion and passed. (5) What is open: every non-green criterion with its status, paginated 12 per slide; with zero open it
   says so. (6) Run history, red runs not hidden. (7) Two numbers: acceptance and readiness, with readiness's reasons; ALWAYS present. (8) How to
   read it: the five statuses (green, red, unmeasured, not-reported, unlisted) and "a view, not a gate". Rejected: readiness as an opt-in slide, because
   it would let a polished deck reach a client with the process not closed, which is the narrated optimism the method forbids.
4. **Readiness reasons come from `exec-view`.** `exec-status.json` gains `readinessReasons`: the same reasons `readiness` prints, as plain text. The
   deck reads ONLY `exec-view` datasets. Rejected: the skill also injecting `readiness --json`; that ties the template to an output never designed as a
   client contract, and a change in `readiness` would break a client's deck with no test seeing it.
5. **Stack and external resources: none new.** The kit's declared stack (Python 3.8+ standard library; HTML, CSS and JS inline). ZERO external
   resources: system fonts, no Google Fonts, no CDN. A client opens the file offline, as a mail attachment or on a locked network, and it must look the
   same; it must not tell a third party the report was opened. Rejected: Google Fonts.
6. **Evidence not current is shown, not hidden.** If the evidence does not come from the latest witnessed `test-run` over the current code, every
   slide (cover included) carries a "Draft: the evidence is not current" band with the reason. `exec-view` computes it and adds `evidenceCurrent`
   (bool) and `evidenceReason` (text) to `exec-status.json`, using the existing freshness rule. Rejected: (A) rendering with only the date, which lets
   a stale green reach a client unnoticed; (C) refusing to render unless `--draft`, which blocks the legitimate mid-project preview.
7. **Dirty cases.** No `ACCEPTANCE.md`: `exec-view` exits 2, the skill writes nothing and says why. No JUnit report: every row is unmeasured and the
   deck renders with the band ("no test report"). No ledger: slides 2, 6 and 7 show "not measured", never an invented value. A malformed
   `exec_view.capabilities` block: refused naming the key, no deck. Many open criteria: 12 per slide. Criterion text with HTML or `<script>`: always
   escaped, because the file opens on the client's machine.
8. **Language of the fixed copy** (titles, labels, the status explanation): an English and a Spanish table in the template, chosen by the project's
   `language.artifacts`, default English. An unknown language falls back to English with a note. A third language is one more table, with no layout
   change. Criteria texts are shown as written. Rejected: English only, which forces hand translation per Spanish-speaking client.
9. **Model: `not-needed`** (repo rule 12), confirmed by the owner on 2026-12-09; the reason is in the frontmatter.
10. **Output.** `reports/exec/exec-deck.html`, next to the datasets, overridable with `--out`. Navigation by arrow keys and buttons. With JS off, or
    when printed, the slides flow one under another, so the browser's "Print to PDF" works.

## Reasons

- A deck whose numbers come from the datasets, byte for byte, can be trusted by the person who receives it; a hand-made one cannot.
- Splitting engine (datasets) and skill (rendering) keeps ADR-072's line: the engine measures, the consumer presents.
- Showing the process state (readiness and its reasons) and the freshness of the evidence on every deck makes it impossible to hand over a polished
  green that the method itself would not accept.
- Offline and zero external resources make the file safe to send anywhere and reproducible.

## Consequences

+ A client or manager gets one file that opens anywhere, is the same every time for the same inputs, and says when it is a draft.
+ Two engine fields (`readinessReasons`, `evidenceCurrent`/`evidenceReason`) reuse existing predicates; no new rule is invented.
+ English and Spanish ship together; a third language is a table.
- A tenth skill: one more `SKILL.md`, generated blocks, a version marker and the published skill counts move, at the release.
- The template is a second rendering surface to keep honest: T228 and T230 assertions compare it against the engine.
- Print to PDF is the only PDF path; no native PDF or PPTX.

## Out of scope

- Native PDF or PPTX export (printing to PDF covers it).
- Client branding (logo, colors): left for later.
- Publishing, sharing or sending the deck.
- Coverage or static-finding detail.
- Languages beyond English and Spanish.
- The Slides artifact route.

## Dependencies

ADR-072 (`exec-view`, amended by this ADR) and ADR-045 (the skill version marker). Nothing external.

## Implementation Plan

- Affected paths: `uscha-kit/.claude/skills/uscha-exec-deck/` (new: `SKILL.md`, `exec-deck.template.html`, `exec-deck-render.py`),
  `uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py` (`exec-view`: `readinessReasons`, `evidenceCurrent`, `evidenceReason`),
  `tools/skill-blocks/skills.json` and the regenerated orientation blocks, `uscha-kit/REFERENCE.md`, the published "nine skills" claims (via the
  facts gate), `docs/adr/INDEX.md`, `ACCEPTANCE.md`, a new suite block T230 plus the T228 additions, the changelog.
- Patterns: `uscha-mirador` (template + renderer, "wires, not calculates"); `readiness` for the reasons and the evidence-freshness rule (the same
  predicate, not a copy); the ADR-045 marker and `gen-skill-blocks.py` for registration.
- Tests: RED first, one case per criterion. T230 runs the renderer over fixture datasets with known values; the T228 additions compare the two
  engine fields against `readiness` over a throw-away repo (after a `test-run`, after a source edit, with no run).

## Verification

- [ ] AC-ED-01 - deterministic: the same datasets give byte-identical HTML.
- [ ] AC-ED-02 - zero external resources: no `http(s)://` in `src`, `href`, `url()` or `@import` of the output.
- [ ] AC-ED-03 - every number in the deck comes from the datasets: a fixture with known values, each asserted present.
- [ ] AC-ED-04 - a criterion text containing `<script>` comes out escaped.
- [ ] AC-ED-05 - with `evidenceCurrent` false the draft band is on every slide with the reason; with true it is absent.
- [ ] AC-ED-06 - the readiness slide is always present, with the reasons from `readinessReasons`.
- [ ] AC-ED-07 - the open criteria are paginated 12 per slide; zero open gives the "none open" message.
- [ ] AC-ED-08 - the language follows `language.artifacts` (en/es); the default is English; an unknown language falls back to English with a note.
- [ ] AC-ED-09 - with no `ACCEPTANCE.md`: exit 2 and nothing written. With no ledger: "not measured", never an invented number.
- [ ] AC-ED-10 - the renderer imports only the Python 3.8 standard library (an import scan).
- [ ] AC-ED-11 - the skill is registered: `skills.json`, the generated blocks, the dated version marker, and the published counts say ten skills.
- [ ] AC-EX-08 - `readinessReasons` equals the reasons `readiness` prints.
- [ ] AC-EX-09 - `evidenceCurrent` agrees with `readiness`'s freshness: true right after a `test-run`, false after a source edit, false with no run.
