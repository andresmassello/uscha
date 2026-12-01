import io, json, os, subprocess, sys
kit, root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import bench_cached, sidecar, run_engine
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
BENCH = os.path.join(kit, "tests", "fixtures", "diamond-bench")
CL = os.path.join(kit, "tests", "fixtures", "controlled-language")
SCHED = os.path.join(BENCH, "scheduler")
res = {}
def readb(p):
    with io.open(p, "rb") as fh:
        return fh.read()
run = lambda *a: run_engine(ENG, None, *a)
def oracle(impl):
    r = run("bootstrap-oracle", "--impl", impl, "--oracle",
            os.path.join(SCHED, "oracle", "ORACLE.json"), "--json")
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}

# AC-SH-01: the scheduler oracle discriminates -- the degenerate stub is red, EVERY wrong/
# implementation is red (each breaks exactly one rule), and the bench's own discrimination
# gate over the entry agrees. No reference impl is committed here (the "reference passes 100%"
# half of the discrimination gate is evidenced by c-opus 30/30 under AC-SH-02).
stub_ok = oracle(os.path.join(SCHED, "stub", "stub.py")).get("oracle_green") is False
wd = os.path.join(SCHED, "wrong")
wrongs = sorted(f for f in os.listdir(wd) if f.endswith(".py"))
wrong_ok = bool(wrongs) and all(oracle(os.path.join(wd, f)).get("oracle_green") is False
                                for f in wrongs)
d0 = bench_cached("bench")
sched_raw = [r for r in d0.get("raw", []) if r["archetype"] == "scheduler"]
disc_ok = (bool(sched_raw)
           and (sched_raw[0].get("discrimination") or {}).get("stub_green") is False)
res["AC-SH-01"] = stub_ok and wrong_ok and disc_ok and len(wrongs) == 9

# AC-SH-02: the four blind compilations validate against the pinned IR; unresolved_intent is
# non-empty, bounded, and model-distinct (verbatim, not synthesized); the bench verdict for
# scheduler is PARTIAL with the pinned per-compiler oracle counts; entries == 12 (rate-limiter
# and ledger-lite have since joined the ninth archetype).
cv_ok = True
ui_fps = []
for m in ("codex", "opus", "sonnet", "haiku"):
    rv = run("compile-validate", "--ir", os.path.join(SCHED, "IR.json"), "--compilation",
             os.path.join(SCHED, "c-" + m, "COMPILATION.json"))
    if rv.returncode != 0:
        cv_ok = False
    c = json.load(io.open(os.path.join(SCHED, "c-" + m, "COMPILATION.json"),
                          encoding="utf-8-sig"))
    ui = c.get("unresolved_intent") or []
    if not (2 <= len(ui) <= 5):
        cv_ok = False
    ui_fps.append(json.dumps(ui, sort_keys=True))
distinct_ok = len(set(ui_fps)) == 4
sched_entry = sched_raw[0] if sched_raw else {}
per_comp = dict((c["model"], c["oracle"]["passed"]) for c in sched_entry.get("compilations", []))
# codex 30/30 (ADR-042), matching opus. The entry stays PARTIAL: haiku and sonnet still miss
# the four deadline cases, and PARTIAL is the min-rate verdict, not the max.
counts_ok = (per_comp == {"codex": 30, "opus": 30, "sonnet": 26, "haiku": 25}
            and all(c["oracle"]["total"] == 30 for c in sched_entry.get("compilations", [])))
res["AC-SH-02"] = (cv_ok and distinct_ok and sched_entry.get("verdict") == "PARTIAL"
                   and counts_ok and d0.get("entries") == 12)

# AC-SH-03: lang-compare over scheduler-free vs scheduler-controlled (shared byte-identical
# oracle, also byte-identical to the bench entry's own oracle -- one dispatch feeds both
# instruments) yields the pinned IMPROVED verdict; the aggregate doc states 5 archetypes with
# the full row set.
FREE = os.path.join(CL, "scheduler-free")
CTRL = os.path.join(CL, "scheduler-controlled")
rc_sh = run("lang-compare", "--free", FREE, "--controlled", CTRL, "--json")
try:
    rep_sh = json.loads(rc_sh.stdout)
except ValueError:
    rep_sh = {}
