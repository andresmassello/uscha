import io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine, run_in_text
from _witness import witness, rstep_argv
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
res = {}
w = tempfile.mkdtemp(); repo = os.path.join(w, "r")
os.makedirs(os.path.join(repo, "src")); os.makedirs(os.path.join(repo, "reports"))

sh = lambda *a: run_in_text(repo, *a)

eng = lambda *a: run_engine(ENG, w, *a)

sh("git", "init", "-b", "main"); sh("git", "config", "user.email", "t@t")
sh("git", "config", "user.name", "t")
io.open(os.path.join(repo, "src", "app.py"), "w").write(
    "def facturar(cliente, total):\n    return total\n\nclass Cliente:\n    pass\n")
io.open(os.path.join(repo, "orphan.py"), "w").write("def _hidden():\n    return 0\n")
io.open(os.path.join(repo, "requirements.txt"), "w").write("requests==2.31.0\n")
io.open(os.path.join(repo, "ACCEPTANCE.md"), "w").write(
    "- [ ] AC-1 - facturar returns the total\n")
os.makedirs(os.path.join(repo, "goldens"))
io.open(os.path.join(repo, "goldens", "case.approved.json"), "w").write("{}\n")
sh("git", "add", "-A"); sh("git", "commit", "-m", "base")
io.open(os.path.join(repo, "reports", "junit.xml"), "w").write(
    '<testsuite tests="1" failures="0" errors="0" skipped="0"/>')

io.open(os.path.join(w, "c.json"), "w").write(json.dumps({
    "defaults": {"acceptance_file": "ACCEPTANCE.md",
                 "qa_tools_order": ["code-review", "judgment-day", "improve"],
                 "qa_tools_external": ["judgment-day", "improve"]},
    "repos": [{"name": "r", "path": "r", "type": "python"}],
    "integration": {"enabled": False}}))
eng("init", "--config", "c.json", "--out", "L.json")
witness(ENG, w, "L.json", "r")   # 2.10.0: born of a recorded test-run
for tool in ("code-review", "judgment-day", "improve"):
    eng(*rstep_argv(ENG, w, ["log-step", "--ledger", "L.json", "--repo", "r", "--tool", tool,
        "--iteration", "1", "--gated-reported", "0", "--files-changed", "0",
        "--tests-passed", "true"]))
eng("log-gate", "--ledger", "L.json", "--repo", "r", "--iteration", "1",
    "--kind", "golden-diff", "--verdict", "pass")
before = eng("phase", "--ledger", "L.json", "--repo", "r",
             "--require", "pr-ready").returncode

io.open(os.path.join(w, "narr.json"), "w").write(json.dumps([
    {"type": "behavior", "statement": "facturar keeps AC-1: returns the total",
     "files": ["src/app.py:1"]},
    {"type": "decision_trace", "statement": "totals are never rounded", "files": []}]))
r = eng("discover", "--ledger", "L.json", "--repo", "r",
        "--narrated", os.path.join(w, "narr.json"))
DPATH = os.path.join(repo, "discovery", "CANDIDATE-DELTA.json")
delta = json.load(io.open(DPATH, encoding="utf-8"))
obs = delta["observations"]

# --- AC-DD-01: well-formed delta, every OBS fully typed
res["AC-DD-01"] = (r.returncode == 0 and len(obs) >= 4 and
                   all(o.get("id") and o.get("type") and o.get("evidence_class")
                       and o.get("provenance") for o in obs))

# --- AC-DD-02: skill input stays narrated; a self-classifying input is refused (exit 2)
narr = [o for o in obs if o["provenance"].get("tool") == "skill"]
io.open(os.path.join(w, "bad.json"), "w").write(json.dumps(
    [{"type": "behavior", "statement": "x", "evidence_class": "measured"}]))
rb = eng("discover", "--ledger", "L.json", "--repo", "r",
         "--narrated", os.path.join(w, "bad.json"))
res["AC-DD-02"] = (len(narr) == 2
                   and all(o["evidence_class"] == "narrated" for o in narr)
                   and rb.returncode == 2 and "self-classify" in rb.stderr)

# --- AC-DD-03: the measured OBS carries the ingested run's timestamp in its provenance
meas = [o for o in obs if o["evidence_class"] == "measured"]
res["AC-DD-03"] = (len(meas) == 1
                   and "ingested 20" in meas[0]["provenance"]["derivation"])

# --- AC-DD-04: re-running discovery over the unchanged fixture is byte-identical
b1 = io.open(DPATH, "rb").read()
eng("discover", "--ledger", "L.json", "--repo", "r",
    "--narrated", os.path.join(w, "narr.json"))
res["AC-DD-04"] = io.open(DPATH, "rb").read() == b1

