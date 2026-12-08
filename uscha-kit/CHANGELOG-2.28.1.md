# uscha-kit 2.28.1 -- two CI reds of the v2.28.0 tag

**v2.28.0 was tagged but never published.** Its tag run (GitHub run 48164017336) went red on both py3.8 cells and on the `models`
job, and `publish.yml` refused, so 2.28.1 ships 2.28.0's content (see CHANGELOG-2.28.0.md) plus these two fixes. 2.27.0 is the last
published kit.

## AC-SR-22 on Python 3.8 (T229)

The case counts the tree walks of one report inventory by patching `os.walk`, and requires each to pass `followlinks=False`. Before
Python 3.12, `os.walk` recurses through its own module-level name, `walk(new_path, topdown, onerror, followlinks)`, so the patch also saw
one nested call per subdirectory, with `followlinks` positional: "6 tree walks per inventory" and `followlinks=[False, None, ...]` on both
py3.8 cells, while the engine makes one walk with `followlinks=False`. The 3.13 cells and the local runs (3.13) were green. The case now
reads `followlinks` from the keyword or the fourth positional argument, and counts as one walk a nested call (positional signature, a
directory strictly inside a root already being walked); a second walk of the same root, or one called the engine's way, still counts.
Reproduced red under a local Python 3.8 before the fix and green after.

## The quality-floor model's ci bound (ADR-073 amendment D, repo rule 12)

`ci-shipped.cfg` (`MaxCode = 2`) took 60.9 s on the CI runner with the static variables of amendment D, over the 60 s ci budget (a local
run had measured 61.8 s before the tag, and was missed). `MaxCode` is the module's only bound. The `MaxCode = 2` config is now
`deep-shipped.cfg`, in the deep tier, run by hand and recorded in the manifest; `ci-shipped.cfg` is `MaxCode = 1`: every invariant,
the static condition included, over the tree as first reviewed. It is not vacuous: the three reachability controls, rerun by hand at
`MaxCode = 1`, still break (completion is reachable by three passes, by the exception and by the static exception); in the manifest they
stay at `MaxCode = 2`. `deep-shipped` measured no error over 4,437,552 distinct states (TLC 1.7.4). The code commit after a review stays explored by the two deep configs
(`MaxCode` 2 and 3) and replayed against the engine by the teeth (all ci) and T212 / T229.

## Known limits

- The ci tier no longer explores a code commit after a review in the quality-floor model; that case is checked by hand in the deep
  tier and by the RED replays in the suite.
- `deep-shipped-wide.cfg` (`MaxCode = 3`, unchanged since 2.28.0) explores the static variables but does not list `INVARIANT
  StaticHolds`, so `StaticHolds` is checked up to `MaxCode = 2` (ci-shipped and deep-shipped); adding it means a re-measure of the wide
  config (JD2-01, next release). README's size sentence keeps the 2026-12-01 figures, labelled by the dated note after it (JD2-02).
- The local suite runs Python 3.13 only; a Python < 3.12 difference in the standard library is measured by the py3.8 CI cells, after
  the tag.

Suite: 523 checks · 0 fail; acceptance 905/906.
