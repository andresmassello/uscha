<!-- Loaded on demand from SKILL.md (progressive disclosure, kit 2.21.0).
     The section below is moved verbatim from SKILL.md; read it in full. -->

## Phase 5b — Rebuild test (optional; risk profile C+/E or periodic CI)

Completeness of the SPEC, not correctness of the build: is the spec package enough to
regenerate the system from scratch? Worth running for critical/legacy work or on a
schedule, not every feature.

```bash
# 1) capture the signature of the system as it stands now
python3 $QL rebuild --mode baseline --config uscha.config.json
# 2) in a CLEAN tree / fresh session, regenerate PRODUCTION code from SPEC/ADR/
#    ACCEPTANCE only, PRESERVING the test suite, then run the tests.
# 3) score the regenerated tree against the baseline
python3 $QL rebuild --mode compare --baseline REBUILD-BASELINE.json   # exit 0 = COVERS
```

The dominant signal is the preserved suite: tests that passed originally but fail on
regenerated code are behavior the SPEC left implicit. Verdicts: COVERS (≥90), PARTIAL
(≥70), DIVERGE (<70). Feed the listed gaps back into the SPEC, then re-run — divergence
is a spec gap, not a code bug.
