# uscha-kit 2.19.0 -- concurrent writers keep every record, and a regenerated report is born of its own run

Two fixes from one field project (Windows), both reproduced deterministically by a design study before
any engine code (ADR-065, ADR-066). No new subcommand and no change to the ledger format; one sidecar
file, one environment variable, and a changed rule for when a report counts as written by a run.

## What changed

- **Every command that writes the ledger holds an OS lock (ADR-065).** The lock is an advisory lock on
  the sidecar `QA-LEDGER.json.lock`: `msvcrt.locking` of one byte at a high offset on Windows,
  `fcntl.flock` elsewhere. The kernel releases it when its holder dies, so a crash never leaves a stale
  lock, and the file is permanent (created on first use, never deleted, so deleting it can never race a
  holder). The holder writes `{pid, command, since}` at offset 0; a waiter prints
  `waiting for QA-LEDGER.json -- held by pid N (log-step) since T`. `main()` takes the lock around the
  whole command for the 29 short writers (`readiness` only with `--record`) and loads fresh under it.
  Readers (`phase`, `readiness`, `dashboard`, `converged`, `top`, the statusline and the PR hook) take no
  lock. The lock is never taken inside a git-read scope and never nested.
- **A long command runs its external process without the lock, then lands what it reloads (ADR-065).**
  `test-run`, `cleanroom`, `model-check --run`, `corpus-run` and `bootstrap-oracle` run in two phases.
  Phase A (no lock): load, validate, run the process (minutes). Phase B (under the lock): reload the
  ledger fresh, re-validate (the repo node must still exist, with the same path and type), allocate the
  `TR-n` and every step number from that fresh copy, tier-touch and snapshot on it, save. So a review or a
  step another command wrote during a test run is kept, ids never repeat, and a test command may call the
  engine on its own ledger (the nested call takes the free lock and returns). When phase B cannot land --
  the lock is not free within the wait, or the fresh ledger refuses the record -- the computed record
  (with no id: none is promised outside the lock) goes to
  `QA-LEDGER.json.recovery-<command>-<UTC stamp>-<pid>.json`, the command names the file and the cause,
  and exits 2. The run is never silently lost.
- **`_save` refuses instead of guessing (ADR-065).** It raises `LedgerLockError`, naming the command, when
  the lock is not held (an engine bug, never a ledger state). It compares the sha256 of the bytes on disk
  with the ones this process last loaded or saved and refuses a mismatch, exit 2, saying the file "changed
  outside the lock protocol since this command loaded it" and keeping the file it found. It writes a unique `mkstemp` tmp
  (`QA-LEDGER.json.<random>.tmp`, never the shared `.tmp`) and retries `os.replace` for about 5 seconds on
  Windows `PermissionError` winerror 5 and 32 (a reader holds the ledger open: `_load` itself, the
  statusline, the PR hook), then refuses naming "a reader holds QA-LEDGER.json open (winerror N)" with no
  tmp left and the ledger untouched. POSIX file modes are kept. `test-run` saves the record, its snapshot and
  the step in ONE save (it saved twice before): a failure after the append lands nothing, so the recovery file
  never claims "did not land" for a record that is in the ledger. The lock file is created `0666` minus the
  umask, so a second user of a group-writable repo can open it. An invalid `USCHA_LEDGER_LOCK_TIMEOUT` makes
  the five long commands refuse (exit 2) at their start, before the external process runs. A mistyped
  `--ledger` leaves no lock file behind: a ledger that does not exist is not locked (`init` creates it).
- **`USCHA_LEDGER_LOCK_TIMEOUT`** (seconds, default 120, read once per lock): how long a command waits for
  the lock. `0` is fail fast. On timeout a short command exits 2 naming the holder and writes nothing.
- **A report is born of a run by its own stat (ADR-066).** A report is born iff it was absent before, or its
  sha256 changed, or its file id (`st_ino`, both nonzero) changed, or its `mtime_ns` changed -- always the
  file's own stat before the run against after it, taken by one process; no clock and no run window is
  ever compared. `_witness_inventory` now returns `(kind, sha256, st_ino, mtime_ns)`; the run record
  (`reports[]`, `unchanged[]`) keeps its shape. The `NO_REPORT` message names the workaround: clean the
  report directory before the run, or declare a test command that does.
