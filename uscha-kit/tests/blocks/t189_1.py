import contextlib, glob, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_q, qf_norm, findings_file
root = os.path.dirname(kit)
SKILL = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(SKILL, "qa_ledger.py")
IMPL = os.path.join(SKILL, "_qa_ledger_impl.py")
PREV_TAG = "v2.19.0"
NL = chr(10)
SQ = chr(39)
TOOLS = ["code-review", "judgment-day", "improve"]
TMPS, res, why, BAD = [], {}, {}, []
HOME_ISO = tempfile.mkdtemp(prefix="uscha-pf5-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS"):
    ENV.pop(_k, None)


def suite_xml(n):
    return ("<testsuite tests=" + SQ + str(n) + SQ + " failures=" + SQ + "0" + SQ + " errors=" + SQ + "0" + SQ + ">"
            + "".join("<testcase classname=" + SQ + "t" + SQ + " name=" + SQ + "test_AC_%02d_x" % (i + 1) + SQ + "/>"
                      for i in range(n)) + "</testsuite>")


PRUNED = {"node_modules", "vendor", "venv", ".venv", "__pycache__", ".gradle", ".mvn", ".tox", ".git"}
REPORT_DIR = {"maven": "target/surefire-reports", "gradle": "build/test-results/test"}
CMDS = (["phase", "--repo", "app", "--require", "pr-ready"], ["readiness", "--json"],
        ["dashboard", "--json"], ["converged", "--repo", "app"])


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def git(d, *argv):
    p = subprocess.run(["git"] + list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, encoding="utf-8", errors="replace", env=ENV)
    if p.returncode != 0:
        BAD.append("git %s rc=%s" % (" ".join(argv[:2]), p.returncode))
    return p


q = lambda d, *argv, **kw: run_q(d, *argv, eng=kw.get('eng', ENG), env=ENV)


def mask(text):
    # the dashboard stamps the second it was produced: the one clock in these outputs
    return re.sub("(?s)" + chr(34) + "generated" + chr(34) + ": " + chr(34) + ".*?" + chr(34),
                  "GENERATED", qf_norm(text), count=1)     # 2.25.0 (ADR-070): minus the floor's own additions


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def scans(fn, *a, **k):
    """(result, os.scandir calls made while fn ran): glob and os.walk both list through it"""
    real, n = os.scandir, [0]

    def counting(*aa, **kk):
        n[0] += 1
        return real(*aa, **kk)
    os.scandir = counting
    try:
        out = fn(*a, **k)
    finally:
        os.scandir = real
    return out, n[0]


def touch(path, body=None):
    write(path, body if body is not None else suite_xml(1))


