import io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_in, findings_file
from _witness import floor_complete
SKILL = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(SKILL, "qa_ledger.py")
PREV_TAG = "v2.9.0"
NL, DQ = chr(10), chr(34)
TOOLS = ["code-review", "judgment-day", "improve"]
TMPS = []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-gi-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "USCHA_JOBS"):
    ENV.pop(_k, None)
XPY = sys.executable.replace(chr(92), "/")


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-gi-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def readb(path):
    with io.open(path, "rb") as fh:
        return fh.read()


sh = lambda d, *argv: run_in(d, *argv, env=ENV)


def q(d, *argv, **kw):
    eng = kw.get("eng", ENG)
    return subprocess.run([sys.executable, eng] + list(argv), cwd=d, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace", env=ENV)


def jq(d, *argv):
    r = q(d, *argv)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8",
                           errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


# The real run every GREEN row uses (FIXTURES.md, base-py): stdlib unittest over real test
# cases; the JUnit it writes names the real outcomes and carries a run timestamp, the coverage
# report a fixed reading. Nothing here is a hand-placed report.
RUN_TESTS = NL.join([
    "import os, sys, time, unittest",
    "sys.path.insert(0, os.getcwd())",
    "suite = unittest.defaultTestLoader.discover(os.getcwd(), pattern=" + DQ + "test_*.py" + DQ + ")",
    "names = []",
    "def walk(s):",
    "    for t in s:",
    "        if isinstance(t, unittest.TestSuite):",
    "            walk(t)",
    "        else:",
    "            names.append(t)",
    "walk(suite)",
    "res = unittest.TextTestRunner(stream=sys.stdout, verbosity=0).run(suite)",
    "os.makedirs(" + DQ + "reports" + DQ + ", exist_ok=True)",
    "cases = []",
    "for t in names:",
    "    fail = any(t is f for f, _ in res.failures + res.errors)",
    "    cases.append(" + DQ + "<testcase classname=" + DQ + " + chr(34) + " + DQ + "t" + DQ
    + " + chr(34) + " + DQ + " name=" + DQ + " + chr(34) + t._testMethodName + chr(34) + "
    + DQ + ">" + DQ + " + (" + DQ + "<failure message=" + DQ + " + chr(34) + " + DQ + "x"
    + DQ + " + chr(34) + " + DQ + "/>" + DQ + " if fail else " + DQ + DQ + ") + " + DQ
    + "</testcase>" + DQ + ")",
    "head = " + DQ + "<testsuite tests=" + DQ + " + chr(34) + str(res.testsRun) + chr(34) + "
    + DQ + " failures=" + DQ + " + chr(34) + str(len(res.failures)) + chr(34) + " + DQ
    + " errors=" + DQ + " + chr(34) + str(len(res.errors)) + chr(34) + " + DQ + " timestamp="
    + DQ + " + chr(34) + repr(time.time()) + chr(34) + " + DQ + ">" + DQ,
    "open(os.path.join(" + DQ + "reports" + DQ + ", " + DQ + "junit.xml" + DQ + "), " + DQ
    + "w" + DQ + ").write(head + " + DQ + DQ + ".join(cases) + " + DQ + "</testsuite>" + DQ
    + " + chr(10))",
    "if os.environ.get(" + DQ + "GI_NO_COVERAGE" + DQ + ") != " + DQ + "1" + DQ + ":",
    "    open(os.path.join(" + DQ + "reports" + DQ + ", " + DQ + "coverage.xml" + DQ + "), "
    + DQ + "w" + DQ + ").write(" + DQ + "<coverage line-rate=" + DQ + " + chr(34) + " + DQ
    + "0.8" + DQ + " + chr(34) + " + DQ + " lines-covered=" + DQ + " + chr(34) + " + DQ + "8"
    + DQ + " + chr(34) + " + DQ + " lines-valid=" + DQ + " + chr(34) + " + DQ + "10" + DQ
    + " + chr(34) + " + DQ + "></coverage>" + DQ + " + chr(10))",
    "sys.exit(0 if res.wasSuccessful() else 1)",
]) + NL
TEST_MOD = NL.join([
    "import unittest",
    "import mod",
    "class T(unittest.TestCase):",
    "    def test_AC_01_x(self):",
    "        self.assertEqual(mod.f(), 1)",
    "    def test_AC_02_y(self):",
    "        self.assertEqual(mod.f() + 1, 2)",
]) + NL


def base_py(prefix, repos=("backend-api",), command="list", qa_order=True, external=TOOLS,
            tests=True, extra_repo=None, commit=True):
    """FIXTURES.md base-py: a real temp git repo the ENGINE drives. COMMAND is the declared
    test command's form: "list" (argv), "string" (platform shell) or None (nothing declared)."""
    d = tmp(prefix)
    cfg_repos = []
    for name in repos:
        write(os.path.join(d, name, "mod.py"), "def f():" + NL + "    return 1" + NL)
        if tests:
            write(os.path.join(d, name, "test_mod.py"), TEST_MOD)
        write(os.path.join(d, name, "run_tests.py"), RUN_TESTS)
        entry = {"name": name, "path": name, "type": "python"}
        entry.update(extra_repo or {})
        cfg_repos.append(entry)
    defaults = {"acceptance_file": "ACCEPTANCE.md"}
    if command == "list":
        defaults["test_command_python"] = [XPY, "run_tests.py"]
    elif command == "string":
        defaults["test_command_python"] = DQ + XPY + DQ + " run_tests.py"
    if qa_order:
        defaults["qa_tools_order"] = list(TOOLS)
    if external:
        defaults["qa_tools_external"] = list(external)
    write(os.path.join(d, "uscha.config.json"), json.dumps(
        {"defaults": defaults, "repos": cfg_repos, "integration": {"enabled": False}},
        indent=2) + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL + NL + "- [ ] AC-01 - x" + NL
          + "- [ ] AC-02 - y" + NL)
    write(os.path.join(d, ".gitignore"), "reports/" + NL + "__pycache__/" + NL)
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"],
                 ["git", "config", "user.name", "t"]):
        sh(d, *argv)
    if commit:
        commit_all(d, "base")
    q(d, "init", "--config", "uscha.config.json")
    return d


