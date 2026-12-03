import glob, io, json, os, shutil, subprocess, sys, tempfile, time
kit = os.path.abspath(sys.argv[1])
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
NL = chr(10)
PY = sys.executable
PYF = PY.replace(chr(92), "/")
OWN = tempfile.mkdtemp(prefix="uscha-hyg-")        # everything this block makes lives under one directory it removes at the end
res, why = {}, {}
UNMEASURED = []
HOME = os.path.join(OWN, "home")
os.makedirs(os.path.join(HOME, ".claude"))
BASE_ENV = dict(os.environ, HOME=HOME, USERPROFILE=HOME, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "GIT_DIR", "GIT_WORK_TREE",
           "USCHA_SUITE_TMP", "USCHA_BLOCK_TMP", "USCHA_SUITE_PARENT_TMP"):
    BASE_ENV.pop(_k, None)
N = [0]


def fresh_dir(label):
    N[0] += 1
    d = os.path.join(OWN, "%s-%d" % (label, N[0]))
    os.makedirs(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def run(cwd, argv, tdir, extra=None, timeout=300):
    env = dict(BASE_ENV, TEMP=tdir, TMP=tdir, TMPDIR=tdir)
    env.update(extra or {})
    return subprocess.run(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=timeout)


def out(p):
    return p.stdout.decode("utf-8", "replace")


def git(d, *a):
    return subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "commit.gpgsign=false"] + list(a), cwd=d,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=BASE_ENV)


SARIF = '{"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "gitleaks"}}, "results": []}]}'
STUB = ("import sys" + NL + "open(sys.argv[1], 'w').write(" + repr(SARIF) + ")" + NL)
CR_PY = ("import os" + NL + "open(os.environ['CR_LOG'], 'w').write(os.getcwd())" + NL)
HARNESS = ("import os, subprocess, sys" + NL + "here = os.path.dirname(os.path.abspath(__file__))" + NL
           + "subprocess.run([sys.executable, os.path.join(here, 'lib.py')], check=True)" + NL)


def project():
    d = fresh_dir("proj")
    cfg = {"defaults": {"qa_tools_external": ["code-review"], "qa_tools_order": ["code-review"]},
           "repos": [{"name": "api", "path": ".", "type": "python"}], "integration": {"enabled": False},
           "security": {"mode": "advisory", "scanners": {"secrets": [PYF, os.path.join(d, "stub.py").replace(chr(92), "/"), "{out}"]}}}
    for name, body in (("lib.py", "VALUE = 1" + NL), ("h.py", HARNESS), ("cr.py", CR_PY), ("stub.py", STUB),
                       ("gold.json", "{}" + NL), ("uscha.config.json", json.dumps(cfg, indent=2) + NL), (".gitignore", "__pycache__/" + NL)):
        write(os.path.join(d, name), body)
    for argv in (["init", "-q"], ["config", "core.autocrlf", "false"], ["add", "-A"], ["commit", "-qm", "base"]):
        git(d, *argv)
    p = run(d, [PY, ENG, "init", "--config", "uscha.config.json"], fresh_dir("t"))
    if p.returncode != 0:
        raise RuntimeError("init failed: " + out(p)[-200:])
    return d


def left(tdir):
    return sorted(os.listdir(tdir))


# every check returns (state, note): "ok" (measured, empty), "leak" (measured, something left), "unmeasured" (named, never silent)
def v_security_scan(d):
    t = fresh_dir("t")
    p = run(d, [PY, ENG, "security-scan", "--json"], t)
    try:
        sc = json.loads(out(p))
    except ValueError:
        return "leak", "security-scan did not answer (rc %s): %s" % (p.returncode, out(p)[-120:])
    runs = sc.get("scanners") or []
    if not runs or runs[0].get("status") != "ok":
        return "leak", "the stub scanner did not run: %r" % (runs[:1],)
    inside = glob.glob(os.path.join(d, ".uscha", "sec-tmp-*"))
    if left(t) or inside:
        return "leak", "left %r and %r" % (left(t), [os.path.basename(x) for x in inside])
    return "ok", ""