def shape(base):
    """a repo tree with the cases glob has an opinion about: hidden directories, a file called
    target, a directory called like a report, an upper-case extension, a nested target, a
    report below node_modules, a gradle test-results tree inside another, a symlinked module"""
    for m in "abc":
        touch(base + "/%s/target/surefire-reports/TEST-%s.xml" % (m, m))
        touch(base + "/%s/target/failsafe-reports/TEST-%s-it.xml" % (m, m))
        touch(base + "/%s/target/surefire-reports/other.xml" % m)
        touch(base + "/%s/src/main/java/p/X.java" % m, "x")
    touch(base + "/a/target/classes/x/target/surefire-reports/TEST-nested.xml")
    touch(base + "/.hidden/target/surefire-reports/TEST-hid.xml")
    touch(base + "/b/.git/target/surefire-reports/TEST-hid2.xml")
    touch(base + "/c/target/surefire-reports/TEST-lower.XML")
    touch(base + "/c/target/surefire-reports/.TEST-dot.xml")
    os.makedirs(base + "/c/target/surefire-reports/TEST-adir.xml")
    touch(base + "/d/target", "a file called target")
    touch(base + "/target/surefire-reports/TEST-root.xml")
    touch(base + "/e/Target/surefire-reports/TEST-capT.xml")
    touch(base + "/e/target2/surefire-reports/TEST-no.xml")
    for m in "gh":
        touch(base + "/%s/build/test-results/test/TEST-%s.xml" % (m, m))
        touch(base + "/%s/build/test-results/test/sub/deep/TEST-%s-deep.xml" % (m, m))
        touch(base + "/%s/build/test-results/TEST-%s-top.xml" % (m, m))
        touch(base + "/%s/build/test-results/.hid/TEST-%s-hid.xml" % (m, m))
    touch(base + "/g/build/test-results/x/build/test-results/TEST-dup.xml")
    touch(base + "/.dot/build/test-results/test/TEST-dothid.xml")
    touch(base + "/i/Build/Test-Results/t/TEST-case.xml")
    for i in range(12):
        for j in range(4):
            touch(base + "/node_modules/p%d/l%d/n/f.js" % (i, j), "x")
    touch(base + "/vendor/y/target/surefire-reports/TEST-vendor.xml")
    touch(base + "/venv/lib/build/test-results/TEST-venv.xml")
    os.makedirs(base + "/n/target/surefire-reports/x")
    touch(base + "/n/target/surefire-reports/TEST-n.xml")
    os.makedirs(base + "/n/" + chr(0x131) + "nfo")
    os.makedirs(base + "/n/t" + chr(0xe4) + "rget")
    touch(base + "/node_modules/p3/target/surefire-reports/TEST-nm.xml")
    touch(base + "/node_modules/p4/build/test-results/TEST-nmg.xml")
    try:
        os.symlink(base + "/a", base + "/linked-a", target_is_directory=True)
    except (OSError, NotImplementedError, AttributeError):
        pass


def reference(r, rtype):
    """the 2.19.0 selection, verbatim: the globs the engine used before the single walk"""
    if rtype == "maven":
        pats = [os.path.join(r, "**", "target", "surefire-reports", "TEST-*.xml"),
                os.path.join(r, "**", "target", "failsafe-reports", "TEST-*.xml")]
        return sorted({f for p in pats for f in glob.glob(p, recursive=True)})
    return sorted(set(glob.glob(os.path.join(r, "**", "build", "test-results", "**", "TEST-*.xml"),
                                recursive=True)))


def expected(r, rtype):
    """the glob selection minus the trees the engine no longer enters (2.19.1)"""
    out = []
    for f in reference(r, rtype):
        try:
            parts = set(os.path.relpath(f, r).split(os.sep))
        except ValueError:
            parts = set()
        if not (parts & PRUNED):
            out.append(f)
    return out


def runner_src(rtype, n):
    rd = REPORT_DIR[rtype]
    return NL.join(["import os", "os.makedirs(%r, exist_ok=True)" % rd,
                    "open(os.path.join(%r, %r), %r).write(%r + chr(10))" % (rd, "TEST-x.xml", "w", suite_xml(n))]) + NL


