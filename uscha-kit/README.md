# uscha-kit

**Kit version:** v2.31.1 <!-- uscha:version --> · **[uscha.dev](https://uscha.dev)**

Spec-driven orchestrator + multi-repo QA for Claude Code, with a deterministic ledger.
**Ten skills** (`uscha-discovery`, `uscha-adr-refine`, `uscha-devloop`, `uscha-sysdoc`, `uscha-reverse-discovery`,
`uscha-characterize`, `uscha-rubric`, `uscha-mirador`, `uscha-status`, `uscha-exec-deck`) and a measurement engine (`qa_ledger.py`).

**Who it's for:** a solo operator carrying ONE non-trivial or risky change, kept
honest by a deterministic ledger and a human gate at the merge. It is NOT for trivial
changes (a one-liner runs build+test and that's it).

## What's inside

```
uscha-kit/
?? INSTALL.md                   # install guide: npx, Codex, Claude Code, alternatives
?? REFERENCE.md                 # the per-feature sections moved out of this README (one per ADR)
?? install-uscha.py             # canonical installer used by npm/npx
├─ uscha.config.json            # config: repos, thresholds, commands
├─ hooks/
│  ├─ block-approved-writes.py     # PreToolUse: best-effort block on writing a golden, judged on file paths (Claude only)
│  ├─ guard-pr-gate.py             # PreToolUse: a PR stays a DRAFT while the gate is red; the agent cannot confirm its own method exit (Claude only)
│  └─ stop-method-guard.py         # Stop: a turn cannot end over blocking drift from the method (Claude only, ADR-069)
├─ templates/
│  ├─ CLAUDE.md                    # permanent repo protocol
│  ├─ CONSTITUTION.md              # inviolable invariants (fill in the domain)
│  ├─ .gitattributes               # *.approved.* binary — so line endings don't lie
│  └─ docs/adr/                    # ADR scaffold
?? .codex-plugin/plugin.json      # Codex plugin manifest
└─ .claude/skills/
   ├─ uscha-discovery/                   # vague idea → 1x1 grilling → CONSTITUTION/SPEC/ADR/ACCEPTANCE…
   ├─ uscha-adr-refine/                  # known feature: precision interview → ADR + ACCEPTANCE
   ├─ uscha-reverse-discovery/           # brownfield: FACTS map of the existing system (does not propose shape)
   ├─ uscha-characterize/                # captures the golden by running the ORIGINAL code (stops at human approval)
   ├─ uscha-devloop/
   │  ├─ SKILL.md                  # orchestrator: plan → build → QA loop → PR
   │  ├─ qa_ledger.py              # entry shim: imports the engine so its bytecode is cached (2.18.3)
   │  └─ _qa_ledger_impl.py        # the engine: measurement + ledger + gates (ingest/log-gate/golden-diff/gate-check/pit/simplicity/rebuild)
   ├─ uscha-sysdoc/                     # (optional) two-view HTML deck from the ledger
   └─ uscha-rubric/                      # (optional) rubric grading — thin adapter; the core is agnostic
```

## Feature reference

The per-feature sections — one per ADR, each with its commands, exit codes and what gates versus
what only advises — live in **[`REFERENCE.md`](REFERENCE.md)** (shipped in the same package):

- [Fast-path (ADR-003) — measured entry for trivial changes](REFERENCE.md#fast-path-adr-003--measured-entry-for-trivial-changes)
- [Golden coverage (ADR-006) — the veto knows what a golden actually covers](REFERENCE.md#golden-coverage-adr-006--the-veto-knows-what-a-golden-actually-covers)
- [Spec-drift (ADR-005) — the spec maintenance tax, made visible](REFERENCE.md#spec-drift-adr-005--the-spec-maintenance-tax-made-visible)
- [Operability (ADR-048) — release, reset and the RUNBOOK are part of done](REFERENCE.md#operability-adr-048--release-reset-and-the-runbook-are-part-of-done)
- [QA-tool readiness — `qa-tools-check` (ADR-051)](REFERENCE.md#qa-tool-readiness--qa-tools-check-adr-051)
- [Witnessed test evidence (ADR-055, 2.10.0) - who wrote this report?](REFERENCE.md#witnessed-test-evidence-adr-055-2100---who-wrote-this-report)
- [Witnessed QA reviews (ADR-056 R2', 2.11.0) - which tree did the reviewer see?](REFERENCE.md#witnessed-qa-reviews-adr-056-r2-2110---which-tree-did-the-reviewer-see)
- [Review pace (ADR-062, 2.16.0) - how much review does this change need?](REFERENCE.md#review-pace-adr-062-2160---how-much-review-does-this-change-need)
- [Parallel slices (ADR-063, 2.17.0) - which slices of one change can run at once, and does the merge hold?](REFERENCE.md#parallel-slices-adr-063-2170---which-slices-of-one-change-can-run-at-once-and-does-the-merge-hold)
- [Project language (ADR-064, 2.18.0) - what the agent says, and what the documents say](REFERENCE.md#project-language-adr-064-2180---what-the-agent-says-and-what-the-documents-say)
- [Model-checked designs (ADR-061, 2.15.0) - did anyone check the design before the code?](REFERENCE.md#model-checked-designs-adr-061-2150---did-anyone-check-the-design-before-the-code)
- [Human acts and the PR gate (ADR-058, 2.12.0) - who lifted it, and who opened that PR?](REFERENCE.md#human-acts-and-the-pr-gate-adr-058-2120---who-lifted-it-and-who-opened-that-pr)
- [Evidence origin (ADR-007) - green, but green at *what*?](REFERENCE.md#evidence-origin-adr-007---green-but-green-at-what)
- [Clean-room (ADR-008) - verify the commit, not your tree](REFERENCE.md#clean-room-adr-008---verify-the-commit-not-your-tree)
- [Curation (ADR-009/010) - candidates in quarantine, verdicts on the record](REFERENCE.md#curation-adr-009010---candidates-in-quarantine-verdicts-on-the-record)
- [Oracle divergences + roundtrip (slice 2)](REFERENCE.md#oracle-divergences--roundtrip-slice-2)
- [Agent-origin markers — ask for DECISIONS, never for INFORMATION (ADR-044)](REFERENCE.md#agent-origin-markers--ask-for-decisions-never-for-information-adr-044)
- [Field truth for greenfield — `corpus-run` (ADR-046)](REFERENCE.md#field-truth-for-greenfield--corpus-run-adr-046)
- [The smoke run as measured evidence — `smoke-ingest` (ADR-047)](REFERENCE.md#the-smoke-run-as-measured-evidence--smoke-ingest-adr-047)
- [Profiler (ADR-067, 2.20.0) - where did this feature's time go?](REFERENCE.md#profiler-adr-067-2200---where-did-this-features-time-go)
- [Security gate (ADR-068, 2.22.0) - is there a secret or a fixable CVE on the branch?](REFERENCE.md#security-gate-adr-068-2220---is-there-a-secret-or-a-fixable-cve-on-the-branch)
- [Method guard (ADR-069, 2.23.0) - did the agent leave the method, and did a human say so?](REFERENCE.md#method-guard-adr-069-2230---did-the-agent-leave-the-method-and-did-a-human-say-so)
- [Executive acceptance view (ADR-072) - what does the acceptance report say, in one page?](REFERENCE.md#executive-acceptance-view-adr-072---what-does-the-acceptance-report-say-in-one-page)
- [Review precision (ADR-077) - which findings were wrong, per tool and per release?](REFERENCE.md#review-precision-adr-077---which-findings-were-wrong-per-tool-and-per-release)
- [Architecture fitness (ADR-078) - does the declared boundary hold?](REFERENCE.md#architecture-fitness-adr-078---does-the-declared-boundary-hold)
- [Environment problems (ADR-084) - what did the environment keep from being verified?](REFERENCE.md#environment-problems-adr-084---what-did-the-environment-keep-from-being-verified)
- [Rules without a test (ADR-086) - which rules of the CONSTITUTION does no measured criterion cover?](REFERENCE.md#rules-without-a-test-adr-086---which-rules-of-the-constitution-does-no-measured-criterion-cover)

## End-to-end flow

`uscha-discovery` is the front for something new (you only have the idea); `uscha-adr-refine` is the front
for a known feature; `uscha-devloop` builds and verifies. They meet at the `ACCEPTANCE.md`.

```
/uscha-discovery     # idea only + reference material → 1x1 grilling (proposes, you decide)
   ↓           #   writes CONTEXT.md, CONSTITUTION.md, SPEC.md, docs/adr/*.md, ACCEPTANCE.md, RISKS.md, HANDOFF.md
/uscha-devloop      # plan → build → QA loop (fact gates to the ledger) → PR (stops at the merge)
   ↓
/uscha-sysdoc       # (optional, on request) documents the system from the ledger
```

(For an already known feature, instead of `/uscha-discovery` you use `/uscha-adr-refine`.)

**Migration/legacy on-ramp (profile E):** the golden is the field truth and is captured
BEFORE touching anything.

```
/uscha-reverse-discovery   # FACTS map of the old system (endpoints, contracts, dependencies)
   ↓
/uscha-characterize        # runs the ORIGINAL code with a real corpus → .received → STOPS:
   ↓                 #   a HUMAN approves the golden (a best-effort hook discourages the agent; golden-diff measures)
/uscha-devloop            # migrates; golden-diff byte-compares against the .approved on each pass
```

## Requirements

- **Python 3.8+** (stdlib only — no `pip install`). `cloc` is NOT needed; the LOC is
  counted in Python.
- For `static-run` (2.28.0, ADR-073: the witnessed way; `ingest-gate` is the manual diagnostic) and coverage to work, your Maven build must emit the
  reports (your `java-qa-gate` already has the plugins; these are the paths the ledger
  expects):

  | data        | plugin / goal                                   | file |
  |-------------|--------------------------------------------------|---------|
  | coverage    | `jacoco-maven-plugin` (`report`)                 | `target/site/jacoco/jacoco.xml` (or `jacoco-aggregate/`) |
  | test count  | `maven-surefire-plugin` / `failsafe`             | `target/surefire-reports/TEST-*.xml` |
  | checkstyle  | `maven-checkstyle-plugin` (`checkstyle`)         | `target/checkstyle-result.xml` |
  | pmd         | `maven-pmd-plugin` (`pmd`)                        | `target/pmd.xml` |
  | spotbugs+fsb| `spotbugs-maven-plugin` (+ findsecbugs)          | `target/spotbugsXml.xml` |

  Flutter: coverage from `coverage/lcov.info` (`flutter test --coverage`);
  the test count is approximate (it counts `test(`/`testWidgets(`).

  Python (`type: python`, kit 1.4.0):

  | data        | command                                           | file |
  |-------------|---------------------------------------------------|---------|
  | coverage    | `pytest --cov --cov-report=xml:reports/coverage.xml` | `coverage.xml` or `reports/coverage.xml` (Cobertura) |
  | test count  | `pytest --junitxml=reports/junit.xml`             | `reports/junit.xml` (wrapped root `<testsuites>` supported) |
  | ruff        | `ruff check --output-format=json > reports/ruff.json` | `reports/ruff.json` (S*/E9*/F82*→HIGH · B*→MEDIUM · rest→LOW) |
  | mypy        | `mypy src > reports/mypy.txt`                     | `reports/mypy.txt` (error→HIGH · warning→MEDIUM · note→INFO) |

  `static-run` and `ingest-gate` find them automatically by the repo's type (`ingest-gate` also takes explicit `--ruff/--mypy`).
  Contract identical to Java: a missing report = the gate didn't run (it never credits fixes). A `mypy` report needs mypy's own summary line (`Success: no issues found ...` / `Found N errors ...`): one with neither a finding nor a summary is not evidence, and `--no-error-summary` is refused in `static_commands`.

  TypeScript/JS (`type: node`, kit 1.5.0):

  | data        | command                                           | file |
  |-------------|---------------------------------------------------|---------|
  | coverage    | `jest --coverage` (or vitest with lcov reporter)  | `coverage/lcov.info` (same parser as Flutter) |
  | test count  | `jest-junit` / `vitest --reporter=junit`          | `reports/junit.xml` or `junit.xml` (wrapped root supported) |
  | eslint      | `eslint . --format json > reports/eslint.json`    | `reports/eslint.json` (error→HIGH · warn→MEDIUM · `security/*` floor HIGH · ruleId null→HIGH) |
  | tsc         | `tsc --noEmit > reports/tsc.txt`                  | `reports/tsc.txt` (error TS → HIGH) |

  declare the command in `static_commands` and `static-run` finds it by the repo's type (`ingest-gate` is the manual diagnostic, with explicit `--eslint/--tsc`).
  Same absence contract.

  Go (`type: go`, kit 1.6.0):

  | data        | command                                           | file |
  |-------------|---------------------------------------------------|---------|
  | coverage    | `go test -coverprofile=coverage.out ./...`        | `coverage.out` (native cover profile — % by STATEMENTS, the Go convention) |
  | test count  | `gotestsum --junitfile reports/junit.xml -- ./...`| `reports/junit.xml` (wrapped JUnit supported) |
  | golangci    | `golangci-lint run --output.checkstyle.path=reports/golangci.xml` (v2; in v1: `--out-format checkstyle > ...`) | `reports/golangci.xml` (checkstyle format: error→HIGH · warning→MEDIUM; includes gosec if enabled) |

  declare the command in `static_commands` and `static-run` finds it by the repo's type (`ingest-gate` is the manual diagnostic, with explicit `--golangci`). The
  `_test.go` tests live alongside the code (Go convention) — the LOC classifies them by suffix.
  `vendor/` and `testdata/` are excluded from the LOC. Same absence contract.
  **Watch out for severities**: golangci-lint emits `severity=error` for EVERYTHING unless you
  configure `severity:` rules — without that, even style nits gate as HIGH;
  configure severities (or a lean linter set) so that MEDIUM really exists.

  Rust (`type: rust`, kit 1.7.0):

  | data        | command                                           | file |
  |-------------|---------------------------------------------------|---------|
  | coverage    | `cargo llvm-cov --cobertura --output-path reports/coverage.xml` | `reports/coverage.xml` (Cobertura — same parser as Python) |
  | test count  | `cargo nextest run` + copy (see note)              | `reports/junit.xml` (wrapped JUnit supported) |
  | clippy      | `cargo clippy --message-format=json > reports/clippy.json` | `reports/clippy.json` (JSONL: error→HIGH · warning→MEDIUM · `code:null` compile-error→HIGH; summaries without span ignored) |

  Declare it in `static_commands`; `static-run` reads it by type (`ingest-gate --clippy` is the manual diagnostic). Its JSONL evidence is fail-closed:
  each nonblank line must be a UTF-8 Cargo JSON object with a string `reason`; malformed
  records or malformed compiler diagnostics are rejected before ledger mutation. An empty
  file plus valid Cargo summaries and span-less diagnostic summaries remain clean/noise.
  The inline `#[cfg(test)]` tests count as prod LOC (documented limitation); `tests/` = integration.
  **Watch out for junit**: nextest does NOT emit JUnit by default — you have to enable it in
  `.config/nextest.toml` (`[profile.default.junit] path = "junit.xml"`) and the file
  lands in `target/nextest/default/junit.xml`; copy it to `reports/junit.xml`
  (`cp target/nextest/default/junit.xml reports/junit.xml`, already included in the
  example `test_command_rust`).

  C#/.NET (`type: dotnet`, kit 1.7.0):

  | data        | command                                           | file |
  |-------------|---------------------------------------------------|---------|
  | coverage    | coverlet.msbuild: `/p:CollectCoverage=true /p:CoverletOutputFormat=cobertura /p:CoverletOutput=$PWD/reports/coverage.xml` | `reports/coverage.xml` (Cobertura) |
  | test count  | `dotnet test --logger "junit;LogFilePath=$PWD/reports/junit.xml"` (JUnitXml.TestLogger package) | `reports/junit.xml` |
  | roslyn      | `dotnet build /p:ErrorLog="reports/analysis.sarif,version=2"` | `reports/analysis.sarif` (SARIF: error→HIGH · warning→MEDIUM · note→INFO; suppressed ignored) |

  Declare it in `static_commands`; `static-run` reads it by type (`ingest-gate --sarif` is the manual diagnostic). SARIF is the universal static-analysis
  format — the parser works for any tool that emits it.
  **Watch out for paths**: relative `LogFilePath` and `CoverletOutput` resolve against the
  TEST PROJECT directory, not the repo root — hence the `$PWD`
  (absolute anchoring). With multiple test projects, merge (`/p:MergeWith`) or use one
  report per project. `ErrorLog` without `,version=2` emits SARIF **v1**; the parser
  has a v1 fallback, but ask for v2 (the comma requires the quotes).

  C++ (`type: cpp`, kit 1.8.0):

  | data        | command                                           | file |
  |-------------|---------------------------------------------------|---------|
  | coverage    | `gcovr --cobertura reports/coverage.xml` (over gcov) | `reports/coverage.xml` (Cobertura — same parser) |
  | test count  | `ctest --test-dir build --output-junit ../reports/junit.xml` (CMake ≥3.21) or `--gtest_output=xml:...` | `reports/junit.xml` (flat AND wrapped root supported) |
  | clang-tidy  | `clang-tidy <files> > reports/clang-tidy.txt`     | `reports/clang-tidy.txt` (error→HIGH · warning→MEDIUM · `cert-*`/security floor HIGH) |

  Declare it in `static_commands`; `static-run` reads it by type (`ingest-gate --clang-tidy` is the manual diagnostic). The build system (CMake/
  Bazel/make) belongs to the per-repo adapter — the kit only requires that the reports exist.
  `cmake-build-*` (any CLion profile) and `_deps` are excluded from the LOC.

  **Text-report boundary:** mypy, tsc, and clang-tidy ingest only their recognized diagnostic
  lines. Their legitimate clean/noise forms include status/success text, tool summaries, and
  (for clang-tidy) passed-through compiler output, so a nonempty unmatched line is not safely
  distinguishable from a clean report. The kit deliberately does **not** invent fail-closed
  heuristics for those text formats; use their structured output where a fail-closed schema is
  required.

  Kotlin/JVM with Gradle (`type: gradle`, kit 1.9.0) — **Kotlin over Maven already
  works with `type: maven`** (`.kt` has always counted; JaCoCo/Surefire don't
  distinguish JVM language). This type is for the common Gradle case:

  | data        | command                                           | file |
  |-------------|---------------------------------------------------|---------|
  | coverage    | `./gradlew test jacocoTestReport`                 | `build/reports/jacoco/test/jacocoTestReport.xml` (JaCoCo — same parser as maven) |
  | test count  | (same `./gradlew test`)                           | `build/test-results/**/TEST-*.xml` (per-class, like surefire) |
  | detekt      | `./gradlew detekt` **separately** (see note)      | `build/reports/detekt/detekt.xml` (checkstyle format: error→HIGH · warning→MEDIUM; absolute paths relativized) |

  Declare it in `static_commands`; `static-run` reads it by type (`ingest-gate --detekt` is the manual diagnostic). It works the same for Java-over-
  Gradle. LOC: `src/main` = prod; `src/test` AND custom source sets (`src/
  integrationTest`, `src/functionalTest` — any `src/*Test`) = test
  (`.kt`/`.kts`/`.java`). The JaCoCo requirement: `jacoco` plugin +
  `jacocoTestReport { reports { xml.required = true } }`.
  **Watch out for detekt**: do NOT chain it to the test command — its default is `maxIssues: 0`,
  meaning ONE finding breaks the build and the test run would read red even though
  the tests pass. Declare `./gradlew detekt` in `static_commands` (its own channel, separate from the test command), not in the test command.

  Swift (`type: swift`, kit 1.9.0):

  | data        | command                                           | file |
  |-------------|---------------------------------------------------|---------|
  | coverage    | `swift test --enable-code-coverage` + `llvm-cov export -format=lcov ... > coverage/lcov.info` | `coverage/lcov.info` (lcov — same parser as Flutter/node) |
  | test count  | `swift test --xunit-output reports/junit.xml`     | `reports/junit.xml` **+ `reports/junit-swift-testing.xml`** (they are SUMMED — see note) |
  | swiftlint   | `swiftlint lint --reporter checkstyle > reports/swiftlint.xml` | `reports/swiftlint.xml` (checkstyle format: error→HIGH · warning→MEDIUM; absolute paths relativized) |

  Declare it in `static_commands`; `static-run` reads it by type (`ingest-gate --swiftlint` is the manual diagnostic). LOC: SwiftPM convention
  (`Sources/` = prod, `Tests/` + `*Tests.swift` = test). The lcov export needs
  the `llvm-cov export` step against the tests binary (the `.profdata` alone is
  not enough) — leave it in your repo's `test_command_swift`; on macOS it is
  `xcrun llvm-cov`, on Linux plain `llvm-cov` (and the binary lives in
  `.build/debug/<Pkg>PackageTests.xctest`).
  **Watch out for Swift Testing**: `--xunit-output` writes the XCTest results to
  `junit.xml` and the **Swift Testing** ones (the default in Swift 6) to a SECOND
  file `junit-swift-testing.xml` — the engine sums BOTH; if it only read the
  first, a Swift 6 package would measure `tests=0` and a real failure would be
  invisible (fail-open).

## Installation

**Recommended path: npm/npx.** Use the same installer for Codex, Claude Code,
or both. Full guide: [`INSTALL.md`](INSTALL.md).

```bash
npx --yes @andresmassello/uscha@latest version
npx --yes @andresmassello/uscha@latest install --target codex --dry-run
npx --yes @andresmassello/uscha@latest install --target codex
npx --yes @andresmassello/uscha@latest doctor --target codex
```

For a machine used by both Codex and Claude Code:

```bash
npx --yes @andresmassello/uscha@latest install --target both --dry-run
npx --yes @andresmassello/uscha@latest install --target both
npx --yes @andresmassello/uscha@latest doctor --target both
```

Use a Git checkout only when developing Uscha itself or testing unreleased
changes:

```bash
python uscha-kit/install-uscha.py install --target both --mode link --dry-run
python uscha-kit/install-uscha.py install --target both --mode link
```

Claude Code's native plugin flow remains available for Claude-only users, but
`npx` is the universal path and also covers Codex.



**The extras report** (kit 2.7.0, ADR-052). After the install transaction commits, `install`
reports — and only reports — how the dev loop's QA tools resolve on the target machine (the
kit default order `code-review`, `judgment-day`, `improve`, through the engine's own
`resolve_qa_tool`; `code-review` is "assumed, harness-provided, not measured") and whether the
optional engram is present, printing the commands a human may run to add it. Present means
usable from Claude: the plugin installed and enabled (its install path on disk), or an MCP server
named exactly `engram` at machine level (the user-level `mcpServers` of `.claude.json` or the
plugin's own `.mcp.json`, never another project's entry). The binary on PATH is reported but
alone reads "binary found, not wired into Claude". The MCP check reads only the Claude
configuration, for `--target codex` too. It installs nothing beyond the
kit, shows no prompt, copies no QA skill and runs none of those commands; a detection error
prints `could not check extras: <reason>` and the install still succeeds. `--dry-run` lists the
checks without making them, and `install-uscha.py doctor` repeats the report, live, as an
advisory section that never changes its exit code.

**Verify the installation with `doctor`** (kit 1.22.0, in the spirit of flutter doctor —
Windows and Linux, ASCII output, exit 1 only on errors):

```bash
python uscha-kit/install-uscha.py doctor --target both
# or engine-only: python3 ~/.claude/skills/uscha-devloop/qa_ledger.py doctor
```

It checks: Python >=3.8 · git · the 10 skills alongside the engine (frontmatter
verified) · **whether the INSTALLED skills are older than this kit** (2.2.0, ADR-045) · the
INV-GOLDEN-01 hook (present + registered in settings.json +
powershell/pwsh interpreter) · **every guard hook registered in `settings.json` (or the plugin's
`hooks.json`), EXECUTED** (2.21.0) the way the host runs it -- `bash -c`, Git Bash on Windows -- with a
harmless `Read` call on stdin, from an empty temp directory, under a timeout: one that exits non-zero, is
not found or times out is an ERROR `hook <name>: NOT RUNNABLE` naming the exit code and the first stderr
line (only a plain `[interpreter] <script>` naming a shipped guard under `~/.claude/hooks` or the kit's
`hooks/` is run; any other registered command is reported as not probed) · and, in the installer's
`doctor`, a warning while the retired `block-approved-writes.ps1` is still registered next to the `.py`
(`install` removes it) · and, for `--target codex`, **any other uscha copy that Codex would load** (2.31.0, ADR-088):
`~/.codex/skills`, the plugin staged by 2.30.0 and before, an added `uscha` plugin — another version there is a WARN with
exit 1 that names the path, the version and the fix; see [`INSTALL.md`](INSTALL.md) · and if there is a
`uscha.config.json` in the cwd:
config parseable (one that is not JSON is reported as an error, the file and the JSON error with its line and
column, and every check that does not need it still runs; every other command refuses on it),
ACCEPTANCE with AC-IDs, ledger integrity, the QA skills
from `qa_tools_order` (the loop orchestrates them without bringing them in) and the
primary toolchain of each repo by type (its absence is a WARNING — it may live only in CI).

**Are the installed skills older than the kit?** (2.2.0, ADR-045.) Every generated `SKILL.md`
orientation block now opens with `<!-- uscha kit: X.Y.Z -->`, rendered from `uscha-kit/VERSION`
and re-rendered by the release script at every bump, so an installed skill can be dated. `doctor`
reads that marker out of each install root the installer writes to — or the ones you name — and
reports both versions:

```bash
python3 ~/.claude/skills/uscha-devloop/qa_ledger.py doctor --json
# -> "kit_version" and "skills_installed": [{target, root, status, installed, kit}]
#    Codex and pi read one folder: it is one row, target "codex", "shared_with": ["pi"]
python3 .../qa_ledger.py doctor --installed /some/other/skills   # repeatable
```

`status` is `current`, `outdated` (with **both** versions; `installed: null` when the blocks
predate 2.2.0 and carry no marker at all) or `not installed` — which is not a fault, since the kit
installs one agent at a time. This is **advisory**: an outdated install is a warning, never an
error, and `doctor`'s exit code is unchanged. It exists because a discovery once ran on skills
from 1.54.0 while the kit was at 1.97.0 and nothing said a word. `/uscha-status` prints the same
finding as one line above its readout.

The comparison needs BOTH halves, so the installer ships the second one: `install` copies
`uscha-kit/VERSION` beside the installed skills as **`.uscha-kit-VERSION`**
(`~/.claude/skills/.uscha-kit-VERSION`, and the equivalent root for `codex`, `pi`, `cursor`, `copilot`,
`gemini` and `cline`), and `uninstall`
removes it. The name is namespaced on purpose: `~/.claude/skills/` is a directory the kit does not
own, and a copy called `VERSION` would overwrite whatever else lived under that name and delete it
on uninstall. **A foreign `VERSION` is never written and never removed** (`AC-SK-08`).

Without that copy an INSTALLED engine has no kit version to compare against and `doctor` says so —
`installed-skill freshness is UNMEASURED`, naming the directories it read, never a silent
`current`. Two other sources answer first where they can: the kit checkout itself, reached through
the engine's REALPATH so a `--mode link` install resolves the kit its skills point into
(`AC-SK-09`), and `uscha-install.json`'s `version` where the copy was removed by hand. Found by
running the first-use walkthrough end to end; pinned by `AC-SK-07`, which installs for real.

## Configure

`uscha init` **generates** a minimal `uscha.config.json` for the project: its name, the repo it
detected (path, type, test command), `acceptance_file`, `id_granularity`, `max_iterations`, and
the `fast_path` block and the `integration` switch (no contract command: that names a build
system and is yours to add). Those last two are there because the engine defaults
both to OFF and the kit means them ON — without them `fastpath-eval` would answer
`DENY configured: false` on a fresh project and readiness would measure five dimensions instead
of six. Every other knob is absent on purpose and resolves to the engine default. The kit's own
`uscha-kit/uscha.config.json` is the **comprehensive reference** — every knob at the kit's
value, to read and copy from — and is no longer copied into projects. With no build file it knows, `init` says that the
config declares no repo, prints an example entry and the accepted types, and adds a `no_repo` key to `--json` (2.31.0).

`uscha init` also writes a minimal `.gitignore` (kit 2.4.0), scoped to the detected repo type
(`__pycache__/`, `*.pyc`, `.pytest_cache/`, `.coverage` for python; `node_modules/` for node; and
so on) — never `reports/`, which is the ledger's own evidence (JUnit, coverage, smoke). An
existing `.gitignore` is always left untouched, even with `--force`.

That matters because of one rule: **a knob you declare > the preset named by
`defaults.risk_profile` > the engine default**. A copied default is an explicit declaration, so
a project holding the whole reference leaves its risk profile nothing to decide.

- `defaults.risk_profile`: `A`..`E` (ADR-001) — a named preset that expands into
  `qa_tools_order`, `coverage_threshold` and `golden_required`. `A` (trivial) runs
  `[code-review]` only; `E` (migration/legacy) requires the three tools, coverage 80 and an
  approved golden. Absent = the kit defaults.
- Check what is actually in force, and where each value came from:

```bash
python3 ~/.claude/skills/uscha-devloop/qa_ledger.py doctor --json
# -> "risk_profile" and "effective": {knob: {value, origin}}
```

  `origin` is `override` (you declared it), `profile <X>` (the preset supplied it), or
  `default` (the engine's own value). The one exception is `qa_tools_external` (ADR-051): it is
  never profile-owned, so its origin is `live-config` (the live `uscha.config.json` declares
  it), `frozen` (only the ledger's frozen copy does) or `default` (declared nowhere) — or it is absent
  from `effective`, with a warn naming why, when the live value cannot be resolved. An override that supersedes a profile is reported as
  information, not an error — declaring a knob by hand is how a preset is bent. Nothing is
  written back into your config: a knob nobody declared stays absent, which is what lets the
  engine keep telling a requirement apart from a default. With no profile and no
  `qa_tools_order`, that knob reads `not declared` and convergence uses a window of
  `--tools-per-cycle` agent steps.

**Migrating a project initialised before 2.0.0.** Its config is the full copy, so
`coverage_threshold` and `qa_tools_order` read `origin: override` and no profile can move them.
(`golden_required` is the one the reference never declared, which is why a profile could still
supply it — that is the whole shape of the defect: the preset reached only the keys the copy
happened to omit.) Delete the ones you never meant to declare, then add the profile:

```diff
 {
   "defaults": {
-    "coverage_threshold": 60,
-    "qa_tools_order": ["code-review", "judgment-day", "improve"],
+    "risk_profile": "A",
     "acceptance_file": "ACCEPTANCE.md"
   }
 }
```

Nothing is deleted for you: a value equal to a former default cannot be told apart from a value
you chose, so existing configs keep behaving exactly as they did.

The full set of knobs, all optional:

- `repos[]`: name, `path` (relative to the primary repo), `type` (`maven`|`flutter`|`python`|`node`|`go`|`rust`|`dotnet`|`cpp`|`gradle`|`swift`).
- `defaults.coverage_threshold`: triggers the characterization phase if below it.
- `defaults.severity_gate`: which severities block (default BLOCKER/CRITICAL/HIGH).
- `defaults.id_granularity`: `line` or `file` (default `file`: more stable if you refactor a lot).
- `defaults.acceptance_file`: path of the **acceptance task list** (markdown checkboxes) that feeds the ADR completion of readiness. Default `ACCEPTANCE.md`.
- `defaults.constitution_file`: path of the **CONSTITUTION** (inviolable invariants). Default `CONSTITUTION.md`.
- `defaults.rebuild.coverage_tolerance`: coverage points the rebuild can drop without penalty (default 5).
- `defaults.readiness_weights` / `readiness_caps` / `static_gate_zero_at`: weights and caps of the KPI.
- `defaults.execution_policy`: phase-level routing metadata (`method`, `tier`, `model`, `effort`) shown by `execution-policy` and Mirador. It guides the operator; it does **not** affect readiness.
- Discovery intake commands (`production-finding`, `spec-doubt`, `spec-change-request`) persist post-merge production facts, SPEC doubts, and human contract-change bridges so the next cycle reopens discovery/SPEC instead of hiding reality in narration.
- ADRs may use `Status: Experiment` when a decision is an explicit, measured hypothesis. `dashboard --json`/Mirador expose `adr_status`, feedback/review metadata, malformed/expired counts; this is advisory visibility, not readiness scoring.
- `defaults.max_iterations`, `tools_per_cycle`, test commands.

## Multi-repo: mounting the other repos

The skill runs from the primary repo; the others are mounted in the session:

```bash
cd <repo-primario>
claude --add-dir ../backend-api --add-dir ../mobile-app
```

(or `additionalDirectories` in `.claude/settings.json`).

## Use

Inside Claude Code, invoke the orchestrator (with the ADR/PLAN ready or ask it for one):

```
/uscha-devloop
```

The skill handles the phases on its own: plan → coverage gate → (characterization if needed)
→ build → per-repo QA loop → integration → verify → PR (stops at the merge, you approve
it) → smoke list. It logs every step in `QA-LEDGER.json`. At the end:

```
/uscha-sysdoc        # generates docs/system-deck.html (CEO + technical, navigable)
```

## Quick check (engine dry run, without the skill)

To confirm the engine parses your reports correctly BEFORE trusting it with the loop:

```bash
cd <repo-primario>
QL=".claude/skills/uscha-devloop/qa_ledger.py"

python3 $QL --help                                  # see subcommands
python3 $QL init --config uscha.config.json      # creates QA-LEDGER.json
# later, a new service joins an existing loop — this APPENDS and re-seals the checksum,
# it never rebuilds the ledger (2.2.0):
python3 $QL init --add-repo web-app --path web-app --type node --test-command "npm test"

# run the DECLARED test command, witness the reports it writes, ingest them (2.10.0):
python3 $QL test-run      --repo backend-api
python3 $QL check-coverage --repo backend-api       # exit 0 = OK, 1 = below threshold
# run the DECLARED secret / dependency scanners (gitleaks, osv-scanner), record the witnessed verdict (2.22.0):
python3 $QL security-scan                           # exit 0 clear/advisory, 1 blocking, 2 UNMEASURED
# run the DECLARED analyzers (repos[].static_commands), ingest only the reports that run wrote (2.28.0, ADR-073):
python3 $QL static-run    --repo backend-api        # exit 0 COMPLETED, 1 TIMEOUT/FAILED, 2 NO_REPORT / nothing declared
python3 $QL summary                                 # human summary
python3 $QL summary --json                          # includes post_merge_calibration
```

If `test-run`/`static-run` say "no report found", it's because the build hasn't generated
the XML yet — make sure the declared test command (`mvn test` with the plugins active) writes it.
`test-run` exits 2 when no test command is declared: the kit never guesses one.

## Readiness KPI (when finishing any task)

Shows the "ready for release" status as a 0..100 score, **based on the state of the
result, not on effort spent**:

```bash
python3 $QL readiness --acceptance ACCEPTANCE.md
python3 $QL readiness --json            # consumed by uscha-sysdoc (traffic-light widget)
python3 $QL execution-policy --phase qa  # one-line methodology/model/effort routing
python3 $QL production-finding --repo backend-api --severity HIGH --title "..." --evidence "..."
python3 $QL spec-doubt --repo backend-api --kind spec-wrong --note "..." --evidence "..."
python3 $QL spec-change-request --repo backend-api --source SD-001 --requested-change "..." --evidence "..."
```

- Dimensions/weights: **acceptance traced (MEASURED) 30**, ADR/checkboxes 15, coverage 15,
  static gate 20, convergence 10, integration 10. The **ADR completion** comes from your
  acceptance task list (checkboxes `- [x]`/`- [ ]`, read-only) — count the whole file
  (CLI default); `--section` only if you verified that the heading matches
  exactly (a mismatch silently zeroes the dimension).
- **Traceability (kit 1.10.0, the dominant dimension)**: each criterion carries a stable ID
  — `- [ ] AC-01 — when X then Y`. A criterion closes MEASURED only when there exists
  ≥1 GREEN testcase with its tag in the name (`test_ac1_x` / `testAC01X` / `"AC-01: ..."`
  — normalized by number: `AC-01 == AC_1 == ac1`) in the JUnit reports of a recorded `test-run` (a report not born of one reads UNMEASURED),
  and no tagged testcase in red. The checkbox is NARRATIVE; the testcase is FACT: an
  `[x]` without a green test appears as `narrated_only` and does NOT close. Anti-Goodhart: the agent
  can no longer raise the KPI by polishing coverage — only by closing criteria with named
  tests. `spec-check --acceptance ACCEPTANCE.md` validates the structure as a FACT (zero
  traceable criteria or duplicate IDs = BLOCKED). Without IDs: it falls back to the checkbox ratio
  with a warning (legacy, incremental adoption). Flutter doesn't emit JUnit: its criteria don't
  close measured (documented limitation).
- A lintable repo whose static gate **never ran** scores that dimension UNMEASURED (0.0)
  — silence is not success.
- **Agent-origin items (kit 2.2.0, ADR-044)**: when `ACCEPTANCE.md`, `docs/adr/*.md` or
  `HANDOFF.md` carry unconfirmed `(origin: agent)` markers, readiness prints one line of its own
  — `--- origin: N agent-origin item(s) unconfirmed` — outside the gates rollup. Advisory: it
  caps nothing and blocks nothing. See [Agent-origin markers](REFERENCE.md#agent-origin-markers--ask-for-decisions-never-for-information-adr-044).
- **Hard caps** (they override the ceiling): tests in red → ≤35, open BLOCKER/CRITICAL → ≤65,
  unresolved escalation → ≤75 (holds until `resolve-escalation`, a recorded event).
- Bands: `<50 NOT READY` · `50–79 IN PROGRESS` · `80–94 RELEASE CANDIDATE` · `95–100 READY`.
- Multi-repo: per-repo and aggregate (min() for blockers, LOC-weighted for quality).
- Cycles/regressions are **churn** (process health), reported separately and never
  raise readiness.

## Rebuild test (SPEC completeness)

A different question for the ledger: not "did this build pass?" (correctness) but "is the SPEC
enough to regenerate the system?" (completeness). For profiles C+/E or periodic in CI.

```bash
# 1) in the ORIGINAL tree: capture the signature the rebuild must match
python3 $QL rebuild --mode baseline --config uscha.config.json   # → REBUILD-BASELINE.json
# 2) in a CLEAN tree / new session: regenerate ONLY the production code from
#    SPEC/ADR/ACCEPTANCE, PRESERVING the tests, and run the suite.
# 3) score the regenerated tree against the baseline
python3 $QL rebuild --mode compare --baseline REBUILD-BASELINE.json   # exit 0 = COVERS
python3 $QL rebuild --mode compare --baseline REBUILD-BASELINE.json --json   # consumed by uscha-sysdoc
```

- Dimensions/weights: tests 60, acceptance 20, coverage 15, surface 5. The dominant signal
  is the **preserved suite**: a test that passed and fails in the regenerated code = behavior
  the SPEC left implicit.
- Verdicts: `COVERS ≥90` · `PARTIAL ≥70` · `DIVERGE <70`. The score lists the concrete
  **gaps** — feed them back into the SPEC and re-run. Divergence is a spec hole, not a code bug.

## Simplicity check — "Reduce" (minimality of the change) — ADVISORY by default

The **Simplicity** invariant of the CONSTITUTION made deterministic: it scores the *diff*
(not CC by AST — they are measurable proxies: minimality, nesting, new abstractions).

```bash
git diff --unified=0 <base> | python3 $QL simplicity-check --config uscha.config.json
python3 $QL simplicity-check --from-git --base main            # uses git for you
python3 $QL simplicity-check --diff changes.diff --json        # consumed by uscha-sysdoc / CI
```

- Dimensions/weights: diff_size 35, nesting 30, net_growth 20, fan_out 8, blob 7
  (abstraction does NOT weigh in the score — it's a guessy proxy, kept as a metric + advisory flag).
- Verdicts: `SIMPLE ≥85` · `ACCEPTABLE ≥65` · `OVERBUILT <65`.
  A gross excess (2× budget, or very deep nesting) caps the score at 60 no matter what.
- **Advisory by default, exit 0** (kit 2.1.0, ADR-043): every budget above is the KIT's opinion
  until you declare your own, and an opinion that exits 1 is a gate nobody asked for. It
  **gates** — OVERBUILT = exit 1 = BLOCKER — only with at least one budget declared in
  `defaults.simplicity` **AND** `defaults.simplicity.gate: true` (or `--gate`). `gate: true`
  with no budget declared is a config error, exit 2: a gate with no budget is not a gate.
  `log-gate --kind simplicity --verdict advisory` persists an advisory run as an advisory —
  readiness prints `N ok · 1 advisory` and the mirador reads `ADVISORY`, never `OK`.
- **`max_nesting` is an INDENTATION-DEPTH proxy**, not AST nesting: it reads leading
  indentation on added lines, so a wrapped argument, JSX, or a multi-line Java literal inflates
  it with no control flow present. It is named as a proxy in the report rather than made
  language-aware. 2-space codebase → `--indent-width 2`.
- **Tests OUT of the budget** (kit 1.11.0): the test files (conventions of the
  9 stacks) are counted and reported separately (`test_lines_added`) but do not gate — writing
  tests never pushes the diff to OVERBUILT (deleting them is already blocked by gate-check).
- The flags tell you what to trim (guard clauses, speculative types/layers, giant hunks).
- Budgets in `defaults.simplicity`. No risk profile owns them: the gate is a human declaration
  under every profile A–E.

## Ledger subcommands

`arch-run - bench - bench-curate - bench-r2 - bench-roundtrip - bootstrap-oracle - bootstrap-variance - check-coverage - check-terminado - cleanroom - compile-ingest - compile-validate - confirm-deferral - converged - corpus-run - curate - curation-check - cycle - dashboard - discover - doctor - drift - drift-record - environment-problem - escalate - exec-view - execution-policy - facts - fastpath-eval - fidelity - flag-blocker - floor-exception - gate-check - golden-coverage - golden-diff - ingest-gate - init - ir-extract - ir-render - lang-compare - log-gate - log-step - method-exit - method-resume - model-check - operability - oscillation - phase - pit-check - pr-gate - pr-opened-not-ready - production-finding - profile - promote - qa-tools-check - readiness - rebuild - regression-check - release-bump - resolve-escalation - review-precision - review-start - review-tier - roundtrip - rubric-ingest - security-scan - simplicity-check - slice-drop - slice-integrate - slice-plan - smoke-ingest - snapshot - spec-change-request - spec-check - spec-doubt - spec-drift - static-run - summary - test-run - top - waste-check` - the exact current `qa_ledger.py` parser surface (81 subcommands, derived from `SYSTEM-FACTS.json`, itself introspected from `build_parser()`); each supports `--help`.

**Method guard (2.23.0, ADR-069).** `drift` measures five signals against the ledger (code after the last witnessed
`test-run` and a commit after the last review block; three more advise); on Claude Code the `Stop` hook stops the first
attempt to end a turn over blocking drift and records `drift_ignored` on the second; `method-exit` / `method-resume` record
leaving and returning to the method (a human confirms an exit the agent asks for; it suspends only that block, never
`pr-gate` or `check-terminado`); `method_guard.mode` is `block`, `advisory` or `off`, and a change to any key of the
`method_guard` block against the base branch is listed for the reviewer. See
[Method guard](REFERENCE.md#method-guard-adr-069-2230---did-the-agent-leave-the-method-and-did-a-human-say-so).

**Quality floor (2.25.0, ADR-070).** Per loop nothing changes; at completion -- `readiness` READY, a `check-terminado`
seal, `pr-gate` pr-ready -- the completion floor, which the engine owns, asks for a real pass (witnessed, with a `--findings` report born in the review
window) of `code-review`, `judgment-day` and `improve` over the final code, a green last `test-run` on that code and no
active cap; a code commit after a pass invalidates it, `floor-exception` (a human's act, per tool) is the only way round
it, and a project READY today without the three tools reads NOT READY after the upgrade. See
[Quality floor](REFERENCE.md#quality-floor-adr-070-2250---did-the-three-quality-tools-review-the-code-that-ships).

**Witnessed static evidence (2.28.0, ADR-073).** `static-run --repo R` runs the analyzers the repo declares in `static_commands`
(every entry, in order, whatever the earlier ones exit), ingests only the reports that run wrote and links each `static-gate` step to
an `SR-n` record; `readiness`, `converged` and `phase` count a linter step only while its run is still at the current tree and of the declaration resolved now, and a step
from `ingest-gate` is shown as `unwitnessed` (never clean; a red one still blocks until a `static-run` rewrites each of its report paths clean and lifts it, or a human `floor-exception --tool static` in force suspends it; except a red recorded by 2.27 or earlier without per-path results: its only exits are a later legacy clean record or the human exception). Findings never move the exit code. Nothing declared is UNMEASURED
(exit 2); `doctor` names a lint-capable repo with no `static_commands`. **Static analysis is also part of the completion floor** (amendment D): READY, `check-terminado` and `pr-ready` need a COMPLETED `static-run` at the final tree for every lint-capable repo, or a human `floor-exception --repo R --tool static`; a project finished before 2.28.0 that declares no `static_commands` reads not-READY until then. See
[Witnessed static evidence](REFERENCE.md#witnessed-static-evidence-adr-073-2280---who-ran-this-analyzer).

`gate-check --repo R` SCOPES the diff to `repos[R].path` (2.2.0): in a monorepo one `git diff`
carries every repo's hunks, and a sibling's findings are neither this repo's report nor this
repo's exit code. A rename is reported under `moved` — informational, never a deletion — both
from git's own rename headers (`--from-git` forces `-M`, so the caller's `diff.renames` config
cannot hide one) and from an exact delete/add pair in a diff whose producer detected none. A
real deletion still blocks.

The **fact gates** (golden-diff, gate-check, pit-check, simplicity, **ci**) are PERSISTED with
`log-gate`: a fail blocks convergence and caps readiness ≤65 via the ledger; `--verdict
advisory` records a run that is measured but not gating (it caps nothing, blocks nothing, and
never counts as an `ok` gate) and is accepted ONLY for `simplicity|waste` — every FACT gate
refuses it. `--kind ci` (2.2.0) records what the pipeline did, with `--ref <run URL or id>`
stored on the record as the receipt; a `ci` fail caps and blocks exactly like `gate-check`. A CONSTITUTION violation is recorded with `flag-blocker` (same
effect, until `--resolve`).

## Testing the kit — the smoke suite, parallel by default (ADR-053, ADR-054)

The kit's own regression suite lives in the source repo (`uscha-kit/tests/`, not in the npm
package). Run it from the repo root:

```bash
bash uscha-kit/tests/smoke-engine.sh                 # parallel by default: min(cores, 8) jobs
USCHA_JOBS=1 bash uscha-kit/tests/smoke-engine.sh    # the serial escape hatch: the same checks, one at a time
```

The suite runs its self-contained blocks as background units and replays their output in the
original order, so the log and the `RESULT` / `ACCEPTANCE` lines read the same as a serial run.
It prints `suite mode: ...` once, on stderr, saying which one it ran and, when serial, why (a
merged `2>&1` log differs between modes by that one line). With
`USCHA_JOBS` unset or empty the job count is `min(cores, 8)` and a machine that reports one core is
serial; an explicit `USCHA_JOBS=N` is capped at the cores; `USCHA_JOBS=1`, `0`, a non-number and
`USCHA_COVERAGE=1` are the serial suite. The release ritual and CI run the default (one CI cell,
ubuntu/py3.8 of the four-cell grid, sets `USCHA_JOBS=1`, so the serial path is measured on every
tag and manual dispatch). The gain depends on the
cores — a 2–4-core CI runner gains much less than a workstation.

## Notes

- **It doesn't merge on its own.** It creates the PR and stops; the merge is yours.
- **ADR experiments are visible hypotheses.** `Status: Experiment` requires Hypothesis, Feedback Signal, Review By/Trigger, Promote Criteria and Rollback/Supersede Criteria. Missing or expired metadata is shown by `dashboard --json`/Mirador as advisory, not as a hard PR gate.
- **Tracked `.md` protocol.** Before touching CLAUDE.md / plan/delta docs / docs/adr,
  the skill asks for the current version of the file (it doesn't regenerate and overwrite real progress).
- `static-run` (and the manual `ingest-gate`) credit a fix only if the report EXISTS and came back clean; a missing
  report = the gate didn't run (it doesn't invent zeros). Since 2.28.0 only a `static-run` record gates; `ingest-gate` records are shown as `unwitnessed`.

## Setting up the workbench (generic setup)

Before using the skills you need the base toolchain (Claude Code + Python + git/gh +
the skills installed). It's all in **`WORKBENCH.md`**: installation, verification and
update, without the specifics of each stack (Java/MSSQL/linters = per-repo adapter).

- What I have installed:  `bash workbench-doctor.sh`
- Kit version:      `python uscha-kit/install-uscha.py version` or `cat VERSION`

## Templates for the repo (so the repo becomes "methodology-ready")

The kit installs the skills; these templates leave the **repo** ready. Copy them to the root
of the repo where you're going to work:

```
cp uscha-kit/templates/CLAUDE.md        <repo>/CLAUDE.md        # permanent repo protocol
cp uscha-kit/templates/CONSTITUTION.md  <repo>/CONSTITUTION.md  # inviolable invariants (fill in the domain)
cp -r uscha-kit/templates/docs    <repo>/docs           # docs/adr scaffold
# if you use other agents besides Claude Code:  cp <repo>/CLAUDE.md <repo>/AGENTS.md
```

Then, complete the "Project adapter" block of the `CLAUDE.md` with the build/test/gate
commands of that stack (it's the only project-specific thing).

## Verify the agent reads the kit

Inside Claude Code, ask it:

```
List the active rules from CLAUDE.md and the available skills.
```

The protocol rules and the commands `/uscha-discovery`, `/uscha-adr-refine`,
`/uscha-devloop`, and `/uscha-sysdoc` should appear. (For the machine's toolchain: `bash uscha-kit/workbench-doctor.sh`.)