def v_cleanroom(d):
    t = fresh_dir("t")
    log = os.path.join(fresh_dir("log"), "cwd.txt")
    p = run(d, [PY, ENG, "cleanroom", "--repo", "api", "--run", '"%s" cr.py' % PYF], t, extra={"CR_LOG": log})
    if not os.path.isfile(log):
        return "leak", "the clean-room command did not run (rc %s): %s" % (p.returncode, out(p)[-160:])
    ran_in = os.path.realpath(io.open(log, encoding="utf-8").read())
    if not ran_in.startswith(os.path.realpath(t)):
        return "leak", "the clean-room tree was not under the redirected temp (%s)" % ran_in
    if left(t):
        return "leak", "left %r" % left(t)
    return "ok", ""


def v_golden_coverage(d):
    try:
        subprocess.run([PY, "-c", "import coverage"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (subprocess.CalledProcessError, OSError):
        return "unmeasured", "golden-coverage: coverage.py is not installed"
    t = fresh_dir("t")
    p = run(d, [PY, ENG, "golden-coverage", "--harness", "h.py", "--golden", "gold.json", "--dir", "."], t)
    if p.returncode != 0 or not os.path.isfile(os.path.join(d, "golden.coverage.json")):
        return "leak", "golden-coverage did not capture (rc %s): %s" % (p.returncode, out(p)[-160:])
    if left(t):
        return "leak", "left %r" % left(t)
    return "ok", ""


def v_model_check():
    mc = os.path.join(root, "tools", "model-check.py")
    if not os.path.isfile(mc) or not glob.glob(os.path.join(root, "docs", "*", "models", "models.json")):
        return "unmeasured", "model-check: tools/model-check.py or the model manifests are not in this tree"
    t = fresh_dir("t")
    marker = os.path.join(fresh_dir("mark"), "ran.txt")           # OUTSIDE the redirected temp: proves the stand-in TLC was started
    stub = os.path.join(fresh_dir("stub"), "tlc.py")
    write(stub, "open(%r, 'a').write('x')" % marker + NL + "print('Model checking completed. No error has been found.')" + NL)
    p = run(root, [PY, mc, "run", "--root", root, "--tier", "ci", "--tlc-cmd", PYF + " " + stub.replace(chr(92), "/")], t)
    text = out(p)
    if not os.path.isfile(marker) or "No error has been found" not in text:
        return "leak", "model-check did not run the stand-in TLC (marker %s, rc %s): %s" % (os.path.isfile(marker), p.returncode, text[-160:])
    if left(t):
        return "leak", "left %r" % left(t)
    return "ok", ""


def v_doctor(d):
    guard = os.path.join(kit, "hooks", "guard-pr-gate.py").replace(chr(92), "/")
    if " " in guard or not os.path.isfile(guard):
        return "unmeasured", "doctor: no plain guard path to register as a hook"
    write(os.path.join(d, ".claude", "settings.json"),
          json.dumps({"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": PYF + " " + guard}]}]}}))
    t = fresh_dir("t")
    p = run(d, [PY, ENG, "doctor", "--json"], t)
    try:
        rows = [r for r in json.loads(out(p)).get("checks") or [] if str(r.get("title")).startswith("hook guard-pr-gate")]
    except ValueError:
        return "leak", "doctor did not answer (rc %s): %s" % (p.returncode, out(p)[-120:])
    if not rows or "runs" not in rows[0].get("title", ""):
        return "unmeasured", "doctor: the registered hook was not probed here (%r)" % (rows[:1],)
    if left(t):
        return "leak", "left %r" % left(t)
    return "ok", ""


