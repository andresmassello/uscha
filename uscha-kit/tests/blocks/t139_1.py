import io, os, shutil, subprocess, sys, tempfile
# a block run alone makes its temp dirs in a root of its own, removed at exit (AC-TM-04); inside the suite this does nothing
_d = os.path.abspath(sys.argv[1])
while not os.path.isfile(os.path.join(_d, "tests", "_suite_tmp.py")) and _d != os.path.dirname(_d): _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, "tests")); import _suite_tmp; _suite_tmp.ensure_block_root()
kit, root = sys.argv[1], sys.argv[2]
QL = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
doc = os.path.join(root, "docs", "uscha-claude-code-doc-EN.html")
bad = []
d = tempfile.mkdtemp(prefix="uscha-facts-table-")
try:
    lines = io.open(doc, encoding="utf-8").read().split("\n")
    removed = False
    out = []
    for ln in lines:
        if not removed and '<td class="t">top</td>' in ln:
            removed = True
            continue
        out.append(ln)
    if not removed:
        bad.append("fixture setup: no top row found in the real doc to remove")
    doctored = os.path.join(d, "doctored.html")
    io.open(doctored, "w", encoding="utf-8").write("\n".join(out))
    facts_out = os.path.join(d, "SYSTEM-FACTS.json")
    subprocess.run([sys.executable, QL, "facts", "--out", facts_out], cwd=root,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    rd = subprocess.run([sys.executable, QL, "facts", "--check", doctored,
                        "--out", facts_out], cwd=root,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if rd.returncode == 0:
        bad.append("doctored doc (missing the top row) passed facts --check")
    if "top" not in rd.stdout:
        bad.append("drift report did not name the missing subcommand: %r" % rd.stdout)
    rr = subprocess.run([sys.executable, QL, "facts", "--check", doc,
                        "--out", facts_out], cwd=root,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if rr.returncode != 0:
        bad.append("the real (unmodified) doc failed facts --check: %s" % rr.stdout)
finally:
    shutil.rmtree(d, ignore_errors=True)
print("OK" if not bad else "BAD " + " | ".join(bad))
