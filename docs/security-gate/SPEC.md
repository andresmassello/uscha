# Security gate -- SPEC (ADR-068)

Narrative spec and acceptance criteria for ADR-068. **Promoted (2.22.0):** the criteria AC-SEC-01..12 now live in
`ACCEPTANCE.md` (section "The security gate (2.22.0)") and are measured by smoke T204; AC-SEC-13..21 (the security
review, listed at the end) are measured by T205 and AC-SEC-22..27 (the second adversarial review) by T206; this file stays as the
narrative (repo rule 8). Where the criteria below differ in wording from `ACCEPTANCE.md`, `ACCEPTANCE.md` wins. Facts about the scanners were read from their source on
2026-11-30: gitleaks v8.30.1, osv-scanner v2.7.1.

## Configuration

```json
"security": {
  "mode": "advisory",
  "scanners": {
    "secrets": "gitleaks git --log-opts=\"main..HEAD\" --ignore-gitleaks-allow --report-format sarif --report-path {out} .",
    "secrets_tree": "gitleaks dir --ignore-gitleaks-allow --report-format sarif --report-path {out} .",
    "dependencies": "osv-scanner scan source --format json --output {out} ."
  },
  "timeout_s": 300,
  "exceptions": "SECURITY-EXCEPTIONS.json"
}
```

The command shapes are illustrative; the engine substitutes `{out}` with a path it owns and reads only
that file. `mode` is `advisory` (default) or `gate`. A command that runs gitleaks must carry
`--ignore-gitleaks-allow` (a root persistent flag of gitleaks v8.30.1, so `git` and `dir` both take it); without it
the scanner reads UNMEASURED. The exceptions file also holds the project salt of the secret fingerprints:
`{"salt": "...", "kdf": "scrypt-n16384-r8-p1", "exceptions": [...]}`, created by the first `security-scan` and meant
to be committed.

## Scanner facts that shape the design

- **gitleaks:** SARIF per finding carries `ruleId`, the path, a region, and the plaintext secret in
  `region.snippet.text`; no `level`, no severity, no stable fingerprint (`partialFingerprints` holds
  commit metadata). It writes its report -- an empty-results report when clean -- and exits: leaks →
  `--exit-code` (default 1); clean → 0; scan error → 1 (v8.30.1, `cmd/root.go`, `findingSummaryAndExit`). So exit 1
  with no finding is a scan error, not a clean scan. `git --log-opts` takes a commit range; `dir` scans the working
  tree. `--ignore-gitleaks-allow` is a root persistent flag.
- **osv-scanner:** SARIF `level` is always `warning`; severity is an optional `security-severity` on the
  rule; the fixed version appears only in the rule's markdown help. JSON carries the full OSV record
  (`affected[].ranges[].events[].fixed`, `severity[]`). Fingerprint: `primaryLocationLineHash`. Exit: 0
  clean, 1 vulns found, 127 error, 128 no packages found.

## Acceptance criteria

- [ ] AC-SEC-01 - `security-scan` runs the declared commands and records the witnessed result with the
  tree stamp; a report that was not born of that run (absent before and present after, or changed by
  its own stat) does not count.
- [ ] AC-SEC-02 - a secret found on the branch blocks `pr-gate` in `advisory` and in `gate` mode; in
  `gate` mode it also blocks `check-terminado`.
- [ ] AC-SEC-03 - a critical or high CVE with a fix blocks in `gate` and advises in `advisory`; without a
  fix, or of medium or low severity, it advises in every mode.
- [ ] AC-SEC-04 - a finding whose severity or fix availability the report does not carry is UNMEASURED
  with a named reason, never counted as fixable or as safe.
- [ ] AC-SEC-05 - a declared scanner not installed, timing out, exiting unexpectedly, leaving an invalid
  SARIF or JSON, or osv-scanner's exit 128 leaves the gate UNMEASURED, never green.
- [ ] AC-SEC-06 - a change to the tree or to a dependency manifest or lockfile after the scan makes the
  result stale, and stale reads UNMEASURED.
- [ ] AC-SEC-07 - exceptions: a valid entry silences its fingerprint until it expires; an expired one
  blocks again; an `origin: agent` entry without human confirmation does not count; SARIF
  `suppressions` and `gitleaks:allow` comments do not count.
