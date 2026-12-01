import argparse, contextlib, importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
IMPL = os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py")
BENCH = os.path.join(kit, "tests", "fixtures", "diamond-bench")
PREV_TAG = "v2.20.1"
TMPS, res, why = [], {}, {}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


mod = load(IMPL, "uscha_engine_rt2")
REAL_RUN = subprocess.run


@contextlib.contextmanager
def faults(plan):
    """patch subprocess.run: an ORACLE child (the call carrying the engine's case timeout and a stdin) is
    answered by plan(n, i) -- a fault kind, or None = run it for real -- where n counts the calls for that
    child and i is the order in which that child first appeared"""
    seen, order = {}, []

    def fake(cmd, *a, **k):
        if k.get("timeout") == mod._BOOTSTRAP_CASE_TIMEOUT and k.get("input") is not None:
            key = (tuple(cmd), k["input"])
            if key not in seen:
                seen[key] = 0
                order.append(key)
            seen[key] += 1
            fault = plan(seen[key], order.index(key))
            if fault == "oserror":
                raise OSError("injected: could not start")
            if fault == "timeout":
                raise subprocess.TimeoutExpired(cmd, k["timeout"])
            if fault == "dll":
                return subprocess.CompletedProcess(cmd, 3221225794, "", "")
        return REAL_RUN(cmd, *a, **k)
    subprocess.run = fake
    try:
        yield seen
    finally:
        subprocess.run = REAL_RUN


KINDS = ("oserror", "timeout", "dll")


def comp_json(eng, entry_dir):
    return json.dumps(eng._rt_entry(entry_dir, "crud-store"), sort_keys=True)


w = tempfile.mkdtemp(prefix="uscha-rt2-")
TMPS.append(w)
shutil.copytree(os.path.join(BENCH, "crud-store"), os.path.join(w, "crud-store"))
ENTRY = os.path.join(w, "crud-store")
healthy = comp_json(mod, ENTRY)
hrec = json.loads(healthy)
h_beh = [c.get("behaviour") for c in hrec["compilations"]]

# AC-RT-05: a transient fault -- every oracle child fails its FIRST run, in all three ways -- is retried once
# and the entry is EXACTLY the healthy entry
with faults(lambda n, i: KINDS[i % 3] if n == 1 else None) as seen:
    got_a = comp_json(mod, ENTRY)
res["AC-RT-05"] = bool(got_a == healthy and all(isinstance(b, int) for b in h_beh)
                       and seen and max(seen.values()) == 2)
why["AC-RT-05"] = "healthy behaviour %s; transient run equal=%s; runs per child max %s" % (
    h_beh, got_a == healthy, max(seen.values()) if seen else None)

# AC-RT-06: a PERSISTENT fault -- the child never starts, or dies with STATUS_DLL_INIT_FAILED on every run -- reads
# behaviour UNMEASURED with the faults counted, never a lower number; the round trip's own aggregate carries the
# total; a healthy run has no such field. A case that TIMES OUT on both runs is a program that hangs, a behaviour
# miss exactly as before (the committed bench has one: scheduler/c-haiku): no fault is counted for it.
rt6 = True
why["AC-RT-06"] = ""
with faults(lambda n, i: "timeout"):
    rec_t = json.loads(comp_json(mod, ENTRY))
rt6 = all(isinstance(c.get("behaviour"), int) and "behaviour_infra_faults" not in c for c in rec_t["compilations"])
why["AC-RT-06"] += " timeout twice: behaviour=%s;" % [c.get("behaviour") for c in rec_t["compilations"]]
for kind in ("oserror", "dll"):
    with faults(lambda n, i, k=kind: k):
        rec_b = json.loads(comp_json(mod, ENTRY))
    comps = rec_b["compilations"]
    ok_b = (bool(comps) and all(c.get("behaviour") == "UNMEASURED" and (c.get("behaviour_infra_faults") or 0) > 0
                                and all(n.get("behaviour") is None for n in c["nodes"]) for c in comps))
    rt6 = rt6 and ok_b
    why["AC-RT-06"] += " %s: behaviour=%s faults=%s;" % (
        kind, [c.get("behaviour") for c in comps], [c.get("behaviour_infra_faults") for c in comps])


