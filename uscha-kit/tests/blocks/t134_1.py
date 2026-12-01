import importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit, root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import bench_cached, sidecar
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
BENCH = os.path.join(kit, "tests", "fixtures", "diamond-bench")
CL = os.path.join(kit, "tests", "fixtures", "controlled-language")
res = {}
spec = importlib.util.spec_from_file_location("qa_ledger_t134", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)

def run(*a, env=None):
    return subprocess.run([sys.executable, ENG] + list(a), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env)

def bench_json(dirpath, fidelity=False):
    args = ["bench", "--dir", dirpath, "--json"] + (["--fidelity"] if fidelity else [])
    r = run(*args)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}

# AC-JS-01: Python untouched -- the bench now reports 12 entries (rate-limiter and ledger-lite
# join the 10 original Python archetypes) but every Python verdict is pinned exactly as it was
# before ADR-028/ADR-029; bench-r2's aggregate is unaffected (neither rate-limiter nor
# ledger-lite has r2/, so neither ever enters "measured"); lang-compare over the scheduler pair
# is byte-for-byte the same computation (the refactor routes JS and multi-unit entries through
# new organs, it does not touch the Python single-unit metrics path at all).
d0 = bench_cached("bench")
# transformer moved PASS -> PARTIAL in 1.99.0 (ADR-042) -- the cross-vendor arm is the only
# compiler that fails `extra-field-tolerated`, and it declared that exact reading in its
# unresolved_intent before the oracle disagreed with it.
WANT_VERDICT = {"crud-store": "PASS", "guard": "PARTIAL", "ledger-lite": "PASS",
                "parser": "PASS", "protocol-adapter": "PASS", "rest-handler": "PARTIAL",
                "scheduler": "PARTIAL", "state-machine": "PASS", "transformer": "PARTIAL",
                "ui-render": "PASS", "worker": "PASS"}
py_verdicts_ok = all(
    next((r for r in d0.get("raw", []) if r["archetype"] == a), {}).get("verdict") == v
    for a, v in WANT_VERDICT.items())
r2d0 = bench_cached("r2")
agg = r2d0.get("aggregate", {})
rl_r2 = next((r for r in r2d0.get("raw", []) if r["archetype"] == "rate-limiter"), {})
ll_r2 = next((r for r in r2d0.get("raw", []) if r["archetype"] == "ledger-lite"), {})
# re-pinned with AC-R2-03 (ADR-042). `measured` stays 10 and both these entries stay
# has_r2 False: the cross-vendor arm's second round deliberately covered only the entries that
# already had one, so rate-limiter and ledger-lite are still absent rather than half-measured.
r2_ok = (agg.get("verdict") == "NOISY" and agg.get("signal") == 1 and agg.get("noisy") == 7
        and agg.get("noise") == 2 and agg.get("measured") == 10 and rl_r2.get("has_r2") is False
        and ll_r2.get("has_r2") is False)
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
guard_impl = os.path.join(BENCH, "guard", "c-opus", "source", "guard.py")
gm = q._impl_metrics(guard_impl)
guard_ok = isinstance(gm.get("ast_nodes"), int) and "error" not in gm
res["AC-JS-01"] = bool(d0.get("entries") == 12 and py_verdicts_ok and r2_ok and lang_ok
                       and guard_ok)

# AC-JS-02: the JS entry itself, run through the SAME oracle/discrimination organs as every
# Python entry -- and the honest failure mode when node is absent. Written so the case is
# meaningful whether or not this machine has node on PATH (CI does); when it does, a second,
# harness-controlled absence is simulated so the "node missing" path is exercised for real
# rather than only described.
node = shutil.which("node")
rl_dir = os.path.join(BENCH, "rate-limiter")
rl_rec = next((r for r in d0.get("raw", []) if r["archetype"] == "rate-limiter"), {})
if node is None:
    res["AC-JS-02"] = bool(rl_rec.get("verdict") == "PENDING"
                           and "node not on PATH" in (rl_rec.get("reason") or ""))