# --- AC-DD-05: canonical_match populated exactly when an AC id matches
withm = [o for o in obs if o.get("canonical_match")]
res["AC-DD-05"] = len(withm) == 1 and withm[0]["canonical_match"] == "AC-1"

# --- AC-DD-06: the .md twin regenerates; a hand edit is overwritten AND named -- on
# stderr, so --json stdout stays parseable on this exact path (fresh-review MEDIUM)
TWIN = os.path.join(repo, "discovery", "CANDIDATE-DELTA.md")
orig = io.open(TWIN, encoding="utf-8").read()
io.open(TWIN, "a").write("HAND EDIT\n")
rt = eng("discover", "--ledger", "L.json", "--repo", "r",
         "--narrated", os.path.join(w, "narr.json"), "--json")
try:
    json.loads(rt.stdout)
    parseable = True
except ValueError:
    parseable = False
res["AC-DD-06"] = (io.open(TWIN, encoding="utf-8").read() == orig
                   and "overwritten" in rt.stderr and parseable)

ids = [o["id"] for o in obs]
# --- AC-CU-06: no batch path -- a comma list is refused, and the CLI offers no bulk flag
rc = eng("curate", "--ledger", "L.json", "--repo", "r",
         "--obs", ids[0] + "," + ids[1], "--verdict", "preserve")
hp = eng("curate", "--help")
res["AC-CU-06"] = (rc.returncode == 2 and "batch" in rc.stderr.lower()
                   and "--all" not in hp.stdout and "--accept" not in hp.stdout)

# --- AC-CU-01: promote over uncurated OBS refuses naming them; nothing moves; pr-ready
# blocks (attributable: it was green before the delta existed)
eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", meas[0]["id"],
    "--verdict", "preserve")
rp = eng("promote", "--ledger", "L.json", "--repo", "r")
blocked = eng("phase", "--ledger", "L.json", "--repo", "r", "--require", "pr-ready")
res["AC-CU-01"] = (before == 0 and rp.returncode == 1 and "REFUSED" in rp.stderr
                   and any(i in rp.stderr for i in ids if i != meas[0]["id"])
                   and not os.path.isfile(os.path.join(repo, "discovery",
                                                       "CANONICAL.json"))
                   and blocked.returncode == 1
                   and "INV-CURATION-01" in blocked.stdout + blocked.stderr)


# --- AC-CU-07/08/09, first half: the PENDING state (one OBS judged, the rest not). The rendered view
# CANDIDATE-DELTA.md sits beside its JSON and is never a candidate; the three verbs agree.
def _cc(wd, *extra):
    return run_engine(ENG, wd, "curation-check", "--ledger", "L.json", "--repo", "r", *extra)


def _ph(wd):
    return run_engine(ENG, wd, "phase", "--ledger", "L.json", "--repo", "r", "--require", "pr-ready")


pend_ids = [i for i in ids if i != meas[0]["id"]]
pcc = _cc(w, "--json")
pcc_d = json.loads(pcc.stdout) if pcc.stdout.strip().startswith("{") else {}
pcc_t = _cc(w)
pph = _ph(w)
pprm = eng("promote", "--ledger", "L.json", "--repo", "r")
pend_ok = (pcc.returncode == 1 and pcc_t.returncode == 1
           and not pcc_d.get("malformed") and "CANDIDATE-DELTA.md" not in pcc_t.stdout + pcc_t.stderr
           and (pcc_d.get("delta") or {}).get("uncurated") == pend_ids
           and all(i in pcc_t.stdout for i in pend_ids[:3])
           # the display caps (IM2-01): three ids, then the count of the rest
           and len(pend_ids) > 3 and "(+%d)" % (len(pend_ids) - 3) in pcc_t.stdout and pend_ids[3] not in pcc_t.stdout
           and pph.returncode == 1 and "invalid curation" not in pph.stdout + pph.stderr
           and "CANDIDATE-DELTA.md" not in pph.stdout + pph.stderr
           and "OBS without a human verdict" in pph.stdout + pph.stderr
           and pprm.returncode == 1)

# --- judge the rest: one fix, one undefined, the rest preserve
fix_id, und_id = narr[0]["id"], narr[1]["id"]
for oid in ids:
    if oid == meas[0]["id"]:
        continue
    v = "fix" if oid == fix_id else ("undefined" if oid == und_id else "preserve")
    eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", oid, "--verdict", v)
rp = eng("promote", "--ledger", "L.json", "--repo", "r", "--json")
canon = json.load(io.open(os.path.join(repo, "discovery", "CANONICAL.json"),
                          encoding="utf-8"))
lineage = set(it.get("derived_from") for it in canon["items"])
# --- AC-CU-02: preserve promoted with derived_from lineage
res["AC-CU-02"] = (rp.returncode == 0 and meas[0]["id"] in lineage
                   and all(it.get("derived_from") for it in canon["items"]))
