import ast, builtins, contextlib, importlib.util, io, json, os, random, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_q, qf_norm, findings_file
root = os.path.dirname(kit)
SKILL = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(SKILL, "qa_ledger.py")
IMPL = os.path.join(SKILL, "_qa_ledger_impl.py")
PREV_TAG = "v2.20.0"
NL = chr(10)
SQ = chr(39)
TOOLS = ["code-review", "judgment-day", "improve"]
TMPS, res, why, BAD = [], {}, {}, []
HOME_ISO = tempfile.mkdtemp(prefix="uscha-pf6-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS"):
    ENV.pop(_k, None)
NEW4 = ("check-terminado", "pr-gate", "summary", "top")


def suite_xml(n):
    return ("<testsuite tests=" + SQ + str(n) + SQ + " failures=" + SQ + "0" + SQ + " errors=" + SQ + "0" + SQ + ">"
            + "".join("<testcase classname=" + SQ + "t" + SQ + " name=" + SQ + "test_AC_%02d_x" % (i + 1) + SQ + "/>"
                      for i in range(n)) + "</testsuite>")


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


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def mask(text):
    # the dashboard and top stamp the second they were produced: the one clock in these outputs
    text = re.sub(chr(34) + "(generated|generated_at)" + chr(34) + ": " + chr(34) + ".*?" + chr(34),
                  "GENERATED", qf_norm(text))     # 2.25.0 (ADR-070): minus the floor's own additions
    # and top no longer carries the two always-zero counts 2.21.0 removed from its contract
    return re.sub(chr(10) + r"\s*" + chr(34) + "(traced|tagged)" + chr(34) + ": 0,", "", text)


