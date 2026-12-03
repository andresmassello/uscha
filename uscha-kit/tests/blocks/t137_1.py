import io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, fixture_tmp
from _witness import witness
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
FIX = os.path.join(kit, "tests", "fixtures", "uscha-top")
NAMES = ("healthy", "stale-quarantine", "honesty-negative")
LADDER = ("UNMEASURED", "MEASURED_PASS", "MEASURED_FAIL", "QUARANTINE")
res = {}


_COPIES = {}


def top(name):
    # a copy outside git (2.10.0): see _harness.fixture_tmp
    if name not in _COPIES:
        _COPIES[name] = fixture_tmp(os.path.join(FIX, "fixture-" + name))
    d = _COPIES[name]
    r = subprocess.run([sys.executable, ENG, "top", "--json", "--ledger", "QA-LEDGER.json"],
                       cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(r.stdout), r.returncode
    except ValueError:
        return {}, r.returncode


states = {}
rcs = {}
for n in NAMES:
    states[n], rcs[n] = top(n)

# AC-T-01: DONE is computed by the engine and equals the recount of the obligation states.
ok = all(rcs[n] == 0 for n in NAMES)
for n in NAMES:
    s = states.get(n) or {}
    obs = s.get("obligations") or []
    t = s.get("terminado") or {}
    done = sum(1 for o in obs if o.get("state") == "MEASURED_PASS")
    if not (t.get("done") == done and t.get("total") == len(obs)):
        ok = False
    if s.get("schema") != "uscha-top/v0.1" or not isinstance(s.get("step"), int):
        ok = False
    if any(o.get("state") not in LADDER for o in obs):
        ok = False
    ids = [o.get("id") for o in obs]
    if ids != sorted(ids, key=lambda i: int(str(i).split("-")[1])):
        ok = False
res["AC-T-01"] = bool(ok)

# AC-T-02: the debtor decomposition partitions the remainder exactly once.
ok = True
for n in NAMES:
    s = states.get(n) or {}
    obs = s.get("obligations") or []
    d = s.get("debtors") or {}
    t = s.get("terminado") or {}
    want = {"machine": sum(1 for o in obs if o.get("state") == "MEASURED_FAIL"),
            "you": sum(1 for o in obs if o.get("state") == "QUARANTINE"),
            "untagged": sum(1 for o in obs if o.get("state") == "UNMEASURED")}
    if d != want:
        ok = False
    if (t.get("done") or 0) + sum(want.values()) != len(obs):
        ok = False
    if t.get("unmeasured") != want["untagged"]:
        ok = False
res["AC-T-02"] = bool(ok)

# AC-T-03: ETA and its inputs are null in v0.1, so the header can only render an em dash.
ok = True
for n in NAMES:
    s = states.get(n) or {}
    if s.get("eta_min") is not None or s.get("drift_pct") is not None:
        ok = False
    if (s.get("medians") or {}).get("verdict_min") is not None:
        ok = False
    # the feed key is always a list (it shipped empty in M1 and carries the tail since M2 --
    # what AC-T-03 owns here is only that ETA stays null, not what the feed holds)
    if not isinstance(s.get("events_tail"), list):
        ok = False
res["AC-T-03"] = bool(ok)

# AC-T-10: no first-seen timestamp exists anywhere (ADR-035/1), so EVERY age is null and
# every trace empty -- on obligations and on observations alike. Its own criterion because
# it is its own claim: the em dash in the AGE column is measured, not assumed.
ok = True
for n in NAMES:
    s = states.get(n) or {}
    obs = s.get("obligations") or []
    if not obs:
        ok = False
    for o in obs:
        if o.get("age_hours") is not None or o.get("trace") != []:
            ok = False
    for o in s.get("observations") or []:
        # the AGE claim covers the observations too. `title` used to be asserted null here
        # beside it: it stopped being one claim in 1.89.0, when M3 gave the queue a real
        # label (the statement's capped head, ADR-032 amended). What is measured about
        # `title` now lives with the queue that shows it (AC-T-13); what is measured here
        # is the age nobody records -- and that is still null.
        if o.get("age_hours") is not None:
            ok = False
# and the column really renders the em dash, on every row of every frame
for n in ("healthy", "stale-quarantine", "honesty-negative"):
    p = os.path.join(FIX, "golden", "%s-100x32.golden.txt" % n)
    for ln in io.open(p, encoding="utf-8").read().split("\n"):
        if ln.startswith(("> AC-", "  AC-")) and ln[41:46].strip() != chr(8212):
            ok = False
res["AC-T-10"] = bool(ok)

# the JSON contract only -- the rendered suffix itself is proven by AC-T-23 in T138.
# AC-T-04 + honesty: the negative fixture reads 96, never 100, and honesty travels with it.
s = states.get("honesty-negative") or {}
t = s.get("terminado") or {}
h = s.get("honesty") or {}
ok = bool(t.get("total") == 24 and t.get("done") == 23 and t.get("pct") == 96
          and t.get("unmeasured") == 1
          and h.get("measured") == 23 and h.get("pct") == 96)
# and the rounding guard itself, straight on the helper: 999 of 1000 must NOT read 100.
sys.path.insert(0, os.path.dirname(ENG))
import qa_ledger
for done, total, want in ((999, 1000, 99), (23, 24, 96), (6, 6, 100), (0, 0, 0),
                          (1999, 2000, 99), (0, 7, 0)):
    if qa_ledger._top_pct(done, total) != want:
        ok = False
res["AC-T-04"] = bool(ok)

# AC-T-05: the burn-up is the SCORE series and says so; healthy is a legitimate 100.
ok = True
for n in NAMES:
    b = (states.get(n) or {}).get("burnup") or {}
    if b.get("kind") != "score" or not isinstance(b.get("weeks"), list):
        ok = False
    if not all(isinstance(x, (int, float)) for x in b.get("weeks") or []):
        ok = False
hp = (states.get("healthy") or {}).get("terminado") or {}
res["AC-T-05"] = bool(ok and hp.get("pct") == 100 and hp.get("unmeasured") == 0)

# AC-T-06: the pin is a short git sha labelled unverified, or null -- never fabricated.
ok = True
for n in NAMES:
    p = (states.get(n) or {}).get("spec_pin")
    if p is None:
        continue
    if sorted(p) != ["clean_room_verified", "sha"]:
        ok = False
    if not isinstance(p.get("sha"), str) or len(p.get("sha") or "") != 7:
        ok = False
    if not isinstance(p.get("clean_room_verified"), bool):
        ok = False
res["AC-T-06"] = bool(ok)

# AC-T-09: the gate vocabulary is the general project's, never the bench's "oracle".
ok = True
q = states.get("stale-quarantine") or {}
for n in NAMES:
    for o in (states.get(n) or {}).get("obligations") or []:
        if o.get("gate") not in ("junit", "curation"):
            ok = False
        if o.get("state") == "QUARANTINE" and o.get("gate") != "curation":
            ok = False
        if o.get("state") in ("MEASURED_PASS", "MEASURED_FAIL") and o.get("gate") != "junit":
            ok = False
seen = {o.get("state") for o in q.get("obligations") or []}
res["AC-T-09"] = bool(ok and {"MEASURED_PASS", "MEASURED_FAIL", "QUARANTINE",
                              "UNMEASURED"} <= seen)

# AC-T-24: single derivation -- the contract carries every KPI, counts agree with the rows,
# the counts carry exactly the four rungs of the ladder, and a real median comes from real timestamps.
ok = True
KEYS = ("schema", "project", "spec_pin", "step", "generated_at", "obligations",
        "observations", "events_tail", "counts", "terminado", "debtors", "honesty",
        "eta_min", "medians", "checks", "drift_pct", "burnup")
for n in NAMES:
    s = states.get(n) or {}
    if any(k not in s for k in KEYS):
        ok = False
    c = s.get("counts") or {}
    obs = s.get("obligations") or []
    if set(c) != {"measured_pass", "measured_fail", "quarantine", "unmeasured", "total"}:
        ok = False
    if c.get("total") != len(obs):
        ok = False
    if c.get("measured_pass") != sum(1 for o in obs if o.get("state") == "MEASURED_PASS"):
        ok = False
    # checks: the suite-wide run, or null when no repo carries an ingested report. Never a
    # zeroed object -- "0 of 0 tests" and "nobody measured" are different statements.
    ch = s.get("checks")
    if ch is not None:
        if sorted(ch) != ["fail", "pass", "total"]:
            ok = False
        if not all(isinstance(ch.get(k), int) for k in ("pass", "fail", "total")):
            ok = False
if (q.get("medians") or {}).get("loop_min") != 40:
    ok = False
if (states.get("healthy") or {}).get("medians", {}).get("loop_min") is not None:
    ok = False
# read-only: the subcommand must not touch the ledger it reads
top("healthy")
lp = os.path.join(_COPIES["healthy"], "QA-LEDGER.json")
before = io.open(lp, "rb").read()
top("healthy")
if io.open(lp, "rb").read() != before:
    ok = False
# deterministic: two runs differ only in the timestamp they are honest about
a, _ = top("stale-quarantine")
b, _ = top("stale-quarantine")
a.pop("generated_at", None)
b.pop("generated_at", None)
if a != b:
    ok = False
res["AC-T-24"] = bool(ok)

# regression: a criterion that is BOTH junit-green AND named by an uncurated observation
# must read MEASURED_PASS with quarantine_obs NULL -- red/green evidence outranks the
# lateral QUARANTINE rung, and the field must agree with the state, not just the state
# itself (the dict literal once set quarantine_obs unconditionally to the matched OBS id).
sys.path.insert(0, os.path.dirname(ENG))
import qa_ledger as _ql

tmp_both = tempfile.mkdtemp(prefix="uscha-top-both-")
repo_both = os.path.join(tmp_both, "repo")
os.makedirs(os.path.join(repo_both, "reports"))
os.makedirs(os.path.join(repo_both, "discovery"))
io.open(os.path.join(repo_both, "reports", "junit.xml"), "w", encoding="utf-8").write(
    '<testsuite name="fixture" tests="1">'
    '<testcase classname="fx" name="AC-01_green"></testcase>'
    '</testsuite>')
_stmt = "AC-01 both green and named by an observation"
_files = ["svc/both.py"]
_obs = [{"id": _ql._obs_id("invariant", _stmt, _files[0]), "type": "invariant",
        "statement": _stmt, "evidence_class": "static",
        "provenance": {"files": _files, "derivation": "fixture", "tool": "fixture"},
        "canonical_match": "AC-1"}]
_delta = {"_generated_by": "fixture (T137 both-green-and-named, in-memory)",
         "_integrity": _ql._delta_seal(_obs, "both-repo", None), "repo": "both-repo",
         "observations": _obs, "static_unsupported": {"files": 0, "note": "fixture"}}
io.open(os.path.join(repo_both, "discovery", "CANDIDATE-DELTA.json"), "w",
       encoding="utf-8").write(json.dumps(_delta))
io.open(os.path.join(tmp_both, "ACCEPTANCE.md"), "w", encoding="utf-8").write(
    "# ACCEPTANCE\n\n- [ ] AC-01 - both green and quarantined\n")
_cfg = {"version": "1.0.0", "project": "both-repo",
       "defaults": {"acceptance_file": "ACCEPTANCE.md", "coverage_threshold": 60},
       "repos": [{"name": "both-repo", "path": "repo", "type": "python"}],
       "integration": {"enabled": False}}
_led = {"schema": "dev-loop/qa-ledger@1", "run_id": "t137-both", "started_at": "2026-08-17T00:00:00+00:00",
       "updated_at": "2026-08-17T00:00:00+00:00", "config": _cfg, "step_counter": 1,
       "repos": {"both-repo": {"type": "python", "path": "repo", "snapshots": [], "iterations": []}},
       "steps": [], "escalations": [], "production_findings": [], "spec_doubts": [],
       "spec_change_requests": [], "readiness_history": [], "curation": []}
io.open(os.path.join(tmp_both, "QA-LEDGER.json"), "w", encoding="utf-8").write(json.dumps(_led))
witness(ENG, tmp_both, "QA-LEDGER.json", "both-repo")   # 2.10.0: the green must be born of a run
r = subprocess.run([sys.executable, ENG, "top", "--json", "--ledger", "QA-LEDGER.json"],
                   cwd=tmp_both, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   text=True, encoding="utf-8", errors="replace")
ok = r.returncode == 0
try:
    sboth = json.loads(r.stdout)
except ValueError:
    sboth, ok = {}, False
ob = next((o for o in (sboth.get("obligations") or []) if o.get("id") == "AC-1"), None)
if not ob or ob.get("state") != "MEASURED_PASS" or ob.get("quarantine_obs") is not None:
    ok = False
res["reg-quarantine-obs-null-on-measured"] = bool(ok)

# INV-TOP-05 null path for spec_pin: only a directory git itself denies is ANY work tree
# yields null (a subdirectory of a repo still pins that repo's own HEAD -- ADR-032/SPEC.md
# clarify that is honest, not a bug). tempfile.mkdtemp() usually lands outside every work
# tree; the fixture PROVES it rather than assuming it.
tmp_ng = tempfile.mkdtemp(prefix="uscha-top-nogit-")
try:
    gitchk = subprocess.run(["git", "-C", tmp_ng, "rev-parse", "--is-inside-work-tree"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    ok = gitchk.returncode != 0
except OSError:
    ok = True                          # no git on PATH: cannot verify the precondition
shutil.copytree(os.path.join(FIX, "fixture-healthy"), tmp_ng, dirs_exist_ok=True)
# copytree ends with copystat(src, dst): the top-level temp dir now carries the FIXTURE's mtime (a checkout's age, days old), which `doctor`
# reads as a stale `uscha-*` leftover in the suite's temp root. Date it as the directory this block just made.
os.utime(tmp_ng, None)
r = subprocess.run([sys.executable, ENG, "top", "--json", "--ledger", "QA-LEDGER.json"],
                   cwd=tmp_ng, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   text=True, encoding="utf-8", errors="replace")
try:
    sng = json.loads(r.stdout)
except ValueError:
    sng, ok = {}, False
if r.returncode != 0 or sng.get("spec_pin") is not None:
    ok = False
res["reg-spec-pin-null-outside-worktree"] = bool(ok)

# a repo the LEDGER tracks but whose config entry is gone (renamed/removed) must be NAMED
# on stderr, never dropped in silence -- the debtor column has no other way to say "I could
# not look here" (cmd_top's own comment). stdout stays pure JSON regardless.
ghost_led = json.loads(io.open(os.path.join(FIX, "fixture-stale-quarantine",
                                            "QA-LEDGER.json"), encoding="utf-8").read())
ghost_led.pop("integrity", None)
ghost_led["repos"]["ghost-repo"] = {"type": "python", "path": "nowhere",
                                    "snapshots": [], "iterations": []}
tmp_ghost = tempfile.mkdtemp(prefix="uscha-top-ghost-")
io.open(os.path.join(tmp_ghost, "QA-LEDGER.json"), "w", encoding="utf-8").write(
    json.dumps(ghost_led))
r = subprocess.run([sys.executable, ENG, "top", "--json", "--ledger", "QA-LEDGER.json"],
                   cwd=tmp_ghost, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   text=True, encoding="utf-8", errors="replace")
ok = r.returncode == 0
try:
    json.loads(r.stdout)
except ValueError:
    ok = False
if "skipped for quarantine scan" not in r.stderr or "ghost-repo" not in r.stderr:
    ok = False
res["reg-unreachable-repo-named-not-silent"] = bool(ok)

# AC-T-11 (M2): the feed is derived BY THE ENGINE. level and text do not exist in
# ledger["steps"] -- the fixed per-kind map in cmd_top makes them, once, so the TUI can
# never be the place a step turns green. Asserted here over a synthetic ledger that carries
# one step of every kind that matters, an unknown kind, an offset timestamp and an injected
# control sequence: the tail must be the last 8 newest-first, each level must come from the
# record the step announces, every ts must be UTC HH:MM:SS, and no control byte may survive.
led = json.loads(io.open(os.path.join(FIX, "fixture-stale-quarantine",
                                      "QA-LEDGER.json"), encoding="utf-8").read())
led.pop("integrity", None)
POISON = chr(27) + "[31m" + chr(0) + chr(7) + "spec doubt"
node = led["repos"]["backend-api"]
node["snapshots"] = [{"at": "2026-08-12T10:02:00+00:00",
                      "tests": {"report_found": True, "passed": 4, "failures": 1,
                                "errors": 0, "executed": 5}}]
node["iterations"] = [
    {"n": 3, "iteration": 1, "at": "2026-08-12T10:03:00+00:00", "tool": "code-review",
     "category": "agent", "reported": 2, "fixed": 2},
    {"n": 4, "iteration": 1, "at": "2026-08-12T10:04:00+00:00", "tool": "gate:sast",
     "category": "static-gate", "reported": 3, "gated_reported": 3, "fixed": 0}]
led["escalations"] = [{"n": 6, "at": "2026-08-12T10:06:00+00:00", "repo": "backend-api",
                       "reason": "human gate open " + POISON + (" y" * 70)}]
led["clean_room"] = [{"repo": "backend-api", "ref": "deadbee", "at": "2026-08-12T10:07:00",
                      "ok": False, "status": "RED"}]
led["steps"] = [
    {"n": 1, "at": "2026-08-12T10:01:00+00:00", "kind": "fastpath-eval", "repo": "backend-api"},
    {"n": 2, "at": "2026-08-12T10:02:00+00:00", "kind": "snapshot", "repo": "backend-api",
     "phase": "pre"},
    {"n": 3, "at": "2026-08-12T10:03:00+00:00", "kind": "qa-step", "repo": "backend-api",
     "tool": "code-review", "iteration": 1},
    {"n": 4, "at": "2026-08-12T10:04:00+00:00", "kind": "static-gate", "repo": "backend-api",
     "tool": "gate:sast", "iteration": 1},
    {"n": 5, "at": "2026-08-12T10:05:00+00:00", "kind": "gate-not-run", "repo": "backend-api",
     "tool": "gate:license", "iteration": 1},
    {"n": 6, "at": "2026-08-12T10:06:00+00:00", "kind": "escalation", "repo": "backend-api"},
    {"n": 7, "at": "2026-08-12T10:07:00+00:00", "kind": "cleanroom", "repo": "backend-api"},
    {"n": 8, "at": "2026-08-12T10:08:00+00:00", "kind": "a-kind-no-engine-writes",
     "repo": "backend-api"},
    {"n": 9, "at": "2026-08-12T07:09:00-03:00", "kind": "spec-doubt", "repo": "backend-api",
     "id": "SD-0001"},
]
tmp_feed = tempfile.mkdtemp(prefix="uscha-top-feed-")
io.open(os.path.join(tmp_feed, "QA-LEDGER.json"), "w", encoding="utf-8").write(
    json.dumps(led))
r = subprocess.run([sys.executable, ENG, "top", "--json", "--ledger", "QA-LEDGER.json"],
                   cwd=tmp_feed, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   text=True, encoding="utf-8", errors="replace")
try:
    ev = (json.loads(r.stdout) or {}).get("events_tail")
except ValueError:
    ev = None
ok = r.returncode == 0 and isinstance(ev, list) and len(ev) == 8
if ok:
    # newest first, and the NINE steps are cut to the last eight -- the oldest is the one
    # that goes, never a silent reordering
    if [e.get("ts") for e in ev] != ["10:09:00", "10:08:00", "10:07:00", "10:06:00",
                                     "10:05:00", "10:04:00", "10:03:00", "10:02:00"]:
        ok = False
    # one level per kind, each from the record the step announces: spec-doubt is a human
    # debt, an unknown kind is info (never green), a red snapshot and a gated static gate
    # and a RED clean room are failures, a gate nobody ran is UNMEASURED, and a qa-step that
    # fixed everything it reported passes.
    if [e.get("level") for e in ev] != ["human", "info", "fail", "human",
                                        "unmeasured", "fail", "pass", "fail"]:
        ok = False
    if [str(e.get("text")).split(" ")[0] for e in ev] != [
            "spec-doubt", "a-kind-no-engine-writes", "cleanroom", "escalation",
            "gate-not-run", "static-gate", "qa-step", "snapshot"]:
        ok = False
    for e in ev:
        if sorted(e) != ["level", "text", "ts"] or len(e.get("text") or "") > 72:
            ok = False
        # the ONE free-text field that reaches a terminal: no ESC, no C0, no DEL survives
        for ch in str(e.get("text") or ""):
            if ord(ch) < 32 or ord(ch) == 127:
                ok = False
    if chr(27) in json.dumps(ev) or "u001b" in json.dumps(ev):
        ok = False
    # the 72-char cap is a real cut, not a hope: the escalation reason above is far longer,
    # so its line must come back exactly 72 characters ending in the truncation marker
    longer = [e for e in ev if str(e.get("text")).startswith("escalation ")]
    if len(longer) != 1 or len(longer[0]["text"]) != 72:
        ok = False
    elif not longer[0]["text"].endswith(chr(8230)):
        ok = False

# a hand-edited ledger can put a dict where a string belongs. The read-only readout must
# still exit 0 with a full tail: an unreadable step degrades to ONE neutral line, it never
# raises a TypeError over the whole board and never drops the JSON. Its own case, because
# its own failure is its own sentence: "the feed crashed the readout", not "the map is wrong".
okm = True
led["repos"]["backend-api"]["iterations"].append(
    {"n": {"not": "a number"}, "iteration": 9, "at": "2026-08-12T10:10:00+00:00"})
led["clean_room"][0]["repo"] = ["backend-api"]
led["steps"].extend([
    {"n": 10, "at": "2026-08-12T10:10:00+00:00", "kind": "qa-step", "repo": "backend-api",
     "tool": {"deep": [1, 2]}, "iteration": 1},
    {"n": [11], "at": "2026-08-12T10:11:00+00:00", "kind": "snapshot",
     "repo": {"name": "backend-api"}, "phase": ["pre"]},
    {"n": 12, "at": "2026-08-12T10:12:00+00:00", "kind": "cleanroom",
     "repo": "backend-api"},
])
io.open(os.path.join(tmp_feed, "QA-LEDGER.json"), "w", encoding="utf-8").write(
    json.dumps(led))
r = subprocess.run([sys.executable, ENG, "top", "--json", "--ledger", "QA-LEDGER.json"],
                   cwd=tmp_feed, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   text=True, encoding="utf-8", errors="replace")
try:
    ev = (json.loads(r.stdout) or {}).get("events_tail")
except ValueError:
    ev = None
if r.returncode != 0 or not isinstance(ev, list) or len(ev) != 8:
    okm = False
else:
    LEVELS = ("pass", "fail", "human", "unmeasured", "info")
    for e in ev:
        if e.get("level") not in LEVELS or not isinstance(e.get("text"), str):
            okm = False
        for ch in e.get("text") or "":
            if ord(ch) < 32 or ord(ch) == 127:
                okm = False
    # the three malformed steps are the newest three, and each still NAMES its kind
    if [str(e.get("text")).split(" ")[0] for e in ev[:3]] != ["cleanroom", "snapshot",
                                                              "qa-step"]:
        okm = False
res["reg-top-events-malformed-fields-degrade"] = bool(okm)

# a ledger with no steps feeds nothing -- an empty list, not an absent key and not a line
# invented to fill the pane
led["steps"] = []
io.open(os.path.join(tmp_feed, "QA-LEDGER.json"), "w", encoding="utf-8").write(
    json.dumps(led))
r = subprocess.run([sys.executable, ENG, "top", "--json", "--ledger", "QA-LEDGER.json"],
                   cwd=tmp_feed, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   text=True, encoding="utf-8", errors="replace")
try:
    if (json.loads(r.stdout) or {}).get("events_tail") != []:
        ok = False
except ValueError:
    ok = False
res["AC-T-11"] = bool(ok)

sidecar(kit, ".top-cases.json", res, merge=True)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
