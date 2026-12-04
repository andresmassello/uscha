import importlib.util, io, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
TOOL = os.path.join(root, "tools", "check-bare-shell.py")
res, why, TMPS = {}, {}, []
NL = chr(10)


def load():
    spec = importlib.util.spec_from_file_location("check_bare_shell", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def case31():
    if not os.path.isfile(TOOL):
        return None, "tools/check-bare-shell.py is not in this tree (an extracted kit has no tools/): UNMEASURED"
    m = load()
    flagged = {
        "run list": 'import subprocess' + NL + 'subprocess.run(["bash", "-c", "true"])' + NL,
        "popen tuple": 'import subprocess' + NL + 'p = subprocess.Popen(("sh", "-c", "true"))' + NL,
        "check_output args=": 'import subprocess' + NL + 'subprocess.check_output(args=["bash", "x.sh"])' + NL,
        "shell string": 'import subprocess' + NL + 'subprocess.run("bash x.sh", shell=True)' + NL,
        "os.system": 'import os' + NL + 'os.system("sh -c true")' + NL,
        "os.execvp": 'import os' + NL + 'os.execvp("bash", ["bash"])' + NL,
        "bare Popen": 'from subprocess import Popen' + NL + 'Popen(["bash"])' + NL,
        "module alias": 'import subprocess as sp' + NL + 'sp.run(["bash", "-c", "true"])' + NL,
        "from-import run": 'from subprocess import run' + NL + 'run(["sh", "-c", "true"])' + NL,
        "from-import alias": 'from subprocess import check_output as co' + NL + 'co(["bash"])' + NL,
        "os alias": 'import os as o' + NL + 'o.system("bash -c true")' + NL,
        "upper-case BASH.EXE": 'import subprocess' + NL + 'subprocess.run(["BASH.EXE", "-c", "true"])' + NL,
        "star import subprocess": 'from subprocess import *' + NL + 'run(["bash"])' + NL,
        "star import os": 'from os import *' + NL + 'system("sh -c true")' + NL,
        "bash.exe": 'import subprocess' + NL + 'subprocess.run(["bash.exe", "-c", "true"])' + NL,
        "multi-line call": 'import subprocess' + NL + 'subprocess.run(' + NL + '    ["bash",' + NL + '     "-c", "true"],' + NL + '    check=True)' + NL,
    }
    clean = {
        "resolved path": 'import subprocess' + NL + 'b = find()' + NL + 'subprocess.run([b, "-c", "true"])' + NL,
        "python argv": 'import subprocess, sys' + NL + 'subprocess.run([sys.executable, "-c", "pass"])' + NL,
        # the guard-input fixtures of t209 / t214: strings that are parsed, never launched
        "fixture list": 'CASES = ["bash -c rm -rf x", "sh -c ls", "bash"]' + NL + 'for c in CASES:' + NL + '    check(c)' + NL,
        "string constant": 'SHELL = "bash"' + NL + 'x = which("bash")' + NL,
        "fixture passed to a parser": 'guard(["bash", "-c", "x"])' + NL,
        "run that is not subprocess": 'def run(a):' + NL + '    pass' + NL + 'run(["bash"])' + NL,
        "hatch same line": 'import subprocess' + NL + 'subprocess.run(["bash", "-c", "true"])  # bare-shell: ok -- the PATH shell is the subject' + NL,
        "hatch line above": 'import subprocess' + NL + '# bare-shell: ok -- measuring the PATH shell' + NL + 'subprocess.run(["sh"])' + NL,
        "hatch inside the call": 'import subprocess' + NL + 'subprocess.run(' + NL + '    ["bash"],  # bare-shell: ok -- a PATH probe' + NL + '    check=True)' + NL,
    }
    p = []
    for name, src in sorted(flagged.items()):
        if not m.scan_source(src, name):
            p.append("not flagged: %s" % name)
    for name, src in sorted(clean.items()):
        got = m.scan_source(src, name)
        if got:
            p.append("flagged by mistake: %s %r" % (name, got))
    # an empty hatch reason and a hatch two lines away do not excuse
    if not m.scan_source('import subprocess' + NL + 'subprocess.run(["bash"])  # bare-shell: ok --' + NL, "empty"):
        p.append("a hatch with no reason excused a launch")
    if not m.scan_source('import subprocess' + NL + '# bare-shell: ok -- far' + NL + 'x = 1' + NL + 'subprocess.run(["bash"])' + NL, "far"):
        p.append("a hatch two lines above excused a launch")
    if not m.scan_source("def (:" + NL, "syntax"):
        p.append("a file that does not parse read as clean")
    # mutation tooth on a REAL block: one bare launch inserted into a copy is found at its line, the hatch clears it
    real = io.open(os.path.join(kit, "tests", "blocks", "t224_1.py"), encoding="utf-8").read()
    if m.scan_source(real, "t224_1.py"):
        p.append("the real t224 block is flagged: %r" % m.scan_source(real, "t224_1.py")[:1])
    mutant = real + NL + 'subprocess.run(["bash", "-c", "true"])' + NL
    hit = m.scan_source(mutant, "mutant")
    if [h[0] for h in hit] != [len(mutant.splitlines())]:
        p.append("the mutated copy is not flagged at its line: %r" % hit)
    if m.scan_source(mutant.replace('"true"])', '"true"])  # bare-shell: ok -- tooth'), "mutant2"):
        p.append("the hatch did not clear the mutated copy")
    # the tool end to end: the real tree is clean (rc 0), a bad file is rc 1 with the path and the line named
    r = subprocess.run([sys.executable, TOOL], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
    if r.returncode != 0 or "0 finding(s)" not in r.stdout:
        p.append("the real tree is not clean: rc=%s %s" % (r.returncode, r.stdout.strip()[:200]))
    d = tempfile.mkdtemp(prefix="uscha-bs-")
    TMPS.append(d)
    bad = os.path.join(d, "bad.py")
    with io.open(bad, "w", encoding="utf-8", newline="") as fh:
        fh.write('import subprocess' + NL + 'subprocess.run(["bash"])' + NL)
    r = subprocess.run([sys.executable, TOOL, bad], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
    if r.returncode != 1 or "bad.py:2:" not in r.stdout.replace(os.sep, "/"):
        p.append("the tool did not refuse a bad file at its line: rc=%s %s" % (r.returncode, r.stdout.strip()[:200]))
    # a path on another drive than the repo (a temp dir on C: against a repo on D:) makes relpath raise ValueError on Windows:
    # the tool must still report the finding, with the file named. Simulated here on any OS.
    m2 = load()
    real_relpath = os.path.relpath  # m2.os is the shared os module: put it back in the finally
    m2.os.path.relpath = lambda *a, **k: (_ for _ in ()).throw(ValueError("path is on mount 'C:', start on mount 'D:'"))
    import contextlib
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = m2.main([os.path.abspath(bad)])
        if rc != 1 or "bad.py:2:" not in buf.getvalue().replace(os.sep, "/"):
            p.append("a cross-drive path did not report the finding: rc=%s %s" % (rc, buf.getvalue().strip()[:120]))
    except ValueError as exc:
        p.append("a cross-drive path crashed the tool: %s" % exc)
    finally:
        os.path.relpath = real_relpath
    return (not p), "; ".join(p[:4]) or "bare bash/sh launches are flagged by AST, fixtures and resolved paths are not, the hatch needs a reason"


def measured(fn):
    try:
        return fn()
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, exc)


try:
    res["AC-SM-31"], why["AC-SM-31"] = measured(case31)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".bare-shell-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