# --- AC-CU-03: fix -> ISSUES-DEFERRED work item, never canonical
issues = io.open(os.path.join(repo, "ISSUES-DEFERRED.md"), encoding="utf-8").read()
res["AC-CU-03"] = fix_id in issues and fix_id not in lineage
# --- AC-CU-04: undefined stays OPEN in the readouts
rd = eng("dashboard", "--ledger", "L.json", "--json")
dash = json.loads(rd.stdout)
res["AC-CU-04"] = und_id in (dash.get("candidate_delta", {}).get("r", {})
                             .get("undefined_open") or [])
# --- AC-CU-07/08/09, second half: every OBS judged (one `fix`, one `undefined`, the rest `preserve`:
# `undefined` IS a verdict). The same project is read by `curation-check`, `phase` and `promote`.
import shutil as _sh7


def _copy(tag):
    d = tempfile.mkdtemp()
    dst = os.path.join(d, tag)
    _sh7.copytree(w, dst)
    return dst


def _both(wd):
    return _cc(wd, "--json"), _cc(wd), _ph(wd)


def _dl(d):
    return d.get("delta") or {}


def _j(r):
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}


def _txt(r):
    return (r.stdout or "") + (r.stderr or "")


def _cand(wd):
    """A well-formed ADR-009 candidate beside the delta (one file, one place)."""
    io.open(os.path.join(wd, "r", "discovery", "001-x.md"), "w").write(
        "---\nevidence:\n  type: code\n  refs:\n    - \x22src/app.py:1\x22\nconfidence: high\n---\n# x\n")


cc_j, cc_t, ph_t = _both(w)
cc_d = _j(cc_j)
# `phase` may still name other reasons (a review older than the delta): what must hold is that the view changes NOTHING in its answer,
# which is measured against the same project without the view
wn = _copy("noView")
os.remove(os.path.join(wn, "r", "discovery", "CANDIDATE-DELTA.md"))
ph_n = _ph(wn)
# and the end of the road: the judged and promoted project, reviewed again after the last change, reaches `pr-ready`
wf = _copy("final")
led_f = json.load(io.open(os.path.join(wf, "L.json"), encoding="utf-8"))
led_f.pop("integrity", None)                  # the copy declares the test command of the original's stash: let `witness` declare its own
for _r in led_f["config"]["repos"]:
    _r.pop("test_command", None)
io.open(os.path.join(wf, "L.json"), "w", encoding="utf-8").write(json.dumps(led_f))
witness(ENG, wf, "L.json", "r")
for tool in ("code-review", "judgment-day", "improve"):
    run_engine(ENG, wf, *rstep_argv(ENG, wf, ["log-step", "--ledger", "L.json", "--repo", "r", "--tool", tool, "--iteration", "2",
                                              "--gated-reported", "0", "--files-changed", "0", "--tests-passed", "true"]))
run_engine(ENG, wf, "log-gate", "--ledger", "L.json", "--repo", "r", "--iteration", "2", "--kind", "golden-diff", "--verdict", "pass")
ph_f = _ph(wf)
# the other readers of the discovery folder never name the view either
rt_f = run_engine(ENG, wf, "roundtrip", "--ledger", "L.json", "--repo", "r", "--json")
ds_f = run_engine(ENG, wf, "dashboard", "--ledger", "L.json", "--json")
others_ok = (rt_f.returncode == 0 and ds_f.returncode == 0 and "CANDIDATE-DELTA.md" not in _txt(rt_f) + _txt(ds_f))
prm = eng("promote", "--ledger", "L.json", "--repo", "r")
done_ok = (cc_j.returncode == 0 and cc_t.returncode == 0 and not cc_d.get("malformed")
           and cc_d.get("candidates") == [] and _dl(cc_d)["uncurated"] == []
           and _dl(cc_d)["undefined_open"] == [und_id] and _dl(cc_d)["total"] == len(ids)
           and "CANDIDATE-DELTA.md" not in _txt(cc_t)
           and "invalid curation" not in _txt(ph_t) and "human verdict" not in _txt(ph_t) and prm.returncode == 0
           and (ph_t.returncode, _txt(ph_t)) == (ph_n.returncode, _txt(ph_n)) and ph_f.returncode == 0 and others_ok)

