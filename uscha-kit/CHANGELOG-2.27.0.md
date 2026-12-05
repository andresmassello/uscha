# uscha-kit 2.27.0 -- `exec-view`, an executive acceptance view; the acceptance report stops dropping a family of criteria

Two changes, one cycle: a read-only verb that derives what a non-engineer reads from the acceptance file, the JUnit
report and the ledger (ADR-072, confirmed by the owner on 2026-12-05), and a fix to the acceptance emitter that had been
silently dropping the method-guard criteria from the report, with a check that keeps the two lists in step.

## a. `exec-view` (ADR-072, AC-EX-01..07, smoke T228)

`qa_ledger.py exec-view --ledger L --out DIR [--acceptance F] [--junit F ...] [--repo NAME] [--json]` writes four JSON
datasets, each `{"rows": [...], "meta": [...]}`:

- `exec-acceptance.json`: one row per criterion id, with its capability, area, status and text.
- `exec-capabilities.json`: the groups.
- `exec-status.json`: phase, loops, score, band, acceptance counts, next criterion, last run and last release, read from
  the ledger.
- `exec-runs.json`: the repo's test runs.

A criterion has one of five statuses: `green`, `red` (a failing testcase vetoes), `unmeasured` (skipped only, or no
report), `not-reported` (listed, named by no testcase) or `unlisted` (named by a testcase, not listed).

- **The grouping is the project's.** `exec_view.capabilities` in `uscha.config.json` (`{id, title, promise?, match}`) is
  validated by `init` and by the verb (T228 measures both); a malformed block is refused with the key named. With no block everything is one
  group, `all`; with one, a section no keyword reaches is `other`. Nothing is dropped.
- **A number it cannot read is `null`; a missing input is UNMEASURED with the reason.** No report: every row is
  `unmeasured`. No ledger: the status fields are `null`. No acceptance file: exit 2, nothing written.
- **It is a view, not a gate.** It reads the report files as they are and does not apply `readiness`'s witness or
  freshness rules: a stale or hand-written green reads green here. The report's own timestamp is shown so a reader can
  see its age.
- The default report discovery escapes the ledger's directory, so a path holding glob characters (`a[1]`) still finds
  `reports/junit/*.xml` (JDB14-01, fixed in round 2).
- One more subcommand: 77 (the published counts follow).

## b. The acceptance report names every listed criterion (AC-AR-01)

The acceptance emitter (`tests/blocks/acceptance__PYACC.py`) reads one sidecar per family through its `FAMILIES` table.
The table had no row for `.method-guard-cases.json`, so AC-MG-01..12 were measured by T209 and never reached
`reports/junit/uscha-acceptance.xml`. The row is added, and `ACCEPTANCE.md` gains the lines for AC-CX-01..07 and
AC-SK-08/09, which the report carried without a listing.

The new AC-AR-01 compares the two lists in both directions, by id. It is red when either side names an id the other does
not, red when `ACCEPTANCE.md` yields zero ids, and UNMEASURED when there is no `ACCEPTANCE.md`.

## Review (iterations 26 and 27, RV-70..75: code-review, judgment-day, improve)

Round 1 (two blind judges): 31 findings, none gated. The owner's confirmation of ADR-072 turned T228 red (it pinned the
unconfirmed mark), so round 2 followed a code fix: the pin, an `init` refusal case and the `a[1]` escape. Round 2 (one
judge): 12 findings, none gated. The claims that read stronger than the code were narrowed in Markdown, in
this release: the header rule (the nearest header, `##` or deeper), the witness bypass, the runs file with no chosen
repo, the relative-path bases, the `.uscha/.gitignore` the profiler may create (only in a uscha project), and what a
missing ledger block leaves `null`. The rest are listed below.

## Known limits (what 2.27.0 consciously leaves)

- With several repos and no `--repo`, `exec-runs.json` holds every repo's runs while the repo-specific status fields are
  `null`; an unknown `--repo` reads `null` with no reason line (JDA14-03, IM23-02, CR23-05, CR24-01).
- Not measured by T228: the `###` header rule, the several-repo and `--repo` branches, a live config under a glob-character
  path, and the tie of AC-EX-07's origin mark to the `model:` line (JDA15-01/02/04, CR24-02/03; ACCEPTANCE says so).
- The README subcommand list holds 75 names while the count reads 77; it was one short before this release (IM24-01).
- The `Suite run` field reads only the root element's `timestamp` (empty under a `<testsuites>` wrapper without one) and
  is `""`, not `null`, when absent (CR23-01, JDA14-07, JDB14-04). Mixed timestamp formats compare as strings (JDB14-05).
- An `--out` that is a file, or a locked output, raises a traceback instead of a named refusal, and can leave a partial
  set (JDA14-04, JDB14-07, IM23-05). A non-string `defaults.acceptance_file` raises `TypeError` (CR23-02).
- With no live config the `exec_view` block is ignored without a word (CR23-04). The verb exits 0 when the report is
  UNMEASURED, unlike `check-coverage` (IM23-04). NaN or inf in a hand-edited ledger yields invalid JSON (JDB14-06).
- AC-AR-01's id pattern is narrower than the engine's (`* [ ]` and `[X]` are not read) and it opens the file as strict
  UTF-8; its zero-ids and UNMEASURED branches have no test of their own (JDA14-05/06, JDB14-09, IM23-07).
- A `##` line inside a code fence resets the section; a duplicate id keeps its first occurrence without a word; the
  `checked` flag is parsed and unused (JDA14-08, JDB14-10, IM23-03). The `area` split is undocumented (IM23-06).
- The sidecars `.lock`, `.m`, `.race` and `.safe` have no `FAMILIES` row.
- Not checked: whether a reinstall's re-init keeps an `exec_view` block.
- AC-DF-01 and AC-TM-09 read UNMEASURED by design.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
