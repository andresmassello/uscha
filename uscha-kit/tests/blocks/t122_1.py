import io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
res = {}
w = tempfile.mkdtemp()

eng = lambda *a: run_engine(ENG, w, *a)

# --- AC-SF-01: derivation is deterministic -- two runs, byte-identical, well-formed
eng("facts", "--out", "f1.json")
eng("facts", "--out", "f2.json")
b1 = io.open(os.path.join(w, "f1.json"), "rb").read()
b2 = io.open(os.path.join(w, "f2.json"), "rb").read()
d = json.loads(b1)
res["AC-SF-01"] = (b1 == b2 and d["version"] and d["subcommands"]["count"] > 30
                   and "facts" in d["subcommands"]["list"]
                   and d["skills"]["count"] == len(d["skills"]["list"]))

# --- AC-SF-02: an injected wrong claim fails the check NAMING file, key and both values
io.open(os.path.join(w, "wrong.md"), "w").write(
    "the kit v9.9.9 ships with 999 subcommands and 99 skills\n")
r = eng("facts", "--check", "wrong.md", "--out", "f1.json")
out = r.stdout
res["AC-SF-02"] = (r.returncode == 1 and "wrong.md:1" in out and "9.9.9" in out
                   and "999" in out and "99" in out and "FACTUAL DRIFT" in out)

# --- AC-SF-03: a stale committed facts file is itself drift, named
stale = dict(d); stale["version"] = "0.0.0"
io.open(os.path.join(w, "stale.json"), "w").write(
    json.dumps(stale, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
io.open(os.path.join(w, "right.md"), "w").write(
    "the kit v%s ships %d subcommands and %d skills\n"
    % (d["version"], d["subcommands"]["count"], d["skills"]["count"]))
r = eng("facts", "--check", "right.md", "--out", "stale.json")
res["AC-SF-03"] = r.returncode == 1 and "stale" in r.stdout

# --- AC-SF-04: correct claims + fresh facts -> exit 0
r = eng("facts", "--check", "right.md", "--out", "f1.json")
# ...and the list in the kit's README names every subcommand of the parser, and no other (JB-05: it said 81 and named 75)
with io.open(os.path.join(kit, "README.md"), encoding="utf-8") as fh:
    section = fh.read().split("## Ledger subcommands", 1)[1]
named = section.split("`")[1].split(" - ")
off = sorted(set(named) ^ set(d["subcommands"]["list"]))
res["AC-SF-04"] = r.returncode == 0 and not off and len(named) == len(set(named))

# --- AC-SF-05: the engine STAGED in the Codex layout (<plugin>/skills/uscha-devloop, VERSION at
# the plugin root) derives the same version, subcommands and skills. A fixed-depth root walk made
# runtime behavior diverge by install location (fresh review, reproduced): version None and 0
# skills from skills/uscha-devloop/. (2.21.0: the staged tree is built here; the repo no longer
# carries a committed copy. The bench fact is None outside the repo, so it is not compared.)
import shutil
stage = os.path.join(w, "codex-layout")
shutil.copytree(os.path.join(kit, ".claude", "skills"), os.path.join(stage, "skills"),
                ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy2(os.path.join(kit, "VERSION"), os.path.join(stage, "VERSION"))
TWIN = os.path.join(stage, "skills", "uscha-devloop", "qa_ledger.py")
rt = subprocess.run([sys.executable, TWIN, "facts", "--out", "ftwin.json"],
                    cwd=w, capture_output=True, text=True)
tb = json.loads(io.open(os.path.join(w, "ftwin.json"), "rb").read()) if rt.returncode == 0 else {}
res["AC-SF-05"] = (rt.returncode == 0 and all(tb.get(k) == d[k] for k in ("version", "subcommands", "skills")))

sidecar(kit, ".facts-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)) + (" | README.md names other subcommands: %s" % off if off else ""))