# the view without its JSON: fail closed, said as what it is -- and the three verbs refuse together
wv = _copy("noJson")
os.remove(os.path.join(wv, "r", "discovery", "CANDIDATE-DELTA.json"))
v_j, v_t, v_p = _both(wv)
v_d = _j(v_j)
v_prm = run_engine(ENG, wv, "promote", "--ledger", "L.json", "--repo", "r")
view_ok = (v_j.returncode == 2 and v_t.returncode == 2 and v_p.returncode == 1
           and [m["candidate"] for m in v_d.get("malformed", [])] == ["CANDIDATE-DELTA.md"]
           and "no frontmatter" not in _txt(v_t) and "no frontmatter" not in json.dumps(v_d)
           and "CANDIDATE-DELTA.json" in _txt(v_t) and "discover" in _txt(v_t)
           and "CANDIDATE-DELTA.json" in _txt(v_p) and "discover" in _txt(v_p)
           and v_prm.returncode == 2
           # the way out is named: restore the JSON (git or a copy), or `discover` again WITH the same narrated input (JB2-01, JB2-03)
           and all("restore" in m and "git" in m and "--narrated" in m for m in (_txt(v_t), _txt(v_p))))

# `discover` never leaves a format error caused by a file the engine itself wrote
wd_ = tempfile.mkdtemp()
wr_ = os.path.join(wd_, "r")
_sh7.copytree(repo, wr_, ignore=_sh7.ignore_patterns("discovery", "ISSUES-DEFERRED.md"))
io.open(os.path.join(wd_, "c.json"), "w").write(json.dumps({
    "defaults": {"acceptance_file": "ACCEPTANCE.md"},
    "repos": [{"name": "r", "path": "r", "type": "python"}], "integration": {"enabled": False}}))
run_engine(ENG, wd_, "init", "--config", "c.json", "--out", "L.json")
run_engine(ENG, wd_, "discover", "--ledger", "L.json", "--repo", "r",
           "--narrated", os.path.join(w, "narr.json"))
f_j = _cc(wd_, "--json")
f_d = _j(f_j)
fresh_ok = (f_j.returncode == 1 and f_d.get("malformed") == [] and _dl(f_d)["curated"] == 0
            and _dl(f_d)["malformed"] == [])

# a tampered JSON: exit 2 in the three verbs, the delta named, never read as judged
wt = _copy("tamper")
tp = os.path.join(wt, "r", "discovery", "CANDIDATE-DELTA.json")
traw = json.load(io.open(tp, encoding="utf-8"))
traw["observations"][0]["statement"] = traw["observations"][0]["statement"] + " (edited)"
io.open(tp, "w", encoding="utf-8").write(json.dumps(traw, indent=2))
t_j, t_t, t_p = _both(wt)
t_d = _j(t_j)
t_prm = run_engine(ENG, wt, "promote", "--ledger", "L.json", "--repo", "r")
tamper_ok = (t_j.returncode == 2 and t_t.returncode == 2 and _dl(t_d).get("malformed")
             and "CANDIDATE-DELTA" in _txt(t_t) and t_p.returncode == 1
             and "invalid CANDIDATE-DELTA" in _txt(t_p) and t_prm.returncode == 2
             # a delta that cannot be read is not counted as an empty one (CR2-02)
             and "unreadable or edited" in t_t.stdout and "0 observation" not in t_t.stdout)
# every observation edited: the text names the first three messages, not one and not four (IM2-01)
wt4 = _copy("tamper-all")
tp4 = os.path.join(wt4, "r", "discovery", "CANDIDATE-DELTA.json")
traw4 = json.load(io.open(tp4, encoding="utf-8"))
for _o in traw4["observations"]:
    _o["statement"] += " (edited)"
io.open(tp4, "w", encoding="utf-8").write(json.dumps(traw4, indent=2))
t4_t = _cc(wt4)
t4_ids = [o["id"] for o in traw4["observations"]]
tamper_ok = (tamper_ok and len(t4_ids) > 3 and all(i in t4_t.stdout for i in t4_ids[:3]) and t4_ids[3] not in t4_t.stdout)

# a delta of the wrong SHAPE is a named exit 2 in every verb that reads it, never a traceback that reads as "pending" (CR2-01, JA2-02): a root that
# is not an object, an observation id that is not a string (a list cannot even be hashed)
def _shape(tag, raw, full):
    wd = _copy(tag)
    io.open(os.path.join(wd, "r", "discovery", "CANDIDATE-DELTA.json"), "w", encoding="utf-8").write(raw)
    c_j = _cc(wd, "--json")
    runs = [c_j, _ph(wd)]
    ok = c_j.returncode == 2 and bool(_dl(_j(c_j)).get("malformed")) and runs[1].returncode == 1 and "invalid CANDIDATE-DELTA" in _txt(runs[1])
    if full:
        c_t = _cc(wd)
        runs += [c_t,
                 run_engine(ENG, wd, "promote", "--ledger", "L.json", "--repo", "r"),
                 run_engine(ENG, wd, "curate", "--ledger", "L.json", "--repo", "r", "--obs", ids[0], "--verdict", "preserve"),
                 run_engine(ENG, wd, "fidelity", "--ledger", "L.json", "--repo", "r")]
        ok = ok and c_t.returncode == 2 and "unreadable or edited" in c_t.stdout and all(r.returncode == 2 for r in runs[3:])
        d_r = run_engine(ENG, wd, "dashboard", "--ledger", "L.json", "--json")
        runs.append(d_r)
        ok = ok and d_r.returncode == 0
    return ok and not any("Traceback" in (r.stderr or "") for r in runs)


