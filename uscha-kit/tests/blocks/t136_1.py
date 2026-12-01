import glob, io, json, os, shutil, subprocess, sys, tempfile
kit, root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import bench_cached, sidecar, rt_infra_faults, rt03_decide
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
BENCH = os.path.join(kit, "tests", "fixtures", "diamond-bench")
CL = os.path.join(kit, "tests", "fixtures", "controlled-language")
res = {}

def run(*a, py=sys.executable):
    return subprocess.run([py, ENG] + list(a), capture_output=True,
                          text=True, encoding="utf-8", errors="replace")

def rt_json(dirpath, out=None, py=sys.executable):
    args = ["bench-roundtrip", "--dir", dirpath, "--json"]
    if out:
        args += ["--out", out]
    r = run(*args, py=py)
    try:
        return json.loads(r.stdout)
    except ValueError:
        # the process is kept ON the empty result so a red can say WHY it is empty
        # (exit code + the tail of stderr) instead of only that it is (1.90.0)
        return {"_failed": {"rc": r.returncode, "err": (r.stderr or "")[-400:]}}

def snapshot(d):
    out = set()
    for dp, dn, fn in os.walk(d):
        for f in fn:
            out.add(os.path.relpath(os.path.join(dp, f), d))
    return out

def bad_ir_files(fileset):
    bad = []
    for p in fileset:
        base = os.path.basename(p)
        if base.startswith("IR") and base.endswith(".json") and base != "IR.json":
            bad.append(p)
        if "IR" + chr(39) in base:
            bad.append(p)
    return bad

before = snapshot(BENCH)
d0 = rt_json(BENCH)
after = snapshot(BENCH)
no_new_ir = (after == before) and not bad_ir_files(after)

tmp_out = os.path.join(tempfile.mkdtemp(), "RT.md")
rt_json(BENCH, out=tmp_out)
tmp_md = io.open(tmp_out, encoding="utf-8").read()
committed_md = io.open(os.path.join(root, "DIAMOND-ROUNDTRIP.md"), encoding="utf-8").read()
phrases = ["does not regenerate an IR", "counts ONLY static + behaviour", "never counted as recovered"]
phrase_ok = all(p in tmp_md for p in phrases) and all(p in committed_md for p in phrases)

recs = d0.get("raw", [])
agg = d0.get("aggregate", {})
all_measured_12 = (len(recs) == 12 and agg.get("measured") == 12
                   and all(r.get("recoverability_mean") is not None for r in recs))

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

WANT_VERDICT = {"crud-store": "PASS", "guard": "PARTIAL", "parser": "PASS",
                "protocol-adapter": "PASS", "rest-handler": "PARTIAL",
                "scheduler": "PARTIAL", "state-machine": "PASS", "transformer": "PARTIAL",
                "ui-render": "PASS", "worker": "PASS", "rate-limiter": "PASS",
                "ledger-lite": "PASS"}
b0 = bench_cached("bench")
byarch = {r["archetype"]: r for r in b0.get("raw", [])}
bench_ok = (len(b0.get("raw", [])) == 12
           and all(byarch.get(a, {}).get("verdict") == v for a, v in WANT_VERDICT.items()))

res["AC-RT-01"] = bool(phrase_ok and no_new_ir and all_measured_12 and lang_ok and bench_ok)
# A criterion that fails by name only is a criterion nobody can act on: this block folds five
# independent measurements into AC-RT-01 and three into AC-RT-03, so the red carries WHICH of
# them went red (1.90.0 -- the coverage run reported the two ids and nothing else, and the
# whole diagnosis had to be reconstructed by hand).
why = {"AC-RT-01": [n for n, v in (("phrases", phrase_ok), ("no-new-IR", no_new_ir),
                                   ("12-measured", all_measured_12), ("lang", lang_ok),
                                   ("bench-verdicts", bench_ok)) if not v]}
