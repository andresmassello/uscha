import importlib.util, json, os, subprocess, sys
kit, home = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("iu", os.path.join(kit, "install-uscha.py"))
iu = importlib.util.module_from_spec(spec); spec.loader.exec_module(iu)
bad = []
# the table must cover the newcomers and stay in TARGETS
for name in ("codex", "pi", "cursor", "copilot", "gemini", "cline"):
    if name not in iu.SKILL_ROOTS: bad.append("falta la fila %s" % name)
    elif name not in iu.TARGETS:   bad.append("%s no esta en TARGETS" % name)
# every row must have landed its 10 skills + marker at ITS OWN root
for name, parts in iu.SKILL_ROOTS.items():
    root = os.path.join(home, *parts)
    missing = [s for s in iu.SKILLS if not os.path.isfile(os.path.join(root, s, "SKILL.md"))]
    if missing: bad.append("%s: faltan %d skills en %s" % (name, len(missing), os.path.join(*parts)))
    if not os.path.isfile(os.path.join(root, "uscha-install.json")):
        bad.append("%s: sin marker" % name)
# no two rows may share a root -- a copy-paste typo would make one target clobber another. codex and pi do share
# one, on purpose (ADR-088): exactly that pair and that folder, and the marker records both
roots = {}
for name, parts in iu.SKILL_ROOTS.items(): roots.setdefault("/".join(parts), []).append(name)
shared = {root: sorted(names) for root, names in roots.items() if len(names) > 1}
if shared != {".agents/skills": ["codex", "pi"]}: bad.append("targets que comparten root: %s" % shared)
rec = json.load(open(os.path.join(home, ".agents", "skills", "uscha-install.json"), encoding="utf-8")).get("targets")
if rec != ["codex", "pi"]: bad.append("el marker compartido registra %r" % rec)
out = subprocess.check_output([sys.executable, os.path.join(kit, "install-uscha.py"),
                               "doctor", "--target", "all", "--home", home, "--json"], text=True)
d = json.loads(out)
for name in iu.SKILL_ROOTS:
    st = d["targets"].get(name) or {}
    if not st.get("healthy"):        bad.append("doctor: %s no healthy" % name)
    if st.get("golden_guard") != "advisory":
        bad.append("%s: golden_guard=%r (debe ser advisory: no hay hook bloqueante)" % (name, st.get("golden_guard")))
# `both` must NOT grow as targets are added -- it is a legacy alias, that is the whole point
if iu.selected_targets("both") != ["codex", "claude"]: bad.append("'both' dejo de ser codex+claude")
if set(iu.selected_targets("all")) != set(iu.TARGETS): bad.append("'all' no cubre TARGETS")
print("OK" if not bad else "BAD " + " | ".join(bad[:5]))