def app_fixture(rtype, big):
    d = tempfile.mkdtemp(prefix="uscha-pf5-")
    TMPS.append(d)
    write(os.path.join(d, "app", "run_tests.py"), runner_src(rtype, 2))
    write(os.path.join(d, "app", "src", "M.java"), "class M {}" + NL)
    conf = {"defaults": {"acceptance_file": "ACCEPTANCE.md", "qa_tools_order": TOOLS, "qa_tools_external": TOOLS,
                         "test_command_" + rtype: [sys.executable.replace(chr(92), "/"), "run_tests.py"]},
            "repos": [{"name": "app", "path": "app", "type": rtype}], "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), json.dumps(conf, indent=2) + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL + NL + "- [ ] AC-01 - x" + NL + "- [ ] AC-02 - y" + NL)
    write(os.path.join(d, ".gitignore"), "target/" + NL + "build/" + NL + "node_modules/" + NL + "__pycache__/" + NL)
    for i in range(big):
        for j in range(4):
            write(os.path.join(d, "app", "node_modules", "p%d" % i, "l%d" % j, "n", "f.js"), "x")
    for argv in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                 ["add", "-A"], ["commit", "-qm", "base"]):
        git(d, *argv)
    q(d, "init", "--config", "uscha.config.json")
    for argv in (["test-run", "--repo", "app"], ["snapshot", "--repo", "app", "--phase", "post"]):
        p = q(d, *argv)
        if p.returncode != 0:
            BAD.append("%s rc=%s %s" % (argv[0], p.returncode, p.stderr[-120:]))
    for t in TOOLS:
        try:
            rv = json.loads(q(d, "review-start", "--repo", "app", "--tool", t, "--iteration", "1",
                              "--json").stdout)["id"]
        except (ValueError, KeyError):
            BAD.append("review-start " + t)
            continue
        p = q(d, "log-step", "--repo", "app", "--tool", t, "--iteration", "1", "--reported", "0", "--gated-reported", "0",
              "--files-changed", "0", "--tests-passed", "true", "--review", rv, "--findings", findings_file(d, t, rv))
        if p.returncode != 0:
            BAD.append("log-step rc=%s %s" % (p.returncode, p.stderr[-120:]))
    # ADR-073 amendment D: a lint-capable repo needs a witnessed static run to reach the completion floor
    from _witness import static_complete
    static_complete(ENG, d, "QA-LEDGER.json", "app")
    return d


def inproc(mod, d, argv):
    """(rc, stdout, os.scandir calls) of the engine main(), in this process"""
    cwd, out, rc = os.getcwd(), io.StringIO(), 0
    real, n = os.scandir, [0]

    def counting(*aa, **kk):
        n[0] += 1
        return real(*aa, **kk)
    os.scandir = counting
    try:
        os.chdir(d)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                mod.main(list(argv))
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 1
    finally:
        os.scandir = real
        os.chdir(cwd)
    return rc, out.getvalue(), n[0]


