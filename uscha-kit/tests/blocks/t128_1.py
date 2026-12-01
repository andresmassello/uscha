import hashlib, importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import bench_cache_path, bench_cached, sidecar
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
BENCH = os.path.join(kit, "tests", "fixtures", "diamond-bench")
res = {}
spec = importlib.util.spec_from_file_location("qa_ledger_t128", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)

def bench(dirpath):
    r = subprocess.run([sys.executable, ENG, "bench", "--dir", dirpath, "--json"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}

# AC-DB-01: bench over the committed dir emits a table; a PASS entry's numbers are a real run;
# DIAMOND-BENCH.md is written. Both come from the ONE cached full pass (--out + --json).
d = bench_cached("bench")
byarch = {r["archetype"]: r for r in d.get("raw", [])}
oracle = os.path.join(BENCH, "parser", "oracle", "ORACLE.json")
impl = os.path.join(BENCH, "parser", "c-opus", "source", "impl.py")
rr = subprocess.run([sys.executable, ENG, "bootstrap-oracle", "--impl", impl, "--oracle", oracle,
                     "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace")
direct = json.loads(rr.stdout)["passed"]
outp = bench_cache_path("md")
res["AC-DB-01"] = (d.get("entries") == 12 and byarch.get("parser", {}).get("verdict") == "PASS"
                   and byarch.get("crud-store", {}).get("verdict") == "PASS"
                   and all(r["verdict"] != "PENDING" for r in d.get("raw", []))
                   and any(c["oracle"]["passed"] == direct
                           for c in byarch["parser"]["compilations"] if c["model"] == "opus")
                   and os.path.isfile(outp) and os.path.getsize(outp) > 0)

disc_ok = all((r.get("discrimination") or {}).get("stub_green") is False
              for r in d.get("raw", []) if r.get("discrimination"))

w = tempfile.mkdtemp()
EXIT0 = "import sys\nsys.exit(0)\n"

def mk_ir(entry):
    cdir = os.path.join(entry, "canonical")
    os.makedirs(cdir)
    io.open(os.path.join(cdir, "ACCEPTANCE.md"), "w").write("- [ ] AC-X-01 do the thing\n")
    io.open(os.path.join(cdir, "CONSTITUTION.md"), "w").write("- **INV-X-01 — an invariant.** b\n")
    g = q._extract_ir(cdir, {})
    io.open(os.path.join(entry, "IR.json"), "w", encoding="utf-8").write(json.dumps(g))
    return g

def mk_oracle(entry):
    odir = os.path.join(entry, "oracle")
    os.makedirs(odir)
    io.open(os.path.join(odir, "ORACLE.json"), "w").write(
        json.dumps({"cases": [{"name": "c", "raw_stdin": "x", "expected_exit": 0}]}))

def mk_stub(entry, code):
    sdir = os.path.join(entry, "stub")
    os.makedirs(sdir)
    io.open(os.path.join(sdir, "stub.py"), "w", newline="\n").write(code)

def mk_comp(entry, model, body, ir):
    sdir = os.path.join(entry, "c-" + model, "source")
    os.makedirs(sdir)
    p = os.path.join(sdir, "impl.py")
    io.open(p, "w", newline="\n").write(body)
    sha = hashlib.sha256(io.open(p, "rb").read()).hexdigest()
    ids = [n["id"] for n in ir["nodes"]]
    c = {"schema_version": q.COMPILE_SCHEMA,
         "canonical_ir": {"ir_hash": ir["_integrity"], "schema_version": q.IR_SCHEMA},
         "target_stack": "python", "implementation_constraints": ["x"],
         "source": [{"unit": "source/impl.py", "sha256": sha}], "tests": [],
         "trace_manifest": [{"unit": "source/impl.py", "implements": ids}],
         "unresolved_intent": [{"ir_region": "AC-X-01", "decision": "d", "rationale": "r"}],
         "compilation_report": {"stack": "python", "model": model, "model_version": model,
                                "timestamps": {}, "constraint_handling": "x"}}
    c["_integrity"] = q._compile_seal(c)
    io.open(os.path.join(entry, "c-" + model, "COMPILATION.json"), "w",
            encoding="utf-8").write(json.dumps(c))

nd = os.path.join(w, "nondiscrim")
os.makedirs(nd)
ir_nd = mk_ir(nd)
mk_oracle(nd)
mk_stub(nd, EXIT0)
for i, m in enumerate(("opus", "sonnet", "haiku")):
    mk_comp(nd, m, "# v%d\n" % i + EXIT0, ir_nd)

cv = os.path.join(w, "converged")
os.makedirs(cv)
ir_cv = mk_ir(cv)
mk_oracle(cv)
mk_stub(cv, "import sys\nsys.exit(1)\n")
mk_comp(cv, "opus", EXIT0, ir_cv)
mk_comp(cv, "sonnet", EXIT0, ir_cv)
mk_comp(cv, "haiku", "# different\n" + EXIT0, ir_cv)

p3 = os.path.join(w, "pass3")
os.makedirs(p3)
ir_p3 = mk_ir(p3)
mk_oracle(p3)
mk_stub(p3, "import sys\nsys.exit(1)\n")
for i, m in enumerate(("opus", "sonnet", "haiku")):
    mk_comp(p3, m, "# d%d\n" % i + EXIT0, ir_p3)

pd = os.path.join(w, "pending")
os.makedirs(pd)
mk_ir(pd)
mk_oracle(pd)

td = bench(w)
tv = {r["archetype"]: r["verdict"] for r in td.get("raw", [])}
# AC-DB-02: discrimination -- committed stubs never green; an oracle a stub satisfies is FAIL
res["AC-DB-02"] = (disc_ok and tv.get("nondiscrim") == "FAIL")
# AC-DB-03: PASS logic -- 3 green + distinct is PASS; a byte-identical pair is FAIL, not PASS
res["AC-DB-03"] = (byarch.get("parser", {}).get("verdict") == "PASS"
                   and tv.get("pass3") == "PASS" and tv.get("converged") == "FAIL")
# AC-DB-05: an entry with no compilations is PENDING, counted, not dropped
res["AC-DB-05"] = (tv.get("pending") == "PENDING")
# AC-DB-04: model identities anonymized in the headline; raw mapping present
# ADR-042: four compilers now, and the letters MOVED -- the map is built over the sorted
# model names, so `codex` takes M1 and haiku/opus/sonnet each shift one letter. Pinning the
# exact map is the point: a silent re-lettering would make every published M<n> claim wrong.
res["AC-DB-04"] = (d.get("model_map") == {"codex": "M1", "haiku": "M2", "opus": "M3",
                                          "sonnet": "M4"}
                   and all(any(mm in t["compilers"] for mm in ("M1", "M2", "M3", "M4"))
                           for t in d["table"] if t["verdict"] in ("PASS", "PARTIAL")))

def refs(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as fh:
            t = fh.read().lower()
        return "oracle" in t or "expected_exit" in t or "expected_stdout" in t
    except OSError:
        return True

srcs = [os.path.join(BENCH, a, "c-" + m, "source", "impl.py")
        for a in ("parser", "state-machine", "transformer")
        for m in ("opus", "sonnet", "haiku")]
# AC-DB-06: the maker!=checker wall holds across every bench entry
res["AC-DB-06"] = all(os.path.isfile(s) and not refs(s) for s in srcs)

# Bench-growth criteria (ADR-020): measured over the five new entries in the same run.
NEW5 = ("rest-handler", "crud-store", "worker", "ui-render", "protocol-adapter")
def entry_complete(e):
    p = os.path.join(BENCH, e)
    return all(os.path.isfile(os.path.join(p, *rel)) for rel in (
        ("canonical", "SPEC.md"), ("canonical", "ACCEPTANCE.md"),
        ("canonical", "CONSTITUTION.md"), ("IR.json",), ("oracle", "ORACLE.json"),
        ("stub", "stub.py")))
res["AC-BG-01"] = (d.get("entries") == 12 and all(entry_complete(e) for e in NEW5)
                   and all(r["verdict"] != "PENDING" for r in d.get("raw", [])))
res["AC-BG-02"] = all((byarch.get(e, {}).get("discrimination") or {}).get("stub_green") is False
                      for e in NEW5)
def refs_orc(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as fh:
            t = fh.read().lower()
        return "oracle" in t or "expected_exit" in t or "expected_stdout" in t
    except OSError:
        return True
# 4 since ADR-042: the cross-vendor arm compiles every entry, and its source is held to the
# same maker!=checker wall. Every NEW5 entry is Python (the JS entry, rate-limiter, is not one
# of them), so the unit path is source/impl.py for all four compilers.
res["AC-BG-03"] = all(all(c["compile_valid"] for c in byarch.get(e, {}).get("compilations", []))
                      and len(byarch.get(e, {}).get("compilations", [])) == 4
                      and all(not refs_orc(os.path.join(BENCH, e, "c-" + m, "source", "impl.py"))
                              for m in ("codex", "opus", "sonnet", "haiku"))
                      for e in NEW5)
wk_spec = io.open(os.path.join(BENCH, "worker", "canonical", "SPEC.md"),
                  encoding="utf-8").read()
res["AC-BG-04"] = ("Stated boundary" in wk_spec and "not exercise real parallelism" in wk_spec
                   or ("Stated boundary" in wk_spec and "real parallelism" in wk_spec))
# AC-BG-05: the discrimination evidence is COMMITTED and reproducible -- every plausible-wrong
# implementation under each new entry's wrong/ must score below oracle-green (the ADR-020
# review finding: a prose note is not evidence; a red run of a committed fixture is)
def wrongs_red(e):
    wd = os.path.join(BENCH, e, "wrong")
    ws = sorted(f for f in os.listdir(wd) if f.endswith(".py")) if os.path.isdir(wd) else []
    if not ws:
        return False
    try:
        with io.open(os.path.join(BENCH, e, "oracle", "ORACLE.json"),
                     encoding="utf-8-sig") as fh:
            wcases = (json.load(fh) or {}).get("cases") or []
    except (OSError, ValueError):
        return False
    for wf in ws:
        r = subprocess.run([sys.executable, ENG, "bootstrap-oracle", "--impl",
                            os.path.join(wd, wf), "--oracle",
                            os.path.join(BENCH, e, "oracle", "ORACLE.json"), "--json"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        try:
            if json.loads(r.stdout).get("oracle_green") is not False:
                return False
        except ValueError:
            return False
    return True
res["AC-BG-05"] = d.get("entries") == 12 and all(wrongs_red(e) for e in NEW5)

# Fidelity-per-compiler criteria (ADR-022): advisory descriptor, opt-in, UNMEASURED named.
df1 = bench_cached("fidelity")
# determinism re-run over the guard entry ONLY (a full second 27-compilation bench pass is
# minutes of subprocess launches on Windows; one entry proves determinism at 1/9 the cost)
gdir = os.path.join(w, "fidsub")
os.makedirs(gdir)
shutil.copytree(os.path.join(BENCH, "guard"), os.path.join(gdir, "guard"))
rf2 = subprocess.run([sys.executable, ENG, "bench", "--dir", gdir, "--fidelity", "--json"],
                     capture_output=True, text=True, encoding="utf-8", errors="replace")
try:
    df2 = json.loads(rf2.stdout)
except ValueError:
    df2 = {}
allc1 = [c for r in df1.get("raw", []) for c in r["compilations"]]
allc0 = [c for r in d.get("raw", []) for c in r["compilations"]]
res["AC-FC-01"] = (bool(allc1) and all("fidelity" in c for c in allc1)
                   and all("fidelity" not in c for c in allc0))
def fid_ok(rec):
    ir_g = json.load(io.open(os.path.join(BENCH, rec["archetype"], "IR.json"),
                             encoding="utf-8"))
    node_ids_g = set(nd["id"] for nd in ir_g["nodes"])
    for c in rec["compilations"]:
        fd = c["fidelity"]
        want = (round(c["oracle"]["passed"] / c["oracle"]["total"], 3)
                if c["oracle"]["total"] else None)
        if fd["oracle_passrate"] != want:
            return False
        cj_g = json.load(io.open(os.path.join(BENCH, rec["archetype"], c["dir"],
                                              "COMPILATION.json"), encoding="utf-8-sig"))
        cov = set(nid for e3 in cj_g.get("trace_manifest") or []
                  for nid in (e3.get("implements") or []) if nid in node_ids_g)
        if fd["trace_coverage"] != round(len(cov) / max(len(node_ids_g), 1), 3):
            return False
    return True
g1 = [r for r in df1.get("raw", []) if r["archetype"] == "guard"][0]
g2 = [r for r in df2.get("raw", []) if r["archetype"] == "guard"][0]
res["AC-FC-02"] = (fid_ok(g1) and all(
    a["fidelity"]["static_surface"] == b["fidelity"]["static_surface"]
    for a, b in zip(g1["compilations"], g2["compilations"])))
v_flag = dict((r["archetype"], r["verdict"]) for r in df1.get("raw", []))
v_none = dict((r["archetype"], r["verdict"]) for r in d.get("raw", []))
# closure is the literal UNMEASURED where no human verdict exists, and exactly
# judged/total where one does (ADR-023) -- never any other shape, never a fabricated 0.0
def closure_ok(c):
    cl = c["fidelity"]["curation_closure"]
    if cl == "UNMEASURED":
        return "curation" not in c["fidelity"]
    cu = c["fidelity"].get("curation") or {}
    return (isinstance(cl, float) and cu.get("judged", 0) >= 1
            and cl == round(float(cu["judged"]) / max(cu.get("total", 1), 1), 3))
res["AC-FC-03"] = (all(closure_ok(c) for c in allc1) and v_flag == v_none)

sidecar(kit, ".bench-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
