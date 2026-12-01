import io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
from _witness import witness, rstep_argv
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
res = {}
w = tempfile.mkdtemp(); repo = os.path.join(w, "r"); os.makedirs(os.path.join(repo, "reports"))

def sh(*a, **kw):
    return subprocess.run(list(a), cwd=kw.get("cwd", repo), capture_output=True, text=True)

eng = lambda *a: run_engine(ENG, w, *a)

def cfg(mode):
    d = {"defaults": {"acceptance_file": "ACCEPTANCE.md",
                      "qa_tools_order": ["code-review", "judgment-day", "improve"],
                      "qa_tools_external": ["judgment-day", "improve"]},
         "repos": [{"name": "r", "path": "r", "type": "go"}],
         "integration": {"enabled": False}}
    if mode is not None:
        d["defaults"]["clean_room"] = {"mode": mode}
    io.open(os.path.join(w, "c.json"), "w").write(json.dumps(d))

sh("git", "init", "-b", "main"); sh("git", "config", "user.email", "t@t")
sh("git", "config", "user.name", "t")
io.open(os.path.join(repo, "helper.go"), "w").write("package main\n")
io.open(os.path.join(repo, "check.py"), "w").write(
    "import os, sys\nsys.exit(0 if os.path.isfile('helper.go') else 1)\n")
sh("git", "add", "-A"); sh("git", "commit", "-m", "base")
io.open(os.path.join(repo, "reports", "junit.xml"), "w").write(
    '<testsuite tests="1" failures="0" errors="0" skipped="0"/>')

RUN = '"%s" check.py' % sys.executable

def make_ledger(name, mode):
    cfg(mode)
    eng("init", "--config", "c.json", "--out", name)
    witness(ENG, w, name, "r")   # 2.10.0: born of a recorded test-run
    for it, tool in ((1, "code-review"), (1, "judgment-day"), (1, "improve")):
        eng(*rstep_argv(ENG, w, ["log-step", "--ledger", name, "--repo", "r", "--tool", tool,
            "--iteration", str(it), "--gated-reported", "0", "--files-changed", "0",
            "--tests-passed", "true"]))
    return name

def pr_ready(name):
    return eng("phase", "--ledger", name, "--repo", "r", "--require", "pr-ready").returncode

# --- AC-CR-06: block absent -> identical behavior, and the fixture DOES reach pr-ready
make_ledger("L-off.json", None)
off_rc = pr_ready("L-off.json")
# --- the gate is attributable: same facts, clean-room declared -> blocked
make_ledger("L-on.json", "final")
on_rc = pr_ready("L-on.json")
res["AC-CR-06"] = (off_rc == 0 and on_rc == 1)

# --- AC-CR-02 + AC-CR-04: a green run records ref, worktree_sha and wall clock
head = sh("git", "rev-parse", "HEAD").stdout.strip()
r = eng("cleanroom", "--ledger", "L-on.json", "--repo", "r", "--run", RUN, "--json")
rec = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
res["AC-CR-02"] = (r.returncode == 0 and rec.get("ok") is True
                   and rec.get("status") == "GREEN" and isinstance(rec.get("wall_ms"), int))
res["AC-CR-04"] = rec.get("worktree_sha") == head and rec.get("ref") == head
# and with green clean-room evidence for HEAD, the gate opens
res["AC-CR-06"] = bool(res["AC-CR-06"] and pr_ready("L-on.json") == 0)

# --- AC-CR-05: no leftover worktree
wl = sh("git", "worktree", "list").stdout
res["AC-CR-05"] = "uscha-cleanroom" not in wl

# --- AC-CR-03: a NEW commit makes the previous clean-room evidence stale for the gate
io.open(os.path.join(repo, "other.go"), "w").write("package main\n")
sh("git", "add", "-A"); sh("git", "commit", "-m", "second")
res["AC-CR-03"] = pr_ready("L-on.json") == 1

# --- AC-CR-01: green in the maker's tree, RED against the commit alone
sh("git", "rm", "-q", "--cached", "helper.go")
sh("git", "commit", "-q", "-m", "drop helper")
local = subprocess.run([sys.executable, "check.py"], cwd=repo, capture_output=True)
r = eng("cleanroom", "--ledger", "L-on.json", "--repo", "r", "--run", RUN, "--json")
rec = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
res["AC-CR-01"] = (local.returncode == 0 and r.returncode == 1
                   and rec.get("status") == "RED" and pr_ready("L-on.json") == 1)

# --- AC-CR-07: a failing setup is SETUP_FAILED, distinct from a red suite
r = eng("cleanroom", "--ledger", "L-on.json", "--repo", "r", "--run", RUN,
        "--setup", '"%s" -c "import sys; sys.exit(3)"' % sys.executable, "--json")
rec = json.loads(r.stdout) if r.stdout.strip().startswith("{") else {}
res["AC-CR-07"] = rec.get("status") == "SETUP_FAILED" and rec.get("ok") is False

# --- AC-CR-08: `integration` is a SYNTHETIC scope, never present in config["repos"], and
# _repo_cfg exits on an unknown name. The gate resolved the repo path without the guard every
# other call site uses, so declaring the clean-room turned the integration merge gate into a
# config-error crash instead of a phase verdict. It must degrade like any other repo.
_ip = eng("phase", "--ledger", "L-on.json", "--repo", "integration", "--require", "pr-ready")
res["AC-CR-08"] = (_ip.returncode == 1
                   and "no config entry" not in (_ip.stdout + _ip.stderr)
                   and "PHASE integration" in _ip.stdout)

sidecar(kit, ".cleanroom-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
