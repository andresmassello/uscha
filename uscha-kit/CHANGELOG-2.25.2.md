# uscha-kit 2.25.2 -- a smoke block run alone cleans up its temp directories

2.25.0 gave the suite ONE temp root, but only when the block ran INSIDE `smoke-engine.sh`. An agent or a person who runs a
block alone (`python - <args> < uscha-kit/tests/blocks/t218_1.py`) still wrote into the system temp and left its `uscha-*`
directories behind: about 900 in one afternoon from t218_1, t220_1 and t211_1. Test-only change; the engine and the shipped kit
are untouched.

## A block run alone makes its own root (AC-TM-04)

- **One shared prelude**, `_suite_tmp.ensure_block_root()`. When neither `USCHA_SUITE_TMP` (the suite's root) nor
  `USCHA_BLOCK_TMP` (its own marker) is set, it makes one `uscha-block-*` directory in the system temp, points `TMPDIR` /
  `TEMP` / `TMP` and `tempfile.tempdir` at it, and removes it at interpreter exit with `rmtree_robust` (a plain SIGTERM is turned
  into a normal exit so it runs too). Child processes inherit the redirect; the marker stops a child that imports the module
  from making a second root. Inside the suite it does nothing.
- **Where it is called.** `_harness.py` calls it at import, which covers every block that imports `_harness` (all of them
  import it before their first temp directory; checked by a scan). The five blocks that do not import it (t112_1, t139_1,
  t77b_1, t79_1, t99_1) carry a four-line prelude that finds `tests/_suite_tmp.py` from `argv[1]`. t85_1, t85_2 and pre_1 use
  `with tempfile.TemporaryDirectory(...)`, which already removes the directory, and are unchanged.
- **Not a sub-directory of `uscha-suite/`.** That base would itself be a top-level leftover, so the block root sits directly in
  the temp. The cost: a block killed with SIGKILL leaves its `uscha-block-*` root, and no sweep reaches it.
- **Measured by T222, in seconds.** (1) A static scan over every `tests/blocks/*.py`: a block that creates temp dirs imports `_harness`
  or carries the prelude before its first such call; mutated copies (prelude removed, moved below a `mkdtemp`, `_harness` import removed)
  must be flagged. (2) Three tiny probes run alone with TEMP / TMP / TMPDIR at an empty directory and the suite's markers unset: one
  importing `_harness` (tempfile, a child interpreter, `mktemp -d`), one through the prelude, one SIGTERMed mid-run (POSIX only; Windows has no
  deliverable SIGTERM). A control proves a bare `mkdtemp` lands in the redirected dir. Written RED first: with the helper reverted the
  probes left their directories and the prelude probe failed. A first version re-ran eight real blocks (about 2.3 minutes, and it rewrote their
  sidecars); the synthetic version takes about 7 seconds.

## Known limits (reviews of 2.25.2, none gated; deferred)

- `ensure_block_root()` runs on any import of `_harness`, so `tools/model-check.py` and `tests/_witness.py` also get their own temp
  root and SIGTERM handler when run outside the suite (CR8-01).
- A hard kill (SIGKILL, `os._exit`, Windows `TerminateProcess`) leaves the `uscha-block-*` root, and no sweep removes it (CR8-02, JD8-03).
- The SIGTERM leg is measured on the Linux cells only; on Windows T222 runs two probes (IM8-02, JD8-01, JD8-07).
- The static scan matches the known creator calls only (`tempfile.*`, `mkdtemp`, `mktemp`), by text order (CR8-04, JD8-02).

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
