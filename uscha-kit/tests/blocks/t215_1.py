import contextlib, importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
IMPL = os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py")
NL = chr(10)
CR, JD, IM = "code-review", "judgment-day", "improve"
FLOOR = (CR, JD, IM)
TMPS, BAD = [], []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-qf2-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER"):
    ENV.pop(_k, None)
XPY = sys.executable.replace(chr(92), "/")
RUN = ("import os, sys, time" + NL
       + "os.makedirs('reports', exist_ok=True)" + NL
       + "open(os.path.join('reports', 'junit.xml'), 'w').write('<testsuite tests=\"1\" failures=\"0\" timestamp=\"%r\">"
       + "<testcase name=\"t\"/></testsuite>' % time.time())" + NL)
WEIGHTS = {"acceptance": 0, "adr": 0, "coverage": 0, "static_gate": 0, "convergence": 1, "integration": 0}

FACTS = {"_derivation": {"skills": "SKILL.md inventory"}, "skills": {"count": 9}, "version": "1.0.0"}
MARKET = {"name": "m", "plugins": [{"name": "p", "version": "1.0.0", "source": "./k"}]}
PKG = {"name": "pkg", "version": "1.0.0", "scripts": {"t": "x"}}
CLAIMS = "<p>The kit ships 9 skills.</p>" + NL + "<p>Plain prose.</p>" + NL


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-qf2-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def js(o):
    return json.dumps(o, indent=2) + NL