def dirs_under(path):
    """how many directories a recursive star walks under path: counted by glob, independently"""
    return len(glob.glob(os.path.join(path, "**", ""), recursive=True))


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def measure():
    mod = load(IMPL, "uscha_engine_pf5")
    base = tempfile.mkdtemp(prefix="uscha-pf5-tree-")
    TMPS.append(base)
    tree = os.path.join(base, "repo")
    shape(tree)
    shape(os.path.join(base, "rep"))
    # --- AC-PF-23: the single walk returns EXACTLY what the globs returned, for maven and gradle, over
    # a tree full of cases glob has an opinion about, and over every way to spell the root
    diffs = []
    spellings = {"abs": tree, "fwd": tree.replace(chr(92), "/"), "slash": tree + os.sep,
                 "dot": tree.replace(chr(92), "/") + "/./",
                 "magic": os.path.join(base, "re[po]"), "missing": os.path.join(base, "nope"),
                 "file": os.path.join(base, "repo", "d", "target")}
    counts = {}
    for rtype in ("maven", "gradle"):
        for nm, r in spellings.items():
            want, got = expected(r, rtype), mod._junit_files_for(r, rtype)
            counts[rtype + "/" + nm] = len(want)
            if want != got:
                diffs.append("%s/%s" % (rtype, nm))
        cwd = os.getcwd()
        os.chdir(tree)
        try:
            for r in (".", "", "./", ".//", "." + os.sep):
                if expected(r, rtype) != mod._junit_files_for(r, rtype):
                    diffs.append("%s/rel %r" % (rtype, r))
        finally:
            os.chdir(cwd)
    # a directory that cannot be opened, or whose read breaks part-way: glob still asks lexists for the
    # literal components of every directory it reached, so the walker must not trust a broken listing
    real_scandir = os.scandir

    def breaking(target, keep):
        want_path = os.path.normcase(os.path.abspath(target))

        def sc(path="."):
            if os.path.normcase(os.path.abspath(path)) != want_path:
                return real_scandir(path)
            if keep < 0:
                raise PermissionError(13, "injected: cannot open")
            inner = real_scandir(path)

            class Broken(object):
                taken = 0

                def __enter__(self_):
                    self_.it = inner.__enter__()
                    return self_

                def __exit__(self_, *a):
                    return inner.__exit__(*a)

                def __iter__(self_):
                    return self_

                def __next__(self_):
                    if self_.taken >= keep:
                        raise OSError(5, "injected: read broke")
                    self_.taken += 1
                    return next(self_.it)
            return Broken()
        return sc
    n_broken = 0
    for rtype in ("maven", "gradle"):
        for sub in ((), ("a",), ("a", "target"), ("g", "build", "test-results")):
            for keep in (-1, 0, 1, 3):
                os.scandir = breaking(os.path.join(tree, *sub), keep)
                try:
                    if expected(tree, rtype) != mod._junit_files_for(tree, rtype):
                        diffs.append("%s/broken %s keep=%d" % (rtype, "/".join(sub) or ".", keep))
                finally:
                    os.scandir = real_scandir
                n_broken += 1
    # the pruning must be visible in this tree: glob finds reports below the pruned trees, the engine does not
    ref_all = reference(tree, "maven") + reference(tree, "gradle")
    got_all = mod._junit_files_for(tree, "maven") + mod._junit_files_for(tree, "gradle")
    below = [f for f in ref_all if set(os.path.relpath(f, tree).split(os.sep)) & PRUNED]
    informative = bool(counts["maven/abs"] >= 10 and counts["gradle/abs"] >= 6 and counts["maven/magic"] >= 10
                       and len(below) >= 4 and not [f for f in got_all if f in below])
    res["AC-PF-23"] = bool(not diffs and informative)
    why["AC-PF-23"] = "differs from the glob selection minus the pruned trees (%d broken-listing cases): %r informative=%s counts=%r" % (
        n_broken, diffs[:4], informative, counts)
    # --- AC-PF-24: maven lists every directory once, not once per pattern. D is what a recursive star
    # walks; K the report directories read for their names
    D = dirs_under(tree)
    want_m, n_old_m = scans(reference, tree, "maven")
    want_m = [f for f in want_m if f in set(expected(tree, "maven"))]
    got_m, n_new_m = scans(mod._junit_files_for, tree, "maven")
    K = len({os.path.dirname(f) for f in want_m})
    want_g, n_old_g = scans(reference, tree, "gradle")
    want_g = [f for f in want_g if f in set(expected(tree, "gradle"))]
    got_g, n_new_g = scans(mod._junit_files_for, tree, "gradle")
    res["AC-PF-24"] = bool(got_m == want_m and got_g == want_g and n_new_m <= D + K and n_new_g <= n_old_g
                           and n_old_m >= 2 * D - 2)
    why["AC-PF-24"] = "maven listings %d (ceiling dirs %d + report dirs %d; 2.19.0 globs: %d), gradle %d (2.19.0 globs: %d)" % (
        n_new_m, D, K, n_old_m, n_new_g, n_old_g)
    # --- AC-PF-25: one command walks the report trees a bounded number of times: junit once, the two
    # coverage globs of maven and gradle once, whatever the number of gates asking. The memo switched
    # off prints the same bytes.
    per, outs, bad25 = {}, {}, []
    for rtype in ("maven", "gradle"):
        d = app_fixture(rtype, 30)
        Dapp = dirs_under(os.path.join(d, "app"))
        m = load(IMPL, "uscha_engine_pf5_" + rtype)
        for argv in CMDS:
            rc, out, n = inproc(m, d, argv)
            per[(rtype, argv[0])] = (n, 3 * Dapp + 60)
            outs[(rtype, argv[0])] = (rc, mask(out))
        m_off = load(IMPL, "uscha_engine_pf5_off_" + rtype)
        m_off._scope_memo = lambda key, compute, clone, keep_none=True: compute()
        for argv in CMDS:
            rc, out, n = inproc(m_off, d, argv)
            if (rc, mask(out)) != outs[(rtype, argv[0])] or not out:
                bad25.append("memo off differs: %s %s" % (rtype, argv[0]))
    over = [(k, v) for k, v in per.items() if v[0] > v[1]]
    res["AC-PF-25"] = bool(not over and not bad25 and not BAD)
    why["AC-PF-25"] = "listings over the ceiling (3 walks + 60): %r %r bad=%r" % (over[:4], bad25[:2], BAD[:2])
    # --- AC-PF-26: the memo hands out copies, keeps nothing outside a scope, fresh reads the disk and
    # a write ends it
    d = app_fixture("maven", 12)
    m = load(IMPL, "uscha_engine_pf5_scope")
    app = os.path.join(d, "app")
    p26 = []
    m._GIT_READS = None
    a, n1 = scans(m._witness_inventory, app, "maven")
    b, n2 = scans(m._witness_inventory, app, "maven")
    if not (n1 > 0 and n2 == n1 and a == b):
        p26.append("kept outside a scope (%d then %d listings)" % (n1, n2))
    m._GIT_READS = {}
    try:
        a, n1 = scans(m._witness_inventory, app, "maven")
        b, n2 = scans(m._witness_inventory, app, "maven")
        if not (n1 > 0 and n2 == 0 and a == b and a):
            p26.append("inventory not kept inside a scope (%d then %d listings)" % (n1, n2))
        cov1, nc1 = scans(m.coverage, app, "maven")
        cov2, nc2 = scans(m.coverage, app, "maven")
        if not (nc2 == 0 and cov1 == cov2):
            p26.append("coverage not kept (%d then %d listings)" % (nc1, nc2))
        lst, _n = scans(m._junit_files_for, app, "maven")
        lst.append("poison")
        cov2["poison"] = 1
        inv_copy = m._witness_inventory(app, "maven")
        inv_copy["poison"] = 1
        if ("poison" in m._junit_files_for(app, "maven") or "poison" in m.coverage(app, "maven")
                or "poison" in m._witness_inventory(app, "maven")):
            p26.append("a caller changed what the next caller got")
        # a report rewritten after the first read: the scoped read is ONE snapshot, fresh is the disk
        old_inv = m._witness_inventory(app, "maven")
        write(os.path.join(app, "target", "surefire-reports", "TEST-x.xml"), suite_xml(3) + NL)
        fresh_inv = m._witness_inventory(app, "maven", fresh=True)
        still = m._witness_inventory(app, "maven")
        if not (fresh_inv != old_inv and still == old_inv and m._NO_MEMO[0] == 0):
            p26.append("fresh did not read the disk, or kept it (differs=%s scoped-unchanged=%s)" % (
                fresh_inv != old_inv, still == old_inv))
    except (AttributeError, TypeError) as exc:
        p26.append("the memo is not there: %s" % exc)
    finally:
        m._GIT_READS = None
    # _save empties the scope: the next read walks again (the lock is never taken INSIDE a scope)
    lock_target = os.path.join(d, "scope-probe.json")
    try:
        with m._ledger_lock(lock_target, "scope-probe"):
            m._GIT_READS = {}
            m._witness_inventory(app, "maven")
            m._save(lock_target, {"x": 1})
            _x, n3 = scans(m._witness_inventory, app, "maven")
            if n3 == 0:
                p26.append("_save left the scope")
    finally:
        m._GIT_READS = None
    # across commands in one process: read, rewrite the reports through test-run, read again
    m2 = load(IMPL, "uscha_engine_pf5_cmds")
    r1 = inproc(m2, d, ["readiness", "--json"])
    write(os.path.join(app, "run_tests.py"), runner_src("maven", 5))
    rt = inproc(m2, d, ["test-run", "--repo", "app"])
    r2 = inproc(m2, d, ["readiness", "--json"])
    f2 = q(d, "readiness", "--json")
    if not (r1[1] and r2[1] != r1[1] and mask(r2[1]) == mask(f2.stdout) and rt[0] == 0):
        p26.append("a later command read a stale report set (changed=%s same-as-fresh=%s test-run rc=%s)" % (
            r2[1] != r1[1], mask(r2[1]) == mask(f2.stdout), rt[0]))
    res["AC-PF-26"] = bool(not p26 and not BAD)
    why["AC-PF-26"] = "; ".join(p26) or ("bad=%r" % BAD[:2])
    # --- AC-PF-27: the same bytes as v2.19.0 on all four read-only commands, maven and gradle, clean
    # and dirty. UNMEASURED without the tag in git.
    shim = git_show(PREV_TAG + ":uscha-kit/skills/uscha-devloop/qa_ledger.py")
    body = git_show(PREV_TAG + ":uscha-kit/skills/uscha-devloop/_qa_ledger_impl.py")
    if shim is None or body is None:
        res["AC-PF-27"] = None
        why["AC-PF-27"] = PREV_TAG + " engine not reachable (no git, or a shallow clone)"
    else:
        prev_dir = tempfile.mkdtemp(prefix="uscha-pf5-prev-")
        TMPS.append(prev_dir)
        write(os.path.join(prev_dir, "qa_ledger.py"), shim)
        write(os.path.join(prev_dir, "_qa_ledger_impl.py"), __import__("_legacy_en").to_english(body))
        old = os.path.join(prev_dir, "qa_ledger.py")
        p27 = []
        for rtype in ("maven", "gradle"):
            d = app_fixture(rtype, 6)
            for tag in ("clean", "dirty"):
                if tag == "dirty":
                    write(os.path.join(d, "app", "src", "M.java"), "class M { int v; }" + NL)
                    # ADR-073 amendment D: the static run is bound to its tree like the test-run; re-witness it on the
                    # dirty tree so the new engine's extra gate reads the same as the old engine's
                    from _witness import static_complete
                    static_complete(ENG, d, "QA-LEDGER.json", "app")
                for argv in CMDS:
                    a, b = q(d, *argv, eng=old), q(d, *argv)
                    if (a.returncode, mask(a.stdout), a.stderr) != (b.returncode, mask(b.stdout), b.stderr) or not a.stdout:
                        p27.append("%s/%s/%s" % (rtype, tag, argv[0]))
        res["AC-PF-27"] = bool(not p27 and not BAD)
        why["AC-PF-27"] = "differs from %s: %r bad=%r" % (PREV_TAG, p27, BAD[:2])


