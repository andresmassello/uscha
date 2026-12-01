import contextlib, glob, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_in
ENGDIR = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(ENGDIR, "qa_ledger.py")
NL = chr(10)
EXE = sys.executable.replace(chr(92), "/")
TMPS = []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-br-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER_LOCK_TIMEOUT", "USCHA_LEDGER"):
    ENV.pop(_k, None)
STAMP0 = 1700000000
RED_LINE = "exited 1 while its reports read green"

# A clean build: delete the report directory, regenerate fixed bytes, then give every report an
# EXPLICIT mtime_ns taken from the stamp file (the harness changes it before each run), so the
# recreated file differs from the old one in mtime_ns by construction on NTFS, ext and APFS.
SUITE = r"""
import os, sys
mode = open("mode").read().strip()
stamp = int(open("stamp").read())
d = os.path.join("reports", "junit")
if os.path.isdir(d):
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
os.makedirs(d, exist_ok=True)
GREEN = '<testsuite name="g" tests="1" failures="0"><testcase classname="c" name="g"/></testsuite>'
made = []
def put(name, body):
    p = os.path.join(d, name)
    open(p, "w").write(body)
    made.append(p)
put("TEST-green.xml", GREEN)
if mode == "red":
    put("TEST-flaky.xml", '<testsuite name="f" tests="1" failures="1"><testcase classname="c" name="f"><failure message="x"/></testcase></testsuite>')
else:
    put("TEST-flaky.xml", '<testsuite name="f" tests="1" failures="0"><testcase classname="c" name="f"/></testsuite>')
for p in made:
    os.utime(p, ns=(stamp * 10**9, stamp * 10**9))
sys.exit(1 if mode == "red" else 0)
"""

# One mutator, several shapes. noop touches nothing; inplace-new rewrites the green report in
# place with its own bytes and a new explicit mtime_ns; inplace-restore does the same and puts the
# old mtime_ns back; recreate-restore deletes and recreates it and restores the old mtime_ns;
# inplace-new-fail is inplace-new on every report, then exit 1.
MUTATE = r"""
import os, sys
mode = sys.argv[1]
stamp = int(open("stamp").read())
d = os.path.join("reports", "junit")
for name in sorted(os.listdir(d)):
    p = os.path.join(d, name)
    if mode == "noop" or (name != "TEST-green.xml" and mode != "inplace-new-fail"):
        continue
    st = os.stat(p)
    body = open(p, "rb").read()
    if mode == "recreate-restore":
        os.remove(p)
    with open(p, "wb") as fh:
        fh.write(body)
    if mode in ("inplace-restore", "recreate-restore"):
        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
    else:
        os.utime(p, ns=(stamp * 10**9, stamp * 10**9))
sys.exit(1 if mode == "inplace-new-fail" else 0)
"""


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-br-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


sh = lambda d, *argv: run_in(d, *argv, env=ENV)


def q(d, *argv):
    return subprocess.run([sys.executable, ENG] + list(argv), cwd=d, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                          env=ENV, timeout=240, stdin=subprocess.DEVNULL)


def text(p):
    return (p.stdout or "") + (p.stderr or "")


led = read_ledger


def set_config(d, command):
    path = os.path.join(d, "uscha.config.json")
    with io.open(path, encoding="utf-8") as fh:
        conf = json.load(fh)
    conf["repos"][0]["test_command"] = command
    write(path, json.dumps(conf, indent=2) + NL)


