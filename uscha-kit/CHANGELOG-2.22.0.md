# uscha-kit 2.22.0 -- a security gate: the engine runs the declared secret and dependency scanners, and a secret found on the branch always blocks the PR

One owner decision (ADR-068, criteria AC-SEC-01..31, smoke T204 to T207; AC-SEC-13..31 are the fixes of three
adversarial security reviews of the candidate and four owner points, listed at the end), plus one fix to the golden
guard (AC-GG-01..07, smoke T208): `readiness` could read green over a
committed API key or a dependency with a fixable critical CVE, because the static gate measures code quality and not
secrets or the supply chain. One new subcommand (`security-scan`, 70 in all). A project that declares no scanner
prints what 2.21.0 printed plus one readiness line.

## The security gate (AC-SEC-01..12, smoke T204)

- **The engine runs the scanners, the way `test-run` runs the test command.** `uscha.config.json` declares
  `security: {mode, scanners: {name: command with {out}}, timeout_s, exceptions}`; `security-scan` runs each command
  with a timeout, in the ledger's folder, and reads only the file at the `{out}` path the engine created. A report
  counts only when it was born of the run (absent before it, a regular file after it, by its own stat -- ADR-055 /
  ADR-066); a clean report a project left lying around reads nothing. The record (findings without secrets, the
  tree stamp, the lockfile hashes, one entry per scanner) lands under the ledger lock like a `test-run` (ADR-065:
  phase A runs the scanners with no lock, phase B reloads and saves). `--json`.
- **The verdict comes from the report's content, with one use of the exit code** (gitleaks writes its report, an
  empty-results report when clean, and exits 1 both for a leak and for a scan error; a clean run exits 0). Exit 0 and
  1 are both read; a SARIF scanner that exits 1 and reports no finding is a scan error, UNMEASURED; 127 (could not
  run), 128 (osv-scanner found no packages), any other code, a timeout, a missing or invalid report, or a program that
  is not installed leaves THAT scanner UNMEASURED and the gate UNMEASURED, never green. A scanner's own stdout and
  stderr are discarded: they may print the secret.
- **Two formats.** SARIF is read as secrets (tested with gitleaks `--report-format sarif`; any command that leaves a
  SARIF counts, and every result in it is a secret finding). osv-scanner is read from its native `--format json`
  through a bounded adapter (`parse_osv_json`, at most 5000 findings): its SARIF carries the fixed version only in a
  markdown table and its severity only optionally. Severity is the group's `max_severity`, else the CVSS v3 base score
  computed from the record's vector (the engine ships the v3 formula), else the database's severity label, mapped with
  the standard CVSS v3 bands (9.0-10 critical, 7.0-8.9 high, 4.0-6.9 medium, 0.1-3.9 low). The fix is an
  `affected[].ranges[].events[].fixed` of the package. A finding whose severity is not carried, or a critical or high
  one whose fix availability is not, is UNMEASURED with the reason named, never counted as fixable or as safe.
