<!-- Loaded on demand from SKILL.md (progressive disclosure, ADR-081).
     The section below is moved verbatim from SKILL.md; read it in full. -->

## Security gate (kit 2.22.0, ADR-068) -- only when the project declares `security.scanners`

- **The security gate (kit 2.22.0, ADR-068).** A project that declares `security.scanners` in
  `uscha.config.json` (gitleaks for secrets, osv-scanner for dependencies) has the engine RUN them:
  `python3 $QL security-scan` (exit 0 clear or advisory, 1 blocking, 2 UNMEASURED). It records the
  witnessed result with the tree stamp; `readiness` prints one `--- security` line and never scans.
  **A secret found on the branch blocks `pr-gate` in every mode** (INV-SECRET-02), and so does a scan
  that is stale or absent, in every mode (`security scan stale/absent: run security-scan`): rescan after
  any change, and scan last (a ledger write by another command, or a secret added to the ledger or the exceptions
  file, makes the scan stale). Fix the file and rescan, or ask the human for an exception — never write one yourself:
  `SECURITY-EXCEPTIONS.json` needs a fingerprint, a reason, who accepted it, an expiry date and
  `accepted_on` (mandatory; an entry without it does not count); no entry counts for more than 90 days from `accepted_on`, a missing
  `origin` is treated as an agent's, and `origin: human` / `confirmed` are a marker, not proof — the
  engine cannot tell who wrote an entry. What stops you is not the file: every exception silencing a
  finding and every change on the branch to the security configuration (the `security` block, the
  exceptions file, `.gitleaksignore`, `.gitleaks.toml`, `.osv-scanner.toml` / `osv-scanner.toml`) is listed in `pr-gate`
  and in the guard's message ("Security configuration changed on this branch - review before
  merging"): put that list in the PR description, the human reviewer is the check. A draft PR is not
  gated. In `security.mode: gate` a critical or high CVE with a fix, and a scanner that did not
  measure on a fresh scan (missing, timing out), block `pr-gate` and `check-terminado` too. A command
  that runs gitleaks needs `--ignore-gitleaks-allow`, and a gitleaks exit 1 with no finding is a scan
  error, not a clean scan. The engine never keeps a secret it finds (INV-SECRET-01): do not paste one
  into a ledger step, a note or an exception.
