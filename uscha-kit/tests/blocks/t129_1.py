import hashlib, importlib.util, io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
CL = os.path.join(kit, "tests", "fixtures", "controlled-language")
FREE = os.path.join(CL, "free")
CTRL = os.path.join(CL, "controlled")
res = {}
spec = importlib.util.spec_from_file_location("qa_ledger_t129", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)

def lc(free, ctrl):
    r = subprocess.run([sys.executable, ENG, "lang-compare", "--free", free,
                        "--controlled", ctrl, "--json"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        return r.returncode, json.loads(r.stdout)
    except ValueError:
        return r.returncode, {}

# AC-CL-01: lang-compare over the two committed arms emits report + per-arm + delta + verdict
outp = os.path.join(tempfile.mkdtemp(), "CL.md")
r = subprocess.run([sys.executable, ENG, "lang-compare", "--free", FREE, "--controlled", CTRL,
                    "--out", outp, "--json"], capture_output=True, text=True, encoding="utf-8",
                   errors="replace")
try:
    rep = json.loads(r.stdout)
except ValueError:
    rep = {}
res["AC-CL-01"] = (r.returncode == 0 and "free" in rep and "controlled" in rep
                   and "delta" in rep and rep.get("verdict") in ("REDUCED", "MIXED", "NO EFFECT", "WORSE")
                   and os.path.isfile(outp) and os.path.getsize(outp) > 0)

# AC-CL-02: two arms with DIFFERENT oracles are refused (exit 2); committed arms share the oracle
w = tempfile.mkdtemp()
a1 = os.path.join(w, "a1")
a2 = os.path.join(w, "a2")
for a, txt in ((a1, json.dumps({"cases": [{"name": "x", "raw_stdin": "a", "expected_exit": 0}]})),
               (a2, json.dumps({"cases": [{"name": "x", "raw_stdin": "b", "expected_exit": 2}]}))):
    os.makedirs(os.path.join(a, "oracle"))
    io.open(os.path.join(a, "oracle", "ORACLE.json"), "w").write(txt)
rc_mm = subprocess.run([sys.executable, ENG, "lang-compare", "--free", a1, "--controlled", a2],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
shared = (q._sha256_file(os.path.join(FREE, "oracle", "ORACLE.json")) == q._sha256_file(os.path.join(CTRL, "oracle", "ORACLE.json")))
res["AC-CL-02"] = (rc_mm.returncode == 2 and "DIFFERENT oracles" in rc_mm.stderr and shared)

# AC-CL-03: both arms' 3 compilations compile-validate against their pinned IR; no leakage
def cv(arm, m):
    r = subprocess.run([sys.executable, ENG, "compile-validate", "--ir",
                        os.path.join(arm, "IR.json"), "--compilation",
                        os.path.join(arm, "c-" + m, "COMPILATION.json"), "--json"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(r.stdout).get("valid")
    except ValueError:
        return False

def refs(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as fh:
            t = fh.read().lower()
        return "oracle" in t or "expected_exit" in t
    except OSError:
        return True

allvalid = all(cv(arm, m) is True for arm in (FREE, CTRL) for m in ("opus", "sonnet", "haiku"))
noleak = all(not refs(os.path.join(arm, "c-" + m, "source", "guard.py"))
             for arm in (FREE, CTRL) for m in ("opus", "sonnet", "haiku"))
res["AC-CL-03"] = allvalid and noleak

# AC-CL-04: the verdict is behaviour-first. A zero delta is NO EFFECT (a null, first-class); and
# reduced variance WITH a behavioural regression (a lost all-green) is MIXED, never REDUCED -- the
# regression cannot be masked as a win (the M4 convergence-toward-worse lesson).
def mk_arm(entry, bodies, cases):
    cdir = os.path.join(entry, "canonical")
    os.makedirs(cdir)
    io.open(os.path.join(cdir, "ACCEPTANCE.md"), "w").write("- [ ] AC-X-01 do the thing\n")
    io.open(os.path.join(cdir, "CONSTITUTION.md"), "w").write("- **INV-X-01 — an inv.** b\n")
    g = q._extract_ir(cdir, {})
    io.open(os.path.join(entry, "IR.json"), "w", encoding="utf-8").write(json.dumps(g))
    os.makedirs(os.path.join(entry, "oracle"))
    io.open(os.path.join(entry, "oracle", "ORACLE.json"), "w").write(json.dumps({"cases": cases}))
    ids = [n["id"] for n in g["nodes"]]
    for m, body in bodies.items():
        sdir = os.path.join(entry, "c-" + m, "source")
        os.makedirs(sdir)
        p = os.path.join(sdir, "impl.py")
        io.open(p, "w", newline="\n").write(body)
        sha = hashlib.sha256(io.open(p, "rb").read()).hexdigest()
        c = {"schema_version": q.COMPILE_SCHEMA,
             "canonical_ir": {"ir_hash": g["_integrity"], "schema_version": q.IR_SCHEMA},
             "target_stack": "python", "implementation_constraints": ["x"],
             "source": [{"unit": "source/impl.py", "sha256": sha}], "tests": [],
             "trace_manifest": [{"unit": "source/impl.py", "implements": ids}],
             "unresolved_intent": [{"ir_region": "AC-X-01", "decision": "d", "rationale": "r"}],
             "compilation_report": {"stack": "python", "model": m, "model_version": m,
                                    "timestamps": {}, "constraint_handling": "x"}}
        c["_integrity"] = q._compile_seal(c)
        io.open(os.path.join(entry, "c-" + m, "COMPILATION.json"), "w",
                encoding="utf-8").write(json.dumps(c))

EXIT0 = "import sys\nsys.exit(0)\n"
ONE = [{"name": "c", "raw_stdin": "x", "expected_exit": 0}]
TWO = [{"name": "a", "raw_stdin": "x", "expected_exit": 0},
       {"name": "b", "raw_stdin": "y", "expected_exit": 0}]
bodies = {"opus": "# a\n" + EXIT0, "sonnet": "# bb\n" + EXIT0, "haiku": "# ccc\n" + EXIT0}
ne_free = os.path.join(w, "nef")
os.makedirs(ne_free)
ne_ctrl = os.path.join(w, "nec")
os.makedirs(ne_ctrl)
mk_arm(ne_free, bodies, ONE)
mk_arm(ne_ctrl, bodies, ONE)
rc_ne, rep_ne = lc(ne_free, ne_ctrl)
# MIXED: free = 3 varied impls, all oracle-green (high variance); controlled = 3 near-identical
# impls that pass only case a (lost the all-green, low variance) -> MIXED, not REDUCED
BAD = "import sys\nsys.exit(0 if 'x' in sys.stdin.read() else 2)\n"
mx_free = os.path.join(w, "mxf")
os.makedirs(mx_free)
mx_ctrl = os.path.join(w, "mxc")
os.makedirs(mx_ctrl)
mk_arm(mx_free, {"opus": "# aaaa\nimport json\n" + EXIT0, "sonnet": "# b\n" + EXIT0,
                 "haiku": "# ccccccc\nimport re\n" + EXIT0}, TWO)
mk_arm(mx_ctrl, {"opus": "# a\n" + BAD, "sonnet": "# a\n" + BAD + " \n",
                 "haiku": "# a\n" + BAD + "  \n"}, TWO)
rc_mx, rep_mx = lc(mx_free, mx_ctrl)
res["AC-CL-04"] = (rc_ne == 0 and rep_ne.get("verdict") == "NO EFFECT"
                   and rep_ne["delta"]["variance_score"] == 0.0
                   and rc_mx == 0 and rep_mx.get("verdict") == "MIXED"
                   and rep_mx["delta"]["variance_score"] < 0
                   and rep_mx["delta"]["oracle_green"] < 0)

# AC-CL-05: the unresolved_intent proxy is deterministic and per-arm
rc_a, rep_a = lc(FREE, CTRL)
rc_b, rep_b = lc(FREE, CTRL)
def proxy(a):
    return (a["ui_count"], a["ui_distinct_regions"], a["ui_rationale_len"])
res["AC-CL-05"] = (all(k in rep_a["free"] for k in ("ui_count", "ui_distinct_regions",
                                                    "ui_rationale_len"))
                   and proxy(rep_a["free"]) == proxy(rep_b["free"])
                   and proxy(rep_a["controlled"]) == proxy(rep_b["controlled"]))

# AC-CL-06: the reference guard passes the shared oracle; controlled IR differs from free IR
# while the oracle is byte-identical
rg = subprocess.run([sys.executable, ENG, "bootstrap-oracle", "--impl",
                     os.path.join(kit, "hooks", "block-approved-writes.py"),
                     "--oracle", os.path.join(FREE, "oracle", "ORACLE.json"), "--json"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
try:
    ref_green = json.loads(rg.stdout).get("oracle_green")
except ValueError:
    ref_green = None
free_ir = json.load(io.open(os.path.join(FREE, "IR.json"), encoding="utf-8"))["_integrity"]
ctrl_ir = json.load(io.open(os.path.join(CTRL, "IR.json"), encoding="utf-8"))["_integrity"]
res["AC-CL-06"] = (ref_green is True and free_ir != ctrl_ir
                   and q._sha256_file(os.path.join(FREE, "oracle", "ORACLE.json")) == q._sha256_file(os.path.join(CTRL, "oracle", "ORACLE.json")))

# Controlled-language v0.2 criteria (ADR-021): the control arm and the de-confounded re-run,
# measured live and pinned to the recorded verdicts.
PF = os.path.join(CL, "parser-free")
PC = os.path.join(CL, "parser-controlled")
GR2 = os.path.join(CL, "guard-free-r2")
def cv2(arm, m, unit):
    r = subprocess.run([sys.executable, ENG, "compile-validate", "--ir",
                        os.path.join(arm, "IR.json"), "--compilation",
                        os.path.join(arm, "c-" + m, "COMPILATION.json"), "--json"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        ok = json.loads(r.stdout).get("valid") is True
    except ValueError:
        return False
    return ok and not refs(os.path.join(arm, "c-" + m, unit.replace("/", os.sep)))
pf_ir = json.load(io.open(os.path.join(PF, "IR.json"), encoding="utf-8"))["_integrity"]
pc_ir = json.load(io.open(os.path.join(PC, "IR.json"), encoding="utf-8"))["_integrity"]
res["AC-CL2-01"] = (pf_ir != pc_ir and q._sha256_file(os.path.join(PF, "oracle", "ORACLE.json")) == q._sha256_file(os.path.join(PC, "oracle", "ORACLE.json"))
                    and all(cv2(PC, m, "source/impl.py") for m in ("opus", "sonnet", "haiku"))
                    and all(cv2(GR2, m, "source/guard.py") for m in ("opus", "sonnet", "haiku")))
rc_ctl, rep_ctl = lc(PF, PC)
res["AC-CL2-02"] = (rc_ctl == 0 and rep_ctl.get("verdict") == "NO EFFECT"
                    and rep_ctl["free"]["greens"] == 3 and rep_ctl["controlled"]["greens"] == 3)
rc_dc, rep_dc = lc(GR2, os.path.join(CL, "controlled"))
# The variance signal is version-stable (-0.263 on 3.8 and 3.13 alike) and is the pin. The
# VERDICT is runtime-dependent by a measured fact: controlled/c-haiku's guard declares
# "Python 3.8+" but uses a `tuple[bool, str]` annotation, which crashes at def-time on 3.8
# (0/23 there) -- a real portability defect OF THAT BLIND COMPILATION, caught by the matrix
# cell and recorded here; the artifact stays untouched (editing a blind compilation would
# fabricate the experiment). Expected verdict: REDUCED on >=3.9 (the experiment's stated
# runtime), MIXED on 3.8 where that one artifact is broken.
expected_dc = "REDUCED" if sys.version_info >= (3, 9) else "MIXED"
res["AC-CL2-03"] = (rc_dc == 0 and rep_dc.get("verdict") == expected_dc
                    and rep_dc["delta"]["variance_score"] < -0.05
                    and q._sha256_file(os.path.join(GR2, "oracle", "ORACLE.json")) == q._sha256_file(os.path.join(CL, "controlled", "oracle", "ORACLE.json")))
res["AC-CL2-04"] = all(os.path.isfile(os.path.join(kit, "..", f)) for f in
                       ("CONTROLLED-LANGUAGE-REPORT.md", "CONTROLLED-LANGUAGE-CONTROL.md",
                        "CONTROLLED-LANGUAGE-DECONFOUNDED.md"))

sidecar(kit, ".lang-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
