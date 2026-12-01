#!/usr/bin/env python3
import json
import sys
sys.stdout.reconfigure(encoding="utf-8")
attack = '</script><script>globalThis.MIRADOR_PWNED=1</script><b>&"\'\u2028\u2029'
data = {
 "project": attack, "generated": attack,
 "readiness": {"score": 7, "band": "NOT READY", "title": attack, "sub": attack},
 "phases": [{"key": attack, "phase": attack, "label": attack, "status": "todo", "risk": 0, "count": attack,
             "execution": {"model": attack, "tier": attack, "effort": attack, "method": attack, "uncorrelated": True}}],
 "specs": [{"id": attack, "t": attack, "status": "todo", "acc": attack}],
 "adrs": [{"id": attack, "t": attack, "status": "todo", "adr_status": attack}],
 "inv": [{"name": attack, "status": "todo"}], "capas": [{"name": attack, "v": attack, "status": "warn"}],
 "loops": [{"mod": attack, "state": attack, "max": 1, "iters": 1}],
 "subscores": [{"k": attack, "val": None, "bd": attack}],
 "execution_policy": {"source": attack, "phases": {}},
 "evidence": {attack: {"ey": attack, "title": attack, "desc": attack, "pre": attack}},
 "snapshots": [{"date": attack, "readiness": 7, "reached": 0}],
}
print(json.dumps(data, ensure_ascii=False))
