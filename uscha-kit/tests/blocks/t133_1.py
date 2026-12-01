import importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit, root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import bench_cached, sidecar, run_engine
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
BENCH = os.path.join(kit, "tests", "fixtures", "diamond-bench")
res = {}
spec = importlib.util.spec_from_file_location("qa_ledger_t133", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)

run = lambda *a: run_engine(ENG, None, *a)

def bench_r2_json(dirpath):
    r = run("bench-r2", "--dir", dirpath, "--json")
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}

# AC-R2-01: bench --json is byte-identical with r2/ present vs r2/ hidden -- bench ignores the
# second-run dirs entirely. The real bench now reports 12 entries, PARTIAL exactly
# {guard, rest-handler, scheduler, transformer} -- `transformer` joined at 1.99.0, and it is
# the cross-vendor arm's one loss (ADR-042): the fourth compiler read "an object with exactly
# the fields first/last/age" as forbidding an extra field, so its 13/14 drags the entry's
# min-rate verdict down. Re-pinned FROM the measured run, not adjusted to keep the list short.
# byte-identity is proven over a ONE-entry copy (protocol-adapter: 4 run-1 + 4 r2
# compilations) -- a full 10-entry double bench pass is minutes of subprocess launches on
# Windows and proves nothing more; the real bench is run once below for the pins.
tcopy = os.path.join(tempfile.mkdtemp(), "bench")
os.makedirs(tcopy)
shutil.copytree(os.path.join(BENCH, "protocol-adapter"), os.path.join(tcopy, "protocol-adapter"))
with_r2 = run("bench", "--dir", tcopy, "--json")
shutil.rmtree(os.path.join(tcopy, "protocol-adapter", "r2"))
without_r2 = run("bench", "--dir", tcopy, "--json")
d0 = bench_cached("bench")
partial = sorted(r["archetype"] for r in d0.get("raw", []) if r["verdict"] == "PARTIAL")
res["AC-R2-01"] = (with_r2.stdout == without_r2.stdout and with_r2.returncode == 0
                   and d0.get("entries") == 12
                   and partial == ["guard", "rest-handler", "scheduler", "transformer"])

# AC-R2-02: bench-r2 --json shape and per-entry class-from-ratio recomputation; an entry with
# its r2/ removed reports has_r2 False, class None, a non-empty reason (absent, never 0).
# rate-limiter and ledger-lite carry no r2/ at all (ADR-028, ADR-029) -- their has_r2 False is
# the legitimately-absent case, not a shape defect, so the loop skips them without failing
# shape_ok; the absence contract itself is asserted below by absent_ok/gap_ok.
r2d0 = bench_cached("r2")
raw = r2d0.get("raw", [])
def expect_class(ratio):
    if ratio is None:
        return None
    if ratio < 0.5:
        return "SIGNAL"
    if ratio < 1.0:
        return "NOISY"
    return "NOISE"
shape_ok = True
for r in raw:
    if not r.get("has_r2"):
        continue
    if r.get("class") not in ("SIGNAL", "NOISY", "NOISE"):
        shape_ok = False
    if not isinstance(r.get("intra_mean"), float):
        shape_ok = False
    if not isinstance(r.get("inter"), float):
        shape_ok = False
    if not isinstance(r.get("intra_over_inter"), float):
        shape_ok = False
    if r.get("class") != expect_class(r.get("intra_over_inter")):
        shape_ok = False
    models = r.get("models") or []
    if len(models) != 4:                        # + c-codex since ADR-042
        shape_ok = False
    for m in models:
        if not isinstance(m.get("intra_distance"), float):
            shape_ok = False
        if not isinstance(m.get("behaviour_stable"), bool):
            shape_ok = False

# absence is proven over the SAME one-entry copy (its r2/ is already removed above): the
# instrument must report has_r2 False / class None / a reason -- absent, never 0.
absent_dir = tcopy
absd = bench_r2_json(absent_dir)
absrec = next((r for r in absd.get("raw", []) if r["archetype"] == "protocol-adapter"), {})
absent_ok = (absrec.get("has_r2") is False and absrec.get("class") is None
            and bool(absrec.get("reason")))
# the 1.84.0 review found the silent-gap case: r2/ PRESENT but no model pair measurable
# (unparseable r2 sources) left class None AND reason None -- a silent absence. Rebuild the
# r2/ dir on the copy with broken sources and demand a named reason.
os.makedirs(os.path.join(tcopy, "protocol-adapter", "r2"))
for m in ("c-codex", "c-opus", "c-sonnet", "c-haiku"):
    shutil.copytree(os.path.join(BENCH, "protocol-adapter", "r2", m),
                    os.path.join(tcopy, "protocol-adapter", "r2", m))
    bad_src = os.path.join(tcopy, "protocol-adapter", "r2", m, "source", "impl.py")
    io.open(bad_src, "w", encoding="utf-8").write("def (" + chr(10))
