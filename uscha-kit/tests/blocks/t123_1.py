import io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine, run_in_text
from _witness import witness, rstep_argv
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
res = {}
w = tempfile.mkdtemp(); repo = os.path.join(w, "r")
os.makedirs(os.path.join(repo, "src")); os.makedirs(os.path.join(repo, "reports"))

sh = lambda *a: run_in_text(repo, *a)

eng = lambda *a: run_engine(ENG, w, *a)

sh("git", "init", "-b", "main"); sh("git", "config", "user.email", "t@t")
sh("git", "config", "user.name", "t")
io.open(os.path.join(repo, "src", "app.py"), "w").write(
    "def facturar(cliente, total):\n    return total\n\nclass Cliente:\n    pass\n")
io.open(os.path.join(repo, "orphan.py"), "w").write("def _hidden():\n    return 0\n")
io.open(os.path.join(repo, "requirements.txt"), "w").write("requests==2.31.0\n")
io.open(os.path.join(repo, "ACCEPTANCE.md"), "w").write(
    "- [ ] AC-1 - facturar returns the total\n")
os.makedirs(os.path.join(repo, "goldens"))
io.open(os.path.join(repo, "goldens", "case.approved.json"), "w").write("{}\n")
sh("git", "add", "-A"); sh("git", "commit", "-m", "base")
io.open(os.path.join(repo, "reports", "junit.xml"), "w").write(
    '<testsuite tests="1" failures="0" errors="0" skipped="0"/>')

io.open(os.path.join(w, "c.json"), "w").write(json.dumps({
    "defaults": {"acceptance_file": "ACCEPTANCE.md",
                 "qa_tools_order": ["code-review", "judgment-day", "improve"],
                 "qa_tools_external": ["judgment-day", "improve"]},
    "repos": [{"name": "r", "path": "r", "type": "python"}],
    "integration": {"enabled": False}}))
eng("init", "--config", "c.json", "--out", "L.json")
witness(ENG, w, "L.json", "r")   # 2.10.0: born of a recorded test-run
for tool in ("code-review", "judgment-day", "improve"):
    eng(*rstep_argv(ENG, w, ["log-step", "--ledger", "L.json", "--repo", "r", "--tool", tool,
        "--iteration", "1", "--gated-reported", "0", "--files-changed", "0",
        "--tests-passed", "true"]))
eng("log-gate", "--ledger", "L.json", "--repo", "r", "--iteration", "1",
    "--kind", "golden-diff", "--verdict", "pass")
before = eng("phase", "--ledger", "L.json", "--repo", "r",
             "--require", "pr-ready").returncode

io.open(os.path.join(w, "narr.json"), "w").write(json.dumps([
    {"type": "behavior", "statement": "facturar keeps AC-1: returns the total",
     "files": ["src/app.py:1"]},
    {"type": "decision_trace", "statement": "totals are never rounded", "files": []}]))
r = eng("discover", "--ledger", "L.json", "--repo", "r",
        "--narrated", os.path.join(w, "narr.json"))
DPATH = os.path.join(repo, "discovery", "CANDIDATE-DELTA.json")
delta = json.load(io.open(DPATH, encoding="utf-8"))
obs = delta["observations"]

# --- AC-DD-01: well-formed delta, every OBS fully typed
res["AC-DD-01"] = (r.returncode == 0 and len(obs) >= 4 and
                   all(o.get("id") and o.get("type") and o.get("evidence_class")
                       and o.get("provenance") for o in obs))

# --- AC-DD-02: skill input stays narrated; a self-classifying input is refused (exit 2)
narr = [o for o in obs if o["provenance"].get("tool") == "skill"]
io.open(os.path.join(w, "bad.json"), "w").write(json.dumps(
    [{"type": "behavior", "statement": "x", "evidence_class": "measured"}]))
rb = eng("discover", "--ledger", "L.json", "--repo", "r",
         "--narrated", os.path.join(w, "bad.json"))
res["AC-DD-02"] = (len(narr) == 2
                   and all(o["evidence_class"] == "narrated" for o in narr)
                   and rb.returncode == 2 and "self-classify" in rb.stderr)

# --- AC-DD-03: the measured OBS carries the ingested run's timestamp in its provenance
meas = [o for o in obs if o["evidence_class"] == "measured"]
res["AC-DD-03"] = (len(meas) == 1
                   and "ingested 20" in meas[0]["provenance"]["derivation"])

# --- AC-DD-04: re-running discovery over the unchanged fixture is byte-identical
b1 = io.open(DPATH, "rb").read()
eng("discover", "--ledger", "L.json", "--repo", "r",
    "--narrated", os.path.join(w, "narr.json"))