- [ ] AC-SEC-08 - the text of a seeded secret appears nowhere in the ledger, stdout, stderr or any file
  the engine writes.
- [ ] AC-SEC-09 - the gitleaks fingerprint (rule id, path, salted scrypt hash of the secret) is stable across two
  scans of the same finding; the osv-scanner fingerprint is its `primaryLocationLineHash`. *(As built: the JSON has
  no such field, so the engine hashes its inputs; see the implementation note in ADR-068. The secret hash became a
  salted scrypt in the security review, AC-SEC-16.)*
- [ ] AC-SEC-10 - a project that declares no scanner sees one added readiness line ("security: not
  declared") and no other change, exit code unchanged.
- [ ] AC-SEC-11 - `doctor` and `qa-tools-check` report a declared scanner that is not installed.
- [ ] AC-SEC-12 - README, REFERENCE and the devloop SKILL describe what the engine does (repo rule 2).

## The security review (ADR-068 amendment of 2026-11-30)

A fresh-context review found defects and the owner took four decisions; the ADR carries the amendment, these are
the criteria (promoted into `ACCEPTANCE.md`, measured by T205).

- [ ] AC-SEC-13 - a SARIF scanner that exits 1 and reports no finding is UNMEASURED ("a scan error"), as is a SARIF
  whose invocation says `executionSuccessful: false` (its findings still count); a clean exit 0 is clean.
- [ ] AC-SEC-14 - the tree stamp skips only the exact files the engine owns; a secret under `any/.uscha/x` or in a
  file named like a ledger footprint in a subfolder makes the scan stale (AC-SEC-22 tightens "exact").
- [ ] AC-SEC-15 - a declared command that runs gitleaks without `--ignore-gitleaks-allow` is UNMEASURED with that
  reason; `install-uscha init` proposes both gitleaks commands with the flag.
- [ ] AC-SEC-16 - the secret fingerprint is `sha256(rule, path, scrypt(secret, project salt))`, the salt lives in the
  exceptions file and is created only by `security-scan`; a kdf the file names is the kdf used.
- [ ] AC-SEC-17 - the scanner's report lives under `<ledger folder>/.uscha/sec-tmp-<pid>-*`, is removed in `finally`,
  and a leftover of a dead owner or older than the timeout is swept by the next scan.
- [ ] AC-SEC-18 - with any scanner declared, `pr-gate` and the guard block in every mode while the scan is stale or
  absent ("security scan stale/absent: run security-scan"); an uninstalled or failing scanner on a fresh scan blocks
  in `gate` mode only.
- [ ] AC-SEC-19 - the security configuration changed on the branch (the `security` block against the base, the
  exceptions file, `.gitleaksignore`, `.gitleaks.toml`, `.osv-scanner.toml` / `osv-scanner.toml`) is listed in `pr-gate` (JSON
  `security.changed_on_branch`) and in the guard's message, never blocking; an unknown base is said, not guessed;
  removing the declaration is listed.
- [ ] AC-SEC-20 - an exception counts for at most 90 days from `accepted_on` (mandatory, AC-SEC-26) and the output says
  so; every valid exception silencing a finding is listed in `pr-gate` and `readiness`; a missing `origin` is an
  agent's unless `confirmed` is present.
- [ ] AC-SEC-21 - the constitution, the ADR, the SPEC, REFERENCE, the SKILL and the changelog claim exactly what the
  code does (a visible trace, not a prevention; a marker, not proof).

## The second adversarial review (ADR-068 amendment of 2026-11-30)

A second review found a blocker and three should-fix points (T206, `.security3-cases.json`):

- [ ] AC-SEC-22 - a file in the ledger folder is not the tree under scan only when its name is exactly one the engine
  writes (`<ledger>.lock`, `<ledger>.<8 random [a-z0-9_]>.tmp`, `<ledger>.recovery-<command>-<UTC stamp>-<pid>.json`)
  and git does not track it: a tracked file with such a name, or any other name, holding a secret makes the scan stale
  (a tracked lock that is byte for byte what the engine writes, AC-SEC-30, is the one exception).
- [ ] AC-SEC-23 - the ledger is hashed without its engine-written fields; a secret added to the rest of it stales the
  scan (committed or not) and a `security-scan` followed by `readiness`, `doctor`, `check-terminado` or `pr-gate`
  does not stale itself.
- [ ] AC-SEC-24 - the exceptions file is hashed without `salt`, `kdf` (in the shape the engine writes, AC-SEC-29)
  and the known fields of its entries; an unknown
  top-level field or an unknown entry field holding a secret stales the scan, editing an entry does not.
- [ ] AC-SEC-25 - the secrets of the previous record stay while no SARIF scanner measured on the fresh scan,
  whatever the scanners are called, and a scanner that did not measure keeps its own findings; a measured secret scan
  clears them; an osv scan clears nothing.
- [ ] AC-SEC-26 - `accepted_on` is mandatory on an exception: an entry without it does not count and is listed as
  ignored with the field named; the 90-day cap counts from it.
- [ ] AC-SEC-27 - an unwritable `.uscha` makes the scanner UNMEASURED and leaves nothing in the system temp; the slow
  hash of the secrets is bounded by the scanner's timeout; the limits that remain (unsalted fingerprints from an
  unreadable exceptions file, the local `main` as a base, the known fields of an entry not hashed) are written down.