def roundtrip(eng, d):
    out, rc = io.StringIO(), None
    try:
        with contextlib.redirect_stdout(out):
            eng.cmd_bench_roundtrip(argparse.Namespace(dir=d, out=None, json=True))
    except SystemExit as exc:
        rc = exc.code
    return rc, out.getvalue()


rc_h, out_h = roundtrip(mod, w)
with faults(lambda n, i: "dll"):
    rc_f, out_f = roundtrip(mod, w)
try:
    agg_h, agg_f = json.loads(out_h)["aggregate"], json.loads(out_f)["aggregate"]
    want_total = sum(c.get("behaviour_infra_faults", 0) for r in json.loads(out_f)["raw"]
                     for c in r["compilations"])
except ValueError:
    agg_h, agg_f, want_total = {}, {}, -1
res["AC-RT-06"] = bool(rt6 and "behaviour_infra_faults" not in agg_h and "behaviour_infra_faults" not in out_h
                       and agg_f.get("behaviour_infra_faults") == want_total and want_total > 0)
why["AC-RT-06"] += " aggregate healthy=%s faulted=%s" % (agg_h.get("behaviour_infra_faults"),
                                                         agg_f.get("behaviour_infra_faults"))

# AC-RT-07: bootstrap-oracle is NOT changed -- a timeout is still a failed case with its own error, the verdict
# is still ORACLE RED and the exit code is still 1 (and it equals the 2.20.1 engine's when the tag is reachable)
oracle_path = os.path.join(ENTRY, "oracle", "ORACLE.json")
impl_path = os.path.join(ENTRY, "c-opus", "source", "impl.py")
case0 = json.load(open(oracle_path, encoding="utf-8"))["cases"][0]


def bootstrap(eng):
    out, rc = io.StringIO(), None
    a = argparse.Namespace(impl=impl_path, oracle=oracle_path, json=True, ledger=None, repo=None)
    try:
        with contextlib.redirect_stdout(out):
            eng.cmd_bootstrap_oracle(a)
    except SystemExit as exc:
        rc = exc.code
    try:
        rep = json.loads(out.getvalue())
    except ValueError:
        rep = {}
    return rc, rep


with faults(lambda n, i: "timeout"):
    one = mod._run_oracle_case(impl_path, case0)
    rc_b, rep_b = bootstrap(mod)
prev = git_show(PREV_TAG + ":uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py")
same_prev, old = None, None
if prev is not None:
    pdir = tempfile.mkdtemp(prefix="uscha-rt2-prev-")
    TMPS.append(pdir)
    with open(os.path.join(pdir, "prev_impl.py"), "w", encoding="utf-8", newline="") as fh:
        fh.write(prev)
    old = load(os.path.join(pdir, "prev_impl.py"), "uscha_engine_rt2_prev")
    with faults(lambda n, i: "timeout"):
        rc_o, rep_o = bootstrap(old)
        # a case that times out on both runs reads in the round trip as the 2.20.1 engine reads it
        same_rt = comp_json(old, ENTRY) == comp_json(mod, ENTRY)
    same_prev = bool((rc_o, rep_o) == (rc_b, rep_b) and same_rt)
ok7 = (one == {"name": case0.get("name"), "expected": case0.get("expected_exit"), "got": None,
               "ok": False, "error": "timeout"}
       and rc_b == 1 and rep_b.get("oracle_green") is False and rep_b.get("failed") == rep_b.get("total")
       and all(r.get("error") == "timeout" for r in rep_b.get("results", [])) and same_prev is not False)
