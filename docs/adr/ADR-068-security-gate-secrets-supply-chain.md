---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py
  - uscha-kit/.claude/skills/uscha-devloop/SKILL.md
  - uscha-kit/install-uscha.py
  - CONSTITUTION.md
model: not-needed -- the verdict is a pure function of three inputs (the findings of a witnessed scan, the exceptions file, the tree stamp); no concurrency, no interleaving writers (the ledger lock of ADR-065 already covers the record), no protocol an agent can walk in an odd order; the properties that matter (a secret blocks in every mode, silencing it leaves a visible trace, an expired exception blocks again, a stale scan is unmeasured) are direct RED cases
lifecycle:
  - component: gitleaks
    version: 8.30.1
    eol: unknown
    source: https://github.com/gitleaks/gitleaks/releases
    checked: 2026-11-30
  - component: osv-scanner
    version: 2.7.1
    eol: unknown
    source: https://github.com/google/osv-scanner/releases
    checked: 2026-11-30
---
# ADR-068: A security gate -- the engine runs the declared secret and dependency scanners, and a secret found on the branch always blocks the PR

## Status: Accepted (to ship as 2.22.0) — decided by the owner on 2026-11-30 (an `adr-refine` interview, twelve questions).

The owner chose this gap over a STRIDE threat model. Every decision below was confirmed in the
interview; the model decision (`not-needed`) was confirmed by the owner, so it carries no
`(origin: agent)`. The narrative SPEC with the acceptance criteria is in `docs/security-gate/`
(repo rule 8); the criteria are promoted into `ACCEPTANCE.md` with the implementation.

## Context

`readiness` can read green while a branch carries a committed API key or a dependency with a critical
CVE: the static-analysis gate measures code quality, not secrets or the supply chain. uscha makes
agents write a lot of code quickly, which is exactly where pasted keys and unexamined installs
appear. A secret in git history is not undone by a revert, and a CVE reaching production with a green
readiness stamp is the cost of not measuring it.

Options considered:

- **A) A dedicated `security` gate** with its own declared tools, its own thresholds and its own line in
  readiness, reusing `parse_sarif` as a parser. *(chosen)*
- **B) A category inside the static-analysis gate.** Rejected: a secret or a critical CVE is not code
  quality and must not be averaged or diluted with style warnings; the two have different semantics
  (a secret blocks with no threshold, a CVE depends on severity and fix availability).

Who runs the scanners:

- **A) The engine only ingests a report the project left at a declared path.** Rejected: a stale clean
  report would read green forever -- the narrated evidence the method refuses.
- **B) The engine runs the declared commands** (`security-scan`), the way `test-run` runs the test
  command, and only a report born of that run counts (ADR-055 / ADR-066). *(chosen)*

## Decision

1. **A `security` gate**, separate from the static-analysis gate. A new `security-scan` subcommand runs
   the commands declared in `uscha.config.json` and records the witnessed result with the tree stamp.
2. **Verdicts:**

   | Finding | Verdict |
   |---|---|
   | A secret in the working tree or in the branch's commits not on the base (`main..HEAD`) | **blocks**, no threshold |
   | A critical or high CVE **with** a fix available | **blocks** |
   | A critical or high CVE **without** a fix | advises, listed in readiness |
   | A medium or low CVE | advises |
   | A declared scanner not installed, failing, timing out, an invalid report, osv-scanner exit 128 (no packages) | **UNMEASURED**, never green |
   | A finding whose severity or fix availability the report does not carry | that finding is **UNMEASURED**, with a named reason |

3. **Modes.** `security.mode: advisory` is the default, so an upgrade breaks nobody: an undeclared gate
   reads "security: not declared" in readiness, one line, exit code unchanged. `security.mode: gate`
   is opt-in: everything above that blocks, blocks, and an unmeasured gate blocks too. **Exception:** a
   secret found blocks `pr-gate` in every mode -- a secret in a PR is an incident, not a quality metric
   (INV-SECRET-02). *(Amended 2026-11-30: so does a scan that is stale or absent, in every mode -- see the
   Amendment below.)*
4. **Freshness.** `security-scan` runs on request, never inside `readiness` (which stays a read). A
   result is evidence of the tree it was born on: a change to a dependency manifest or lockfile, or to
   any tracked file, makes it stale, and stale reads UNMEASURED. `pr-gate` and `check-terminado` require
   it.
