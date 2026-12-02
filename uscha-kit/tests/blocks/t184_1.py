import contextlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_q, qf_norm
root = os.path.dirname(kit)
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
PREV_TAG = "v2.18.0"
NL = chr(10)
TMPS = []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-pf-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS"):
    ENV.pop(_k, None)
BAD = []
N_REVIEWS, N_FILES = 7, 14
PF_TOP_CEIL = 3
SHA40 = re.compile(r"^[0-9a-f]{40}:")


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def git(d, *argv):
    p = subprocess.run(["git", "-c", "core.quotepath=false"] + list(argv), cwd=d,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace", env=ENV)
    if p.returncode != 0:
        BAD.append("git %s rc=%s %s" % (" ".join(argv[:2]), p.returncode, p.stdout[-100:]))
    return p


q = lambda d, *argv, **kw: run_q(d, *argv, eng=kw.get('eng', ENG), env=ENV)


def sig(p):
    return (p.returncode, qf_norm(p.stdout), p.stderr)     # 2.25.0 (ADR-070): minus the floor's own additions


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def fixture():
    """one git repo, package api, N reviews: every round rewrites all M files, so each pair of
    reviews moves M paths, and every review but the last carries a gated finding (the debt walk
    then compares each gated step with the later clean one). Non-ASCII and spaced names, one
    deleted file, one renamed file. Returns the repo and its number of commits."""
    d = tempfile.mkdtemp(prefix="uscha-pf-")
    TMPS.append(d)
    names = ["mod_%02d.py" % k for k in range(N_FILES - 4)]
    names += ["m" + chr(0xf3) + "dulo.py", "with space.py", "gone.py", "old_name.py"]
    conf = {"defaults": {"qa_tools_external": ["cr"], "qa_tools_order": ["cr"]},
            "repos": [{"name": "api", "path": "api", "type": "python"}],
            "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), json.dumps(conf, indent=2) + NL)
    for n in names:
        write(os.path.join(d, "api", n), "v = 0" + NL)
    for argv in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                 ["add", "-A"], ["commit", "-qm", "base"]):
        git(d, *argv)
    p = q(d, "init", "--config", "uscha.config.json")
    if p.returncode != 0:
        BAD.append("engine init rc=%s %s" % (p.returncode, p.stderr[-160:]))
    commits = 1
    for it in range(1, N_REVIEWS + 1):
        if it == 3:
            git(d, "rm", "-q", "api/gone.py")
            names.remove("gone.py")
        if it == 5:
            git(d, "mv", "api/old_name.py", "api/new_name.py")
            names[names.index("old_name.py")] = "new_name.py"
        for n in names:
            write(os.path.join(d, "api", n), "v = %d" % it + NL)
        git(d, "add", "-A")
        git(d, "commit", "-qm", "round %d" % it)
        commits += 1
        r = q(d, "review-start", "--repo", "api", "--tool", "cr", "--iteration", str(it), "--json")
        try:
            rv = json.loads(r.stdout)["id"]
        except (ValueError, KeyError):
            BAD.append("review-start rc=%s %s" % (r.returncode, r.stderr[-120:]))
            continue
        gated = 1 if it < N_REVIEWS else 0
        lg = q(d, "log-step", "--repo", "api", "--tool", "cr", "--iteration", str(it),
               "--reported", str(gated), "--gated-reported", str(gated), "--tests-passed", "true",
               "--review", rv)
        if lg.returncode != 0:
            BAD.append("log-step rc=%s %s" % (lg.returncode, lg.stderr[-120:]))
    return d, commits


def load(eng, name):
    impl = os.path.join(os.path.dirname(eng), "_qa_ledger_impl.py")
    spec = importlib.util.spec_from_file_location(name, impl if os.path.isfile(impl) else eng)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_inproc(eng, d, argv, fail_lstree=False):
    """the engine main(), in this process: (exit code, stdout, git argvs launched, number of
    _review_exclusions computations, number of _witness_inventory computations). fail_lstree makes
    every ls-tree read fail."""
    mod = load(eng, "uscha_engine_pf")
    real_run, real_seal, real_excl = subprocess.run, mod._seal_git, mod._review_exclusions
    real_inv = mod._witness_inventory
    calls, excl, inv = [], [], []

    def counting(cmd, *a, **k):
        if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "git":
            calls.append(list(cmd))
        return real_run(cmd, *a, **k)

    def seal(repo_path, *a):
        if fail_lstree and "ls-tree" in a:
            return None
        return real_seal(repo_path, *a)

    def counted_excl(*a, **k):
        excl.append(1)
        return real_excl(*a, **k)

    def counted_inv(*a, **k):
        inv.append(1)
        return real_inv(*a, **k)
    cwd = os.getcwd()
    out = io.StringIO()
    rc = 0
    subprocess.run, mod._seal_git, mod._review_exclusions = counting, seal, counted_excl
    mod._witness_inventory = counted_inv
    try:
        os.chdir(d)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                mod.main(list(argv))
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 1
    finally:
        subprocess.run = real_run
        os.chdir(cwd)
    return rc, out.getvalue(), calls, len(excl), len(inv)


def blob_launches(calls):
    return [c for c in calls if "ls-tree" in c or any(SHA40.match(a) for a in c)]


PHASE = ["phase", "--repo", "api", "--require", "pr-ready"]


def measure():
    d, commits = fixture()
    # --- AC-PF-01: resolving a blob costs one git process per COMMIT, never one per (pair of
    # reviews, path): phase on N reviews over M changed files launches at most commits of them
    # and no git rev-parse <commit>:<path>. The 2.18.0 engine launched ~N*M*2 on this fixture.
    rc, out, calls, n_excl, n_inv = run_inproc(ENG, d, PHASE)
    blob = blob_launches(calls)
    per_path = [c for c in blob if "ls-tree" not in c]
    res["AC-PF-01"] = bool(not BAD and rc == 1 and "PHASE api" in out and not per_path
                           and len(blob) <= commits)
    why["AC-PF-01"] = "rc=%s blob-launches=%d (ceiling %d) per-path=%d git-total=%d bad=%r" % (
        rc, len(blob), commits, len(per_path), len(calls), BAD[:2])
    # --- AC-PF-05: the review footprint (the report set and the ledger names) is walked once per
    # read, not once per pair of reviews: 2.18.0 computed it 8 times on this fixture.
    res["AC-PF-05"] = bool(not BAD and n_excl <= 4)
    why["AC-PF-05"] = "_review_exclusions computed %d times (ceiling 4)" % n_excl
    # --- AC-PF-06: the same commit pair is diffed once per read (the review pair and the run pair
    # of one read share the answer; commits never change). 2.18.0 asked again for every pair.
    diffs_ = [tuple(a for a in c if SHA40.match(a + ":")) for c in calls
              if "diff" in c and "--name-only" in c]
    diffs_ = [t for t in diffs_ if len(t) == 2]
    dup = sorted({t for t in diffs_ if diffs_.count(t) > 1})
    # the phase run alone never repeats a pair on this fixture, so the sharing is also asked
    # directly: the run comparison and the review comparison of ONE pair of commits cost one diff
    # (2.18.0: two), and a repeated review comparison costs none.
    shas = git(d, "rev-list", "HEAD").stdout.split()
    ma, mb = {"commit": shas[3], "src_dirty": {}, "scope": "review"}, {"commit": shas[0], "src_dirty": {}, "scope": "review"}
    pm = load(ENG, "uscha_engine_pf6")
    asked = []
    real_pm = subprocess.run

    def spy(cmd, *a, **k):
        if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "git" and "--name-only" in cmd:
            asked.append(1)
        return real_pm(cmd, *a, **k)
    subprocess.run = spy
    try:
        r1 = pm._src_moved(d, "python", ma, mb)
        r2 = pm._review_moved(d, "python", ma, mb, None)
        r3 = pm._review_moved(d, "python", ma, mb, None)
    finally:
        subprocess.run = real_pm
    res["AC-PF-06"] = bool(not BAD and len(diffs_) >= 2 and not dup and len(asked) == 1
                           and r1 is not None and r2 == r3 and r2)
    why["AC-PF-06"] = "phase pair diffs=%d repeated=%d; one pair asked 3 times launched %d diff(s) (want 1) bad=%r" % (
        len(diffs_), len(dup), len(asked), BAD[:2])
    # --- AC-PF-07: the git toplevel is a constant per read, not one rev-parse per pair of reviews
    # (2.18.0: 8 on this fixture, this engine: 2).
    n_top = len([c for c in calls if "--show-toplevel" in c])
    res["AC-PF-07"] = bool(not BAD and n_top <= PF_TOP_CEIL)
    why["AC-PF-07"] = "rev-parse --show-toplevel launched %d times (ceiling %d)" % (n_top, PF_TOP_CEIL)
    # --- AC-PF-08: the report inventory (which hashes every report file) is read as often as the
    # footprint, never once per pair of reviews.
    res["AC-PF-08"] = bool(not BAD and n_inv <= 4)
    why["AC-PF-08"] = "_witness_inventory computed %d times (ceiling 4)" % n_inv
    # --- AC-PF-04: when git cannot list the tree of a commit the answer falls back to the per-path
    # rev-parse (fail closed, the 2.18.0 behaviour): same output, per-path launches reappear.
    rc4, out4, calls4, _, _ = run_inproc(ENG, d, PHASE, fail_lstree=True)
    per4 = [c for c in blob_launches(calls4) if "ls-tree" not in c]
    res["AC-PF-04"] = bool(not BAD and rc4 == rc and out4 == out and len(per4) > commits)
    why["AC-PF-04"] = "same-output=%s per-path-launches=%d" % (out4 == out, len(per4))
    # --- AC-PF-02: phase / readiness / converged print what the 2.18.0 engine printed, on the
    # clean fixture and on a dirty one (edited, untracked non-ASCII and locally deleted files).
    prev = git_show(PREV_TAG + ":uscha-kit/skills/uscha-devloop/qa_ledger.py")
    if prev is None:
        res["AC-PF-02"] = None
        why["AC-PF-02"] = PREV_TAG + " engine not reachable (no git, or a shallow clone)"
    else:
        old = os.path.join(d, "prev_engine.py")
        write(old, __import__("_legacy_en").to_english(prev))
        diffs = []

        def same_everywhere(tag):
            for argv in (PHASE, ["readiness", "--json"], ["converged", "--repo", "api"]):
                a, b = q(d, *argv, eng=old), q(d, *argv)
                if sig(a) != sig(b):
                    diffs.append(tag + ":" + argv[0])
                if not a.stdout and not a.stderr:
                    diffs.append(tag + ":" + argv[0] + ":empty")
        same_everywhere("clean")
        write(os.path.join(d, "api", "mod_00.py"), "v = 99" + NL)
        write(os.path.join(d, "api", "untracked " + chr(0xf1) + ".py"), "v = 1" + NL)
        os.remove(os.path.join(d, "api", "with space.py"))
        same_everywhere("dirty")
        res["AC-PF-02"] = bool(not diffs and not BAD)
        why["AC-PF-02"] = "differs from %s: %r bad=%r" % (PREV_TAG, diffs, BAD[:2])
    # --- AC-PF-03: _stamp_blob answers exactly what git rev-parse <commit>:<path> answers --
    # every path of every commit of the fixture, a path that never existed, a non-ASCII and a
    # spaced name, and a submodule gitlink (mode 160000).
    git(d, "reset", "-q", "--hard")
    git(d, "update-index", "--add", "--cacheinfo",
        "160000,%s,api/vendored" % git(d, "rev-parse", "HEAD").stdout.strip())
    git(d, "commit", "-qm", "gitlink")
    mod = load(ENG, "uscha_engine_pf3")
    mism, checked = [], 0
    for c in git(d, "rev-list", "HEAD").stdout.split():
        listed = git(d, "ls-tree", "-r", "--name-only", "--full-tree", c).stdout.splitlines()
        for pth in listed + ["api/never-existed.py", "api/gone.py", "api/with space.py"]:
            r = subprocess.run(["git", "rev-parse", "%s:%s" % (c, pth)], cwd=d,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               encoding="utf-8", errors="replace", env=ENV)
            want = r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else "deleted"
            got = mod._stamp_blob(d, {"commit": c, "src_dirty": {}}, pth)
            checked += 1
            if got != want:
                mism.append((c[:8], pth, got, want))
    res["AC-PF-03"] = bool(not BAD and not mism and checked > 100)
    why["AC-PF-03"] = "checked=%d mismatches=%r bad=%r" % (checked, mism[:2], BAD[:2])


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".perf-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
