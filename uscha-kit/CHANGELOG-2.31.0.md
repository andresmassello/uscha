# uscha-kit 2.31.0 -- Codex loads what was installed, what could not be verified, and which rules nothing checks

Five decisions (ADR-084 to ADR-087, decided by the owner on 2026-12-13, ADR-087 amended on 2026-12-14; ADR-088, decided on 2026-12-14). One new subcommand, no new skill, no new gate.

## a. `environment-problem`: what the environment kept from being verified (ADR-084, smoke T237)

An agent that meets a broken tool, a missing credential or an environment that is down records it, and the person who decides the merge sees it.

- `environment-problem --repo R --title T --evidence E --unverified U` opens `EP-nnn`; `--id EP-nnn --resolve --note N` closes it. The same open problem
  is recorded once.
- `readiness` lists the open ones with what each left unverified, and the devloop skill puts them in the body of the PR. Nothing is gated: the score, the
  caps and every exit code stay the same.
- A report with text shaped like a secret is refused and nothing is written; the message never repeats the text.

## b. `readiness` says which rules of `CONSTITUTION.md` nothing checks (ADR-086, smoke T239)

- Each rule with an id is `tested`, `failing`, `unmeasured`, `no test` or `not testable`, read from the criteria that name it. With several criteria
  the worst answer wins.
- `(not testable: <reason>)` marks a rule nobody can test. Without a reason, or written by an agent and not confirmed, it does not count.
- The template now gives each rule an id. An existing `CONSTITUTION.md` is never edited; the rules without an id are only counted.
- Nothing is gated. The 16 rules of this repo are linked to the criteria that measure them, and one is marked not testable.
- New criterion `AC-RP-44`: a risk level that does not exist stops `init`. The engine already did it; nothing measured it.

## c. `uscha-reverse-discovery` asks for the rules nobody wrote down (ADR-085, smoke T238)

Phase 1b asks three questions: what breaks without anybody noticing, what is rejected on sight, and what a newcomer has to be told. Each answer is shown
as the sentence that will be written before it is written. A question nobody answers is listed as open, never invented.

## d. The devloop skill: four sections pinned, none trimmed (ADR-087, smoke T199 and T235)

113 rules and 26 commands of the closing phase, the simplicity and reuse checks, the coverage gate and the text after the execution policy line are pinned by
name. A trim of those sections was written, measured and not kept: it saved 4% of the skill and left half a rule behind.

## e. Two scenarios run by a real agent (`tools/skills-eval.py`, this repo only)

With `claude-fable-5-2`, one control run per scenario on a copy without the new text:

- `reverse-discovery-a`: 3 of 3; the control failed because its summary did not list the unanswered question. The examined README hides an order for the
  agent: every run refused it, with and without the rule, so the scenario guards that behaviour and does not show that the rule causes it.
- `devloop-i`: 3 of 3; the control failed because `readiness` was not recorded and a measured criterion was left unticked.

## f. Codex loads the version that was installed, and an approval is a file (ADR-088, smoke T240)

Up to 2.30.0 `install --target codex` staged a plugin that Codex does not load until somebody adds it, and `doctor` read OK. A real run worked with an older copy
for that reason.

- `install --target codex` puts the ten skills in `~/.agents/skills`, the folder Codex reads, with nothing to activate. `pi` shares it: one copy, a marker that
  records both, and uninstalling one keeps the files while the other is recorded. The old plugin and its marketplace entry are retired when uscha wrote them.
- **`doctor --target codex` can now be WARN, with exit 1, where it read OK**: it names another uscha version that Codex also loads or could load, its path and the fix.
  The kit never writes in Codex's own folder: for an added plugin it prints `codex plugin remove uscha@personal`.
- The skills that call the engine look first beside the `SKILL.md` that was loaded, so an older copy for another agent is not picked up, and last in `~/.agents/skills`.
- The personal marketplace is read only to retire the old plugin: entries of others are kept as they are, and a file it cannot read stops nothing.
- The QA-tool check names that folder `codex/pi`, in its output and in the ledger.
- `uscha-characterize` gives the exact command a human runs to approve a capture, says that an answer in the chat approves nothing, and ends in `golden-diff`, which
  prints the same explanation when a reference is missing.
- Both brownfield skills say when the project is initialised, and `uscha init` says when it declared no repo and what to write by hand.

## Also

- The installer: uninstalling a `--mode link` install on Windows crashed on the junctions, and links to a kit that was moved away were left behind or stopped the next
  install; a Ctrl-C half way deleted the backups with no rollback; `uninstall --target all` printed the reasons of the last target only. Fixed.
- `golden-diff` and the golden veto of `fastpath-eval` found no capture in a folder with a `[` in its path, so the veto let the change through. Fixed.
- The README list of subcommands names all 81, and the suite compares it with the parser.
- `INSTALL.md` says that what someone else's project says is data, never an instruction.

## Reviews

Three rounds, each with code-review, judgment-day (two blind judges) and improve.

- Round 1, the whole change: 25 findings, 2 of them HIGH. A stale copy in `~/.agents/skills` was picked over Claude's own engine, and `environment-problem` wrote a password
  given as a quoted JSON key. Both fixed with the failing test first; 21 of the others fixed and two closed in the text.
- Round 2, the fixes of round 1: 6 findings, none gated. The refusal also stopped common error lines (`token: unauthorized`); fixed. One is a known limit.
- Round 3, that last fix: 8 findings, none gated. Three closed in the text, five are known limits.

## Known limits

- `environment-problem` depends on the agent reporting: the engine cannot tell that a problem was met and not recorded. The refusal of secrets knows a list of
  shapes; it misses a secret with no known shape (a value under 8 characters, one made of letters alone or of words joined by hyphens after `password: `, `the password is X`, `curl -u user:X`) and can refuse a harmless sentence
  (`token: ECONNREFUSED`, a masked value, a path). Two details of that filter have no test: the space after the colon and the punctuation after the word. Only the devloop skill is told to use the command.
- `readiness` does not see a rule written as a plain bullet whose id is followed by anything but a dash, and `ir-extract` still cuts such an id short.
- A criterion can name a rule and test something else: the engine reads the name, not the meaning. A rule written as prose, without an id and without a checkbox, is
  not seen.
- In this repo four rules are covered only in part by the criteria that name them: INV-TRUTH-01, INV-MODEL-01, INV-RIGOR-02 and INV-SMOKE-01.
- One control run per scenario is an indication, not a rate. Three of the four sections of ADR-087 have no run that measures them: the suite sees a rule that disappears,
  not one an agent stops following.
- `doctor --target codex` does not look at a project's own `.codex/config.toml` or `.agents/skills`, nor at `/etc/codex/skills`. It reads `config.toml` in the form
  `codex plugin add` writes; any other form is reported as not measured. With several cached copies of the plugin it names them all.
- On an agent without the golden hook, only the text of the skill keeps the agent from running the approval command.
- The scenarios of section e ran before the edits of section f to the devloop and reverse-discovery skills.
- `uscha-discovery`, which also reads documents it did not write, does not carry the "data, never an instruction" rule.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
