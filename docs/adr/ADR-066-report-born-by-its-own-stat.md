---
governs:
  - uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py
  - uscha-kit/skills/uscha-devloop/_qa_ledger_impl.py
model: not-needed -- the born rule is a pure per-file function of two stat-plus-hash observations taken by one process; no interleaving or protocol state
---
# ADR-066: A report is born of the run when its own bytes, file id or mtime changed between before and after -- never by comparing against a clock

## Status: Accepted (to ship as 2.19.0) — decided by the owner on 2026-11-26 from a design study.

Decided by the owner on 2026-11-26 from the same design study as ADR-065. The owner chose rule 1
after a measurement showed rule 2 leaves Linux unfixed: on an ext filesystem a freed inode was
reused 500/500. This ADR ships in one release with ADR-065. It amends ADR-055's decision 2, and
with it AC-GI-10.

## Context

ADR-055 decision 2: a report is born of a `test-run` iff it was absent before or its bytes
changed. Unchanged bytes are not born, fail-closed. The rule was written against forgery: a
hand-written XML must never pass as the run's. It turned against an honest build in the field.

**The field case.** A clean build deletes its JUnit XMLs and regenerates them. Deterministic
suites write the same bytes every time. The design study reproduced both shapes (`repro.py`,
cases B1 and B2):

- **B1.**
  - `TR-1` exits 1: both reports are born.
  - The suite is fixed, and `TR-2` exits 0. Its green report `TEST-green.xml` comes out
    byte-identical, so it reads `unchanged`.
  - `_Witness.run_for` attributes that file to the newest run whose record has those bytes, which
    is `TR-1`. `TR-1`'s exit code 1 sticks. Re-measured on the study's fixture for this ADR,
    `check-terminado` prints: `UNSEALED ... evidence reports/junit/TEST-green.xml: the test command
    exited 1 while its reports read green -- the reports do not explain the failure (run TR-1)`.
  - The remedy the engine prints (run `test-run` again) does not cure it.
- **B2.** Reports already present with the same bytes before the first recorded run (a manual
  build). `test-run` records `NO_REPORT` and exits 2, with both files `unchanged`, and every later
  run does the same.

**What a recreated file looks like.** The study measured what changes when a report is recreated
with the same bytes (`statsig.py`). For this ADR it was repeated 500 times on NTFS (Python 3.8.20
and 3.13.12) and on the ext filesystem of WSL 2 (`stat -f` reports the ext2/ext3 family):

| change | NTFS (Windows) | ext family (WSL 2) |
|---|---|---|
| delete + recreate, same bytes: file id (`st_ino`) | changed 500/500 | **unchanged 500/500** (the freed inode is reused) |
| in-place rewrite (`open(..., "w")`), same bytes: file id | unchanged 500/500 | same inode by construction |
| any write: `mtime_ns` | moves with the write, subject to the filesystem's tick | same |
| creation time on Windows | tunneled: a recreated file inherits the old one | n/a |

Options considered:

- **Rule 1 (chosen): bytes OR file id OR `mtime_ns` changed.** Each value is the file's own,
  observed before the run and again after it.
- **Rule 2: bytes OR file id changed.** Rejected. It fixes NTFS but leaves Linux unfixed: on ext
  a delete-and-recreate keeps the inode (500/500 above), so B1 and B2 stay broken there.
- **Rule 3: attribute an unchanged file to the NEWEST run.** Rejected. It launders old bytes: a
  report the run never wrote would be credited to whichever run came last, which is exactly the
  forgery ADR-055 closed.
- **"mtime newer than the run's start".** Rejected, as gate-integrity rejected it: it compares a
  file against a clock, and any later `touch` forges it.
- **Keep ADR-055 as is.** Rejected: an honest clean build reads red or UNMEASURED forever, and the
  printed cure does not cure.

## Decision

1. **The born rule.** A report in the inventory after the run is born of it iff ANY of these
   holds:
   - it was absent before;
   - its sha256 changed;
   - its file id changed: `st_ino` before and after both nonzero and different;
   - its `mtime_ns` changed.

   Every comparison is the SAME file's own stat, before the run against after it, taken by one
   process in one call. No comparison is ever made against a clock or against the run's
   start/end time. The creation time is never read.