def pruning_cases():
    """AC-PF-28: the walks do not enter the pruned trees, and every other discovery path agrees"""
    mod = load(IMPL, "uscha_engine_pf5_prune")
    base = tempfile.mkdtemp(prefix="uscha-pf5-prune-")
    TMPS.append(base)
    tree = os.path.join(base, "repo")
    shape(tree)
    D = dirs_under(tree)
    P = sum(dirs_under(os.path.join(tree, n)) for n in ("node_modules", "vendor", "venv"))
    _w, n_ref_m = scans(reference, tree, "maven")
    _g, n_ref_g = scans(reference, tree, "gradle")
    got_m, n_m = scans(mod._junit_files_for, tree, "maven")
    got_g, n_g = scans(mod._junit_files_for, tree, "gradle")
    K = len({os.path.dirname(f) for f in got_m})
    p28 = []
    if not (n_m <= D - P + K and n_g <= n_ref_g - P + 2):
        p28.append("listings: maven %d (ceiling %d), gradle %d (ceiling %d; unpruned globs %d)" % (
            n_m, D - P + K, n_g, n_ref_g - P + 2, n_ref_g))
    # the test counts and the coverage readings leave the same trees alone
    t2 = os.path.join(base, "second")
    touch(t2 + "/a/target/surefire-reports/TEST-a.xml", suite_xml(1))
    touch(t2 + "/node_modules/x/target/surefire-reports/TEST-n.xml", suite_xml(2))
    touch(t2 + "/vendor/y/build/test-results/TEST-v.xml", suite_xml(4))
    touch(t2 + "/node_modules/x/target/site/jacoco/jacoco.xml", "<report name=" + SQ + "r" + SQ + "/>")
    touch(t2 + "/node_modules/x/coverage/lcov.info", "LF:3" + NL + "LH:2" + NL)
    touch(t2 + "/a/coverage/lcov.info", "LF:3" + NL + "LH:2" + NL)
    got = {"maven tests": mod.maven_test_count(t2)["total"], "gradle tests": mod.gradle_test_count(t2)["total"],
           "jacoco reports": mod.coverage(t2, "maven")["reports"], "lcov reports": mod.coverage(t2, "node")["reports"]}
    if got["maven tests"] != 1 or got["gradle tests"] != 0 or got["jacoco reports"]             or [os.path.basename(os.path.dirname(os.path.dirname(f))) for f in got["lcov reports"]] != ["a"]:
        p28.append("a pruned tree was read: %r" % got)
    # a repo ROOT under a pruned name: only what is below the root is tested, absolute and relative
    rooted = os.path.join(base, "node_modules", "proj")
    touch(rooted + "/m/target/surefire-reports/TEST-r.xml", suite_xml(2))
    touch(rooted + "/m/coverage/lcov.info", "LF:3" + NL + "LH:2" + NL)
    cwd0 = os.getcwd()
    try:
        os.chdir(os.path.join(base, "node_modules"))
        for label, r in (("absolute", rooted), ("relative", "proj")):
            c = (len(mod._junit_files_for(r, "maven")), mod.maven_test_count(r)["total"],
                 len(mod.coverage(r, "node")["reports"]))
            if c != (1, 2, 1):
                p28.append("root under a pruned name, %s: files/tests/lcov %r (want 1, 2, 1)" % (label, c))
    finally:
        os.chdir(cwd0)
    res["AC-PF-28"] = not p28
    why["AC-PF-28"] = "; ".join(p28)
    # AC-PF-29: the one documented difference from v2.19.0: a report inside a pruned tree is no longer
    # found; everything else is. UNMEASURED without the tag.
    body = git_show(PREV_TAG + ":uscha-kit/skills/uscha-devloop/_qa_ledger_impl.py")
    if body is None:
        res["AC-PF-29"] = None
        why["AC-PF-29"] = PREV_TAG + " engine not reachable (no git, or a shallow clone)"
        return
    prev_dir = tempfile.mkdtemp(prefix="uscha-pf5-prev2-")
    TMPS.append(prev_dir)
    write(os.path.join(prev_dir, "_qa_ledger_impl.py"), __import__("_legacy_en").to_english(body))
    old = load(os.path.join(prev_dir, "_qa_ledger_impl.py"), "uscha_engine_pf5_v2190")
    p29 = []
    for rtype in ("maven", "gradle"):
        was, now = old._junit_files_for(tree, rtype), mod._junit_files_for(tree, rtype)
        gone = [f for f in was if f not in now]
        outside = [f for f in was if not (set(os.path.relpath(f, tree).split(os.sep)) & PRUNED)]
        if not gone or now != outside or any(f not in was for f in now):
            p29.append("%s: gone=%d outside-equal=%s" % (rtype, len(gone), now == outside))
    res["AC-PF-29"] = not p29
    why["AC-PF-29"] = "; ".join(p29) or "ok"


try:
    measure()
    pruning_cases()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".perf-walk-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
