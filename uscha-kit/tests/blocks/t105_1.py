import io, os, sys
kit = sys.argv[1]
# Two variants on purpose: mirador/status are one-shot read-only readouts whose own contract is
# "this block IS the answer, never pad it", so the conversational close block would contradict
# the skill it was added to. They carry the routing pair only.
READOUT = {"mirador", "status", "exec-deck"}
bad = []
for tree in (os.path.join(".claude", "skills"),):
    root = os.path.join(kit, tree)
    skills = sorted(d for d in os.listdir(root) if d.startswith("uscha-"))
    if len(skills) != 10:
        bad.append("%s: %d skills (esperaba 10)" % (tree, len(skills))); continue
    for d in skills:
        short = d[len("uscha-"):]
        txt = io.open(os.path.join(root, d, "SKILL.md"), encoding="utf-8").read()
        where = "%s/%s" % (tree, d)
        if "Orientation markers" not in txt:
            bad.append(where + ": sin seccion de marcadores"); continue
        # the breadcrumb must name THIS skill -- a copy-paste from a sibling is drift
        if ("[uscha · %s ·" % short) not in txt:
            bad.append(where + ": breadcrumb no nombra '%s'" % short)
        for label in ("Next:", "Run:"):
            if label not in txt:
                bad.append(where + ": falta label " + label)
        if short in READOUT:
            # the readout variant must NOT carry the conversational block that its own
            # "nothing else" contract forbids
            if "CLOSED]" in txt or "Produced:" in txt:
                bad.append(where + ": readout no debe llevar el bloque conversacional")
        else:
            # assert the CLOSED HEADER itself, not just the bare word: a header naming another
            # skill used to slip through while the breadcrumb line stayed correct
            if ("[uscha · %s · CLOSED]" % short) not in txt:
                bad.append(where + ": header CLOSED ausente o nombra otra skill")
            for label in ("Produced:", "Blocks:"):
                if label not in txt:
                    bad.append(where + ": falta label " + label)
            # the anti-narration rules must survive future edits of this block
            if "Never write a denominator" not in txt:
                bad.append(where + ": perdio la regla anti-denominador")
            if "loop_count" not in txt:
                bad.append(where + ": perdio la regla de usar el conteo MEDIDO")
print("OK" if not bad else "BAD " + " | ".join(bad[:6]))
