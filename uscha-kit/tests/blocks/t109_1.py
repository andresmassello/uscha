import io, os, sys
kit = sys.argv[1]
READOUT = {"mirador", "status", "exec-deck"}
LABELS = ("START]", "Method:", "Here:", "Output:", "Next:", "Stop:")
bad = []
for tree in (os.path.join(".claude", "skills"),):
    root = os.path.join(kit, tree)
    for d in sorted(x for x in os.listdir(root) if x.startswith("uscha-")):
        short = d[len("uscha-"):]
        txt = io.open(os.path.join(root, d, "SKILL.md"), encoding="utf-8").read()
        where = "%s/%s" % (tree, d)
        if short in READOUT:
            if "First contact" in txt:
                bad.append(where + ": readout NO debe llevar banner (contradice su contrato)")
            continue
        if "First contact" not in txt:
            bad.append(where + ": sin banner de primer contacto"); continue
        # scope the label check to the BANNER section: 'Next:' also lives in the close block,
        # so scanning the whole file made that one label unfalsifiable.
        i = txt.find("## First contact")
        j = txt.find("\n## ", i + 1)
        banner = txt[i:j if j != -1 else len(txt)]
        if ("[uscha · %s · START]" % short) not in banner:
            bad.append(where + ": el banner no nombra '%s'" % short)
        missing = [l for l in LABELS if l not in banner]
        if missing:
            bad.append(where + ": faltan labels " + ",".join(missing))
        # the ONCE gate must survive future edits, or the banner becomes ceremony
        if "QA-LEDGER.json" not in txt or "no uscha artifacts yet" not in txt:
            bad.append(where + ": perdio la condicion de primera-vez")
print("OK" if not bad else "BAD " + " | ".join(bad[:5]))