_one = json.load(io.open(DPATH, encoding="utf-8"))["observations"][0]
shape_ok = (_shape("shape-list", "[]", True)
            and _shape("shape-null", "null", False)
            and _shape("shape-str", "\x22x\x22", False)
            and _shape("shape-id-list", json.dumps({"observations": [dict(_one, id=["a"])]}), True)
            and _shape("shape-id-dict", json.dumps({"observations": [dict(_one, id={"a": 1})]}), False)
            and _shape("shape-id-int", json.dumps({"observations": [dict(_one, id=7)]}), False))
tamper_ok = tamper_ok and shape_ok

# ADR-009 only: no delta at all, a candidate awaiting a verdict -> the output stays what it was
wa = _copy("adr009")
for nm in ("CANDIDATE-DELTA.json", "CANDIDATE-DELTA.md"):
    os.remove(os.path.join(wa, "r", "discovery", nm))
_cand(wa)
a_j, a_t, a_p = _both(wa)
a_d = _j(a_j)
adr_ok = (a_j.returncode == 1 and a_d.get("unjudged") == ["001-x.md"] and a_d.get("delta") is None
          and a_t.stdout.splitlines()[0] == "CURATION r: 1 candidate(s), 0 judged, 1 awaiting verdict"
          and len(a_t.stdout.splitlines()) == 2 and "CANDIDATE-DELTA" not in a_t.stdout
          and a_p.returncode == 1 and "001-x.md" in _txt(a_p) and "CANDIDATE-DELTA" not in _txt(a_p))

# a hand-written invalid .md is still exit 2 and named (INV-CURATION-01 is not weakened) ...
wh = _copy("badmd")
io.open(os.path.join(wh, "r", "discovery", "002-hand.md"), "w").write("# no frontmatter here\n")
h_j, h_p = _cc(wh, "--json"), _ph(wh)
h_d = _j(h_j)
bad_ok = (h_j.returncode == 2 and [m["candidate"] for m in h_d.get("malformed", [])] == ["002-hand.md"]
          and "invalid curation: 002-hand.md" in _txt(h_p) and h_p.returncode == 1)
# ... and a look-alike name is a candidate, not the view; the exact name only. A case variant (`candidate-delta.md`) cannot be told apart
# from the view on a case-insensitive file system (it IS the same file there), so it is probed only where the file system tells them apart.
wl = _copy("both")
ldir = os.path.join(wl, "r", "discovery")
io.open(os.path.join(ldir, "CANDIDATE-DELTA-OLD.md"), "w").write("# not the view\n")
looks = ["CANDIDATE-DELTA-OLD.md"]
_probe = tempfile.mkdtemp()
for _nm in ("CANDIDATE-DELTA.md", "candidate-delta.md"):
    io.open(os.path.join(_probe, _nm), "w").write("x")
if len(os.listdir(_probe)) == 2:                  # a case-sensitive file system: the two names are two files
    io.open(os.path.join(ldir, "candidate-delta.md"), "w").write("# not the view\n")
    looks.append("candidate-delta.md")
l_j = _cc(wl, "--json")
l_names = [m["candidate"] for m in _j(l_j).get("malformed", [])]
both_ok = (l_j.returncode == 2 and l_names == sorted(looks) and "CANDIDATE-DELTA.md" not in l_names)
wp = _copy("both-pending")
_cand(wp)
p_j = _cc(wp, "--json")                       # delta all judged, one candidate not: 1 (pending beats clean)
p_d = _j(p_j)
both_ok = both_ok and p_j.returncode == 1 and p_d.get("unjudged") == ["001-x.md"] and _dl(p_d)["uncurated"] == []
wq = _copy("both-delta-pending")
_cand(wq)
led_q = json.load(io.open(os.path.join(wq, "L.json"), encoding="utf-8"))
led_q.pop("integrity", None)               # the fixture is edited on purpose: the checksum goes with the edit
led_q["curation"] = [c for c in led_q["curation"] if c["obs_id"] != ids[0]]
io.open(os.path.join(wq, "L.json"), "w", encoding="utf-8").write(json.dumps(led_q))
q_j = _cc(wq, "--json")
q_d = _j(q_j)
both_ok = both_ok and q_j.returncode == 1 and _dl(q_d)["uncurated"] == [ids[0]]
# a tampered delta beside a pending candidate: 2 beats 1
wr2 = _copy("both-tamper")
_cand(wr2)
io.open(os.path.join(wr2, "r", "discovery", "CANDIDATE-DELTA.json"), "w").write("{ nope")
both_ok = both_ok and _cc(wr2).returncode == 2