res["AC-DD-04"] = io.open(DPATH, "rb").read() == b1

# --- AC-DD-05: canonical_match populated exactly when an AC id matches
withm = [o for o in obs if o.get("canonical_match")]
res["AC-DD-05"] = len(withm) == 1 and withm[0]["canonical_match"] == "AC-1"

# --- AC-DD-06: the .md twin regenerates; a hand edit is overwritten AND named -- on
# stderr, so --json stdout stays parseable on this exact path (fresh-review MEDIUM)
TWIN = os.path.join(repo, "discovery", "CANDIDATE-DELTA.md")
orig = io.open(TWIN, encoding="utf-8").read()
io.open(TWIN, "a").write("HAND EDIT\n")
rt = eng("discover", "--ledger", "L.json", "--repo", "r",
         "--narrated", os.path.join(w, "narr.json"), "--json")
try:
    json.loads(rt.stdout)
    parseable = True
except ValueError:
    parseable = False
res["AC-DD-06"] = (io.open(TWIN, encoding="utf-8").read() == orig
                   and "overwritten" in rt.stderr and parseable)

ids = [o["id"] for o in obs]
# --- AC-CU-06: no batch path -- a comma list is refused, and the CLI offers no bulk flag
rc = eng("curate", "--ledger", "L.json", "--repo", "r",
         "--obs", ids[0] + "," + ids[1], "--verdict", "preserve")
hp = eng("curate", "--help")
res["AC-CU-06"] = (rc.returncode == 2 and "batch" in rc.stderr.lower()
                   and "--all" not in hp.stdout and "--accept" not in hp.stdout)

# --- AC-CU-01: promote over uncurated OBS refuses naming them; nothing moves; pr-ready
# blocks (attributable: it was green before the delta existed)
eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", meas[0]["id"],
    "--verdict", "preserve")
rp = eng("promote", "--ledger", "L.json", "--repo", "r")
blocked = eng("phase", "--ledger", "L.json", "--repo", "r", "--require", "pr-ready")
res["AC-CU-01"] = (before == 0 and rp.returncode == 1 and "REFUSED" in rp.stderr
                   and any(i in rp.stderr for i in ids if i != meas[0]["id"])
                   and not os.path.isfile(os.path.join(repo, "discovery",
                                                       "CANONICAL.json"))
                   and blocked.returncode == 1
                   and "INV-CURATION-01" in blocked.stdout + blocked.stderr)

# --- judge the rest: one fix, one undefined, the rest preserve
fix_id, und_id = narr[0]["id"], narr[1]["id"]
for oid in ids:
    if oid == meas[0]["id"]:
        continue
    v = "fix" if oid == fix_id else ("undefined" if oid == und_id else "preserve")
    eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", oid, "--verdict", v)
rp = eng("promote", "--ledger", "L.json", "--repo", "r", "--json")
canon = json.load(io.open(os.path.join(repo, "discovery", "CANONICAL.json"),
                          encoding="utf-8"))
lineage = set(it.get("derived_from") for it in canon["items"])
# --- AC-CU-02: preserve promoted with derived_from lineage
res["AC-CU-02"] = (rp.returncode == 0 and meas[0]["id"] in lineage
                   and all(it.get("derived_from") for it in canon["items"]))
# --- AC-CU-03: fix -> ISSUES-DEFERRED work item, never canonical
issues = io.open(os.path.join(repo, "ISSUES-DEFERRED.md"), encoding="utf-8").read()
res["AC-CU-03"] = fix_id in issues and fix_id not in lineage
# --- AC-CU-04: undefined stays OPEN in the readouts
rd = eng("dashboard", "--ledger", "L.json", "--json")
dash = json.loads(rd.stdout)
res["AC-CU-04"] = und_id in (dash.get("candidate_delta", {}).get("r", {})
                             .get("undefined_open") or [])
# --- AC-CU-05: re-curation SUPERSEDES; both records stay retrievable
eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", und_id,
    "--verdict", "preserve")
led = json.load(io.open(os.path.join(w, "L.json"), encoding="utf-8"))
recs = [c for c in led.get("curation", []) if c["obs_id"] == und_id]
res["AC-CU-05"] = (len(recs) == 2 and recs[0]["verdict"] == "undefined"
                   and recs[1]["verdict"] == "preserve")

# --- AC-DD-07: --path bounds the mechanical scans; empty match refuses named; the bound
# is recorded in the delta AND surfaced in the human-facing twin (field-found before
# FIELD-RUN-001; twin/seal/empty gaps closed after the fresh review)
rb1 = eng("discover", "--ledger", "L.json", "--repo", "r", "--path", "src/app.py",
          "--narrated", os.path.join(w, "narr.json"), "--json")