# ...and each failing sub-check carries the measurement that made it fail. A pinned number
# that moved is only actionable next to the number it moved to.
if not lang_ok:
    why["AC-RT-01"].append("lang=%s free-var=%s ctrl-var=%s free-pr=%s ctrl-pr=%s"
                           % (rep_sh.get("verdict"),
                              (rep_sh.get("free") or {}).get("variance_score"),
                              (rep_sh.get("controlled") or {}).get("variance_score"),
                              (rep_sh.get("free") or {}).get("mean_passrate"),
                              (rep_sh.get("controlled") or {}).get("mean_passrate")))
    if rc_sh.returncode != 0:
        why["AC-RT-01"].append("lang-compare exit %d %s"
                               % (rc_sh.returncode, (rc_sh.stderr or "")[-200:]))
if not bench_ok:
    moved = ["%s got %s want %s" % (a, byarch.get(a, {}).get("verdict"), v)
             for a, v in sorted(WANT_VERDICT.items())
             if byarch.get(a, {}).get("verdict") != v]
    why["AC-RT-01"].append("verdicts moved: " + ("; ".join(moved) or "none, %d entries"
                                                 % len(b0.get("raw") or [])))
if not no_new_ir:
    why["AC-RT-01"].append("files appeared: %s" % sorted(after - before)[:6])
if d0.get("_failed"):
    why["AC-RT-01"].append("bench-roundtrip --json failed: %s" % json.dumps(d0["_failed"]))

# AC-RT-02: every compilation's per-node accounting is internally consistent, and the manifest
# footing is never counted as recovered -- the tautology this instrument was built to name.
per_ok = True
ll_edges_ok = True
for r in recs:
    for c in r.get("compilations", []):
        rec = c.get("recoverability")
        if rec is None or not (0 <= rec <= 1):
            per_ok = False
        anchored = c.get("anchored")
        static_a = c.get("static_anchored")
        beh = c.get("behaviour")
        beh_int = beh if isinstance(beh, int) else None
        if not (anchored <= static_a + (beh_int or 0) and anchored >= max(static_a, beh_int or 0)):
            per_ok = False
        if not (c.get("claimed") >= anchored):
            per_ok = False
        # behaviour is now a COUNT, not the word UNMEASURED (ADR-030 amended, 1.90.0): the
        # diamond-bench oracles carry curated per-case `ac` tags, so every compilation
        # attributes some nodes by behaviour. It can never exceed the node count, and the
        # anchored total above already bounds it against static.
        if not (isinstance(beh, int) and 0 <= beh <= c.get("ir_nodes")):
            per_ok = False
        if not (c.get("edges_recovered") <= c.get("edges")):
            per_ok = False
        unanchored = c.get("unanchored")
        if not isinstance(unanchored, list) or len(unanchored) != c.get("ir_nodes") - anchored:
            per_ok = False
        for n in c.get("nodes", []):
            if not all(k in n for k in ("id", "static", "manifest", "behaviour", "anchored", "claimed")):
                per_ok = False
    if r["archetype"] == "ledger-lite":
        if not all(c.get("edges") == 3 for c in r.get("compilations", [])):
            ll_edges_ok = False
        # 3 edges, and `edges_recovered_mean` is the mean COUNT of edges recovered per
        # compilation -- not a ratio. Only `c-opus` anchors both endpoints of all three; the
        # other arms anchor none, so the number is 3/N. It read 1.0 while N was 3 (ADR-030
        # amended, 1.90.0), which looked like "all edges, always" and was never that; ADR-042's
        # fourth compiler recovers 0 and makes N 4, so the same 3 now reads 0.75. This is the
        # bench's only entry with IR edges, so it is the only place the edge arithmetic is
        # exercised at all.
        if r.get("edges_recovered_mean") != 0.75:
            ll_edges_ok = False
# an oracle case the machine could not RUN (2.20.2) reads behaviour UNMEASURED, which this check
# would call a failed integer test: infrastructure is UNMEASURED here too, never a false red
res["AC-RT-02"] = None if rt_infra_faults(d0) else bool(per_ok and ll_edges_ok)

