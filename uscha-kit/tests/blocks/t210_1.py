import io, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
TOOL = os.path.join(root, "tools", "extract-heredocs.py")
res, why, TMPS = {}, {}, []


def run(*a):
    p = subprocess.run([sys.executable, TOOL] + list(a), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, timeout=120)
    return p.returncode, p.stdout + p.stderr


def case30():
    # the guard: no quoted Python heredoc is inline in the real suite, and the tool is not a rubber stamp
    real_rc, real_out = run("--check")
    if real_rc != 0:
        return False, "the real suite still holds an extractable heredoc: %s" % real_out.strip()[:160]
    d = tempfile.mkdtemp(prefix="uscha-xh-")
    TMPS.append(d)
    suite, blocks = os.path.join(d, "smoke.sh"), os.path.join(d, "blocks")
    body = "import sys" + chr(10) + "print(sys.argv[1:])" + chr(10)
    sh = ('KIT=x' + chr(10) + 'echo "== T900 demo"' + chr(10) + 'OUT=$("$PY" - "$KIT" <<' + chr(39) + 'PY' + chr(39)
          + chr(10) + body + 'PY' + chr(10) + ')' + chr(10)
          + 'cat > f <<' + chr(39) + 'EOF' + chr(39) + chr(10) + 'not python at all' + chr(10) + 'EOF' + chr(10))
    with io.open(suite, "w", encoding="utf-8", newline="") as fh:
        fh.write(sh)
    rc, out = run("--check", "--suite", suite, "--blocks", blocks)
    if rc != 1:
        return False, "--check stayed green over an inline heredoc: rc=%s %s" % (rc, out.strip()[:120])
    rc, out = run("--suite", suite, "--blocks", blocks)
    got = io.open(suite, encoding="utf-8", newline="").read()
    want = ('KIT=x' + chr(10) + 'echo "== T900 demo"' + chr(10)
            + 'OUT=$("$PY" - "$KIT" < "$KIT/tests/blocks/t900_1.py"' + chr(10) + ')' + chr(10)
            + 'cat > f <<' + chr(39) + 'EOF' + chr(39) + chr(10) + 'not python at all' + chr(10) + 'EOF' + chr(10))
    blk = os.path.join(blocks, "t900_1.py")
    if rc != 0 or got != want or not os.path.isfile(blk) or io.open(blk, encoding="utf-8").read() != body:
        return False, "the rewrite is not the documented one: rc=%s %r" % (rc, got[:160])
    again = io.open(suite, "rb").read()
    rc2, out2 = run("--suite", suite, "--blocks", blocks)
    if rc2 != 0 or io.open(suite, "rb").read() != again or "nothing to extract" not in out2:
        return False, "a second run changed something: rc=%s %s" % (rc2, out2.strip()[:120])
    rc3, out3 = run("--check", "--suite", suite, "--blocks", blocks)
    if rc3 != 0:
        return False, "--check is red after the extraction: %s" % out3.strip()[:120]
    os.remove(blk)
    rc4, out4 = run("--check", "--suite", suite, "--blocks", blocks)
    if rc4 != 1 or "MISSING" not in out4:
        return False, "--check missed a referenced block file that is gone: rc=%s %s" % (rc4, out4.strip()[:120])
    return True, "the real suite is clean; an inline heredoc is red, extracts to the documented rewrite, is idempotent, and a gone block file is red"


try:
    if not os.path.isfile(TOOL):
        res["AC-SM-30"], why["AC-SM-30"] = None, "tools/extract-heredocs.py is absent (extracted kit): UNMEASURED"
    else:
        try:
            res["AC-SM-30"], why["AC-SM-30"] = case30()
        except Exception as exc:
            res["AC-SM-30"], why["AC-SM-30"] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".heredocs-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T210_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
