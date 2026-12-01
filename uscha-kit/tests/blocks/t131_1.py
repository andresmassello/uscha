import io, json, os, subprocess, sys
kit, root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
CL = os.path.join(kit, "tests", "fixtures", "controlled-language")
res = {}
PAIRS = [("state-machine-free-r2", "state-machine-controlled"),
         ("transformer-free-r2", "transformer-controlled")]
def readb(p):
    with io.open(p, "rb") as fh:
        return fh.read()
run = lambda *a: run_engine(ENG, None, *a)
# AC-CL3-01: oracle byte-identical across each pair; every compilation validates against its
# arm's IR and carries a NON-EMPTY unresolved_intent, distinct across the three models
ok1 = True
for free, ctrl in PAIRS:
    if readb(os.path.join(CL, free, "oracle", "ORACLE.json")) != readb(
            os.path.join(CL, ctrl, "oracle", "ORACLE.json")):
        ok1 = False
    for arm in (free, ctrl):
        fps = []
        for m in ("c-opus", "c-sonnet", "c-haiku"):
            cj = os.path.join(CL, arm, m, "COMPILATION.json")
            rv = run("compile-validate", "--ir", os.path.join(CL, arm, "IR.json"),
                     "--compilation", cj)
            if rv.returncode != 0:
                ok1 = False
            c = json.load(io.open(cj, encoding="utf-8-sig"))
            ui = c.get("unresolved_intent") or []
            if not (2 <= len(ui) <= 5):
                ok1 = False
            fps.append(json.dumps(ui, sort_keys=True))
        if len(set(fps)) != 3:
            ok1 = False                    # identical UI across models = synthesized, not returned
res["AC-CL3-01"] = ok1
# AC-CL3-02: computed verdicts pinned -- state-machine NO EFFECT (deltas inside the margins),
# transformer WORSE (an oracle-green lost); the divergence is the extra-field-tolerated case
# on the controlled opus compilation. Interpreter-stable (verified 3.8 + 3.13 before pinning).
def compare(free, ctrl):
    r = run("lang-compare", "--free", os.path.join(CL, free),
            "--controlled", os.path.join(CL, ctrl), "--json")
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}
sm = compare(*PAIRS[0])
tf = compare(*PAIRS[1])
sm_ok = (sm.get("verdict") == "NO EFFECT"
         and abs(sm.get("delta", {}).get("variance_score", 9)) <= sm.get("margin", 0)
         and sm.get("delta", {}).get("mean_passrate") == 0.0
         and sm.get("delta", {}).get("oracle_green") == 0)
tf_ok = (tf.get("verdict") == "WORSE"
         and tf.get("delta", {}).get("oracle_green") == -1
         and tf.get("delta", {}).get("mean_passrate", 0) < 0)
ro = run("bootstrap-oracle", "--impl",
         os.path.join(CL, "transformer-controlled", "c-opus", "source", "impl.py"),
         "--oracle", os.path.join(CL, "transformer-controlled", "oracle", "ORACLE.json"),
         "--json")
try:
    od = json.loads(ro.stdout)
except ValueError:
    od = {}
red = [r.get("name") for r in od.get("results") or [] if not r.get("ok")]
case_ok = (od.get("passed") == 13 and od.get("total") == 14
           and red == ["extra-field-tolerated"])
res["AC-CL3-02"] = sm_ok and tf_ok and case_ok
# AC-CL3-03: the v0.3 summary states the aggregate (now 5 deconfounded archetypes after
# ADR-025) with per-archetype rows; the negative row is present with the same prominence as
# the positive. The "1 of 4" phrasing was superseded when the scheduler's IMPROVED row landed
# (ADR-025/1.83.0) and the aggregate doc was rewritten -- this pin follows the live document.
v3 = os.path.join(root, "CONTROLLED-LANGUAGE-V03.md")
try:
    body = io.open(v3, encoding="utf-8").read()
except OSError:
    body = ""
res["AC-CL3-03"] = ("5 deconfounded archetypes" in body
                    and "| guard |" in body and "**REDUCED**" in body
                    and "| parser |" in body and "| state-machine |" in body
                    and "| transformer |" in body and "**WORSE**" in body
                    and body.count("**NO EFFECT**") >= 2)
sidecar(kit, ".lang3-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
