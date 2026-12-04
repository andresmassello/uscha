import glob, os, re, shutil, subprocess, sys, tempfile, time
kit = os.path.abspath(sys.argv[1])      # a relative kit would make dirname() empty, and an empty cwd is an error
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _suite_tmp as st
BLOCKS = os.path.join(kit, "tests", "blocks")
MARK = getattr(st, "BLOCK_MARK", "USCHA_BLOCK_TMP")
res, why = {}, {}
BASH_SKIPS = []                                  # a skipped bash leg is named on the OK line (it does not move AC-TM-09)
LINK_SKIPS = []                                  # the linked-root leg's own list: AC-TM-09 reads UNMEASURED from it alone


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


# --- the static scan: a block that makes temp dirs is covered BEFORE its first such call -----------------------------
# covered = it imports _harness (which calls ensure_block_root at import) or carries the prelude (a call to
# ensure_block_root). `with tempfile.TemporaryDirectory(...)` removes its own directory and is not a creator here.
TEMP_CALL = re.compile(r"tempfile\.(?:mkdtemp|mkstemp|NamedTemporaryFile|TemporaryFile|SpooledTemporaryFile|TemporaryDirectory)\(|(?<![\w.])mkdtemp\(|\bmktemp\b")
COVER = re.compile(r"^\s*(?:from _harness import|import _harness\b)|\bensure_block_root\(", re.M)


def uncovered(text):
    """True when the block makes a temp dir with nothing covering it before the first such call."""
    text = text.replace("with tempfile.TemporaryDirectory(", "with _SELF_REMOVING(")
    code = "\n".join(ln for ln in text.split("\n") if not ln.lstrip().startswith("#"))
    t = TEMP_CALL.search(code)
    if not t:
        return False
    c = COVER.search(code)
    return c is None or c.start() > t.start()


def static():
    p = []
    for path in sorted(glob.glob(os.path.join(BLOCKS, "*.py"))):
        if uncovered(read(path)):
            p.append(os.path.basename(path))
    # teeth: the scan flags a block whose cover is missing or too late
    t112, t139, t218 = (read(os.path.join(BLOCKS, n + ".py")) for n in ("t112_1", "t139_1", "t218_1"))
    prelude = re.search(r"^# a block run alone.*?ensure_block_root\(\)\n", t112, re.M | re.S)
    if prelude is None or uncovered(t112):
        p.append("the prelude of t112_1 is not found, or t112_1 is uncovered")
    else:
        if not uncovered(t112.replace(prelude.group(0), "")):
            p.append("teeth: a block with the prelude removed is not flagged")
        t139m = read(os.path.join(BLOCKS, "t139_1.py"))
        pre139 = re.search(r"^# a block run alone.*?ensure_block_root\(\)\n", t139m, re.M | re.S)
        if pre139 is None or not uncovered(t139m.replace(pre139.group(0), "") + "\n" + pre139.group(0)):
            p.append("teeth: a block with the prelude moved below its mkdtemp is not flagged")
    harness_line = re.search(r"^from _harness import.*\n", t218, re.M)
    if harness_line is None or not uncovered(t218.replace(harness_line.group(0), "")):
        p.append("teeth: a _harness block with the import removed is not flagged")
    return p, prelude.group(0) if prelude else ""


# --- AC-TM-10: a copy of a fixture into the suite's temp root is dated NOW (IM14-01, IM14-02) -----------------------------------------
def copytree_problems():
    """`_harness.copytree_fresh` dates its destination now where a plain `shutil.copytree` keeps the fixture's old mtime (the control:
    without it the helper would be proved against a premise that does not hold here), and the two blocks that copy a fixture
    into a direct child of the temp root (t137, t151) use it and never the plain call."""
    import _harness
    out = []
    own = tempfile.mkdtemp(prefix="uscha-ct-")
    try:
        src = os.path.join(own, "src")
        os.makedirs(src)
        with open(os.path.join(src, "f.txt"), "w") as fh:
            fh.write("x")
        old = time.time() - 72 * 3600
        os.utime(src, (old, old))
        plain, fresh = os.path.join(own, "plain"), os.path.join(own, "fresh")
        shutil.copytree(src, plain)
        _harness.copytree_fresh(src, fresh)
        if os.stat(plain).st_mtime > time.time() - 24 * 3600:
            out.append("control: a plain copytree does not keep the source's old mtime here, so the helper proves nothing")
        if os.stat(fresh).st_mtime < time.time() - 3600 or not os.path.isfile(os.path.join(fresh, "f.txt")):
            out.append("copytree_fresh did not date its destination now, or lost a file")
    finally:
        st.rmtree_robust(own)
    for name in ("t137_1", "t151_1"):
        text = "\n".join(ln for ln in read(os.path.join(BLOCKS, name + ".py")).split("\n") if not ln.lstrip().startswith("#"))
        if "copytree_fresh(" not in text or re.search(r"(?<![\w.])shutil\.copytree\(", text):
            out.append("copytree: %s does not copy through _harness.copytree_fresh (or still calls shutil.copytree)" % name)
    return out