def sh(d, *argv):
    p = subprocess.run(list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace", env=ENV)
    if p.returncode != 0:
        BAD.append("%s rc=%s %s" % (" ".join(argv[:3]), p.returncode, p.stdout[-120:]))
    return p


def q(d, *argv, merge=True):
    return run_q(d, *argv, eng=ENG, env=ENV, merge=merge)


def project(prefix):
    d = tmp(prefix)
    base = {"a.py": "v = 0" + NL, "run.py": RUN, ".gitignore": "__pycache__/" + NL, "README.md": "# p" + NL,
            "test_a.py": "def test_a():" + NL + "    assert True" + NL,
            "ACCEPTANCE.md": "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL,
            "VERSION": "1.0.0" + NL, "pkg.json": js(PKG), "market/marketplace.json": js(MARKET),
            "SYSTEM-FACTS.json": js(FACTS), "docs/claims.html": CLAIMS}
    for name, body in base.items():
        write(os.path.join(d, name), body)
    dflt = {"qa_tools_external": list(FLOOR), "qa_tools_order": [CR], "test_command_python": [XPY, "run.py"],
            "acceptance_file": "ACCEPTANCE.md", "readiness_weights": WEIGHTS}
    cfg = {"defaults": dflt, "repos": [{"name": "api", "path": ".", "type": "python"}], "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), js(cfg))
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"],
                 ["git", "add", "-A"], ["git", "commit", "-qm", "base"], ["git", "branch", "-M", "main"],
                 ["git", "checkout", "-q", "-b", "feat"]):
        sh(d, *argv)
    if q(d, "init", "--config", "uscha.config.json").returncode != 0:
        BAD.append("init failed")
    q(d, "test-run", "--repo", "api")
    return d


def n_steps(d, tool):
    its = read_ledger(d)["repos"]["api"]["iterations"]
    return sum(1 for s in its if s.get("tool") == tool and s.get("category", "agent") == "agent")


def rv_pass(d, tool):
    n = n_steps(d, tool) + 1
    full = os.path.join(d, ".uscha", "reviews", "%s-%d.md" % (tool, n))
    r = q(d, "review-start", "--repo", "api", "--tool", tool, "--iteration", str(n), "--json", merge=False)
    try:
        rid = json.loads(r.stdout)["id"]
    except (ValueError, KeyError):
        BAD.append("review-start rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return
    write(full, ("# %s report %s%s%sScope: the diff under review, read end to end, with the callers of every changed function and "
                 "the tests that cover them. Every finding below names its file:line and a reproduction.%s%sreported: 0, gated "
                 "(BLOCKER+CRITICAL+HIGH): 0%s") % (tool, rid, NL, NL, NL, NL, NL))
    q(d, "log-step", "--repo", "api", "--tool", tool, "--iteration", str(n), "--reported", "0", "--gated-reported", "0",
      "--tests-passed", "true", "--review", rid, "--findings", full)


def passes(d):
    for t in FLOOR:
        rv_pass(d, t)


def readiness(d):
    r = q(d, "readiness", "--json", "--verbose", merge=False)
    try:
        return json.loads(r.stdout or "{}")
    except ValueError:
        BAD.append("readiness --json rc=%s" % r.returncode)
        return {}


def states(d):
    f = ((((readiness(d).get("completion") or {}).get("repos") or {}).get("api") or {}).get("floor") or {})
    return dict((t, (f.get(t) or {}).get("state")) for t in FLOOR)


def holds(d):
    return all(v == "pass" for v in states(d).values())


def ritual(d, edits):
    """What the release script's X commit carries: edits written into the tree, then ONE commit of the working tree."""
    for rel, body in edits.items():
        write(os.path.join(d, rel), body)
    # what the release script tells the engine (ADR-070 amendment of 2026-12-02): the paths of this bump
    rec = ["release-bump", "--version", "1.0.1"]
    for rel in ("VERSION", "pkg.json", "market/marketplace.json"):
        if rel in edits:
            rec += ["--version-path", rel]
    if "SYSTEM-FACTS.json" in edits:
        rec += ["--facts-path", "SYSTEM-FACTS.json"]
    if "docs/claims.html" in edits:
        rec += ["--claims-path", "docs/claims.html"]
    if len(rec) > 3:
        q(d, *rec)
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", "X")


def bump(version):
    pkg = dict(PKG, version=version)
    mk = json.loads(json.dumps(MARKET))
    mk["plugins"][0]["version"] = version
    return {"VERSION": version + NL, "pkg.json": js(pkg), "market/marketplace.json": js(mk)}


# --- AC-QF-13: a pass is compared by CONTENT, not by commit ---------------------------------------------
def case13():
    p = []
    d = project("c13")
    write(os.path.join(d, "a.py"), "v = 1" + NL)            # uncommitted when the passes run
    passes(d)
    if not holds(d):
        p.append("three passes over the dirty tree do not hold: %r" % states(d))
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", "commit exactly what was reviewed")
    if not holds(d):
        p.append("committing exactly the reviewed tree invalidated the passes: %r" % states(d))
    sh(d, "git", "commit", "-q", "--allow-empty", "-m", "empty")
    if not holds(d):
        p.append("an empty commit invalidated the passes: %r" % states(d))
    write(os.path.join(d, "a.py"), "v = 2" + NL)
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", "one byte of code")
    if holds(d) or states(d)[CR] == "pass":
        p.append("a code edit after the passes did not invalidate them: %r" % states(d))
    return not p, "; ".join(p) or "committing the reviewed tree keeps the passes, one code edit drops them"


# --- AC-QF-14: the ritual's version bump and the derived facts file are not a code change ---------------
def case14():
    p = []
    d = project("c14")
    passes(d)
    ritual(d, dict(bump("1.0.1"), **{"SYSTEM-FACTS.json": js(dict(FACTS, version="1.0.1", skills={"count": 10}))}))
    if not holds(d):
        p.append("the bump (VERSION, a JSON version, a nested plugin version) and the regenerated facts file invalidated: %r" % states(d))
    # a version file of another shape is code
    for tag, edits in (
            ("a version bump with another key changed", {"pkg.json": js(dict(PKG, version="1.0.2", scripts={"t": "y"}))}),
            ("a version value that is not a version string", {"pkg.json": js(dict(PKG, version="1.0.2-" + "x" * 3, name="q"))}),
            ("a second line in VERSION", {"VERSION": "1.0.2" + NL + "extra" + NL}),
            ("a JSON edit that is not the version", {"pkg.json": js(dict(PKG, version="1.0.1", name="other"))}),
            ("a facts file without its derivation", {"SYSTEM-FACTS.json": js({"skills": {"count": 99}})}),
            ("code beside the bump", {"a.py": "v = 3" + NL, "VERSION": "1.0.3" + NL})):
        e = project("c14n")
        passes(e)
        ritual(e, edits)
        if holds(e):
            p.append("%s did not invalidate the passes" % tag)
    return not p, "; ".join(p) or "the bump and the derived facts keep the passes; any other edit drops them"


# --- AC-QF-15: a rewrite of the claims `facts --write` makes is not a code change -----------------------
def case15():
    p = []
    d = project("c15")
    passes(d)
    ritual(d, {"docs/claims.html": CLAIMS.replace("9 skills", "10 skills")})
    if not holds(d):
        p.append("a claims-only rewrite of a committed page invalidated the passes: %r" % states(d))
    # the page was uncommitted, with other edits, when the passes ran: its content at the pass is what is compared
    e = project("c15d")
    write(os.path.join(e, "docs", "claims.html"), CLAIMS + "<p>Written with the feature.</p>" + NL)
    passes(e)
    ritual(e, {"docs/claims.html": (CLAIMS + "<p>Written with the feature.</p>" + NL).replace("9 skills", "10 skills")})
    if not holds(e):
        p.append("a claims-only rewrite of a page that was dirty at the pass invalidated: %r" % states(e))
    n = project("c15n")
    passes(n)
    ritual(n, {"docs/claims.html": CLAIMS.replace("9 skills", "10 skills").replace("Plain prose", "Other prose")})
    if holds(n):
        p.append("a claim rewrite with a prose edit beside it kept the passes")
    m = project("c15m")
    passes(m)
    ritual(m, {"docs/claims.html": CLAIMS + "<p>Now 10 skills.</p>" + NL})
    if holds(m):
        p.append("a new line carrying a claim kept the passes")
    return not p, "; ".join(p) or "claim tokens are masked on both sides, a prose edit still drops the pass"


# --- AC-QF-16: the comparison costs no git launch when nothing moved, and one more when something did -----
def launches(d, argv):
    spec = importlib.util.spec_from_file_location("uscha_engine_qf2", IMPL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    real_run, calls = subprocess.run, []

    def counting(cmd, *a, **k):
        if isinstance(cmd, (list, tuple)) and cmd and os.path.basename(str(cmd[0])).lower() in ("git", "git.exe"):
            calls.append(list(cmd))
        return real_run(cmd, *a, **k)
    here = os.getcwd()
    subprocess.run = counting
    try:
        os.chdir(d)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                mod.main(list(argv))
            except SystemExit:
                pass
    finally:
        subprocess.run = real_run
        os.chdir(here)
    return calls


def case16():
    p = []
    d = project("c16")
    passes(d)
    base = len(launches(d, ["readiness", "--json"]))
    ritual(d, dict(bump("1.0.1"), **{"docs/claims.html": CLAIMS.replace("9 skills", "10 skills")}))
    calls = launches(d, ["readiness", "--json"])
    # 5 clean; the stamps' tree listings, one hash-object and a second diff are what ANY moved path costs (not new); the one
    # launch this rule adds is the batch read of the old bytes -> ceiling 10 (measured 10); round 3 adds the one `git ls-files -v`
    # of the index flags (AC-QF-40) -> ceiling 11 (measured 11), moved by exactly that launch
    # round 4 (AC-QF-56): plus the one buffered `cat-file --batch` of the committed .gitignore files -> ceiling 12, moved by that launch
    if len(calls) > 12:
        p.append("readiness after the ritual launched %d git processes, %d before it (ceiling 12)" % (len(calls), base))
    # nothing hashed in Python: the old content comes from ONE git cat-file, and only because something moved
    cats = [c for c in calls if "cat-file" in c and "--buffer" not in c]
    if len(cats) > 1:
        p.append("%d cat-file launches for one command (one batch allowed)" % len(cats))
    e = project("c16n")
    passes(e)
    before = launches(e, ["readiness", "--json"])
    sh(e, "git", "commit", "-q", "--allow-empty", "-m", "nothing moved")
    after = launches(e, ["readiness", "--json"])
    if len(after) > len(before) + 1 or any("cat-file" in c and "--buffer" not in c for c in after):
        p.append("with nothing moved readiness launched %d (was %d), cat-file %s" % (
            len(after), len(before), any("cat-file" in c and "--buffer" not in c for c in after)))
    f = project("c16f")
    passes(f)
    write(os.path.join(f, "a.py"), "v = 7" + NL)
    if any("cat-file" in c and "--buffer" not in c for c in launches(f, ["readiness", "--json"])):
        p.append("a plain code edit (no version file, no claim token) paid for a cat-file read")
    return not p, "; ".join(p) or "no extra launch when nothing moved or a plain file moved, one batch read when a candidate did (%d -> %d)" % (base, len(calls))


# --- AC-QF-17: end to end through the real ritual -- three passes on the reviewed tree, then X, then the seal ----
def case17():
    p = []
    src = io.open(os.path.join(kit, "tests", "blocks", "t151_1.py"), encoding="utf-8").read().split("def measure():")[0]
    ns = {"__name__": "t151_fixture"}
    exec(compile(src, "t151_fixture", "exec"), ns)
    try:
        d = ns["fixture"]()
        sh_ = ns["sh"]
        qa = [sys.executable, "uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py"]
        # the stand-in suite of the fixture records nothing: the passes are this case's, taken BEFORE the ritual
        ns["write"](d, "fake-suite.py", "import os, time" + NL + "os.makedirs(os.path.join('reports', 'junit'), exist_ok=True)" + NL
                    + "open(os.path.join('reports', 'junit', 'TEST-fake.xml'), 'w').write('<testsuite tests=\"1\" timestamp=\"%r\">"
                    + "<testcase name=\"t\"/></testsuite>' % time.time())" + NL
                    + "print('RESULT: 7 ok ' + chr(183) + ' 0 fail')" + NL + "print('ACCEPTANCE: 5/5 criteria measured green')" + NL)
        r = sh_(d, *(qa + ["facts", "--out", "SYSTEM-FACTS.json"]))
        if r.returncode != 0 or not os.path.isfile(os.path.join(d, "SYSTEM-FACTS.json")):
            p.append("the fixture could not derive its facts file: %s" % r.stdout[-120:])
        sh_(d, "git", "add", "-A")
        sh_(d, "git", "commit", "-qm", "suite stand-in and the facts the ritual regenerates")
        ns["write"](d, "src/app.py", "x = 1" + NL + "# the feature under review" + NL)      # uncommitted when reviewed
        for tool in FLOOR:
            r = sh_(d, *(qa + ["review-start", "--repo", "uscha", "--tool", tool, "--iteration", "1", "--json"]))
            try:
                rid = json.loads(r.stdout)["id"]
            except (ValueError, KeyError):
                p.append("review-start failed: %s" % r.stdout[-120:])
                continue
            rep = os.path.join(".uscha", "reviews", tool + "-" + rid + ".md")
            ns["write"](d, rep.replace(os.sep, "/"), "# report " + tool + " " + rid + NL + NL + "Scope: the diff under review, read end to end, with the callers of every changed function and the tests that cover them. Every finding below names its file:line and a reproduction." + NL + NL + "reported: 0, gated (BLOCKER+CRITICAL+HIGH): 0" + NL)
            sh_(d, *(qa + ["log-step", "--repo", "uscha", "--tool", tool, "--iteration", "1", "--reported", "0", "--gated-reported", "0", "--review", rid, "--findings", rep]))
        # ADR-073 amendment D: the static condition of the floor is a witnessed run over the reviewed tree, taken with the passes
        sh_(d, *(qa + ["static-run", "--repo", "uscha"]))
        rel = ns["rel_run"](d, "1.0.1", "--message-file", "msg.txt")
        if rel.returncode != 0 or "REFUSED" in rel.stdout or "SEALED" not in rel.stdout:
            p.append("the ritual did not seal: rc=%s %s" % (rel.returncode, rel.stdout[-300:]))
        seal = sh_(d, *(qa + ["check-terminado"]))
        if seal.returncode != 0:
            p.append("check-terminado after the ritual: rc=%s %s" % (seal.returncode, seal.stdout[-200:]))
        led = json.load(io.open(os.path.join(d, "QA-LEDGER.json"), encoding="utf-8"))
        if sum(1 for s in led["repos"]["uscha"]["iterations"] if s.get("findings")) != 3:
            p.append("the ledger does not carry exactly the three passes taken before X")
    finally:
        for t in ns["TMPS"]:
            shutil.rmtree(t, ignore_errors=True)
    return not p, "; ".join(p) or "three passes on the reviewed tree, the ritual's X, the seal: SEALED"


def measured(fn):
    del BAD[:]
    try:
        ok, msg = fn()
        return (ok and not BAD), msg + ("" if not BAD else " bad=%r" % BAD[:2])
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, exc)


try:
    res["AC-QF-13"], why["AC-QF-13"] = measured(case13)
    res["AC-QF-14"], why["AC-QF-14"] = measured(case14)
    res["AC-QF-15"], why["AC-QF-15"] = measured(case15)
    res["AC-QF-16"], why["AC-QF-16"] = measured(case16)
    res["AC-QF-17"], why["AC-QF-17"] = measured(case17)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".quality-floor2-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T215_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