- **What blocks.** A secret blocks `pr-gate` in every mode (INV-SECRET-02) and, in `gate` mode, `check-terminado`.
  In `gate` mode a critical or high CVE with a fix blocks, and so does an UNMEASURED gate. In `advisory` mode (the
  default) everything but a secret advises. A critical or high CVE without a fix, and every medium or low, advise.
  With any scanner declared, a scan that is stale or absent blocks `pr-gate` in EVERY mode ("security scan
  stale/absent: run security-scan"); a declared scanner that is not installed or fails, on a fresh scan, keeps the ADR
  rule and blocks only in `gate` mode.
- **Freshness.** `security-scan` runs on request and never inside `readiness`. A scan is evidence of the tree it was
  born on: HEAD, every changed or untracked path (by content hash), every dependency manifest and lockfile, in the
  ledger's folder and in each configured repo. Any difference reads UNMEASURED and names what moved; putting the tree
  back reads current again; a HEAD that moved only by committing the ledger, its footprint or the exceptions file does
  not count (the seal tolerates the same); the stamp skips ONLY the exact names the engine writes (the lock, a tmp of
  eight random characters, a recovery file of `_recovery_write`'s shape, the profiler's two files under the ledger
  folder's own `.uscha`) and only while git does not track them; the ledger and the exceptions file are hashed
  without their engine-written fields, so a secret under `any/.uscha/x`, in a committed file named like a footprint, or
  added to the ledger or the exceptions file after the scan makes the scan stale. A scan that found a secret keeps blocking `pr-gate` after the tree moves
  until a new scan says otherwise, and a scanner that crashes or times out on a rescan keeps the secrets its last
  measured scan found (marked `carried_from`), as does a renamed or removed one while no secret scanner measured. `readiness` and `phase --require pr-ready` do not read the gate.
- **Exceptions.** `SECURITY-EXCEPTIONS.json` beside the ledger: fingerprint, reason, accepted_by, `expires` and
  `accepted_on` are mandatory. An expired entry blocks again with no rescan; no entry counts for more than 90 days from
  `accepted_on` and the output says when it capped one; a missing `origin` is treated as an agent's, and an
  agent's entry counts only with a `confirmed` date (ADR-044) -- `origin: human` and `confirmed` are a marker, not
  proof, because nothing local can tell who wrote an entry; an incomplete entry, or an unreadable file (never
  overwritten), is no exception and is named. Every valid exception silencing a finding is listed in `pr-gate` and
  `readiness`. SARIF `suppressions` are recorded on the finding and do not count; a `gitleaks:allow` comment would
  keep a finding out of gitleaks' report, so a command that runs gitleaks without `--ignore-gitleaks-allow` is
  UNMEASURED (the proposal passes it).
- **Fingerprints.** Secrets: `sha256(rule id, path, scrypt(secret, project salt))` (scrypt n=2^14 r=8 p=1; the
  salt is generated once by `security-scan` and kept with the kdf name in the committed exceptions file; where this
  Python has no `hashlib.scrypt` the file records `pbkdf2-sha256-600000` and uses it from then on; a file naming a kdf
  the machine cannot compute reads UNMEASURED). The salt defeats a table built ahead of time, not a targeted attack
  on a known-weak secret. Dependencies: `sha256(vulnerability id, lockfile path, package)`, with an absolute lockfile
  path taken relative to the git work tree that holds it. Both are stable across scans of the same finding.
- **The secret is never kept (INV-SECRET-01).** gitleaks' SARIF carries the plaintext in `region.snippet.text`; the
  engine hashes it on read into the fingerprint and drops it. It is not written to the ledger, stdout, stderr, the
  recovery file or any other file; the report the scanner wrote (under `<ledger folder>/.uscha/sec-tmp-<pid>-*`, a
  self-ignoring directory) is deleted after the read, and a leftover of a killed run is swept by the next scan.
  AC-SEC-08 seeds a secret,
  runs every path (scan with and without `--json`, readiness, pr-gate, check-terminado, doctor, qa-tools-check, a
  scanner that prints the secret on both streams, one whose invalid report contains it) and searches the ledger, every
  file in the project folders, stdout and stderr for its bytes: none.
- **Wiring.** `readiness` prints `--- security: not declared` when nothing is declared (the only change for such a
  project; its JSON is identical), else a `--- security (mode): STATE -- ...` line with the reasons. `pr-gate` adds a
  `security` object to its JSON (declared projects only; also, when the declaration was removed on the branch, a
  `declared: false` object that lists that) and refuses on `security.pr_blocks`; `guard-pr-gate.py` prints its
  reasons, and, whether it passes or blocks, the security changes of the branch and the exceptions in force
  (`security.changed_on_branch`, `security.excepted_detail`) -- on a pass as hook context for the agent to paste into
  the PR description. `check-terminado` consults the gate in `gate` mode only. `doctor` and `qa-tools-check` report a
  declared scanner that is not on PATH. `install-uscha init` writes a proposal (gitleaks and osv-scanner, advisory)
  under `_security`, a key the engine ignores; installing the scanners and renaming the key are the owner's acts.

## The security review (AC-SEC-13..21, smoke T205)

A fresh-context review of the candidate, and four owner points, fixed before the release:

- **A scan error is not clean (B1).** gitleaks exits 1 for a leak and for a failed scan (for instance a base branch
  that is `master`, or a CI checkout without a local `main`); a SARIF scanner that exits 1 and reports nothing reads
  UNMEASURED, and `executionSuccessful: false` does too, its findings still counting.
- **The stamp skips only what the engine owns (B2).** A secret under `any/.uscha/x` no longer hides from the stale check.
- **`--ignore-gitleaks-allow` is required (B3).** A command that runs gitleaks without it reads UNMEASURED.
- **Fingerprints are salted scrypt (S3)** and the report lives under `.uscha`, with leftovers swept (S4).
- **A fresh scan is required in every mode (point 1).** With a scanner declared, a stale or absent scan blocks `pr-gate`
  and the guard in `advisory` too: "security scan stale/absent: run security-scan". A declared scanner that is not
  installed or fails, on a fresh scan, still blocks only in `gate` mode.
- **Security changes on the branch are listed (point 2).** The `security` block against the base, the exceptions
  file, `.gitleaksignore`, `.gitleaks.toml`, `.osv-scanner.toml` / `osv-scanner.toml`: in `pr-gate` and in the guard's message under
  "Security configuration changed on this branch - review before merging:". Not blocking; "base unknown" when no base
  resolves.
- **Exceptions (point 3).** Capped at 90 days from `accepted_on` (mandatory since the second review), every valid one listed in
  `pr-gate` and `readiness`, a missing `origin` treated as an agent's.
- **Honest claims (point 4).** INV-SECRET-02, the ADR, the SPEC, REFERENCE and the SKILL now claim a visible, named
  trace -- not a prevention -- and say `confirmed` is a marker, not proof.

## Behavior change on upgrade

- `readiness` text gains one line, `--- security: not declared`, for every project that declares no scanner. Nothing
  else about it, its JSON, `pr-gate` or `check-terminado` changes for such a project (AC-SEC-10 compares with 2.21.0).
- A `security` block in `uscha.config.json` that is not valid is refused by every command, exit 2 (the posture of
  `language`).
- The generated `uscha.config.json` carries one more key, `_security` (inactive). A second `install-uscha init` over a
  config written by 2.21.0 reports it as a conflict, as it already did when the version field moved.
- `security-scan` is the 70th subcommand; the published subcommand counts and the engine table in the
  `docs/uscha-claude-code-doc` twins moved with it.

## Honest limits

- **The real gitleaks and osv-scanner were not run end to end.** The suite proves the engine with stub scanners that
  write fixtures shaped like the upstream reports (gitleaks SARIF modeled on `testdata/expected/report/
  sarif_simple.sarif`, osv-scanner JSON on its documented results shape; upstream snapshots read 2026-11-30, gitleaks
  v8.30.1 and osv-scanner v2.7.1) and exit with the real tools' codes. A field the real report spells differently
  reads UNMEASURED or invalid, never clean; the first real run is the measurement.
- **The osv-scanner JSON carries no `primaryLocationLineHash`** (that is a SARIF field): the fingerprint hashes the
  same inputs (vulnerability id, lockfile path, package) rather than reading osv-scanner's own value, so it is stable
  inside this engine, not equal to the value osv-scanner prints in its SARIF. This deviates from ADR-068 decision 7 and
  SPEC AC-SEC-09 as written; both carry an implementation note.
- `--ignore-gitleaks-allow` was read in gitleaks v8.30.1 `cmd/root.go` as a root persistent flag, so `gitleaks git` and
  `gitleaks dir` both accept it; the engine requires it on every command that runs gitleaks.
- Every SARIF result is a secret: a SARIF from another kind of tool (SAST, IaC) declared as a security scanner would
  block every PR. Declare secret scanners only.
- A `--redact`ed gitleaks report carries no secret to hash: the fingerprint then falls back to the position and the
  commit, which is less stable.
- A scanner that exits 0 or 1 without leaving a report reads UNMEASURED (gitleaks v8.30.1 writes its report even when
  clean, so for it that is a failure). A scanner's own diagnostics are discarded, so the reason says "exit N" or "no
  report", not why. osv-scanner exiting 1 with a readable report that lists no vulnerability reads clean (its error
  codes are 127 and 128).
- The branch listing is computed by `pr-gate` (and so printed by the guard), not by `readiness`. A deleted or renamed
  config or scanner file is listed under the name it had; `osv-scanner.toml` (the name osv-scanner v2.7.1 reads) is
  listed besides `.osv-scanner.toml`. A project that never had the gate (no scan recorded, no frozen block, no
  exceptions file beside the ledger) pays no git read for it, so a declaration removed on a branch before any scan or
  salt existed is not listed.
- The first `security-scan` creates `SECURITY-EXCEPTIONS.json`; commit it (untracked, in a ledger folder inside a repo,
  the seal's dirt check reads it as a change no snapshot covers -- from the code, not measured by the suite).
- One exception covers the same secret value in the same file at any line: the fingerprint has no line.
- The salt defeats a precomputed table, not a targeted attack on a known-weak secret; deleting it changes every
  fingerprint.
- `guard-pr-gate.py` gates ready-for-review PRs (`gh pr create` without `--draft`, `gh pr ready`): a draft PR is not
  gated, as before. The guard's allow-path output (the lists above) is hook context for Claude Code; the suite proves
  the guard prints it, not that a host shows it.
- Local enforcement cannot prove a human wrote an exception entry; the human reviewer of the PR is the out-of-band
  check, and the named trace in `pr-gate` and the PR message is what lets that reviewer find it.
- The same hole as B2 (any `.uscha` component, or a footprint file name, skipped at any depth) remains in the other
  callers of `_is_ledger_footprint`: the origin dirt check, the small-change file count, the seal's dirt check and the
  slice path check. They are reported, not changed here.
- `security-scan` runs from the ledger's folder: a command that scans a repo elsewhere names its path. The stamp
  covers the ledger's folder and every configured repo; a tree outside git cannot be stamped and reads UNMEASURED.
- Scanning the whole git history, live verification of a secret, license, container and IaC scanning, `npm audit` and
  `pip-audit` converters, and a STRIDE threat model stay out of scope (ADR-068).

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.

## The second security review (AC-SEC-22..27, smoke T206)

A second adversarial review of the candidate found a blocker and three should-fix points, fixed before the release:

- **A footprint-shaped name hid a secret (blocker).** The stamp skipped `QA-LEDGER.json.<anything>.tmp`, `.recovery-*`
  and `.lock` by pattern, so a committed file with such a name held a secret with the scan still CLEAR. It now skips only
  the exact names the engine writes and never a file git tracks.
- **The ledger and the exceptions file were skipped whole.** Both are now hashed without their engine-written fields
  (the ledger without its scan records, seal and readiness snapshot; the exceptions file without `salt`, `kdf` and the
  known fields of its entries; the third review made the left-out fields conditional on their shape), so a secret added
  to either after the scan stales it; the engine's own writes do not.
  A ledger write by another command after the scan makes it stale: scan last.
- **A rename dropped a carried secret.** The secrets of the previous record stay while no secret scanner measured on the
  fresh scan, whatever the scanners are called; a measured secret scan clears them.
- **`accepted_on` is mandatory** on an exception: an entry without it does not count and is listed as ignored. The 90-day
  cap counts from it. An entry written for 2.22.0 candidates without `accepted_on` needs the date added.
- Nits: an unwritable `.uscha` makes the scanner UNMEASURED instead of writing the report to the system temp; the slow
  hash of the secrets is bounded by the scanner's timeout; the limits that stay are written down (unsalted fingerprints
  from an unreadable exceptions file, the local `main` as a base, the known fields of an exception entry not hashed).

## The third security review (AC-SEC-28..31, smoke T207)

A third adversarial review of the candidate found two blockers in the stamp, fixed before the release:

- **Free text hid in the fields the stamp left out of the hash (blocker).** `security_scans`, `updated_at`,
  `integrity`, `measured` and `readiness_history` in the ledger, and `salt` and `kdf` in the exceptions file, were
  ignored by name, so a secret placed there kept the scan CLEAR. They are now validated by SHAPE (known keys only, a
  type and a bound for every value, closed lists for the enums, `_now()` timestamps, 64-hex digests; `salt` is 32
  lowercase hex characters, `kdf` one of the two names the engine knows) and a field out of shape stays in the hash,
  so it stales the scan. What the engine writes keeps the scan current; scan last still holds for any other ledger
  write. A ledger written by an older engine in another shape reads stale once. Limits that stay: a shape cannot tell
  a bounded free-text leaf of the engine's own records from the real value (every string leaf and dict key of the
  engine's own records -- a finding's rule, path, package, version, commit, fixed_in, severity_reason and fix_reason,
  a scanner's name and reason, the keys of tree, lockfiles and own, the next criterion's id and text in measured,
  cap_applied, a repo or phase name, the reports of a history entry; at most 2000 characters each, a 64-hex value in a
  digest field included; the leaves are bounded one by one, not in aggregate), and the known fields of an exception entry are not hashed.
