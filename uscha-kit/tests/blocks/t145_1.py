import ast, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
SKILL = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(SKILL, "qa_ledger.py")
TUI = os.path.join(SKILL, "uscha_top.py")
FIX = os.path.join(kit, "tests", "fixtures", "uscha-top")
GOLD = os.path.join(FIX, "golden")
HOME = os.getcwd()
res = {}

sys.path.insert(0, SKILL)
import uscha_top


def fixture_copy(tag):
    """A WRITABLE copy: everything in this block that can write, writes here."""
    d = os.path.join(tempfile.mkdtemp(prefix="uscha-top-m4-" + tag + "-"), "f")
    shutil.copytree(os.path.join(FIX, "fixture-stale-quarantine"), d)
    return d


def top(d):
    r = subprocess.run([sys.executable, ENG, "top", "--json", "--ledger", "QA-LEDGER.json"],
                       cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {}


def ledger_bytes(d):
    return io.open(os.path.join(d, "QA-LEDGER.json"), "rb").read()


class Args(object):
    """The launcher's namespace, as uscha_top.main builds it."""

    def __init__(self, cmd=None, state=None):
        self.ledger = "QA-LEDGER.json"
        self.human = "operator"
        self.rerun_cmd = cmd
        self.state = state


spawns = []


def fake_test_run(engine, ledger, repo):
    spawns.append(("test-run", engine, ledger, repo))
    return 0


def fake_reload(state, args):
    spawns.append(("reload",))
    return {"reloaded": True}


real_test_run, real_reload = uscha_top._test_run_call, uscha_top._reload

# --- AC-T-25: the key is INERT for the two reasons a rerun cannot honestly happen: a frozen
# --state snapshot (the ledger on disk is not the one on screen) and a ledger with no configured
# repo (nothing to run for). Each says why, spawns nothing, and leaves the ledger byte-identical.
# Since 2.10.0 (ADR-055) a missing --rerun-cmd is NOT a refusal any more: `o` runs the engine's
# test-run, which executes the command the PROJECT declared.
d25 = fixture_copy("inert")
s25 = top(d25)
before25 = ledger_bytes(d25)
spawns[:] = []
uscha_top._test_run_call = fake_test_run
os.chdir(d25)
try:
    ok = True
    ran, msg = uscha_top.run_rerun(s25, Args(state="state-frozen.json"))
    if ran or "frozen snapshot" not in msg:
        ok = False
    no_repo = json.loads(json.dumps(s25))
    no_repo["repos"] = []
    ran, msg = uscha_top.run_rerun(no_repo, Args())
    if ran or "no repo configured" not in msg:
        ok = False
finally:
    os.chdir(HOME)
    uscha_top._test_run_call = real_test_run
if spawns:
    ok = False                     # a refusal spawns NOTHING
if ledger_bytes(d25) != before25:
    ok = False                     # and writes nothing either
# the contract the refusals read from: the engine names the repos, the TUI only takes the head
if [r.get("name") for r in (s25.get("repos") or [])] != ["backend-api"]:
    ok = False
if uscha_top.first_repo(s25) != ("backend-api", "repo"):
    ok = False
# the KEY itself answers on the board only, and on the board it changes nothing by itself
if not uscha_top.is_rerun_key("o", "board"):
    ok = False
if uscha_top.is_rerun_key("o", "verdicts") or uscha_top.is_rerun_key("o", "diff"):
    ok = False
if uscha_top.dispatch_mode("o", "board", 2, 8) != ("board", 2, False, False, None):
    ok = False
res["AC-T-25"] = bool(ok)

# --- AC-T-26: one keypress -> ONE engine test-run for the first configured repo -> a re-read,
# in that order. The boundary is replaced, so what is measured is the call the dispatch makes
# and not the process behind it (that is AC-T-28). A HELD key yields one run. A --rerun-cmd
# given at launch is NOT run (ADR-055): the status line says it was ignored.
d26 = fixture_copy("rerun")
s26 = top(d26)
spawns[:] = []
uscha_top._test_run_call = fake_test_run
uscha_top._reload = fake_reload
os.chdir(d26)
try:
    ok = bool(uscha_top.is_rerun_key("o", "board"))
    a26 = Args()
    st26, status26 = uscha_top._rerun_and_reload(s26, a26)
    if [s[0] for s in spawns] != ["test-run", "reload"]:
        # run+ingest, then re-read -- in that order and once each. Checked FIRST and the detail
        # checks skipped when it does not hold: a missing or doubled spawn must report a red
        # criterion, not an IndexError the reader has to decode.
        ok = False
    else:
        if spawns[0][2:] != ("QA-LEDGER.json", "backend-api"):
            ok = False
        if os.path.realpath(spawns[0][1]) != os.path.realpath(ENG):
            ok = False
    if st26 != {"reloaded": True} or "exit 0" not in status26 or "ingested" not in status26:
        ok = False
    # a HELD key: the loop arms the same 250 ms cooldown a verdict arms, so repeats 2 and 3
    # are refused before any boundary is reached -- one press, one run.
    spawns[:] = []
    cooling = False
    for _key in ("o", "o", "o"):
        if uscha_top.is_rerun_key(_key, "board", cooling=cooling):
            uscha_top._rerun_and_reload(s26, a26)
            cooling = True
    if len([s for s in spawns if s[0] == "test-run"]) != 1:
        ok = False
    # a RED run is ingested too (test-run ingests whatever the run wrote); the line says both
    spawns[:] = []

    def red_test_run(engine, ledger, repo):
        spawns.append(("test-run", engine, ledger, repo))
        return 1

    uscha_top._test_run_call = red_test_run
    _st, status_red = uscha_top._rerun_and_reload(s26, a26)
    if [s[0] for s in spawns] != ["test-run", "reload"]:
        ok = False
    if "exit 1" not in status_red or "ingested" not in status_red:
        ok = False
    # nothing born of the run / no declared command says so instead of implying the board moved
    def none_test_run(engine, ledger, repo):
        spawns.append(("test-run", engine, ledger, repo))
        return 2

    uscha_top._test_run_call = none_test_run
    _st, status_none = uscha_top._rerun_and_reload(s26, a26)
    if "UNMEASURED" not in status_none or "ingested" in status_none:
        ok = False
    # --rerun-cmd given: accepted, never run, and the line says so
    spawns[:] = []
    uscha_top._test_run_call = fake_test_run
    _st, status_ign = uscha_top._rerun_and_reload(s26, Args("pytest -q"))
    if [s[0] for s in spawns] != ["test-run", "reload"] or "ignored" not in status_ign:
        ok = False
    if any("pytest -q" in str(x) for x in spawns):
        ok = False
finally:
    os.chdir(HOME)
    uscha_top._test_run_call = real_test_run
    uscha_top._reload = real_reload

# the argv shape itself, with the subprocess boundary replaced so nothing runs
seen = []


class FakeProc(object):
    returncode = 0


class FakeSub(object):
    PIPE = subprocess.PIPE

    @staticmethod
    def run(argv, **kw):
        seen.append((argv, kw))
        return FakeProc()


real_sub = uscha_top.subprocess
uscha_top.subprocess = FakeSub
try:
    code = uscha_top._test_run_call(ENG, "QA-LEDGER.json", "backend-api")
finally:
    uscha_top.subprocess = real_sub
if len(seen) != 1 or code != 0:
    ok = False
elif seen[0][0] != [sys.executable, ENG, "test-run", "--ledger", "QA-LEDGER.json",
                    "--repo", "backend-api"] or seen[0][1].get("shell"):
    ok = False                     # an argv list, no shell, nothing the human typed
elif os.path.realpath(seen[0][1].get("cwd") or "") != os.path.realpath(os.getcwd()):
    ok = False                     # run FROM the ledger's directory (here: the cwd that holds it)
res["AC-T-26"] = bool(ok)

# --- AC-T-27: while a rerun is in flight the queue on screen was read BEFORE the ingest, so a
# verdict aimed at it is aimed at the wrong observation. p/f/u produce nothing; navigation and
# the exits keep working; and 'o' itself is refused, so a second rerun cannot stack on the
# first. Measured PURELY -- the flag is a caller-supplied boolean, so no clock and no process
# enters the dispatch.
spawns[:] = []
ok = True
for _key in ("p", "f", "u"):
    if uscha_top.dispatch_mode(_key, "verdicts", 0, 3, rerunning=True)[4] is not None:
        ok = False
    if uscha_top.dispatch_mode(_key, "verdicts", 0, 3, rerunning=True)[1] != 0:
        ok = False                 # and the cursor does not move either
if uscha_top.dispatch_mode("p", "verdicts", 0, 3)[4] != "preserve":
    ok = False                     # the control: with no rerun in flight the key still writes
if uscha_top.dispatch_mode("j", "verdicts", 0, 3, rerunning=True)[1] != 1:
    ok = False
if uscha_top.dispatch_mode("t", "verdicts", 1, 3, rerunning=True)[0] != "board":
    ok = False
if uscha_top.dispatch_mode("q", "verdicts", 1, 3, rerunning=True)[2] is not True:
    ok = False
if uscha_top.is_rerun_key("o", "board", rerunning=True):
    ok = False
if spawns:
    ok = False
# the human is TOLD why the key did nothing -- a keypress that vanishes reads as a dropped
# input, and the next reflex is to press it again.
banner = uscha_top.rerun_banner("backend-api")
if "verdict keys locked" not in banner or "test-run" not in banner:
    ok = False
if "backend-api" not in banner or "first configured repo" not in banner:
    ok = False
res["AC-T-27"] = bool(ok)

# --- AC-T-28 (INV-TOP-03, the other half): a verdict never moves DONE (AC-T-16) and this is
# the path that does. Since 2.10.0 (ADR-055) the only report that counts is one BORN of a
# recorded test-run: each copy DECLARES a test command (the live uscha.config.json beside the
# ledger) that writes a green report, and the REAL _test_run_call runs it. DONE does not move
# when the green bytes merely appear on disk (a hand-placed report is not evidence any more); it
# moves when the run that wrote them is recorded. The TUI's record is asserted equal to a manual
# qa_ledger.py test-run call's, member for member, clocks aside.
d_tui, d_man = fixture_copy("ingest-tui"), fixture_copy("ingest-man")
orig28 = top(d_tui)
green = io.open(os.path.join(d_tui, "repo", "reports", "junit.xml"),
                encoding="utf-8").read().replace("<failure message=\x22red\x22/>", "")
for _d in (d_tui, d_man):
    io.open(os.path.join(_d, "green.xml"), "w", encoding="utf-8").write(green)
    _cfg = json.loads(io.open(os.path.join(_d, "uscha.config.json"), encoding="utf-8").read())
    io.open(os.path.join(_d, "emit.py"), "w", encoding="utf-8").write(
        "import shutil" + chr(10)
        + "shutil.copyfile(" + chr(34) + "../green.xml" + chr(34) + ", " + chr(34)
        + "reports/junit.xml" + chr(34) + ")" + chr(10))
    _cfg["repos"][0]["test_command"] = [sys.executable.replace(chr(92), "/"), "../emit.py"]
    io.open(os.path.join(_d, "uscha.config.json"), "w", encoding="utf-8").write(
        json.dumps(_cfg, indent=2))
# declaring a different command retires the fixture's own run (TR-1 ran another command), so
# the board reads what it can vouch for NOW; that is the "before" of this case
before28 = top(d_tui)
# the green bytes on disk WITHOUT a run: the recount must not move
shutil.copyfile(os.path.join(d_tui, "green.xml"), os.path.join(d_tui, "repo", "reports", "x.xml"))
mid28 = top(d_tui)
os.remove(os.path.join(d_tui, "repo", "reports", "x.xml"))
os.chdir(d_tui)
# the real call streams the run to the terminal it inherits -- here, the stdout this block's
# verdict is read from -- so fd 1 points at the null device for exactly that call
sys.stdout.flush()
_fd_saved, _fd_null = os.dup(1), os.open(os.devnull, os.O_WRONLY)
os.dup2(_fd_null, 1)
try:
    rc28 = uscha_top._test_run_call(ENG, "QA-LEDGER.json", "backend-api")
finally:
    os.dup2(_fd_saved, 1)
    os.close(_fd_null)
    os.close(_fd_saved)
    os.chdir(HOME)
after28 = top(d_tui)
man = subprocess.run([sys.executable, ENG, "test-run", "--ledger", "QA-LEDGER.json",
                      "--repo", "backend-api"], cwd=d_man, stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE)
ok = rc28 == 0 and man.returncode == 0
_done = lambda st: (st.get("terminado") or {}).get("done")
if _done(mid28) != _done(before28):
    ok = False                     # hand-placed green bytes moved nothing
if _done(before28) >= _done(orig28):
    ok = False                     # a run of a command no longer declared does not count
if _done(after28) != _done(orig28) + 1:
    ok = False                     # the witnessed run moved the recount -- named, not implied
feed28 = after28.get("events_tail") or []
if not feed28 or not (feed28[0].get("text") or "").startswith("snapshot backend-api"):
    ok = False                     # the newest event is the ingest that just happened
led_a = json.loads(io.open(os.path.join(d_tui, "QA-LEDGER.json"), encoding="utf-8").read())
led_b = json.loads(io.open(os.path.join(d_man, "QA-LEDGER.json"), encoding="utf-8").read())
snap_a = led_a["repos"]["backend-api"]["snapshots"][-1]
snap_b = led_b["repos"]["backend-api"]["snapshots"][-1]


def strip_clocks(rec):
    """The wall clocks a subprocess reads for itself: the record's own `at`, the run's start,
    end and duration, and the mtime of the report file. Everything else -- the test counts, the
    provenance stamps, the coverage block, the LOC block, the freshness verdict, the origin, the
    run's command and born reports -- must be equal, and IS what makes the two calls one call."""
    out = json.loads(json.dumps(rec))
    for k in ("at", "started_at", "ended_at", "wall_ms"):
        out.pop(k, None)
    for rep in ((out.get("tests") or {}).get("reports") or []):
        rep.pop("mtime_ns", None)
        rep.pop("mtime", None)
    return out


if json.dumps(strip_clocks(snap_a), sort_keys=True) != \
        json.dumps(strip_clocks(snap_b), sort_keys=True):
    ok = False
# the fixture ledger carries its own recorded run (TR-1); the keypress adds exactly one
runs_a, runs_b = led_a.get("test_runs") or [], led_b.get("test_runs") or []
if len(runs_a) != 2 or len(runs_b) != 2 or runs_a[-1].get("status") != "PASSED":
    ok = False
elif json.dumps(strip_clocks(runs_a[-1]), sort_keys=True) != \
        json.dumps(strip_clocks(runs_b[-1]), sort_keys=True):
    ok = False
if ((snap_a.get("tests") or {}).get("provenance") or {}).get("status") != "attested":
    ok = False
step_a, step_b = dict(led_a["steps"][-1]), dict(led_b["steps"][-1])
step_a.pop("at", None)
step_b.pop("at", None)
if step_a != step_b or step_a.get("kind") != "snapshot" or step_a.get("via") != "test-run":
    ok = False
res["AC-T-28"] = bool(ok)

# --- AC-T-29: the structural half plus the read-only pane. Three engine spawns exist in this
# module and no more, each reached from exactly ONE call site with no loop above it -- the
# same proof AC-T-15 makes for the verdict, extended to the two ADR-037 boundaries. And the
# 'd' pane is pinned by golden frames, including the case that matters most: no recorded run
# renders as "no run recorded", never as a clean board.
src = io.open(TUI, encoding="utf-8").read()
tree = ast.parse(src)


def calls_to(node, name):
    return [c for c in ast.walk(node)
            if isinstance(c, ast.Call)
            and (getattr(c.func, "attr", None) or getattr(c.func, "id", None)) == name]


ok = True
for _name in ("_curate_call", "_test_run_call", "run_rerun"):
    if len(calls_to(tree, _name)) != 1:
        ok = False                 # one call site each: curate, the witnessed run
for nd in ast.walk(tree):
    if isinstance(nd, (ast.For, ast.While, ast.AsyncFor)):
        for _name in ("_curate_call", "_test_run_call", "run_rerun"):
            if calls_to(nd, _name):
                ok = False         # and none of them under a loop
if src.count(chr(34) + "test-run" + chr(34)) != 1:
    ok = False                     # exactly ONE place builds a test-run call
if src.count(chr(34) + "snapshot" + chr(34)) != 0:
    ok = False                     # and the TUI no longer ingests by path (ADR-055)
# ...and the claim itself is counted, not just its named halves. The module spawns THREE
# times since 2.10.0 (it was four: the human's command and the snapshot became one test-run):
# the two ADR-037/033 boundaries above plus the ONE read-only top --json read in
# load_state (ADR-032). The docs used to say "three spawns exist in uscha_top.py" full stop,
# which anyone grepping the module could falsify in one command (1.91.0 blind review) -- so the
# sentence now counts from the read boundary and the suite pins the total. A FOURTH inlined
# spawn goes red here whichever side of the boundary it lands on.
_spawn_sites = [c for c in ast.walk(tree)
                if isinstance(c, ast.Call)
                and getattr(c.func, "attr", None) in ("run", "Popen", "call")
                and getattr(getattr(c.func, "value", None), "id", None) == "subprocess"]
if len(_spawn_sites) != 3:
    ok = False                     # two beyond the read boundary, plus the boundary itself
# the pane: byte-identical against its golden frames, and no escape on the plain path
st_drift = json.load(io.open(os.path.join(FIX, "state", "state-drift.json"),
                             encoding="utf-8"))
for c, r_ in ((100, 32), (80, 24)):
    p = os.path.join(GOLD, "drift-%dx%d.golden.txt" % (c, r_))
    g = io.open(p, encoding="utf-8").read().split("\n")[:-1]
    frame = uscha_top.render(st_drift, (c, r_), sel=0, plain=True, mode="diff")
    if frame != g or len(frame) != r_ or max(len(ln) for ln in frame) > c:
        ok = False
    if [ln for ln in frame if chr(27) in ln or chr(0) in ln]:
        ok = False
# what the pane says it measured is what the engine recorded, and only the stale docs travel
sd = st_drift.get("spec_diff") or {}
if sd.get("source") != "spec-drift" or sd.get("advisory") is not True:
    ok = False
if len(sd.get("stale") or []) != 2 or sd.get("docs_total") != 4:
    ok = False
if [s.get("doc") for s in sd["stale"]] != ["SPEC.md", "docs/adr/ADR-001-money-rounding.md"]:
    ok = False                     # worst lag first
wide = uscha_top.render(st_drift, (100, 32), sel=0, plain=True, mode="diff")
if not any("2 of 4 doc(s) stale" in ln for ln in wide):
    ok = False
if not any("SPEC.md" in ln and "src/app.py" in ln and "1 of 3" in ln for ln in wide):
    ok = False                     # one newer file shown, with the cardinality beside it
# the DIFF pane measures itself in COLUMNS, not codepoints (1.91.0 blind review): _fit_tail used
# len() and slicing, and the rows were padded with str.ljust, so a CJK path drew two columns per
# codepoint and walked the LAG column off its position. The committed drift fixture is ASCII (its
# goldens are unmoved by the fix), so the wide case is spliced onto a COPY here.
_cjk = chr(0x6587) + chr(0x66F8) + chr(0x5316)          # three East Asian Wide characters
st_cjk = json.loads(json.dumps(st_drift))
st_cjk["spec_diff"]["stale"].append(
    {"doc": "docs/" + _cjk * 12 + "/SPEC-" + _cjk * 8 + ".md",
     "lag_days": 7.5,
     "code_ref": "src/" + _cjk * 20 + "/" + _cjk * 10 + ".py",
     "newer_files_total": 1})   # 1, so no "(1 of N)" suffix re-fits the ref from the LEFT
for _c, _r in ((100, 32), (80, 24), (61, 20)):
    _frame = uscha_top.render(st_cjk, (_c, _r), sel=0, plain=True, mode="diff")
    if len(_frame) != _r:
        ok = False
    if max(uscha_top._dw(ln) for ln in _frame) > _c:
        ok = False                 # DISPLAY width, the whole point -- len() passes here anyway
    _dw_, _lw_, _cw_ = uscha_top._diff_widths(_c)
    _k = 2 + _dw_ + 2 + _lw_       # gutter + DOC + separator + LAG, in columns
    _rows = [ln for ln in _frame if ln.startswith("  ") and ln.strip()
             and uscha_top._dw(ln) > _k + 2]
    for _ln in _rows:
        _head = uscha_top._cut(_ln, _k)
        if uscha_top._dw(_head) != _k or not _ln[len(_head):].startswith("  "):
            ok = False             # the LAG column lands on the same cell in every row
        if _head != _head.rstrip():
            ok = False             # ...and the lag ENDS on it: a doc field padded by
            # codepoints puts its own spare spaces where the number belongs, so the whole
            # row after it walks. Trailing blanks in the head is exactly that walk.
    if len(_rows) < 4:
        ok = False                 # header + three stale rows: a check that measured nothing
    # the CJK row is the last one, and its code_ref is the one _fit_tail governs: the promise
    # is that the END of the path survives (cut at the front shows the file that moved; cut at
    # the back shows a directory). Measured in codepoints the tail overflows, the frame-wide
    # _fit then chops it from the RIGHT, and the file name is what is lost.
    if not _rows[-1].rstrip().endswith(".py"):
        ok = False

# the empty case: no record -> it SAYS there is no record and names the command that makes one
s_null = json.loads(json.dumps(st_drift))
s_null.pop("spec_diff", None)
null_frame = uscha_top.render(s_null, (100, 32), sel=0, plain=True, mode="diff")
if not any("no spec-drift run recorded" in ln for ln in null_frame):
    ok = False
if not any("spec-drift --repo backend-api" in ln for ln in null_frame):
    ok = False
if any("stale" in ln and "doc(s)" in ln for ln in null_frame):
    ok = False                     # never a clean board where nobody measured (INV-TOP-05)
if len(null_frame) != 32:
    ok = False
# and the engine emits that null itself: a ledger with no spec-drift record carries no block
if top(d25).get("spec_diff") is not None:
    ok = False
res["AC-T-29"] = bool(ok)

# --- the ENGINE half of _top_spec_diff, on a record that is NOT the null case. Until now only
# "no record -> null" was measured, so three mutations lived: dropping the SPEC_STALE filter,
# dropping the worst-lag-first sort, and flipping advisory. A hostile record is spliced into a
# copied ledger and read back through the real top --json -- the engine, not the renderer.
okE = True
d29 = fixture_copy("specdiff")
_lp = os.path.join(d29, "QA-LEDGER.json")
_led = json.load(io.open(_lp, encoding="utf-8"))
_led.pop("integrity", None)        # a deliberate external edit; the engine refuses a stale sum
_led["spec_drift"] = {
    "at": "2026-08-18T09:00:00Z", "repo": "backend-api", "max_lag_days": 30,
    "results": [
        # a stale doc whose newer_files keeps RECORD order: code_ref is "a newer file", never
        # the newest one, so the engine must not sort or pick inside the list
        {"file": "docs/adr/ADR-002.md", "verdict": "SPEC_STALE", "lag_days_actual": 12.5,
         "newer_files": ["src/b.py", "src/a.py"], "newer_files_total": 2,
         "spec_committed_at": "2026-01-01T00:00:00Z",
         "newest_governed_at": "2026-01-13T12:00:00Z"},
        # same lag as the row above: the DOC NAME is the tie-break, which is what makes the
        # order deterministic enough for a golden frame to be an oracle
        {"file": "docs/adr/ADR-001.md", "verdict": "SPEC_STALE", "lag_days_actual": 12.5,
         "newer_files": ["src/z.py"], "newer_files_total": 1},
        # the worst lag, LAST in the record: it must come out first
        {"file": "SPEC.md", "verdict": "SPEC_STALE", "lag_days_actual": 40,
         "newer_files": "nope", "newer_files_total": "lots"},
        # SPEC_STALE with no lag recorded: sorts as 0, never raises
        {"file": "docs/adr/ADR-003.md", "verdict": "SPEC_STALE", "lag_days_actual": None,
         "newer_files": ["src/c.py"], "newer_files_total": 1},
        # NOT stale, and carrying the biggest lag in the record on purpose: if the verdict
        # filter is dropped this row is what lands at the top of the pane
        {"file": "README.md", "verdict": "CLEAN", "lag_days_actual": 99,
         "newer_files": ["src/x.py"], "newer_files_total": 1},
        {"file": "docs/GOVERNANCE.md", "verdict": "UNMAPPED"},
        "a hand edit left a string in results",      # junk: counted by nobody, crashes nothing
    ]}
io.open(_lp, "w", encoding="utf-8").write(json.dumps(_led))
sdE = top(d29).get("spec_diff") or {}
if sdE.get("advisory") is not True or sdE.get("source") != "spec-drift":
    okE = False                    # ADR-005: this record never gates, and it says where it came
if sdE.get("measured_at") != "2026-08-18T09:00:00Z" or sdE.get("repo") != "backend-api":
    okE = False
if sdE.get("max_lag_days") != 30:
    okE = False
if sdE.get("docs_total") != 6:
    okE = False                    # the six DICT rows; the junk string is not a document
_stale = sdE.get("stale") or []
if [x.get("doc") for x in _stale] != ["SPEC.md", "docs/adr/ADR-001.md",
                                      "docs/adr/ADR-002.md", "docs/adr/ADR-003.md"]:
    okE = False                    # only SPEC_STALE, worst lag first, doc name as tie-break
_by = dict((x.get("doc"), x) for x in _stale)
if _by.get("SPEC.md", {}).get("code_ref") is not None:
    okE = False                    # newer_files was a STRING: a string is iterable, and the
if _by.get("SPEC.md", {}).get("newer_files_total") != 0:
    okE = False                    # old code walked its characters and named n as the file
if _by.get("docs/adr/ADR-002.md", {}).get("code_ref") != "src/b.py":
    okE = False                    # record order kept, not re-sorted
if _by.get("docs/adr/ADR-002.md", {}).get("newer_files_total") != 2:
    okE = False
if _by.get("docs/adr/ADR-002.md", {}).get("spec_committed_at") != "2026-01-01T00:00:00Z":
    okE = False
if _by.get("docs/adr/ADR-003.md", {}).get("lag_days") is not None:
    okE = False
res["reg-top-spec-diff-filters-sorts-and-guards"] = bool(okE)
ok = True
# the keymap: 'd' enters and leaves, and the pane writes nothing from any key
if uscha_top.dispatch_mode("d", "board", 3, 8) != ("diff", 0, False, False, None):
    ok = False
for _key in ("t", chr(27), "d"):
    if uscha_top.dispatch_mode(_key, "diff", 0, 0) != ("board", 0, False, False, None):
        ok = False
if uscha_top.dispatch_mode("r", "diff", 0, 0)[3] is not True:
    ok = False
if uscha_top.dispatch_mode("q", "diff", 0, 0)[2] is not True:
    ok = False
for _key in ("p", "f", "u", "v", "o"):
    if uscha_top.dispatch_mode(_key, "diff", 0, 3)[4] is not None:
        ok = False
# the board's hint no longer labels either key as future -- a hint that calls a live key
# "phase 2" is the same stale claim the frames exist to catch
board = uscha_top.render(st_drift, (100, 32), sel=0, plain=True)
if "[d]iff" not in board[-1] or "[o] rerun" not in board[-1] or "phase 2" in board[-1]:
    ok = False
res["AC-T-29"] = bool(res.get("AC-T-29", True) and ok)

sidecar(kit, ".top-cases.json", res, merge=True)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