gapd = bench_r2_json(tcopy)
gaprec = next((r for r in gapd.get("raw", []) if r["archetype"] == "protocol-adapter"), {})
gap_ok = (gaprec.get("has_r2") is True and gaprec.get("class") is None
          and bool(gaprec.get("reason")))

pa_dir = os.path.join(BENCH, "protocol-adapter")
run1_metrics = []
for m in ("c-codex", "c-opus", "c-sonnet", "c-haiku"):
    cj = os.path.join(pa_dir, m, "COMPILATION.json")
    with io.open(cj, encoding="utf-8-sig") as fh:
        c = json.load(fh)
    unit = (c.get("source") or [{}])[0].get("unit")
    impl = os.path.join(pa_dir, m, unit.replace("/", os.sep))
    run1_metrics.append(q._impl_metrics(impl))
dists = []
for i in range(len(run1_metrics)):
    for j in range(i + 1, len(run1_metrics)):
        dists.append(q._struct_distance(run1_metrics[i], run1_metrics[j]))
inter_recomputed = round(sum(dists) / len(dists), 4)
pa_rec = next((r for r in raw if r["archetype"] == "protocol-adapter"), {})
commensurable_ok = round(pa_rec.get("inter", -1), 4) == round(inter_recomputed, 4)

res["AC-R2-02"] = shape_ok and absent_ok and gap_ok and commensurable_ok

# AC-R2-03: all 40 r2 COMPILATION.json compile-validate against their entry's IR; each
# unresolved_intent has 2..6 entries, the four per entry are pairwise distinct; the aggregate
# and every per-entry class are pinned exactly as measured for 1.99.0 (ADR-042).
cv_ok = True
ui_bounds_ok = True
entries = sorted(d for d in os.listdir(BENCH) if os.path.isdir(os.path.join(BENCH, d, "r2")))
for e in entries:
    r2 = os.path.join(BENCH, e, "r2")
    ir = os.path.join(BENCH, e, "IR.json")
    fps = []
    for m in ("c-codex", "c-opus", "c-sonnet", "c-haiku"):
        cj = os.path.join(r2, m, "COMPILATION.json")
        rv = run("compile-validate", "--ir", ir, "--compilation", cj)
        if rv.returncode != 0:
            cv_ok = False
        with io.open(cj, encoding="utf-8-sig") as fh:
            c = json.load(fh)
        ui = c.get("unresolved_intent") or []
        if not (2 <= len(ui) <= 6):
            ui_bounds_ok = False
        fps.append(json.dumps(ui, sort_keys=True))
    if len(set(fps)) != 4:
        ui_bounds_ok = False
# still 10: the cross-vendor arm's second round covered exactly the entries that already
# carried an r2/. ledger-lite and rate-limiter joined the bench after ADR-027's second round
# and have no r2 for ANY compiler; a codex-only second run there would make their intra/inter
# one model's rerun measured against four models' spread -- a different quantity from the ten,
# reported under the same column. Named absent (AC-JS-01 pins the absence), never measured.
res["AC-R2-03-compile"] = cv_ok and ui_bounds_ok and len(entries) == 10

# Re-measured for ADR-042. parser 1.13 -> 0.73 and state-machine 1.12 -> 0.81 both crossed out
# of NOISE: the fourth compiler widened `inter` more than it raised `intra`. Both landed within
# ~0.3 of the 1.0 threshold (0.27 and 0.19), which the ADR-027 note says to read as
# borderline -- so the
# CLASSES are pinned and the ratios are not.
WANT_CLASS = {"crud-store": "NOISY", "guard": "NOISY", "parser": "NOISY",
             "protocol-adapter": "SIGNAL", "rest-handler": "NOISY", "scheduler": "NOISE",
             "state-machine": "NOISY", "transformer": "NOISY", "ui-render": "NOISY",
             "worker": "NOISE"}
classes_ok = all(next((r for r in raw if r["archetype"] == a), {}).get("class") == c
                 for a, c in WANT_CLASS.items())
agg = r2d0.get("aggregate", {})
agg_ok = (agg.get("verdict") == "NOISY" and agg.get("signal") == 1 and agg.get("noisy") == 7
         and agg.get("noise") == 2 and agg.get("stable") == 36 and agg.get("reruns") == 40
         and len(WANT_CLASS) == 10)
res["AC-R2-03"] = res["AC-R2-03-compile"] and classes_ok and agg_ok
del res["AC-R2-03-compile"]

sidecar(kit, ".r2-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