- **The footprint stays out of every tree measurement.** The lock, the tmp files and the recovery files are
  listed in the `.gitignore` that `uscha init` generates (`QA-LEDGER*.json.lock`,
  `QA-LEDGER*.json.*.tmp`, `QA-LEDGER*.json.recovery-*`), in this repository's own `.gitignore`, and in
  `_review_exclusions`. An EXISTING `.gitignore` is still never edited (ADR-049), so the engine itself also
  keeps the footprint out of `origin.dirty`, out of the seal's dirty-tree check and out of the fast-path's
  untracked-file count: an upgraded project does not read dirty because a lock appeared.
- **`doctor`** prints one advisory line (level OK, exit code unchanged): engines at 2.18.3 or older take no
  lock, so protection is complete only when every writer is current, naming any outdated install root it
  already detects (ADR-045). When the lock exists and git does not ignore it, it also advises, once, to add
  the three patterns.
- **Truth-pass.** The paper's "the ledger is single-writer by design" is restated in `uscha-paper.tex` and
  `.html` (the `site/docs/paper` copies follow). README, the devloop `SKILL.md` (both trees) and the ES/EN
  `test-run` rows describe the lock and the born rule. ADR-065 and ADR-066 are Accepted; AC-LK-01..12 and
  AC-BR-01..07 are in `ACCEPTANCE.md`; AC-GI-10 is amended.

## Behavior changes on upgrade (read before upgrading)

- **A new file appears beside every ledger the first time a 2.19.0 command writes it:
  `QA-LEDGER.json.lock`** (and `*.tmp` while a save is in flight, `*.recovery-*` only when a long command
  could not land). A project whose `.gitignore` was written before 2.19.0 should add the three patterns
  above; `doctor` says so. Until then the engine ignores the files in its own measurements, but
  `git add -A` would stage the lock.
- **A command may now wait.** A short writer that finds the lock held waits up to `USCHA_LEDGER_LOCK_TIMEOUT`
  (120 s by default) and prints who holds it; it never waited before, and it lost records instead. A strict
  project sets `USCHA_LEDGER_LOCK_TIMEOUT=0` and gets single-writer behavior with a named refusal (exit 2).
  A value that is not a number of seconds >= 0 is a refusal (exit 2), not a silent default. A long command's
  external process never waits.
- **Born rule 1 changes two verdicts.** A deterministic re-run -- a clean build, or an in-place rewriter,
  producing the same bytes -- moves from `NO_REPORT` (exit 2) to `PASSED` (exit 0), because the rewrite
  moves the file id or the `mtime_ns`. One latent false green flips to red: when the latest run exited
  non-zero but rewrote green reports byte-identical, those reports hid behind an older exit-0 run whose
  record had the same bytes and the gate read green; after the fix they are born of the failing run and
  the gate reports its exit code. That is the gate starting to tell the truth, and it can turn a green
  `phase` or `check-terminado` red on the first read after the upgrade.
- **AC-GI-10 is amended.** Its identical-rewrite case now reads PASSED (exit 0). Its protection, a command
  that touches nothing reads `NO_REPORT` and exit 2, with nothing guessed when no command is declared, is
  AC-BR-03 and still holds.
- **`_save` refuses a ledger that changed outside the lock protocol since this command loaded it**, exit 2,
  and keeps the file it found (an engine at 2.18.3 or older, a hand edit made while a command was running).
  Before, the command overwrote it silently.
- **Full protection needs every writer at 2.19.0 or later.** An engine at 2.18.3 or older takes no lock and
  checks nothing: the save check catches most of what such an engine writes before a new writer compares,
  not what lands between that compare and the replace, and not an old engine overwriting a new writer's
  record. Upgrade every machine and every skill install that writes the same ledger (`doctor` lists the
  outdated roots it sees).
- A test command that calls the engine on the same ledger now keeps its records (it lost them before).
  `doctor` gains one line, so its `RESULT` counts move by one.
- Python 3.8 compatible, no new dependency.

## Why the suite missed it

