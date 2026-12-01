import json, pathlib, re, sys
attack = '</script><script>globalThis.MIRADOR_PWNED=1</script><b>&"\'\u2028\u2029'
html = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
template = pathlib.Path(sys.argv[2]).read_text(encoding="utf-8")
match = re.search(r"const DATA = (\{.*?\});\n/\*MIRADOR_DATA_END", html, re.S)
assert match, "rendered DATA payload missing"
payload = match.group(1)
decoded = json.loads(payload)
assert decoded["project"] == attack and decoded["readiness"]["title"] == attack
assert decoded["telemetry"]["effort"].startswith("</script><script>telemetry()")
for raw in ("<", ">", "&", "\u2028", "\u2029"):
    assert raw not in payload, f"raw script-context delimiter leaked: {raw!r}"
for escaped in (r"\u003c", r"\u003e", r"\u0026", r"\u2028", r"\u2029"):
    assert escaped in payload, f"missing HTML-safe JSON escape: {escaped}"
assert "globalThis.MIRADOR_PWNED" not in html.replace(payload, "")
assert ".innerHTML" not in template, "data-bearing innerHTML sink remains"
assert "insertAdjacentHTML" not in template and "document.write" not in template
print("P0-A ok: script-context JSON escaped and dynamic DOM rendering has no HTML sinks")