5. **Formats.** The contract is generic SARIF (any command that leaves a SARIF counts), tested and
   documented with **gitleaks** (`--report-format sarif`). **osv-scanner** is read from its native JSON
   (`--format json`) through a bounded adapter, because its SARIF carries the fixed version only inside a
   markdown help table and its severity only on the rule (`security-severity`, optional); the JSON carries
   `affected[].ranges[].events[].fixed` and the OSV `severity[]`. The verdict comes from the report's
   content, not from the exit code, with one exception *(amended 2026-11-30)*: gitleaks writes its report (an
   empty-results report when clean) and exits 1 both for leaks and for a scan error, so a SARIF scanner that exits
   1 and reports no finding is UNMEASURED.
6. **Exceptions.** A versioned exceptions file; each entry has the finding's stable fingerprint, a
   reason, who accepted it, and a **mandatory expiry date**. An entry written by an agent carries
   `origin: agent` and does not count until a human confirms it (ADR-044); *(amended 2026-11-30)* a missing
   `origin` is treated as an agent's, and both `origin: human` and `confirmed` are markers, not proof. An expired
   entry blocks again, and no entry counts for more than 90 days from its acceptance.
   Native suppressions (SARIF `suppressions`, `gitleaks:allow` comments) do **not** count: silencing a
   finding leaves a trace only in the exceptions file.
7. **Fingerprints.** osv-scanner: its `primaryLocationLineHash` (sha256 of vuln id, lockfile path and
   package). gitleaks emits no stable fingerprint in SARIF; the engine derives one from the rule id, the
   path and a hash of the secret, then discards the secret. *(Amended 2026-11-30: the hash is `scrypt` keyed with
   a project salt, not a bare sha256 -- see the Amendment.)*
   *Implementation note (2.22.0):* osv-scanner's native JSON carries no `primaryLocationLineHash` (a SARIF-only
   field), so the engine hashes the same inputs -- sha256 of the vulnerability id, the lockfile path (relative to
   its git work tree when absolute) and the package name. Stable inside the engine; not byte-equal to the value
   osv-scanner prints in its SARIF.
8. **The secret is never kept.** gitleaks' SARIF carries the plaintext secret in `region.snippet.text`.
   The engine redacts it on read and never writes it to the ledger, stdout, stderr or any file it
   produces (INV-SECRET-01).
9. **Tools are declared, not installed** (ADR-051, ADR-052): `qa-tools-check` and `doctor` report a
   declared scanner that is not installed; `init` proposes declaring gitleaks and osv-scanner and installs
   nothing.

## Reasons

- A separate gate keeps a security finding from being averaged away and lets "unmeasured" stay honest
  without touching the static gate's state.
- Running the scanner makes the evidence witnessed; an ingested file would let a stale clean report stand.
- Blocking only fixable high-severity CVEs avoids locking a repo with no way out; unfixable ones stay
  visible.
- The secret exception to advisory mode exists because no project should be able to open a PR with a key
  in it for not having switched a mode on.
- Reading osv-scanner's JSON keeps the fix rule measured instead of mostly unmeasured.

## Consequences

+ readiness can no longer read green over a committed secret or a fixable critical CVE.
+ an agent that silences a secret does it in the open: every exception silencing a finding and every change on
  the branch to the security configuration is named in the `pr-gate` output and in the PR message the guard asks
  for. Local enforcement cannot prove that a human wrote an entry (`origin: human` and `confirmed` are markers,
  not proof), so the human reviewer of the PR is the out-of-band check, not the engine.
- a second parser (the osv-scanner JSON adapter) and a new subcommand to maintain.
- the engine runs third-party binaries, with timeouts and install failures to handle.
- the contract is "SARIF plus one native adapter", not pure SARIF.

## Amendment (2026-11-30): the security review, and four owner points

A fresh-context review of the 2.22.0 candidate found defects, and the owner took four decisions. All of it ships in
2.22.0; the decisions above stand except where this section says otherwise.

- **A scan error is not a clean scan (B1).** Read from gitleaks v8.30.1 (`cmd/root.go`, `findingSummaryAndExit`):
  it writes the report -- an empty-results report when clean -- and exits 1 both when it finds leaks and when the
  scan fails (for example `git log main..HEAD` failing on a repo whose base is `master`, or a CI checkout without a
  local `main`); a clean run exits 0. So a SARIF scanner that exits 1 and reports no finding reads UNMEASURED
  ("scanner exited 1 with no findings: a scan error"), and a SARIF whose invocation says
  `executionSuccessful: false` reads UNMEASURED while its findings still count. Earlier text that said a clean
  gitleaks run leaves no report was wrong.
