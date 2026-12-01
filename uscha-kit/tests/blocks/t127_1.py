import io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
BF = os.path.join(kit, "tests", "fixtures", "bootstrap-golden-hook")
IR = os.path.join(BF, "IR.json")
ORACLE = os.path.join(BF, "oracle", "ORACLE.json")
ORIGINAL = os.path.join(kit, "hooks", "block-approved-writes.py")
res = {}
w = tempfile.mkdtemp()

eng = lambda *a: run_engine(ENG, w, *a)

def oracle(impl):
    r = subprocess.run([sys.executable, ENG, "bootstrap-oracle", "--impl", impl,
                        "--oracle", ORACLE, "--json"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        rep = json.loads(r.stdout)
    except ValueError:
        rep = {}
    return r.returncode, rep

# AC-BS-01: the withheld oracle runs against a real impl and is a measured fact; the canonical
# system (the original guard) is all-green, exit 0
rc_o, rep_o = oracle(ORIGINAL)
res["AC-BS-01"] = (rc_o == 0 and rep_o.get("oracle_green") is True
                   and rep_o.get("passed") == rep_o.get("total") and rep_o.get("total", 0) >= 20)

# AC-BS-02: the oracle is decisive and names divergences -- a guard that allows a blocked case
# fails, case-by-case, exit 1; the runner consults no model
broken = os.path.join(BF, "broken", "source", "guard.py")
rc_b, rep_b = oracle(broken)
res["AC-BS-02"] = (rc_b == 1 and rep_b.get("oracle_green") is False
                   and rep_b.get("failed", 0) > 0
                   and any(not r["ok"] for r in rep_b.get("results", [])))

# AC-BS-03: the maker!=checker wall -- no compiled source references the withheld oracle
def refs_oracle(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            t = fh.read().lower()
        return "oracle" in t or "expected_exit" in t
    except OSError:
        return True
srcs = [os.path.join(BF, d, "source", "guard.py") for d in
        ("c-opus", "c-sonnet", "c-haiku", "c-opus-r2", "c-sonnet-r2")]
res["AC-BS-03"] = all(os.path.isfile(s) and not refs_oracle(s) for s in srcs)

# AC-BS-04: all three round-1 compilations compile-validate against the pinned canonical IR
def cv(comp):
    r = subprocess.run([sys.executable, ENG, "compile-validate", "--ir", IR,
                        "--compilation", comp, "--json"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        return json.loads(r.stdout).get("valid")
    except ValueError:
        return False
res["AC-BS-04"] = all(cv(os.path.join(BF, d, "COMPILATION.json")) is True
                      for d in ("c-opus", "c-sonnet", "c-haiku"))

# AC-BS-05: variance proves the three genuinely differ; advisory, never gates
rv = subprocess.run([sys.executable, ENG, "bootstrap-variance", "--impls",
                     os.path.join(BF, "c-opus", "source", "guard.py"),
                     os.path.join(BF, "c-sonnet", "source", "guard.py"),
                     os.path.join(BF, "c-haiku", "source", "guard.py"), "--json"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
try:
    vrep = json.loads(rv.stdout)
except ValueError:
    vrep = {}
res["AC-BS-05"] = (rv.returncode == 0 and vrep.get("all_distinct") is True
                   and vrep.get("advisory") is True
                   and len(vrep.get("implementations", [])) == 3)

# AC-BS-06: the S-gap loop is measured and bounded (N=2) -- a round-1 divergence records its
# failing cases to the ledger (the S-gap catalog is a measured fact, not narrated), and the
# improvement round closes the unanimous interpreter gap for at least one independent compiler
# (c-sonnet-r2 recompiled from the improved canonical package is oracle-green). Partial
# convergence is the honest outcome: the other round-2 recompile refines the gap rather than
# closing it, and N=2 reports that trajectory instead of chasing it.
os.makedirs(os.path.join(w, "r"))
io.open(os.path.join(w, "c.json"), "w").write(json.dumps({
    "defaults": {}, "repos": [{"name": "r", "path": "r", "type": "python"}],
    "integration": {"enabled": False}}))
eng("init", "--config", "c.json", "--out", "L.json")
eng("bootstrap-oracle", "--impl", os.path.join(BF, "c-haiku", "source", "guard.py"),
    "--oracle", ORACLE, "--ledger", "L.json", "--repo", "r")
L = json.load(io.open(os.path.join(w, "L.json"), encoding="utf-8"))
recs = L.get("bootstrap_oracle", [])
rc_r2, rep_r2 = oracle(os.path.join(BF, "c-sonnet-r2", "source", "guard.py"))
res["AC-BS-06"] = (len(recs) == 1 and recs[0].get("oracle_green") is False
                   and len(recs[0].get("failing", [])) > 0
                   and rc_r2 == 0 and rep_r2.get("oracle_green") is True)

# A judged program is measured on its BEHAVIOUR, so the oracle must not hand it the parent's
# instrumentation (1.90.0). coverage.py 7.x ships `a1_coverage.pth`, which starts a full
# Coverage in every python process that sees COVERAGE_PROCESS_START -- at interpreter start-up,
# before the program runs. Under USCHA_COVERAGE=1 that reached ~14,000 fixture children whose
# data is empty by construction, and Windows eventually refused to create processes (an oracle
# child that will not start reads as a compilation that failed its cases -- a wrong red about
# the fixture, produced by the instrument). `_judged_env()` drops the coverage START variables
# on the way into the child. Measured by RUNNING the oracle with the variable planted: the impl
# prints what it can see, and the case expects `clean`. Note the honest limit: only
# COVERAGE_PROCESS_START is planted here -- COVERAGE_PROCESS_CONFIG carries serialized config
# and a junk value would take down every python in this subtree, so the impl reports the whole
# COVERAGE_PROCESS_* class instead and the assertion is written against the class.
envdir = os.path.join(w, "judged-env")
os.makedirs(os.path.join(envdir, "oracle"))
io.open(os.path.join(envdir, "impl.py"), "w", encoding="utf-8", newline="\n").write(
    "import os\nimport sys\n"
    "sys.stdin.read()\n"
    "seen = sorted(k for k in os.environ if k.startswith(\x27COVERAGE_PROCESS_\x27))\n"
    "sys.stdout.write(\x27,\x27.join(seen) or \x27clean\x27)\n")
io.open(os.path.join(envdir, "oracle", "ORACLE.json"), "w", encoding="utf-8",
        newline="\n").write(json.dumps({"cases": [
    {"name": "no coverage start-up hook reaches a judged program",
     "payload": None, "expected_exit": 0, "expected_stdout": "clean"}]}))
io.open(os.path.join(envdir, "cov.rc"), "w", encoding="utf-8", newline="\n").write(
    "[run]\nparallel = True\ndata_file = %s\n"
    % os.path.join(envdir, ".coverage").replace("\\", "/"))
env_planted = dict(os.environ)
env_planted["COVERAGE_PROCESS_START"] = os.path.join(envdir, "cov.rc")
r_env = subprocess.run([sys.executable, ENG, "bootstrap-oracle",
                        "--impl", os.path.join(envdir, "impl.py"),
                        "--oracle", os.path.join(envdir, "oracle", "ORACLE.json"), "--json"],
                       env=env_planted, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
try:
    rep_env = json.loads(r_env.stdout)
except ValueError:
    rep_env = {}
res["reg-oracle-child-gets-no-coverage-hook"] = bool(
    r_env.returncode == 0 and rep_env.get("oracle_green") is True
    and all(c.get("ok") for c in rep_env.get("results", []))
    and rep_env.get("total") == 1)

sidecar(kit, ".bootstrap-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