def fixture(big):
    """a maven repo with a recorded test-run, a snapshot and one clean review step per QA tool, whose
    app/ carries a dependency tree: every gate has evidence to read, so every command walks it"""
    d = tempfile.mkdtemp(prefix="uscha-pf6-")
    TMPS.append(d)
    rd = "target/surefire-reports"
    runner = NL.join(["import os", "os.makedirs(" + repr(rd) + ", exist_ok=True)",
                      "open(os.path.join(" + repr(rd) + ", " + repr("TEST-x.xml") + "), "
                      + repr("w") + ").write(" + repr(suite_xml(2)) + " + chr(10))"]) + NL
    write(os.path.join(d, "app", "run_tests.py"), runner)
    write(os.path.join(d, "app", "src", "M.java"), "class M {}" + NL)
    conf = {"defaults": {"acceptance_file": "ACCEPTANCE.md", "qa_tools_order": TOOLS, "qa_tools_external": TOOLS,
                         "test_command_maven": [sys.executable.replace(chr(92), "/"), "run_tests.py"]},
            "repos": [{"name": "app", "path": "app", "type": "maven"}], "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), json.dumps(conf, indent=2) + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL + NL + "- [ ] AC-01 - x" + NL + "- [ ] AC-02 - y" + NL)
    write(os.path.join(d, ".gitignore"), "target/" + NL + "node_modules/" + NL + "__pycache__/" + NL)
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
    """(rc, stdout, stderr, git processes, os.scandir calls) of the engine main(), in this process"""
    cwd, out, err, rc = os.getcwd(), io.StringIO(), io.StringIO(), 0
    real_run, real_scan, n, g = subprocess.run, os.scandir, [0], [0]

    def counting_scan(*aa, **kk):
        n[0] += 1
        return real_scan(*aa, **kk)

    def counting_run(cmd, *a, **k):
        if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "git":
            g[0] += 1
        return real_run(cmd, *a, **k)
    os.scandir, subprocess.run = counting_scan, counting_run
    try:
        os.chdir(d)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                mod.main(list(argv))
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else 1
    finally:
        os.scandir, subprocess.run = real_scan, real_run
        os.chdir(cwd)
    return rc, out.getvalue(), err.getvalue(), g[0], n[0]


def cmds(d):
    return (("check-terminado", ["check-terminado", "--json"]), ("pr-gate", ["pr-gate", "--cwd", d]),
            ("summary", ["summary", "--json"]), ("top", ["top", "--json"]))


def old_scope(mod):
    """the 2.20.0 set: only the commands the memo scope covered before this release"""
    return lambda: (mod.cmd_phase, mod.cmd_converged, mod.cmd_dashboard)


def reach(src_tree, start):
    """the module-level functions a function can call, transitively (by name)"""
    defs = {n.name: n for n in src_tree.body if isinstance(n, ast.FunctionDef)}
    seen, todo = set(), [start]
    while todo:
        nm = todo.pop()
        if nm in seen or nm not in defs:
            continue
        seen.add(nm)
        for node in ast.walk(defs[nm]):
            if isinstance(node, ast.Name) and node.id in defs:
                todo.append(node.id)
    return seen


def commands_part():
    mod = load(IMPL, "uscha_engine_pf6")
    d = fixture(12)
    BASE = len(BAD)
    ok_fix = not BAD
    # --- AC-PF-30: the new commands open the scope, the writers do not, and none of the four can reach
    # a save or the lock (the scope is read-only by construction: _ledger_lock refuses inside one)
    tree = ast.parse(io.open(IMPL, encoding="utf-8").read())
    p30 = []
    for fn in ("cmd_check_terminado", "cmd_pr_gate", "cmd_summary", "cmd_top"):
        hit = sorted(reach(tree, fn) & {"_save", "_ledger_lock"})
        if hit:
            p30.append("%s reaches %s" % (fn, ",".join(hit)))
    names = set(f.__name__ for f in mod._read_scope_funcs())
    for fn in ("cmd_phase", "cmd_converged", "cmd_dashboard", "cmd_check_terminado", "cmd_pr_gate",
               "cmd_summary", "cmd_top"):
        if fn not in names:
            p30.append(fn + " is outside the scope")
    for fn in names:
        cname = fn[4:].replace("_", "-")
        if cname in mod._SHORT_WRITERS or cname in mod._LONG_WRITERS:
            p30.append(fn + " is a writer")
    seen = {}

    def probe(label):
        def f(args):
            seen[label] = getattr(mod, "_GIT_READS", None) is not None
        return f
    table = (("check-terminado", ["check-terminado", "--json"], "cmd_check_terminado"),
             ("pr-gate", ["pr-gate", "--cwd", d], "cmd_pr_gate"), ("summary", ["summary", "--json"], "cmd_summary"),
             ("top", ["top", "--json"], "cmd_top"),
             ("snapshot", ["snapshot", "--repo", "app", "--phase", "post"], "cmd_snapshot"),
             ("readiness-record", ["readiness", "--json", "--record"], "cmd_readiness"),
             ("test-run", ["test-run", "--repo", "app"], "cmd_test_run"))
    real = {t[2]: getattr(mod, t[2]) for t in table}
    cwd = os.getcwd()
    try:
        os.chdir(d)
        for label, argv, fname in table:
            setattr(mod, fname, probe(label))
            try:
                mod.main(list(argv))
            except SystemExit:
                pass
            setattr(mod, fname, real[fname])
            if getattr(mod, "_GIT_READS", None) is not None:
                p30.append(label + ": scope left open")
    finally:
        os.chdir(cwd)
        for k, v in real.items():
            setattr(mod, k, v)
    for label in NEW4:
        if seen.get(label) is not True:
            p30.append(label + ": scope not open")
    for label in ("snapshot", "readiness-record", "test-run"):
        if seen.get(label) is not False:
            p30.append(label + ": scope open for a writer")
    res["AC-PF-30"] = bool(ok_fix and not p30)
    why["AC-PF-30"] = "; ".join(p30) or "ok bad=%r" % BAD[:2]
    # --- AC-PF-31 / 32: counts, and the same bytes with the scope off (the 2.20.0 behavior, in-process)
    counts, diffs, rows = {}, [], []
    for tag in ("clean", "dirty"):
        if tag == "dirty":
            write(os.path.join(d, "app", "src", "M.java"), "class M { int x; }" + NL)
        for name, argv in cmds(d):
            m_old = load(IMPL, "uscha_engine_pf6_old")
            m_old._read_scope_funcs = old_scope(m_old)
            a = inproc(m_old, d, argv)
            b = inproc(mod, d, argv)
            counts[(tag, name)] = (a[3], b[3], a[4], b[4])
            rows.append("%s/%s git %d->%d scan %d->%d" % (tag, name, a[3], b[3], a[4], b[4]))
            if (a[0], mask(a[1]), a[2]) != (b[0], mask(b[1]), b[2]) or not a[1]:
                diffs.append("%s/%s rc %s/%s" % (tag, name, a[0], b[0]))
    p31 = []
    for (tag, name), (g0, g1, s0, s1) in sorted(counts.items()):
        # summary reads no git and lists no directory: it joins the scope for consistency and may not cost more
        if g1 > g0 or s1 > s0 or (name != "summary" and g1 == g0 and s1 == s0):
            p31.append("%s/%s not cheaper" % (tag, name))
    res["AC-PF-31"] = bool(ok_fix and len(BAD) == BASE and not p31)
    why["AC-PF-31"] = "; ".join(p31 + rows) if p31 else "ok " + "; ".join(rows)
    res["AC-PF-32"] = bool(ok_fix and len(BAD) == BASE and not diffs)
    why["AC-PF-32"] = "differs with the scope off: %r bad=%r" % (diffs, BAD[:2])
    # --- AC-PF-33: against the 2.20.0 engine itself, in a child process, clean and dirty
    prev = git_show(PREV_TAG + ":uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py")
    if prev is None:
        res["AC-PF-33"] = None
        why["AC-PF-33"] = PREV_TAG + " engine not reachable (no git, or a shallow clone)"
    else:
        eng_dir = os.path.join(d, "prev_engine")
        shim = io.open(ENG, encoding="utf-8").read()
        write(os.path.join(eng_dir, "qa_ledger.py"), shim)
        write(os.path.join(eng_dir, "_qa_ledger_impl.py"), prev)
        old_eng = os.path.join(eng_dir, "qa_ledger.py")
        d33 = []
        for tag in ("dirty", "clean"):
            if tag == "clean":
                git(d, "checkout", "-q", "--", "app/src/M.java")
            for name, argv in cmds(d):
                a, b = q(d, *argv, eng=old_eng), q(d, *argv)
                if (a.returncode, mask(a.stdout), a.stderr) != (b.returncode, mask(b.stdout), b.stderr) or not a.stdout:
                    d33.append(tag + ":" + name)
        res["AC-PF-33"] = bool(len(BAD) == BASE and not d33)
        why["AC-PF-33"] = "differs from %s: %r bad=%r" % (PREV_TAG, d33, BAD[:2])


class Wit(object):
    def __init__(self):
        self.calls = 0

    def rnow(self):
        return {"now": 1}

    def between(self, a, b):
        self.calls += 1
        if not isinstance(a, dict) or a.get("mv") is None:
            return None
        return list(a["mv"])

    def since(self, step, now, first=False):
        # ADR-083: these steps cite no review that carries a marked `floor_tree`, so the engine answers with `between` (decision 4)
        return self.between(step["reviewed"].get("tree"), now)

    def deferred_now(self):
        return None

    def defers_now(self):
        return (set(), [])

    def confirmed(self):
        return {}


class Step(dict):
    eqs = 0

    def __eq__(self, other):
        Step.eqs += 1
        return dict.__eq__(self, other)
    __hash__ = None


def synth(n_rev, n_paths, seed):
    r = random.Random(seed)
    files = ["f%d.py" % i for i in range(n_paths)]
    out = []
    for n in range(n_rev):
        gated = r.choice([0, 0, 1])
        mv = None if r.random() < 0.05 else r.sample(files, r.randint(0, min(n_paths, 6)))
        scope = None if r.random() < 0.5 else r.sample(files, r.randint(0, n_paths))
        out.append(Step(tool="code-review", n=n, gated_reported=gated, review="RV-%d" % n, iteration=1,
                        reviewed={"tree": {"mv": mv, "commit": "c%d" % n}, "scope": scope, "whole": True,
                                  "deferred_sha256": None, "defers": []},
                        gated_ids=["%s:r" % r.choice(files)] if gated else None))
    return out


def oracle_stale(wsteps, wit, now):
    """the 2.20.0 scan of _tier_verdicts (C2 / SameTool): every clean step, every file it moved, a scan of every later clean step"""
    stale, first = [], None
    for i, c in enumerate(wsteps):
        if (c.get("gated_reported") or 0) != 0:
            continue
        moved = wit.between(c["reviewed"].get("tree"), now)
        for f in moved or []:
            again = False
            for d in wsteps[i + 1:]:
                if (d.get("gated_reported") or 0) != 0:
                    continue
                scope = d["reviewed"].get("scope")
                mv = wit.between(d["reviewed"].get("tree"), now)
                if (not isinstance(scope, list) or f in scope) and mv is not None and f not in mv:
                    again = True
                    break
            if not again and f not in stale:
                stale.append(f)
                first = first or c
    return stale, (first or {}).get("n")


def review_part():
    mod = load(IMPL, "uscha_engine_pf6_rv")
    tiers = {"tools": ["code-review"], "diff": True}
    # --- AC-PF-34: _tier_verdicts names the same stale files as the nested scan, and compares each clean
    # review with the tree once instead of once per (review, path, later review)
    bad34 = []
    for seed in range(120):
        r = random.Random(seed)
        agent = synth(r.randint(1, 14), r.randint(1, 12), seed)
        got = mod._tier_verdicts(agent, tiers, Wit())
        stale, first_n = oracle_stale(agent, Wit(), {"now": 1})
        want = []
        if stale:
            want = ["code-review: %s changed after its clean review (step #%s) and %s not reviewed clean again by code-review -- review %s (ADR-062 SameTool)"
                    % (", ".join(sorted(stale)[:4]) + (" +%d more" % (len(stale) - 4) if len(stale) > 4 else ""),
                       first_n, "was" if len(stale) == 1 else "were", "it" if len(stale) == 1 else "them")]
        if got != want:
            bad34.append(seed)
    big = synth(60, 200, 7)
    wit = Wit()
    mod._tier_verdicts(big, tiers, wit)
    clean = sum(1 for s in big if (s.get("gated_reported") or 0) == 0)
    wo = Wit()
    oracle_stale(big, wo, {"now": 1})
    res["AC-PF-34"] = bool(not bad34 and wit.calls <= clean and wo.calls > 4 * clean)
    why["AC-PF-34"] = "diff seeds %r; tree comparisons: %d for %d clean reviews (nested scan: %d)" % (bad34[:5], wit.calls, clean, wo.calls)
    # --- AC-PF-35: the debt scan of _review_verdicts finds each step position once (no list.index per
    # pair of steps); the verdicts equal the 2.20.0 engine's when its tag is reachable
    Step.eqs = 0
    mod._review_verdicts(big, ["code-review"], Wit(), tiers=True)
    eqs = Step.eqs
    prev = git_show(PREV_TAG + ":uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py")
    same, old_eqs = None, None
    if prev is not None:
        pdir = tempfile.mkdtemp(prefix="uscha-pf6-prev-")
        TMPS.append(pdir)
        write(os.path.join(pdir, "prev_impl.py"), prev)
        old = load(os.path.join(pdir, "prev_impl.py"), "uscha_engine_pf6_prev")
        same = True
        for seed in range(120):
            r = random.Random(seed)
            agent = synth(r.randint(1, 14), r.randint(1, 12), seed)
            a = json.dumps(old._review_verdicts(agent, ["code-review"], Wit(), tiers=True), sort_keys=True, default=str)
            b = json.dumps(mod._review_verdicts(agent, ["code-review"], Wit(), tiers=True), sort_keys=True, default=str)
            if a != b:
                same = False
        Step.eqs = 0
        old._review_verdicts(big, ["code-review"], Wit(), tiers=True)
        old_eqs = Step.eqs
    ok35 = eqs == 0 and (same is not False) and (old_eqs is None or old_eqs > 1000)
    res["AC-PF-35"] = None if (ok35 and same is None) else bool(ok35)
    why["AC-PF-35"] = "step comparisons %d (2.20.0: %s); equals the 2.20.0 verdicts: %s" % (eqs, old_eqs, same)


def retry_part():
    mod = load(IMPL, "uscha_engine_pf6_wr")
    d = tempfile.mkdtemp(prefix="uscha-pf6-wr-")
    TMPS.append(d)
    path = os.path.join(d, "README.md")
    real_open, real_sleep = builtins.open, mod.time.sleep
    sleeps = []
    mod.time.sleep = lambda s: sleeps.append(s)
    real_claims = (mod._iter_claims, mod._fact_value, mod._claim_norm, mod._claim_rewrite)
    mod._iter_claims = lambda line: [("k", i, i + 3, "OLD") for i in [line.find("OLD")] if i >= 0]
    mod._fact_value = lambda facts, key: "NEW"
    mod._claim_norm = lambda tok: tok
    mod._claim_rewrite = lambda tok, actual: actual
    state = {"left": 0, "tries": 0, "errno": 22, "read_fail": 0}

    def flaky(file, mode="r", *a, **k):
        if os.path.abspath(str(file)) == os.path.abspath(path):
            if "w" in mode:
                state["tries"] += 1
                if state["left"] > 0:
                    state["left"] -= 1
                    raise OSError(state["errno"], "injected")
            elif state["read_fail"] > 0:
                state["read_fail"] -= 1
                raise OSError(5, "injected read")
        return real_open(file, mode, *a, **k)

    def attempt(left, errno_, read_fail=0):
        with real_open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write("a OLD b" + NL)
        state.update(left=left, tries=0, errno=errno_, read_fail=read_fail)
        sleeps[:] = []
        err = None
        builtins.open = flaky
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                mod._write_claims({}, [path])
        except OSError as exc:
            err = exc
        finally:
            builtins.open = real_open
        with real_open(path, encoding="utf-8", newline="") as fh:
            return err, state["tries"], len(sleeps), fh.read()
    try:
        bad = []
        for e in (22, 13):
            err, tries, nsl, body = attempt(3, e)
            if err is not None or tries != 4 or nsl != 3 or "NEW" not in body:
                bad.append("errno %d x3: err=%r tries=%d sleeps=%d" % (e, err, tries, nsl))
        err, tries, nsl, body = attempt(99, 22)
        if not (isinstance(err, OSError) and err.errno == 22) or tries != mod._WRITE_RETRIES + 1 \
                or nsl != mod._WRITE_RETRIES:
            bad.append("permanent: err=%r tries=%d sleeps=%d" % (err, tries, nsl))
        err, tries, nsl, body = attempt(1, 2)
        if not (isinstance(err, OSError) and err.errno == 2) or tries != 1 or nsl != 0:
            bad.append("other errno retried: tries=%d" % tries)
        err, tries, nsl, body = attempt(0, 22, read_fail=1)
        if err is not None or tries != 0 or nsl != 0 or "OLD" not in body:
            bad.append("read was retried or raised: err=%r tries=%d" % (err, tries))
        err, tries, nsl, body = attempt(99, 13)
        if sum(sleeps) > 2.0:
            bad.append("waits %.2fs" % sum(sleeps))
        res["AC-PF-36"] = not bad
        why["AC-PF-36"] = "; ".join(bad) or "ok"
    finally:
        builtins.open, mod.time.sleep = real_open, real_sleep
        mod._iter_claims, mod._fact_value, mod._claim_norm, mod._claim_rewrite = real_claims


try:
    commands_part()
    review_part()
    retry_part()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".perf-reads2-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T192_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
