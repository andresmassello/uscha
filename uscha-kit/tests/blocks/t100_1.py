import json, os, sys
kit = sys.argv[1]
hj = json.load(open(os.path.join(kit, "hooks", "hooks.json"), encoding="utf-8"))
cmds = [h.get("command", "") for g in hj["hooks"]["PreToolUse"] for h in g["hooks"]]
c = " ".join(cmds)
ps1_gone = not os.path.isfile(os.path.join(kit, "hooks", "block-approved-writes.ps1"))
py_present = os.path.isfile(os.path.join(kit, "hooks", "block-approved-writes.py"))
ok = ("block-approved-writes.py" in c and "powershell" not in c.lower()
      and ".ps1" not in c and ps1_gone and py_present)
print("OK" if ok else "BAD cmd=%r ps1_gone=%s py=%s" % (c, ps1_gone, py_present))
