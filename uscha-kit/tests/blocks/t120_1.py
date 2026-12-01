import io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine, run_in_text
from _witness import witness, rstep_argv
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
res = {}
w = tempfile.mkdtemp(); repo = os.path.join(w, "r")
os.makedirs(os.path.join(repo, "reports")); os.makedirs(os.path.join(repo, "src"))

sh = lambda *a: run_in_text(repo, *a)

eng = lambda *a: run_engine(ENG, w, *a)

sh("git", "init", "-b", "main"); sh("git", "config", "user.email", "t@t")
sh("git", "config", "user.name", "t")
io.open(os.path.join(repo, "src", "calc.go"), "w").write("package main\nfunc Iva() {}\n")
sh("git", "add", "-A"); sh("git", "commit", "-m", "base")
io.open(os.path.join(repo, "reports", "junit.xml"), "w").write(
    '<testsuite tests="1" failures="0" errors="0" skipped="0"/>')

io.open(os.path.join(w, "c.json"), "w").write(json.dumps({
    "defaults": {"acceptance_file": "ACCEPTANCE.md",
                 "qa_tools_order": ["code-review", "judgment-day", "improve"],
                 "qa_tools_external": ["judgment-day", "improve"]},
    "repos": [{"name": "r", "path": "r", "type": "go"}],
    "integration": {"enabled": False}}))
eng("init", "--config", "c.json", "--out", "L.json")
witness(ENG, w, "L.json", "r")   # 2.10.0: born of a recorded test-run
for tool in ("code-review", "judgment-day", "improve"):
    eng(*rstep_argv(ENG, w, ["log-step", "--ledger", "L.json", "--repo", "r", "--tool", tool,
        "--iteration", "1", "--gated-reported", "0", "--files-changed", "0",
        "--tests-passed", "true"]))

def pr_ready():
    return eng("phase", "--ledger", "L.json", "--repo", "r", "--require", "pr-ready")

def cc(*extra):
    return eng("curation-check", "--ledger", "L.json", "--repo", "r", *extra)

def write_cand(name, body):
    os.makedirs(os.path.join(repo, "discovery"), exist_ok=True)
    io.open(os.path.join(repo, "discovery", name), "w").write(body)

def write_ledger(body, commit=False):
    io.open(os.path.join(repo, "BEHAVIOR-LEDGER.md"), "w").write(body)
    if commit:
        sh("git", "add", "-A"); sh("git", "commit", "-m", "ledger")

VALID = ("---\nevidence:\n  type: code\n  refs:\n    - \x22src/calc.go:1-2\x22\n"
         "confidence: high\n---\n# iva behavior\n")
HDR = ("# Behavior Ledger\n\n"
       "| # | candidate | evidence | confidence | verdict | adr |\n"
       "|---|-----------|----------|------------|---------|-----|\n")

# --- AC-RD-07 first half: no discovery/ -> feature unused, pr-ready reachable
before = pr_ready().returncode
unused = cc()
res["AC-RD-07"] = before == 0 and unused.returncode == 0

# --- AC-RD-01: valid candidate accepted (exit 1: awaiting verdict); malformed fm -> exit 2
write_cand("001-iva.md", VALID)
r = cc("--json"); d = json.loads(r.stdout)
valid_ok = r.returncode == 1 and d["candidates"] == ["001-iva.md"] and d["unjudged"] == ["001-iva.md"]
write_cand("002-bad.md", "---\nevidence:\n  type: guesswork\n  refs:\n    - \x22src/calc.go\x22\nconfidence: high\n---\n# bad\n")
r = cc("--json"); d = json.loads(r.stdout)
mal_ok = (r.returncode == 2 and d["malformed"]
          and d["malformed"][0]["candidate"] == "002-bad.md")
res["AC-RD-01"] = bool(valid_ok and mal_ok)
os.remove(os.path.join(repo, "discovery", "002-bad.md"))

# --- AC-RD-02: unresolvable evidence ref -> invalid, NAMED
write_cand("003-ghost.md", "---\nevidence:\n  type: code\n  refs:\n    - \x22src/nope.go:9\x22\nconfidence: low\n---\n# ghost\n")
r = cc("--json"); d = json.loads(r.stdout)
gm = [m for m in d["malformed"] if m["candidate"] == "003-ghost.md"]
res["AC-RD-02"] = (r.returncode == 2 and gm
                   and any("src/nope.go" in e for e in gm[0]["errors"]))
