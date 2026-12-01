# uscha-kit 2.23.1 -- the method guard ships: a test that read the changelog before the ritual filled it is fixed

A test-only patch. 2.23.0 was tagged but never published: every CI cell went red on one check, so `publish.yml`
refused it, as it should. No engine, hook or installer change, no schema change, no printed line changes; 2.23.1
carries exactly what 2.23.0 announced (see `CHANGELOG-2.23.0.md`).

## What changed

- **AC-MG-12 accepts the suite line in either form.** The check required `CHANGELOG-2.23.0.md` to keep the
  `Suite: __SUITE__ ...` placeholder. The release ritual replaces that placeholder with the measured counts in the
  evidence commit (X+1), which is the commit the tag points at; the local run measures X, where the placeholder is
  still there, so it passed locally and failed on all six CI cells of the tag. The check now accepts the
  placeholder or the counts the ritual wrote, and still fails when the line is missing.

Suite: __SUITE__ checks · 0 fail; acceptance __ACC__.