- **The committed-lock exemption carried about ninety free bytes (blocker).** A committed lock is exempt only when it
  is byte for byte what the engine writes (a pid below 2^32, a subcommand of the parser's own list, a `+00:00`
  timestamp that is a real date, one newline at most) or empty; any other byte makes it count.

## Fixed: the golden guard reads paths, not text (AC-GG-01..07, smoke T208)

- **`block-approved-writes.py` blocked ordinary code.** It walked the whole tool input and refused when the golden suffix
  appeared anywhere, so writing a Java enum `PaymentState` constant, a TS `Status` member, or an Agent prompt that
  merely mentioned one was blocked although no golden was touched. Write, Edit, MultiEdit and NotebookEdit are now judged
  on the path argument only (basename ending in the suffix, optionally followed by extensions, any case); Bash looks for
  the suffix as a path token (an all-uppercase bare constant reads as an identifier); other tools are read on path-like
  keys only; Agent and Task write nothing. A malformed payload still blocks, and `_bash_writes` is unchanged.
- **The legacy `block-approved-writes.ps1` is retired on install.** A machine that registered the July `.ps1` and the
  kit's `.py` ran two guards; `install-uscha.py install` now removes a PreToolUse registration of the `.ps1` (reported
  as `remove-legacy-hook`), and `doctor` warns (`legacy_hook_registered: true`, a key present only then) while one is left.