# AC-RT-03: the aggregate pinned to today's measured state. Behaviour is MEASURED in every
# entry since 1.90.0 (ADR-030 amended: the 12 diamond-bench oracles carry curated per-case
# `ac` tags), which is what moved the mean from 0.062 -- static footing alone -- to ~0.83;
# ADR-042's fourth compiler then moved it to ~0.81.
# The per-entry means ARE interpreter-stable and pinned exactly: the id-regex + file-read +
# oracle-run path carries no AST. The AGGREGATE is pinned as a RANGE and never as a float,
# because it CAN land on a rounding boundary: before ADR-042 the twelve means summed to 9.930,
# /12 = 0.8275 exactly, and `round(0.8275, 3)` gave 0.828 under python 3.13 and 0.827 under 3.8
# -- same inputs, different last binary digit. The 1.99.0 means sum to 9.778, /12 = 0.81483,
# which is not on a boundary; the range stays anyway, because whether a given release's sum
# happens to be safe is not a property worth re-deciding every release.
# re-measured for ADR-042 over FOUR compilations per entry. Six moved (guard, ledger-lite,
# rate-limiter, rest-handler, transformer, ui-render), all downward: an entry's recoverability
# is the mean over its compilations, and the cross-vendor arm recovers a slightly different
# subset of each IR than the three Claude arms converge on. Six unchanged.
WANT_MEAN = {
    "crud-store": 0.857, "guard": 0.844, "ledger-lite": 0.667, "parser": 0.714,
    "protocol-adapter": 0.714, "rate-limiter": 0.75, "rest-handler": 0.893,
    "scheduler": 0.875, "state-machine": 0.857, "transformer": 0.857, "ui-render": 0.893,
    "worker": 0.857,
}
# The DECISION lives in tests/_harness.rt03_decide (2.20.2) so T193 can drive its outcomes. It
# pins the per-entry means exactly, the aggregate as the 0.81..0.82 range, behaviour a COUNT in
# every compilation (measured, not named absent), and the py3.8 rerun to the same means and
# within one integer thousandth. An infrastructure fault in either aggregate (an oracle child
# that could not start, timed out or died with STATUS_DLL_INIT_FAILED, after one retry) makes the
# verdict None = UNMEASURED -- the machine refused a process, the code did not move a number --
# and a genuine change of means with zero faults is still RED.
uv38_candidates = glob.glob(os.path.expanduser(
    "~/AppData/Roaming/uv/python/cpython-3.8*/python.exe"))
d38 = {}
if uv38_candidates:
    d38 = rt_json(BENCH, py=uv38_candidates[0])
res["AC-RT-03"], why["AC-RT-03"] = rt03_decide(recs, agg, d38, bool(uv38_candidates), WANT_MEAN)
if res["AC-RT-03"] is False and "py38-agrees" in why["AC-RT-03"]:
    why["AC-RT-03"].append("py38 interpreter %s" % (uv38_candidates[0] if uv38_candidates
                                                    else "none"))

# AC-RT-04 (1.90.0, ADR-030 amended): the curated `ac` tag is what is READ, and a tag is a
# question, not an answer. Four discriminations over a TEMP COPY of one entry -- the committed
# fixture is never written -- because "behaviour is measured now" is only a fact if removing
# the tags takes it away and a failing case refuses to anchor.
rt4 = []
w4 = tempfile.mkdtemp(prefix="uscha-rt-tags-")
src_entry = os.path.join(BENCH, "crud-store")
shutil.copytree(src_entry, os.path.join(w4, "crud-store"))
o4 = os.path.join(w4, "crud-store", "oracle", "ORACLE.json")
base_cases = json.loads(io.open(o4, encoding="utf-8").read())["cases"]


def write_oracle(cases):
    io.open(o4, "w", encoding="utf-8", newline="\n").write(
        json.dumps({"cases": cases}, ensure_ascii=False))


docs4 = []


def rj4():
    d = rt_json(w4)
    docs4.append(d)
    return d


def entry_of(d):
    for r in d.get("raw") or []:
        if r.get("archetype") == "crud-store":
            return r
    return {}


def node_beh(rec, nid):
    """Is `nid` behaviour-anchored in EVERY compilation of this entry?"""
    out = []
    for c in rec.get("compilations") or []:
        for n in c.get("nodes") or []:
            if n.get("id") == nid:
                out.append(n.get("behaviour"))
    return out


d4_tagged = rj4()
r4_tagged = entry_of(d4_tagged)
if not (r4_tagged.get("recoverability_mean") == 0.857
        and all(isinstance(c.get("behaviour"), int) and c["behaviour"] > 0
                for c in r4_tagged.get("compilations") or [])):
    rt4.append("the untouched copy did not reproduce the committed entry: %s"
               % r4_tagged.get("recoverability_mean"))