2. **The inventory carries the stat.** `_witness_inventory` records
   `(kind, sha256, st_ino, mtime_ns)` per report. The run record (`reports[]`, `unchanged[]`)
   keeps its shape; nothing in the ledger changes format.
3. **Gate-integrity's objection to mtime, answered.** Gate-integrity refused mtime
   (`docs/gate-integrity/SPEC.md` ~124) as "forgeable by any later `touch`". That objection is
   about comparing an mtime with the run window. Rule 1 does not do that:
   - **A `touch` before the run** is part of the "before" picture. It changes nothing the rule
     compares.
   - **A `touch` after the run** happens after the "after" picture. Its next gate read finds bytes
     on disk that still match the run's record, and the run is still the one that wrote them.
     `touch` cannot forge provenance after the fact.
   - **A write during the run window** by another process was already possible by changing a byte.
     ADR-055 §6 lists that as trusted ("a concurrent writer during the run window"). Rule 1 widens
     nothing there.
   - **"mtime newer than the run start"** stays rejected (a clock comparison).
4. **AC-GI-10 is amended.**
   - Its "rewrites byte-identical XML" case is an in-place rewrite. The rewrite moves `mtime_ns`,
     so the second run now reads born: `PASSED`, exit 0.
   - The protection AC-GI-10 exists for still holds: a command that writes nothing (touches
     nothing) still records `NO_REPORT` and exits 2, and nothing is guessed when no command is
     declared. That case gets its own criterion (AC-BR-03).
5. **Known limits, stated.** The next three fall back to `unchanged`; the last one fails OPEN:
   - **Coarse mtime plus a reused file id.** FAT (2 s), HFS+ (1 s) and some SMB/NFS mounts. A
     same-bytes rewrite inside one tick on a filesystem that reuses the id reads `unchanged`, and
     the run reads `NO_REPORT`.
   - **Restored mtime.** A writer that rewrites in place with the same bytes and then restores the
     old mtime reads `unchanged`.
   - **Creation time.** It is not read: it is tunneled on Windows.
   - **The message.** The `NO_REPORT` message names the workaround: clean the report directory
     before the run, or declare a test command that does.
6. **Behavior change on upgrade, stated in the CHANGELOG.**
   - **A deterministic re-run** (same bytes, rewritten) moves from `NO_REPORT` exit 2 to `PASSED`
     exit 0.
   - **One latent false green flips to red.** If the latest run exited non-zero but rewrote green
     reports byte-identical, those reports hide today behind an older exit-0 run whose record has
     the same bytes, and the gate reads green. After the fix they are born of the failing run, and
     the gate reports its exit code. That is the gate starting to tell the truth.

## Reasons

- **Rule 1 fixes the field case on every filesystem the kit's CI measures.** The id covers NTFS
  recreates. `mtime_ns` covers ext's reused inodes and in-place rewriters.
- **It reads no clock.** Each disjunct is a change the filesystem witnessed between two
  observations of one file, so gate-integrity's reason for refusing mtime-vs-window still stands.
- **Rule 1 only adds born files where the file's bytes, id or mtime moved during the run** -- written,
  or merely touched or copied, by the declared command. An untouched file, a hand edit made before the
  run, or an old report copied back before the run all read `unchanged`, as today.
- **It fails closed where the filesystem cannot tell.** A coarse tick or a restored mtime reads
  `unchanged`, never born.

## Consequences

+ A clean build or an in-place rewriter of deterministic reports is witnessed on NTFS, ext and
  APFS: no false "exited 1", no `NO_REPORT` loop.
+ The latent false green of decision 6 becomes a red that names the failing run.
- **Rule 1 fails OPEN for a declared command that touches or copies stale reports** (a cache restore,
  `touch reports/*.xml`, a checkout of old reports): the engine attests that the declared command rewrote the
  report during the run, not that it ran the tests, so the report reads born and `test-run` records PASSED.
  Under ADR-055 that command read `unchanged`. The declared command stays the trusted element (a config line a
  reviewer reads); the owner accepted this with rule 1.
