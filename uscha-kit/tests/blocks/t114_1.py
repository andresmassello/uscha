import io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine_text
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
res = {}
w = tempfile.mkdtemp(); repo = os.path.join(w, "r")
os.makedirs(os.path.join(repo, "src")); os.makedirs(os.path.join(repo, "docs", "adr"))

def sh(args, when=None, cwd=repo):
    env = dict(os.environ)
    if when:
        env["GIT_AUTHOR_DATE"] = when; env["GIT_COMMITTER_DATE"] = when
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, env=env)

sh(["git", "init", "-b", "main"]); sh(["git", "config", "user.email", "t@t"])
sh(["git", "config", "user.name", "t"])
io.open(os.path.join(repo, "SPEC.md"), "w").write("---\ngoverns:\n  - src/**\n---\n# spec\n")
io.open(os.path.join(repo, "docs", "adr", "ADR-001-a.md"), "w").write("no frontmatter\n")
io.open(os.path.join(repo, "docs", "adr", "ADR-002-b.md"), "w").write(
    "---\ngoverns: []\n---\n# a negative decision\n")
io.open(os.path.join(repo, "src", "a.py"), "w").write("x=1\n")
sh(["git", "add", "-A"]); sh(["git", "commit", "-m", "one"], when="2026-01-01T00:00:00Z")
io.open(os.path.join(repo, "src", "a.py"), "w").write("x=2\n")
sh(["git", "add", "-A"]); sh(["git", "commit", "-m", "two"], when="2026-03-01T00:00:00Z")

cfg = {"defaults": {"acceptance_file": "ACCEPTANCE.md"},
       "repos": [{"name": "r", "path": "r", "type": "python"}], "integration": {"enabled": False}}
io.open(os.path.join(w, "c.json"), "w").write(json.dumps(cfg))
eng = lambda *a: run_engine_text(ENG, w, *a)
eng("init", "--config", "c.json", "--out", "L.json")

# readiness BEFORE any drift run -- AC-SD-04 compares numerically after.
r = eng("readiness", "--ledger", "L.json", "--json"); before = json.loads(r.stdout).get("score")

# AC-SD-01: src/a.py moved 59 days after the spec, default lag 30 -> SPEC_STALE, file listed,
# and the command still exits 0 (advisory NEVER gates).
r = eng("spec-drift", "--ledger", "L.json", "--repo", "r", "--json"); d = json.loads(r.stdout)
rows = {x["file"]: x for x in d["results"]}
spec = rows.get("SPEC.md", {})
res["AC-SD-01"] = (r.returncode == 0 and spec.get("verdict") == "SPEC_STALE"
                   and "src/a.py" in spec.get("newer_files", []))

# AC-SD-03: the ADR without frontmatter is UNMAPPED -- visibly distinct from clean.
adr = rows.get("docs/adr/ADR-001-a.md", {})
res["AC-SD-03"] = adr.get("verdict") == "UNMAPPED" and adr.get("verdict") != "CLEAN"

# AC-SD-05: an EXPLICIT empty governs list is a declaration, not an omission. A negative ADR
# governs no code and never will; reporting it UNMAPPED forever is how an advisory becomes
# noise and gets ignored. Must be distinct from BOTH other verdicts.
neg = rows.get("docs/adr/ADR-002-b.md", {})
res["AC-SD-05"] = (neg.get("verdict") == "NO-CODE"
                   and neg.get("verdict") != adr.get("verdict")
                   and neg.get("verdict") != "CLEAN")

# AC-SD-02: commit the spec AFTER the governed change -> no advisory.
io.open(os.path.join(repo, "SPEC.md"), "a").write("updated\n")
sh(["git", "add", "-A"]); sh(["git", "commit", "-m", "spec refresh"], when="2026-04-01T00:00:00Z")
r = eng("spec-drift", "--ledger", "L.json", "--repo", "r", "--json"); d = json.loads(r.stdout)
rows = {x["file"]: x for x in d["results"]}
res["AC-SD-02"] = r.returncode == 0 and rows.get("SPEC.md", {}).get("verdict") == "CLEAN"

# AC-SD-04: the advisory is in the ledger AND the readiness score is numerically unchanged.
L = json.load(open(os.path.join(w, "L.json")))
r = eng("readiness", "--ledger", "L.json", "--json"); after = json.loads(r.stdout).get("score")
res["AC-SD-04"] = bool(L.get("spec_drift")) and before == after

# dashboard passthrough: key present now, absent on a virgin ledger (schema stability).
r = eng("dashboard", "--ledger", "L.json", "--json"); has = "spec_drift" in json.loads(r.stdout)
eng("init", "--config", "c.json", "--out", "L2.json")
r = eng("dashboard", "--ledger", "L2.json", "--json"); virgin = "spec_drift" in json.loads(r.stdout)
dash_ok = has and not virgin

sidecar(kit, ".specdrift-cases.json", res)
bad = [k for k, v in res.items() if not v] + ([] if dash_ok else ["dashboard-passthrough"])
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(bad))