# --- the probes: tiny programs run ALONE, TEMP / TMP / TMPDIR at an empty directory this check owns -------------------
CHILD = "import tempfile; tempfile.mkdtemp(prefix='uscha-child-')"
PROBE_A = """import os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
tempfile.mkdtemp(prefix="uscha-a-")
subprocess.run([sys.executable, "-c", %r], check=True)
if sys.argv[2] != "nobash":
    # the bash resolved by the caller, by full path: a bare "bash" on Windows is System32's WSL bash (CreateProcess
    # searches System32 before PATH). Where ITS mktemp lands, as a native path (cygpath on Git Bash); the dir is removed
    # again so the probe's own leak check still means something
    bash_exe = sys.argv[2]
    get = ("d=$(mktemp -d); if command -v cygpath >/dev/null 2>&1; then p=$(cygpath -w \\x22$d\\x22); else p=$d; fi; "
           "rmdir \\x22$d\\x22; echo \\x22$p\\x22")
    out = subprocess.run([bash_exe, "-c", get], check=True, stdout=subprocess.PIPE).stdout.decode("utf-8", "replace").strip()
    under = os.path.normcase(os.path.realpath(os.environ["TMPDIR"]))
    parent = os.path.normcase(os.path.realpath(os.path.dirname(out)))
    if parent != under:
        sys.exit("bash mktemp (%%s) printed %%r, not under %%r: landed outside the probe temp" %% (bash_exe, out, under))
""" % CHILD
PROBE_C = """import os, sys, tempfile, time
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
tempfile.mkdtemp(prefix="uscha-c-")
print("ready", flush=True)
time.sleep(60)
"""


def run_probe(own, name, program, args, expect_nonempty=False, sigterm=False, env_dir=None, prelude=""):
    d = env_dir or os.path.join(own, name)
    os.makedirs(d, exist_ok=True)
    if prelude:
        program = prelude + program
    env = {k: v for k, v in os.environ.items() if k not in ("USCHA_SUITE_TMP", MARK, "USCHA_SUITE_PARENT_TMP")}
    env.update(TEMP=d, TMP=d, TMPDIR=d, PYTHONIOENCODING="utf-8")
    cmd = [sys.executable, "-"] + args
    if sigterm:
        # the program waits on stdin's program text, then signals readiness; SIGTERM only exists as a real signal on POSIX
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=root)
        p.stdin.write(program.encode("utf-8"))
        p.stdin.close()
        line = p.stdout.readline()
        if line.strip() != b"ready":
            p.kill()
            p.wait()
            return d, "no ready line: %r" % (line + p.stderr.read())[-120:]
        p.terminate()
        p.wait(timeout=30)
        return d, ""
    r = subprocess.run(cmd, input=program.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=root)
    return d, "" if r.returncode == 0 else "exited %s: %s" % (r.returncode, r.stdout.decode("utf-8", "replace").strip()[-400:])


PROBE_SCRIPT = """import os, sys
sys.path.insert(0, os.path.join(%r, "tests"))
import _harness
print(os.environ.get("USCHA_BLOCK_TMP") or "none")
"""


_INSTALLER = []


