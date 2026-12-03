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
- **Measured by T222.** It runs t218_1, t220_1, t211_1, t112_1, t139_1, t77b_1, t99_1 and t79_1 alone, each with TEMP / TMP /
  TMPDIR at an empty directory the check owns and the suite's markers unset, and asserts the directory is empty; a control run
  of a bare `mkdtemp` proves the redirect reaches it. Written RED first: the three heavy blocks left 38, 35 and 22 entries.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
