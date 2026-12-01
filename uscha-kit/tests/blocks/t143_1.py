import io, json, os, re, sys
d = sys.argv[1]
rc, off, e1, r1, e2, r2, e3, r3 = sys.argv[2:10]
bad = []
if rc != "0":
    bad.append("render exit %s" % rc)
html = io.open(os.path.join(d, "mir.html"), encoding="utf-8").read()
m = re.search(r"const DATA = (\{.*?\});\n/\*MIRADOR_DATA_END", html, re.S)
data = json.loads(m.group(1)) if m else {}
tel = data.get("telemetry") or {}
# two sessions in the sidecar, each 123 in / 29 out: the aggregate SUMS across sessions and
# MERGES by_model. A per-session view would report 123; a merge that keyed on the wrong field
# would split model-a in two.
if tel.get("sessions") != 2:
    bad.append("sessions %s" % tel.get("sessions"))
if (tel.get("tokens_in"), tel.get("tokens_out")) != (246, 58):
    bad.append("aggregate %s/%s" % (tel.get("tokens_in"), tel.get("tokens_out")))
if tel.get("ms") != 120000:
    bad.append("ms %s" % tel.get("ms"))
if tel.get("model") != "model-a+model-b":
    bad.append("model %s" % tel.get("model"))
by = dict((x.get("model"), (x.get("tokens_in"), x.get("tokens_out")))
          for x in tel.get("by_model") or [])
if by != {"model-a": (232, 44), "model-b": (14, 14)}:
    bad.append("by_model %s" % by)
if tel.get("source") != "Claude Code":
    bad.append("source %s" % tel.get("source"))
# the strip is the ADAPTER's, never the engine's: the ledger the engine rendered carries no
# telemetry of its own, so a token that reached `readiness` would be the contract breaking
if "telemetry" in json.dumps(data.get("readiness") or {}):
    bad.append("telemetry leaked into the engine's own readiness object")
if "telemetry off" not in off:
    bad.append("an empty sidecar did not read as off: %r" % off[-120:])
for label, txt, code, want in (("no engine", e1, r1, "dashboard failed"),
                               ("garbage engine", e2, r2, "invalid JSON"),
                               ("no template", e3, r3, "cannot read template")):
    if code != "1":
        bad.append("%s exited %s, expected 1" % (label, code))
    if want not in txt:
        bad.append("%s did not say %r: %r" % (label, want, txt[-120:]))
    if "Traceback" in txt:
        bad.append("%s crashed instead of reporting" % label)
for stray in ("x1.html", "x2.html", "x3.html"):
    if os.path.exists(os.path.join(d, stray)):
        bad.append("a failed render still wrote %s" % stray)
print("OK 6 cases" if not bad else "BAD " + " | ".join(bad))
