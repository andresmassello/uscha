import json, os, re, subprocess, sys
root, kit, out = os.environ["ROOT"], os.environ["KIT"], os.environ["ACC_OUT"]
results = []  # (id, name, failure_message_or_None)


SKIP = object()   # criterion could not be measured (no source configured)

# Why a given criterion is UNMEASURED. The generic reason ("no source configured") is right for a
# family whose sidecar is absent; it is wrong for AC-DF-01, whose only absence is a tree git
# cannot answer ancestry over. A skip that misnames its cause sends the reader to the wrong fix.
_RT_FAULT = ("no round-trip measurement: either the T136 sidecar is absent (the block did not run, or an "
             "extracted kit), or an oracle child could not start / died with STATUS_DLL_INIT_FAILED after "
             "one retry -- infrastructure, not a measurement")
SKIP_REASON = {"AC-DF-01": "shallow clone or no git: ancestry unmeasurable",
               "AC-RT-02": _RT_FAULT, "AC-RT-03": _RT_FAULT, "AC-RT-04": _RT_FAULT}


def check(ac, name, fn):
    try:
        msg = fn()
    except Exception as exc:                      # a broken check is a RED criterion,
        msg = f"check raised {type(exc).__name__}: {exc}"   # never a silent pass
    results.append((ac, name, msg))


def codex_manifest():
    # AC-01 (rewritten 2.21.0, was: uscha-kit/skills byte-identical to .claude/skills): the Codex manifest
    # points at the one canonical tree, that tree holds every skill's SKILL.md, and no mirror exists.
    m = json.load(open(os.path.join(kit, ".codex-plugin", "plugin.json"), encoding="utf-8"))
    val = m.get("skills")
    if val != "./.claude/skills/":
        return "Codex manifest skills=%r, expected ./.claude/skills/" % (val,)
    base = os.path.join(kit, ".claude", "skills")
    names = [d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)) and d.startswith("uscha-")]
    miss = [d for d in sorted(names) if not os.path.isfile(os.path.join(base, d, "SKILL.md"))]
    if not names or miss:
        return "skills without SKILL.md: " + ", ".join(miss or ["(none found)"])
    if os.path.exists(os.path.join(kit, "skills")):
        return "uscha-kit/skills exists: the mirror is back"
    return None


def versions():
    v = [open(os.path.join(kit, "VERSION"), encoding="utf-8").read().split()[-1]]
    for rel in (("uscha.config.json",), (".claude-plugin", "plugin.json"),
                (".codex-plugin", "plugin.json")):
        v.append(json.load(open(os.path.join(kit, *rel), encoding="utf-8"))["version"])
    v.append(json.load(open(os.path.join(root, "package.json"), encoding="utf-8"))["version"])
    mk = json.load(open(os.path.join(root, ".claude-plugin", "marketplace.json"), encoding="utf-8"))
    v.append(mk["plugins"][0]["version"])
    if len(set(v)) != 1:
        return "version surfaces disagree: " + ", ".join(sorted(set(v)))
    if not os.path.isfile(os.path.join(kit, f"CHANGELOG-{v[0]}.md")):
        return f"missing CHANGELOG-{v[0]}.md"
    return None


