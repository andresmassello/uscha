import json, re, sys
html = open(sys.argv[1], encoding="utf-8").read()
scaffold = all(x in html for x in ('id="status"', 'id="s-how"', 'id="s-block"', 'id="s-next"',
                                   'function renderStatus', 'renderStatus();', 'id="card-heat"'))
data = json.loads(re.search(r"const DATA = (\{.*?\});\n/\*MIRADOR_DATA_END", html, re.S).group(1))
subs = data.get("subscores") or []
fed = any("FAIL" in str(s.get("bd") or "").upper() for s in subs)   # a measured blocker feeds "que lo traba"
sys.exit(0 if (scaffold and fed) else 1)