- **The stamp skips only what the engine owns (B2).** The tree stamp ignored any path with a `.uscha` component, so
  a secret under `any/.uscha/x` hid from the stale check. It now skips only the exact names the engine writes (see the
  second adversarial review below for how that was tightened: the lock, a tmp of eight random characters, a recovery
  file of the engine's shape, the profiler's log and its one rotated generation under the ledger folder's own `.uscha`,
  never a file git tracks); the ledger and the exceptions file are hashed apart. The same hole existed in `_is_ledger_footprint`'s other callers (the origin dirt check, the
  small-change file count, the seal's dirt check, the slice path check); 2.25.3 closed it: they call `_footprint_in`, which is anchored to the
  directories a ledger lives in (AC-SEC-32).
- **`--ignore-gitleaks-allow` is required (B3).** gitleaks honors a `gitleaks:allow` comment and leaves the finding
  out of its report. The flag is a root persistent flag of gitleaks v8.30.1 (`cmd/root.go`), so `gitleaks git` and
  `gitleaks dir` both accept it. A declared command that runs gitleaks without it reads UNMEASURED with that reason.
- **Fingerprints are salted and slow (S3).** The secret hash inside the fingerprint is `scrypt` (n=2^14, r=8, p=1)
  keyed with a project salt, replacing a bare sha256 that a dictionary recovers for a low-entropy secret. The salt is
  generated once by `security-scan` and stored, with the kdf name, in the exceptions file, which is committed, so
  fingerprints match across machines and in CI. It defeats a table built ahead of time, not a targeted attack on a
  known-weak secret. Where this Python's `hashlib` has no scrypt the file records `pbkdf2-sha256-600000` and that
  kdf is used from then on; a file naming a kdf this machine cannot compute reads UNMEASURED.
- **The report is not left in the system temp (S4).** The scanner's report (it holds the plaintext secret) is written
  under `<ledger folder>/.uscha/sec-tmp-<pid>-<random>/` (the directory ignores itself), removed in `finally`, and a
  leftover of a killed run is swept at the start of the next `security-scan`.
- **Decisions 3 and 4 amended: a fresh scan is required in every mode.** When any scanner is declared, `pr-gate` and
  the guard block in every mode, `advisory` included, while the scan is stale or absent: "security scan stale/absent:
  run security-scan". A declared scanner that is not installed or fails, on a fresh scan, still blocks only in `gate`
  mode (decision 3 as written).
- **Security changes on the branch are listed, not blocking.** `pr-gate` (JSON `security.changed_on_branch`,
  `branch_base`, `base_unknown`) and the guard's message list the files changed against the merge-base of the base
  branch (and uncommitted): the `security` block of `uscha.config.json` (its content at the base against now), the
  exceptions file, `.gitleaksignore`, `.gitleaks.toml`, `.osv-scanner.toml` / `osv-scanner.toml` at any depth, under the heading
  "Security configuration changed on this branch - review before merging:". When no base resolves it says "base
  unknown". Removing the declaration is listed too.
- **Exceptions: capped, listed, never assumed human.** An entry counts for at most 90 days from `accepted_on`
  (clamped to today; `accepted_on` is mandatory since the second adversarial review below), and the output says when
  it capped one. Every valid exception silencing a finding is listed in `pr-gate`
  and `readiness` (fingerprint, reason, accepted_by, expires). A missing `origin` is an agent's unless `confirmed`
  is present; `confirmed` is a marker, not proof.
- **Honest claims (decision 6, the Consequences, INV-SECRET-02).** A secret found blocks the PR in every mode;
  silencing it leaves a visible, named trace in `pr-gate` and the PR message; local enforcement cannot prove that a
  human wrote an entry; the human reviewer of the PR is the out-of-band check.
- **Second adversarial review (2026-11-30).** A second review of the candidate found a blocker and three should-fix
  points; each has a RED case (T206, AC-SEC-22..27). (1) The stamp skipped ledger-folder files by pattern
  (`QA-LEDGER.json.<anything>.tmp`, `.recovery-*`, `.lock`), so a committed file with such a name held a secret with
  the scan CLEAR: it now skips only the exact names the engine writes (the lock; a tmp of eight random `[a-z0-9_]`
  characters; `recovery-<command>-<UTC stamp>-<pid>.json`) and never a file git tracks (a committed lock that is
  byte for byte what the engine writes is the one exception: every writer rewrites it; see the third review). (2) The
  ledger and the exceptions file were skipped by whole content: they are now hashed without their engine-written
  fields (the ledger without `security_scans`, `updated_at`, `integrity`, `measured`, `readiness_history`; the
  exceptions file without `salt`, `kdf` and the known fields of its entries -- the third review made the left-out
  fields conditional on their shape), so a secret added after the scan stales it, and a ledger write by another
  command after the scan does too (scan last). (3) The carry-over of secrets was keyed by scanner name, so a
  renamed and broken scanner dropped one: the previous record's secrets now stay while no SARIF scanner measured on the
  fresh scan, until a measured secret scan clears them. (4) Owner decision: `accepted_on` is mandatory on an
  exception; an entry without it does not count (listed as ignored). Nits: an unwritable `.uscha` makes the scanner
  UNMEASURED (no fallback to the system temp); the slow hash of the secrets is bounded by the scanner's timeout; kept
  and written down: an unreadable exceptions file gives unsalted fingerprints, `_resolve_base` tries the local `main`
  (an agent that advances it to HEAD empties `changed_on_branch`), the known fields of an entry are not hashed.