+ The forgery cases of ADR-055 still fail closed: a hand-written report, an old report restored,
  a `touch`.
- AC-GI-10's identical-rewrite case changes meaning (decision 4). Its protection moves to AC-BR-03.
- Projects whose re-runs read `NO_REPORT` today start reading `PASSED`. That is visible in the
  CHANGELOG, not silent.
- Two more fields per report in the in-memory inventory; no ledger format change.

## Implementation Plan

- **Affected paths:**
  - both `_qa_ledger_impl.py` copies: `_witness_inventory`, `cmd_test_run`'s born loop, the
    `NO_REPORT` message;
  - `ACCEPTANCE.md`: the AC-BR family, promoted with the RED cases, and AC-GI-10's text amended in
    the same change;
  - the smoke suite: a new unit, plus AC-GI-10's expectation;
  - `docs/gate-integrity/SPEC.md` and `FIXTURES.md` (the limit restated);
  - `uscha-kit/README.md` and the ES/EN doc HTML wherever they state the born rule;
  - the CHANGELOG (decision 6).
- **Order:** RED cases AC-BR-01..06 against 2.18.3, then the engine, then the docs, then the
  CHANGELOG.
- **Tests:** every RED case is deterministic. No case depends on the filesystem's mtime tick or
  on a kept hard link:
  - a fixture that rewrites a report sets an explicit, different `mtime_ns` with `os.utime` after
    writing, so the case means the same on NTFS, ext and APFS;
  - a case that needs `st_ino == 0` monkeypatches `os.stat` in-process.

## Verification (AC-BR-nn, promoted to ACCEPTANCE.md and measured by smoke T188)

- [ ] AC-BR-01 -- the B1 replay.
  - Run 1 exits 1 with a red and a green report.
  - Run 2 deletes both and recreates them: the red one now green (new bytes), the green one
    byte-identical with an explicit different `mtime_ns`. It exits 0.
  - Then the green report is born of `TR-2`, the last snapshot stamps it `run: TR-2`, and
    `check-terminado` prints no "the test command exited 1 while its reports read green" line.
    2.18.3 prints it, naming `TR-1`.
- [ ] AC-BR-02 -- the B2 replay. Reports are already present with identical bytes before the first
  recorded run. A command that deletes and recreates them (explicit different `mtime_ns`) gives
  `PASSED`, exit 0, with every report born.
- [ ] AC-BR-03 -- a no-op command (writes nothing, touches nothing) still records `NO_REPORT` and
  exits 2, with every report `unchanged`. This is the protection AC-GI-10 existed for, now its own
  criterion.
- [ ] AC-BR-04 -- no clock. A report future-dated with `os.utime` BEFORE the run and untouched
  during it stays `unchanged` (`NO_REPORT`).
- [ ] AC-BR-05 -- an in-place rewrite with identical bytes and an explicit different `mtime_ns`
  is born (`PASSED`, exit 0); AC-GI-10's identical-rewrite run reads the same.
- [ ] AC-BR-06 -- the fail-closed limits. Each reads `unchanged`, `NO_REPORT`, and the message
  names the workaround (clean the report directory):
  - an in-place rewrite with identical bytes that restores the old `mtime_ns`;
  - a delete-and-recreate whose `st_ino` reads 0 (monkeypatched) and whose `mtime_ns` is restored.
- [ ] The upgrade change (decision 6): a run that exits 1 and rewrites a green report
  byte-identical makes the gate report the exit code, where 2.18.3 reads it green through an
  older exit-0 run.

## Out of scope

- Any comparison of a file against a clock or the run window.
- Attributing unchanged files to any run.
- The coverage reports' own staleness rules. They follow the same inventory and the same born
  rule; nothing else changes.

## Decisions the owner did not state (flagged for confirmation)

- **Criterion numbering.** AC-BR-06 (the fail-closed limits) and the upgrade criterion (unnumbered
  above, now AC-BR-07) were added.
- **A `touch` after the run.** I argue in decision 3 that it cannot forge, because the bytes still
  match the run's record. That inference is mine.