# (1) strip every `ac` field -> the dimension goes back to a NAMED ABSENCE, and the mean falls
# to the static-only number this entry had before the curation (0.000)
write_oracle([dict((k, v) for k, v in c.items() if k != "ac") for c in base_cases])
r4_bare = entry_of(rj4())
if not all(c.get("behaviour") == "UNMEASURED" for c in r4_bare.get("compilations") or []):
    rt4.append("stripping the ac tags left behaviour measured: %s"
               % [c.get("behaviour") for c in r4_bare.get("compilations") or []])
if r4_bare.get("recoverability_mean") != 0.000:
    rt4.append("stripped mean %s, expected the static-only 0.000"
               % r4_bare.get("recoverability_mean"))

# (2) a tag on a case that PASSES anchors its node; (3) a tag on a case that FAILS does not.
# Both ids are carried by the SAME oracle in the same run, so the only difference between them
# is the verdict of the case -- not the presence of a tag, not the shape of the file.
passing = dict(base_cases[0])
passing["ac"] = ["AC-CS-01"]
failing = dict(base_cases[1])
failing["ac"] = ["AC-CS-04"]
failing["expected_json"] = [{"ok": "this can never be produced"}]
write_oracle([passing, failing])
r4_mix = entry_of(rj4())
beh_pass = node_beh(r4_mix, "AC-CS-01")
beh_fail = node_beh(r4_mix, "AC-CS-04")
if not (beh_pass and all(b is True for b in beh_pass)):
    rt4.append("a PASSING tagged case did not anchor its node: %s" % beh_pass)
if not (beh_fail and all(b is False for b in beh_fail)):
    rt4.append("a FAILING tagged case anchored its node anyway: %s" % beh_fail)

# (4) the id is compared on ADR-036's normal form, so the zero padding is not part of the
# identity: the IR node is `AC-CS-01` and the tag below is `ac_cs_1`. Written as a criterion
# because it is the one place three spellings of the same id have to agree.
odd = dict(base_cases[0])
odd["ac"] = ["ac_cs_1"]
write_oracle([odd])
beh_odd = node_beh(entry_of(rj4()), "AC-CS-01")
if not (beh_odd and all(b is True for b in beh_odd)):
    rt4.append("an unpadded/underscored tag did not match the padded IR node id: %s" % beh_odd)

# (5) a tag that names NO node of this entry's IR (a typo, an id from another archetype) is
# not a measurement: the dimension must stay UNMEASURED, never read as a measured zero
# (1.90.0 review). Every real ac tag is stripped and one bogus tag planted.
bogus = []
for cc in base_cases:
    cc2 = dict(cc)
    cc2.pop("ac", None)
    bogus.append(cc2)
bogus[0]["ac"] = ["totally-bogus-tag", "AC-ZZ-99"]
write_oracle(bogus)
r_bog = entry_of(rj4())
comps_bog = r_bog.get("compilations") or []
if not comps_bog or not all(c.get("behaviour") == "UNMEASURED" for c in comps_bog):
    rt4.append("a tag naming no IR node still switched behaviour to MEASURED: %s"
               % [c.get("behaviour") for c in comps_bog])

# infrastructure faults (2.20.2) make behaviour UNMEASURED in these copies: UNMEASURED, not red
res["AC-RT-04"] = None if rt_infra_faults(*docs4) else not rt4
why["AC-RT-04"] = rt4
shutil.rmtree(w4, ignore_errors=True)

sidecar(kit, ".rt-cases.json", res)
bad = [k for k, v in res.items() if v is False]
unmeasured = sorted(k for k, v in res.items() if v is None)
print(("OK %d cases" % len(res) + (" (UNMEASURED: %s -- %s)" % (",".join(unmeasured), "; ".join(
          "; ".join(why.get(k) or []) for k in unmeasured)) if unmeasured else "")) if not bad else "BAD " + ",".join(
    "%s(%s)" % (k, ",".join(why.get(k) or ["?"])) for k in sorted(bad)))