def load_installer():
    """install-uscha.py as a module (its name has a hyphen): the Git Bash resolver lives there. Loaded once and registered in
    sys.modules (a second call returns the same module object, so the refusal tooth patches the module `resolve_bash` read)."""
    if not _INSTALLER:
        import importlib.util
        spec = importlib.util.spec_from_file_location("uscha_installer_t222", os.path.join(kit, "install-uscha.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _INSTALLER.append(mod)
    return _INSTALLER[0]


def ci_is_true(value):
    """`CI` is read as true only for 1 or true (any case): `CI=false`, `CI=0` and an empty value are not CI (CR18-01)."""
    return str(value or "").strip().lower() in ("1", "true")


def bash_leg_verdict(have_bash, osname, ci):
    """(problem, skip) for the bash leg of probe a, a pure function of three inputs (IM18-01): with a resolved bash both are None;
    without one, a Windows CI cell is a problem (the leg cannot be measured where it must be) and anywhere else it is a SKIP the
    caller reports as UNMEASURED, never as a pass (JDA10-01)."""
    if have_bash != "nobash":
        return None, None
    if osname == "nt" and ci:
        return "no Git Bash resolves on a CI Windows cell (find_git_bash returned nothing): the bash leg cannot be measured", None
    return None, "no usable bash: the bash leg of probe a and the fake-bash tooth did not run"


def bash_leg_problems():
    """Literal cases of `bash_leg_verdict` and `ci_is_true`, asserted on every cell."""
    out = []
    for have, osname, ci, want in (("C:/Git/bin/bash.exe", "nt", True, (False, False)), ("nobash", "nt", True, (True, False)),
                                   ("nobash", "nt", False, (False, True)), ("nobash", "posix", True, (False, True))):
        problem, skip = bash_leg_verdict(have, osname, ci)
        if (problem is not None, skip is not None) != want:
            out.append("teeth: bash_leg_verdict(%r, %r, %r) returned %r" % (have, osname, ci, (problem, skip)))
    for value, want in (("1", True), ("true", True), ("TRUE", True), (" True ", True), ("false", False), ("0", False), ("", False), (None, False),
                        ("yes", False)):
        if ci_is_true(value) is not want:
            out.append("teeth: ci_is_true(%r) is not %s" % (value, want))
    return out


def resolve_bash():
    """On Windows the Git Bash the installer resolves (find_git_bash: never System32's WSL or WindowsApps' stub);
    elsewhere shutil.which. "nobash" when there is none."""
    if os.name == "nt":
        return load_installer().find_git_bash() or "nobash"
    return shutil.which("bash") or "nobash"


def installer_refusal_problems():
    """Tooth: find_git_bash refuses System32's and WindowsApps' bash and accepts Git's, on literal strings, in-process
    (shutil.which and the environment patched, Path.is_file true for everything: no real file is needed)."""
    inst = load_installer()
    real_path, real_which, real_env = inst.Path, shutil.which, dict(os.environ)

    class AnyFile(type(real_path())):
        def is_file(self):
            return True

    cases = (("C:\\Windows\\System32\\bash.exe", False), ("C:\\Users\\x\\AppData\\Local\\Microsoft\\WindowsApps\\bash.exe", False),
             ("C:\\Program Files\\Git\\bin\\bash.exe", True))
    out = []
    try:
        for var in ("CLAUDE_CODE_GIT_BASH_PATH", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "LOCALAPPDATA"):
            os.environ.pop(var, None)
        inst.Path = AnyFile
        for literal, accepted in cases:
            shutil.which = lambda name, _l=literal: _l if name == "bash" else None
            got = inst.find_git_bash()
            if (got == literal) != accepted or (not accepted and got is not None):
                out.append("teeth: find_git_bash returned %r for %s (accepted should be %s)" % (got, literal, accepted))
        # the candidates that come BEFORE the PATH lookup (JDA10-02): with System32's bash the only one on PATH, each of these must win
        # over it, and be the path the installer builds
        shutil.which = lambda name: "C:\\Windows\\System32\\bash.exe" if name == "bash" else None
        for var, value, expect in (("CLAUDE_CODE_GIT_BASH_PATH", "D:\\tools\\bash.exe", "D:\\tools\\bash.exe"),
                                   ("ProgramFiles", "D:\\PF", str(real_path("D:\\PF") / "Git" / "bin" / "bash.exe")),
                                   ("LOCALAPPDATA", "D:\\LA", str(real_path("D:\\LA") / "Programs" / "Git" / "bin" / "bash.exe"))):
            os.environ[var] = value
            got = inst.find_git_bash()
            if got != expect:
                out.append("teeth: find_git_bash with %s=%s returned %r, not %r" % (var, value, got, expect))
            os.environ.pop(var, None)
    finally:
        inst.Path, shutil.which = real_path, real_which
        os.environ.clear()
        os.environ.update(real_env)
    return out


def probes(prelude):
    """(problems, how many probes ran): the OK line counts what ran, not what the platform might have run."""
    p, ran = [], 0
    own = tempfile.mkdtemp(prefix="uscha-tm-alone-")
    try:
        have_bash = resolve_bash()
        problem, skip = bash_leg_verdict(have_bash, os.name, ci_is_true(os.environ.get("CI")))
        if skip:
            BASH_SKIPS.append(skip)
        if problem:
            p.append(problem)
        p.extend(bash_leg_problems())
        p.extend(installer_refusal_problems())
        b_prog = ("import os, subprocess, sys, tempfile\n" + prelude + "tempfile.mkdtemp(prefix='uscha-b-')\n"
                  "subprocess.run([sys.executable, '-c', %r], check=True)\n" % CHILD)
        install = os.path.join(kit, "install-uscha.py")
        jobs = [("a", PROBE_A, [kit, have_bash], False), ("b", b_prog, [install], False)]
        if os.name != "nt":
            jobs.append(("c", PROBE_C, [kit], True))
        for name, prog, args, sig in jobs:
            d, err = run_probe(own, name, prog, args, sigterm=sig)
            ran += 1
            left = sorted(os.listdir(d))
            if err:
                p.append("probe %s: %s" % (name, err))
            if left:
                p.append("probe %s left %d entries in the system temp: %s" % (name, len(left), ", ".join(left[:3])))
        # tooth (AC-TM-04): a bash whose mktemp prints a path OUTSIDE the probe's temp must turn probe a red
        if have_bash != "nobash":
            outside = os.path.join(own, "outside-the-probe-temp")
            # on Windows the .bat runs as argv0 through cmd; it ignores its arguments and prints a fixed path
            fake = os.path.join(own, "fakebash.bat" if os.name == "nt" else "fakebash.sh")
            body = ("@echo off\r\necho %s\r\n" % outside) if os.name == "nt" else ("#!/bin/sh\necho %s\n" % outside)
            with open(fake, "w", newline="") as fh:
                fh.write(body)
            os.chmod(fake, 0o755)
            d, err = run_probe(own, "tooth", PROBE_A, [kit, fake])
            ran += 1
            if "outside the probe temp" not in err:
                p.append("teeth: a bash whose mktemp lands outside the probe temp does not turn probe a red (%s)" % err[-400:])
        # control: the same environment DOES receive a bare mkdtemp, so an empty directory above is a measurement
        d, err = run_probe(own, "control", "import tempfile; tempfile.mkdtemp()\n", [])
        ran += 1
        if err or len(os.listdir(d)) != 1:
            p.append("control: a bare mkdtemp did not land in the redirected temp (%s)" % err)
        # AC-TM-05: a script that merely imports _harness (tools/model-check.py, _witness.py as a child) is not a block process
        sd = os.path.join(own, "script")
        os.makedirs(sd)
        script = os.path.join(sd, "importer.py")
        with open(script, "w") as fh:
            fh.write(PROBE_SCRIPT % os.path.join(kit))
        tdir = os.path.join(own, "script-temp")
        os.makedirs(tdir)
        env = {k: v for k, v in os.environ.items() if k not in ("USCHA_SUITE_TMP", MARK, "USCHA_SUITE_PARENT_TMP")}
        env.update(TEMP=tdir, TMP=tdir, TMPDIR=tdir, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=sd)
        ran += 1
        if r.returncode != 0 or r.stdout.decode("utf-8", "replace").strip() != "none" or os.listdir(tdir):
            p.append("a script that imports _harness made a block root: %r %r" % (r.stdout[-80:], os.listdir(tdir)))
        # AC-TM-05: a block run alone sweeps the roots a hard kill left behind -- only a block-root-shaped directory past the age
        stale_dir = os.path.join(own, "sweep")
        os.makedirs(stale_dir)
        old = time.time() - 48 * 3600
        for name, kind in (("uscha-block-oldold01", "d"), ("uscha-block-newnew01", "d"), ("uscha-block-x", "d"),
                           ("uscha-block-oldfile1", "f"), ("uscha-other-oldold01", "d")):
            full = os.path.join(stale_dir, name)
            if kind == "d":
                os.makedirs(full)
            else:
                open(full, "w").close()
            if name not in ("uscha-block-newnew01",):
                os.utime(full, (old, old))
        # a link named like a stale block root is never followed or removed (its target stays too); skipped, with the reason printed,
        # where symlinks cannot be created (Windows without the privilege)
        link_name, link_ok = "uscha-block-linklk01", False
        target = os.path.join(own, "link-target")
        os.makedirs(target)
        open(os.path.join(target, "keep.txt"), "w").close()
        try:
            lpath = os.path.join(stale_dir, link_name)
            os.symlink(target, lpath, target_is_directory=True)
            os.utime(lpath, (old, old), follow_symlinks=False)
            # trust the leg only when the LINK's own mtime is old: the sweep reads the entry itself, so a fresh link would pass for the
            # wrong reason (age) instead of the one under test (what it is)
            if os.lstat(lpath).st_mtime > time.time() - 24 * 3600:
                raise NotImplementedError("the link's own mtime cannot be aged")
            link_ok = True
        except (OSError, NotImplementedError, AttributeError) as exc:
            try:                                                  # a half-made link: remove it, and never fail the cleanup itself
                if os.path.lexists(os.path.join(stale_dir, link_name)):
                    os.rmdir(os.path.join(stale_dir, link_name)) if os.name == "nt" else os.remove(os.path.join(stale_dir, link_name))
            except OSError:
                pass
            LINK_SKIPS.append("a linked stale root: no aged symlink can be made here -- `os.utime(follow_symlinks=False)` is unsupported "
                              "or the link was not created (%s)" % type(exc).__name__)
        d, err = run_probe(own, "sweep-run", "import os, subprocess, sys, tempfile\n" + prelude + "print(1)\n", [kit], env_dir=stale_dir)
        ran += 1
        left = sorted(os.listdir(stale_dir))
        want = ["uscha-block-newnew01", "uscha-block-oldfile1", "uscha-block-x", "uscha-other-oldold01"] + ([link_name] if link_ok else [])
        # each assertion carries its own tag, so a sweep that crashed or removed a plain root is never reported as the link's fault
        if err:
            p.append("sweep: the run failed: %s" % err)
        plain = [x for x in left if x != link_name]
        if sorted(plain) != sorted(x for x in want if x != link_name):
            p.append("sweep: left %r, want %r" % (plain, sorted(x for x in want if x != link_name)))
        if link_ok and link_name not in left:
            p.append("link: the link itself was removed")
        if link_ok and not os.path.isfile(os.path.join(target, "keep.txt")):
            p.append("link: the target of a linked stale root was removed")
    finally:
        st.rmtree_robust(own)
    return p, ran


try:
    sp, prelude = static()
    pp, ran = probes(prelude) if prelude else (["no prelude to probe"], 0)
    problems = sp + pp
    res["AC-TM-04"] = not [x for x in problems if not x.startswith(("a script", "sweep", "link"))]
    why["AC-TM-04"] = "; ".join(x for x in problems if not x.startswith(("a script", "sweep", "link")))
    # the bash leg did not run (no Git Bash outside a Windows CI cell): the criterion is UNMEASURED with the reason, never green (JDA10-01)
    if res["AC-TM-04"] and BASH_SKIPS:
        res["AC-TM-04"], why["AC-TM-04"] = None, "UNMEASURED: " + "; ".join(BASH_SKIPS)
    res["AC-TM-05"] = not [x for x in problems if x.startswith(("a script", "sweep"))]
    why["AC-TM-05"] = "; ".join(x for x in problems if x.startswith(("a script", "sweep")))
    # AC-TM-09 is the linked-root leg alone: where no symlink with its own old mtime can be made (Windows has no utime on a link),
    # it is UNMEASURED with the reason -- never a pass, and it does not take the rest of AC-TM-05 with it
    res["AC-TM-10"] = not copytree_problems()
    why["AC-TM-10"] = "; ".join(copytree_problems())
    res["AC-TM-09"] = not [x for x in problems if x.startswith("link")]
    why["AC-TM-09"] = "; ".join(x for x in problems if x.startswith("link"))
    if res["AC-TM-09"] and LINK_SKIPS:
        res["AC-TM-09"], why["AC-TM-09"] = None, "UNMEASURED: " + "; ".join(LINK_SKIPS)
except Exception as exc:
    res["AC-TM-04"], why["AC-TM-04"] = False, "raised %s: %s" % (type(exc).__name__, exc)
    res["AC-TM-05"], why["AC-TM-05"] = False, why["AC-TM-04"]
    res["AC-TM-09"], why["AC-TM-09"] = False, why["AC-TM-04"]
    res["AC-TM-10"], why["AC-TM-10"] = False, why["AC-TM-04"]
sidecar(kit, ".suite-tmp-alone-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK every block is covered before its first temp dir; %d probes run alone left nothing; a script that imports _harness makes no root; "
       "a stale block root is swept%s" % (ran, (" (skipped: " + "; ".join(BASH_SKIPS + LINK_SKIPS) + ")") if (BASH_SKIPS or LINK_SKIPS) else "")) if not bad else "BAD " + ",".join(bad) + " | " + "; ".join(why[k] for k in bad))
