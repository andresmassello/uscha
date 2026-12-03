import io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
NL = chr(10)
CR = "code-review"
TMPS, BAD = [], []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-mg2-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "GIT_DIR", "GIT_WORK_TREE"):
    ENV.pop(_k, None)
XPY = sys.executable.replace(chr(92), "/")
RUN = ("import os, sys, time" + NL
       + "os.makedirs('reports', exist_ok=True)" + NL
       + "open(os.path.join('reports', 'junit.xml'), 'w').write('<testsuite tests=\"1\" failures=\"0\" timestamp=\"%r\">"
       + "<testcase name=\"t\"/></testsuite>' % time.time())" + NL)
PKG = {"name": "pkg", "version": "1.0.0"}


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-mg2-" + prefix + "-")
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


def project(prefix, files=None, gitignore="__pycache__/" + NL):
    d = tmp(prefix)
    base = {"a.py": "v = 0" + NL, "run.py": RUN, ".gitignore": gitignore, "VERSION": "1.0.0" + NL, "pkg.json": js(PKG)}
    base.update(files or {})
    for name, body in base.items():
        write(os.path.join(d, name), body)
    cfg = {"defaults": {"qa_tools_external": [CR], "qa_tools_order": [CR], "test_command_python": [XPY, "run.py"]},
           "repos": [{"name": "api", "path": ".", "type": "python"}], "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), js(cfg))
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"],
                 ["git", "config", "core.autocrlf", "false"], ["git", "add", "-A"], ["git", "commit", "-qm", "base"],
                 ["git", "branch", "-M", "main"], ["git", "checkout", "-q", "-b", "feat"]):
        sh(d, *argv)
    r = q(d, "init", "--config", "uscha.config.json")
    if r.returncode != 0:
        BAD.append("init failed rc=%s %s" % (r.returncode, (r.stdout or "")[-200:]))
    return d


def tests(d):
    q(d, "test-run", "--repo", "api")


def review(d, n=1):
    r = q(d, "review-start", "--repo", "api", "--tool", CR, "--iteration", str(n), "--json", merge=False)
    try:
        rid = json.loads(r.stdout)["id"]
    except (ValueError, KeyError):
        BAD.append("review-start rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return
    q(d, "log-step", "--repo", "api", "--tool", CR, "--iteration", str(n), "--reported", "0", "--gated-reported", "0",
      "--tests-passed", "true", "--review", rid)


def commit(d, msg="X"):
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", msg)


def drift_ids(d):
    r = q(d, "drift", "--json", merge=False)
    try:
        b = json.loads(r.stdout).get("blocking") or []
    except ValueError:
        BAD.append("drift rc=%s %s" % (r.returncode, r.stdout[-100:]))
        return None
    return sorted(i.get("id") for i in b)


# --- AC-MG-25: signal 2 excuses what the floor excuses (the release bump) and the ledger's own commits ---------------------
def case25():
    p = []
    d = project("c25")
    tests(d)
    review(d)
    if drift_ids(d) != []:
        p.append("not clean after a run and a review: %r" % drift_ids(d))
    # the ritual: bump the version surfaces, record them, commit X; then a test-run and the ledger commit X+1
    write(os.path.join(d, "VERSION"), "1.0.1" + NL)
    write(os.path.join(d, "pkg.json"), js(dict(PKG, version="1.0.1")))
    rc = q(d, "release-bump", "--version", "1.0.1", "--version-path", "VERSION", "--version-path", "pkg.json").returncode
    if rc != 0:
        p.append("release-bump rc=%s" % rc)
    commit(d, "X")
    tests(d)
    commit(d, "X+1 ledger")
    got = drift_ids(d)
    if got != []:
        p.append("the ritual's own commits block signal 2: %r" % got)
    # teeth: a version path edited AFTER the record, a code change and a new tracked file all still count
    for name, body, what in (("VERSION", "1.0.9" + NL, "a recorded path edited after the record"),
                             ("a.py", "v = 7" + NL, "a code edit"), ("data.cfg", "k=1" + NL, "a new tracked file")):
        e = project("c25" + name[0])
        tests(e)
        review(e)
        if name == "VERSION":
            write(os.path.join(e, name), "1.0.1" + NL)
            q(e, "release-bump", "--version", "1.0.1", "--version-path", "VERSION")
            commit(e, "X")
        write(os.path.join(e, name), body)
        commit(e, "after")
        tests(e)
        g = drift_ids(e)
        if "commit-after-review" not in (g or []):
            p.append("%s no longer blocks: %r" % (what, g))
    return not p and not BAD, "; ".join(p) + (" bad=%r" % BAD[:2] if BAD else "")


# --- AC-MG-26: a tool cache that ignores itself is not code; a self-hiding .gitignore anywhere else still is ---------------
def case26():
    p = []
    d = project("c26")
    tests(d)
    cache = "# Automatically created by: mypy" + NL + NL + "*" + NL
    for i in range(3):
        write(os.path.join(d, ".mypy_cache", "3.11", "m%d.data.json" % i), "{}" + NL)
    write(os.path.join(d, ".mypy_cache", ".gitignore"), cache)
    write(os.path.join(d, "sub", ".pytest_cache", "v", "x"), "1" + NL)
    write(os.path.join(d, "sub", ".pytest_cache", ".gitignore"), cache)
    got = drift_ids(d)
    if got != []:
        p.append("tool caches that ignore themselves read as changed code: %r" % got)
    # teeth: the same self-hiding file in a directory that is not a tool cache, a rule other than `*`, and a cache with no
    # .gitignore at all are all still code
    for rel, body, what in ((os.path.join("src", ".gitignore"), cache, "a self-hiding .gitignore in src/"),
                            (os.path.join(".mypy_cache", ".gitignore"), "*.pyc" + NL, "a cache whose .gitignore is not `*`"),
                            (os.path.join(".mypy_cache", "x.json"), "{}" + NL, "a cache with no .gitignore")):
        e = project("c26" + what[2])
        tests(e)
        if what.startswith("a self-hiding"):
            write(os.path.join(e, "src", "b.py"), "w = 1" + NL)
        else:
            write(os.path.join(e, ".mypy_cache", "x.json"), "{}" + NL)
        if what.startswith("a cache whose"):
            write(os.path.join(e, rel), body)
        elif what.startswith("a self-hiding"):
            write(os.path.join(e, rel), body)
        g = drift_ids(e)
        if "code-after-test-run" not in (g or []):
            p.append("%s no longer counts: %r" % (what, g))
    # a nested .gitignore that is COMMITTED is honoured the way git does (the pre-existing rule), whatever the directory is called
    f = project("c26f", files={"gen/.gitignore": "out/" + NL, "gen/keep.py": "k = 1" + NL})
    tests(f)
    write(os.path.join(f, "gen", "out", "o.py"), "o = 1" + NL)
    if drift_ids(f) != []:
        p.append("a committed nested .gitignore is not honoured: %r" % drift_ids(f))
    return not p and not BAD, "; ".join(p) + (" bad=%r" % BAD[:2] if BAD else "")


def measured(fn):
    del BAD[:]
    try:
        ok, msg = fn()
        return ok, msg
    except Exception as exc:
        import traceback
        return False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-300:].replace(NL, " | "))


CASES = [("AC-MG-25", case25), ("AC-MG-26", case26)]
try:
    for _k, _fn in CASES:
        res[_k], why[_k] = measured(_fn)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".hygiene-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
