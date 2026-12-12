---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/REFERENCE.md
model: not-needed -- the fetch has one invariant, that the destination never holds an unverified file; the temp file, verify, atomic rename pattern guarantees it, not a rule an agent could walk around, and the criteria replay it against the real engine (a sha mismatch, a network failure and an oversize download each leave zero files); there is no gate that opens and closes (confirmed: 2026-12-09)
---
# ADR-075: TLC reachable on a client install -- `model-check --fetch-tlc` downloads the pinned jar into a default location the engine finds, and `doctor` says how

## Status: Accepted and implemented in 2.29.0 -- decided by the owner on 2026-12-09 (an `adr-refine` interview, six questions).

The criteria `AC-TF-01..12` are in `ACCEPTANCE.md` (ticked), measured by T231.
They claim nothing the suite does not run (repo rule 2). The pin itself (TLC v1.7.4 and its sha256) is ADR-061's and is unchanged; ADR-061 is amended by this ADR.

## Context

`model-check --run` needs `java` and a sha256-pinned `tla2tools.jar` (v1.7.4). Today the person must download the jar by hand and pass `--jar` (or set
`model_check.jar`). On 2026-12-08 the owner found that model checking was not discoverable on a client install: on the owner's own machine Java was
present and nobody knew. The gap is discoverability, not capability. TLC stays opt-in and Java is never imposed.

The engine has no network code today (it imports only `urllib.parse`). This ADR adds the first network call, which is why it carries explicit limits.

Options considered for how the jar gets there:

- **A) The engine fetches the pinned jar, on request, with written limits.**
- **B) `doctor` prints manual download and verify commands; the engine keeps no network code.** Rejected: it puts the error-prone steps (download, hash,
  move) back on the person, which is the friction the owner wanted removed.

## Decisions

1. **Network in the engine, with limits (option A).** The fetch lives in the engine and:
   - downloads ONLY the pinned URL (`_MK_TLC_URL`), over https only;
   - verifies the sha256 BEFORE placing the file: it downloads to a temp file in the destination directory, verifies, then renames atomically;
   - is run only by a human: never by the suite, CI or another verb, and `model-check --run` never fetches implicitly;
   - in tests, has its network opener replaced: `_mk_fetch_tlc` takes the opener as an argument, so T231 injects one that serves local bytes,
     times out, fails or redirects, and the real opener (`_mk_open_pinned`, which takes no argument and opens only the pinned URL) is replaced by a
     guard that counts calls and must count zero. No env var or config key changes the URL, so the suite never reaches the network.
   Rejected: B above.
2. **Location and lookup.** The default location is `~/.uscha/tlc/1.7.4/tla2tools.jar`, a folder per version, so a future pin bump never collides with
   or "mismatches" the old jar. `model-check --run` looks up `--jar`, then `model_check.jar`, then the default location: the explicit always wins, and
   the sha is verified whichever source it came from. No other folder is searched: a jar in `~/.tlc/` is not found; you fetch it, move it, or pass
   `--jar`. Rejected: an environment variable `USCHA_TLC_JAR`, a fourth place for the truth that solves nothing `--jar` and the config do not.
3. **Surface: a flag on the existing verb**, `qa_ledger.py model-check --fetch-tlc`. All TLC behavior stays together and the published subcommand
   count (78) is unchanged. Rejected: a new subcommand `tlc-fetch` (the count becomes 79 and the family is split). `doctor` names the exact command
   when the jar is missing, and that is the discoverability that matters.
4. **Dirty cases.**
   - Jar present with a matching sha: no download, exit 0, "already present".
   - Jar present with a mismatching sha: refuse, exit 1, do NOT overwrite it; name the file for a human to decide.
   - Downloaded sha mismatch: exit 1, the temp file deleted, zero files left.
   - Network failure or timeout (60 s): exit 1 with the reason, nothing left.
   - Redirect (GitHub redirects to its CDN): followed only when the target is also https.
   - Certificate error (for example a corporate TLS-intercepting proxy): exit 1 with the message; there is NEVER an option to skip verification.
   - A download over 64 MB is cut: exit 1, zero files.
   - Destination not writable: exit 1 naming the path.
   - Two concurrent fetches: both end in an atomic rename, with no half-written file.