# a file that is exactly the view's name but opens with a frontmatter is a hand-written candidate: judged, never skipped (JA2-01) --
# with the delta beside it and without it
wy = _copy("twin-candidate")
_cand(wy)
os.replace(os.path.join(wy, "r", "discovery", "001-x.md"), os.path.join(wy, "r", "discovery", "CANDIDATE-DELTA.md"))
y_j = _cc(wy, "--json")
y_d = _j(y_j)
wy2 = _copy("twin-candidate-nojson")
_cand(wy2)
os.replace(os.path.join(wy2, "r", "discovery", "001-x.md"), os.path.join(wy2, "r", "discovery", "CANDIDATE-DELTA.md"))
os.remove(os.path.join(wy2, "r", "discovery", "CANDIDATE-DELTA.json"))
y2_d = _j(_cc(wy2, "--json"))
wy3 = _copy("twin-candidate-bad")
io.open(os.path.join(wy3, "r", "discovery", "CANDIDATE-DELTA.md"), "w").write("---\nconfidence: high\n---\n# x\n")
y3_j = _cc(wy3, "--json")
twin_ok = (y_j.returncode == 1 and y_d.get("unjudged") == ["CANDIDATE-DELTA.md"] and not y_d.get("malformed")
           and y2_d.get("unjudged") == ["CANDIDATE-DELTA.md"] and not y2_d.get("malformed")
           and y3_j.returncode == 2 and [m["candidate"] for m in _j(y3_j).get("malformed", [])] == ["CANDIDATE-DELTA.md"])
# The view is recognised by its FIRST LINE, whole: the banner `discover` writes, after an optional BOM, LF or CRLF (CR3-01, JD3-01, IM3-01).
# Anything else under that name is parsed as a candidate like any other name, so a malformed one is exit 2 and named. Fails closed.
_real_view = io.open(os.path.join(w, "r", "discovery", "CANDIDATE-DELTA.md"), encoding="utf-8", newline="").read()
_banner_line = _real_view.split("\n", 1)[0]
_BOM = b"\xef\xbb\xbf"


def _put_view(tag, raw, delta_json=True):
    wd = _copy(tag)
    if not delta_json:
        os.remove(os.path.join(wd, "r", "discovery", "CANDIDATE-DELTA.json"))
    with io.open(os.path.join(wd, "r", "discovery", "CANDIDATE-DELTA.md"), "wb") as fh:
        fh.write(raw)
    return wd


_rv = _real_view.encode("utf-8")
_view_cases = {"banner": _rv, "bom-banner": _BOM + _rv, "crlf-banner": _rv.replace(b"\n", b"\r\n"),
               "bom-crlf-banner": _BOM + _rv.replace(b"\n", b"\r\n")}
_notview_cases = {"empty": b"", "blank-first-line": b"\n" + _rv, "bom-blank": _BOM + b"\n", "bom-only": _BOM,
                  "dashes": b"---\n", "other-text": b"# hello\n", "edited-first-line": _rv.replace(b"GENERATED", b"EDITED", 1),
                  "banner-prefix-only": (_banner_line + " and more\n").encode("utf-8") + _rv.split(b"\n", 1)[1],
                  "banner-after-blank": b"\n" + _rv}
view_first_ok = True
for _k, _raw in _view_cases.items():
    _d = _j(_cc(_put_view("v-" + _k, _raw), "--json"))
    if _d.get("malformed") or _d.get("candidates") or _d.get("unjudged"):
        view_first_ok = False
        print("first-line view not recognised:", _k, _d.get("malformed"))
for _k, _raw in _notview_cases.items():
    _r = _cc(_put_view("n-" + _k, _raw), "--json")
    if _r.returncode != 2 or [m["candidate"] for m in _j(_r).get("malformed", [])] != ["CANDIDATE-DELTA.md"]:
        view_first_ok = False
        print("not-a-view accepted as the view:", _k, _r.returncode, _j(_r).get("malformed"))
# the same names without the JSON beside them: still exit 2 and named
for _k in ("empty", "bom-blank"):
    _r = _cc(_put_view("nj-" + _k, _notview_cases[_k], False), "--json")
    if _r.returncode != 2 or [m["candidate"] for m in _j(_r).get("malformed", [])] != ["CANDIDATE-DELTA.md"]:
        view_first_ok = False
        print("not-a-view without JSON:", _k, _r.returncode)