os.remove(os.path.join(repo, "discovery", "003-ghost.md"))

# --- AC-RD-03: unjudged candidate blocks pr-ready, reason NAMES it (attributable)
blocked = pr_ready()
res["AC-RD-03"] = (blocked.returncode == 1 and "001-iva.md" in blocked.stdout
                   and before == 0)

# --- AC-RD-06: the three verdicts land in three distinct buckets
write_cand("004-keep.md", VALID.replace("# iva behavior", "# keep me"))
write_cand("005-drop.md", VALID.replace("# iva behavior", "# drop me"))
write_ledger(HDR
             + "| 1 | 001-iva.md | code | high | fix | ADR-RD-001 |\n"
             + "| 2 | 004-keep.md | code | high | preserve | ADR-RD-002 |\n"
             + "| 3 | 005-drop.md | code | high | undefined | ADR-RD-003 |\n",
             commit=True)
r = cc("--json"); d = json.loads(r.stdout)
res["AC-RD-06"] = (r.returncode == 0
                   and d["promote_as_is"] == ["004-keep.md"]
                   and d["promote_with_declared_divergence"] == ["001-iva.md"]
                   and d["excluded"] == ["005-drop.md"])
# and the gate OPENS now that every candidate is judged -- closes the attributable arc
res["AC-RD-03"] = bool(res["AC-RD-03"] and pr_ready().returncode == 0)

# --- AC-RD-04: malformed ledger (fourth verdict state) -> exit 2, named
write_ledger(HDR + "| 1 | 001-iva.md | code | high | maybe | ADR-RD-001 |\n")
r = cc("--json"); d = json.loads(r.stdout)
# malformation must block via the PHASE gate too, and be attributed there (fresh review:
# the gate blocked with a generic message and only curation-check was tested)
pm = pr_ready()
res["AC-RD-04"] = (r.returncode == 2 and any("maybe" in e for e in d["ledger_errors"])
                   and pm.returncode == 1 and "BEHAVIOR-LEDGER.md" in pm.stdout)

# --- AC-RD-05: EDIT an existing committed row -> violation; and no git -> UNMEASURED
write_ledger(HDR
             + "| 1 | 001-iva.md | code | high | preserve | ADR-RD-001 |\n"
             + "| 2 | 004-keep.md | code | high | preserve | ADR-RD-002 |\n"
             + "| 3 | 005-drop.md | code | high | undefined | ADR-RD-003 |\n")
r = cc("--json"); d = json.loads(r.stdout)
tamper_ok = r.returncode == 2 and d["append_only"] == "violation"
# no-git shape: same tree copied outside any repo
import shutil as _sh
w2 = tempfile.mkdtemp(); _sh.copytree(repo, os.path.join(w2, "r"),
                                      ignore=_sh.ignore_patterns(".git"))
io.open(os.path.join(w2, "c.json"), "w").write(json.dumps({
    "defaults": {"acceptance_file": "ACCEPTANCE.md"},
    "repos": [{"name": "r", "path": "r", "type": "go"}],
    "integration": {"enabled": False}}))
def eng2(*a):
    env2 = dict(os.environ)
    env2["GIT_CEILING_DIRECTORIES"] = w2   # a .git ABOVE the tempdir must not un-break no-git
    return subprocess.run([sys.executable, ENG] + list(a), cwd=w2, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env2)
eng2("init", "--config", "c.json", "--out", "L.json")
r2 = eng2("curation-check", "--ledger", "L.json", "--repo", "r", "--json")
d2 = json.loads(r2.stdout)
res["AC-RD-05"] = bool(tamper_ok and d2["append_only"] == "unmeasured"
                       and d2["append_only"] != "ok")

# --- AC-RD-13: the SYNTHETIC integration scope must get a verdict, never a config crash
# (second recurrence of the 1.63.0 class -- the devloop now auto-runs spec-drift per pass)
ok13 = True
for cmdname in ("spec-drift", "curation-check", "roundtrip"):
    ri = eng(cmdname, "--ledger", "L.json", "--repo", "integration")
    if ri.returncode not in (0, 1) or "no config entry" in (ri.stdout + ri.stderr):
        ok13 = False
res["AC-RD-13"] = ok13

sidecar(kit, ".curation-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