def clean_steps(d, repo="backend-api", iteration=1, tools=TOOLS):
    # witnessed (2.11.0, ADR-056 R2'): an unwitnessed step never counts toward convergence
    for t in tools:
        rv = json.loads(q(d, "review-start", "--repo", repo, "--tool", t, "--iteration",
                          str(iteration), "--json").stdout)["id"]
        q(d, "log-step", "--repo", repo, "--tool", t, "--iteration", str(iteration),
          "--reported", "0", "--gated-reported", "0", "--files-changed", "0", "--tests-passed", "true",
          "--review", rv, "--findings", findings_file(d, t, rv))
    from _witness import static_complete
    static_complete(ENG, d, "QA-LEDGER.json", repo)       # ADR-073 amendment D: a finished fixture has its witnessed static run


ledger = read_ledger


def phase(d, repo="backend-api"):
    return q(d, "phase", "--repo", repo, "--require", "pr-ready")


def commit_all(d, msg):
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", msg)


def hand_written_af1(prefix):
    """The audit's A-F1 reproduction: a module that raises, no test file, two hand-typed XML
    reports (2 AC-named cases, 97% coverage), three bare log-steps, committed."""
    d = tmp(prefix)
    write(os.path.join(d, "backend-api", "mod.py"), "def f():" + NL + "    return 1 / 0" + NL)
    write(os.path.join(d, "backend-api", "reports", "junit.xml"),
          "<testsuite tests=" + DQ + "2" + DQ + " failures=" + DQ + "0" + DQ + " errors=" + DQ
          + "0" + DQ + "><testcase classname=" + DQ + "t" + DQ + " name=" + DQ
          + "test_AC_01_x" + DQ + "/><testcase classname=" + DQ + "t" + DQ + " name=" + DQ
          + "test_AC_02_y" + DQ + "/></testsuite>" + NL)
    write(os.path.join(d, "backend-api", "reports", "coverage.xml"),
          "<coverage line-rate=" + DQ + "0.97" + DQ + " lines-covered=" + DQ + "97" + DQ
          + " lines-valid=" + DQ + "100" + DQ + "></coverage>" + NL)
    write(os.path.join(d, "uscha.config.json"), json.dumps(
        {"defaults": {"acceptance_file": "ACCEPTANCE.md", "qa_tools_order": list(TOOLS),
                      "qa_tools_external": list(TOOLS)},
         "repos": [{"name": "backend-api", "path": "backend-api", "type": "python"}],
         "integration": {"enabled": False}}, indent=2) + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL + NL + "- [ ] AC-01 - x" + NL
          + "- [ ] AC-02 - y" + NL)
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"],
                 ["git", "config", "user.name", "t"]):
        sh(d, *argv)
    return d


def af1_drive(d, eng=ENG):
    out = {}
    q(d, "init", "--config", "uscha.config.json", eng=eng)
    out["snapshot"] = q(d, "snapshot", "--repo", "backend-api", eng=eng).stdout
    for t in TOOLS:
        q(d, "log-step", "--repo", "backend-api", "--tool", t, "--iteration", "1",
          "--gated-reported", "0", "--files-changed", "0", "--tests-passed", "true", eng=eng)
    commit_all(d, "evidence")
    return out


