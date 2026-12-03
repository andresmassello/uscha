import os, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _suite_tmp as st
BLOCKS = os.path.join(kit, "tests", "blocks")
QL = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
INSTALL = os.path.join(kit, "install-uscha.py")
MIRADOR = os.path.join(kit, ".claude", "skills", "uscha-mirador")
# (block, its argv exactly as smoke-engine.sh passes it, imports _harness). The three heavy ones the field report named, one
# block of each other kind of temp use: no _harness import (t112, t139, t77b, t79, t99). t85_1, t85_2 and pre_1 make their
# directories with `with tempfile.TemporaryDirectory(...)`, which removes them itself, so they are not run again here.
CASES = [
    ("t218_1", [kit], True), ("t220_1", [kit], True), ("t211_1", [kit], True),
    ("t112_1", [QL], False), ("t139_1", [kit, root], False), ("t77b_1", [INSTALL], False), ("t99_1", [INSTALL], False),
    ("t79_1", [os.path.join(MIRADOR, "mirador-render.py"), os.path.join(MIRADOR, "mirador.template.html")], False),
]
# the check owns ONE directory; each block gets its own subdirectory of it as TEMP / TMP / TMPDIR, the way a person's
# shell has one system temp. The suite's markers are removed from the child's environment: it must behave as run alone.
own = tempfile.mkdtemp(prefix="uscha-tm-alone-")
res, why = {}, {}
try:
    env0 = {k: v for k, v in os.environ.items() if k not in ("USCHA_SUITE_TMP", getattr(st, "BLOCK_MARK", "USCHA_BLOCK_TMP"), "USCHA_SUITE_PARENT_TMP")}
    env0["PYTHONIOENCODING"] = "utf-8"
    procs = []
    for name, args, _harness in CASES:
        d = os.path.join(own, name)
        os.makedirs(d)
        env = dict(env0, TEMP=d, TMP=d, TMPDIR=d)
        fh = open(os.path.join(BLOCKS, name + ".py"), "rb")
        procs.append((name, d, fh, subprocess.Popen([sys.executable, "-"] + args, stdin=fh, stdout=subprocess.PIPE,
                                                    stderr=subprocess.STDOUT, env=env, cwd=root)))
    problems = []
    for name, d, fh, p in procs:
        out = p.communicate()[0].decode("utf-8", "replace")
        fh.close()
        if p.returncode != 0:
            problems.append("%s exited %s: %s" % (name, p.returncode, out.strip()[-120:]))
        left = sorted(os.listdir(d))
        if left:
            problems.append("%s left %d entries in the system temp: %s" % (name, len(left), ", ".join(left[:4])))
    # control: the same environment DOES receive a bare mkdtemp, so an empty directory above is a measurement, not a miss
    d = os.path.join(own, "control")
    os.makedirs(d)
    env = dict(env0, TEMP=d, TMP=d, TMPDIR=d)
    subprocess.run([sys.executable, "-c", "import tempfile; tempfile.mkdtemp()"], env=env, check=True)
    if len(os.listdir(d)) != 1:
        problems.append("control: a bare mkdtemp did not land in the redirected temp")
    res["AC-TM-04"] = not problems
    why["AC-TM-04"] = "; ".join(problems)
except Exception as exc:
    res["AC-TM-04"], why["AC-TM-04"] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    st.rmtree_robust(own)
sidecar(kit, ".suite-tmp-alone-cases.json", res)
print("OK %d blocks run alone left nothing in the system temp" % len(CASES) if res["AC-TM-04"] else "BAD AC-TM-04 | " + why["AC-TM-04"])
