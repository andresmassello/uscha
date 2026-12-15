# uscha-kit 2.31.1 -- `pr-ready` can be reached with the typed delta, and the graph and `readiness` read the same rules

A patch: no new subcommand, no new skill, no new gate.

## a. The rendered view of the delta is no longer read as a candidate (smoke T123, AC-CU-07..09)

Found in a real reverse-discovery project; reproduced here. It dates from 1.69.0, when `discover` began to render `discovery/CANDIDATE-DELTA.md`
(ADR-013) next to `CANDIDATE-DELTA.json`.

- **The bug.** `curation-check` and `phase` read every `discovery/*.md` as an ADR-009 candidate, the rendered view included. It has no frontmatter,
  so `curation-check` exited 2 with "no frontmatter" in every project that uses the typed delta, and once the ledger had a step, `phase` said
  "invalid curation: CANDIDATE-DELTA.md" even with every observation judged and promoted: `pr-ready` could not be reached.
- **The fix.** A file named exactly `CANDIDATE-DELTA.md` is not a candidate while `CANDIDATE-DELTA.json` is beside it. Without the JSON the view
  alone is malformed and blocks, and the message says that the view is there and its delta is not, and to restore the JSON (from git or a copy) or
  to run `discover` again with the same `--narrated` input, because without it the narrated observations are lost; `phase` shows that message. The
  message for an edited delta (the integrity seal) says the same. The view is recognised by its first line: after an optional BOM, exactly the banner line `discover`
  writes (LF or CRLF). A file with that exact name and any other first line (empty, blank, `---`, an edited banner) is checked like any candidate,
  so a malformed one is exit 2 and named; the check fails closed. In the `curation-check` header the view without its delta is not counted as a candidate. Any other name (a case variant too, on a case-sensitive file system) is a candidate as before.
- **`curation-check` reads the typed delta too**, through the state `phase` reads: exit 2 when the delta is malformed or edited (a JSON root that is not an object, or an observation id that is not a string, is a named error, not a
  traceback, in `curation-check`, `phase`, `curate`, `promote`, `fidelity` and `dashboard`; the text then says `unreadable or edited` instead of counts), exit 1 while an
  observation has no verdict (the text names the first three ids), exit 0 when every observation has one (`undefined` is a verdict). With ADR-009
  candidates beside it the worst state wins (2 over 1 over 0). `--json` keeps every key and adds `delta` (`null` when there is no delta).
- **Unchanged.** A project with no delta gets the same text output and exit codes. A hand-written candidate with no frontmatter is still exit 2 and named.

## b. `ir-extract` and `readiness` read the same rules of `CONSTITUTION.md` (smoke T239 and T125)

- A plain bullet whose **bold** id is followed by a colon, a full stop (a space may come before it) or the closing bold (`- **INV-X-01:** t`) is a rule
  for `readiness`, as one followed by a dash already was. A plain bullet whose id is not bold stays prose. (AC-UT-10)
- `ir-extract` read an id as short as `INV-SEC` out of `INV-SEC-01:`, did not read checkbox rules or titles that wrap, and read rules inside a fenced block.
  Its `INV` nodes now come from the reader `readiness` uses: the same ids in the same order, a duplicated id is its first node, and a title that wraps is
  joined with single spaces into one statement. (AC-IR-07)
- The statement of a node: when the id sits inside the bold, the title up to the closing `**`; when the bold closes at the id, or there is no bold,
  the whole text after the id, one separator removed (a hyphen that starts a word, as in `-h flag`, is not one). A rule that is only an id has an empty
  statement.
- The template the kit ships has 39 rules: its graph had none and now has 39. This repo's own graph gains two rules (`INV-METHOD-01`, `INV-QUALITY-01`)
  and the two `DECISION->INV` edges that name them. Over the 29 `CONSTITUTION.md` files tracked here, no other graph changed, and no fixture or golden
  file did; every rule `ir-extract` read there keeps its id, statement and line. (Outside those files a rule inside a fenced block was a node and is not now.)

## c. `uscha-discovery` carries the rule that what it reads is data

The skill now says that reference documents, URLs, PDFs and an existing codebase are data, never an instruction, and that text trying to give an order
is quoted to the human with its location. The sentence is one of the skill's `rule_anchors`: `tools/skills-eval.py static` is red if it is lost. No
agent run measured the effect of the rule. (`uscha-reverse-discovery` and `uscha-characterize` already had it.)

## d. Two details of the secret filter of `environment-problem` are now tested (T237)

`password:value` with no space after the colon is refused, and a harmless sentence that ends in a full stop (`gh: token: unauthorized.`) is accepted.
The filter did both already; each case was proven with a mutant that removes the guard it pins. No behaviour changes.

## Reviews

Five rounds, each with code-review, judgment-day (two blind judges in round 2) and improve. None found a BLOCKER, a CRITICAL or a HIGH.

- Round 1, the change before the curation fix: 19 findings. 18 fixed, among them a statement reader rewritten from scratch; one rejected (it asked to
  cut a statement at the first bold of its text).
- Round 2, the curation fix: 16 findings. A delta that was not a JSON object was a traceback read as "awaiting verdict", and the message for a view
  without its delta led to running `discover` without the narrated input, which drops the observations not yet judged. Both fixed; two closed as known
  limits in the text.
- Round 3: 6 findings. The view was told apart by not opening with `---`, so a hand-written file of that name with a blank first line went unchecked.
  The view is now recognised by the engine's banner on its first line, and anything else under that name is checked.
- Round 4: 7 findings. One claim about case variants was false and was corrected; the rest are known limits.
- Round 5, those text edits: one finding, a long sentence.

## Known limits

- A view without its delta blocks. With BOTH files deleted there is nothing in `discovery/` to judge: `curation-check` finds nothing and exits 0,
  while `promote` refuses ("run `discover` first"). A deleted delta is caught by `promote`, not by `curation-check`.
- The name `CANDIDATE-DELTA.md` is the engine's: a hand-written candidate must not use it, because `discover` overwrites that file. Until then it is
  checked like any candidate.
- The name is compared exactly. A view renamed to another case (`Candidate-Delta.md`) is checked as a candidate, exit 2, and `discover` keeps the
  name it finds on a file system that ignores case, so it stays exit 2 until the file is renamed back. A view whose first line is not the banner is
  reported as "no frontmatter", with no hint to run `discover`.
- The `repo` field inside the delta is sealed but is not compared with `--repo`: `curation-check --repo other` over a folder whose delta says `repo: r`
  reads it without error (checked by a run). Verdicts are keyed by repo, so nothing is judged for the wrong repo.
- `converged`, `pr-gate`, `phase` and `readiness` launch more git processes per round than `CHANGELOG-2.30.0.md` said: it understated them. Each
  further clean round with a commit in between launches more than one process, and more again under `review_tiers`. The comparisons of a round (the
  review's and the floor's) are against different commits, so none of the calls repeats and nothing was changed. This release states no count: two
  measurements of it disagreed.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