# the mutant: read the first line as plain utf-8 (a BOM stays in the line) and the BOM view is no longer the view
_mk = tempfile.mkdtemp(prefix="uscha-mut-")
_src_dir = os.path.dirname(ENG)
for _f in ("qa_ledger.py", "_qa_ledger_impl.py"):
    _sh7.copy(os.path.join(_src_dir, _f), os.path.join(_mk, _f))
_mi = os.path.join(_mk, "_qa_ledger_impl.py")
_mt = io.open(_mi, encoding="utf-8", newline="").read()
_fn = _mt.index("def _is_delta_view(")
_mt2 = _mt[:_fn] + _mt[_fn:_fn + 900].replace('encoding="utf-8-sig"', 'encoding="utf-8"', 1) + _mt[_fn + 900:]
assert _mt2 != _mt, "mutant did not change the engine"
io.open(_mi, "w", encoding="utf-8", newline="").write(_mt2)
_wm = _put_view("mut", _view_cases["bom-banner"])
_mr = run_engine(os.path.join(_mk, "qa_ledger.py"), _wm, "curation-check", "--ledger", "L.json", "--repo", "r", "--json")
mutant_killed = _mr.returncode == 2 and [m["candidate"] for m in _j(_mr).get("malformed", [])] == ["CANDIDATE-DELTA.md"]
_sh7.rmtree(_mk, ignore_errors=True)
twin_ok = twin_ok and view_first_ok and mutant_killed

# CR3-02: `phase` prints the "view without its delta" message ONLY for that entry; a hand-written candidate of that name is named by its file
_pb = _ph(_put_view("ph-bad", b"# hello\n"))
_pc = _ph(_put_view("ph-badfm", b"---\nconfidence: high\n---\n# x\n"))
_pv = _ph(wv)
twin_ok = (twin_ok and "invalid curation: CANDIDATE-DELTA.md" in _txt(_pb) and "restore" not in _txt(_pb)
           and "invalid curation: CANDIDATE-DELTA.md" in _txt(_pc) and "restore" not in _txt(_pc)
           and "restore" in _txt(_pv) and "invalid curation: CANDIDATE-DELTA.md" not in _txt(_pv))

# CR3-03: the view whose JSON is gone is not counted as a candidate in the header
_hv = _cc(wv).stdout.splitlines()[0]
_hb = _cc(_put_view("hd-bad", b"# hello\n")).stdout.splitlines()[0]
twin_ok = (twin_ok and _hv == "CURATION r: 0 candidate(s), 0 judged, 0 awaiting verdict"
           and _hb == "CURATION r: 1 candidate(s), 0 judged, 0 awaiting verdict")
# KNOWN LIMIT (JA2-03), pinned so the claim stays as narrow as the code: with BOTH files gone there is nothing in the folder to judge, so
# `curation-check` exits 0 and `promote` is the one that refuses
wg = _copy("both-gone")
for _nm in ("CANDIDATE-DELTA.json", "CANDIDATE-DELTA.md"):
    os.remove(os.path.join(wg, "r", "discovery", _nm))
g_prm = run_engine(ENG, wg, "promote", "--ledger", "L.json", "--repo", "r")
gone_ok = _cc(wg).returncode == 0 and g_prm.returncode == 2
both_ok = both_ok and twin_ok and gone_ok

res["AC-CU-07"] = bool(done_ok and view_ok and fresh_ok)
res["AC-CU-08"] = bool(pend_ok and tamper_ok and adr_ok and both_ok)
res["AC-CU-09"] = bool(pend_ok and done_ok and bad_ok and view_ok and tamper_ok and both_ok)
if not (res["AC-CU-07"] and res["AC-CU-08"] and res["AC-CU-09"]):
    print("AC-CU-07..09 parts", _txt(ph_f)[:700], dict(pend=pend_ok, done=done_ok, view=view_ok, fresh=fresh_ok, tamper=tamper_ok, adr009=adr_ok, both=both_ok, badmd=bad_ok))

# --- AC-CU-05: re-curation SUPERSEDES; both records stay retrievable
eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", und_id,
    "--verdict", "preserve")
led = json.load(io.open(os.path.join(w, "L.json"), encoding="utf-8"))
recs = [c for c in led.get("curation", []) if c["obs_id"] == und_id]
res["AC-CU-05"] = (len(recs) == 2 and recs[0]["verdict"] == "undefined"
                   and recs[1]["verdict"] == "preserve")

# --- AC-DD-07: --path bounds the mechanical scans; empty match refuses named; the bound
# is recorded in the delta AND surfaced in the human-facing twin (field-found before
# FIELD-RUN-001; twin/seal/empty gaps closed after the fresh review)
rb1 = eng("discover", "--ledger", "L.json", "--repo", "r", "--path", "src/app.py",
          "--narrated", os.path.join(w, "narr.json"), "--json")