else:
    comp_ok = (rl_rec.get("verdict") == "PASS" and len(rl_rec.get("compilations", [])) == 4
              and all(c.get("compile_valid") and c.get("oracle", {}).get("passed") == 25
                      and c.get("oracle", {}).get("total") == 25
                      for c in rl_rec.get("compilations", [])))
    oracle_path = os.path.join(rl_dir, "oracle", "ORACLE.json")
    stub_r = run("bootstrap-oracle", "--impl", os.path.join(rl_dir, "stub", "stub.js"),
                "--oracle", oracle_path, "--json")
    try:
        stub_rep = json.loads(stub_r.stdout)
    except ValueError:
        stub_rep = {}
    stub_ok = stub_rep.get("oracle_green") is False
    wrong_dir = os.path.join(rl_dir, "wrong")
    wrong_files = sorted(f for f in os.listdir(wrong_dir) if f.endswith(".js"))
    wrong_ok = len(wrong_files) > 0
    for wf in wrong_files:
        wr = run("bootstrap-oracle", "--impl", os.path.join(wrong_dir, wf),
                 "--oracle", oracle_path, "--json")
        try:
            wrep = json.loads(wr.stdout)
        except ValueError:
            wrep = {}
        if wrep.get("oracle_green") is not False:
            wrong_ok = False

    # Node-absent simulation: a one-entry temp copy of rate-limiter, run with a PATH stripped
    # down to only the python executable's own directory -- node cannot be found there.
    tdir = tempfile.mkdtemp()
    shutil.copytree(rl_dir, os.path.join(tdir, "rate-limiter"))
    absent_env = dict(os.environ)
    absent_env["PATH"] = os.path.dirname(sys.executable)
    if os.name == "nt":
        absent_env["SystemRoot"] = os.environ.get("SystemRoot", "")
    ar = run("bench", "--dir", tdir, "--json", env=absent_env)
    try:
        absent_rep = json.loads(ar.stdout)
    except ValueError:
        absent_rep = {}
    absent_rec = next((r for r in absent_rep.get("raw", [])
                       if r["archetype"] == "rate-limiter"), {})
    absent_ok = (absent_rec.get("verdict") == "PENDING"
                and "node not on PATH" in (absent_rec.get("reason") or "")
                and any(c.get("oracle", {}).get("unmeasured")
                        for c in absent_rec.get("compilations", [])))
    res["AC-JS-02"] = bool(comp_ok and stub_ok and wrong_ok and absent_ok)

# AC-JS-03: the honesty of the JS metric -- no stdlib JS AST, so ast_nodes is None and the
# structural distance drops to the two dimensions both sides actually have; the static surface
# is the module's OWN exports, reported by node itself (not narrated by a heuristic).
if node is None:
    opus_impl = os.path.join(rl_dir, "c-opus", "source", "impl.js")
    m_opus = q._impl_metrics(opus_impl)
    res["AC-JS-03"] = bool(m_opus.get("ast_nodes") is None and isinstance(m_opus.get("loc"), int)
                           and "fs" in (m_opus.get("imports") or []))
else:
    opus_impl = os.path.join(rl_dir, "c-opus", "source", "impl.js")
    sonnet_impl = os.path.join(rl_dir, "c-sonnet", "source", "impl.js")
    m_opus = q._impl_metrics(opus_impl)
    m_sonnet = q._impl_metrics(sonnet_impl)
    metrics_ok = (m_opus.get("ast_nodes") is None and isinstance(m_opus.get("loc"), int)
                 and "fs" in (m_opus.get("imports") or []))
    ia, ib = set(m_opus["imports"]), set(m_sonnet["imports"])
    jac = (len(ia & ib) / len(ia | ib)) if (ia or ib) else 1.0
    dloc = abs(m_opus["loc"] - m_sonnet["loc"]) / max(m_opus["loc"], m_sonnet["loc"], 1)
    expected_dist = round((dloc + (1.0 - jac)) / 2.0, 6)
    dist = q._struct_distance(m_opus, m_sonnet)
    dist_ok = round(dist, 6) == expected_dist
    sonnet_dir = os.path.join(rl_dir, "c-sonnet")
    sobs, suns = q._extract_static_js(sonnet_dir, ["source/impl.js"])
    stmt_set = set(o["statement"] for o in sobs)
    static_ok = (stmt_set == {"source/impl.js exports function isInt",
                              "source/impl.js exports function main",
                              "source/impl.js exports function run"}
                and not suns)
    # scoped to the one entry -- a full 11-entry --fidelity pass reruns every oracle case for
    # every compilation a second time (minutes of subprocess launches on Windows) and proves
    # nothing more about rate-limiter than this one-entry copy does.
    fdir = tempfile.mkdtemp()
    shutil.copytree(rl_dir, os.path.join(fdir, "rate-limiter"))
    fid_rep = bench_json(fdir, fidelity=True)
    rl_fid = next((r for r in fid_rep.get("raw", []) if r["archetype"] == "rate-limiter"), {})
    fid_ok = bool(rl_fid.get("compilations"))
    for c in rl_fid.get("compilations", []):
        ss = c.get("fidelity", {}).get("static_surface")
        # 3 (sonnet, haiku), 6 (opus), 8 (codex, ADR-042). The set is pinned as MEASURED
        # exports, not as a bound: the claim here is that node reports the module's own surface,
        # so a compiler that decomposes further is a legitimate new value, and a value NOT in
        # this set means the reader stopped being node.
        if not isinstance(ss, dict) or ss.get("functions") not in (3, 6, 8):
            fid_ok = False
            continue
        names = ss.get("names")
        if not isinstance(names, list) or names != sorted(names):
            fid_ok = False
    res["AC-JS-03"] = bool(metrics_ok and dist_ok and static_ok and fid_ok)

sidecar(kit, ".js-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