5. **`doctor` shows one row, always: "model checking (optional)".** It reports whether java is present and its version, and where the jar is, with a
   state `ok` / `sha mismatch` / `missing`. When something is missing it names the exact fix: `model-check --fetch-tlc` for the jar, "install a JDK
   11+" for java. It is advisory only: `doctor`'s exit code is unchanged. It is shown even when the project uses no models, because the root problem
   was that nobody knew this existed.
6. **Stack and lifecycle: no new component.** The TLC v1.7.4 pin and its sha are ADR-061's and unchanged; the JDK 11+ requirement is already in the
   engine. The download uses stdlib `urllib.request`, so there is no new dependency and Python 3.8 compatibility holds.
7. **Model: `not-needed`** (repo rule 12), confirmed by the owner on 2026-12-09; the reason is in the frontmatter.

## Reasons

- The invariant "the destination never holds an unverified file" is held by construction (temp file, verify, atomic rename), not by a procedure
  someone must follow.
- A single network entry point, fed by one pinned https URL and never reached by the suite, keeps the first network code in the engine auditable by a
  source scan.
- A per-version folder makes a future pin bump a new folder, never a conflict with the old jar.
- Naming the exact fix in `doctor`, on every install, answers the actual problem: people did not know model checking existed.

## Consequences

+ A client install gets TLC with one command, and `model-check --run` then finds the jar without `--jar`.
+ `doctor` makes model checking visible without making it mandatory; its exit code does not move.
+ No new subcommand, no new dependency, no new pin.
- The engine now contains network code: one place, one URL, human-run only; AC-TF-01 and AC-TF-11 guard that.
- A corporate proxy that intercepts TLS makes the fetch fail by design; the person passes `--jar` with a jar obtained another way.
- One more place the jar can come from (the default path), to document in `REFERENCE.md` (AC-TF-12).

## Out of scope

- Installing Java (ADR-052 holds: the installer only reports).
- The installer fetching TLC.
- `model-check --run` fetching by itself (never an implicit download).
- Bumping the TLC pin (ADR-061).
- Other TLA+ tools (Apalache, TLAPS).
- Searching other folders such as `~/.tlc`.
- Any option to skip TLS verification.

## Dependencies

ADR-061 (the pin and `model-check`, amended by this ADR) and ADR-052 (the installer, unchanged). Nothing external.

## Implementation Plan

- Affected paths: `uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py` (`model-check --fetch-tlc`, the default-location lookup in `--run`, the
  `doctor` row), `uscha-kit/REFERENCE.md`, `docs/adr/INDEX.md`, `ACCEPTANCE.md`, a new suite block T231, the changelog.
- Patterns: the existing `_MK_TLC_*` constants and the `model_check.jar_sha256` override; the sha check `--run` already performs; the ADR-052
  reporting style for `doctor`.
- Tests: RED first, one case per criterion. T231 injects the opener (local bytes, a timeout, a failure, a redirect) and guards the real one, so no
  case reaches the network; a source scan measures the single network entry point.

## Verification

- [ ] AC-TF-01 - the engine has a single place that opens a network connection, fed only by the pinned URL (a source scan).
- [ ] AC-TF-02 - a source whose sha matches the pin ends at the default path, exit 0.
- [ ] AC-TF-03 - a sha mismatch gives exit 1 and leaves zero files, neither at the destination nor as a temp file.
- [ ] AC-TF-04 - a jar already present with a matching sha: no download, exit 0, "already present".
- [ ] AC-TF-05 - a jar present with a mismatching sha: exit 1, the file byte-identical afterwards.
- [ ] AC-TF-06 - a network failure or timeout gives exit 1 and zero files.
- [ ] AC-TF-07 - a download over 64 MB is cut: exit 1, zero files.
- [ ] AC-TF-08 - a redirect to a non-https target is refused.
- [ ] AC-TF-09 - `--run` finds the jar at the default path without `--jar`, and the order `--jar` > config > default path holds.
- [ ] AC-TF-10 - `doctor` shows the row with the states `ok` / `sha mismatch` / `missing`, the java version and the exact command, and its exit code is unchanged.
- [ ] AC-TF-11 - no test in the suite reaches the network: every fetch case uses the local source.
- [ ] AC-TF-12 - `REFERENCE.md` documents `--fetch-tlc` and the default path (truth-pass).
