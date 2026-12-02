import json, os, re, subprocess, sys
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _suite_tmp as st
res, why = {}, {}
root = os.environ.get("USCHA_SUITE_TMP")
before_file = os.path.join(root, ".parent-before.json") if root else None
if not root or not os.path.isfile(before_file):
    res["AC-TM-01"], why["AC-TM-01"] = None, "no suite temp root (the block did not run inside smoke-engine.sh): UNMEASURED"
else:
    with open(before_file, encoding="utf-8") as fh:
        before = json.load(fh)
    m = st.RUN_ID.match(os.path.basename(os.path.normpath(root)))
    started = int(m.group(1)) if m else 0
    after = st.snapshot()
    # what appeared in the system temp during this run, under a prefix the suite's creators used; another process that
    # makes uscha-* directories at the same moment is the one false positive this can have, and it names the directory
    new = sorted(n for n, c in after.items() if n not in before and c >= started - 2)
    held = len(os.listdir(root))
    ok = not new and held > 1
    res["AC-TM-01"] = ok
    why["AC-TM-01"] = ("%d new top-level uscha-*/pf4-*/tmp.* entries in the system temp: %s" % (len(new), ", ".join(new[:6]))
                       if new else "the run root holds %d entries (it is empty: the redirect did not reach the children)" % held
                       if held <= 1 else "")
sidecar(kit, ".suite-tmp-leak-cases.json", res)
bad = [k for k, v in res.items() if v is False]
if bad:
    print("BAD " + ",".join(bad) + " | " + why["AC-TM-01"])
elif res.get("AC-TM-01") is None:
    print("OK UNMEASURED")
else:
    print("OK the run root holds %d entries; nothing new in the system temp" % held)