The suite ran every command one at a time, so the interleaving that loses a record never happened: a
`test-run` whose test command blocks while other commands write is a schedule, and a sequential suite
cannot produce it. T187 (AC-LK-01..12) replays it with handshake files (the suite waits on a file the
harness creates, never a sleep), an independent lock holder written from the protocol, and in-process
monkeypatches for the OS failures (`os.replace` raising winerror 32, a foreign write between `_load` and
`_save`). The TLA+ model written before the code (`docs/ledger-writes/models/`) supplied the nine
counterexamples (the two 2.18.3 traces, the lock alone without a reload, an id allocated before the lock,
a lock held across the run, a lock a crash does not release, no save check, no save assert, validation
before the lock) and each is replayed against the real engine by an AC-LK case.

For the born rule, every fixture that rewrote a report did so with the same bytes in the same instant on
a fast machine, so "unchanged" never differed from "not written". T188 (AC-BR-01..07) sets an explicit,
different `mtime_ns` with `os.utime` after every rewrite (so a case means the same on NTFS, ext and APFS),
patches `os.stat` for the one case that needs `st_ino == 0`, and keeps two guards (a no-op command, a
future-dated report) that read `NO_REPORT` on 2.18.3 and must keep doing so. Against 2.18.3 every AC-LK
case was red and so were AC-BR-01, -02, -05, -06 and -07; AC-BR-03 and AC-BR-04 are guards and cannot be red.

## Honest limits

- **Engines at 2.18.3 or older write without the lock** (see above): protection is partial until every
  writer is current, and the doctor line says so.
- **POSIX `flock` and a `SIGKILL` crash were not run locally.** The release was built and measured on
  Windows (Python 3.13 and 3.8.20); the Windows lock, the kill of a holder (`taskkill /F`) and the replace
  retry are measured here, and the six-cell CI grid measures the POSIX half with the same cases.
- **Network filesystems.** Advisory locks may not be honoured on some SMB/NFS mounts (a silent no-op there
  is stated, not solved; the save check still catches most foreign writes). A filesystem that REFUSES locking
  (ENOLCK, EOPNOTSUPP, ENOSYS on some SMB/NFS/FUSE mounts) refuses every writer: exit 2, nothing written, the
  message names the errno and says the filesystem does not support locking. There is no opt-out and no
  degraded mode; move the ledger to a local filesystem.
- **The model proves no violation OF THE MODEL at its bounds.** It does not cover the `os.replace` retry and
  the tmp name, readers, more than one long command at a time, the concrete facts phase B re-validates, or
  the recovery file's content; those are measured by AC-LK-07, -09, -10 and -11 against the engine, and the
  AC-LK replays are the only link between the model and the code. TLC v1.7.4 ran the shipped manifest's
  `ci` tier: 15 configs, 0 red.
- **Phase B reads the working tree after it waits.** The snapshot it takes runs under the lock, so a very
  large tree holds the lock for as long as the snapshot takes (git reads under the lock are not a
  user-declared process). The recovery file is evidence for a human: no subcommand re-ingests it, the
  remedy is to run the command again.
- **The holder line is advisory text.** A dead holder's `{pid, command, since}` stays in the lock file until
  the next holder overwrites it; the lock, not the text, is the truth.
- **Born rule: two limits fail closed, one fails OPEN.** Coarse mtime plus a reused file id (FAT 2 s, HFS+ 1 s,
  some SMB/NFS mounts), and a writer that rewrites in place and restores the old mtime, read `unchanged` and
  the run reads `NO_REPORT` (the message names the workaround). The creation time is never read: it is
  tunneled on Windows. **It fails open the other way:** the engine attests that the DECLARED command rewrote
  the report during the run (its bytes, file id or `mtime_ns` moved), not that the command ran the tests. A
  declared command that touches or copies stale reports (a cache restore, `touch reports/*.xml`, a checkout
  of old reports) reads born, and `test-run` records `PASSED`. Before 2.19.0 only changed bytes counted, so
  that command read `unchanged`. What stays trusted is the declared command, a config line a reviewer reads
  (ADR-055); a `touch` after the run still cannot forge provenance, because the bytes then on disk still
  match the run's record.
- **A lock that is the only untracked file inside an untracked directory still marks `origin.dirty`**
  until the directory or the lock is ignored: `git status` shows the directory, not the file, and the
  engine does not walk untracked directories for this one question (it would cost every call).
- **The paper's PDF (`docs/paper/uscha-paper.pdf`) was not rebuilt** (no LaTeX on the release machine): its
  sentence still reads "single-writer by design" until the maintainer rebuilds it from the `.tex`.

## Evidence

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