- **Third adversarial review (2026-11-30).** A third review found two blockers in the stamp of the second round; each
  has a RED case (T207, AC-SEC-28..31). (1) The ledger fields the stamp left out of the hash (`security_scans`,
  `updated_at`, `integrity`, `measured`, `readiness_history`) and the exceptions file's `salt` and `kdf` were ignored
  by name, so free text hidden there kept the scan CLEAR. Owner decision (option A): they are validated by SHAPE
  instead of ignored -- known keys only, a type and a bound for every value, closed lists for the enums, `_now()`
  timestamps, 64-hex digests; `salt` is 32 lowercase hex characters and `kdf` one of the two names the engine knows --
  and a field out of shape stays in the hash, so it stales the scan. What the engine writes keeps the scan current
  (`readiness --record`, rescans); scan last still holds for any other ledger write. A shape cannot tell a bounded
  free-text leaf of the engine's own records from the real value (every string leaf and dict key of the engine's own
  records -- a finding's rule, path, package, version, commit, fixed_in, severity_reason and fix_reason, a scanner's
  name and reason, the keys of tree, lockfiles and own, the next criterion's id and text in measured, cap_applied, a
  repo or phase name, the reports of a history entry; at most 2000 characters each, a 64-hex value in a digest field
  included; the leaves are bounded one by one, not in aggregate), and
  the known fields of an exception entry stay unhashed: those are documented limits. (2) The committed-lock exemption
  allowed about ninety free bytes; it now holds only for a lock that is byte for byte what the engine writes (a pid
  below 2^32, a command from the parser's own list -- the one `facts` counts --, a `+00:00` timestamp that is a real
  date, one newline at most) or an empty file. Nit: the `_sec_skip_factory` docstring wrapped mid-sentence.
- **Documented limits.** A SARIF declared as a secret scanner treats every result as a secret. One exception covers
  the same secret value in the same file at any line (the fingerprint has no line). `guard-pr-gate.py` gates
  ready-for-review PRs, so a draft PR is not gated.

## Out of scope

- A STRIDE threat model (a later ADR).
- Scanning the whole git history (a secret already on the base branch needs rotation, not a gate).
- Rotating secrets or upgrading dependencies automatically: the engine measures and blocks; fixing is
  the human's or the agent's work.
- Live verification of a secret against its service (network traffic with credentials).
- License compliance; container image and IaC scanning (Trivy, checkov); converters for `npm audit` and
  `pip-audit`; SAST of code (the static-analysis gate covers it).

## Dependencies

ADR-044 (agent origin markers), ADR-051 (declared QA tools), ADR-052 (the installer installs nothing),
ADR-055 / ADR-066 (a report is born of the run), ADR-065 (the ledger lock).

## Implementation Plan

- Affected paths: the engine (`security-scan`, the `security` gate in readiness, `pr-gate`,
  `check-terminado`, the osv-scanner JSON adapter, redaction), `uscha.config.json` schema
  (`security.mode`, `security.scanners`), `init`, `doctor`, `qa-tools-check`, the devloop SKILL, README /
  REFERENCE, `CONSTITUTION.md`.
- Patterns: the `test-run` witnessed run (ADR-055/066); `parse_sarif`; the ADR-044 origin rule.
- Tests: fixtures taken from gitleaks' `testdata/expected/report/sarif_simple.sarif` and osv-scanner's
  output snapshots, plus a seeded secret searched for in everything the engine produced.

## Verification

- [ ] The criteria AC-SEC-01..12 in `docs/security-gate/SPEC.md`, and AC-SEC-13..21 of the security review (see the
  Amendment), are green in the suite.
- [ ] Zero bytes of a seeded secret appear in anything the engine wrote or printed.