db = json.load(io.open(DPATH, encoding="utf-8"))
bnd = [o for o in db["observations"] if o["evidence_class"] != "narrated"]
TWINB = io.open(os.path.join(repo, "discovery", "CANDIDATE-DELTA.md"),
                encoding="utf-8").read()
rb2 = eng("discover", "--ledger", "L.json", "--repo", "r", "--path", "no/such/dir")
# empty bound must refuse, not silently scan the whole repo (fresh-review MEDIUM)
rb3 = eng("discover", "--ledger", "L.json", "--repo", "r", "--path", "",
          "--narrated", os.path.join(w, "narr.json"))
# ./src normalizes rather than being misattributed to a nonexistent path (fresh-review LOW)
rb4 = eng("discover", "--ledger", "L.json", "--repo", "r", "--path", "./src/app.py",
          "--narrated", os.path.join(w, "narr.json"))
# the bound is SEALED: hand-editing path in a bounded delta breaks the seal (fresh-review MED)
raw_b = json.load(io.open(DPATH, encoding="utf-8"))    # rb4 left a bounded delta
raw_b["path"] = "totally/other"
io.open(DPATH, "w", encoding="utf-8").write(json.dumps(raw_b, indent=2))
rb5 = eng("curate", "--ledger", "L.json", "--repo", "r", "--obs",
          raw_b["observations"][0]["id"], "--verdict", "preserve")
res["AC-DD-07"] = (rb1.returncode == 0 and db.get("path") == "src/app.py"
                   and bnd and all(o["provenance"]["files"][0].startswith("src/app.py")
                                   for o in bnd)
                   and "BOUNDED" in TWINB and "src/app.py" in TWINB
                   and rb2.returncode == 2 and "matches no tracked file" in rb2.stderr
                   and rb3.returncode == 2 and "empty" in rb3.stderr
                   and rb4.returncode == 0
                   and rb5.returncode == 2 and "seal" in rb5.stderr)
# restore the unbounded delta for the cases below; the rerun must succeed or the seal
# regressions afterward would silently run against a bounded delta (fresh-review nit)
rr0 = eng("discover", "--ledger", "L.json", "--repo", "r",
          "--narrated", os.path.join(w, "narr.json"))
res["AC-DD-07"] = bool(res["AC-DD-07"] and rr0.returncode == 0)

# --- regression: malformed narrated input (non-string ref) is a NAMED exit-2 refusal,
# never a TypeError traceback (fresh-review MEDIUM, reproduced pre-release)
io.open(os.path.join(w, "badref.json"), "w").write(json.dumps(
    [{"type": "behavior", "statement": "x", "files": [3]}]))
rr = eng("discover", "--ledger", "L.json", "--repo", "r",
         "--narrated", os.path.join(w, "badref.json"))
res["review-m1"] = rr.returncode == 2 and "list of strings" in rr.stderr

# --- regression: a class-flip hand edit (narrated -> measured) breaks the integrity
# seal even though the OBS id survives; curate refuses exit 2 (fresh-review MEDIUM)
raw = json.load(io.open(DPATH, encoding="utf-8"))
for o in raw["observations"]:
    if o["evidence_class"] == "narrated":
        o["evidence_class"] = "measured"
        break
io.open(DPATH, "w", encoding="utf-8").write(json.dumps(raw, indent=2))
rf = eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", ids[0],
         "--verdict", "preserve")
# the message names the way out: restore the JSON, or `discover` again WITH the same narrated input (JB2-01)
res["review-m3"] = (rf.returncode == 2 and "seal" in rf.stderr and "restore" in rf.stderr and "git" in rf.stderr
                    and "--narrated" in rf.stderr and "discover" in rf.stderr)

# --- regression: a STRUCTURALLY broken observation (provenance as a list) is a named
# malformation everywhere -- curate exit 2, dashboard/phase never traceback
# (fresh-review HIGH, reproduced pre-release)
raw["observations"][0]["provenance"] = ["not", "a", "dict"]
io.open(DPATH, "w", encoding="utf-8").write(json.dumps(raw, indent=2))
rh = eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", ids[0],
         "--verdict", "preserve")
rdash = eng("dashboard", "--ledger", "L.json", "--json")
rph = eng("phase", "--ledger", "L.json", "--repo", "r", "--require", "pr-ready")
res["review-h1"] = (rh.returncode == 2 and "shape invalid" in rh.stderr
                    and rdash.returncode == 0
                    and "Traceback" not in rdash.stderr
                    and rph.returncode == 1 and "Traceback" not in rph.stderr
                    and "invalid CANDIDATE-DELTA" in rph.stdout + rph.stderr)

sidecar(kit, ".delta-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
