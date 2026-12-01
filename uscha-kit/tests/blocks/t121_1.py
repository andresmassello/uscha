import io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_in_text
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
res = {}
w = tempfile.mkdtemp(); os.makedirs(os.path.join(w, "golden"))
SUF = ".appro" + "ved.json"

def eng(*a, cwd=w):
    return subprocess.run([sys.executable, ENG] + list(a), cwd=cwd, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")

def wr(rel, body):
    io.open(os.path.join(w, rel), "w").write(body)

wr("golden/keep.received.json", "AAA"); wr("golden/keep" + SUF, "AAA")
wr("golden/fixed.received.json", "NEW"); wr("golden/fixed" + SUF, "OLD")

# --- AC-RD-08: undeclared divergence blocks; declared -> CLEAN with the pair NAMED
r = eng("golden-diff", "--dir", ".", "--json"); d = json.loads(r.stdout)
undeclared_blocks = d["verdict"] == "DIVERGE" and r.returncode == 1
wr("golden.divergences.json", json.dumps({"divergences": {
    "fixed" + SUF: {"adr": "ADR-RD-003", "reason": "behavior corrected per verdict"}}}))
r = eng("golden-diff", "--dir", ".", "--json"); d = json.loads(r.stdout)
fx = {os.path.basename(f["received"]): f for f in d["fixtures"]}
res["AC-RD-08"] = (undeclared_blocks and d["verdict"] == "CLEAN" and r.returncode == 0
                   and d["expected_diverged"] == 1
                   and fx["fixed.received.json"]["result"] == "expected_divergence"
                   and fx["fixed.received.json"].get("divergence_adr") == "ADR-RD-003"
                   and fx["keep.received.json"]["result"] == "matched")

# --- AC-RD-09: declared but IDENTICAL -> red, the reason names the ADR -- in BOTH shapes:
# raw-identical, and SCRUB-EQUAL (identical once masked volatiles are removed; the first
# build let the scrub branch swallow that case silently -- fresh-review HIGH)
wr("golden/fixed.received.json", "OLD")
r = eng("golden-diff", "--dir", ".", "--json"); d = json.loads(r.stdout)
raw_red = (d["verdict"] == "DIVERGE" and r.returncode == 1
           and any("ADR-RD-003" in x["reason"] for x in d["diverged"]))
wr("golden/fixed.received.json", "OLD ts=111")
wr("golden/fixed" + SUF, "OLD ts=999")
wr("golden.scrub.json", json.dumps({"rules": [{"pattern": "ts=[0-9]+", "replace": "ts=X"}]}))
r = eng("golden-diff", "--dir", ".", "--json"); d = json.loads(r.stdout)
scrub_red = (d["verdict"] == "DIVERGE" and r.returncode == 1
             and any("scrub-equal" in x["reason"] for x in d["diverged"]))
os.remove(os.path.join(w, "golden.scrub.json"))
res["AC-RD-09"] = bool(raw_red and scrub_red)
wr("golden/fixed.received.json", "NEW")
wr("golden/fixed" + SUF, "OLD")

# --- AC-RD-10: malformed declaration file -> exit 2, never silent
wr("golden.divergences.json", "{\x22divergences\x22: {\x22x\x22: {\x22adr\x22: \x22nope\x22}}}")
r = eng("golden-diff", "--dir", ".", "--json")
res["AC-RD-10"] = r.returncode == 2 and "invalid" in (r.stderr or "").lower()
os.remove(os.path.join(w, "golden.divergences.json"))

# --- AC-RD-11: roundtrip coverage by embedded id, advisory (exit 0 even with misses)
repo = os.path.join(w, "r")
os.makedirs(os.path.join(repo, "discovery")); os.makedirs(os.path.join(repo, "src"))
sh = lambda *a: run_in_text(repo, *a)
sh("git", "init", "-b", "main"); sh("git", "config", "user.email", "t@t")
sh("git", "config", "user.name", "t")
CAND = ("---\nevidence:\n  type: code\n  refs:\n    - \x22src/a.go\x22\n"
        "confidence: high\n---\n# c\n")
io.open(os.path.join(repo, "src", "a.go"), "w").write(
    "package main\n// uscha-spec: 001-covered\nfunc A() {}\n")
io.open(os.path.join(repo, "discovery", "001-covered.md"), "w").write(CAND)
io.open(os.path.join(repo, "discovery", "002-missing.md"), "w").write(CAND)
io.open(os.path.join(repo, "BEHAVIOR-LEDGER.md"), "w").write(
    "| # | candidate | evidence | confidence | verdict | adr |\n"
    "|---|-----------|----------|------------|---------|-----|\n"
    "| 1 | 001-covered.md | code | high | preserve | ADR-RD-001 |\n"
    "| 2 | 002-missing.md | code | high | fix | ADR-RD-002 |\n")
sh("git", "add", "-A"); sh("git", "commit", "-m", "x")
wr("c.json", json.dumps({"defaults": {"acceptance_file": "ACCEPTANCE.md"},
                         "repos": [{"name": "r", "path": "r", "type": "go"}],
                         "integration": {"enabled": False}}))
eng("init", "--config", "c.json", "--out", "L.json")
r = eng("roundtrip", "--ledger", "L.json", "--repo", "r", "--json")
d = json.loads(r.stdout)
res["AC-RD-11"] = (r.returncode == 0 and d["promoted"] == 2 and d["covered"] == 1
                   and d["missing"] == ["002-missing.md"] and d["advisory"] is True)

# --- AC-RD-12: the run PERSISTS (ledger + conditional dashboard); virgin ledger unchanged
L = json.load(open(os.path.join(w, "L.json")))
persisted = (L.get("roundtrip") or {}).get("covered") == 1
r = eng("dashboard", "--ledger", "L.json", "--json")
has = "roundtrip" in json.loads(r.stdout)
eng("init", "--config", "c.json", "--out", "Lv.json")
r = eng("dashboard", "--ledger", "Lv.json", "--json")
virgin = "roundtrip" in json.loads(r.stdout)
res["AC-RD-12"] = bool(persisted and has and not virgin)

sidecar(kit, ".oracle-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
