import ast, contextlib, importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
SKILL = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(SKILL, "qa_ledger.py")
IMPL = os.path.join(SKILL, "_qa_ledger_impl.py")
OLD_REF = "v2.20.1:uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py"
NL, SQ = chr(10), chr(39)
TMPS, res, why = [], {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-sm9-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS"):
    ENV.pop(_k, None)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def vcs(d, *argv):
    return subprocess.run(["git"] + list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace", env=ENV)


def quiet_main(mod, argv):
    out, code = io.StringIO(), 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            mod.main(argv)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 1
    return code, out.getvalue()


def mkproj():
    """a maven repo (in git) whose declared test command writes one green report; initialised and committed"""
    d = os.path.realpath(tempfile.mkdtemp(prefix="uscha-sm9-"))
    TMPS.append(d)
    xml = ("<testsuite tests=" + SQ + "1" + SQ + " failures=" + SQ + "0" + SQ + " errors=" + SQ + "0" + SQ
           + "><testcase classname=" + SQ + "t" + SQ + " name=" + SQ + "test_AC_01_x" + SQ + "/></testsuite>")
    runner = NL.join(["import os", "os.makedirs(" + repr("target/surefire-reports") + ", exist_ok=True)",
                      "open(" + repr("target/surefire-reports/TEST-x.xml") + ", " + repr("w") + ").write("
                      + repr(xml) + ")"]) + NL
    write(os.path.join(d, "app", "run_tests.py"), runner)
    write(os.path.join(d, "app", "src", "M.java"), "class M {}" + NL)
    conf = {"defaults": {"acceptance_file": "ACCEPTANCE.md",
                         "test_command_maven": [sys.executable.replace(chr(92), "/"), "run_tests.py"]},
            "repos": [{"name": "app", "path": "app", "type": "maven"}], "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), json.dumps(conf, indent=2) + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL + NL + "- [ ] AC-01 - x" + NL)
    write(os.path.join(d, ".gitignore"), "target/" + NL + "__pycache__/" + NL)
    for argv in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                 ["add", "-A"], ["commit", "-qm", "base"]):
        vcs(d, *argv)
    p = subprocess.run([sys.executable, ENG, "init", "--config", "uscha.config.json"], cwd=d,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ENV)
    return d


def test_run(mod, d, jobs):
    """run test-run in-process with USCHA_JOBS set to jobs (None = unset); the ledger's newest test_runs record"""
    saved = os.environ.get("USCHA_JOBS")
    if jobs is None:
        os.environ.pop("USCHA_JOBS", None)
    else:
        os.environ["USCHA_JOBS"] = jobs
    cwd = os.getcwd()
    os.chdir(d)
    try:
        code, text = quiet_main(mod, ["test-run", "--repo", "app"])
        ledger = mod._load(os.path.join(d, "QA-LEDGER.json"))
    finally:
        os.chdir(cwd)
        if saved is None:
            os.environ.pop("USCHA_JOBS", None)
        else:
            os.environ["USCHA_JOBS"] = saved
    return code, (ledger.get("test_runs") or [])


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


NEW = load(IMPL, "sm9_new")
OLDSRC = git_show(OLD_REF)
OLD = None
if OLDSRC is not None:
    _od = tempfile.mkdtemp(prefix="uscha-sm9-old-")
    TMPS.append(_od)
    with io.open(os.path.join(_od, "_qa_ledger_impl.py"), "wb") as fh:
        fh.write(OLDSRC)
    OLD = load(os.path.join(_od, "_qa_ledger_impl.py"), "sm9_old")


def case_09():
    d = mkproj()
    c1, runs = test_run(NEW, d, "3")
    c2, runs = test_run(NEW, d, None)
    if (c1, c2) != (0, 0) or len(runs) != 2:
        return False, "test-run did not land twice: rc %s/%s, %d records" % (c1, c2, len(runs))
    a, b = runs
    if a.get("env_jobs") != "3" or b.get("env_jobs") != "default" or a.get("cores") != os.cpu_count() \
            or b.get("cores") != os.cpu_count():
        return False, "the records carry env_jobs/cores %r/%r and %r/%r" % (
            a.get("env_jobs"), a.get("cores"), b.get("env_jobs"), b.get("cores"))
    # a ledger whose records predate the fields: it loads, every reader runs, and a new run lands on top
    led = os.path.join(d, "QA-LEDGER.json")
    cwd = os.getcwd()
    os.chdir(d)
    try:
        with io.open(led, encoding="utf-8") as fh:
            ledger = json.load(fh)
        for r in ledger["test_runs"]:
            r.pop("env_jobs", None)
            r.pop("cores", None)
        ledger["integrity"] = {"sha256": NEW._integrity_hash(ledger)}
        with io.open(led, "w", encoding="utf-8", newline="") as fh:
            json.dump(ledger, fh, indent=2, ensure_ascii=False)
        rc_r, _ = quiet_main(NEW, ["readiness", "--json"])
        rc_p, _ = quiet_main(NEW, ["phase", "--repo", "app"])
    finally:
        os.chdir(cwd)
    c3, runs = test_run(NEW, d, "2")
    if rc_r != 0 or rc_p != 0 or c3 != 0 or len(runs) != 3:
        return False, "an older ledger: readiness rc %s, phase rc %s, new test-run rc %s, %d records" % (
            rc_r, rc_p, c3, len(runs))
    if "env_jobs" in runs[0] or "cores" in runs[0] or runs[2].get("env_jobs") != "2":
        return False, "the old records were rewritten or the new one lacks the fields: %r" % (
            sorted(set(runs[0]) ^ set(runs[2])),)
    if OLD is None:
        return None, "v2.20.1 tag not in git: the RED half is UNMEASURED"
    dold = mkproj()
    _, oruns = test_run(OLD, dold, "3")
    if not oruns or "env_jobs" in oruns[0] or "cores" in oruns[0]:
        return False, "the detector sees the fields in v2.20.1: %r" % (sorted(oruns[0]) if oruns else None,)
    return True, "env_jobs 3/default + cores; an older ledger loads and takes a run; v2.20.1 stored neither"


def memo_probe(mod, fn_name, read_name, args):
    """{case: bool} for one stamp function over a stubbed reader"""
    calls = [0]
    state = {"v": True}
    real = getattr(mod, read_name)

    def fake(*a):
        calls[0] += 1
        return {"commit": "c", "src_dirty": {"a": "1"}} if state["v"] else None
    setattr(mod, read_name, fake)
    fn = getattr(mod, fn_name)
    out = {}
    try:
        mod._GIT_READS = {}
        first = fn(*args)
        first["src_dirty"]["zz"] = "x"
        second = fn(*args)
        out["kept_and_cloned"] = calls[0] == 1 and "zz" not in second["src_dirty"]
        calls[0], state["v"], mod._GIT_READS = 0, False, {}
        fn(*args)
        fn(*args)
        out["none_asked_again"] = calls[0] == 2
        calls[0], state["v"], mod._GIT_READS = 0, True, {}
        mod._NO_MEMO[0] += 1
        try:
            fn(*args)
            fn(*args)
        finally:
            mod._NO_MEMO[0] -= 1
        out["no_memo_disables"] = calls[0] == 2
        calls[0], mod._GIT_READS = 0, None
        fn(*args)
        fn(*args)
        out["no_scope_no_memo"] = calls[0] == 2
    finally:
        setattr(mod, read_name, real)
        mod._GIT_READS = None
    return out


def counts(mod, d, argv):
    """(rc, git processes, os.scandir calls) of main() in this process"""
    real_run, real_scan, n, g = subprocess.run, os.scandir, [0], [0]

    def counting_scan(*aa, **kk):
        n[0] += 1
        return real_scan(*aa, **kk)

    def counting_run(cmd, *a, **k):
        if isinstance(cmd, (list, tuple)) and cmd and cmd[0] == "git":
            g[0] += 1
        return real_run(cmd, *a, **k)
    cwd = os.getcwd()
    os.scandir, subprocess.run = counting_scan, counting_run
    try:
        os.chdir(d)
        code, _ = quiet_main(mod, list(argv))
    finally:
        os.scandir, subprocess.run = real_scan, real_run
        os.chdir(cwd)
    return code, g[0], n[0]


def case_10():
    want = {"kept_and_cloned", "none_asked_again", "no_memo_disables", "no_scope_no_memo"}
    for label, mod in (("engine", NEW),):
        for fn_name, read_name, args in (("_tree_stamp", "_tree_stamp_read", ("r", "maven")),
                                         ("_review_stamp", "_review_stamp_read", ("r", "maven", "L.json"))):
            got = memo_probe(mod, fn_name, read_name, args)
            bad = sorted(k for k in want if not got.get(k))
            if bad:
                return False, "%s %s: %s" % (label, fn_name, ", ".join(bad))
    tree = ast.parse(io.open(IMPL, encoding="utf-8").read())
    for fdef in tree.body:
        if isinstance(fdef, ast.FunctionDef) and fdef.name in ("_tree_stamp", "_review_stamp"):
            names = {n.id for n in ast.walk(fdef) if isinstance(n, ast.Name)}
            if "_scope_memo" not in names or "_GIT_READS" in names:
                return False, "%s is not routed through _scope_memo alone: %r" % (fdef.name, sorted(names))
    d = mkproj()
    for argv in (["test-run", "--repo", "app"], ["snapshot", "--repo", "app", "--phase", "post"]):
        quiet_in = os.getcwd()
        os.chdir(d)
        try:
            quiet_main(NEW, argv)
        finally:
            os.chdir(quiet_in)
    cmds = (["readiness", "--json"], ["dashboard", "--json"], ["phase", "--repo", "app"],
            ["check-terminado", "--json"], ["pr-gate", "--cwd", d])
    new = [counts(NEW, d, a) for a in cmds]
    # pr-gate may refuse (rc 1: the fixture has no reviews) -- it still reads the tree
    # 2.25.0 (ADR-070): check-terminado also asks for the completion floor, which this fixture (no reviews) lacks: rc 1
    if any(c[0] != 0 for c in new[:3]) or new[3][0] not in (0, 1) or new[4][0] not in (0, 1) \
            or not all(c[1] > 0 for c in (new[0], new[1], new[3], new[4])):
        return False, "a command did not run over the fixture: %r" % (new,)
    if OLD is None:
        return None, "v2.20.1 tag not in git: the RED half and the count comparison are UNMEASURED"
    old = [counts(OLD, d, a) for a in cmds]
    # 2.25.0 (ADR-070): the completion floor reads the tree a bounded number of times more (launches, never a listing); the
    # listings stay exactly what v2.20.1 did and an exit code differs only where the floor is the reason
    # 2.25.0 round 4 (ADR-070, AC-QF-49): the engine lists the untracked directories itself (one `os.scandir` per untracked directory a
    # committed .gitignore does not prune, once per command); this fixture has exactly one, so a command may scan ONE more than v2.20.1
    if any(not 0 <= n[2] - o[2] <= 1 for o, n in zip(old, new)) or any(n[1] < o[1] or n[1] > o[1] + 10 for o, n in zip(old, new)):
        return False, "git processes / listings moved since v2.20.1: %r vs %r" % (old, new)
    gold = memo_probe(OLD, "_tree_stamp", "_tree_stamp_read", ("r", "maven"))
    if gold.get("no_memo_disables"):
        return False, "the detector sees _NO_MEMO honoured by the v2.20.1 _tree_stamp"
    return True, "stamps share _scope_memo and honour _NO_MEMO; counts (rc, git, scans) equal v2.20.1: %r" % (new,)


def case_11():
    for label, path in (("engine", IMPL),):
        tree = ast.parse(io.open(path, encoding="utf-8").read())
        defs = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        if "_oracle_hash" in defs:
            return False, "%s still defines _oracle_hash" % label
        for n in ast.walk(tree):
            if (isinstance(n, ast.Name) and n.id == "_oracle_hash") or \
                    (isinstance(n, ast.Attribute) and n.attr == "_oracle_hash"):
                return False, "%s still names _oracle_hash" % label
    d = os.path.realpath(tempfile.mkdtemp(prefix="uscha-sm11-"))
    TMPS.append(d)
    arms = {}
    for name, body in (("free", "{}"), ("ctrl", "{" + chr(34) + "x" + chr(34) + ": 1}"), ("bare", None)):
        arms[name] = os.path.join(d, name)
        os.makedirs(arms[name])
        if body is not None:
            write(os.path.join(arms[name], "oracle", "ORACLE.json"), body)
    ENVH = dict(ENV)
    differ = subprocess.run([sys.executable, ENG, "lang-compare", "--free", arms["free"], "--controlled",
                             arms["ctrl"]], capture_output=True, text=True, encoding="utf-8", errors="replace",
                            env=ENVH)
    missing = subprocess.run([sys.executable, ENG, "lang-compare", "--free", arms["free"], "--controlled",
                              arms["bare"]], capture_output=True, text=True, encoding="utf-8",
                             errors="replace", env=ENVH)
    if differ.returncode != 2 or "DIFFERENT oracles" not in differ.stderr:
        return False, "differing oracles: rc %s %s" % (differ.returncode, differ.stderr[-120:])
    if missing.returncode != 2 or "has no oracle/ORACLE.json" not in missing.stderr:
        return False, "a missing oracle: rc %s %s" % (missing.returncode, missing.stderr[-120:])
    return True, "no _oracle_hash in either twin; lang-compare refuses a differing and a missing oracle"


def case_12():
    path = os.path.join(root, "CLAUDE.md")
    rel = os.path.join(root, "tools", "release.py")
    if not (os.path.isfile(path) and os.path.isfile(rel)):
        return None, "no CLAUDE.md / tools/release.py in this tree: UNMEASURED"
    text = io.open(path, encoding="utf-8").read()
    lines = text.split(NL)
    start = [i for i, ln in enumerate(lines) if ln.startswith("9. ")]
    stop = [i for i, ln in enumerate(lines) if ln.startswith("10. ")]
    if not start or not stop:
        return False, "rule 9 / rule 10 not found in CLAUDE.md"
    rule = NL.join(lines[start[0]:stop[0]])
    doc = ast.get_docstring(ast.parse(io.open(rel, encoding="utf-8").read())) or ""
    miss = [i for i in ("I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8") if i + "  " not in doc]
    miss += [w for w in ("amend", "head_branch", "THREE", "HEAD:main") if w not in doc]
    if miss:
        return False, "the release.py docstring lacks: " + ", ".join(miss)
    if "tools/release.py" not in rule or "docstring" not in rule:
        return False, "rule 9 does not point at the release script docstring"
    if "never amend X" not in rule or "6-cell" not in rule:
        return False, "rule 9 lost the two facts the script cannot enforce"
    renarrated = [i for i in ("I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8") if "**" + i + "**" in rule]
    if renarrated or len(rule.split(NL)) > 30:
        return False, "rule 9 re-narrates %s or is %d lines" % (renarrated, len(rule.split(NL)))
    if "env_jobs" not in text:
        return False, "the suite-time sentence does not point at the ledger fields"
    return True, "rule 9 is %d lines; I1-I8 live in the release.py docstring" % len(rule.split(NL))


try:
    for key, fn in (("AC-SM-09", case_09), ("AC-SM-10", case_10), ("AC-SM-11", case_11), ("AC-SM-12", case_12)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            import traceback
            res[key], why[key] = False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-400:])
finally:
    os.chdir(os.path.dirname(kit))
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".simplify2-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T196_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