db = json.load(io.open(DPATH, encoding="utf-8"))
bnd = [o for o in db["observations"] if o["evidence_class"] != "narrated"]
TWINB = io.open(os.path.join(repo, "discovery", "CANDIDATE-DELTA.md"),
                encoding="utf-8").read()
rb2 = eng("discover", "--ledger", "L.json", "--repo", "r", "--path", "no/such/dir")
# empty bound must refuse, not silently scan the whole repo (fresh-review MEDIUM)
rb3 = eng("discover", "--ledger", "L.json", "--repo", "r", "--path", "",
          "--narrated", os.path.join(w, "narr.json"))
# ./src normalizes rather than being misattributed to a nonexistent path (fresh-review LOW)
rb4 = eng("discover", "--ledger", "L.json", "--repo", "r", "--path", "./src/app.py",
          "--narrated", os.path.join(w, "narr.json"))
# the bound is SEALED: hand-editing path in a bounded delta breaks the seal (fresh-review MED)
raw_b = json.load(io.open(DPATH, encoding="utf-8"))    # rb4 left a bounded delta
raw_b["path"] = "totally/other"
io.open(DPATH, "w", encoding="utf-8").write(json.dumps(raw_b, indent=2))
rb5 = eng("curate", "--ledger", "L.json", "--repo", "r", "--obs",
          raw_b["observations"][0]["id"], "--verdict", "preserve")
res["AC-DD-07"] = (rb1.returncode == 0 and db.get("path") == "src/app.py"
                   and bnd and all(o["provenance"]["files"][0].startswith("src/app.py")
                                   for o in bnd)
                   and "BOUNDED" in TWINB and "src/app.py" in TWINB
                   and rb2.returncode == 2 and "matches no tracked file" in rb2.stderr
                   and rb3.returncode == 2 and "empty" in rb3.stderr
                   and rb4.returncode == 0
                   and rb5.returncode == 2 and "seal" in rb5.stderr)
# restore the unbounded delta for the cases below; the rerun must succeed or the seal
# regressions afterward would silently run against a bounded delta (fresh-review nit)
rr0 = eng("discover", "--ledger", "L.json", "--repo", "r",
          "--narrated", os.path.join(w, "narr.json"))
res["AC-DD-07"] = bool(res["AC-DD-07"] and rr0.returncode == 0)

# --- regression: malformed narrated input (non-string ref) is a NAMED exit-2 refusal,
# never a TypeError traceback (fresh-review MEDIUM, reproduced pre-release)
io.open(os.path.join(w, "badref.json"), "w").write(json.dumps(
    [{"type": "behavior", "statement": "x", "files": [3]}]))
rr = eng("discover", "--ledger", "L.json", "--repo", "r",
         "--narrated", os.path.join(w, "badref.json"))
res["review-m1"] = rr.returncode == 2 and "list of strings" in rr.stderr

# --- regression: a class-flip hand edit (narrated -> measured) breaks the integrity
# seal even though the OBS id survives; curate refuses exit 2 (fresh-review MEDIUM)
raw = json.load(io.open(DPATH, encoding="utf-8"))
for o in raw["observations"]:
    if o["evidence_class"] == "narrated":
        o["evidence_class"] = "measured"
        break
io.open(DPATH, "w", encoding="utf-8").write(json.dumps(raw, indent=2))
rf = eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", ids[0],
         "--verdict", "preserve")
res["review-m3"] = rf.returncode == 2 and "seal" in rf.stderr

# --- regression: a STRUCTURALLY broken observation (provenance as a list) is a named
# malformation everywhere -- curate exit 2, dashboard/phase never traceback
# (fresh-review HIGH, reproduced pre-release)
raw["observations"][0]["provenance"] = ["not", "a", "dict"]
io.open(DPATH, "w", encoding="utf-8").write(json.dumps(raw, indent=2))
rh = eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", ids[0],
         "--verdict", "preserve")
rdash = eng("dashboard", "--ledger", "L.json", "--json")
rph = eng("phase", "--ledger", "L.json", "--repo", "r", "--require", "pr-ready")
res["review-h1"] = (rh.returncode == 2 and "shape invalid" in rh.stderr
                    and rdash.returncode == 0
                    and "Traceback" not in rdash.stderr
                    and rph.returncode == 1 and "Traceback" not in rph.stderr
                    and "invalid CANDIDATE-DELTA" in rph.stdout + rph.stderr)

sidecar(kit, ".delta-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
