import io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
NL = chr(10)
CR, JD, IM = "code-review", "judgment-day", "improve"
FLOOR = (CR, JD, IM)
TMPS, BAD = [], []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-ss-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "T225_FAIL", "GIT_DIR", "GIT_WORK_TREE"):
    ENV.pop(_k, None)
RED = dict(ENV, T225_FAIL="1")
XPY = sys.executable.replace(chr(92), "/")
# a test command whose verdict the environment decides: green by default, red under T225_FAIL (the same code, two verdicts)
RUN = ("import os, sys, time" + NL
       + "os.makedirs('reports', exist_ok=True)" + NL
       + "bad = bool(os.environ.get('T225_FAIL'))" + NL
       + "open(os.path.join('reports', 'junit.xml'), 'w').write('<testsuite tests=\"1\" failures=\"%d\" timestamp=\"%r\">"
       + "<testcase name=\"t\">%s</testcase></testsuite>' % (1 if bad else 0, time.time(), '<failure message=\"x\"/>' if bad else ''))" + NL
       + "sys.exit(1 if bad else 0)" + NL)
WEIGHTS = {"acceptance": 0, "adr": 0, "coverage": 0, "static_gate": 0, "convergence": 1, "integration": 0}


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-ss-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def sh(d, *argv):
    p = subprocess.run(list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace", env=ENV)
    if p.returncode != 0:
        BAD.append("%s rc=%s %s" % (" ".join(argv[:3]), p.returncode, p.stdout[-120:]))
    return p


def q(d, *argv, env=None, merge=True):
    return run_q(d, *argv, eng=ENG, env=env or ENV, merge=merge)


def project(prefix):
    d = tmp(prefix)
    base = {"a.py": "v = 0" + NL, "run.py": RUN, ".gitignore": "__pycache__/" + NL, "README.md": "# p" + NL,
            "ACCEPTANCE.md": "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL}
    for name, body in base.items():
        write(os.path.join(d, name), body)
    cfg = {"defaults": {"qa_tools_external": list(FLOOR), "qa_tools_order": [CR], "test_command_python": [XPY, "run.py"],
                        "acceptance_file": "ACCEPTANCE.md", "readiness_weights": WEIGHTS},
           "repos": [{"name": "api", "path": ".", "type": "python"}], "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"],
                 ["git", "add", "-A"], ["git", "commit", "-qm", "base"], ["git", "branch", "-M", "main"],
                 ["git", "checkout", "-q", "-b", "feat"]):
        sh(d, *argv)
    p = q(d, "init", "--config", "uscha.config.json")
    if p.returncode != 0:
        BAD.append("init rc=%s %s" % (p.returncode, p.stdout[-160:]))
    return d


def run_tests(d, env=None):
    return q(d, "test-run", "--repo", "api", env=env)


def n_steps(d, tool):
    its = read_ledger(d)["repos"]["api"]["iterations"]
    return sum(1 for s in its if s.get("tool") == tool and s.get("category", "agent") == "agent")


def report(tool, rid):
    out = "# %s report %s%s%s" % (tool, rid, NL, NL)
    out += ("Scope: the diff under review, read end to end, with the callers of every changed function and the tests that "
            "cover them. Every finding below names its file:line and a reproduction." + NL + NL)
    return out + "reported: 0, gated (BLOCKER+CRITICAL+HIGH): 0" + NL


def rv_pass(d, tool, tests="true"):
    """One witnessed pass with its --findings report; returns the log-step process."""
    k = n_steps(d, tool) + 1
    full = os.path.join(d, ".uscha", "reviews", "%s-%d.md" % (tool, k))
    r = q(d, "review-start", "--repo", "api", "--tool", tool, "--iteration", str(k), "--json", merge=False)
    try:
        rid = json.loads(r.stdout)["id"]
    except (ValueError, KeyError):
        BAD.append("review-start rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return r
    write(full, report(tool, rid))
    return q(d, "log-step", "--repo", "api", "--tool", tool, "--iteration", str(k), "--reported", "0",
             "--gated-reported", "0", "--tests-passed", tests, "--review", rid, "--findings", full)


def floor_passes(d):
    return [rv_pass(d, t) for t in FLOOR]


def rjson(d):
    r = q(d, "readiness", "--json", "--verbose", merge=False)
    try:
        return json.loads(r.stdout or "{}")
    except ValueError:
        BAD.append("readiness --json rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return {}


def seal(d):
    return q(d, "check-terminado", merge=True)


def phase_rc(d):
    return q(d, "phase", "--repo", "api", "--require", "pr-ready", "--json", merge=False).returncode


def steps(d):
    return [s for s in read_ledger(d)["repos"]["api"]["iterations"] if s.get("category", "agent") == "agent"]


def runs(d):
    return read_ledger(d).get("test_runs") or []


def commit(d, name, body, msg="work"):
    write(os.path.join(d, name), body + NL)
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", msg)


def cap(j):
    return str(j.get("cap_reason") or "")


def case59():
    """The 2.25.3 incident, replayed: a red run, review steps logged over it, then a green run on the SAME code."""
    p = []
    d = project("c59")
    run_tests(d, env=RED)
    rs = floor_passes(d)
    st = steps(d)
    if len(st) != 3 or any(s.get("tests_passed") is not False for s in st):
        p.append("the steps over a failed run are not stamped red: %r" % [s.get("tests_passed") for s in st])
    # (A2) the step says it stamped red, and from which run
    if "TR-1" not in rs[0].stdout or "red" not in rs[0].stdout.lower() or "later green" not in rs[0].stdout:
        p.append("log-step does not warn that it stamped tests_passed=False from TR-1: %r" % rs[0].stdout[-300:])
    # (A4) the run's commit rides next to tests_source
    rn = runs(d)
    if st and (st[-1].get("tests_source") != "test-run TR-1" or not rn or st[-1].get("tests_commit") != rn[0].get("commit")
               or not st[-1].get("tests_commit")):
        p.append("the step does not record the run's commit beside tests_source: %r" % {k: st[-1].get(k) for k in ("tests_source", "tests_commit")})
    if seal(d).returncode == 0:
        p.append("SEALED over the failed run itself (control)")
    run_tests(d)                       # green, on the same code
    if [r.get("status") for r in runs(d)] != ["FAILED", "PASSED"]:
        p.append("fixture: expected FAILED then PASSED, got %r" % [r.get("status") for r in runs(d)])
    s1 = seal(d)
    if s1.returncode != 0 or "SEALED" not in s1.stdout:
        p.append("a green run on the same code does not clear the stale red step: rc=%s %r" % (s1.returncode, s1.stdout[-400:]))
    return not p, "; ".join(p[:4]) or "a green run on the same code supersedes a step stamped red from the failed run before it"


def case60():
    """What a green run does NOT supersede, and what the message names."""
    p = []
    # (a) a green run on DIFFERENT code supersedes nothing
    d = project("c60a")
    run_tests(d, env=RED)
    commit(d, "a.py", "v = 1")
    floor_passes(d)
    run_tests(d)
    s = seal(d)
    if s.returncode == 0 or "last agent step" not in s.stdout or "recorded red from test-run TR-1" not in s.stdout             or "a later green test-run on the same code clears it" not in s.stdout:
        p.append("a green run on other code cleared (or the gate lost its source): rc=%s %r" % (s.returncode, s.stdout[-300:]))
    # ... until a step is logged after the green run
    rv_pass(d, CR)
    if seal(d).returncode != 0:
        p.append("a step logged after the green run (stamped green) does not clear the gate: %r" % seal(d).stdout[-300:])
    # (b) red, green, red: the latest run decides
    e = project("c60b")
    run_tests(e, env=RED)
    floor_passes(e)
    run_tests(e)
    run_tests(e, env=RED)
    s = seal(e)
    if s.returncode == 0:
        p.append("SEALED with the latest run red")
    # (c) a CLAIM of red over a green run is the agent's pessimism: a later green run does not clear it
    f = project("c60c")
    run_tests(f)
    floor_passes(f)
    rv_pass(f, CR, tests="false")
    run_tests(f)
    st = steps(f)
    s = seal(f)
    if st[-1].get("tests_passed") is not False or s.returncode == 0 or "own --tests-passed false over green test-run TR-1" not in s.stdout:
        p.append("a red claim was cleared by a later run or the message hides it: rc=%s %r" % (s.returncode, s.stdout[-300:]))
    # (d) a failing snapshot keeps its own wording
    g = project("c60d")
    run_tests(g, env=RED)
    q(g, "snapshot", "--repo", "api")
    floor_passes(g)
    s = seal(g)
    if s.returncode == 0 or "red in the snapshot of api (1 failure)" not in s.stdout:
        p.append("the snapshot branch lost its wording or its count: %r" % s.stdout[-300:])
    return not p, "; ".join(p[:4]) or "other code, a later red run, a red claim and a failing snapshot are all still red, each by name"


def measured(fn):
    del BAD[:]
    try:
        return fn()
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, exc)


try:
    res["AC-QF-59"], why["AC-QF-59"] = measured(case59)
    res["AC-QF-60"], why["AC-QF-60"] = measured(case60)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".step-supersede-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