def anonymous():
    # AC-03 used to be UNMEASURED in CI: the name list lived only in an untracked
    # .uscha-private-names, so every public run emitted <skipped/>. That hid a real miss --
    # names sat in four TRACKED files for weeks, in audits/ and formats/, which this check
    # did not even walk (it only looked at uscha-kit/ and README.md). Two holes, both fixed:
    #   1. a COMMITTED hash list (.uscha-private-names.sha256) makes the criterion runnable
    #      anywhere without publishing the names -> no more <skipped/> in CI;
    #   2. the walk now covers the WHOLE repo, not the kit alone.
    # The untracked plaintext list is still read when present: it is the stricter superset
    # (it may carry prefixes/regexes, which a hash cannot express).
    import hashlib
    hashed_file = os.path.join(root, ".uscha-private-names.sha256")
    plain_file = os.path.join(root, ".uscha-private-names")
    hashes = set()
    try:
        with open(hashed_file, encoding="utf-8") as fh:
            for ln in fh:
                s = ln.strip()
                if s and not s.startswith("#"):
                    hashes.add(s.lower())
    except OSError:
        pass
    names = []
    try:
        with open(plain_file, encoding="utf-8") as fh:
            names = [ln.strip() for ln in fh
                     if ln.strip() and not ln.lstrip().startswith("#")]
    except OSError:
        pass
    if not hashes and not names:
        return SKIP  # sentinel: emitted as <skipped/>, closes nothing -- absence is not success
    pat = re.compile("|".join(names), re.I) if names else None
    token_re = re.compile(r"[A-Za-z][A-Za-z0-9_]{2,}")

    def token_hit(text):
        if not hashes:
            return False
        for tok in token_re.findall(text):
            low = tok.lower()
            if hashlib.sha256(low.encode("utf-8")).hexdigest() in hashes:
                return True
            if "_" in low:   # a listed term may be one part of a compound token
                for part in low.split("_"):
                    if len(part) > 2 and hashlib.sha256(part.encode("utf-8")).hexdigest() in hashes:
                        return True
        return False

    skip_files = {".uscha-private-names", ".uscha-private-names.sha256",
                  "private-names-hash.py"}
    exts = (".md", ".py", ".sh", ".json", ".html", ".ps1", ".txt", ".yml", ".yaml", ".tex", ".js")
    # TRACKED files only. The criterion is about what the kit and its docs CONTAIN -- i.e. what
    # is published -- not about whatever sits in someone's working tree. Scanning the filesystem
    # flagged an untracked local transcript and handoff, which can never leak; keeping untracked
    # noise here would train the operator to ignore a red AC-03, which is worse than not having
    # it. Untracked local artifacts are .gitignore's job (and it covers them).
    try:
        listing = subprocess.run(["git", "-C", root, "ls-files"], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace")
        files = [f for f in listing.stdout.splitlines() if f.strip()]
    except Exception:
        files = []
    if not files:      # no git available -> cannot establish what is published
        return SKIP
    hits = []
    for rel in files:
        if not rel.endswith(exts) or os.path.basename(rel) in skip_files:
            continue
        p = os.path.join(root, rel)
        try:
            body = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        if (pat and pat.search(body)) or token_hit(body):
            hits.append(rel)
    return ("client/private references in: " + ", ".join(sorted(hits)[:5])) if hits else None


def model_agnostic():
    src = "".join(open(os.path.join(kit, ".claude", "skills", "uscha-devloop", _nm),
                       encoding="utf-8").read() for _nm in ("qa_ledger.py", "_qa_ledger_impl.py"))
    bad = [t for t in ("tokens_in", "tokens_out", "anthropic", "openai") if t in src]
    return ("engine reads vendor/token data: " + ", ".join(bad)) if bad else None


def doc_twins():
    d = os.path.join(root, "docs")
    # Top-level docs/*.html and docs/*.md only (no subfolders). EN_ONLY_DOCS are written in
    # English already, so they have no ES original to pair with (named, and stated in AC-05).
    EN_ONLY_DOCS = ("CROSS-PLATFORM.md",)
    missing = []
    for ext in (".html", ".md"):
        names = [f for f in os.listdir(d) if f.endswith(ext)]
        missing += [f[:-len(ext)] + "-EN" + ext for f in names
                    if not f.endswith("-EN" + ext) and f not in EN_ONLY_DOCS
                    and (f[:-len(ext)] + "-EN" + ext) not in names]
    return ("missing EN twin: " + ", ".join(sorted(missing))) if missing else None


def smoke_green():
    n = int(os.environ.get("SMOKE_FAIL", "1") or 0)
    return None if n == 0 else f"{n} smoke check(s) failed"


check("AC-01", "codex_manifest_points_at_canonical_tree", codex_manifest)
check("AC-02", "version_surfaces_agree", versions)
check("AC-03", "no_client_references", anonymous)
check("AC-04", "engine_model_agnostic", model_agnostic)
check("AC-05", "doc_es_en_twins", doc_twins)
check("AC-06", "smoke_suite_green", smoke_green)

# Per-family acceptance criteria. Every block that measures ACCEPTANCE ids drops a sidecar
# under reports/junit/ (one boolean per id) and each id closes here on its OWN named testcase,
# never on one opaque aggregate. The contract has always been the same four things -- which
# sidecar, what to label the testcase, which block measures it, which ids it owns -- and the
# same three-way classification: an ABSENT sidecar or a null case is SKIP = UNMEASURED (the
# golden is not human-approved, the tool is not installed, the block crashed), True is green,
# anything else is red and names the block that measured it.
#
# Until 1.95.0 that classification was retyped once per family: 28 near-identical reader
# functions and 28 near-identical loops, ~390 lines in which a family that had quietly drifted
# from the idiom -- a green-by-absence, a missing None guard -- would have been invisible in the
# noise. It is written ONCE now, and the table below is the only thing a new family adds.
# The ORDER of this table is the order of the emitted testcases: keep it stable.
def _seq(prefix, lo, hi):
    return tuple("%s-%02d" % (prefix, k) for k in range(lo, hi + 1))


FAMILIES = (
    # sidecar file                    testcase label            measured by   criteria
    (".fastpath-cases.json", "fastpath", "T113",                    # ADR-003
     ("AC-FP-01", "AC-FP-02", "AC-FP-03", "AC-FP-05", "AC-FP-06",
      "AC-FP-07", "AC-FP-08", "AC-FP-09", "AC-FP-10", "AC-FP-11")),
    (".specdrift-cases.json", "specdrift", "T114",                  # ADR-005
     _seq("AC-SD", 1, 5)),
    (".goldencov-cases.json", "goldencov", "T117",                  # ADR-006
     _seq("AC-GM", 1, 8)),
    (".origin-cases.json", "evidence-origin", "T118",               # ADR-007
     _seq("AC-EP", 1, 5)),
    (".cleanroom-cases.json", "cleanroom", "T119",                  # ADR-008
     _seq("AC-CR", 1, 8)),
    (".curation-cases.json", "curation", "T120",                    # ADR-009/010
     _seq("AC-RD", 1, 7) + ("AC-RD-13",)),
    (".oracle-cases.json", "oracle", "T121",                        # oracle slice 2
     _seq("AC-RD", 8, 12)),
    (".facts-cases.json", "system-facts", "T122",                   # T0, ADR-012
     _seq("AC-SF", 1, 5)),
    (".delta-cases.json", "candidate-delta", "T123",                # Diamond M1, ADR-013
     _seq("AC-DD", 1, 7) + _seq("AC-CU", 1, 9)),
    (".fidelity-cases.json", "fidelity", "T124",                    # Diamond M1, ADR-014
     _seq("AC-FV", 1, 6)),
    (".ir-cases.json", "ir", "T125",                                # Diamond M2, ADR-015
     _seq("AC-IR", 1, 7)),
    (".compile-cases.json", "compile", "T126",                      # Diamond M3, ADR-016
     _seq("AC-CC", 1, 7)),
    (".bootstrap-cases.json", "bootstrap", "T127",                  # Diamond M4, ADR-017
     _seq("AC-BS", 1, 6)),
    (".bench-cases.json", "bench", "T128",                          # Diamond M5, ADR-018/020/022
     _seq("AC-DB", 1, 6) + _seq("AC-BG", 1, 5) + _seq("AC-FC", 1, 3)),
    (".bench-curate-cases.json", "bench-curation", "T130",          # ADR-023
     _seq("AC-BC", 1, 4)),
    (".lang-cases.json", "controlled-language", "T129",             # ADR-019
     _seq("AC-CL", 1, 6) + _seq("AC-CL2", 1, 4)),
    (".lang3-cases.json", "controlled-language-v03", "T131",        # ADR-024
     _seq("AC-CL3", 1, 3)),
    (".sched-cases.json", "slack-hypothesis", "T132",               # ADR-025, ADR-026
     _seq("AC-SH", 1, 3) + _seq("AC-LI", 1, 3)),
    (".r2-cases.json", "intra-model-variance", "T133",              # ADR-027
     _seq("AC-R2", 1, 3)),
    (".js-cases.json", "non-python-archetype", "T134",              # ADR-028
     _seq("AC-JS", 1, 3)),
    (".multi-cases.json", "multi-unit-archetype", "T135",           # ADR-029
     _seq("AC-MU", 1, 3)),
    (".rt-cases.json", "round-trip", "T136",                        # ADR-030
     _seq("AC-RT", 1, 4)),
    # uscha top: M1+M2 by T137/T138, the M3 ids (13..17) by T141, phase 2 (25..29) by T145.
    (".top-cases.json", "uscha-top", "T137/T138/T141/T145",         # ADR-031..034/037
     _seq("AC-T", 1, 29)),
    (".ct-cases.json", "sealed-terminado", "T146",                  # ADR-038
     _seq("AC-CT", 1, 11)),
    # AC-FR-06 (rule (a) pinned byte-identical against the 1.92.0 engine) reports None without
    # git or the tagged copy -> skipped = UNMEASURED, never a silent pass.
    (".fr-cases.json", "freshness-content", "T147",                 # ADR-039
     _seq("AC-FR", 1, 11)),
    (".lc-cases.json", "stack-lifecycle", "T148",                   # ADR-040
     _seq("AC-LC", 1, 8)),
    (".au-cases.json", "audit-fixes", "T149",                       # 1.94.1
     _seq("AC-AU", 1, 6)),
    (".df-cases.json", "dogfood-ancestry", "T150",                  # ADR-041
     _seq("AC-DF", 2, 5)),
    (".rl-cases.json", "release-ritual", "T151",                    # ADR-041
     _seq("AC-RL", 1, 8)),
    (".dc-cases.json", "docs-generated", "T152",                    # 1.97.0
     _seq("AC-DC", 1, 4)),
    # AC-FW-08 is the RED PROBE: it runs the v2.1.0 engine out of git -- without it (no git, a
    # shallow clone, an extracted kit) it reports None = UNMEASURED, never a silent pass.
    (".fw-cases.json", "facts-writer", "T153",                      # 1.97.0, 2.2.0
     _seq("AC-FW", 1, 8)),
    (".vc-cases.json", "narrated-backlog", "T154",                  # 1.98.0
     _seq("AC-VC", 1, 2)),
    (".de-cases.json", "deferred-lows-closed", "T155",              # 1.98.0
     _seq("AC-DE", 1, 4)),
    # AC-XV-02 and AC-XV-04 read tools/bench-compile-codex.py, which lives at the REPO root and
    # is not shipped inside the kit -- from an extracted kit they report None = UNMEASURED,
    # never a silent pass.
    (".xv-cases.json", "cross-vendor-arm", "T157",                  # ADR-042
     _seq("AC-XV", 1, 7)),
    # AC-RP-04 runs the v1.99.0 engine out of git -- without it (no git, a shallow clone, an
    # extracted kit) it reports None = UNMEASURED, never a silent pass.
    (".rp-cases.json", "risk-presets", "T158",                      # ADR-001 amended, 2.0.0
     _seq("AC-RP", 1, 6) + ("AC-RP-44",)),
    # AC-SG-07 is the RED PROBE: it runs the v2.0.0 engine out of git -- without it (no
    # git, a shallow clone, an extracted kit) it reports None = UNMEASURED, never a pass.
    (".sg-cases.json", "simplicity-advisory", "T159",                # ADR-043, 2.1.0
     _seq("AC-SG", 1, 8)),
    # AC-OA-05 and AC-OA-06 run the v2.1.0 engine out of git -- without it (no git, a shallow
    # clone, an extracted kit) they report None = UNMEASURED, never a silent pass.
    (".oa-cases.json", "agent-origin", "T160",                       # ADR-044, 2.2.0
     _seq("AC-OA", 1, 12)),
    # AC-FF-10 is the RED PROBE: it runs the v2.1.0 engine out of git -- without it (no git, a
    # shallow clone, an extracted kit) it reports None = UNMEASURED, never a silent pass.
    (".ff-cases.json", "field-fixes", "T161",                        # 2.2.0
     _seq("AC-FF", 1, 10)),
    # AC-SK-06 is the RED PROBE: it runs the v2.1.0 engine out of git -- without it (no git, a
    # shallow clone, an extracted kit) it reports None = UNMEASURED, never a silent pass.
    # AC-SK-07 installs for real; an install that cannot complete reports None, never a pass.
    (".sk-cases.json", "installed-skill-freshness", "T162",           # 2.2.0
     _seq("AC-SK", 1, 9)),
    # AC-FA-03 (the bare form pinned byte-identical against the previous engine) reports None
    # without git or the tagged copy -> skipped, never a silent pass.
    (".fa-cases.json", "family-ids", "T140",                        # ADR-036
     _seq("AC-FA", 1, 6)),
    # AC-CO-09 is the RED PROBE: it runs the v2.1.0 engine out of git -- without it (no git, a
    # shallow clone, an extracted kit) it reports None = UNMEASURED, never a silent pass.
    (".co-cases.json", "corpus-field-truth", "T163",                 # ADR-046, 2.2.0
     _seq("AC-CO", 1, 11)),
    # AC-SI-09 is the RED PROBE: it runs the v2.1.0 engine out of git -- without it (no git,
    # a shallow clone, an extracted kit) it reports None = UNMEASURED, never a silent pass.
    (".si-cases.json", "smoke-measured", "T164",                     # ADR-047, 2.2.0
     _seq("AC-SI", 1, 9)),
    # AC-OP-08 is the RED PROBE: it runs the v2.1.0 engine out of git -- without it (no git, a
    # shallow clone, an extracted kit) it reports None = UNMEASURED, never a silent pass.
    (".op-cases.json", "operability", "T165",                        # ADR-048
     _seq("AC-OP", 1, 9)),
    # DOC criteria (2.2.0): the first-use walkthrough. T166 measures the PAGE -- its links, its
    # own extracted commands, its routes, its twin and its silence about completion time.
    (".fu-cases.json", "first-use-walkthrough", "T166",              # 2.2.0
     _seq("AC-FU", 1, 6)),
    # AC-CX-07 is the RED PROBE: it runs the v2.3.0 installer out of git -- without it (no
    # git, a shallow clone, an extracted kit) it reports None = UNMEASURED, never a silent pass.
    (".cx-cases.json", "codex-pilot-fixes", "T167",                   # 2.4.0
     _seq("AC-CX", 1, 7)),
    # AC-CA-01..04 and AC-CA-06 read tools/bench-compile-claude.py, which lives at the REPO root
    # and is not shipped inside the kit -- from an extracted kit they report None = UNMEASURED,
    # never a silent pass (AC-CA-05 measures the fixture and the bench cache, so it still runs).
    (".ca-cases.json", "anthropic-arm", "T168",                       # ADR-050, 2.5.0
     _seq("AC-CA", 1, 6)),
    # AC-QT-09 is the RED PROBE; AC-QT-10 is the SHIPPED PROBE -- it runs the v2.5.0 engine out of
    # git, so without git (a shallow clone, an extracted kit) it reports None = UNMEASURED, never
    # a silent pass. The other eleven run entirely under isolated HOMEs on any machine; AC-QT-11..13
    # (2.6.0 fix pass: live config, every install root, one door) each carry their own red probe.
    (".qt-cases.json", "qa-tool-readiness", "T169",                   # ADR-051, 2.6.0
     _seq("AC-QT", 1, 13)),
    # AC-IX-09 is the RED PROBE; AC-IX-10 is the SHIPPED PROBE -- it runs the v2.6.0 installer out
    # of git, so without git (a shallow clone, an extracted kit) it reports None = UNMEASURED,
    # never a silent pass. Every case runs under an isolated empty HOME with an empty PATH.
    (".ix-cases.json", "installer-extras", "T170",                    # ADR-052, 2.7.0
     _seq("AC-IX", 1, 15)),
    # AC-PJ-05 is the RED PROBE (one unit's result file dropped -> the tallies diverge);
    # AC-PJ-06 is the SHIPPED PROBE -- it reads the v2.7.0 suite out of git, so without git it
    # reports None = UNMEASURED, never a silent pass. AC-PJ-02/05 need two cores to exercise the
    # parallel path; on one they report UNMEASURED rather than a vacuous green. AC-PJ-08/09
    # (2.8.1) carry their own teeth -- a library copy without the liveness check hangs (bounded),
    # one without the INT/TERM traps leaves the scratch directory and live units -- and read
    # UNMEASURED on one core as well.
    (".pj-cases.json", "parallel-suite", "T171",                      # ADR-053, 2.8.0
     _seq("AC-PJ", 1, 9)),
    # AC-PD-07 is the SHIPPED PROBE -- it reads the v2.8.1 library, ritual script and workflow out
    # of git, so without git it reports None = UNMEASURED, never a silent pass. AC-PD-02 needs two
    # cores to exercise the parallel default and reads UNMEASURED on one; AC-PD-04, AC-PD-05 and
    # AC-PD-10 read the repo-root ritual script and workflow, so from an extracted kit they report
    # None. AC-PD-09 scans the suite for sidecar writers that overwrite a shared file.
    (".pd-cases.json", "parallel-default", "T172",                    # ADR-054, 2.9.0
     _seq("AC-PD", 1, 10)),
    # AC-GI-16 is the SHIPPED PROBE and AC-GI-14 drives a ledger the v2.9.0 engine wrote -- both
    # read the tag out of git, so without it (a shallow clone without tags, an extracted kit)
    # they report None = UNMEASURED, never a silent pass. AC-GI-15 reads the repo-root ritual
    # script and config, so from an extracted kit it reports None as well.
    (".gi-cases.json", "witnessed-evidence", "T173",                  # ADR-055..058, 2.10.0
     _seq("AC-GI", 1, 22) + ("AC-GI-31", "AC-GI-47")),
    # AC-GI-50 is the SHIPPED PROBE and AC-GI-57 drives a ledger the v2.10.1 engine wrote -- both
    # read the tag out of git, so without it they report None = UNMEASURED, never a silent pass.
    (".nv-cases.json", "nothing-vanishes", "T174",                    # ADR-056 R2', ADR-057, 2.11.0
     ("AC-GI-30",) + _seq("AC-GI", 32, 36) + _seq("AC-GI", 50, 65)),
    (".hp-cases.json", "human-acts-pr-gate", "T175",                  # ADR-058, 2.12.0
     _seq("AC-GI", 40, 46) + ("AC-GI-48", "AC-GI-49")),
    # tools/model-check.py is repo-level: from an extracted kit every case reads None = UNMEASURED
    (".mc-cases.json", "model-checked-designs", "T176",               # ADR-059, 2.13.0
     _seq("AC-MC", 1, 8)),
    # AC-DI-08 drives a ledger the v2.13.0 engine wrote and AC-DI-10 reads the repo's manifest:
    # without the tag, or from an extracted kit, they report None = UNMEASURED
    (".di-cases.json", "deferral-by-id", "T177",                      # ADR-060, 2.14.0
     _seq("AC-DI", 1, 13)),
    # AC-MK-01 compares with the v2.14.1 engine and AC-MK-03 with the repo wrapper: without the
    # tag, or from an extracted kit, they report None = UNMEASURED
    (".mk-cases.json", "model-check-in-kit", "T178",                  # ADR-061, 2.15.0
     _seq("AC-MK", 1, 14)),
    (".tp-cases.json", "skill-templates", "T179",                     # 2.15.0
     _seq("AC-TP", 1, 3)),
    # AC-RP-16 compares with the v2.15.1 engine: without the tag, or from an extracted kit, it
    # reports None = UNMEASURED. AC-RP-01..06 (risk presets, T158) keep their own sidecar.
    (".pace-cases.json", "review-pace", "T180",                       # ADR-062, 2.16.0
     _seq("AC-RP", 7, 43)),
    # AC-SL-01 compares with the v2.16.1 engine: without the tag, or from an extracted kit, it reads
    # None = UNMEASURED, never a silent pass.
    (".slices-cases.json", "parallel-slices", "T181",                 # ADR-063, 2.17.0
     _seq("AC-SL", 1, 22)),
    # AC-HK-02 and AC-HK-03 execute the registered command through the host shell (Git Bash on
    # Windows, sh elsewhere): where none is found they read None = UNMEASURED, never a silent pass.
    (".hk-cases.json", "hook-runs", "T182",                           # 2.17.1
     _seq("AC-HK", 1, 6)),
    # AC-LG-02 compares with the v2.17.1 engine: without the tag, or from an extracted kit, it reads
    # None = UNMEASURED, never a silent pass.
    (".projlang-cases.json", "project-language", "T183",                  # ADR-064, 2.18.0
     _seq("AC-LG", 1, 7)),
    # AC-PF-02 compares with the v2.18.0 engine: without the tag, or from an extracted kit, it reads
    # None = UNMEASURED, never a silent pass.
    (".perf-cases.json", "blob-resolution", "T184",                       # 2.18.1
     _seq("AC-PF", 1, 8)),
    # AC-PF-13 and AC-PF-14 compare with the v2.18.1 engine: without the tag, or from an extracted
    # kit, they read None = UNMEASURED, never a silent pass.
    (".perf-reads-cases.json", "tree-reads", "T185",                      # 2.18.2
     _seq("AC-PF", 9, 15)),
    # AC-PF-19 compares with the v2.18.2 engine: without the tag, or from an extracted kit, it reads
    # None = UNMEASURED, never a silent pass.
    (".perf-pyc-cases.json", "bytecode-cache", "T186",                    # 2.18.3
     _seq("AC-PF", 16, 22)),
    # AC-LK-05 kills a lock holder (taskkill /F on Windows, SIGKILL elsewhere) and the POSIX half of the
    # lock is flock: the CI cells measure what the local Windows run cannot.
    (".lk-cases.json", "ledger-writers", "T187",                          # ADR-065, 2.19.0
     _seq("AC-LK", 1, 12)),
    # AC-BR-03 and AC-BR-04 are guards (green on 2.18.3 by construction); the rest drive the engine.
    (".br-cases.json", "born-by-stat", "T188",                            # ADR-066, 2.19.0
     _seq("AC-BR", 1, 7)),
    # AC-PF-27 and AC-PF-29 compare with the v2.19.0 engine: without the tag, or from an extracted kit,
    # they read None = UNMEASURED, never a silent pass.
    (".perf-walk-cases.json", "report-walks", "T189",                     # 2.19.1
     _seq("AC-PF", 23, 29)),
    # AC-PROF-06 spies on subprocess.run in-process and AC-PROF-16 reads the skills of the kit tree.
    (".prof-rec-cases.json", "profiler-recorder", "T190",                 # ADR-067, 2.20.0
     _seq("AC-PROF", 1, 9) + _seq("AC-PROF", 17, 19)),
    (".prof-agg-cases.json", "profiler-aggregator", "T191",               # ADR-067, 2.20.0
     _seq("AC-PROF", 10, 16)),
    # AC-PF-33 and AC-PF-35 compare with the v2.20.0 engine: without the tag, or from an extracted kit,
    # they read None = UNMEASURED, never a silent pass.
    (".perf-reads2-cases.json", "read-memo-linear-scans", "T192",         # 2.20.1
     _seq("AC-PF", 30, 36)),
    # AC-RT-07 and AC-RT-09 compare with the v2.20.1 engine: without the tag, or from an extracted kit,
    # they read None = UNMEASURED, never a silent pass.
    (".rt-infra-cases.json", "round-trip-infra-faults", "T193",           # 2.20.2
     _seq("AC-RT", 5, 9)),
    # AC-SM-01 and AC-SM-03 compare with the v2.20.1 engine: without the tag, or from an extracted kit,
    # they read None = UNMEASURED, never a silent pass.
    (".simplify-cases.json", "simplifications", "T194",                   # 2.20.2
     _seq("AC-SM", 1, 4)),
    # AC-SM-05..08 compare with the v2.20.1 engine: without the tag, or from an extracted kit, they read
    # None = UNMEASURED, never a silent pass.
    (".config-reader-cases.json", "one-config-reader", "T195",             # 2.20.2
     _seq("AC-SM", 5, 8)),
    # AC-SM-09 (the RED half) and AC-SM-10 compare with the v2.20.1 engine: without the tag, or from an
    # extracted kit, that half reads None = UNMEASURED, never a silent pass.
    (".simplify2-cases.json", "simplifications-2", "T196",                # 2.20.2
     _seq("AC-SM", 9, 12)),
    # AC-SM-20..24 read tools/ledger-pace.py and the bench arms, which live at the REPO root and are not shipped
    # inside the kit: from an extracted kit they read None = UNMEASURED, never a silent pass.
    (".tools-cases.json", "repo-tools-under-test", "T197",                 # 2.20.2
     _seq("AC-SM", 20, 24)),
    # AC-UX-01..03 and -09 compare with the v2.20.2 engine (the tag, else its commit): without git or the
    # reference they read None = UNMEASURED, never a silent pass.
    (".ux-cases.json", "ux-refusals-json-ladder", "T198",                  # 2.21.0
     _seq("AC-UX", 1, 9)),

    # AC-DOC-04 reads the repo root (facts list, package.json, root README, ADR index): None = UNMEASURED from an extracted kit.
    (".doc-cases.json", "docs-progressive-disclosure", "T199",              # 2.21.0
     _seq("AC-DOC", 1, 7)),
    # the rules and the commands of four sections of the devloop skill, pinned inline. AC-KC-05 and AC-KC-06 are T235's, below.
    (".doc-cases.json", "devloop-section-rules", "T199",                    # ADR-087
     _seq("AC-KC", 1, 2)),
    # AC-UX-20, -21 and -23 compare with the base engine (commit 1ca9649): without git they read None = UNMEASURED,
    # never a silent pass; AC-UX-22..25 read None where no bash is found to run the hooks through.
    (".doctor-cases.json", "doctor-config-and-hooks", "T201",              # 2.21.0
     _seq("AC-UX", 20, 26)),
    # AC-UX-11 reads tools/release.py and AC-UX-12 the 2.20.2 commit: None = UNMEASURED without the repo / the commit.
    (".english-cases.json", "english-engine-messages", "T200",              # 2.21.0
     _seq("AC-UX", 10, 12)),
    # AC-UX-30 reads git, AC-UX-33 runs npm pack and AC-UX-34 the generator in tools/: None = UNMEASURED without them.
    (".mirror-cases.json", "codex-skills-mirror-gone", "T202",              # 2.21.0
     _seq("AC-UX", 30, 35)),
    # AC-UX-42 replays the guard of commit 65955cc: without git or that commit it reads None = UNMEASURED.
    (".guardlayout-cases.json", "guard-engine-layouts", "T203",              # 2.21.0
     _seq("AC-UX", 40, 43)),
    # AC-SEC-10 compares with the 2.21.0 engine (tag v2.21.0, else commit d9d6e72) and AC-SEC-12 reads the repo root:
    # without git, the reference or the root they read None = UNMEASURED, never a silent pass.
    (".security-cases.json", "security-gate", "T204",                        # 2.22.0
     _seq("AC-SEC", 1, 12)),
    # AC-SEC-21 reads the repo root (the constitution, the ADR, the SPEC, ACCEPTANCE): None = UNMEASURED from an extracted kit.
    (".security2-cases.json", "security-gate-review", "T205",                # 2.22.0
     _seq("AC-SEC", 13, 21)),
    # AC-SEC-27 reads the repo root for the docs half: None = UNMEASURED from an extracted kit.
    (".security3-cases.json", "security-gate-review2", "T206",               # 2.22.0
     _seq("AC-SEC", 22, 27)),
    # AC-SEC-31 reads the repo root for the docs half: None = UNMEASURED from an extracted kit.
    (".security4-cases.json", "security-gate-review3", "T207",               # 2.22.0
     _seq("AC-SEC", 28, 31)),
    # AC-GG-07 reads the repo root (REFERENCE, CONSTITUTION, the changelog, ACCEPTANCE): None = UNMEASURED from an extracted kit.
    (".golden-guard-cases.json", "golden-guard-paths", "T208",               # 2.22.0
     _seq("AC-GG", 1, 7)),
    # AC-MG-01..12 are T209's. This row was missing: the block wrote .method-guard-cases.json and no
    # family read it, so twelve criteria were written in ACCEPTANCE.md and absent from the report
    # (found 2026-12-05; AC-AR-01 now refuses that state). Some of them read the repo root.
    (".method-guard-cases.json", "method-guard", "T209",                    # 2.23.0
     _seq("AC-MG", 1, 12)),
    # AC-MG-16 and AC-MG-18 read the repo root (hook docstring, REFERENCE, ACCEPTANCE, ADR, changelog): None = UNMEASURED from an extracted kit.
    (".method-guard2-cases.json", "method-guard-review", "T211",            # 2.23.0
     _seq("AC-MG", 13, 20)),
    # AC-QF-12 reads the repo root (model manifest, constitution, acceptance, SKILL, changelog): None = UNMEASURED from an extracted kit.
    (".quality-floor-cases.json", "quality-floor", "T212",                  # 2.25.0, ADR-070
     _seq("AC-QF", 1, 12)),
    (".quality-floor2-cases.json", "quality-floor-ritual", "T215",           # 2.25.0, ADR-070 amendment
     _seq("AC-QF", 13, 17)),
    # AC-QF-22 and AC-QF-25 load the engine by path; AC-QF-26 counts git processes through GIT_TRACE2_EVENT; None = UNMEASURED if git is absent.
    (".quality-floor3-cases.json", "quality-floor-reviewed", "T218",         # 2.25.0, ADR-070 amendment of 2026-12-02
     _seq("AC-QF", 18, 26) + ("AC-MG-24",)),
    # AC-QF-31, AC-QF-34 and AC-QF-35 read the repo root (docs, tools/release.py): None = UNMEASURED from an extracted kit; AC-QF-33/34 load the engine by path.
    (".quality-floor4-cases.json", "quality-floor-round2", "T219",           # 2.25.0, ADR-070 amendment of 2026-12-02, round 2
     _seq("AC-QF", 27, 35)),
    # AC-QF-48 reads the repo root (ADR, SPEC, REFERENCE, changelog): None = UNMEASURED from an extracted kit; AC-QF-40 counts git processes (GIT_TRACE2_EVENT).
    (".quality-floor5-cases.json", "quality-floor-round3", "T220",           # 2.25.0, ADR-070 amendment of 2026-12-02, round 3
     _seq("AC-QF", 36, 48)),
    # AC-QF-58 reads the repo root (ADR, SPEC, REFERENCE, changelog): None = UNMEASURED from an extracted kit; AC-QF-56 counts git processes (GIT_TRACE2_EVENT).
    (".quality-floor6-cases.json", "quality-floor-round4", "T221",           # 2.25.0, ADR-070 amendment of 2026-12-02, round 4
     _seq("AC-QF", 49, 58)),
    # AC-TM-01 is measured by T217 at the END of the run (the system temp before and after); None = UNMEASURED outside the suite.
    (".suite-tmp-cases.json", "suite-temp-root", "T216",                     # 2.25.0
     _seq("AC-TM", 2, 3)),
    (".suite-tmp-leak-cases.json", "suite-temp-leak", "T217",                # 2.25.0
     _seq("AC-TM", 1, 1)),
    (".suite-tmp-alone-cases.json", "suite-temp-alone", "T222",              # 2.25.2, AC-TM-05 in 2.25.3
     _seq("AC-TM", 4, 5) + ("AC-TM-09", "AC-TM-10")),
    # AC-MG-27 reads the committed .gitignore of the repo root: None = UNMEASURED from an extracted kit.
    (".hygiene-cases.json", "hygiene-batch", "T223",                          # 2.25.3
     ("AC-MG-25", "AC-MG-26", "AC-MG-27", "AC-MG-28", "AC-MG-29", "AC-SEC-32")),
    # AC-TM-07 is None (UNMEASURED, with the named verb) when coverage.py, the model manifests or a shell to probe a hook are absent.
    (".engine-temp-cases.json", "engine-temp-hygiene", "T224",               # 2.25.3
     _seq("AC-TM", 7, 8)),
    (".step-supersede-cases.json", "step-supersede", "T225",                  # 2.26.0, ADR-070 amendment (decision 2.3)
     _seq("AC-QF", 59, 60)),
    # AC-SM-31 runs tools/check-bare-shell.py (repo root, not shipped): from an extracted kit it reads None = UNMEASURED.
    (".bare-shell-cases.json", "no-bare-shell-launch", "T226",               # 2.26.0, IM16-04
     _seq("AC-SM", 31, 31)),
    # AC-SM-32 reads the repo root (published docs, .github/workflows): None = UNMEASURED from an extracted kit; AC-MG-30 reads None when a symlink cannot be made.
    (".residuals-cases.json", "residual-pins", "T227",                        # 2.26.0
     ("AC-QF-61", "AC-MG-30", "AC-SM-32")),
    # AC-SM-30 runs tools/extract-heredocs.py (repo root, not shipped): from an extracted kit it reads None = UNMEASURED.
    (".heredocs-cases.json", "suite-python-in-blocks", "T210",
     _seq("AC-SM", 30, 30)),
    # AC-EX-07 reads the repo root (REFERENCE, docs/adr): None = UNMEASURED from an extracted kit.
    (".exec-view-cases.json", "exec-view", "T228",                          # 2.27.0, ADR-072; AC-EX-08/09 ADR-074
     _seq("AC-EX", 1, 9)),
    # AC-SR-14 reads the repo root (README.md, the facts gate): None = UNMEASURED from an extracted kit.
    (".static-run-cases.json", "static-run", "T229",                          # 2.28.0, ADR-073
     _seq("AC-SR", 1, 63)),
    # AC-ED-11 reads the repo root (tools/, SYSTEM-FACTS.json, the gated files): None = UNMEASURED from an extracted kit.
    (".exec-deck-cases.json", "exec-deck", "T230",                            # ADR-074
     _seq("AC-ED", 1, 11)),
    # AC-TF-12 reads REFERENCE.md (repo tree): None = UNMEASURED from an extracted kit.
    (".tlc-fetch-cases.json", "tlc-fetch", "T231",                            # ADR-075
     _seq("AC-TF", 1, 12)),
    # AC-KL-02..06 and 09 read the repo root (tools/release.py, docs/quality-floor): None = UNMEASURED from an extracted kit.
    (".ritual-limits-cases.json", "ritual-limits", "T232",                    # ADR-076
     _seq("AC-KL", 1, 10)),
    (".review-precision-cases.json", "review-precision", "T233",              # ADR-077
     _seq("AC-PR", 1, 10)),
    # AC-AF-11 reads REFERENCE.md (repo tree): None = UNMEASURED from an extracted kit.
    (".arch-fitness-cases.json", "architecture-fitness", "T234",              # ADR-078
     _seq("AC-AF", 1, 11)),
    # AC-SE-01..16 read the repo root (tools/, docs/skills-eval/): None = UNMEASURED from an extracted kit.
    (".skills-eval-cases.json", "skills-eval", "T235",                        # ADR-079, ADR-080
     _seq("AC-SE", 1, 16)),
    # AC-KC-05 and AC-KC-06 read the repo root (tools/, docs/skills-eval): None = UNMEASURED from an extracted kit. T235 writes this sidecar alone;
    # AC-KC-01..02 are T199's, in its own sidecar.
    (".skills-eval-cases.json", "closing-phase-scenario", "T235",             # ADR-087
     ("AC-KC-05", "AC-KC-06")),
    # AC-OC-10 reads the repo root (tools/model-check.py, docs/one-code-change): None = UNMEASURED from an extracted kit.
    (".one-code-change-cases.json", "one-code-change", "T236",                # ADR-083
     _seq("AC-OC", 1, 10)),
    # AC-EV-10 reads the shipped SKILL.md and REFERENCE.md (inside the kit).
    (".environment-problems-cases.json", "environment-problem", "T237",        # ADR-084
     _seq("AC-EV", 1, 10)),
    # AC-UR-06 and AC-UR-07 read the repo root (tools/, docs/skills-eval): None = UNMEASURED from an extracted kit.
    (".unwritten-rules-cases.json", "unwritten-rules", "T238",                # ADR-085
     _seq("AC-UR", 1, 7)),
    # AC-UT-09 reads the repo root (CONSTITUTION.md, ACCEPTANCE.md): None = UNMEASURED from an extracted kit.
    (".rules-without-test-cases.json", "rules-without-a-test", "T239",        # ADR-086
     _seq("AC-UT", 1, 10)),
    (".codex-install-cases.json", "codex-loads-installed", "T240",           # ADR-088
     _seq("AC-LD", 1, 10)),
    # AC-FW-09 and AC-FW-10 read git and the repo root (site/sync-docs.sh, tools/release.py): None = UNMEASURED from an extracted kit.
    (".site-docs-cases.json", "site-docs-not-committed", "T213",              # 2.25.0
     _seq("AC-FW", 9, 10)),
    (".method-guard3-cases.json", "method-guard-narrowed", "T214",            # 2.25.0
     _seq("AC-MG", 21, 23)),
)

for _sidecar, _label, _tref, _ids in FAMILIES:
    try:
        with open(os.path.join(kit, "reports", "junit", _sidecar), encoding="utf-8") as _fh:
            _cases = json.load(_fh)
    except (OSError, ValueError):
        _cases = None
    for _cid in _ids:
        if _cases is None or _cases.get(_cid) is None:
            results.append((_cid, _label, SKIP))
        elif _cases.get(_cid) is True:
            results.append((_cid, _label, None))
        else:
            results.append((_cid, _label, "%s case failed or missing" % _tref))

# Dogfooding (repo rule 9): was the root ledger recorded AFTER the last engine change? The
# question is about ORDER, and since 1.96.0 (ADR-041) it is answered by git ANCESTRY instead of by
# a wall clock. `readiness_history[-1].at` compared a timestamp written into a JSON file against a
# commit's committer time, and closing that unit mismatch cost a throwaway pre-suite
# `readiness --record` whose only job was to be newer than a commit: it manufactured its own green,
# it created the amend trap, and it filled the mirador time-lapse with the ritual instead of the
# product. The DECISION lives in tests/_harness.dogfood_verdict and T150 drives its four outcomes
# over real temp repos through that same function.
#
# The code commit X reads UNMEASURED here on purpose (the ledger lands in X+1); the tagged ledger
# commit -- the only one publish.yml gates on -- reads measured.
def _dogfood():
    eng = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
    led = os.path.join(root, "QA-LEDGER.json")
    if not os.path.isfile(led):
        return "root QA-LEDGER.json missing"
    sys.path.insert(0, os.path.join(kit, "tests"))
    from _harness import dogfood_verdict, last_commit
    # realpath BOTH sides before relpath: on Windows one API answers with an 8.3 short name and
    # another with the long one, and the difference judges a file inside the tree to be outside it
    # (the CI-only failure paid for on 2026-08-02).
    def rel(path):
        return os.path.relpath(os.path.realpath(path),
                               os.path.realpath(root)).replace("\\", "/")
    eng_rel, led_rel = rel(eng), rel(led)
    # since 2.18.3 the engine body is _qa_ledger_impl.py and qa_ledger.py is a shim: the engine
    # changed whenever EITHER file did, so the ledger must postdate both (pass only if both pass,
    # a diverged history on either is red, otherwise UNMEASURED)
    impl_rel = rel(os.path.join(os.path.dirname(eng), "_qa_ledger_impl.py"))
    verdicts = (dogfood_verdict(root, eng_rel, led_rel), dogfood_verdict(root, impl_rel, led_rel))
    verdict = ("pass" if verdicts == ("pass", "pass") else "fail" if "fail" in verdicts
               else "skip" if "skip" in verdicts else None)
    if verdict == "pass":
        return None
    if verdict != "fail":
        # "skip" (HEAD is the code commit, or a shallow clone) and None (no git, nothing
        # committed) are both UNMEASURED -- never a silent pass, never a manufactured red.
        return SKIP
    diverged = [r for r, v in zip((eng_rel, impl_rel), verdicts) if v == "fail"]
    return ("ledger commit %s and the commit of %s (%s) are on diverged histories -- neither "
            "contains the other, so the ledger was not recorded after the engine change"
            % ((last_commit(root, led_rel) or "?")[:7], " and ".join(diverged),
               ", ".join((last_commit(root, r) or "?")[:7] for r in diverged)))
check("AC-DF-01", "dogfood-ledger-fresh", _dogfood)


# AC-AR-01: the report and ACCEPTANCE.md name the same criteria. A family whose sidecar has no row
# in FAMILIES is measured by its block and then silently dropped here (AC-MG-01..12 sat in that
# state, written and ticked in ACCEPTANCE.md but absent from the report); a block that reports an
# id nobody wrote down (AC-CX-01..07, AC-SK-08/09) is evidence for a claim the document does not
# make. Both directions are names only: this reads ids, not verdicts. It runs last so `results` is
# the whole report; it counts itself, which is why its own id is added.
def _report_listed_drift():
    acc_path = os.path.join(root, "ACCEPTANCE.md")
    if not os.path.isfile(acc_path):
        return SKIP       # an extracted kit has no repo-root ACCEPTANCE.md: UNMEASURED, never a pass
    with open(acc_path, encoding="utf-8") as fh:
        listed = set(re.findall(r"^- \[[ x]\] (AC-[A-Z0-9]+(?:-[A-Z0-9]+)*)", fh.read(), re.M))
    if not listed:
        return "ACCEPTANCE.md names no criterion (the parser read zero ids)"
    reported = {r[0] for r in results} | {"AC-AR-01"}
    unreported = sorted(listed - reported)
    unlisted = sorted(reported - listed)
    msg = []
    if unreported:
        msg.append("listed in ACCEPTANCE.md but not in the report (%d): %s"
                   % (len(unreported), ", ".join(unreported[:12])))
    if unlisted:
        msg.append("in the report but not listed in ACCEPTANCE.md (%d): %s"
                   % (len(unlisted), ", ".join(unlisted[:12])))
    return " | ".join(msg) if msg else None
check("AC-AR-01", "acceptance-report-names-match", _report_listed_drift)

failed = sum(1 for _, _, m in results if m and m is not SKIP)
skipped = sum(1 for _, _, m in results if m is SKIP)
def esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))
# `timestamp` (the standard JUnit attribute, 2.10.0): since ADR-055 a report counts only when a
# `test-run` sees its bytes CHANGE, and two green runs over the same criteria used to write the
# same bytes -- the second run of the ritual would read NO_REPORT. Real emitters (surefire,
# pytest) stamp the run the same way.
import datetime as _dt
_stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
lines = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<testsuite name="uscha-acceptance" tests="{len(results)}" '
         f'failures="{failed}" errors="0" skipped="{skipped}" timestamp="{_stamp}">']
