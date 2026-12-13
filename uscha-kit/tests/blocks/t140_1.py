import importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit, root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, fixture_tmp
from _witness import witness
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
_spec = importlib.util.spec_from_file_location("ql140", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
q = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(q)
res = {}
d = tempfile.mkdtemp(prefix="uscha-fa-")

def _led(repo_path):
    return {"schema": "dev-loop/qa-ledger@1", "run_id": "fa", "step_counter": 0,
            "started_at": "2026-08-18T00:00:00+00:00",
            "updated_at": "2026-08-18T00:00:00+00:00",
            "config": {"version": "1.0.0", "project": "fa",
                       "defaults": {"acceptance_file": "ACCEPTANCE.md"},
                       "repos": [{"name": "r", "path": repo_path, "type": "python"}]},
            "repos": {"r": {"type": "python", "path": repo_path,
                            "snapshots": [], "iterations": []}},
            "integration": {"type": "maven", "snapshots": [], "iterations": []},
            "steps": [], "escalations": [], "production_findings": []}

# --- AC-FA-01: the ACCEPTANCE side reads both grammars, and a NUMERIC "family" is NOT one:
# AC-7-x stays the bare AC-7 followed by text, exactly as it read before this change.
ACC = ("# ACCEPTANCE\n\n"
       "- [x] AC-01 - a\n"
       "- [ ] **AC-BC-07** - b\n"
       "- [x] AC-T-24 - c\n"
       "- [x] ac_dd_3 - d\n"
       "- [ ] AC-7-x\n")
acc_p = os.path.join(d, "ACCEPTANCE.md")
io.open(acc_p, "w", encoding="utf-8").write(ACC)
items, found = q._parse_acceptance_items(acc_p)
res["AC-FA-01"] = bool(found and [i["id"] for i in items]
                       == ["AC-1", "AC-BC-7", "AC-T-24", "AC-DD-3", "AC-7"])

# --- AC-FA-02: the JUnit side tags both grammars from the testcase NAME, with no spurious bare
# tag beside a family one; a camelCase family (testACBC07x) has no honest split and stays
# unmatched; a skipped family testcase counts for neither side (no key at all).
rp = os.path.join(d, "repo")
os.makedirs(os.path.join(rp, "reports"))
XML = ('<testsuites><testsuite name="s">'
       '<testcase classname="C" name="AC-BC-01_x"/>'
       '<testcase classname="C" name="test_ac_bc_1_y"/>'
       '<testcase classname="C" name="AC-01_z"/>'
       '<testcase classname="C" name="testAC01Q"/>'
       '<testcase classname="C" name="testACBC07x"/>'
       '<testcase classname="C" name="AC-T-11_w"><skipped message="m"/></testcase>'
       '</testsuite></testsuites>')
io.open(os.path.join(rp, "reports", "junit.xml"), "w", encoding="utf-8").write(XML)
tg, _stale = q._ac_tags(rp, "python")
res["AC-FA-02"] = bool(
    set(tg) == set(["AC-BC-1", "AC-1"])
    and (tg["AC-BC-1"]["green"], tg["AC-BC-1"]["red"]) == (2, 0)
    and (tg["AC-1"]["green"], tg["AC-1"]["red"]) == (2, 0))

# --- AC-FA-03: the bare form is BYTE-IDENTICAL to the LAST PRE-WIDENING engine (tag v1.86.1),
# over a bare-id fixture: readiness and dashboard --json (minus the wall clock) must not move a
# single byte. Anchoring to HEAD would compare the new engine with itself after the release
# commit (1.87.0 review). No git / tag not fetched -> UNMEASURED, never a silent pass.
# POLICY: this anchor tag is re-pointed at a later release ONLY through a changelog line that
# says so -- moving it silently retires the pin without anyone deciding to (audit 1.94.1).
# 2.2.0: the anchor STAYS at v1.86.1. ONE readiness line moved and it is named below.
FIX = fixture_tmp(os.path.join(kit, "tests", "fixtures", "uscha-top",
                              "fixture-honesty-negative"))   # outside git (2.10.0)
gsh = subprocess.run(["git", "show",
                      "v1.86.1:uscha-kit/.claude/skills/uscha-devloop/qa_ledger.py"],
                     cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
if gsh.returncode != 0 or not gsh.stdout or not os.path.isdir(FIX):
    res["AC-FA-03"] = None
else:
    old = os.path.join(d, "old_engine.py")
    io.open(old, "wb").write(__import__("_legacy_en").to_english(gsh.stdout))
    def run_in_fix(engine, *a):
        r = subprocess.run([sys.executable, engine] + list(a), cwd=FIX,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           text=True, encoding="utf-8", errors="replace")
        return r.returncode, r.stdout
    def no_clock(s):
        try:
            j = json.loads(s)
        except ValueError:
            return None
        j.pop("generated", None)
        return json.dumps(j, sort_keys=True)
    def norm_narrated(s):
        """the ONE readiness line 2.2.0 moved, normalised on BOTH sides.

        ADR-046 and ADR-047 widened the narrated-only sentence -- a ticked criterion now
        also needs no green corpus run and no green smoke check to stay narrated-only --
        so whole-text byte identity against v1.86.1 would prove those declared features
        MISSING, the opposite of what this pin is for. The anchor tag therefore does NOT
        move (see the POLICY above, and the line in CHANGELOG-2.2.0.md that records this).
        What is exempted is the PROSE of this one named line and nothing else: the ID list
        it carries is still compared, so a criterion that starts or stops being
        narrated-only is still red, and every other line is still byte-compared.
        """
        head = "  ! narrated-only: "
        s = s.replace("--- security: not declared\n", "")      # 2.22.0: the one line the security gate adds to every readiness
        s = "".join(x for x in s.splitlines(True) if not x.startswith(('--- architecture:', '--- review precision')))   # ADR-077 / ADR-078: the two lines they add
        s = s.replace("no witnessed static run in:", "static gate NEVER ran in:")   # 2.28.0 (ADR-073): the sentence is renamed, the repo list and the rest of the line are still compared
        out = []
        for ln in s.split("\n"):
            if ln.startswith("--- completion floor"):
                continue                 # 2.25.0 (ADR-070): the one line the completion floor adds to every readiness
            if ln.startswith(head):
                ids = ln[len(head):].split(" " + chr(8212) + " ", 1)[0]
                ln = head + ids + " <prose normalised: 2.2.0>"
            out.append(ln)
        return "\n".join(out)
    rc_o, o_rd = run_in_fix(old, "readiness", "--ledger", "QA-LEDGER.json")
    rc_n, n_rd = run_in_fix(ENG, "readiness", "--ledger", "QA-LEDGER.json")
    same = (rc_o == rc_n and norm_narrated(o_rd) == norm_narrated(n_rd)
            and "acceptance" in o_rd and "narrated-only: AC-24 " in norm_narrated(n_rd))
    rc_o, o_db = run_in_fix(old, "dashboard", "--json", "--ledger", "QA-LEDGER.json")
    rc_n, n_db = run_in_fix(ENG, "dashboard", "--json", "--ledger", "QA-LEDGER.json")
    same = (same and rc_o == rc_n and no_clock(o_db) is not None
            and no_clock(o_db) == no_clock(n_db))
    res["AC-FA-03"] = bool(same)

# --- AC-FA-04: the statusline agrees with the ledger it summarizes. uscha_progress.py counts the
# SAME criteria _parse_acceptance_items counts over the AC-FA-01 file (3 done / 5 total); a
# statusline blind to a family the engine can see would contradict the truth it claims to show.
PROG = os.path.join(kit, "templates", "scripts", "uscha_progress.py")
sd = os.path.join(d, "statusline")
os.makedirs(sd)
shutil.copyfile(acc_p, os.path.join(sd, "ACCEPTANCE.md"))
io.open(os.path.join(sd, "uscha.config.json"), "w", encoding="utf-8").write(json.dumps(
    {"version": "1.0.0", "project": "fa",
     "defaults": {"acceptance_file": "ACCEPTANCE.md"},
     "repos": [{"name": "r", "path": ".", "type": "python", "label": "FA"}]}))
env = dict(os.environ)
env["CLAUDE_PROJECT_DIR"] = sd
rp4 = subprocess.run([sys.executable, PROG], cwd=sd, stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, env=env)
try:
    st4 = json.loads(io.open(os.path.join(sd, ".claude", "uscha-progress.json"),
                             encoding="utf-8").read())
except (OSError, ValueError):
    st4 = {}
want_done = sum(1 for i in items if i["checked"])
res["AC-FA-04"] = bool(rp4.returncode == 0
                       and (want_done, len(items)) == (3, 5)
                       and st4.get("done") == want_done
                       and st4.get("total") == len(items))

# --- AC-FA-05: the board. Obligation ids are the NORMALIZED forms, a green family testcase
# closes MEASURED_PASS, and the order is stable: bare by number, then families alphabetically.
td = os.path.join(d, "topmix")
os.makedirs(os.path.join(td, "repo", "reports"))
io.open(os.path.join(td, "ACCEPTANCE.md"), "w", encoding="utf-8").write(
    "- [x] AC-02 - bare two\n- [x] AC-01 - bare one\n"
    "- [x] AC-T-24 - family t\n- [ ] AC-BC-07 - family bc\n")
io.open(os.path.join(td, "repo", "reports", "junit.xml"), "w", encoding="utf-8").write(
    '<testsuites><testsuite name="s">'
    '<testcase classname="C" name="AC-01_ok"/>'
    '<testcase classname="C" name="AC-T-24_ok"/>'
    '</testsuite></testsuites>')
io.open(os.path.join(td, "QA-LEDGER.json"), "w", encoding="utf-8").write(
    json.dumps(_led("repo")))
witness(ENG, td, "QA-LEDGER.json", "r")   # 2.10.0: the board counts only reports a run wrote
r5 = subprocess.run([sys.executable, ENG, "top", "--json", "--ledger", "QA-LEDGER.json"],
                    cwd=td, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", errors="replace")
try:
    obl = (json.loads(r5.stdout) or {}).get("obligations") or []
except ValueError:
    obl = []
sts = dict((o.get("id"), o.get("state")) for o in obl)
res["AC-FA-05"] = bool(
    r5.returncode == 0
    and [o.get("id") for o in obl] == ["AC-1", "AC-2", "AC-BC-7", "AC-T-24"]
    and sts.get("AC-1") == "MEASURED_PASS" and sts.get("AC-T-24") == "MEASURED_PASS"
    and sts.get("AC-2") == "UNMEASURED" and sts.get("AC-BC-7") == "UNMEASURED")

# --- AC-FA-06: discover reads family ids too. Its canonical map used to do
# int(id.split("-")[1]) and crashed on AC-DD-07 (caught by T125 on the first 1.87.0 run); now
# a statement that names a family id anchors that criterion, exactly like a bare mention.
dd = os.path.join(d, "disc")
os.makedirs(os.path.join(dd, "r", "src"))
io.open(os.path.join(dd, "r", "ACCEPTANCE.md"), "w", encoding="utf-8").write(
    "- [x] AC-01 - bare\n- [ ] AC-DD-07 - family dd\n")
io.open(os.path.join(dd, "r", "src", "app.py"), "w", encoding="utf-8").write("def f():\n    return 1\n")
genv = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t",
            GIT_COMMITTER_EMAIL="t@x")
gok = True
for ga in (["git", "init", "-q"], ["git", "add", "-A"], ["git", "commit", "-qm", "i"]):
    gr = subprocess.run(ga, cwd=os.path.join(dd, "r"), stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, env=genv)
    gok = gok and gr.returncode == 0
io.open(os.path.join(dd, "cfg.json"), "w", encoding="utf-8").write(json.dumps(
    {"version": "0", "repos": [{"name": "r", "path": "r", "type": "python"}]}))
io.open(os.path.join(dd, "narr.json"), "w", encoding="utf-8").write(json.dumps(
    [{"type": "behavior", "statement": "Verifies AC-DD-07 for the bounded scan",
      "files": ["src/app.py:1"]}]))
if gok:
    subprocess.run([sys.executable, ENG, "init", "--config", "cfg.json", "--out", "L.json"],
                   cwd=dd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    r6 = subprocess.run([sys.executable, ENG, "discover", "--ledger", "L.json", "--repo", "r",
                         "--narrated", "narr.json"], cwd=dd, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    try:
        dl6 = json.load(io.open(os.path.join(dd, "r", "discovery", "CANDIDATE-DELTA.json"),
                                encoding="utf-8"))
        cm6 = {o.get("canonical_match") for o in dl6.get("observations") or []}
    except (OSError, ValueError):
        cm6 = set()
    res["AC-FA-06"] = bool(r6.returncode == 0 and "Traceback" not in r6.stderr
                           and "AC-DD-7" in cm6)
else:
    res["AC-FA-06"] = None      # no usable git here -> UNMEASURED, never a silent pass

# --- fenced code blocks: a `- [ ] AC-nn` EXAMPLE inside a closed fence is not a criterion, in every reader that parses the boxes
# (the engine, exec-view, the statusline), and a `#` line inside a fence is no heading. An UNCLOSED fence swallows nothing.
FENCE_CASES = [
    ("only examples", "# A\n\n```md\n- [ ] AC-01 - example\n```\n", []),
    ("an example repeating a real id", "- [x] AC-01 - real\n\n```\n- [ ] AC-01 - example\n```\n", ["AC-1"]),
    ("both delimiters", "- [x] AC-01 - a\n```\n- [ ] AC-02 - x\n```\n- [ ] AC-03 - b\n~~~\n- [x] AC-04 - y\n~~~\n", ["AC-1", "AC-3"]),
    ("an unclosed fence", "- [x] AC-01 - a\n```\n- [ ] AC-02 - after the opener, never closed\n", ["AC-1", "AC-2"]),
    ("a longer fence holding a shorter one", "````\n```\n- [ ] AC-09 - x\n```\n- [ ] AC-08 - still inside\n````\n- [ ] AC-03 - real\n", ["AC-3"]),
    ("a shorter closer does not close", "~~~~\n~~~\n- [ ] AC-09 - inside\n~~~~\n- [ ] AC-05 - real\n", ["AC-5"]),
    ("a 4-space indent is no fence", "    ```\n- [ ] AC-06 - real\n    ```\n", ["AC-6"]),
    ("3 spaces of indent is a fence", "   ```\n- [ ] AC-07 - example\n   ```\n- [ ] AC-02 - real\n", ["AC-2"]),
]
bad_fence = []
for label, body, want in FENCE_CASES:
    fp = os.path.join(d, "fence.md")
    io.open(fp, "w", encoding="utf-8", newline="").write(body)
    got = [i["id"] for i in q._parse_acceptance_items(fp)[0]]
    got_ev = [r[0] for r in q._ev_criteria(fp)[0]]
    if got != want or got_ev != want:
        bad_fence.append("%s: engine %r exec-view %r, expected %r" % (label, got, got_ev, want))
    fd_ = os.path.join(d, "fence-sl-" + str(len(bad_fence)) + label[:3].strip())
    os.makedirs(fd_, exist_ok=True)
    io.open(os.path.join(fd_, "ACCEPTANCE.md"), "w", encoding="utf-8", newline="").write(body)
    io.open(os.path.join(fd_, "uscha.config.json"), "w", encoding="utf-8").write(json.dumps(
        {"version": "1.0.0", "project": "fa", "defaults": {"acceptance_file": "ACCEPTANCE.md"},
         "repos": [{"name": "r", "path": ".", "type": "python", "label": "FA"}]}))
    subprocess.run([sys.executable, PROG], cwd=fd_, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, CLAUDE_PROJECT_DIR=fd_))
    try:
        stl = json.loads(io.open(os.path.join(fd_, ".claude", "uscha-progress.json"), encoding="utf-8").read())
    except (OSError, ValueError):
        stl = {}
    want_total = len(want)
    if (stl.get("total") or 0) != want_total:
        bad_fence.append("%s: the statusline counts %r, the engine %d" % (label, stl.get("total"), want_total))
# a heading inside a fence does not switch the section filter
sec_body = "## Login\n- [x] AC-01 - a\n```bash\n## Other\n# a shell comment\n```\n- [x] AC-02 - b\n## Other\n- [x] AC-03 - c\n"
sp = os.path.join(d, "section.md")
io.open(sp, "w", encoding="utf-8", newline="").write(sec_body)
sec_ids = [i["id"] for i in q._parse_acceptance_items(sp, "Login")[0]]
if sec_ids != ["AC-1", "AC-2"]:
    bad_fence.append("a heading inside a fence switched the section filter: %r" % (sec_ids,))
# a heading whose text IS the filter wins over one that only contains it, and brings its subsections; with no such heading, substring as before
io.open(sp, "w", encoding="utf-8", newline="").write(
    "# Spec\n- [ ] AC-09 - intro\n## LoginHistory\n- [ ] AC-01 - other\n## Login ##\n- [x] AC-02 - a\n### Failures\n- [ ] AC-03 - b\n"
    "#### Locked out\n- [ ] AC-04 - c\n## Logout\n- [ ] AC-05 - d\n")
for flt, want in (("Login", ["AC-2", "AC-3", "AC-4"]), ("## login", ["AC-2", "AC-3", "AC-4"]), ("failures", ["AC-3", "AC-4"]),
                  ("LoginH", ["AC-1"]), ("Log", ["AC-1", "AC-2", "AC-5"]), ("Nowhere", []), (None, ["AC-9", "AC-1", "AC-2", "AC-3", "AC-4", "AC-5"])):
    got = [i["id"] for i in q._parse_acceptance_items(sp, flt)[0]]
    if got != want:
        bad_fence.append("--section %r read %r, expected %r" % (flt, got, want))
# a trailing `#` belongs to the heading's text unless a space precedes it (the closing sequence of Markdown): `C#` is not `C`
io.open(sp, "w", encoding="utf-8", newline="").write(
    "## C\n- [ ] AC-01 - a\n### C sub\n- [ ] AC-02 - b\n## C#\n- [ ] AC-03 - c\n## Title ##\n- [ ] AC-04 - d\n## F# ###\n- [ ] AC-05 - e\n")
for flt, want in (("C", ["AC-1", "AC-2"]), ("C#", ["AC-3"]), ("## C#", ["AC-3"]), ("C sub", ["AC-2"]), ("Title", ["AC-4"]), ("## Title ##", ["AC-4"]),
                  ("F#", ["AC-5"])):
    got = [i["id"] for i in q._parse_acceptance_items(sp, flt)[0]]
    if got != want:
        bad_fence.append("--section %r read %r, expected %r" % (flt, got, want))
# the traceability reader sees no criteria in a file of examples, and no duplicate between an example and a real id
tp = os.path.join(d, "only-examples.md")
io.open(tp, "w", encoding="utf-8", newline="").write(FENCE_CASES[0][1])
tb, _ta = q._acceptance_traceability(tp)
dp = os.path.join(d, "dup-example.md")
io.open(dp, "w", encoding="utf-8", newline="").write(FENCE_CASES[1][1])
db, _da = q._acceptance_traceability(dp)
if not any("no criteria" in b for b in tb) or db:
    bad_fence.append("traceability: examples-only blockers %r, example-repeats-real blockers %r" % (tb, db))
res["AC-FA-01"] = bool(res["AC-FA-01"] and not bad_fence)
res["AC-FA-04"] = bool(res["AC-FA-04"] and not bad_fence)
if bad_fence:
    print("FENCE: " + " ; ".join(bad_fence))

sidecar(kit, ".fa-cases.json", res)
shutil.rmtree(d, ignore_errors=True)
bad = [k for k, v in res.items() if v is False]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