res["AC-RT-07"] = None if (ok7 and same_prev is None) else bool(ok7)
why["AC-RT-07"] = "one=%s rc=%s green=%s equals %s: %s" % (one, rc_b, rep_b.get("oracle_green"), PREV_TAG, same_prev)

# AC-RT-08: the AC-RT-03 decision. Healthy = True; moved means with ZERO faults = False (a real red survives);
# any fault in this interpreter's aggregate or in the py3.8 rerun = None (UNMEASURED), moved means or not
try:
    from _harness import rt03_decide
    WANT = {"a%d" % i: 0.815 for i in range(12)}

    def doc(means, faults_n=0):
        recs = [{"archetype": k, "recoverability_mean": means.get(k, v),
                 "compilations": [{"behaviour": 3}]} for k, v in WANT.items()]
        agg = {"entries": 12, "measured": 12, "mean_recoverability": 0.815, "with_edges": 1,
               "behaviour_measured": 12}
        if faults_n:
            agg["behaviour_infra_faults"] = faults_n
        return recs, agg

    recs0, agg0 = doc({})
    d38_ok = {"aggregate": dict(agg0), "raw": json.loads(json.dumps(recs0))}
    recs_m, agg_m = doc({"a3": 0.498})
    d38_m = {"aggregate": dict(agg_m), "raw": json.loads(json.dumps(recs_m))}
    recs_f, agg_f2 = doc({"a3": 0.498}, faults_n=2)
    d38_f = {"aggregate": dict(agg0, behaviour_infra_faults=1), "raw": json.loads(json.dumps(recs0))}
    v_ok = rt03_decide(recs0, agg0, d38_ok, True, WANT)[0]
    v_nopy = rt03_decide(recs0, agg0, {}, False, WANT)[0]
    v_moved = rt03_decide(recs_m, agg_m, d38_m, True, WANT)
    v_py_moved = rt03_decide(recs0, agg0, d38_m, True, WANT)[0]
    v_fault = rt03_decide(recs_f, agg_f2, d38_m, True, WANT)
    v_fault_py = rt03_decide(recs0, agg0, d38_f, True, WANT)
    v_fault_nopy = rt03_decide(recs0, agg_f2, {}, False, WANT)[0]
    res["AC-RT-08"] = bool(v_ok is True and v_nopy is True and v_moved[0] is False and v_py_moved is False
                           and v_fault[0] is None and v_fault_py[0] is None and v_fault_nopy is None
                           and "a3 got 0.498 want 0.815" in " ".join(v_moved[1])
                           and "oracle case" in " ".join(v_fault[1]))
    why["AC-RT-08"] = "healthy=%s no-py38=%s moved=%s py38-moved=%s faults=%s py38-faults=%s faults-no-py38=%s" % (
        v_ok, v_nopy, v_moved[0], v_py_moved, v_fault[0], v_fault_py[0], v_fault_nopy)
except Exception as exc:
    res["AC-RT-08"] = False
    why["AC-RT-08"] = "decision not importable or raised: %r" % (exc,)

# AC-RT-09: on the committed bench a healthy run's bench-roundtrip --json is BYTE-IDENTICAL to the 2.20.1
# engine's: the field is emitted only when non-zero. UNMEASURED without the tag.
if old is not None:
    _, new_out = roundtrip(mod, BENCH)
    _, old_out = roundtrip(old, BENCH)
    ident = bool(new_out) and new_out == old_out
    res["AC-RT-09"] = ident
    why["AC-RT-09"] = "healthy bench JSON identical to %s: %s (%d bytes)" % (PREV_TAG, ident, len(new_out))
else:
    res["AC-RT-09"] = None
    why["AC-RT-09"] = PREV_TAG + " engine not reachable (no git, or a shallow clone)"

for t in TMPS:
    shutil.rmtree(t, ignore_errors=True)
sidecar(kit, ".rt-infra-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T193_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