def fixture(prefix):
    d = tmp(prefix)
    write(os.path.join(d, "src", "app.py"), "x = 1" + NL)
    write(os.path.join(d, "suite.py"), SUITE)
    write(os.path.join(d, "mutate.py"), MUTATE)
    write(os.path.join(d, "mode"), "green")
    write(os.path.join(d, "stamp"), str(STAMP0))
    conf = {"project": "fx", "defaults": {"acceptance_file": "ACCEPTANCE.md"},
            "repos": [{"name": "backend-api", "path": ".", "type": "python",
                       "test_command": [EXE, "suite.py"]}],
            "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), json.dumps(conf, indent=2) + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL + NL + "- [ ] AC-01 - a" + NL)
    write(os.path.join(d, ".gitignore"), "QA-LEDGER*" + NL + "reports/" + NL + "mode" + NL + "stamp" + NL)
    for argv in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        sh(d, "git", *argv)
    p = q(d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    if p.returncode != 0:
        raise RuntimeError("init failed: " + text(p)[-200:])
    for argv in (["add", "-A"], ["commit", "-qm", "base"]):
        sh(d, "git", *argv)
    return d


def bump(d, n):
    write(os.path.join(d, "stamp"), str(STAMP0 + 10 * n))


def set_mode(d, mode):
    write(os.path.join(d, "mode"), mode)


def build_by_hand(d):
    p = sh(d, sys.executable, "suite.py")
    return p.returncode


def last_run(d):
    return (led(d).get("test_runs") or [None])[-1]


def paths(items):
    return sorted(x.get("path") if isinstance(x, dict) else x for x in items or [])


def run_report(d):
    r = last_run(d) or {}
    return "%s %s born=%s unchanged=%s" % (r.get("id"), r.get("status"), paths(r.get("reports")), paths(r.get("unchanged")))


def run_case(fn):
    try:
        ok, note = fn()
        return bool(ok), note
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, str(exc)[:200])


def case_br01():
    d = fixture("br01")
    set_mode(d, "red")
    bump(d, 1)
    r1 = q(d, "test-run", "--repo", "backend-api")
    set_mode(d, "green")
    bump(d, 2)
    r2 = q(d, "test-run", "--repo", "backend-api")
    L = led(d)
    runs = L.get("test_runs") or []
    tr2 = runs[-1] if len(runs) == 2 else {}
    both = paths(tr2.get("reports")) == ["reports/junit/TEST-flaky.xml", "reports/junit/TEST-green.xml"]
    tests = L["repos"]["backend-api"]["snapshots"][-1].get("tests") or {}
    stamped = [x.get("run") for x in tests.get("reports") or [] if str(x.get("path")).endswith("TEST-green.xml")]
    seal = q(d, "check-terminado")
    ok = (r1.returncode == 1 and r2.returncode == 0 and both and not tr2.get("unchanged")
          and stamped == ["TR-2"] and RED_LINE not in text(seal))
    return ok, "rc=%s/%s TR-2 born=%s unchanged=%s snapshot stamps green with %s; seal prints the red line=%s" % (
        r1.returncode, r2.returncode, paths(tr2.get("reports")), paths(tr2.get("unchanged")), stamped, RED_LINE in text(seal))


def case_br02():
    d = fixture("br02")
    built = build_by_hand(d)
    bump(d, 1)
    r = q(d, "test-run", "--repo", "backend-api")
    run = last_run(d) or {}
    ok = (built == 0 and r.returncode == 0 and run.get("status") == "PASSED" and not run.get("unchanged")
          and len(run.get("reports") or []) == 2)
    return ok, "hand build rc=%s test-run rc=%s %s" % (built, r.returncode, run_report(d))


def case_br03():
    d = fixture("br03")
    build_by_hand(d)
    set_config(d, [EXE, "mutate.py", "noop"])
    r = q(d, "test-run", "--repo", "backend-api")
    run = last_run(d) or {}
    ok = r.returncode == 2 and run.get("status") == "NO_REPORT" and not run.get("reports") and len(run.get("unchanged") or []) == 2
    return ok, "rc=%s %s" % (r.returncode, run_report(d))


def case_br04():
    d = fixture("br04")
    build_by_hand(d)
    future = (STAMP0 + 10 * 86400) * 10**9
    for p in glob.glob(os.path.join(d, "reports", "junit", "*.xml")):
        os.utime(p, ns=(future, future))
    set_config(d, [EXE, "mutate.py", "noop"])
    r = q(d, "test-run", "--repo", "backend-api")
    run = last_run(d) or {}
    ok = r.returncode == 2 and run.get("status") == "NO_REPORT" and not run.get("reports") and len(run.get("unchanged") or []) == 2
    return ok, "rc=%s %s" % (r.returncode, run_report(d))


def case_br05():
    d = fixture("br05")
    build_by_hand(d)
    set_config(d, [EXE, "mutate.py", "inplace-new"])
    bump(d, 1)
    r = q(d, "test-run", "--repo", "backend-api")
    run = last_run(d) or {}
    ok = (r.returncode == 0 and run.get("status") == "PASSED"
          and paths(run.get("reports")) == ["reports/junit/TEST-green.xml"])
    return ok, "rc=%s %s" % (r.returncode, run_report(d))


def case_br06():
    notes, oks = [], []
    # (a) in place, identical bytes, the old mtime_ns restored
    d = fixture("br06a")
    build_by_hand(d)
    set_config(d, [EXE, "mutate.py", "inplace-restore"])
    r = q(d, "test-run", "--repo", "backend-api")
    run = last_run(d) or {}
    named = "clean the report directory" in text(r)
    oks.append(r.returncode == 2 and run.get("status") == "NO_REPORT" and not run.get("reports")
               and len(run.get("unchanged") or []) == 2 and named)
    notes.append("a: rc=%s %s names the workaround=%s" % (r.returncode, run_report(d), named))
    # (b) delete and recreate, st_ino reads 0 (patched in this process), old mtime_ns restored
    d = fixture("br06b")
    build_by_hand(d)
    set_config(d, [EXE, "mutate.py", "recreate-restore"])
    sys.path.insert(0, ENGDIR)
    import qa_ledger as eng
    real_stat = os.stat

    class ZeroIno(object):
        def __init__(self, st):
            self._st = st

        def __getattr__(self, name):
            return 0 if name == "st_ino" else getattr(self._st, name)

        def __getitem__(self, i):
            return self._st[i]

    def stat0(*a, **k):
        return ZeroIno(real_stat(*a, **k))
    old = os.getcwd()
    os.chdir(d)
    out, err = io.StringIO(), io.StringIO()
    rc = 0
    os.stat = stat0
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            eng.main(["test-run", "--repo", "backend-api"])
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 0
    finally:
        os.stat = real_stat
        os.chdir(old)
    run = last_run(d) or {}
    named = "clean the report directory" in out.getvalue() + err.getvalue()
    oks.append(rc == 2 and run.get("status") == "NO_REPORT" and not run.get("reports")
               and len(run.get("unchanged") or []) == 2 and named)
    notes.append("b: rc=%s %s names the workaround=%s" % (rc, run_report(d), named))
    return all(oks), "; ".join(notes)


def case_br07():
    d = fixture("br07")
    set_mode(d, "green")
    r1 = q(d, "test-run", "--repo", "backend-api")
    set_config(d, [EXE, "mutate.py", "inplace-new-fail"])
    bump(d, 1)
    r2 = q(d, "test-run", "--repo", "backend-api")
    seal = q(d, "check-terminado")
    t = text(seal)
    ok = r1.returncode == 0 and r2.returncode == 1 and RED_LINE in t and "run TR-2" in t
    return ok, "rc=%s/%s gate names TR-2 exit 1=%s | %s" % (
        r1.returncode, r2.returncode, RED_LINE in t and "run TR-2" in t, t[-240:].replace(NL, " "))


def measure():
    res["AC-BR-01"], why["AC-BR-01"] = run_case(case_br01)
    res["AC-BR-02"], why["AC-BR-02"] = run_case(case_br02)
    res["AC-BR-03"], why["AC-BR-03"] = run_case(case_br03)
    res["AC-BR-04"], why["AC-BR-04"] = run_case(case_br04)
    res["AC-BR-05"], why["AC-BR-05"] = run_case(case_br05)
    res["AC-BR-06"], why["AC-BR-06"] = run_case(case_br06)
    res["AC-BR-07"], why["AC-BR-07"] = run_case(case_br07)


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".br-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