oracle_shared = (readb(os.path.join(FREE, "oracle", "ORACLE.json"))
                 == readb(os.path.join(CTRL, "oracle", "ORACLE.json"))
                 == readb(os.path.join(SCHED, "oracle", "ORACLE.json")))
v03 = os.path.join(root, "CONTROLLED-LANGUAGE-V03.md")
try:
    v03_body = io.open(v03, encoding="utf-8").read()
except OSError:
    v03_body = ""
res["AC-SH-03"] = (rc_sh.returncode == 0 and rep_sh.get("verdict") == "IMPROVED"
                   and rep_sh.get("improved") is True and rep_sh.get("regressed") is False
                   and rep_sh.get("delta", {}).get("oracle_green") == 1
                   and rep_sh.get("delta", {}).get("mean_passrate", 0) > 0.02
                   and rep_sh.get("delta", {}).get("variance_score", 0) > 0.05
                   and oracle_shared
                   and "5 deconfounded archetypes" in v03_body
                   and "| scheduler |" in v03_body and "**IMPROVED**" in v03_body
                   and "| transformer |" in v03_body and "**WORSE**" in v03_body
                   and "**REDUCED**" in v03_body)

# AC-LI-01 / AC-LI-02: the IMPROVED/MIXED symmetric rule (ADR-026), exercised via every
# committed pair that reaches a distinct branch -- no synthetic arms needed, the five
# same-generation pairs already on disk cover REDUCED, NO EFFECT (x2), WORSE and IMPROVED.
# Every JSON report now carries the "improved"/"regressed" booleans.
# The guard pair reads MIXED on Python 3.8 (controlled/c-haiku crashes at def-time on a 3.9+
# annotation -> 0/23 -> behaviour regressed), REDUCED on 3.9+ -- the same interpreter-pinned
# expectation AC-CL2-03 (T129) already carries; the artifact is never edited (1.78.0 rule).
GUARD_WANT = "REDUCED" if sys.version_info >= (3, 9) else "MIXED"
PAIRS5 = [("guard-free-r2", "controlled", GUARD_WANT),
          ("parser-free", "parser-controlled", "NO EFFECT"),
          ("state-machine-free-r2", "state-machine-controlled", "NO EFFECT"),
          ("transformer-free-r2", "transformer-controlled", "WORSE"),
          ("scheduler-free", "scheduler-controlled", "IMPROVED")]
rule_ok = True
bools_ok = True
verdicts = {}
for free, ctrl, want in PAIRS5:
    r = run("lang-compare", "--free", os.path.join(CL, free), "--controlled",
            os.path.join(CL, ctrl), "--json")
    try:
        rp = json.loads(r.stdout)
    except ValueError:
        rp = {}
    verdicts[free] = rp.get("verdict")
    if rp.get("verdict") != want:
        rule_ok = False
    if not (isinstance(rp.get("improved"), bool) and isinstance(rp.get("regressed"), bool)):
        bools_ok = False
res["AC-LI-01"] = rule_ok and bools_ok
res["AC-LI-02"] = (verdicts.get("guard-free-r2") == GUARD_WANT
                   and verdicts.get("parser-free") == "NO EFFECT"
                   and verdicts.get("state-machine-free-r2") == "NO EFFECT"
                   and verdicts.get("transformer-free-r2") == "WORSE")

# AC-LI-03: the rendered scheduler report states the IMPROVED verdict in prose and names the
# convergence-on-a-shared-error failure mode. Regenerated fresh via --out and compared against
# the committed CONTROLLED-LANGUAGE-SCHED.md.
import tempfile
outp = os.path.join(tempfile.mkdtemp(), "SCHED.md")
run("lang-compare", "--free", FREE, "--controlled", CTRL, "--out", outp)
fresh = io.open(outp, encoding="utf-8").read() if os.path.isfile(outp) else ""
committed = os.path.join(root, "CONTROLLED-LANGUAGE-SCHED.md")
try:
    committed_body = io.open(committed, encoding="utf-8").read()
except OSError:
    committed_body = ""
res["AC-LI-03"] = ("## Verdict: IMPROVED" in fresh and "convergence on a shared reading" in fresh
                   and "## Verdict: IMPROVED" in committed_body
                   and "convergence on a shared reading" in committed_body)

sidecar(kit, ".sched-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
