import io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine, run_in_text
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
res = {}
w = tempfile.mkdtemp(); repo = os.path.join(w, "r")
os.makedirs(os.path.join(repo, "src"))

sh = lambda *a: run_in_text(repo, *a)

eng = lambda *a: run_engine(ENG, w, *a)

sh("git", "init", "-b", "main"); sh("git", "config", "user.email", "t@t")
sh("git", "config", "user.name", "t")
io.open(os.path.join(repo, "src", "app.py"), "w").write(
    "def facturar(total):\n    return total\n")
io.open(os.path.join(repo, "orphan.py"), "w").write("def _hidden():\n    return 0\n")
# a PUBLIC def OUTSIDE src -> a canonical static item outside the src bound, so AC-FV-06
# exercises the DENOMINATOR scoping, not just the file scan (fresh-review LOW)
os.makedirs(os.path.join(repo, "pkg"))
io.open(os.path.join(repo, "pkg", "mod.py"), "w").write("def exported():\n    return 1\n")
os.makedirs(os.path.join(repo, "goldens"))
io.open(os.path.join(repo, "goldens", "case.approved.json"), "w").write("{}\n")
sh("git", "add", "-A"); sh("git", "commit", "-m", "base")
io.open(os.path.join(w, "c.json"), "w").write(json.dumps({
    "defaults": {},
    "repos": [{"name": "r", "path": "r", "type": "python"}],
    "integration": {"enabled": False}}))
eng("init", "--config", "c.json", "--out", "L.json")
eng("log-gate", "--ledger", "L.json", "--repo", "r", "--iteration", "1",
    "--kind", "golden-diff", "--verdict", "pass")
io.open(os.path.join(w, "narr.json"), "w").write(json.dumps([
    {"type": "behavior", "statement": "facturar returns the total",
     "files": ["src/app.py:1"]}]))
eng("discover", "--ledger", "L.json", "--repo", "r",
    "--narrated", os.path.join(w, "narr.json"))
delta = json.load(io.open(os.path.join(repo, "discovery", "CANDIDATE-DELTA.json"),
                          encoding="utf-8"))
ids = [o["id"] for o in delta["observations"]]

# --- AC-FV-04 first half: uncurated OBS exist -> closure strictly < 1.0
r1 = eng("fidelity", "--ledger", "L.json", "--repo", "r", "--json")
f1 = json.loads(r1.stdout)["dimensions"]
half1 = (f1["curation_closure"]["value"] is not None
         and f1["curation_closure"]["value"] < 1.0)

for oid in ids:
    eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", oid,
        "--verdict", "preserve")
eng("promote", "--ledger", "L.json", "--repo", "r")
r2 = eng("fidelity", "--ledger", "L.json", "--repo", "r", "--json")
f2 = json.loads(r2.stdout)["dimensions"]

# --- AC-FV-01: every v0 dimension present, each with provenance and class
want = {"traceability", "behavior", "contracts", "curation_closure",
        "unexplained_code", "semantic"}
res["AC-FV-01"] = (set(f2) == want
                   and all(d.get("provenance") and d.get("class") in
                           ("measured", "advisory") for d in f2.values())
                   and f2["semantic"]["class"] == "advisory")
# --- AC-FV-02: a file with no lineage -> unexplained_code > 0, file NAMED
res["AC-FV-02"] = (f2["unexplained_code"]["value"] is not None
                   and f2["unexplained_code"]["value"] > 0
                   and "orphan.py" in f2["unexplained_code"]["files"])
# --- AC-FV-04 second half: all curated -> exactly 1.0
res["AC-FV-04"] = half1 and f2["curation_closure"]["value"] == 1.0
# --- AC-FV-05: deterministic -- same inputs, byte-identical output
r3 = eng("fidelity", "--ledger", "L.json", "--repo", "r", "--json")
res["AC-FV-05"] = r2.stdout == r3.stdout and r2.stdout
# --- AC-FV-03: advisory-as-blocking is an ENGINE refusal on both doors
io.open(os.path.join(w, "cg.json"), "w").write(json.dumps(
    {"defaults": {"fidelity": {"gate": ["semantic"]}}}))
rg = eng("fidelity", "--ledger", "L.json", "--repo", "r",
         "--config", os.path.join(w, "cg.json"))
rl = eng("log-gate", "--ledger", "L.json", "--repo", "r", "--iteration", "2",
         "--kind", "semantic", "--verdict", "fail")
res["AC-FV-03"] = (rg.returncode == 2 and "INV-ADVISORY-01" in rg.stderr
                   and rl.returncode == 2 and "invalid choice" in rl.stderr)
res["AC-FV-05"] = bool(res["AC-FV-05"])

# --- regression: a config that cannot be PARSED cannot silently disable the refusal
# door (fresh-review HIGH, reproduced pre-release); since 2.21.0 it is the one refusal of every
# consumer of a config: exit 1, the file and the JSON error
io.open(os.path.join(w, "broken.json"), "w").write("{ not json")
rb = eng("fidelity", "--ledger", "L.json", "--repo", "r",
         "--config", os.path.join(w, "broken.json"))
res["review-h2"] = rb.returncode == 1 and "is corrupt (invalid JSON" in rb.stderr

# --- AC-FV-06: fidelity respects the SAME --path bound the delta was produced with (user
# decision, FR-001) -- unexplained_code measures only files under the bound, and the scope
# is NAMED. Unbounded, orphan.py is unexplained; bounded to src, it is out of scope.
eng("discover", "--ledger", "L.json", "--repo", "r", "--path", "src",
    "--narrated", os.path.join(w, "narr.json"))
dl = json.load(io.open(os.path.join(repo, "discovery", "CANDIDATE-DELTA.json"),
                       encoding="utf-8"))
for o in dl["observations"]:
    eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", o["id"],
        "--verdict", "preserve")
eng("promote", "--ledger", "L.json", "--repo", "r")
rbnd = eng("fidelity", "--ledger", "L.json", "--repo", "r", "--json")
fb = json.loads(rbnd.stdout)
uc = fb["dimensions"]["unexplained_code"]
ct = fb["dimensions"]["contracts"]
# CANONICAL still holds exported@pkg/mod.py (unbounded promote in AC-FV-01..05 merged it),
# but a src-bounded fidelity must NOT count it against contracts -- denominator scoped too
res["AC-FV-06"] = (fb.get("path") == "src"
                   and "orphan.py" not in (uc.get("files") or [])
                   and "pkg/mod.py" not in (uc.get("files") or [])
                   and "bounded to src" in uc["provenance"]
                   and uc["value"] == 0.0
                   and ct["value"] == 1.0 and "bounded to src" in ct["provenance"])

# --- regression: a malformed delta is exit 2 for fidelity too, never mislabeled as
# "no delta" (fresh-review MEDIUM, reproduced pre-release)
io.open(os.path.join(repo, "discovery", "CANDIDATE-DELTA.json"), "w").write("{ nope")
rm = eng("fidelity", "--ledger", "L.json", "--repo", "r")
res["review-m4"] = (rm.returncode == 2 and "malformed" in rm.stderr
                    and "no delta" not in rm.stdout)

sidecar(kit, ".fidelity-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