def measure():
    # --- AC-GI-01..04 + AC-GI-16: the A-F1 reproduction, and the SHIPPED probe ----------------
    d = hand_written_af1("af1")
    snap_out = af1_drive(d)["snapshot"]
    ph = phase(d)
    res["AC-GI-01"] = (ph.returncode == 1 and "not born from a recorded test-run" in ph.stdout
                       and "test-run --repo backend-api" in ph.stdout)
    why["AC-GI-01"] = "rc=%s out=%r" % (ph.returncode, ph.stdout[-300:])
    rj = jq(d, "readiness", "--json")
    acc = rj.get("acceptance") or {}
    rt = q(d, "readiness").stdout
    res["AC-GI-02"] = bool(acc.get("measured_closed") == [] and acc.get("total") == 2
                           and any("unattested" in x and "junit.xml" in x
                                   for x in acc.get("stale_reports") or [])
                           and "acceptance measured: UNMEASURED" in rt
                           and "NOT born from a recorded test-run" in rt)
    why["AC-GI-02"] = "acc=%r text=%r" % (acc.get("stale_reports"), rt[:300])
    ct = q(d, "check-terminado")
    res["AC-GI-03"] = (ct.returncode == 1
                       and "evidence not born from a recorded run: reports/junit.xml"
                       in ct.stdout)
    why["AC-GI-03"] = "rc=%s out=%r" % (ct.returncode, ct.stdout[-300:])
    facts = ((rj.get("by_repo") or {}).get("backend-api") or {}).get("facts") or {}
    res["AC-GI-04"] = bool("contradiction: tests=2 executed with test_loc=0" in snap_out
                           and "contradiction" in ph.stdout
                           and "contradiction" in (facts.get("contradiction") or ""))
    why["AC-GI-04"] = "snapshot=%r facts=%r" % (snap_out[-200:], facts.get("contradiction"))
    # the shipped probe: the v2.9.0 engine, driven through the same commands over the same tree,
    # reached pr-ready -- the reproduction is real, and the rows above are its teeth
    prev = git_show(PREV_TAG + ":uscha-kit/skills/uscha-devloop/qa_ledger.py")
    if prev is None:
        res["AC-GI-16"] = None
        why["AC-GI-16"] = PREV_TAG + " engine not reachable (no git, or the tag is absent)"
    else:
        pe = os.path.join(tmp("prev-eng"), "qa_ledger.py")
        write(pe, __import__("_legacy_en").to_english(prev))
        d0 = hand_written_af1("af1-prev")
        af1_drive(d0, eng=pe)
        old = q(d0, "phase", "--repo", "backend-api", "--require", "pr-ready", eng=pe)
        new = phase(d0)
        res["AC-GI-16"] = old.returncode == 0 and new.returncode == 1
        why["AC-GI-16"] = "v2.9.0 rc=%s (want 0), current rc=%s (want 1)" % (
            old.returncode, new.returncode)

    # --- AC-GI-05: a real run is attested and reaches pr-ready --------------------------------
    g = base_py("green")
    tr = q(g, "test-run", "--repo", "backend-api")
    L = ledger(g)
    runs = L.get("test_runs") or []
    r0 = runs[0] if runs else {}
    snap = ((L.get("repos") or {}).get("backend-api") or {}).get("snapshots") or [{}]
    reps = (snap[-1].get("tests") or {}).get("reports") or []
    clean_steps(g)
    ph = phase(g)
    acc = jq(g, "readiness", "--json").get("acceptance") or {}
    res["AC-GI-05"] = bool(
        tr.returncode == 0 and len(runs) == 1 and r0.get("id") == "TR-1"
        and r0.get("command") == [XPY, "run_tests.py"]
        and r0.get("command_origin") == "live-config" and r0.get("shell") == "argv"
        and r0.get("exit_code") == 0 and r0.get("status") == "PASSED"
        and sorted(x.get("kind") for x in r0.get("reports") or []) == ["coverage", "junit"]
        and all(len(x.get("sha256") or "") == 64 for x in r0.get("reports") or [])
        and reps and all(x.get("run") == "TR-1" for x in reps)
        and (snap[-1].get("tests") or {}).get("provenance", {}).get("status") == "attested"
        and ph.returncode == 0
        and sorted(acc.get("measured_closed") or []) == ["AC-1", "AC-2"])
    why["AC-GI-05"] = "test-run rc=%s run=%r phase rc=%s closed=%r" % (
        tr.returncode, {k: r0.get(k) for k in ("id", "command_origin", "shell", "status")},
        ph.returncode, acc.get("measured_closed"))

    # --- AC-GI-06: committing exactly the tree the run measured is not a change ---------------
    commit_all(g, "the measured tree")
    sn = q(g, "snapshot", "--repo", "backend-api")
    L = ledger(g)
    prov = ((L["repos"]["backend-api"]["snapshots"][-1].get("tests") or {})
            .get("provenance") or {})
    ph = phase(g)
    commit_all(g, "evidence")
    ct = q(g, "check-terminado")
    res["AC-GI-06"] = (sn.returncode == 0 and prov.get("status") == "attested"
                       and ph.returncode == 0 and ct.returncode == 0)
    why["AC-GI-06"] = "prov=%r phase rc=%s seal rc=%s %r" % (
        prov.get("status"), ph.returncode, ct.returncode, ct.stdout[-200:])

    # --- AC-GI-07: a source edit reads stale AT READ TIME; so does a restored old report ------
    with io.open(os.path.join(g, "backend-api", "mod.py"), "a", encoding="utf-8") as fh:
        fh.write("# edited after the run" + NL)
    ph = phase(g)
    rjf = (jq(g, "readiness", "--json").get("by_repo") or {}).get("backend-api") or {}
    edit_ok = (ph.returncode == 1 and "stale: source changed since run TR-1" in ph.stdout
               and "mod.py" in ph.stdout
               and any("stale" in x for x in (rjf.get("facts") or {}).get(
                   "evidence_unattested") or []))
    sh(g, "git", "checkout", "--", "backend-api/mod.py")
    back_ok = phase(g).returncode == 0
    old_junit = readb(os.path.join(g, "backend-api", "reports", "junit.xml"))
    write(os.path.join(g, "backend-api", "mod.py"),
          "def f():" + NL + "    return 2 - 1" + NL)
    commit_all(g, "a real source change")
    tr2 = q(g, "test-run", "--repo", "backend-api")
    with io.open(os.path.join(g, "backend-api", "reports", "junit.xml"), "wb") as fh:
        fh.write(old_junit)                      # fresh mtime, TR-1's bytes
    q(g, "snapshot", "--repo", "backend-api")
    ph_old = phase(g)
    res["AC-GI-07"] = bool(edit_ok and back_ok and tr2.returncode == 0
                           and ph_old.returncode == 1
                           and "stale: source changed since run TR-1" in ph_old.stdout)
    why["AC-GI-07"] = "edit=%s back=%s tr2=%s restored rc=%s out=%r" % (
        edit_ok, back_ok, tr2.returncode, ph_old.returncode, ph_old.stdout[-250:])

    # --- AC-GI-08: a report overwritten by hand after the run -----------------------------------
    h = base_py("hand")
    q(h, "test-run", "--repo", "backend-api")
    clean_steps(h)
    commit_all(h, "evidence")
    jp = os.path.join(h, "backend-api", "reports", "junit.xml")
    good = readb(jp)
    with io.open(jp, "wb") as fh:
        fh.write(good.replace(b"<testsuite ", b"<testsuite name=" + DQ.encode() + b"hand"
                              + DQ.encode() + b" "))
    ph = phase(h)
    acc = jq(h, "readiness", "--json").get("acceptance") or {}
    ct = q(h, "check-terminado")
    res["AC-GI-08"] = bool(ph.returncode == 1 and "evidence changed since snapshot" in ph.stdout
                           and acc.get("measured_closed") == []
                           and ct.returncode == 1 and "altered after ingest" in ct.stdout)
    why["AC-GI-08"] = "phase rc=%s closed=%r seal rc=%s %r" % (
        ph.returncode, acc.get("measured_closed"), ct.returncode, ct.stdout[-200:])

    # --- AC-GI-09: the command exits non-zero while its reports read green ----------------------
    f = base_py("failexit")
    write(os.path.join(f, "backend-api", "wrap.py"),
          "import runpy, sys" + NL + "try:" + NL
          + "    runpy.run_path(" + DQ + "run_tests.py" + DQ + ", run_name=" + DQ + "__main__"
          + DQ + ")" + NL + "except SystemExit:" + NL + "    pass" + NL
          + "sys.exit(1)" + NL)
    cfg = json.loads(io.open(os.path.join(f, "uscha.config.json"), encoding="utf-8").read())
    cfg["defaults"]["test_command_python"] = [XPY, "wrap.py"]
    write(os.path.join(f, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    tr = q(f, "test-run", "--repo", "backend-api")
    rec = (ledger(f).get("test_runs") or [{}])[-1]
    clean_steps(f)
    ph = phase(f)
    res["AC-GI-09"] = (tr.returncode == 1 and rec.get("status") == "FAILED"
                       and ph.returncode == 1
                       and "the reports do not explain the failure" in ph.stdout)
    why["AC-GI-09"] = "tr rc=%s status=%r phase rc=%s %r" % (
        tr.returncode, rec.get("status"), ph.returncode, ph.stdout[-250:])

    # --- AC-GI-10: nothing born, nothing declared -> exit 2, nothing guessed --------------------
    # Amended by ADR-066 (2.19.0): a report is born by its OWN stat, so the command that rewrites the
    # identical XML in place is no longer a no-op -- the rewrite moves mtime_ns (set explicitly below, so
    # the case means the same on every filesystem) and the second run reads PASSED. The no-op protection
    # is the first run of the no-op command here, and AC-BR-03.
    n = base_py("noreport")
    cfg = json.loads(io.open(os.path.join(n, "uscha.config.json"), encoding="utf-8").read())
    cfg["defaults"]["test_command_python"] = [XPY, "-c", "pass"]
    write(os.path.join(n, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    nr = q(n, "test-run", "--repo", "backend-api")
    nr_rec = (ledger(n).get("test_runs") or [{}])[-1]
    write(os.path.join(n, "backend-api", "const.py"),
          "import os" + NL + "os.makedirs(" + DQ + "reports" + DQ + ", exist_ok=True)" + NL
          + "p = os.path.join(" + DQ + "reports" + DQ + ", " + DQ + "junit.xml" + DQ + ")" + NL
          + "old = os.stat(p).st_mtime_ns if os.path.exists(p) else 0" + NL
          + "open(p, " + DQ + "w" + DQ + ").write(" + DQ + "<testsuite tests=" + DQ + " + chr(34) + " + DQ
          + "1" + DQ + " + chr(34) + " + DQ + "/>" + DQ + ")" + NL
          + "t = max(old, 1700000000 * 10**9) + 10**9" + NL
          + "os.utime(p, ns=(t, t))" + NL)
    cfg["defaults"]["test_command_python"] = [XPY, "const.py"]
    write(os.path.join(n, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    first = q(n, "test-run", "--repo", "backend-api")
    second = q(n, "test-run", "--repo", "backend-api")
    rec2 = (ledger(n).get("test_runs") or [{}])[-1]
    u = base_py("undeclared", command=None)
    ud = q(u, "test-run", "--repo", "backend-api")
    res["AC-GI-10"] = bool(
        nr.returncode == 2 and nr_rec.get("status") == "NO_REPORT"
        and first.returncode == 0 and second.returncode == 0
        and rec2.get("status") == "PASSED"
        and "reports/junit.xml" in [x.get("path") for x in (rec2.get("reports") or [])]
        and not rec2.get("unchanged")
        and ud.returncode == 2 and "no test command declared for backend-api" in ud.stdout
        and not ledger(u).get("test_runs")
        and not os.path.isdir(os.path.join(u, "backend-api", "reports")))
    why["AC-GI-10"] = "nothing=%s/%r identical rewrite=%s,%s/%r unchanged=%r undeclared=%s %r" % (
        nr.returncode, nr_rec.get("status"), first.returncode, second.returncode, rec2.get("status"),
        rec2.get("unchanged"), ud.returncode, ud.stdout[-160:])

    # --- AC-GI-11: no --run; the LIVE config's command is the one run, recorded, and read by
    # operability through the same derivation ---------------------------------------------------
    v = base_py("live")
    bad = q(v, "test-run", "--repo", "backend-api", "--run", "echo x")
    write(os.path.join(v, "backend-api", "run2.py"),
          "import runpy" + NL + "runpy.run_path(" + DQ + "run_tests.py" + DQ + ", run_name="
          + DQ + "__main__" + DQ + ")" + NL)
    cfg = json.loads(io.open(os.path.join(v, "uscha.config.json"), encoding="utf-8").read())
    cfg["defaults"]["test_command_python"] = [XPY, "run2.py"]
    write(os.path.join(v, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    lv = q(v, "test-run", "--repo", "backend-api")
    rec_live = (ledger(v).get("test_runs") or [{}])[-1]
    sys.dont_write_bytecode = True             # no __pycache__ beside the shipped engine
    sys.path.insert(0, SKILL)
    import qa_ledger as eng_mod
    _here = os.getcwd()
    os.chdir(v)                                  # the engine's live config is cwd-relative
    try:
        op_cmd = eng_mod._op_test_command(ledger(v), "backend-api", "QA-LEDGER.json")
    finally:
        os.chdir(_here)
    os.remove(os.path.join(v, "uscha.config.json"))
    fz = q(v, "test-run", "--repo", "backend-api")
    rec_fz = (ledger(v).get("test_runs") or [{}])[-1]
    res["AC-GI-11"] = bool(
        bad.returncode == 2 and "unrecognized arguments" in bad.stdout
        and not ledger(v).get("test_runs", [None])[0].get("command") == "echo x"
        and lv.returncode == 0 and rec_live.get("command") == [XPY, "run2.py"]
        and rec_live.get("command_origin") == "live-config"
        and op_cmd == XPY + " run2.py"
        and fz.returncode == 0 and rec_fz.get("command") == [XPY, "run_tests.py"]
        and rec_fz.get("command_origin") == "frozen")
    why["AC-GI-11"] = "bad=%s live=%r/%r op=%r frozen=%r/%r" % (
        bad.returncode, rec_live.get("command"), rec_live.get("command_origin"), op_cmd,
        rec_fz.get("command"), rec_fz.get("command_origin"))

    # --- AC-GI-12: the shell is recorded; a string goes through the platform shell -------------
    s_ = base_py("string", command="string")
    st = q(s_, "test-run", "--repo", "backend-api")
    rec_s = (ledger(s_).get("test_runs") or [{}])[-1]
    want = "cmd" if os.name == "nt" else "sh"
    res["AC-GI-12"] = bool(st.returncode == 0 and rec_s.get("shell") == want
                           and isinstance(rec_s.get("command"), str)
                           and r0.get("shell") == "argv")
    why["AC-GI-12"] = "rc=%s shell=%r (want %s) list-form=%r" % (
        st.returncode, rec_s.get("shell"), want, r0.get("shell"))

    # --- AC-GI-13: a coverage report no run wrote is UNMEASURED --------------------------------
    c = base_py("cov")
    env_nc = dict(ENV, GI_NO_COVERAGE="1")
    subprocess.run([sys.executable, ENG, "test-run", "--repo", "backend-api"], cwd=c,
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env_nc)
    write(os.path.join(c, "backend-api", "reports", "coverage.xml"),
          "<coverage line-rate=" + DQ + "0.97" + DQ + " lines-covered=" + DQ + "97" + DQ
          + " lines-valid=" + DQ + "100" + DQ + "></coverage>" + NL)
    fc = (((jq(c, "readiness", "--json").get("by_repo") or {}).get("backend-api") or {})
          .get("facts") or {})
    cc = q(c, "check-coverage", "--repo", "backend-api", "--threshold", "60")
    res["AC-GI-13"] = bool(fc.get("coverage_unmeasured") is True
                           and "not born from a recorded test-run" in (
                               fc.get("coverage_unattested") or "")
                           and cc.returncode == 2 and "UNMEASURED" in cc.stdout)
    why["AC-GI-13"] = "facts=%r check-coverage rc=%s" % (
        {k: fc.get(k) for k in ("coverage_unmeasured", "coverage_unattested")}, cc.returncode)

    # --- AC-GI-14: a ledger written by the v2.9.0 engine loads; its evidence is refused until
    # one test-run --------------------------------------------------------------------------------
    if prev is None:
        res["AC-GI-14"] = None
        why["AC-GI-14"] = PREV_TAG + " engine not reachable (no git, or the tag is absent)"
    else:
        lg = base_py("legacy")
        sh(os.path.join(lg, "backend-api"), sys.executable, "run_tests.py")
        q(lg, "init", "--config", "uscha.config.json", "--force", eng=pe)
        q(lg, "snapshot", "--repo", "backend-api", eng=pe)
        for t in TOOLS:
            q(lg, "log-step", "--repo", "backend-api", "--tool", t, "--iteration", "1",
              "--gated-reported", "0", "--files-changed", "0", "--tests-passed", "true", eng=pe)
        commit_all(lg, "evidence written by v2.9.0")
        loaded = q(lg, "summary")
        ph = phase(lg)
        ct = q(lg, "check-terminado")
        q(lg, "test-run", "--repo", "backend-api")
        floor_complete(ENG, lg, "QA-LEDGER.json", "backend-api", ENV, include_order=True)   # 2.25.0: the upgrade also asks for the floor
        ph2 = phase(lg)
        res["AC-GI-14"] = bool(loaded.returncode == 0 and "integrity" not in loaded.stdout.lower()
                               and ph.returncode == 1
                               and "predates 2.10.0" in ph.stdout
                               and ct.returncode in (1, 2) and "predates 2.10.0" in ct.stdout   # 2.25.0: a measured break (no floor) outranks UNMEASURED
                               
                               and ph2.returncode == 0)
        why["AC-GI-14"] = "phase rc=%s seal rc=%s after test-run rc=%s %r" % (
            ph.returncode, ct.returncode, ph2.returncode, (ph.stdout + ct.stdout)[-250:])

    # --- AC-GI-15: the ritual and uscha top go through test-run ---------------------------------
    rel = os.path.join(root, "tools", "release.py")
    rcfg = os.path.join(root, "uscha.config.json")
    tui = io.open(os.path.join(SKILL, "uscha_top.py"), encoding="utf-8").read()
    if not (os.path.isfile(rel) and os.path.isfile(rcfg)):
        res["AC-GI-15"] = None
        why["AC-GI-15"] = "repo-root ritual script/config not present (an extracted kit)"
    else:
        rsrc = io.open(rel, encoding="utf-8").read()
        rc_ = json.loads(io.open(rcfg, encoding="utf-8").read())
        top_repo = (rc_.get("repos") or [{}])[0]
        s4 = rsrc[rsrc.index("def step4("):rsrc.index("def step5(")]
        s5 = rsrc[rsrc.index("def step5("):rsrc.index("def main_worktree(")]
        res["AC-GI-15"] = bool(
            top_repo.get("test_command") == "bash uscha-kit/tests/smoke-engine.sh"
            and DQ + "test-run" + DQ in s4 and "shell=True" not in s4
            and "add_argument(" + DQ + "--suite-cmd" not in rsrc and DQ + "snapshot" + DQ not in s5
            and DQ + "test-run" + DQ in tui and DQ + "snapshot" + DQ not in tui
            and "RERUN_IGNORED_MSG" in tui)
        why["AC-GI-15"] = "root test_command=%r" % top_repo.get("test_command")

    # --- AC-GI-17: a CI-only suite (test_site ci) names the CI job as the gate ------------------
    ci = base_py("ci-site", extra_repo={"test_site": "ci"})
    sh(os.path.join(ci, "backend-api"), sys.executable, "run_tests.py")
    q(ci, "snapshot", "--repo", "backend-api")
    clean_steps(ci)
    ph = phase(ci)
    res["AC-GI-17"] = (ph.returncode == 1 and "measured in CI (test_site: ci)" in ph.stdout
                       and "DRAFT" in ph.stdout)
    why["AC-GI-17"] = "rc=%s %r" % (ph.returncode, ph.stdout[-250:])

    # --- AC-GI-18: a command swapped in the live config for ONE run, then reverted, is not the
    # declared command: its reports count nowhere (fresh review of 2.10.0, reproduced) -----------
    sw = base_py("swap")
    swc = os.path.join(sw, "uscha.config.json")
    write(os.path.join(sw, "backend-api", "other.py"),
          "import runpy" + NL + "runpy.run_path(" + DQ + "run_tests.py" + DQ + ", run_name="
          + DQ + "__main__" + DQ + ")" + NL)
    cfg = json.loads(io.open(swc, encoding="utf-8").read())
    cfg["defaults"]["test_command_python"] = [XPY, "other.py"]
    write(swc, json.dumps(cfg, indent=2) + NL)
    sw_run = q(sw, "test-run", "--repo", "backend-api")
    sh(sw, "git", "checkout", "--", "uscha.config.json")
    clean_steps(sw)
    commit_all(sw, "evidence of a swapped command")
    ph = phase(sw)
    acc = jq(sw, "readiness", "--json").get("acceptance") or {}
    ct = q(sw, "check-terminado")
    res["AC-GI-18"] = bool(sw_run.returncode == 0 and ph.returncode == 1
                           and "ran a different command than the one declared now" in ph.stdout
                           and acc.get("measured_closed") == []
                           and ct.returncode == 1 and "different command" in ct.stdout)
    why["AC-GI-18"] = "run rc=%s phase rc=%s closed=%r seal rc=%s" % (
        sw_run.returncode, ph.returncode, acc.get("measured_closed"), ct.returncode)

    # --- AC-GI-19: a FAILED or TIMEOUT run counts on NO surface -- acceptance and the seal read
    # the same verdict phase reads ---------------------------------------------------------------
    commit_all(f, "evidence of a failed run")
    acc_f = jq(f, "readiness", "--json").get("acceptance") or {}
    ct_f = q(f, "check-terminado")
    tm = base_py("timeout")
    write(os.path.join(tm, "backend-api", "slow.py"),
          "import runpy, time" + NL + "try:" + NL
          + "    runpy.run_path(" + DQ + "run_tests.py" + DQ + ", run_name=" + DQ + "__main__"
          + DQ + ")" + NL + "except SystemExit:" + NL + "    pass" + NL + "time.sleep(60)" + NL)
    cfg = json.loads(io.open(os.path.join(tm, "uscha.config.json"), encoding="utf-8").read())
    cfg["defaults"]["test_command_python"] = [XPY, "slow.py"]
    write(os.path.join(tm, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    tt = q(tm, "test-run", "--repo", "backend-api", "--timeout", "3")
    rec_t = (ledger(tm).get("test_runs") or [{}])[-1]
    clean_steps(tm)
    acc_t = jq(tm, "readiness", "--json").get("acceptance") or {}
    res["AC-GI-19"] = bool(acc_f.get("measured_closed") == [] and ct_f.returncode == 1
                           and "do not explain the failure" in ct_f.stdout
                           and tt.returncode == 1 and rec_t.get("status") == "TIMEOUT"
                           and phase(tm).returncode == 1 and acc_t.get("measured_closed") == [])
    why["AC-GI-19"] = "failed: closed=%r seal rc=%s | timeout: rc=%s status=%r closed=%r" % (
        acc_f.get("measured_closed"), ct_f.returncode, tt.returncode, rec_t.get("status"),
        acc_t.get("measured_closed"))

    # --- AC-GI-20: a report the run wrote, deleted afterwards, takes its siblings with it; and a
    # run recorded with no tree does not seal once git can answer --------------------------------
    dl = base_py("delete")
    write(os.path.join(dl, "backend-api", "two.py"),
          "import os" + NL + "os.makedirs(os.path.join(" + DQ + "reports" + DQ + ", " + DQ
          + "junit" + DQ + "), exist_ok=True)" + NL
          + "open(os.path.join(" + DQ + "reports" + DQ + ", " + DQ + "junit" + DQ + ", " + DQ
          + "a.xml" + DQ + "), " + DQ + "w" + DQ + ").write(" + DQ + "<testsuite tests=" + DQ
          + " + chr(34) + " + DQ + "1" + DQ + " + chr(34) + " + DQ + "><testcase name=" + DQ
          + " + chr(34) + " + DQ + "test_AC_01_x" + DQ + " + chr(34) + " + DQ + "/></testsuite>"
          + DQ + ")" + NL
          + "open(os.path.join(" + DQ + "reports" + DQ + ", " + DQ + "junit" + DQ + ", " + DQ
          + "b.xml" + DQ + "), " + DQ + "w" + DQ + ").write(" + DQ + "<testsuite tests=" + DQ
          + " + chr(34) + " + DQ + "1" + DQ + " + chr(34) + " + DQ + " failures=" + DQ
          + " + chr(34) + " + DQ + "1" + DQ + " + chr(34) + " + DQ + "><testcase name=" + DQ
          + " + chr(34) + " + DQ + "test_AC_02_y" + DQ + " + chr(34) + " + DQ
          + "><failure message=" + DQ + " + chr(34) + " + DQ + "x" + DQ + " + chr(34) + " + DQ
          + "/></testcase></testsuite>" + DQ + ")" + NL)
    cfg = json.loads(io.open(os.path.join(dl, "uscha.config.json"), encoding="utf-8").read())
    cfg["defaults"]["test_command_python"] = [XPY, "two.py"]
    write(os.path.join(dl, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    commit_all(dl, "declare the two-report command")
    q(dl, "test-run", "--repo", "backend-api")
    os.remove(os.path.join(dl, "backend-api", "reports", "junit", "b.xml"))
    q(dl, "snapshot", "--repo", "backend-api")
    clean_steps(dl)
    commit_all(dl, "evidence")
    ph_d = phase(dl)
    ct_d = q(dl, "check-terminado")
    # git, but no commit yet: the run records no tree. Built without a commit rather than by
    # deleting a .git -- git objects are read-only on Windows and rmtree refuses them (2.10.1)
    nt = base_py("nulltree", commit=False)
    q(nt, "test-run", "--repo", "backend-api")
    tree_n = (ledger(nt).get("test_runs") or [{}])[-1].get("tree")
    commit_all(nt, "everything")
    q(nt, "snapshot", "--repo", "backend-api")
    clean_steps(nt)
    commit_all(nt, "evidence")
    ct_n = q(nt, "check-terminado")
    res["AC-GI-20"] = bool(ph_d.returncode == 1 and "evidence missing or changed" in ph_d.stdout
                           and ct_d.returncode == 1 and tree_n is None
                           and ct_n.returncode == 1 and "no comparable tree" in ct_n.stdout)
    why["AC-GI-20"] = "deleted: phase rc=%s seal rc=%s | null tree=%r seal rc=%s %r" % (
        ph_d.returncode, ct_d.returncode, tree_n, ct_n.returncode, ct_n.stdout[-160:])

    # --- AC-GI-21: ordered mode -- a newest UNVERIFIED step is not replaced by an older verified
    # one (the audit's B-F1) ----------------------------------------------------------------------
    o = base_py("ordered", external=None)
    q(o, "test-run", "--repo", "backend-api")
    live = os.path.join(o, "uscha.config.json")
    cfg = json.loads(io.open(live, encoding="utf-8").read())
    cfg["defaults"]["qa_tools_external"] = list(TOOLS)
    write(live, json.dumps(cfg, indent=2) + NL)
    clean_steps(o)                               # iteration 1: every tool declared, verified
    ready_before = phase(o).returncode
    cfg["defaults"]["qa_tools_external"] = ["code-review", "improve"]
    write(live, json.dumps(cfg, indent=2) + NL)   # judgment-day is no longer resolvable
    q(o, "log-step", "--repo", "backend-api", "--tool", "judgment-day", "--iteration", "2",
      "--reported", "3", "--gated-reported", "3", "--tests-passed", "true")
    cv = q(o, "converged", "--repo", "backend-api")
    ph = phase(o)
    res["AC-GI-21"] = bool(ready_before == 0 and cv.returncode != 0 and ph.returncode == 1
                           and "latest judgment-day step" in ph.stdout
                           and "no fallback to an older verified step" in ph.stdout)
    why["AC-GI-21"] = "before=%s converged rc=%s phase rc=%s %r" % (
        ready_before, cv.returncode, ph.returncode, ph.stdout[-250:])

    # --- AC-GI-22: window mode -- unverified steps never converge (B-F2); verified clean steps
    # converge exactly as before (F2-10) ----------------------------------------------------------
    w = base_py("window", qa_order=False, external=None)
    q(w, "test-run", "--repo", "backend-api")
    logs = [q(w, "log-step", "--repo", "backend-api", "--tool", "nonexistent-tool",
              "--iteration", str(i), "--gated-reported", "0", "--files-changed", "0",
              "--tests-passed", "true").stdout for i in (1, 2, 3)]
    ph = phase(w)
    w2 = base_py("window-ok", qa_order=False)
    q(w2, "test-run", "--repo", "backend-api")
    clean_steps(w2)
    ph_ok = phase(w2)
    res["AC-GI-22"] = bool(all("does not count toward convergence" in x for x in logs)
                           and ph.returncode == 1 and "unverified step(s) in the window" in ph.stdout
                           and ph_ok.returncode == 0)
    why["AC-GI-22"] = "unverified rc=%s %r verified rc=%s" % (
        ph.returncode, ph.stdout[-200:], ph_ok.returncode)

    # --- AC-GI-31: phase re-derives per repo at read time; readiness agrees (A-F3) --------------
    t = base_py("two-repo", repos=("backend-api", "mobile-app"))
    for r in ("backend-api", "mobile-app"):
        q(t, "test-run", "--repo", r)
        clean_steps(t, repo=r)
    commit_all(t, "evidence")
    before = (phase(t, "backend-api").returncode, phase(t, "mobile-app").returncode)
    with io.open(os.path.join(t, "mobile-app", "mod.py"), "a", encoding="utf-8") as fh:
        fh.write("# edited after the run" + NL)
    pm, pb = phase(t, "mobile-app"), phase(t, "backend-api")
    by = jq(t, "readiness", "--json").get("by_repo") or {}
    m_f = (by.get("mobile-app") or {}).get("facts") or {}
    b_f = (by.get("backend-api") or {}).get("facts") or {}
    # what readiness must agree on is the WITNESS verdict (evidence_unattested); the separate
    # convergence flag also reads ADR-039 clock freshness, whose 1 s tolerance a fast machine
    # lands inside -- asserting it made the case depend on timing (macOS cells, 2.10.1)
    res["AC-GI-31"] = bool(before == (0, 0) and pm.returncode == 1 and pb.returncode == 0
                           and "mobile-app/mod.py" in pm.stdout
                           and m_f.get("evidence_unattested") and not b_f.get("evidence_unattested"))
    why["AC-GI-31"] = "before=%r mobile rc=%s backend rc=%s facts=%r" % (
        before, pm.returncode, pb.returncode, m_f.get("evidence_unattested"))

    # --- AC-GI-47: the SKILL text ---------------------------------------------------------------
    sk = [os.path.join(kit, ".claude", "skills", "uscha-devloop", "SKILL.md")]
    bodies = [io.open(p, encoding="utf-8").read() for p in sk]
    b = " ".join(bodies[0].split())             # prose wraps; the phrases must not depend on it
    need = ["PR-request protocol", "phase --require pr-ready", "ONE question",
            "DRAFT PR", "Never open a ready-for-review PR while the gate is red",
            "Pushing a branch is not opening a PR", "A QA step that could not run",
            "STOP and ask the human", "test-run --repo"]
    miss = [x for x in need if x not in b]
    res["AC-GI-47"] = not miss
    why["AC-GI-47"] = "missing=%r" % (miss,)


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".gi-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
