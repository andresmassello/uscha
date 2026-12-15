# Uscha

**Spec-driven development for LLM coding agents.** *You bring the idea, the method builds
the rest.* Uscha gives a coding agent a spec to build against, a QA loop that converges
instead of looping forever, and a deterministic ledger that records what was **measured** —
never what was claimed.

> The agent executes · the method governs · evidence decides · the human approves.

**[uscha.dev](https://uscha.dev)** — the method, the five rules, the skills, the library
(the diamond thesis, how-it-works diagrams, essay, 2-day dev course, reference, paper).

**New here? Start with [First use: from install to one measured result](docs/FIRST-USE-EN.md)**
— one machine, one small repo, one criterion closed by a real test, and the merge left to you
([en español](docs/FIRST-USE.md)).

```bash
npx --yes @andresmassello/uscha@latest install --target claude   # Claude Code
npx --yes @andresmassello/uscha@latest install --target codex    # Codex
npx --yes @andresmassello/uscha@latest install --target cursor   # Cursor
npx --yes @andresmassello/uscha@latest install --target copilot  # VS Code / GitHub Copilot
npx --yes @andresmassello/uscha@latest install --target gemini   # Gemini CLI
npx --yes @andresmassello/uscha@latest install --target cline    # Cline
npx --yes @andresmassello/uscha@latest install --target pi       # pi (Earendil)
npx --yes @andresmassello/uscha@latest install --target all      # every target at once

npx --yes @andresmassello/uscha@latest doctor --target all
```

The ten skills implement the **Agent Skills** standard, so the last five targets are the same
skills placed under each agent's own documented root. Honest scope: only Claude Code and Codex
have been exercised against a real agent — for the rest, that they load is a *documented
expectation, not a measurement*. What is measured is that the files land where each agent
documents reading them and that `doctor` reads them back. INV-GOLDEN-01 is mechanically
enforced only on Claude Code (a blocking PreToolUse hook); everywhere else `doctor` reports it
as `advisory` rather than implying a guard it cannot see.
(`both` stays a legacy alias for codex+claude.) Then, in your project:

```bash
npx --yes @andresmassello/uscha@latest init
```

Requires **Python 3.8+** on the machine (the engine is Python stdlib — no pip installs, no
runtime dependencies). The npm package is a thin router; the canonical installer is
`uscha-kit/install-uscha.py`. `init` also writes a minimal, per-repo-type `.gitignore` when the
project has none (kit 2.4.0) — it never lists `reports/`, the ledger's own evidence.

The kit declares no dependencies and installs none. Since kit 2.7.0 (ADR-052) `install` ends
with an **extras report** and the installer's `doctor` repeats it as an advisory section: how
the dev loop's QA tools (`code-review`, `judgment-day`, `improve`, the kit default order) resolve
on the target machine — through the engine's own resolver, so `code-review` reads "assumed,
harness-provided, not measured" — and whether the optional engram (uscha does not require it)
is present, with the commands to add it. Present means usable from Claude: the engram plugin
installed and enabled, or an MCP server named `engram` in the Claude configuration; a bare
binary on PATH reads "binary found, not wired into Claude". The MCP check reads only the Claude
configuration, for `--target codex` too. It only reports: it installs nothing, asks nothing and
runs none of the commands it prints, and it never changes an exit code.

**Kit v2.31.1** <!-- uscha:version --> · [uscha.dev](https://uscha.dev) ·
[changelog](https://github.com/andresmassello/uscha/blob/main/uscha-kit/CHANGELOG.md)
(the per-release changelogs live in the repo, not in the npm tarball)

---

## The problem it solves

An agent will tell you the tests pass. It will tell you the feature is done. It is often
right — and when it is wrong, you find out in production.

Uscha refuses to take the agent's word for anything. Every claim that matters has to be
backed by a report the agent did not write: a JUnit file, a coverage report, a linter's
output. For tests that is enforced, not hoped for (2.10.0): the engine runs the test command
your project DECLARED (`test-run`), records the run, and its gates honor only the JUnit and
coverage files that run wrote — a report written, copied or edited by anyone else is not
evidence. What stays trusted is the declared command itself: a config line a reviewer reads. **Facts block; guesses advise.** A checkbox ticked by hand is recorded as
`narrated` and does not close a criterion. A test named after that criterion, green, in a
report a recorded `test-run` wrote — that closes it.

The result is a readiness score you can actually trust, because you can click any number
and see which file, which test, and when.

## What you get

**Ten skills** that drive the method end to end:

| Skill | What it does |
|---|---|
| `/uscha-discovery` | Idea → spec package (CONTEXT, SPEC, ADRs, CONSTITUTION, ACCEPTANCE) |
| `/uscha-adr-refine` | Known feature → ADR + ACCEPTANCE, by interrogating you first |
| `/uscha-reverse-discovery` | Existing system → facts + typed candidates in quarantine; never promoted without a human verdict (brownfield) |
| `/uscha-characterize` | Capture a golden suite of current behavior before touching it |
| `/uscha-devloop` | Plan → build → severity-gated QA loop → PR (stops at the merge) |
| `/uscha-rubric` | Grade the non-testable (conventions, ergonomics) against a versioned rubric |
| `/uscha-sysdoc` | Generate a system deck from the ledger |
| `/uscha-mirador` | Bird's-eye HTML dashboard: readiness, trail, acceptance, loops |
| `/uscha-status` | One-line progress readout, in chat |
| `/uscha-exec-deck` | Client-facing acceptance deck (HTML, offline, EN/ES) rendered from the measured datasets; marked as a draft when the evidence is not current |

**A measurement engine** (`qa_ledger.py`, 81 subcommands, Python stdlib) that ingests
evidence from **11 language stacks** — maven, gradle, ant, python, node, go, rust, dotnet,
cpp, swift, flutter — and computes a readiness score with hard caps and visible provenance.

## Compatibility matrix

The target and install-path columns mirror `TARGETS`/`SKILL_ROOTS` in the installer. The
*exercised* column is editorial, not generated: last updated 2026-09-20 (ADR-049).

| target | agent | installs to | INV-GOLDEN-01 | exercised against a real agent |
|---|---|---|---|---|
| `codex` | Codex | `~/.agents/skills` (shared with `pi`) | advisory | **yes** |
| `claude` | Claude Code | `~/.claude/skills` | **enforced** (PreToolUse hook, best-effort) | **yes** |
| `pi` | pi (Earendil) | `~/.agents/skills` (shared with `codex`) | advisory | no — placement + read-back only |
| `cursor` | Cursor | `~/.cursor/skills` | advisory | no — placement + read-back only |
| `copilot` | VS Code / Copilot | `~/.copilot/skills` | advisory | no — placement + read-back only |
| `gemini` | Gemini CLI | `~/.gemini/skills` | advisory | no — placement + read-back only |
| `cline` | Cline | `~/.cline/skills` | advisory | no — placement + read-back only |

**"Exercised" is the column that matters.** For every target but Claude Code and Codex, what
is measured is that the ten skills land where that agent documents reading them and that
`doctor` reads them back — *that they load is a documented expectation, not a measurement.*
INV-GOLDEN-01 is mechanically attempted only where a blocking pre-tool hook exists; everywhere
else `doctor` reports `advisory` rather than implying a guard it cannot see.

| OS | how it is verified | status |
|---|---|---|
| Linux | CI matrix (py3.8 + py3.13) + local WSL | **measured** |
| Windows | CI matrix (py3.8 + py3.13) + native local | **measured** |
| macOS | measured in CI up to 2.25.0, whose tag was red on it; **unsupported since 2.25.1** (ADR-071) | not measured, not claimed |

## The loop, in short

1. **Model first.** `/uscha-discovery` (new) or `/uscha-adr-refine` (known feature) writes
   the spec package. No code until the package exists.
2. **Build.** `/uscha-devloop` implements against the SPEC, with tests as a guardrail.
3. **QA loop.** Independent review passes (maker ≠ checker) run until the change
   **converges** — findings at or above the severity gate are fixed, the rest go to
   `ISSUES-DEFERRED.md` with their evidence. Since 2.11.0 the engine witnesses each review
   (`review-start` stamps the tree it starts on): a gated finding closes only on a later clean
   review of different source, or -- since 2.14.0 -- by the deferral of its own id, confirmed by a
   human (ADR-060); and the last review of each tool must have seen the code on disk now
   (ADR-056). Since 2.16.0, with `review_tiers` declared, the review effort follows the change:
  a tier from path globs, a scope assigned at `review-start`, a fix re-reviewed on its diff by
  the tool it outdated, findings counted once, and a round cap (ADR-062). Converge, don't
  chase zero.
4. **Readiness.** One score, one screen: acceptance (measured) 30 · static gate 20 ·
   ADR 15 · coverage 15 · convergence 10 · integration 10, with hard caps that say *why*
   they bit and whether the threshold was your requirement or the kit's default.
5. **You decide.** The agent proposes, measures and stops at the PR. Merging is a human act,
   and so is lifting an escalation: since 2.12.0 those commands need `--human`/`--note` and
   refuse inside Claude Code's shell, and a hook keeps a PR a draft while the gate is red
   (ADR-058).

## Static analysis, witnessed (`static-run`, 2.28.0)

Linter evidence is held to the same rule as test evidence (ADR-073). Declare the analyzers your
project runs, per repo, in `uscha.config.json`, and run one verb:

```
python qa_ledger.py static-run --repo backend-api
```

`static-run` runs every entry of `static_commands`, in order, whatever the earlier ones exit
(analyzers exit non-zero when they find something, so a list, not `&&`). A string runs through the
shell, a list runs as argv. It ingests only the reports **those commands wrote** and records the
run (`SR-n`) with the tree it measured; findings never move its exit code, they go through the
severity gate. `readiness` counts a linter step only while its run is still at the current tree and of the declaration resolved now,
and a report put there by hand (`ingest-gate`) is shown as `unwitnessed`: it never counts as clean, and its gated findings keep blocking until a `static-run` **rewrites each of its report paths clean** and lifts it (except a red recorded by 2.27 or earlier without per-path results: its only exits are a later legacy clean record or the human exception) (an analyzer that exits 0 and writes nothing, a report left unchanged, a rejected report, or a tool dropped from `static_commands`, never clears a red; a human `floor-exception --tool static` in force suspends it). The kit
installs no analyzer and has no default command: nothing declared reads UNMEASURED, and `doctor`
names the repos that declare none. **Static analysis is also part of the completion floor** (ADR-073 amendment D): a project cannot reach READY, `check-terminado` or `pr-ready` unless every lint-capable repo has a COMPLETED `static-run` at the final tree or a human `floor-exception --repo R --tool static`. A project finished before 2.28.0 that declares no `static_commands` therefore reads not-READY until it declares them and runs `static-run` (or a human records the exception).

**Maven (SpotBugs + FindSecBugs).** Add the plugin to the POM with XML output on, then declare the goal:

```xml
<plugin>
  <groupId>com.github.spotbugs</groupId>
  <artifactId>spotbugs-maven-plugin</artifactId>
  <configuration>
    <xmlOutput>true</xmlOutput>
    <plugins>
      <plugin>
        <groupId>com.h3xstream.findsecbugs</groupId>
        <artifactId>findsecbugs-plugin</artifactId>
        <!-- pin a current version -->
      </plugin>
    </plugins>
  </configuration>
</plugin>
```

```json
{"name": "backend-api", "path": "backend-api", "type": "maven",
 "static_commands": ["mvn -B -q compile spotbugs:spotbugs"]}
```

The report the engine reads is `target/spotbugsXml.xml` (FindSecBugs findings are split out under
their own tool name). If your build writes it elsewhere, add `"static_reports": {"spotbugs": "path/to/spotbugsXml.xml"}` (a path that is source code, such as `src/App.java`, is refused).

**Python (ruff + mypy).** Both write where the engine looks (`reports/ruff.json`, `reports/mypy.txt`);
make sure `reports/` exists:

```json
{"name": "tooling", "path": ".", "type": "python",
 "static_commands": ["ruff check --output-format json . > reports/ruff.json",
                     "mypy src > reports/mypy.txt"]}
```

The same two entries chained with `&&` would skip `mypy` the moment `ruff` finds something; the list
runs both. A report of 0 bytes counts only when the command that wrote it exited 0: a tool that never starts leaves an empty redirect target and a non-zero exit, so it is named in `missing` instead of reading as a clean `mypy`; a `mypy` report also needs mypy's own summary line (`Success: no issues found ...`), so do not pass `--no-error-summary`. Other stacks use their own globs (see `uscha-kit/REFERENCE.md`).

## What makes it different

- **Measured beats narrated.** An acceptance criterion closes on a green test that carries
  its name — never on a checkbox. Stale evidence (a report whose run measured a different
  source tree) and unwitnessed evidence (a report no recorded `test-run` wrote) are
  discarded, not honored — re-derived every time a gate reads them.
- **Absence is not success.** A gate that never ran scores `UNMEASURED`, which is
  deliberately *not* the same as a measured zero — and it is not silently forgiven either.
- **Receipts.** Every number in the dashboard traces to its evidence: which testcase, which
  report, which timestamp.
- **Anti-ceremony.** Gates stay quiet by default and collapse into one verdict line. The
  method is enforced by the engine, not by asking the agent to be disciplined.
- **Model-agnostic.** The engine never reads tokens, model names or vendor telemetry. Any
  model-reported number enters through an adapter, never the engine.
- **Field truth for greenfield.** In a new system every test payload was invented by the
  agent that wrote the code, so `corpus-run` scores a corpus of REAL inputs against the
  real command and persists the percentage as a fact — advisory until the project
  declares a budget, a blocking gate once it does (ADR-046).
- **Evidence is executed, not narrated.** The smoke run is a report the project's tool
  writes, not a paragraph an agent types (unlike test reports, a smoke report is still read
  by path — not yet witnessed by a recorded run, ADR-055): `smoke-ingest` reads `{"checks": [{"name",
  "ok", ...}]}`, a failed check blocks like any fact gate, and an empty or malformed
  report is refused rather than scored (ADR-047).

## The diamond — specs are the source code, end to end

Uscha closes a cycle most spec-driven tools only walk halfway. The **spec package plus its
behavior ledger** is the canonical asset of a system; the code is a regenerable build artifact.
An LLM compiles the package into code under a validated contract; reverse discovery decompiles
existing code back into *curated* specs — passing, mandatorily, through the one step no
automatic tool can perform: a human verdict.

```
                THE ASSET (solid) ── it appreciates with every model generation
          ┌───────────────────────────────────────────────────────────────┐
          │   SPEC PACKAGE  +  BEHAVIOR LEDGER  +  IR                     │
          │   SPEC · ADRs · ACCEPTANCE · CONSTITUTION                     │
          │   verdicts: preserve · fix · undefined                        │
          └──────────────┬─────────────────────────────▲──────────────────┘
                         │                             │
        FORWARD          │                             │          REVERSE
        the LLM compiles │                             │   reverse discovery
                         ▼                             │
   ┌─────────────────────────────────────┐   ┌─────────┴─────────────────────┐
   │ compile-validate — output contract, │   │ CURATION · the human gate     │
   │   mechanical only, model-blind      │   │ candidate ─▶ verdict ─▶ ledger │
   │ withheld ORACLE — authored BEFORE   │   │ no verdict → PR blocked,      │
   │   compiling, never in the prompt    │   │   the candidate is NAMED      │
   └─────────────────┬───────────────────┘   └─────────▲─────────────────────┘
                     │                                 │
                     ▼                                 │
   ┌ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┐   ┌─────────────┴─────────────────────┐
     CODE (dashed) — build artifact,      │ discover · golden capture         │
     regenerable, disposable          ───▶│ candidates: typed evidence        │
   └ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┘   │   + confidence                    │
                                          └───────────────────────────────────┘
                                            ▲ also enters here: any LEGACY
                                              system (= 100% drift)

   round trip · bench-roundtrip — how much of the asset the reverse organs re-anchor
   from the compiled code: 0.815 measured (12 archetypes) — names AND behaviour
```

**What each arrow is, in the engine (81 subcommands, all measured):**

| Leg | Subcommands | What it establishes |
|---|---|---|
| Asset → typed graph | `ir-extract`, `ir-render` | the whole package becomes one canonical IR (M2, ADR-015) — deterministic, `UNTYPED` is a measurement not an error |
| Forward, the compiler | `compile-validate`, `compile-ingest` | any model produces code; the engine validates the output contract and never compiles (M3, ADR-016) |
| Forward, is it the *same* system? | `bootstrap-oracle`, `bootstrap-variance`, `bench` | a withheld oracle judges blind compilations — **12 archetypes, 8 PASS · 4 PARTIAL (measured September 2026)**, four blind compilers across two vendors (Haiku · Sonnet · Opus · OpenAI Codex `gpt-5.5`), JS included (M4/M5, ADR-017/018/028/029/042) |
| Reverse, facts | `discover`, `golden-diff` (+ the `/uscha-characterize` skill) | system map + mechanically captured golden; typed candidate observations with evidence class (M1, ADR-013) |
| Reverse, the human gate | `curate`, `promote`, `curation-check`, `bench-curate` | one verdict per candidate, append-only ledger verified against git; unjudged → `pr-ready` blocked naming it (ADR-009/010, INV-CURATION-01) |
| Fidelity, honestly | `fidelity`, `roundtrip`, `bench-roundtrip`, `bench-r2` | per-compiler fidelity vector, id-level round trip, recoverability **0.815**, and the **noise floor** under every variance claim (ADR-014/022/027/030) |

**Read the numbers the way the repo does.** 8 of 12 archetypes (measured September 2026; four blind compilers — Haiku, Sonnet, Opus and OpenAI Codex gpt-5.5) regenerate to the same system
under an oracle the compilers never saw — that is the closed loop working. It was 9 of 12 until
1.99.0, when a fourth compiler from a second vendor read one genuinely ambiguous sentence in
`transformer` the other way and lost a case the three Claude-family models had agreed on
(ADR-042). The number went down because the bench got harder, and the whole point of the arm was
to let it. Since 2.2.0 that headline is a **derived fact**: `qa_ledger.py facts` counts the verdict
rows of `DIAMOND-BENCH.md` — the report `bench` generates over the committed fixture — into
`SYSTEM-FACTS.json`, and `facts --check` compares every published copy of it against that count.
It was added because the project's own homepage said 9/12 for nine releases after the number
moved, and every one of those releases was green: the claim sat in one HTML element and its noun
in the next, where the gate could not see it. 0.815 is the mean *recoverability* of the asset from compiled code counting only
static and behavioural footing. It read **0.062** until 1.90.0, with the behaviour dimension
`UNMEASURED`, because no oracle case carried an AC tag — a named absence, not a zero. The 12
bench oracles are now curated per case (`ORACLE-TAGS-CURATED.json`, human-authored; payloads and
expectations untouched), so the dimension is measured and the number says the reverse organs
anchor **names and behaviour**; it read 0.828 over three compilers and 0.815 over four, because
an entry's recoverability is the mean over its compilations. Every number is published rather
than smoothed, and what moved between them was the tagging and the arm, not the code under test.
And `bench-r2` measured
that same-model reruns differ structurally about as much as different models do (aggregate
`NOISY`) — so one earlier variance narrative was **retracted**. Every claim above is a subcommand
you can run; every unmeasured part is labeled. That honesty is the method applied to itself.

Every verdict above is tied to a named criterion, and every one a human judged is tied to the
person who signed it — the ledger itself, `bench-curate --human` for the compiled artifacts, and
the `origin: agent` markers that record which specification items the agent proposed versus the
human decided.

→ The full thesis, with before/after diagrams and the REAL vs VISION vs REJECTED table:
**[uscha.dev/diamond](https://uscha.dev/diamond)** · the mechanism, in three diagrams:
**[uscha.dev/how](https://uscha.dev/how)**

---

## Documentation

- **[`uscha-kit/INSTALL.md`](uscha-kit/INSTALL.md)** — full install guide (npm, git, plugin)
- **[`uscha-kit/README.md`](uscha-kit/README.md)** — kit reference: configuration, every
  subcommand, the readiness KPI, the simplicity and rebuild gates
- **[`uscha-kit/REFERENCE.md`](uscha-kit/REFERENCE.md)** — the per-feature sections, one per ADR:
  commands, exit codes, what gates and what only advises
- **[`docs/`](docs/)** — the long deck, the operator's playbook, a skills reference and a
  one-pager (ES + EN)
- **[`docs/adr/INDEX.md`](docs/adr/INDEX.md)** — every architecture decision, grouped by who
  needs it, with a five-ADR reading order for a newcomer
- **[`docs/paper/`](docs/paper/)** — the method written up as a paper

Each release ships a `uscha-kit/CHANGELOG-X.Y.Z.md` explaining what changed and why.

## Developing Uscha itself

This repository is the source of the kit, and the method is applied to itself: it carries
its own `uscha.config.json`, `ACCEPTANCE.md` and `CONSTITUTION.md`, and its readiness is
measured by the same engine it ships.

```
uscha-kit/              # canonical source of the kit
  .claude/skills/       #   the 10 skills + qa_ledger.py (the engine's entry; the body is _qa_ledger_impl.py)
  templates/            #   CLAUDE.md · CONSTITUTION.md · scripts · docs/adr
  tests/smoke-engine.sh #   the suite every engine change must pass
docs/                   # published artifacts (ES/EN twins) + the paper
audits/                 # adversarial audit outputs
```

The rules are in [`CLAUDE.md`](CLAUDE.md). The short version: no doc may claim what the
engine does not do; the ES and EN twins travel together; every engine change carries a
smoke test; and a PreToolUse hook stops the agent from writing a `.approved` golden.
**Scoped honestly**: that hook is a *best-effort* guard and it is registered on the Claude
target only — it decides on the file PATH a call names (the path argument of Write/Edit/
MultiEdit/NotebookEdit, a path token in a Bash command), never on code that merely mentions the
suffix such as a Java enum constant, so an indirect write (a script that assembles the
filename, a symlink) gets through, and every other target reports `golden_guard:
advisory`. The MEASURED control is `golden-diff`, which compares bytes. A second hook,
`guard-pr-gate.py` (2.12.0), keeps a pull request a draft while `pr-gate` reads red -- same
scope, same honesty: Claude only, text only, and `doctor` reports `pr_guard`.

## History

Born as a methodology for working with Claude Code, distilled with the Böckeler principle
(computational blocks, inferential advises), and put through two adversarial audits (231
agents) that found the central principle **inverted in the code** — 1.3.0 flipped it right.
The details are in `audits/` and in the changelogs.

## License

MIT — see [`LICENSE`](LICENSE).
