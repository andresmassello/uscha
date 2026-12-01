import importlib.util, io, json, os, subprocess, sys
kit, root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import bench_cached, sidecar, run_engine
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
BENCH = os.path.join(kit, "tests", "fixtures", "diamond-bench")
CL = os.path.join(kit, "tests", "fixtures", "controlled-language")
LL = os.path.join(BENCH, "ledger-lite")
res = {}
spec = importlib.util.spec_from_file_location("qa_ledger_t135", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)

run = lambda *a: run_engine(ENG, None, *a)

d0 = bench_cached("bench")
byarch = {r["archetype"]: r for r in d0.get("raw", [])}

# AC-MU-01: single-unit Python entries unchanged -- the same bench verdicts, the same scheduler
# lang-compare numbers, the same noise-floor aggregate, and a single-unit compilation (guard,
# c-opus) still carries entry_unit/units exactly as a one-source-file entry always has.
WANT_VERDICT = {"crud-store": "PASS", "guard": "PARTIAL", "parser": "PASS",
                "protocol-adapter": "PASS", "rate-limiter": "PASS", "rest-handler": "PARTIAL",
                "scheduler": "PARTIAL", "state-machine": "PASS", "transformer": "PARTIAL",
                "ui-render": "PASS", "worker": "PASS"}
py_verdicts_ok = all(byarch.get(a, {}).get("verdict") == v for a, v in WANT_VERDICT.items())
rc_sh = run("lang-compare", "--free", os.path.join(CL, "scheduler-free"),
           "--controlled", os.path.join(CL, "scheduler-controlled"), "--json")
try:
    rep_sh = json.loads(rc_sh.stdout)
except ValueError:
    rep_sh = {}
lang_ok = (rep_sh.get("verdict") == "IMPROVED"
          # variance_score is interpreter-sensitive (ADR-027: ast.walk counts differ on 3.8 vs
          # 3.13 -- 0.0195 here reads 0.023 on 3.8); pin the VERDICT and the direction, never
          # the decimal -- the same lesson the r2 ratios taught
          and 0.015 <= (rep_sh.get("free", {}).get("variance_score") or 0) <= 0.03
          and 0.17 <= (rep_sh.get("controlled", {}).get("variance_score") or 0) <= 0.20)
r2d0 = bench_cached("r2")
agg = r2d0.get("aggregate", {})
r2_ok = (agg.get("verdict") == "NOISY" and agg.get("signal") == 1 and agg.get("noisy") == 7
        and agg.get("noise") == 2 and agg.get("measured") == 10)
guard_opus = next((c for c in byarch.get("guard", {}).get("compilations", [])
                   if c.get("model") == "opus"), {})
guard_unit_ok = (guard_opus.get("entry_unit") == "source/guard.py"
                and guard_opus.get("units") == 1)
res["AC-MU-01"] = bool(py_verdicts_ok and lang_ok and r2_ok and guard_unit_ok)

# AC-MU-02: ledger-lite carries the bench's first IR with real edges (ADR-001, the seam
# decision); every blind compilation ships two sha-validated source units mapped in the trace
# manifest; the oracle runs through the entry unit (cli) over both units; the fidelity
# descriptor lists names from both units.
ir = json.load(io.open(os.path.join(LL, "IR.json"), encoding="utf-8"))
ir_ok = (sum(1 for n in ir.get("nodes", []) if n.get("type") == "DECISION") >= 1
        and len(ir.get("edges", [])) >= 2)
comp_ok = True
for m in ("codex", "opus", "sonnet", "haiku"):
    cpath = os.path.join(LL, "c-" + m, "COMPILATION.json")
    with io.open(cpath, encoding="utf-8-sig") as fh:
        c = json.load(fh)
    if len(c.get("source", [])) != 2:
        comp_ok = False
    rv = run("compile-validate", "--ir", os.path.join(LL, "IR.json"), "--compilation", cpath)
    if rv.returncode != 0:
        comp_ok = False
    units = set(e.get("unit") for e in c.get("trace_manifest", []))
    if units != {"source/model.py", "source/cli.py"}:
        comp_ok = False
ll_rec = byarch.get("ledger-lite", {})
bench_ok = (ll_rec.get("verdict") == "PASS"
           and all(c.get("oracle", {}).get("passed") == 24
                   and c.get("oracle", {}).get("total") == 24
                   and c.get("entry_unit") == "source/cli.py"
                   and c.get("units") == 2
                   for c in ll_rec.get("compilations", [])))
fid = bench_cached("fidelity")
fid_by = {r["archetype"]: r for r in fid.get("raw", [])}
ll_fid = fid_by.get("ledger-lite", {})
fid_ok = bool(ll_fid.get("compilations")) and all(
    c.get("fidelity", {}).get("static_surface", {}).get("names") == ["main", "post"]
    for c in ll_fid.get("compilations", []))
res["AC-MU-02"] = bool(ir_ok and comp_ok and bench_ok and fid_ok)

# AC-MU-03: discrimination holds for the multi-unit entry -- the stub and every wrong/
# (including the one that breaks the seam by computing balances in the CLI, and the one that
# ignores the model unit entirely) score below oracle-green.
oracle_path = os.path.join(LL, "oracle", "ORACLE.json")
stub_r = run("bootstrap-oracle", "--impl", os.path.join(LL, "stub", "source", "cli.py"),
            "--oracle", oracle_path, "--json")
try:
    stub_rep = json.loads(stub_r.stdout)
except ValueError:
    stub_rep = {}
stub_ok = stub_rep.get("oracle_green") is False
wrong_dir = os.path.join(LL, "wrong")
wrong_names = sorted(d for d in os.listdir(wrong_dir)
                     if os.path.isfile(os.path.join(wrong_dir, d, "source", "cli.py")))
wrong_verdicts = {}
for wn in wrong_names:
    wr = run("bootstrap-oracle", "--impl", os.path.join(wrong_dir, wn, "source", "cli.py"),
             "--oracle", oracle_path, "--json")
    try:
        wrep = json.loads(wr.stdout)
    except ValueError:
        wrep = {}
    wrong_verdicts[wn] = wrep.get("oracle_green")
wrong_ok = bool(wrong_names) and all(v is False for v in wrong_verdicts.values())
named_ok = (wrong_verdicts.get("balance-in-cli") is False
           and wrong_verdicts.get("ignores-model") is False)
disc_ok = (ll_rec.get("discrimination") or {}).get("stub_green") is False
res["AC-MU-03"] = bool(stub_ok and wrong_ok and named_ok and disc_ok)

sidecar(kit, ".multi-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
