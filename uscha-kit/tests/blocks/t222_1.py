import glob, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _suite_tmp as st
BLOCKS = os.path.join(kit, "tests", "blocks")
MARK = getattr(st, "BLOCK_MARK", "USCHA_BLOCK_TMP")
res, why = {}, {}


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


# --- the probes: tiny programs run ALONE, TEMP / TMP / TMPDIR at an empty directory this check owns -------------------
CHILD = "import tempfile; tempfile.mkdtemp(prefix='uscha-child-')"
PROBE_A = """import os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
tempfile.mkdtemp(prefix="uscha-a-")
subprocess.run([sys.executable, "-c", %r], check=True)
if sys.argv[2] == "bash":
    subprocess.run(["bash", "-c", "mktemp -d > /dev/null"], check=True)
""" % CHILD
PROBE_C = """import os, sys, tempfile, time
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
tempfile.mkdtemp(prefix="uscha-c-")
print("ready", flush=True)
time.sleep(60)
"""


def run_probe(own, name, program, args, expect_nonempty=False, sigterm=False):
    d = os.path.join(own, name)
    os.makedirs(d)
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
    return d, "" if r.returncode == 0 else "exited %s: %s" % (r.returncode, r.stdout.decode("utf-8", "replace").strip()[-120:])


def probes(prelude):
    p = []
    own = tempfile.mkdtemp(prefix="uscha-tm-alone-")
    try:
        have_bash = "bash" if shutil.which("bash") else "nobash"
        b_prog = ("import os, subprocess, sys, tempfile\n" + prelude + "tempfile.mkdtemp(prefix='uscha-b-')\n"
                  "subprocess.run([sys.executable, '-c', %r], check=True)\n" % CHILD)
        install = os.path.join(kit, "install-uscha.py")
        jobs = [("a", PROBE_A, [kit, have_bash], False), ("b", b_prog, [install], False)]
        if os.name != "nt":
            jobs.append(("c", PROBE_C, [kit], True))
        for name, prog, args, sig in jobs:
            d, err = run_probe(own, name, prog, args, sigterm=sig)
            left = sorted(os.listdir(d))
            if err:
                p.append("probe %s: %s" % (name, err))
            if left:
                p.append("probe %s left %d entries in the system temp: %s" % (name, len(left), ", ".join(left[:3])))
        # control: the same environment DOES receive a bare mkdtemp, so an empty directory above is a measurement
        d, err = run_probe(own, "control", "import tempfile; tempfile.mkdtemp()\n", [])
        if err or len(os.listdir(d)) != 1:
            p.append("control: a bare mkdtemp did not land in the redirected temp (%s)" % err)
    finally:
        st.rmtree_robust(own)
    return p


try:
    sp, prelude = static()
    pp = probes(prelude) if prelude else ["no prelude to probe"]
    problems = sp + pp
    res["AC-TM-04"] = not problems
    why["AC-TM-04"] = "; ".join(problems)
except Exception as exc:
    res["AC-TM-04"], why["AC-TM-04"] = False, "raised %s: %s" % (type(exc).__name__, exc)
sidecar(kit, ".suite-tmp-alone-cases.json", res)
print("OK every block is covered before its first temp dir; three probes run alone left nothing" if res["AC-TM-04"]
      else "BAD AC-TM-04 | " + why["AC-TM-04"])
