import json, os, subprocess, sys
kit, home = sys.argv[1], sys.argv[2]
INST = os.path.join(kit, "install-uscha.py")
def run(*a):
    return subprocess.run([sys.executable, INST] + list(a), capture_output=True, text=True)

bad = []
run("install", "--target", "all", "--home", home)
sp = os.path.join(home, ".claude", "settings.json")
s = json.load(open(sp, encoding="utf-8"))
s["hooks"]["PreToolUse"].append({"matcher": "*", "hooks": [{"type": "command", "command": "my-own-linter"}]})
s["mySetting"] = "keep me"
json.dump(s, open(sp, "w", encoding="utf-8"), indent=2)
mine = os.path.join(home, ".claude", "skills", "my-own-skill")
os.makedirs(mine, exist_ok=True)
open(os.path.join(mine, "SKILL.md"), "w").write("mine\n")

# --dry-run must plan without touching anything
r = run("uninstall", "--target", "all", "--home", home, "--dry-run", "--json")
if r.returncode: bad.append("dry-run exit %d" % r.returncode)
if not os.path.exists(os.path.join(home, ".claude", "skills", "uscha-devloop")):
    bad.append("dry-run BORRO archivos")

r = run("uninstall", "--target", "all", "--home", home, "--json")
if r.returncode: bad.append("uninstall exit %d" % r.returncode)

s2 = json.load(open(sp, encoding="utf-8"))
cmds = [h.get("command") for g in s2.get("hooks", {}).get("PreToolUse", []) for h in g.get("hooks", [])]
if "my-own-linter" not in cmds:      bad.append("borro un hook AJENO")
if any("block-approved" in str(c) for c in cmds): bad.append("dejo el hook nuestro")
if s2.get("mySetting") != "keep me": bad.append("perdio un setting ajeno")
if not os.path.isfile(os.path.join(mine, "SKILL.md")): bad.append("borro una skill AJENA")
for t_ in ("claude", "codex", "cursor", "pi"):
    leftover = {"claude": os.path.join(home, ".claude", "skills", "uscha-devloop"),
                "codex": os.path.join(home, ".agents", "skills", "uscha-install.json"),   # shared with pi (ADR-088)
                "cursor": os.path.join(home, ".cursor", "skills", "uscha-devloop"),
                "pi": os.path.join(home, ".agents", "skills", "uscha-devloop")}[t_]
    if os.path.exists(leftover): bad.append("%s: quedaron archivos nuestros" % t_)

# without a marker it must REFUSE rather than guess -- deleting a stranger tree is the worse bug
empty = os.path.join(home, "empty"); os.makedirs(empty, exist_ok=True)
os.makedirs(os.path.join(empty, ".cursor", "skills"), exist_ok=True)
r = run("uninstall", "--target", "cursor", "--home", empty)
if r.returncode == 0: bad.append("sin marker NO se nego")
r = run("uninstall", "--target", "cursor", "--home", empty, "--force")
if r.returncode != 0: bad.append("--force no pudo forzar")
print("OK" if not bad else "BAD " + " | ".join(bad[:5]))