for ac, name, msg in results:
    lines.append(f'  <testcase classname="uscha.acceptance" name="{ac}_{name}">')
    if msg is SKIP:
        # UNMEASURED, on purpose: the engine counts a skipped testcase for neither
        # side, so the criterion stays open instead of turning green by default.
        lines.append('    <skipped message="%s"/>'
                     % esc(SKIP_REASON.get(ac, "no source configured for this criterion")))
    elif msg:
        lines.append(f'    <failure message="{esc(msg)}"/>')
    lines.append("  </testcase>")
lines.append("</testsuite>")
# newline="" + explicit LF: on Windows the default translation writes CRLF, so the report on
# disk differed from the LF form git stores and the evidence hash was taken over bytes no
# checkout would ever reproduce (1.93.0's release, fixed in the engine by normalizing the hash --
# this is the belt to that braces: the working copy now equals the committed form byte for byte).
with open(os.path.join(out, "uscha-acceptance.xml"), "w", encoding="utf-8",
          newline="\n") as fh:
    fh.write("\n".join(lines) + "\n")
print(f"ACCEPTANCE: {len(results) - failed - skipped}/{len(results)} criteria measured green"
      + ("" if not skipped else " · UNMEASURED: "
         + ", ".join(ac for ac, _, m in results if m is SKIP))
      + ("" if not failed else " · RED: "
         + ", ".join(ac for ac, _, m in results if m and m is not SKIP)))