Limits stated so they are not discovered later: a SARIF declared as a secret scanner treats every result as a secret;
one exception covers the same secret value in the same file at any line (the fingerprint has no line); the salt
defeats a precomputed table, not a targeted attack on a known-weak secret; `guard-pr-gate.py` gates ready-for-review
PRs, so a draft PR is not gated; osv-scanner exiting 1 with no vulnerabilities in a readable report reads clean (its
exit 127 and 128 are the error codes).

## The third adversarial review (ADR-068 amendment of 2026-11-30)

A third review found two blockers in the stamp (T207, `.security4-cases.json`); the owner chose to validate the shape
of the fields the stamp leaves out of the hash instead of ignoring them:

- [ ] AC-SEC-28 - the ledger fields the stamp does not hash (`security_scans`, `updated_at`, `integrity`, `measured`,
  `readiness_history`) are validated by SHAPE, not ignored: known keys only, a type and a bound for every value,
  closed lists for the enums, `_now()` timestamps, 64-hex digests. A field out of shape stays in the hash, so foreign
  text there (a string in `readiness_history`, an extra key in `measured` or in a scan record, a free `updated_at`, a
  reason past its bound) stales the scan, committed or not; what the engine writes (`readiness --record`, rescans
  with findings of both kinds) keeps it current. Bounded free-text leaves of the engine's own records stay a limit.
- [ ] AC-SEC-29 - in the exceptions file `salt` and `kdf` are left out of the hash only in the shape the engine
  writes: `salt` 32 lowercase hex characters, `kdf` one of the two names it knows; any other value stales the scan.
- [ ] AC-SEC-30 - a tracked lock is exempt only when it is byte for byte what the engine writes (`{"pid": N,
  "command": C, "since": T}`, at most one newline, N below 2^32 with no leading zero, C a subcommand of the parser,
  T `YYYY-MM-DDTHH:MM:SS+00:00` and a real date) or empty; any other byte makes it count.
- [ ] AC-SEC-31 - REFERENCE, the ADR, the SPEC, ACCEPTANCE and the changelog say exactly that, including the limits
  that remain: the bounded free-text leaves of the engine's records and the known fields of an exception entry.

Limits stated so they are not discovered later: a shape cannot tell a bounded free-text leaf of the engine's own
records from the real value (every string leaf and dict key of the engine's own records -- a finding's rule, path,
package, version, commit, fixed_in, severity_reason and fix_reason, a scanner's name and reason, the keys of tree,
lockfiles and own, the next criterion's id and text in measured, cap_applied, a repo or phase name, the reports of a
history entry; at most 2000 characters each, a 64-hex value in a digest field included; the leaves are bounded one by
one, not in aggregate), and
the known fields of an exception entry (`reason`, `accepted_by`...) are not hashed. A ledger an older engine wrote in
another shape reads stale once.

## How we measure success

- Fixtures taken from the scanners' own test snapshots (gitleaks `testdata/expected/report/
  sarif_simple.sarif`, osv-scanner output snapshots), the criteria green, and zero bytes of the
  seeded secret in everything the engine produced.