def case07():
    d = project()
    results = []
    # control: the same environment DOES receive a temp dir from a process that leaves one, so an empty directory below is a measurement
    tc = fresh_dir("t")
    run(d, [PY, "-c", "import tempfile; tempfile.mkdtemp(prefix='uscha-control-')"], tc)
    if len(left(tc)) != 1:
        return False, "control: a leaving process did not land in the redirected temp (%r)" % left(tc)
    for name, fn in (("security-scan", lambda: v_security_scan(d)), ("cleanroom", lambda: v_cleanroom(d)),
                     ("golden-coverage", lambda: v_golden_coverage(d)), ("model-check", v_model_check),
                     ("doctor", lambda: v_doctor(d))):
        try:
            results.append((name,) + fn())
        except Exception as exc:
            results.append((name, "leak", "raised %s: %s" % (type(exc).__name__, exc)))
    leaks = ["%s: %s" % (n, note) for n, s, note in results if s == "leak"]
    for n, s, note in results:
        if s == "unmeasured":
            UNMEASURED.append(note)
    if leaks:
        return False, "; ".join(leaks)
    if UNMEASURED:
        return None, "UNMEASURED: " + "; ".join(UNMEASURED)
    return True, "5 verbs left their temp empty"


# --- AC-TM-08: doctor reports stale uscha-* entries in the system temp, advisory, deletes nothing ---------------------------
def doctor_stale(d, tdir):
    p = run(d, [PY, ENG, "doctor", "--json"], tdir)
    try:
        doc = json.loads(out(p))
    except ValueError:
        return None, p.returncode, out(p)[-120:]
    return [r for r in doc.get("checks") or [] if "stale" in str(r.get("title")).lower() and "temp" in str(r.get("title")).lower()], p.returncode, ""


def case08():
    d = project()
    t = fresh_dir("t")
    base_rows, base_rc, err = doctor_stale(d, t)
    if base_rows is None:
        return False, "doctor --json: " + err
    old = time.time() - 72 * 3600
    made = {}
    for name, kind, aged in (("uscha-old-dir", "d", True), ("uscha-old-file", "f", True), ("uscha-fresh", "d", False),
                             ("other-old", "d", True), ("uscha-suite", "d", True)):
        full = os.path.join(t, name)
        if kind == "d":
            os.makedirs(full)
        else:
            open(full, "w").close()
        if aged:
            os.utime(full, (old, old))
        made[name] = full
    rows, rc, err = doctor_stale(d, t)
    p = []
    if rows is None:
        return False, "doctor --json: " + err
    if base_rows:
        p.append("a clean temp reports stale entries: %r" % base_rows)
    lead = (rows[0].get("title", "").split() or [""])[0] if len(rows) == 1 else ""
    if len(rows) != 1 or lead != "2" or rows[0].get("level") != "warn":
        p.append("the advisory is not one warn row whose leading count is exactly 2: %r" % rows)
    else:
        det = rows[0].get("detail", "").replace(t, "<temp>")   # the suite's own temp root is named uscha-suite-*: judge the entries, not the path
        if "uscha-old" not in det:
            p.append("the advisory does not name examples: %r" % det)
        for name in ("uscha-fresh", "other-old", "uscha-suite"):
            if name in det:
                p.append("the advisory names %s, which is not a stale uscha-* entry" % name)
    if rc != base_rc:
        p.append("the exit code moved (%s vs %s)" % (rc, base_rc))
    gone = [n for n, f in made.items() if not os.path.lexists(f)]
    if gone:
        p.append("doctor deleted %r" % gone)
    return not p, "; ".join(p)


try:
    for key, fn in (("AC-TM-07", case07), ("AC-TM-08", case08)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            import traceback
            res[key], why[key] = False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-300:].replace(NL, " | "))
finally:
    st.rmtree_robust(OWN)
sidecar(kit, ".engine-temp-cases.json", res)
bad = [k for k, v in res.items() if v is False]
if os.environ.get("T224_VERBOSE"):
    for k in sorted(why):
        print(k, res.get(k), why[k])
if bad:
    print("BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
else:
    print("OK %d cases%s" % (len(res), "" if res.get("AC-TM-07") is not None else " (AC-TM-07 " + why["AC-TM-07"] + ")"))
