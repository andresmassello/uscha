import glob, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, time
kit = os.path.abspath(sys.argv[1])
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
NL = chr(10)
PY = sys.executable
TMPS = []
res, why = {}, {}
REPO = "backend-api"

# ADR-076 (AC-KL-01): the cost of this block is COUNTED, not timed -- every subprocess.run whose argv names qa_ledger.py (this block's
# own calls and those of _harness / _witness, which go through the same attribute), written next to the verdicts for T232 to read.
# The count at 2.28.2 was 531; a wall clock moves 29 to 35+ minutes between runs of the same content, a count does not.
ENGINE_CALLS = [0]
_real_run = subprocess.run


def _counting_run(*a, **k):
    argv = a[0] if a else k.get("args")
    if isinstance(argv, (list, tuple)) and any(os.path.basename(str(x)) == "qa_ledger.py" for x in list(argv)[:3]):
        ENGINE_CALLS[0] += 1
    return _real_run(*a, **k)


subprocess.run = _counting_run

# Stand-in analyzer: writes a known report where its argument says, exits as told, sleeps, or does nothing. It lives OUTSIDE
# the fixture repo, so the repo's tree is only what the case makes it.
ANALYZER = NL.join([
    "import os, sys, time",
    "mode = sys.argv[1]",
    "log = os.environ.get('SR_LOG')",
    "if log:",
    "    with open(log, 'a') as fh:",
    "        fh.write(' '.join(sys.argv[1:]) + chr(10))",
    "def put(path, body):",
    "    d = os.path.dirname(path)",
    "    if d:",
    "        os.makedirs(d, exist_ok=True)",
    "    with open(path, 'w') as fh:",
    "        fh.write(body)",
    "if mode == 'spotbugs':",
    "    n = int(sys.argv[2])",
    "    path = sys.argv[3] if len(sys.argv) > 3 else 'target/spotbugsXml.xml'",
    "    bugs = ''.join('<BugInstance type=\"NP_NULL_%d\" priority=\"1\" category=\"CORRECTNESS\">'",
    "                   '<SourceLine classname=\"a.App\" sourcepath=\"a/App.java\" start=\"%d\"/></BugInstance>' % (i, 10 + i)",
    "                   for i in range(n))",
    "    put(path, '<BugCollection version=\"4.8\">' + bugs + '</BugCollection>')",
    "elif mode == 'ruff':",
    "    n = int(sys.argv[2])",
    "    put('reports/ruff.json', '[' + ','.join('{\"code\":\"S101\",\"filename\":\"src/m.py\",\"location\":{\"row\":%d}}' % (i + 1) for i in range(n)) + ']')",
    "elif mode == 'exit':",
    "    print('boom-' + sys.argv[2])",
    "    sys.exit(int(sys.argv[2]))",
    "elif mode == 'empty':",
    "    put(sys.argv[2], '')",
    "elif mode == 'emptyfail':",
    "    put(sys.argv[2], '')",
    "    print('boom-empty')",
    "    sys.exit(3)",
    "elif mode == 'put':",
    "    put(sys.argv[2], sys.argv[3])",
    "    sys.exit(int(sys.argv[4]))",
    "elif mode == 'once':",
    "    marker = sys.argv[2]",
    "    if os.path.exists(marker):",
    "        print('boom-once')",
    "        sys.exit(3)",
    "    put(marker, 'x')",
    "    n = int(sys.argv[3])",
    "    put('reports/ruff.json', '[' + ','.join('{\"code\":\"S101\",\"filename\":\"src/m.py\",\"location\":{\"row\":%d}}' % (i + 1) for i in range(n)) + ']')",
    "elif mode == 'once0':",
    "    marker = sys.argv[2]",
    "    if os.path.exists(marker):",
    "        print('quiet-once0')",
    "        sys.exit(0)",
    "    put(marker, 'x')",
    "    n = int(sys.argv[3])",
    "    put('reports/ruff.json', '[' + ','.join('{\"code\":\"S101\",\"filename\":\"src/m.py\",\"location\":{\"row\":%d}}' % (i + 1) for i in range(n)) + ']')",
    "elif mode == 'putbytes':",
    "    put_b = bytes.fromhex(sys.argv[3])",
    "    d = os.path.dirname(sys.argv[2])",
    "    if d:",
    "        os.makedirs(d, exist_ok=True)",
    "    with open(sys.argv[2], 'wb') as fh:",
    "        fh.write(put_b)",
    "    sys.exit(int(sys.argv[4]))",
    "elif mode == 'rm':",
    "    os.remove(sys.argv[2])",
    "elif mode == 'ctl':",
    "    import subprocess",
    "    rc = 0",
    "    for ln in open(sys.argv[2]).read().split(chr(10)):",
    "        if ln.strip():",
    "            rc = subprocess.call([sys.executable, __file__] + ln.strip().split('|')) or rc",
    "    sys.exit(rc)",
    "elif mode == 'sleep':",
    "    time.sleep(float(sys.argv[2]))",
    "elif mode == 'echo':",
    "    put('argv-seen.txt', ' '.join(sys.argv[2:]))",
    "    print(' '.join(sys.argv[2:]))",
    ""])
SPOTBUGS_XML = ('<BugCollection version="4.8"><BugInstance type="NP_NULL_0" priority="1" category="CORRECTNESS">'
                '<SourceLine classname="a.App" sourcepath="a/App.java" start="10"/></BugInstance></BugCollection>')


def tmp():
    d = tempfile.mkdtemp(prefix="uscha-sr-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def git(d, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"] + list(a),
                          cwd=d, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


_AN = []


def analyzer():
    if not _AN:
        d = tmp()
        write(os.path.join(d, "an.py"), ANALYZER)
        _AN.append(os.path.join(d, "an.py"))
    return _AN[0]


def A(*args):
    """one argv entry running the stand-in analyzer"""
    return [PY, analyzer()] + [str(x) for x in args]


def MYPY_OK():
    """a clean mypy report as mypy writes it: its summary line (amendment: a mypy report with no finding and no summary is not evidence)"""
    return A("put", "reports/mypy.txt", "Success: no issues found in 1 source file", 0)


def cfg_of(commands=None, reports=None, rtype="maven", extra_repos=()):
    entry = {"name": REPO, "path": ".", "type": rtype}
    if commands is not None:
        entry["static_commands"] = commands
    if reports is not None:
        entry["static_reports"] = reports
    return {"version": "1.0.0", "project": REPO, "defaults": {}, "repos": [entry] + list(extra_repos),
            "integration": {"enabled": False}}


_TEMPLATES = {}


def templated(fn):
    """ADR-076: a fixture is built by `init` (and, for completed_repo, a test-run and a floor pass) -- 111 of this block's 531 engine
    invocations at 2.28.2 were that, for about 60 distinct declarations. The first call with a given argument list builds it; every later
    call gets a copy of the built tree (git repository included, nothing in it names its own path), so a case still mutates a tree of its
    own. The builder runs exactly as before, only once per declaration."""
    def wrapper(*a, **k):
        key = fn.__name__ + json.dumps([a, sorted(k.items())], sort_keys=True, default=str)
        if key not in _TEMPLATES:
            built = fn(*a, **k)
            tpl = tmp()
            shutil.rmtree(tpl)
            shutil.copytree(built, tpl)
            _TEMPLATES[key] = tpl
            return built
        d = tmp()
        shutil.rmtree(d)
        shutil.copytree(_TEMPLATES[key], d)
        return d
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


def _write_decl(d, doc, ignore_cfg):
    """swap the declaration of a built fixture: the engine reads the live config first, so nothing else in the tree or the ledger moves
    (the case that needs the FROZEN copy builds with frozen=True); a tracked config is folded into the one fixture commit"""
    write(os.path.join(d, "uscha.config.json"), json.dumps(doc) + NL)
    if not ignore_cfg:
        git(d, "add", "-A")
        git(d, "commit", "-q", "--amend", "--no-edit")


@templated
def _base_fixture(rtype, ignore_cfg, decl=None):
    d = tmp()
    git(d, "init", "-q")
    if ignore_cfg:
        write(os.path.join(d, ".gitignore"), "uscha.config.json" + NL)
    write(os.path.join(d, "pom.xml"), "<project/>" + NL)
    write(os.path.join(d, "src", "main", "java", "App.java"), "class App {}" + NL)
    write(os.path.join(d, "uscha.config.json"), json.dumps(decl or cfg_of(None, None, rtype)) + NL)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "fixture")
    r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    assert r.returncode == 0, r.stdout + r.stderr
    return d


@templated
def fixture(commands=None, reports=None, rtype="maven", ignore_cfg=False, frozen=False):
    """a real git repo with a commit (a tree stamp needs a HEAD), a config and an initialised ledger; `ignore_cfg` keeps the
    config out of git, so swapping the declaration between runs leaves no mark on the code stamps. The ledger is initialised once per
    (type, ignore_cfg) over an empty declaration and each fixture swaps its own declaration in (ADR-076); `frozen=True` runs `init` over
    the declaration itself, for the one case that reads the copy a ledger froze"""
    if frozen:
        return _base_fixture(rtype, ignore_cfg, cfg_of(commands, reports, rtype))
    d = _base_fixture(rtype, ignore_cfg)
    if commands is not None or reports is not None:
        _write_decl(d, cfg_of(commands, reports, rtype), ignore_cfg)
    return d


_READS = {}


def _tree_key(d):
    """every byte of the tree (git included) bar the profile log, which every engine call appends to"""
    h = hashlib.sha256()
    for top, dirs, files in os.walk(d):
        dirs.sort()
        for f in sorted(files):
            path = os.path.join(top, f)
            rel = os.path.relpath(path, d).replace(os.sep, "/")
            if rel == ".uscha/profile.jsonl":
                continue
            h.update(rel.encode("utf-8") + b"\x00")
            try:
                with open(path, "rb") as fh:
                    h.update(fh.read())
            except OSError:
                h.update(b"?")
    return h.hexdigest()


def read_engine(d, *argv):
    """a READ verb (readiness, phase, check-terminado) over a tree that an earlier call already read byte for byte: its answer is the
    same, so it is kept (ADR-076). Only an answer whose call left the tree as it found it is kept: a verb that wrote something is run
    again every time, exactly as before."""
    before = _tree_key(d)
    key = (before, argv)
    if key in _READS:
        return _READS[key]
    r = run_engine(ENG, d, *argv)
    if _tree_key(d) == before:
        _READS[key] = r
    return r


def sr(d, *extra):
    return run_engine(ENG, d, "static-run", "--ledger", "QA-LEDGER.json", "--repo", REPO, *extra)


@templated
def ran(maker, *a, **k):
    """`maker(...)` followed by its first `static-run`, whose result the caller does not read: the tree after that run is the same every
    time the same declaration is asked for, so it is made once and copied (ADR-076)"""
    d = maker(*a, **k)
    sr(d)
    return d


def ledger(d):
    return json.loads(read(os.path.join(d, "QA-LEDGER.json")))


def runs(d):
    return ledger(d).get("static_runs") or []


def lint_steps(d):
    return [s for s in ledger(d)["repos"][REPO]["iterations"] if s.get("category") == "static-gate"]


def readiness(d):
    r = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json", "--json")
    doc = json.loads(r.stdout[r.stdout.index("{"):])
    return doc, r


def facts(d):
    doc, _ = readiness(d)
    return doc["by_repo"][REPO]["facts"], doc["by_repo"][REPO]["dims"]


def sha_of(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).hexdigest()


def case01():
    """nothing declared -> UNMEASURED, exit 2, nothing recorded"""
    d = fixture()
    r = sr(d)
    led = ledger(d)
    p = []
    if r.returncode != 2:
        p.append("exit %r" % r.returncode)
    if "static-run" not in r.stdout or "UNMEASURED" not in r.stdout:
        p.append("no UNMEASURED line: %r" % r.stdout[:120])
    if led.get("static_runs"):
        p.append("a static run was recorded")
    if lint_steps(d):
        p.append("a static-gate step was recorded")
    return not p, "; ".join(p) or "exit 2, UNMEASURED named, no static run and no step recorded"


def case02():
    """every command runs in order whatever the earlier ones exit; the exit codes are recorded"""
    log = os.path.join(tmp(), "order.log")
    os.environ["SR_LOG"] = log
    try:
        d = fixture([A("exit", 3), A("spotbugs", 1), A("exit", 5)])
        r = sr(d)
    finally:
        del os.environ["SR_LOG"]
    p = []
    seen = read(log).splitlines() if os.path.isfile(log) else []
    if [x for x in seen if x] != ["exit 3", "spotbugs 1", "exit 5"]:
        p.append("commands ran as %r" % (seen,))
    rec = (runs(d) or [{}])[-1]
    codes = [c.get("exit_code") for c in rec.get("commands") or []]
    if codes != [3, 0, 5]:
        p.append("exit codes recorded %r" % (codes,))
    if r.returncode != 0 or rec.get("status") != "COMPLETED":
        p.append("exit %r status %r" % (r.returncode, rec.get("status")))
    return not p, "; ".join(p) or "three commands ran in order, exit codes 3/0/5 recorded, the born report made the run COMPLETED"


def case03():
    """a report that was there before and that the run did not touch is not born, not ingested"""
    d = fixture([A("noop")])
    write(os.path.join(d, "target", "spotbugsXml.xml"), SPOTBUGS_XML)
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    p = []
    if r.returncode != 2 or "NO_REPORT" not in r.stdout:
        p.append("exit %r, stdout %r" % (r.returncode, r.stdout[-120:]))
    if rec.get("status") != "NO_REPORT":
        p.append("status %r" % (rec.get("status"),))
    if lint_steps(d):
        p.append("the pre-written report was ingested")
    if rec.get("reports"):
        p.append("the run claims reports %r" % (rec.get("reports"),))
    return not p, "; ".join(p) or "NO_REPORT, exit 2, the pre-written spotbugsXml.xml ingested nowhere"


def case04():
    """a born report -> a step linked to its run, and a run record with everything the ADR lists"""
    d = fixture([A("spotbugs", 2)])
    r = sr(d)
    led = ledger(d)
    rec = (led.get("static_runs") or [{}])[-1]
    steps = lint_steps(d)
    head = git(d, "rev-parse", "HEAD").stdout.strip()
    p = []
    if r.returncode != 0:
        p.append("exit %r %r" % (r.returncode, (r.stdout + r.stderr)[-160:]))
    if rec.get("id") != "SR-1" or rec.get("repo") != REPO:
        p.append("record id/repo %r/%r" % (rec.get("id"), rec.get("repo")))
    if not steps or any(s.get("run_id") != "SR-1" for s in steps):
        p.append("steps not linked: %r" % ([s.get("run_id") for s in steps],))
    if rec.get("commit") != head or not isinstance(rec.get("tree"), dict) or rec["tree"].get("commit") != head:
        p.append("commit/tree not the HEAD it ran at")
    cmds = rec.get("commands") or []
    if len(cmds) != 1 or cmds[0].get("exit_code") != 0 or rec.get("command_origin") != "live-config":
        p.append("commands/origin %r %r" % (cmds, rec.get("command_origin")))
    if not isinstance(rec.get("wall_ms"), int) or not rec.get("shell") or not rec.get("platform") or "dirty" not in rec:
        p.append("wall_ms/shell/platform/dirty missing")
    reps = rec.get("reports") or []
    want = sha_of(os.path.join(d, "target", "spotbugsXml.xml"))
    if len(reps) != 1 or reps[0].get("path") != "target/spotbugsXml.xml" or reps[0].get("sha256") != want:
        p.append("reports %r (sha %s)" % (reps, want[:8]))
    dj = fixture([A("spotbugs", 1)])                  # IM2-10: the --json output is the run record
    rj = sr(dj, "--json")
    try:
        doc = json.loads(rj.stdout[rj.stdout.index("{"):])
    except ValueError:
        doc = {}
    for key in ("id", "status", "reports", "missing", "unchanged"):
        if key not in doc:
            p.append("--json output lacks %r" % key)
    return not p, "; ".join(p) or "SR-1 carries commit, tree, command + origin + exit code, wall_ms and the born report with its sha256; the step is linked; --json prints the record"


def case05():
    """findings in a born report are COMPLETED and exit 0"""
    d = fixture([A("spotbugs", 3)])
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    steps = lint_steps(d)
    gated = sum(s.get("gated_reported") or 0 for s in steps)
    p = []
    if r.returncode != 0 or rec.get("status") != "COMPLETED":
        p.append("exit %r status %r" % (r.returncode, rec.get("status")))
    if gated < 1:
        p.append("no gated finding reached the ledger (%r)" % (gated,))
    dr = fixture([A("put", "target/spotbugsXml.xml", "<BugCollection", 0)])     # IM2-10: a born report the parser refuses
    rr = sr(dr)
    if rr.returncode != 2 or runs(dr) or lint_steps(dr):
        p.append("a refused born report: exit %r runs %d steps %d" % (rr.returncode, len(runs(dr)), len(lint_steps(dr))))
    if "spotbugsXml.xml" not in rr.stdout + rr.stderr or "nothing was recorded" not in rr.stderr:
        p.append("the refusal does not name the file / say nothing was recorded: %r" % ((rr.stdout + rr.stderr)[-200:],))
    return not p, "; ".join(p) or "3 gated findings, status COMPLETED, exit 0; a report the parser refuses records nothing, exit 2, the file named"


def case06():
    """a command that times out, and one that cannot start: exit 1, TIMEOUT / FAILED, with the output tail"""
    d = fixture([A("sleep", 30)])
    r = sr(d, "--timeout", "2")
    rec = (runs(d) or [{}])[-1]
    p = []
    if r.returncode != 1 or rec.get("status") != "TIMEOUT":
        p.append("timeout: exit %r status %r" % (r.returncode, rec.get("status")))
    d2 = fixture([["uscha-no-such-analyzer-xyz", "--go"]])
    r2 = sr(d2)
    rec2 = (runs(d2) or [{}])[-1]
    tail = " ".join(str(c.get("output_tail") or "") for c in rec2.get("missing") or []) + str(rec2.get("output_tail") or "")
    if r2.returncode != 1 or rec2.get("status") != "FAILED":
        p.append("cannot start: exit %r status %r" % (r2.returncode, rec2.get("status")))
    if "cannot start" not in tail:
        p.append("no output_tail for the command that could not start: %r" % (tail[:80],))
    d3 = fixture([A("spotbugs", 1), A("sleep", 30)])       # IM2-10: the first command wrote a report, the second timed out
    r3 = sr(d3, "--timeout", "4")
    rec3 = (runs(d3) or [{}])[-1]
    if r3.returncode != 1 or rec3.get("status") != "TIMEOUT" or lint_steps(d3):
        p.append("a TIMEOUT run kept its born report: exit %r status %r steps %d" % (r3.returncode, rec3.get("status"), len(lint_steps(d3))))
    if lint_steps(d) or lint_steps(d2):
        p.append("a step was written by a run that did not complete")
    return not p, "; ".join(p) or "TIMEOUT and FAILED both exit 1, the tail names the cause, no step written (a timed-out run ingests none of its born reports)"


def case07():
    """a failing command that leaves no report is named in `missing` with its tail; the other command's report is ingested"""
    d = fixture([A("exit", 2), A("spotbugs", 1)])
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    miss = rec.get("missing") or []
    p = []
    if r.returncode != 0 or rec.get("status") != "COMPLETED":
        p.append("exit %r status %r" % (r.returncode, rec.get("status")))
    if len(miss) != 1 or miss[0].get("exit_code") != 2 or "boom-2" not in str(miss[0].get("output_tail")):
        p.append("missing %r" % (miss,))
    if not lint_steps(d):
        p.append("the born report of the second command was not ingested")
    return not p, "; ".join(p) or "the failing command is in `missing` with its tail; the other report is ingested"


def case08():
    """a step written by ingest-gate has no run link: shown as unwitnessed, static reads UNMEASURED"""
    d = fixture([A("noop")])
    write(os.path.join(d, "target", "spotbugsXml.xml"), SPOTBUGS_XML)
    i = run_engine(ENG, d, "ingest-gate", "--ledger", "QA-LEDGER.json", "--repo", REPO, "--iteration", "1")
    steps = lint_steps(d)
    f, dims = facts(d)
    doc, rr = readiness(d)
    txt = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    p = []
    if i.returncode != 0 or not steps or any(s.get("run_id") for s in steps):
        p.append("ingest-gate: exit %r, run_id %r" % (i.returncode, [s.get("run_id") for s in steps]))
    if f.get("static_unmeasured") is not True or dims.get("static_gate") != 0.0:
        p.append("static is %r / dim %r" % (f.get("static_unmeasured"), dims.get("static_gate")))
    if not f.get("static_unwitnessed"):
        p.append("no static_unwitnessed in the facts")
    if "unwitnessed" not in txt:
        p.append("the text readiness does not say unwitnessed")
    # amended by ADR-073 amendment C: an unwitnessed record never counts as CLEAN, but its gated findings still block
    if f.get("gated_open") != 1 or not any(u.get("blocks") for u in f.get("static_unwitnessed") or []):
        p.append("an unwitnessed red record does not block: gated_open %r" % (f.get("gated_open"),))
    return not p, "; ".join(p) or "ingest-gate records do not count: static UNMEASURED, named unwitnessed in the facts and in the text"


def case09():
    """a source edit after the run makes it stale: static reads UNMEASURED again; committing the measured tree does not"""
    d = ran(fixture, [A("spotbugs", 1)])
    f1, _ = facts(d)
    write(os.path.join(d, "NOTES.md"), "docs are not source" + NL)
    f_doc, _ = facts(d)
    write(os.path.join(d, "src", "main", "java", "App.java"), "class App { int x; }" + NL)
    f2, _ = facts(d)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "the edit")
    f3, _ = facts(d)
    p = []
    if f1.get("static_unmeasured") is not False or not f1.get("gated_open"):
        p.append("fresh run: unmeasured=%r gated_open=%r" % (f1.get("static_unmeasured"), f1.get("gated_open")))
    if f_doc.get("static_unmeasured") is not False:
        p.append("an edit to prose made the run stale")
    if f2.get("static_unmeasured") is not True or not f2.get("static_stale"):
        p.append("after a source edit: unmeasured=%r stale=%r" % (f2.get("static_unmeasured"), f2.get("static_stale")))
    if f2.get("gated_open") != 1:           # amended by ADR-073 amendment C: a stale RED record keeps blocking until a new run
        p.append("a stale red run no longer blocks: gated_open %r" % (f2.get("gated_open"),))
    if f3.get("static_unmeasured") is not True:
        p.append("a new commit of other source read as current")
    return not p, "; ".join(p) or "current at the run, UNMEASURED+stale after the edit (its block on convergence lifts with it, as ADR-073 reads), prose does not stale it"


def both_static(d):
    """(readiness reads the run as current, the floor's own word for static, the repo's facts): one answer to both (ADR-083)"""
    r = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json", "--json", "--verbose")
    doc = json.loads(r.stdout[r.stdout.index("{"):])
    f = doc["by_repo"][REPO]["facts"]
    current = f.get("static_unmeasured") is False and not f.get("static_stale")
    return current, str(doc["completion"]["repos"][REPO]["floor"].get("static")), f


def case10():
    """the reports the run writes AND reads do not change the tree stamp it records; a report no parser read is code to both readers
    (ADR-083) until one more run has seen it"""
    d = fixture([A("spotbugs", 1), A("spotbugs", 1, "reports/spotbugsXml.xml")])
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    status = git(d, "status", "--porcelain", "-uall").stdout
    current, floor, f = both_static(d)
    p = []
    if r.returncode != 0:
        p.append("exit %r" % r.returncode)
    if "target/" not in status or "reports/" not in status:
        p.append("the run left no untracked report in the tree: %r" % (status,))
    if sorted(x.get("path") for x in rec.get("reports") or []) != ["reports/spotbugsXml.xml", "target/spotbugsXml.xml"]:
        p.append("precondition: the run did not read both reports: %r" % (rec.get("reports"),))
    if (rec.get("tree") or {}).get("src_dirty") != {}:
        p.append("the recorded tree carries dirty source %r" % ((rec.get("tree") or {}).get("src_dirty"),))
    if not current:
        p.append("readiness right after reads the run as not current: %r" % ({k: f.get(k) for k in ("static_unmeasured", "static_stale")},))
    if "invalidated" in floor:
        p.append("the floor reads the run as invalidated: %r" % (floor,))
    loose = fixture([A("spotbugs", 1), A("ruff", 1)])          # no parser of this repo type reads reports/ruff.json
    sr(loose)
    current, floor, _ = both_static(loose)
    if current or "reports/ruff.json" not in floor or "invalidated" not in floor:
        p.append("a report no parser read: readiness current=%r, floor %r (want both to refuse, naming it)" % (current, floor))
    sr(loose)
    current, floor, _ = both_static(loose)
    if not current or "invalidated" in floor:
        p.append("one more run did not settle it: readiness current=%r, floor %r" % (current, floor))
    return not p, "; ".join(p) or ("untracked target/ and reports/ files the run read leave it current; a report no parser read is stale for readiness "
                                   "and the floor alike, and one more run settles it")


def case11():
    """static_reports names a path outside the type globs and it is witnessed there; without it the globs apply"""
    cmd = [A("spotbugs", 1, "out/custom-sb.xml")]
    d = fixture(cmd, reports={"spotbugs": "out/custom-sb.xml"})
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    p = []
    if r.returncode != 0 or [x.get("path") for x in rec.get("reports") or []] != ["out/custom-sb.xml"]:
        p.append("with static_reports: exit %r reports %r" % (r.returncode, rec.get("reports")))
    if not lint_steps(d):
        p.append("no step from the overridden path")
    d2 = fixture(cmd)
    r2 = sr(d2)
    if r2.returncode != 2 or (runs(d2) or [{}])[-1].get("status") != "NO_REPORT":
        p.append("without static_reports the same command was not NO_REPORT: exit %r" % (r2.returncode,))
    return not p, "; ".join(p) or "the custom path is witnessed with static_reports; without it the same run is NO_REPORT"


def case12():
    """a string entry runs through a shell, an argv entry does not; live config first, then the frozen copy, origin recorded; a malformed value is refused with its key"""
    p = []
    shell_entry = '"%s" "%s" echo hello > shell-out.txt' % (PY, analyzer())
    d = fixture([shell_entry, A("echo", "hello", ">", "argv-out.txt"), A("spotbugs", 1)])
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    shells = [c.get("shell") for c in rec.get("commands") or []]
    if r.returncode != 0 or len(shells) != 3 or shells[0] not in ("sh", "cmd") or shells[1] != "argv":
        p.append("shells %r exit %r" % (shells, r.returncode))
    if not os.path.isfile(os.path.join(d, "shell-out.txt")):
        p.append("the string entry did not go through a shell (no redirect)")
    if os.path.isfile(os.path.join(d, "argv-out.txt")) or ">" not in read(os.path.join(d, "argv-seen.txt")):
        p.append("the argv entry went through a shell")
    if rec.get("command_origin") != "live-config":
        p.append("origin %r (live config present)" % (rec.get("command_origin"),))
    # the live file wins over the frozen copy; with the live file gone the frozen copy runs
    d2 = fixture([A("spotbugs", 1)], frozen=True)
    write(os.path.join(d2, "uscha.config.json"), json.dumps(cfg_of([A("spotbugs", 2)])) + NL)
    sr(d2)
    live = (runs(d2) or [{}])[-1]
    n_live = sum(s.get("reported") or 0 for s in lint_steps(d2))
    os.remove(os.path.join(d2, "uscha.config.json"))
    sr(d2)
    frozen = (runs(d2) or [{}, {}])[-1]
    n_frozen = [s.get("reported") for s in lint_steps(d2)][-1:] or [None]
    if live.get("command_origin") != "live-config" or n_live != 2:
        p.append("live: origin %r findings %r" % (live.get("command_origin"), n_live))
    if frozen.get("command_origin") != "frozen" or n_frozen != [1]:
        p.append("frozen: origin %r findings %r" % (frozen.get("command_origin"), n_frozen))
    # a malformed declaration is refused, the key named, at init and in the live read
    for bad in ("mvn compile", [], [""], [["ok"], 3]):
        d3 = tmp()
        write(os.path.join(d3, "uscha.config.json"), json.dumps(cfg_of(bad)) + NL)
        ri = run_engine(ENG, d3, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
        if ri.returncode == 0 or "static_commands" not in ri.stdout + ri.stderr:
            p.append("init accepted/ did not name static_commands for %r" % (bad,))
    d4 = fixture([A("spotbugs", 1)])
    write(os.path.join(d4, "uscha.config.json"), json.dumps(cfg_of([A("spotbugs", 1)], reports={"spotbugs": ""})) + NL)
    r4 = sr(d4)
    if r4.returncode == 0 or "static_reports" not in r4.stdout + r4.stderr or runs(d4):
        p.append("a malformed live static_reports was not refused by name: exit %r" % (r4.returncode,))
    return not p, "; ".join(p) or "string=shell, argv=none; live then frozen with the origin recorded; malformed keys refused by name"


def case13():
    """doctor names every lint-capable repo with no static_commands in ONE warn row, and the exit code does not move"""
    other = [{"name": "web-ui", "path": ".", "type": "node"}, {"name": "mobile-app", "path": ".", "type": "flutter"},
             {"name": "scripts-lib", "path": ".", "type": "python", "static_commands": [A("noop")]}]
    d = tmp()
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg_of(None, extra_repos=other)) + NL)
    r = run_engine(ENG, d, "doctor", "--ledger", "QA-LEDGER.json")
    rows = [x for x in r.stdout.splitlines() if "static_commands" in x and "[ !]" in x]
    p = []
    if len(rows) != 1:
        p.append("%d warn rows name static_commands: %r" % (len(rows), rows))
    else:
        row = r.stdout[r.stdout.index(rows[0]):]
        row = row.split("[OK]")[0].split("[ X]")[0]
        for must in (REPO, "web-ui"):
            if must not in row:
                p.append("the row does not name %s" % must)
        for never in ("mobile-app", "scripts-lib"):
            if never in rows[0]:
                p.append("the row names %s" % never)
    d2 = tmp()
    full = [dict(x, static_commands=[A("noop")]) if x["type"] != "flutter" else x for x in other]
    ce = cfg_of([A("noop")], extra_repos=full)
    write(os.path.join(d2, "uscha.config.json"), json.dumps(ce) + NL)
    r2 = run_engine(ENG, d2, "doctor", "--ledger", "QA-LEDGER.json")
    if "static_commands" in r2.stdout:
        p.append("a fully declared config still gets the row")
    if r.returncode != r2.returncode:
        p.append("the exit code moved: %r vs %r" % (r.returncode, r2.returncode))
    return not p, "; ".join(p) or "one warn row names backend-api and web-ui; flutter and a declared repo are not named; exit code equal"


def case14():
    """the README documents static-run with the Maven and the Python example; the facts gate passes"""
    readme = os.path.join(root, "README.md")
    if not os.path.isfile(readme):
        return None, "README.md is not in this tree (an extracted kit): UNMEASURED"
    body = read(readme)
    p = []
    for needle in ("static-run", "static_commands", "spotbugs", "findsecbugs", "ruff", "mypy"):
        if needle not in body:
            p.append("README.md does not name " + needle)
    listed = os.path.join(root, "tools", "facts-gated-files.txt")
    if not os.path.isfile(listed):
        return None, "tools/facts-gated-files.txt is not in this tree: UNMEASURED"
    files = [os.path.join(root, x.strip()) for x in read(listed).splitlines() if x.strip() and not x.lstrip().startswith("#")]
    # `--check` is read-only: `--out` names the COMMITTED facts file it compares against a fresh derivation (an absent one is
    # drift), so it must be the repo's own SYSTEM-FACTS.json, never an empty temp path -- the case never writes the repo
    g = subprocess.run([sys.executable, ENG, "facts", "--check"] + files + ["--out", os.path.join(root, "SYSTEM-FACTS.json")],
                       cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if g.returncode != 0:
        p.append("facts --check exit %r: %s" % (g.returncode, g.stdout[-200:].replace(NL, " ")))
    return not p, "; ".join(p[:3]) or "README documents both examples; facts --check passes"


def _py_decl(commands):
    c = cfg_of(commands, rtype="python")
    c["defaults"] = {"test_command_python": [PY, "run_tests.py"]}
    return c


@templated
def _base_pyfixture(ignore_cfg, decl=None):
    d = tmp()
    git(d, "init", "-q")
    if ignore_cfg:
        write(os.path.join(d, ".gitignore"), "uscha.config.json" + NL)
    write(os.path.join(d, "src", "m.py"), "v = 1" + NL)
    write(os.path.join(d, "reports", "ruff.json"), "[]")
    write(os.path.join(d, "run_tests.py"), NL.join([
        "import os", "os.makedirs('reports', exist_ok=True)",
        "open('reports/junit.xml', 'w').write('<testsuite tests=\"1\" timestamp=\"2026-01-01T00:00:00\"><testcase name=\"t\"/></testsuite>')", ""]))
    write(os.path.join(d, "uscha.config.json"), json.dumps(decl or _py_decl(None)) + NL)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "fixture")
    r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    assert r.returncode == 0, r.stdout + r.stderr
    return d


@templated
def pyfixture(commands, runner=True, ignore_cfg=False):
    """a python repo with a committed report path (reports/ is evidence and is tracked), a test command that writes JUnit;
    `ignore_cfg` keeps uscha.config.json out of git, so swapping the declaration leaves no mark on the code stamps; the ledger is
    initialised once per `ignore_cfg` and each fixture swaps its declaration in (ADR-076, as `fixture`)"""
    d = _base_pyfixture(ignore_cfg)
    if commands is not None:
        _write_decl(d, _py_decl(commands), ignore_cfg)
    return d


def case15():
    """ADR-073 amendment A: the reports a static-run wrote are not code for the completion floor -- a tracked report it rewrites
    stales neither an earlier test-run nor an earlier review stamp; a later hand edit of that file IS code"""
    d = pyfixture([A("ruff", 2)])
    t = run_engine(ENG, d, "test-run", "--ledger", "QA-LEDGER.json", "--repo", REPO)
    sys.path.insert(0, os.path.join(kit, ".claude", "skills", "uscha-devloop"))
    import importlib
    eng = importlib.import_module("_qa_ledger_impl")
    cwd = os.getcwd()
    os.chdir(d)
    try:
        led0 = eng._load("QA-LEDGER.json")
        stamp = eng._qf_stamp(led0, "QA-LEDGER.json", REPO)          # what a review pass records
        r = sr(d)
        moved_after_run, prob = eng._qf_moved(eng._load("QA-LEDGER.json"), "QA-LEDGER.json", REPO, stamp, {})
        write(os.path.join(d, "reports", "ruff.json"), "[]" + NL + " ")
        moved_after_edit, _ = eng._qf_moved(eng._load("QA-LEDGER.json"), "QA-LEDGER.json", REPO, stamp, {})
    finally:
        os.chdir(cwd)
    p = []
    st_ = git(d, "status", "--porcelain").stdout
    if t.returncode != 0 or r.returncode != 0:
        p.append("test-run %r static-run %r" % (t.returncode, r.returncode))
    if "reports/ruff.json" not in st_:
        p.append("the run did not rewrite the tracked report: %r" % (st_,))
    if moved_after_run != [] or prob:
        p.append("static-run's reports read as a code change (%r, %r): a review stamp is staled" % (moved_after_run, prob))
    if "reports/ruff.json" not in (moved_after_edit or []):
        p.append("a hand edit of the report is not code: %r" % (moved_after_edit,))
    return not p, "; ".join(p) or "a tracked report rewritten by static-run leaves the floor stamp unmoved; editing it by hand moves it"


def case15b():
    """the same through `readiness`: the completion floor says tests green after the run, older after a hand edit of the report"""
    d = pyfixture([A("ruff", 2)])
    run_engine(ENG, d, "test-run", "--ledger", "QA-LEDGER.json", "--repo", REPO)
    sr(d)
    a = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    write(os.path.join(d, "reports", "ruff.json"), "[]" + NL + " ")
    b = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    p = []
    if "tests older" in a or "tests green" not in a:
        p.append("after the run: %r" % ([x for x in a.splitlines() if "completion floor" in x],))
    if "tests older" not in b:
        p.append("after a hand edit: %r" % ([x for x in b.splitlines() if "completion floor" in x],))
    return not p, "; ".join(p) or "readiness: tests green after the run, older after a hand edit of the recorded report"


def case16():
    """ADR-073 amendment B: a 0-byte born report counts only if its command exited 0"""
    p = []
    # (a) a command that fails and leaves an empty report: missing with its exit code and tail, NO_REPORT, exit 2
    d = pyfixture([A("emptyfail", "reports/mypy.txt")])
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    miss = rec.get("missing") or []
    if r.returncode != 2 or rec.get("status") != "NO_REPORT":
        p.append("empty+failing: exit %r status %r" % (r.returncode, rec.get("status")))
    if len(miss) != 1 or miss[0].get("exit_code") != 3 or "boom-empty" not in str(miss[0].get("output_tail")):
        p.append("empty+failing missing %r" % (miss,))
    if lint_steps(d) or rec.get("reports"):
        p.append("an empty failed report was ingested")
    # the shell-redirect shape of a tool that never starts
    d2 = pyfixture(["uscha-no-such-tool-xyz > reports/mypy.txt"])
    r2 = sr(d2)
    rec2 = (runs(d2) or [{}])[-1]
    if r2.returncode != 2 or rec2.get("status") != "NO_REPORT" or lint_steps(d2) or not rec2.get("missing"):
        p.append("redirect of a missing tool: exit %r status %r missing %r" % (r2.returncode, rec2.get("status"), rec2.get("missing")))
    # (b) a clean tool that writes an empty report and exits 0: COMPLETED, 0 findings
    d3 = fixture([A("empty", "reports/tsc.txt")], rtype="node")        # tsc legitimately prints nothing when clean (mypy always prints a summary)
    r3 = sr(d3)
    rec3 = (runs(d3) or [{}])[-1]
    steps = lint_steps(d3)
    if r3.returncode != 0 or rec3.get("status") != "COMPLETED" or [x.get("path") for x in rec3.get("reports") or []] != ["reports/tsc.txt"]:
        p.append("empty+exit0: exit %r status %r reports %r" % (r3.returncode, rec3.get("status"), rec3.get("reports")))
    if len(steps) != 1 or steps[0].get("reported") != 0:
        p.append("empty+exit0 steps %r" % ([(s.get("tool"), s.get("reported")) for s in steps],))
    # (c) per command: the failing empty one is missing, the other command's report is ingested, the run is COMPLETED
    d4 = pyfixture([A("emptyfail", "reports/mypy.txt"), A("ruff", 1)])
    r4 = sr(d4)
    rec4 = (runs(d4) or [{}])[-1]
    miss4 = rec4.get("missing") or []
    if r4.returncode != 0 or rec4.get("status") != "COMPLETED" or [m.get("index") for m in miss4] != [0]:
        p.append("mixed: exit %r status %r missing %r" % (r4.returncode, rec4.get("status"), [m.get("index") for m in miss4]))
    if [s.get("tool") for s in lint_steps(d4)] != ["ruff"]:
        p.append("mixed steps %r" % ([s.get("tool") for s in lint_steps(d4)],))
    # (d) JB-06: a born report that vanishes before its size is read is not born -- the run is recorded, never aborted
    import argparse
    import contextlib
    import importlib
    sys.path.insert(0, os.path.join(kit, ".claude", "skills", "uscha-devloop"))
    eng = importlib.import_module("_qa_ledger_impl")
    d5 = pyfixture([A("emptyfail", "reports/mypy.txt")])
    real, cwd = os.path.getsize, os.getcwd()

    def vanishing(f):
        if str(f).replace(chr(92), "/").endswith("reports/mypy.txt"):
            raise OSError("gone")
        return real(f)
    os.chdir(d5)
    os.path.getsize = vanishing
    code5 = None
    try:
        with contextlib.redirect_stdout(io.StringIO()):         # the block's stdout is its verdict line
            eng.cmd_static_run(argparse.Namespace(ledger="QA-LEDGER.json", repo=REPO, timeout=None, json=False))
    except SystemExit as ex:
        code5 = ex.code
    except OSError as ex:
        p.append("a vanished report aborted the run: %s" % ex)
    finally:
        os.path.getsize = real
        os.chdir(cwd)
    rec5 = (runs(d5) or [{}])[-1]
    if code5 != 2 or rec5.get("status") != "NO_REPORT":
        p.append("a vanished report: exit %r status %r" % (code5, rec5.get("status")))
    return not p, "; ".join(p) or "empty+nonzero -> missing/NO_REPORT; empty+exit 0 -> COMPLETED with 0 findings; per command attribution; a vanished report is not born"


def conv_reasons(d):
    """`_converged` reasons for the repo with a full clean agent cycle faked in memory (the verb returns early without one)"""
    import importlib
    sys.path.insert(0, os.path.join(kit, ".claude", "skills", "uscha-devloop"))
    eng = importlib.import_module("_qa_ledger_impl")
    cwd = os.getcwd()
    os.chdir(d)
    try:
        led = eng._load("QA-LEDGER.json")
        node = led["repos"][REPO]
        node = dict(node, iterations=list(node["iterations"]) + [
            {"category": "agent", "tool": "t%d" % i, "iteration": 1, "n": 9000 + i, "reported": 0, "gated_reported": 0,
             "fixed": 0, "new_regressions": 0, "deferred": 0, "suppressed": 0, "tests_passed": True} for i in range(3)])
        ok, reasons = eng._converged(node, 3, None, eng._evidence_live(led, REPO), led, REPO, None, {})
        return ok, reasons, eng
    finally:
        os.chdir(cwd)


def case18():
    """amendment C: an unwitnessed or stale RED record still blocks convergence and the cap, naming the tool; a clean static-run replaces it"""
    d = fixture([A("spotbugs", 0)])
    write(os.path.join(d, "target", "spotbugsXml.xml"), SPOTBUGS_XML)
    run_engine(ENG, d, "ingest-gate", "--ledger", "QA-LEDGER.json", "--repo", REPO, "--iteration", "1")
    ok1, why1, _e = conv_reasons(d)
    f1, _ = facts(d)
    txt = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    p = []
    if ok1 or not any("spotbugs" in x and "run static-run so that" in x for x in why1):
        p.append("converged does not refuse naming spotbugs: %r %r" % (ok1, why1))
    if f1.get("gated_open") != 1 or f1.get("static_unmeasured") is not True:
        p.append("readiness: gated_open %r unmeasured %r" % (f1.get("gated_open"), f1.get("static_unmeasured")))
    if "still block" not in txt:
        p.append("the text readiness does not say the finding still blocks")
    sr(d)                                                   # a clean report (0 findings) written by a witnessed run
    ok2, why2, _e = conv_reasons(d)
    f2, _ = facts(d)
    if any("spotbugs" in x for x in why2) or f2.get("gated_open") or f2.get("static_unmeasured") is not False:
        p.append("after a clean static-run it still blocks: %r gated_open %r unmeasured %r" % (why2, f2.get("gated_open"), f2.get("static_unmeasured")))
    return not p, "; ".join(p) or "an ingest-gate red blocks converged and the cap, naming spotbugs; a clean static-run at the current tree lifts it"


def case19():
    """CR-02: a SHELL entry's exit 127 is any other non-zero exit (missing, not FAILED); the other command's report is ingested"""
    d = fixture(["exit 127", A("spotbugs", 1)])
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    p = []
    if r.returncode != 0 or rec.get("status") != "COMPLETED":
        p.append("exit %r status %r" % (r.returncode, rec.get("status")))
    if [m.get("index") for m in rec.get("missing") or []] != [0] or (rec.get("missing") or [{}])[0].get("exit_code") != 127:
        p.append("missing %r" % (rec.get("missing"),))
    if not lint_steps(d):
        p.append("the other command's report was dropped")
    return not p, "; ".join(p) or "shell exit 127 -> COMPLETED, the command in missing, the born report ingested"


def case20():
    """CR-03: a repo whose only static-gate records are fact gates reads static UNMEASURED"""
    d = fixture([A("noop")])
    led = ledger(d)
    node = led["repos"][REPO]
    node["iterations"].append({"n": 7000, "at": "2026-01-01T00:00:00+00:00", "iteration": 1, "tool": "gate:qa-tools",
                               "category": "static-gate", "reported": 0, "gated_reported": 0, "fixed": 0, "deferred": 0,
                               "suppressed": 0, "new_regressions": 0, "severity_counts": {}, "tests_passed": None,
                               "files_changed": 0, "fingerprint": None, "finding_ids": [], "note": None})
    led.pop("integrity", None)             # a hand-made fixture record: the checksum is dropped, as the engine says to
    write(os.path.join(d, "QA-LEDGER.json"), json.dumps(led))
    f, dims = facts(d)
    p = []
    if f.get("static_unmeasured") is not True or dims.get("static_gate") != 0.0:
        p.append("fact-gate-only repo reads static_unmeasured=%r dim=%r" % (f.get("static_unmeasured"), dims.get("static_gate")))
    return not p, "; ".join(p) or "a fact-gate-only repo is static UNMEASURED"


def case21():
    """amendment F (reverses CR-04): a tool dropped from static_commands KEEPS its open red from the older run -- only a newer run
    that is current, complete and WROTE that tool lifts it; the readiness text and gated_open agree"""
    d = ran(pyfixture, [A("ruff", 2), MYPY_OK()], ignore_cfg=True)
    f1, _ = facts(d)
    swap_config(d, [MYPY_OK()])
    sr(d)
    f2, _ = facts(d)
    txt = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    p = []
    if f1.get("gated_open") != 2:
        p.append("first run: gated_open %r" % (f1.get("gated_open"),))
    if f2.get("gated_open") != 2:
        p.append("ruff, dropped from static_commands, stopped blocking: gated_open %r" % (f2.get("gated_open"),))
    if "none blocking" in txt or "still block" not in txt:
        p.append("the text readiness contradicts gated_open: still-block %r none-blocking %r" % ("still block" in txt, "none blocking" in txt))
    swap_config(d, [A("ruff", 0), MYPY_OK()])                     # the tool comes back and writes a clean report: that lifts it
    sr(d)
    f3, _ = facts(d)
    if f3.get("gated_open"):
        p.append("a newer complete run that wrote ruff clean did not lift it: gated_open %r" % (f3.get("gated_open"),))
    return not p, "; ".join(p) or "a dropped tool keeps blocking (text and gated_open agree); a newer run that writes it clean lifts it"


def case22():
    """CR-06: the one-walk inventory finds exactly the files the per-pattern recursive globs found, and walks once"""
    import importlib
    sys.path.insert(0, os.path.join(kit, ".claude", "skills", "uscha-devloop"))
    eng = importlib.import_module("_qa_ledger_impl")
    p = []
    for rtype, files in (("maven", ["target/spotbugsXml.xml", "a/b/target/pmd.xml", "a/pmd.xml", "x/checkstyle-result.xml",
                                    ".hid/target/spotbugsXml.xml", "a/.hid/pmd.xml", "pmd.xml", "target/other.xml"]),
                         ("gradle", ["m/build/reports/detekt/detekt.xml", "reports/detekt.xml", ".h/detekt.xml", "detekt.xml"]),
                         ("python", ["reports/ruff.json", "ruff.json", "reports/mypy.txt"])):
        d = tmp()
        for f in files:
            write(os.path.join(d, *f.split("/")), "x")
        got = set(eng._static_inventory(d, rtype, {}))
        want = set()
        for spec in eng._static_specs(rtype):
            for pat in spec[1]:
                for f in glob.glob(os.path.join(glob.escape(d), pat), recursive=True):
                    if os.path.isfile(f):
                        want.add(os.path.relpath(f, d).replace(chr(92), "/"))
        if got != want:
            p.append("%s: new %r, globs %r" % (rtype, sorted(got ^ want), sorted(want)))
        # Before Python 3.12 os.walk recurses through the module-level name, `walk(new_path, topdown, onerror, followlinks)`: a call on a
        # directory INSIDE a root already being walked is that same walk, and its followlinks arrives positionally
        roots, kw = [], []
        real = os.walk

        def recording(*a, **k):
            top = os.path.realpath(str(a[0] if a else k.get("top")))
            kw.append(k["followlinks"] if "followlinks" in k else (a[3] if len(a) > 3 else None))
            # 3.12+ walks without recursing through the name: there every call is a walk, whatever its signature
            nested = (sys.version_info < (3, 12) and len(a) > 3
                      and any(top.startswith(r.rstrip(os.sep) + os.sep) for r in roots))
            if not nested:              # a second walk of the same root, or the engine's own call, counts
                roots.append(top)
            return real(*a, **k)
        os.walk = recording
        try:
            eng._static_inventory(d, rtype, {})
        finally:
            os.walk = real
        if len(roots) > 1:
            p.append("%s: %d tree walks per inventory" % (rtype, len(roots)))
        if any(x is not False for x in kw):
            p.append("%s: the walk follows links (followlinks=%r): a link cycle would not end" % (rtype, kw))
    # CR4-05: a REAL link cycle (a directory link to its own ancestor) is not entered, where the platform can make one; where it cannot,
    # the case says so by name instead of passing silently
    dl = tmp()
    write(os.path.join(dl, "target", "spotbugsXml.xml"), "x")
    skipped = None
    try:
        os.symlink(dl, os.path.join(dl, "target", "loop"), target_is_directory=True)
    except (OSError, NotImplementedError, AttributeError) as exc:
        skipped = "%s: %s" % (type(exc).__name__, exc)
    if skipped is None:
        got = sorted(eng._static_inventory(dl, "maven", {}))
        if got != ["target/spotbugsXml.xml"]:
            p.append("a link cycle changed the inventory: %r" % (got,))
    return not p, "; ".join(p) or ("the same files as the recursive globs over maven/gradle/python trees (hidden dirs included), at most one walk per call"
                                   + ("; the link-cycle probe was SKIPPED (no link could be made here: %s)" % skipped if skipped
                                      else "; a real link cycle is not entered"))


@templated
def completed_repo(commands, static_first=None, ignore_cfg=False):
    """a python repo with green tests and a real pass of all three floor tools over the final tree (the completion floor of
    ADR-070 satisfied but for the static condition); `static_first` runs `static-run` before the passes"""
    sys.path.insert(0, os.path.join(kit, "tests"))
    from _witness import floor_complete
    d = pyfixture(commands, ignore_cfg=ignore_cfg)
    if static_first:
        sr(d)
    t = run_engine(ENG, d, "test-run", "--ledger", "QA-LEDGER.json", "--repo", REPO)
    assert t.returncode == 0, t.stdout + t.stderr
    floor_complete(ENG, d, "QA-LEDGER.json", REPO, None, static=False)
    return d


def verdicts(d):
    """(phase pr-ready exit, check-terminado exit, the readiness completion-floor line, the readiness text)"""
    ph = read_engine(d, "phase", "--repo", REPO, "--require", "pr-ready", "--ledger", "QA-LEDGER.json")
    ck = read_engine(d, "check-terminado")
    rd = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    line = [x for x in rd.splitlines() if x.startswith("--- completion floor")]
    return ph.returncode, ck.returncode, (line or [""])[0], rd


def floor_reasons(d):
    """(the completion gate's reasons, its cap label) read in-process from the ledger, as readiness and the seal read them"""
    import importlib
    sys.path.insert(0, os.path.join(kit, ".claude", "skills", "uscha-devloop"))
    eng = importlib.import_module("_qa_ledger_impl")
    cwd = os.getcwd()
    os.chdir(d)
    try:
        comp = eng._qf_completion(eng._load("QA-LEDGER.json"), "QA-LEDGER.json", ao=None, field={})
        return comp["reasons"], (eng._qf_cap_label(comp) if comp["reasons"] else "")
    finally:
        os.chdir(cwd)


def case23():
    """amendment D: green tests + all three passes but NO static-run -> not pr-ready, not sealed, the floor line says static missing, a cap names it"""
    d = completed_repo([A("ruff", 0)])
    ph, ck, line, rd = verdicts(d)
    p = []
    if ph == 0 or ck == 0:
        p.append("completed without a static-run: phase exit %r, check-terminado exit %r" % (ph, ck))
    if "static missing" not in line:
        p.append("the floor line does not show static missing: %r" % (line,))
    reasons, label = floor_reasons(d)
    if not any("static-run" in x for x in reasons) or "static" not in label:
        p.append("the completion gate does not name the static condition: %r" % (reasons,))
    return not p, "; ".join(p) or "no static-run: phase and the seal refuse, readiness shows static missing and the cap names it"


def case24():
    """with a current clean static-run the same repo is pr-ready and sealed, and the line shows static pass"""
    d = completed_repo([A("ruff", 0)], static_first=True)
    ph, ck, line, rd = verdicts(d)
    p = []
    if ph != 0 or ck != 0:
        p.append("a current clean static-run does not complete: phase %r check-terminado %r" % (ph, ck))
    if "static pass" not in line:
        p.append("line %r" % (line,))
    return not p, "; ".join(p) or "a current clean static-run: pr-ready, SEALED, static pass"


def case25():
    """a lint-capable repo that declares no static_commands fails the floor with a named reason"""
    d = completed_repo(None)
    ph, ck, line, rd = verdicts(d)
    p = []
    if ph == 0 or ck == 0:
        p.append("a repo with no analyzer declared completed: phase %r check-terminado %r" % (ph, ck))
    reasons, label = floor_reasons(d)
    if not any("no analyzer declared (static_commands)" in x for x in reasons):
        p.append("the reason does not name the missing declaration: %r" % (reasons,))
    return not p, "; ".join(p) or "no static_commands: refused, the reason names the missing declaration"


def case26():
    """the only exit is a human floor exception for the static condition; a later code commit invalidates it"""
    d = completed_repo([A("ruff", 0)])
    saved = dict((k, os.environ.pop(k)) for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT") if k in os.environ)   # a human's own terminal
    try:
        r = run_engine(ENG, d, "floor-exception", "--ledger", "QA-LEDGER.json", "--repo", REPO, "--tool", "static",
                       "--reason", "analyzer unavailable on this machine", "--requested-by", "owner")
    finally:
        os.environ.update(saved)
    ph, ck, line, rd = verdicts(d)
    p = []
    if r.returncode != 0:
        p.append("floor-exception --tool static refused: %r" % ((r.stdout + r.stderr)[-160:],))
    if ph != 0 or ck != 0:
        p.append("a confirmed static exception does not let it complete: phase %r check-terminado %r" % (ph, ck))
    if "static exception" not in line:
        p.append("line %r" % (line,))
    # a pending (agent) request counts for nothing
    d2 = completed_repo([A("ruff", 0)])
    run_engine(ENG, d2, "floor-exception", "--ledger", "QA-LEDGER.json", "--repo", REPO, "--tool", "static",
               "--reason", "agent asks", "--requested-by", "agent")
    ph2, ck2, line2, _ = verdicts(d2)
    if ph2 == 0 or ck2 == 0:
        p.append("an unconfirmed agent exception let it complete")
    # a code commit after the exception invalidates it
    write(os.path.join(d, "src", "m.py"), "v = 2" + NL)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "code")
    ph3, ck3, line3, _ = verdicts(d)
    if ph3 == 0 or ck3 == 0:
        p.append("the exception survived a code commit")
    return not p, "; ".join(p) or "a human static exception completes; an agent's request does not; a code commit invalidates it"


def case27():
    """stale and red static runs do not satisfy the floor: a source edit after the run, and a run whose findings are gated"""
    d = completed_repo([A("ruff", 0)], static_first=True)
    write(os.path.join(d, "src", "m.py"), "v = 3" + NL)       # code after the run ...
    run_engine(ENG, d, "test-run", "--ledger", "QA-LEDGER.json", "--repo", REPO)
    sys.path.insert(0, os.path.join(kit, "tests"))
    from _witness import floor_complete
    floor_complete(ENG, d, "QA-LEDGER.json", REPO, None, static=False)      # ... with tests and the passes brought up to date
    ph, ck, line, rd = verdicts(d)
    p = []
    if ph == 0 or ck == 0 or "static invalidated" not in line:
        p.append("a stale static-run satisfied the floor: phase %r seal %r line %r" % (ph, ck, line))
    d2 = completed_repo([A("ruff", 2)], static_first=True)
    ph2, ck2, line2, rd2 = verdicts(d2)
    if ph2 == 0 or ck2 == 0:
        p.append("a run with gated findings open satisfied the floor: phase %r seal %r" % (ph2, ck2))
    return not p, "; ".join(p) or "a stale run and a run with gated findings both fail the floor"


def case28():
    """AC-SR-28, the replay of the model's `tooth-static-exception-survives-commit` (QualityFloor.tla, ADR-073 rule 12): a human static
    exception is in force and the repo seals; a later CODE commit invalidates it, and with the tests and the three passes brought up to
    date on the new code the repo must NOT seal -- the static exception was the only thing left standing and it died with the commit"""
    d = completed_repo([A("ruff", 0)])
    saved = dict((k, os.environ.pop(k)) for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT") if k in os.environ)   # a human's own terminal
    try:
        run_engine(ENG, d, "floor-exception", "--ledger", "QA-LEDGER.json", "--repo", REPO, "--tool", "static",
                   "--reason", "analyzer unavailable on this machine", "--requested-by", "owner")
    finally:
        os.environ.update(saved)
    ph, ck, line, _ = verdicts(d)
    p = []
    if ph != 0 or ck != 0:
        p.append("precondition: the exception does not complete the repo (phase %r seal %r)" % (ph, ck))
    write(os.path.join(d, "src", "m.py"), "v = 7" + NL)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "code after the exception")
    run_engine(ENG, d, "test-run", "--ledger", "QA-LEDGER.json", "--repo", REPO)
    sys.path.insert(0, os.path.join(kit, "tests"))
    from _witness import floor_complete
    floor_complete(ENG, d, "QA-LEDGER.json", REPO, None, static=False)      # tests and passes current: only the static condition is open
    ph2, ck2, line2, _ = verdicts(d)
    if ph2 == 0 or ck2 == 0:
        p.append("a static exception granted before a code commit still sealed it: phase %r seal %r line %r" % (ph2, ck2, line2))
    if "static exception" in line2:
        p.append("the floor line still counts the exception: %r" % (line2,))
    return not p, "; ".join(p) or "the exception sealed it, then a code commit invalidated it and the repo no longer seals"


def swap_config(d, commands):
    c = json.loads(read(os.path.join(d, "uscha.config.json")))
    c["repos"][0]["static_commands"] = commands
    write(os.path.join(d, "uscha.config.json"), json.dumps(c) + NL)


def case29():
    """JD-01: a static-run is current only while the declaration it ran equals the declaration resolved NOW: a command swapped in the
    live config for one run and reverted leaves a run that is neither measured nor a floor pass; a run with no digest is not current"""
    d = completed_repo([A("ruff", 1)], ignore_cfg=True)
    cfg = os.path.join(d, "uscha.config.json")
    orig = read(cfg)
    swap_config(d, [A("ruff", 0)])                       # a command that writes a CLEAN report ...
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    write(cfg, orig)                                     # ... for one run, then the declared command again
    p = []
    dig = rec.get("declaration_sha256")
    if r.returncode != 0 or rec.get("status") != "COMPLETED":
        p.append("precondition: the swapped run exit %r status %r" % (r.returncode, rec.get("status")))
    if not (isinstance(dig, str) and re.match(r"^[0-9a-f]{64}$", dig)):
        p.append("the run records no declaration digest: %r" % (dig,))
    ph, ck, line, rd = verdicts(d)
    f, _ = facts(d)
    if "static pass" in line or ph == 0 or ck == 0:
        p.append("a run of a swapped declaration satisfied the floor: phase %r seal %r line %r" % (ph, ck, line))
    if f.get("static_unmeasured") is not True:
        p.append("a run of a swapped declaration measured static: static_unmeasured %r" % (f.get("static_unmeasured"),))
    sr(d)                                                # the declared command, run for real: it counts (and it is red)
    f2, _ = facts(d)
    if f2.get("static_unmeasured") is not False or f2.get("gated_open") != 1:
        p.append("a run of the declared command does not count: unmeasured %r gated_open %r"
                 % (f2.get("static_unmeasured"), f2.get("gated_open")))
    led = ledger(d)                                      # a run recorded without the field: fail closed
    for run in led["static_runs"]:
        run.pop("declaration_sha256", None)
    led.pop("integrity", None)
    write(os.path.join(d, "QA-LEDGER.json"), json.dumps(led))
    f3, _ = facts(d)
    if f3.get("static_unmeasured") is not True:
        p.append("a run with no declaration digest is current: static_unmeasured %r" % (f3.get("static_unmeasured"),))
    return not p, "; ".join(p) or "a swapped-and-reverted run is not current; the declared command's run is; no digest is not current"


def case30():
    """JD-02: a run is COMPLETE only when no declared command is missing: a run with a missing command does not satisfy the floor and
    the reason names the command; a command that exited 0 and wrote nothing (a clean build step) is not missing"""
    d = completed_repo([A("ruff", 0), A("exit", 3)], static_first=True)
    rec = (runs(d) or [{}])[-1]
    ph, ck, line, rd = verdicts(d)
    reasons, label = floor_reasons(d)
    p = []
    if rec.get("status") != "COMPLETED" or [m.get("index") for m in rec.get("missing") or []] != [1]:
        p.append("precondition: status %r missing %r" % (rec.get("status"), [m.get("index") for m in rec.get("missing") or []]))
    if ph == 0 or ck == 0:
        p.append("a partial run satisfied the floor: phase %r seal %r" % (ph, ck))
    if "static missing" not in line:
        p.append("the floor line does not show static missing: %r" % (line,))
    if not any("static" in x and "command 2" in x for x in reasons):
        p.append("the reason does not name the missing command: %r" % (reasons,))
    d2 = completed_repo([A("ruff", 0), A("noop")], static_first=True)
    ph2, ck2, _line2, _ = verdicts(d2)
    if ph2 != 0 or ck2 != 0:
        p.append("a clean command that wrote nothing counted as missing: phase %r seal %r" % (ph2, ck2))
    return not p, "; ".join(p) or "a run with a missing command fails the floor naming it; a clean silent command is not missing"


def case31():
    """CR2-01: a red record of an older run keeps blocking while the newer run is partial (its analyzer wrote nothing); only a newer
    COMPLETE run supersedes it -- a broken analyzer never clears a gated finding"""
    p = []
    marker = os.path.join(tmp(), "once.marker")
    d = ran(pyfixture, [A("once", marker, 1), MYPY_OK()])     # the same declaration both times; the analyzer dies the 2nd
    f1, _ = facts(d)
    sr(d)
    rec2 = (runs(d) or [{}])[-1]
    f2, _ = facts(d)
    txt = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    if f1.get("gated_open") != 1:
        p.append("precondition: first run gated_open %r" % (f1.get("gated_open"),))
    if rec2.get("status") != "COMPLETED" or [m.get("index") for m in rec2.get("missing") or []] != [0]:
        p.append("precondition: second run status %r missing %r" % (rec2.get("status"), [m.get("index") for m in rec2.get("missing") or []]))
    if f2.get("gated_open") != 1 or "none blocking" in txt or "static pass" in txt:
        p.append("the broken analyzer cleared the finding: gated_open %r none-blocking %r static-pass %r"
                 % (f2.get("gated_open"), "none blocking" in txt, "static pass" in txt))
    # the code-review probe: the command is CHANGED to one that exits non-zero with no report while the other analyzer writes
    d2 = ran(pyfixture, [A("ruff", 1), MYPY_OK()])
    write(os.path.join(d2, "uscha.config.json"), json.dumps(dict(cfg_of([A("exit", 3), MYPY_OK()], rtype="python"),
                                                                  defaults={"test_command_python": [PY, "run_tests.py"]})) + NL)
    sr(d2)
    f3, _ = facts(d2)
    txt3 = read_engine(d2, "readiness", "--ledger", "QA-LEDGER.json").stdout
    if f3.get("gated_open") != 1 or "none blocking" in txt3 or "static pass" in txt3:
        p.append("probe: gated_open %r none-blocking %r static-pass %r" % (f3.get("gated_open"), "none blocking" in txt3, "static pass" in txt3))
    return not p, "; ".join(p) or "a partial newer run leaves the older red blocking (same declaration and changed command)"


def case32():
    """JD-03: a static_reports override that names source code is refused (naming the key and why); the footprint never exempts a
    source-relevant path; no default report glob of any repo type is source-relevant"""
    import importlib
    sys.path.insert(0, os.path.join(kit, ".claude", "skills", "uscha-devloop"))
    eng = importlib.import_module("_qa_ledger_impl")
    p = []
    for rtype, tool, bad in (("python", "mypy", "src/app.py"), ("python", "mypy", "src/*.py"), ("maven", "spotbugs", "src/main/java/App.java"),
                             ("maven", "pmd", "pom.xml"), ("node", "tsc", "lib\\index.ts")):
        d = tmp()
        c = cfg_of([A("noop")], reports={tool: bad}, rtype=rtype)
        write(os.path.join(d, "uscha.config.json"), json.dumps(c) + NL)
        r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
        out = r.stdout + r.stderr
        if r.returncode == 0 or "static_reports" not in out or tool not in out or "source" not in out:
            p.append("%s %s=%r not refused naming the key: exit %r %r" % (rtype, tool, bad, r.returncode, out[-160:]))
    d = tmp()
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg_of([A("noop")], reports={"mypy": "reports/custom-mypy.txt"}, rtype="python")) + NL)
    r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    if r.returncode != 0:
        p.append("a report path under reports/ was refused: %r" % ((r.stdout + r.stderr)[-160:],))
    for rtype, specs in sorted(eng._STATIC_SPECS.items()):
        for spec in specs:
            for pat in spec[1]:
                if eng._src_relevant([pat], rtype):
                    p.append("default report glob %r of %s counts as source" % (pat, rtype))
    # defense in depth: a recorded born report that is source (a hand-made record) is not footprint
    d = ran(pyfixture, [A("ruff", 1)])
    cwd = os.getcwd()
    os.chdir(d)
    try:
        led = eng._load("QA-LEDGER.json")
        last = led["static_runs"][-1]
        last["reports"] = list(last["reports"]) + [{"path": "src/m.py", "kind": "mypy", "sha256": eng._sha256_evidence(os.path.join(d, "src", "m.py"))}]
        foot = eng._static_footprint(led)
    finally:
        os.chdir(cwd)
    if (REPO, "src/m.py") in foot or (REPO, "reports/ruff.json") not in foot:
        p.append("footprint %r" % (foot,))
    return not p, "; ".join(p) or "source-naming overrides are refused with the key named; defaults stay non-source; the footprint never exempts source"


def case33():
    """ADR-073 amendment E (JD-04): a born report of a TEXT kind (mypy, tsc, clang-tidy) that parses to zero findings counts only when its
    command exited 0; structured reports are untouched"""
    p = []
    junk = "'mypy' is not recognized as an internal or external command"
    for label, cmds in (("stand-in", [A("put", "reports/mypy.txt", junk, 1)]),
                        ("shell redirect", ["uscha-no-such-tool-xyz > reports/mypy.txt 2>&1"])):
        d = pyfixture(cmds)
        r = sr(d)
        rec = (runs(d) or [{}])[-1]
        if r.returncode != 2 or rec.get("status") != "NO_REPORT" or lint_steps(d) or rec.get("reports") or len(rec.get("missing") or []) != 1:
            p.append("%s: a failed tool's error text counted: exit %r status %r missing %r steps %r"
                     % (label, r.returncode, rec.get("status"), rec.get("missing"), len(lint_steps(d))))
        if "reports/mypy.txt" not in str(((rec.get("commands") or [{}])[0]).get("rejected_zero_findings")):
            p.append("%s: the command does not list the rejected report: %r" % (label, (rec.get("commands") or [{}])[0]))
    d = pyfixture([A("put", "reports/mypy.txt", MYPY_RED, 1)])      # failing WITH findings (and mypy's summary line): counts
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    steps = lint_steps(d)
    if r.returncode != 0 or rec.get("status") != "COMPLETED" or len(steps) != 1 or steps[0].get("gated_reported") != 1:
        p.append("a failing mypy WITH findings: exit %r status %r steps %r" % (r.returncode, rec.get("status"), [(s.get("tool"), s.get("gated_reported")) for s in steps]))
    d = pyfixture([MYPY_OK()])                                                                        # exit 0, zero findings, the summary line: counts
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    if r.returncode != 0 or rec.get("status") != "COMPLETED" or [s.get("reported") for s in lint_steps(d)] != [0]:
        p.append("exit 0 with zero findings: exit %r status %r" % (r.returncode, rec.get("status")))
    d = pyfixture([A("put", "reports/ruff.json", "[]", 2)])                                           # structured: untouched
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    if r.returncode != 0 or rec.get("status") != "COMPLETED":
        p.append("a structured report from a non-zero command was rejected: exit %r status %r" % (r.returncode, rec.get("status")))
    return not p, "; ".join(p) or "a failed text-tool's zero-finding report is rejected; with findings or exit 0 it counts; JSON is untouched"


def case34():
    """ADR-073 amendment F: an open red of tool T is lifted ONLY by a newer run that is current, complete and WROTE T clean. A command
    that exits 0 and writes nothing (or leaves its report unchanged) never lifts it; the readiness text and gated_open say one thing"""
    p = []
    marker = os.path.join(tmp(), "once0.marker")
    d = ran(pyfixture, [A("once0", marker, 1), MYPY_OK()], ignore_cfg=True)
    f1, _ = facts(d)
    sr(d)
    rec2 = (runs(d) or [{}])[-1]
    f2, _ = facts(d)
    txt = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    ph, ck, line, _rd = verdicts(d)
    if f1.get("gated_open") != 1:
        p.append("precondition: first run gated_open %r" % (f1.get("gated_open"),))
    if rec2.get("status") != "COMPLETED" or rec2.get("missing"):
        p.append("precondition: the second run is not COMPLETED and complete: %r %r" % (rec2.get("status"), rec2.get("missing")))
    if f2.get("gated_open") != 1 or "none blocking" in txt or "static red" not in line:
        p.append("an analyzer that exited 0 and wrote nothing cleared the red: gated_open %r none-blocking %r line %r"
                 % (f2.get("gated_open"), "none blocking" in txt, line))
    unw = [u for u in f2.get("static_unwitnessed") or [] if u.get("tool") == "ruff"]
    if f2.get("gated_open") == 1 and (not unw or not unw[0].get("blocks") or "still block" not in txt):
        p.append("the text and the count disagree: unwitnessed %r still-block %r" % (unw, "still block" in txt))
    swap_config(d, [A("ruff", 0), MYPY_OK()])                  # the analyzer writes a clean report: that lifts it
    sr(d)
    f3, _ = facts(d)
    txt3 = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    if f3.get("gated_open") or "still block" in txt3 or f3.get("static_unwitnessed"):
        p.append("a newer complete run that wrote ruff clean did not lift it: gated_open %r unwitnessed %r" % (f3.get("gated_open"), f3.get("static_unwitnessed")))
    return not p, "; ".join(p) or "a red is lifted only by a newer run that wrote that tool clean; exit 0 with no report never lifts it; the text agrees with the count"


def case35():
    """CR3-02: a static-run record and a later ingest-gate record of the same tool count ONCE (gated_open, severities, reasons, rollup)"""
    d = ran(pyfixture, [A("ruff", 1)])
    run_engine(ENG, d, "ingest-gate", "--ledger", "QA-LEDGER.json", "--repo", REPO, "--iteration", "1")
    f, _ = facts(d)
    ok, reasons, eng = conv_reasons(d)
    cwd = os.getcwd()
    os.chdir(d)
    try:
        rows = [g for g in eng._gate_rollup(eng._load("QA-LEDGER.json")) if g["tool"] == "ruff"]
    finally:
        os.chdir(cwd)
    p = []
    if f.get("gated_open") != 1 or sum((f.get("severity") or {}).values()) != 1:
        p.append("counted twice: gated_open %r severity %r" % (f.get("gated_open"), f.get("severity")))
    if len([x for x in reasons if "ruff" in x]) != 1:
        p.append("converged names ruff %d times: %r" % (len([x for x in reasons if "ruff" in x]), reasons))
    if len(rows) != 1:
        p.append("the rollup has %d rows for ruff" % len(rows))
    return not p, "; ".join(p) or "one tool, one open red: counted once in the cap, the reasons and the rollup"


def case36():
    """JD2-03 / JD2-10: a static_reports path that is absolute in ANY Windows or POSIX form, or two tools mapped to one path, is refused"""
    p = []
    for bad in ("/tmp/x.json", "\\q.json", "C:q.json"):
        d = tmp()
        write(os.path.join(d, "uscha.config.json"), json.dumps(cfg_of([A("noop")], reports={"mypy": bad}, rtype="python")) + NL)
        r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
        if r.returncode == 0 or "static_reports" not in r.stdout + r.stderr:
            p.append("%r was not refused naming static_reports: exit %r" % (bad, r.returncode))
    d = tmp()
    write(os.path.join(d, "uscha.config.json"),
          json.dumps(cfg_of([A("noop")], reports={"ruff": "reports/x.json", "mypy": "reports\\x.json"}, rtype="python")) + NL)
    r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    if r.returncode == 0 or "static_reports" not in r.stdout + r.stderr or "same" not in r.stdout + r.stderr:
        p.append("two tools on one report path were accepted: exit %r %r" % (r.returncode, (r.stdout + r.stderr)[-160:]))
    return not p, "; ".join(p) or "/x, \\x and C:x are refused like an absolute path; one path for two tools is refused naming both"


def case37():
    """JD2-05: a mypy report with no finding and no summary line is not evidence (any exit code); --no-error-summary is refused"""
    p = []
    for label, cmd in (("empty, exit 0", A("empty", "reports/mypy.txt")),
                       ("junk, exit 0", A("put", "reports/mypy.txt", "'mypy' is not recognized as a command", 0))):
        d = pyfixture([cmd])
        r = sr(d)
        rec = (runs(d) or [{}])[-1]
        if r.returncode != 2 or rec.get("status") != "NO_REPORT" or lint_steps(d) or len(rec.get("missing") or []) != 1:
            p.append("%s counted: exit %r status %r missing %r" % (label, r.returncode, rec.get("status"), rec.get("missing")))
    d = pyfixture([A("put", "reports/mypy.txt", "Success: no issues found in 1 source file", 0)])
    r = sr(d)
    if r.returncode != 0 or [s.get("reported") for s in lint_steps(d)] != [0]:
        p.append("the summary line did not count: exit %r" % (r.returncode,))
    for cmd in ("mypy src --no-error-summary > reports/mypy.txt", ["mypy", "--no-error-summary", "src"]):
        d = tmp()
        write(os.path.join(d, "uscha.config.json"), json.dumps(cfg_of([cmd], rtype="python")) + NL)
        r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
        if r.returncode == 0 or "--no-error-summary" not in r.stdout + r.stderr:
            p.append("%r was accepted: exit %r" % (cmd, r.returncode))
    return not p, "; ".join(p) or "no finding + no summary is rejected (NO_REPORT); the summary counts; --no-error-summary is refused naming the flag"


def case38():
    """JD2-04: a malformed live declaration (`static_commands: []`, a string) reads the floor as invalidated with the refusal as the reason;
    readiness, check-terminado and the completion gate do not die"""
    p = []
    for bad in ([], "ruff"):
        d = completed_repo([A("ruff", 0)], static_first=True, ignore_cfg=True)
        c = json.loads(read(os.path.join(d, "uscha.config.json")))
        c["repos"][0]["static_commands"] = bad
        write(os.path.join(d, "uscha.config.json"), json.dumps(c) + NL)
        ph, ck, line, rd = verdicts(d)
        rr = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json")
        reasons, _label = floor_reasons(d)
        if "static invalidated" not in line or not any("static_commands" in x for x in reasons) or "Traceback" in rr.stderr:
            p.append("%r: readiness line %r exit %r reasons %r" % (bad, line, rr.returncode, reasons))
        if ph == 0 or ck == 0:
            p.append("%r: a repo with a refused declaration completed (phase %r seal %r)" % (bad, ph, ck))
    return not p, "; ".join(p) or "a malformed live static declaration is `static invalidated` naming the key; nothing crashes, nothing completes"


def case39():
    """JD2-07: the sha256 of the reports a run left UNCHANGED is recorded and they stay footprint while the sha holds (never `written`)"""
    import importlib
    sys.path.insert(0, os.path.join(kit, ".claude", "skills", "uscha-devloop"))
    eng = importlib.import_module("_qa_ledger_impl")
    p = []
    marker = os.path.join(tmp(), "once0.marker")
    d = ran(pyfixture, [A("once0", marker, 1), MYPY_OK()], ignore_cfg=True)
    sr(d)
    rec = (runs(d) or [{}])[-1]
    cwd = os.getcwd()
    os.chdir(d)
    try:
        want = eng._sha256_evidence(os.path.join(d, "reports", "ruff.json"))
        got = (rec.get("unchanged_sha256") or {}).get("reports/ruff.json")
        foot = eng._static_footprint(eng._load("QA-LEDGER.json"))
        write(os.path.join(d, "reports", "ruff.json"), "[]" + NL + " ")
        foot2 = eng._static_footprint(eng._load("QA-LEDGER.json"))
    finally:
        os.chdir(cwd)
    if "reports/ruff.json" not in (rec.get("unchanged") or []) or got != want:
        p.append("unchanged %r sha %r (want %r)" % (rec.get("unchanged"), got, want))
    if (REPO, "reports/ruff.json") not in foot:
        p.append("an unchanged report is not footprint: %r" % (foot,))
    if (REPO, "reports/ruff.json") in foot2:
        p.append("an unchanged report stayed footprint after a hand edit")
    # CR4-05, end to end: a tracked report the newest run left UNCHANGED does not stale a stamp taken before the runs (the JD2-07 symptom),
    # and a hand edit of it does
    d2 = pyfixture([A("ruff", 1), MYPY_OK()], ignore_cfg=True)
    os.chdir(d2)
    try:
        stamp = eng._qf_stamp(eng._load("QA-LEDGER.json"), "QA-LEDGER.json", REPO)
    finally:
        os.chdir(cwd)
    sr(d2)
    again(d2, [mypy_ok2()])
    os.chdir(d2)
    try:
        moved, prob = eng._qf_moved(eng._load("QA-LEDGER.json"), "QA-LEDGER.json", REPO, stamp, {})
        write(os.path.join(d2, "reports", "ruff.json"), "[]" + NL + " ")
        moved2, _ = eng._qf_moved(eng._load("QA-LEDGER.json"), "QA-LEDGER.json", REPO, stamp, {})
    finally:
        os.chdir(cwd)
    if moved != [] or prob:
        p.append("an unchanged report staled an earlier stamp: %r %r" % (moved, prob))
    if "reports/ruff.json" not in (moved2 or []):
        p.append("a hand edit of the unchanged report is not code: %r" % (moved2,))
    return not p, "; ".join(p) or "unchanged reports carry their sha256 and are footprint while it holds (an earlier stamp is not staled); a hand edit makes them code again"


def case40():
    """JD2-08: with no git work tree the static pass carries the same note the other floor tools add"""
    import importlib
    sys.path.insert(0, os.path.join(kit, ".claude", "skills", "uscha-devloop"))
    eng = importlib.import_module("_qa_ledger_impl")
    d = tmp()
    write(os.path.join(d, "src", "m.py"), "v = 1" + NL)
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg_of([A("ruff", 0)], rtype="python")) + NL)
    r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    sr(d)
    cwd = os.getcwd()
    os.chdir(d)
    try:
        comp = eng._qf_completion(eng._load("QA-LEDGER.json"), "QA-LEDGER.json", ao=None, field={})
    finally:
        os.chdir(cwd)
    p = []
    if r.returncode != 0 or not runs(d):
        p.append("precondition: init %r runs %d" % (r.returncode, len(runs(d))))
    if not any("no git work tree" in n for n in comp["notes"]):
        p.append("no note about the missing git work tree: %r (static %r)" % (comp["notes"], comp["repos"][REPO]["floor"].get("static")))
    return not p, "; ".join(p) or "no git: the static pass is noted, as the other floor tools note theirs"


def case41():
    """IM2-01: the static footprint hashes each report once per command (memoized in a read scope) and `only=` limits it to one repo"""
    import importlib
    sys.path.insert(0, os.path.join(kit, ".claude", "skills", "uscha-devloop"))
    eng = importlib.import_module("_qa_ledger_impl")
    d = ran(pyfixture, [A("ruff", 1), MYPY_OK()])
    p = []
    cwd, real = os.getcwd(), eng._sha256_evidence
    calls = []
    os.chdir(d)
    eng._sha256_evidence = lambda f, *a, **k: (calls.append(f), real(f, *a, **k))[1]
    eng._GIT_READS = {}
    try:
        led = eng._load("QA-LEDGER.json")
        first = eng._static_footprint(led)
        n1 = len(calls)
        again = eng._static_footprint(led)
        mine = eng._static_footprint(led, only=REPO)
        none = eng._static_footprint(led, only="no-such-repo")
        n2 = len(calls)
    finally:
        eng._GIT_READS = None
        eng._sha256_evidence = real
        os.chdir(cwd)
    if n1 < 2 or n2 != n1:
        p.append("hashed %d then %d: the footprint is re-hashed inside one command" % (n1, n2))
    if sorted(first) != sorted(again) or sorted(first) != sorted(mine) or none:
        p.append("answers differ: %r %r %r %r" % (first, again, mine, none))
    # CR4-05: two real repos -- `only=` hashes the named repo's reports and none of the other's
    d2 = tmp()
    git(d2, "init", "-q")
    write(os.path.join(d2, "api", "pom.xml"), "<project/>" + NL)
    write(os.path.join(d2, "api", "src", "main", "java", "App.java"), "class App {}" + NL)
    write(os.path.join(d2, "app", "src", "m.py"), "v = 1" + NL)
    two = {"version": "1.0.0", "project": REPO, "defaults": {}, "integration": {"enabled": False},
           "repos": [{"name": REPO, "path": "api", "type": "maven", "static_commands": [A("spotbugs", 1)]},
                     {"name": "mobile-app", "path": "app", "type": "python", "static_commands": [A("ruff", 1), MYPY_OK()]}]}
    write(os.path.join(d2, "uscha.config.json"), json.dumps(two) + NL)
    git(d2, "add", "-A")
    git(d2, "commit", "-q", "-m", "fixture")
    run_engine(ENG, d2, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    sr(d2)
    run_engine(ENG, d2, "static-run", "--ledger", "QA-LEDGER.json", "--repo", "mobile-app")
    seen = {}
    os.chdir(d2)
    try:
        led2 = eng._load("QA-LEDGER.json")
        for only in (REPO, "mobile-app"):
            calls2 = []
            eng._sha256_evidence = lambda f, *a, _c=calls2, **k: (_c.append(f), real(f, *a, **k))[1]
            eng._GIT_READS = {}
            eng._static_footprint(led2, only=only)
            seen[only] = [x.replace(chr(92), "/") for x in calls2]
    finally:
        eng._GIT_READS = None
        eng._sha256_evidence = real
        os.chdir(cwd)
    if not seen.get(REPO) or any("/app/" in x for x in seen[REPO]):
        p.append("only=%s hashed %r" % (REPO, seen.get(REPO)))
    if not seen.get("mobile-app") or any("/api/" in x for x in seen["mobile-app"]):
        p.append("only=mobile-app hashed %r" % (seen.get("mobile-app"),))
    return not p, "; ".join(p) or "each report is hashed once per command; `only=` hashes the named repo's reports and none of the other's"


# ---------------------------------------------------------------------------------------------------------------------
# ADR-073 amendment F, round 3: the transition table (one case per row, AC-SR-42..). An open red is keyed by (repo, tool,
# report path); the ONLY red -> clear transition for a path is a current, complete static-run that freshly parsed THAT EXACT
# path with zero gated findings. Everything else keeps the red. Amendment G: an in-force human static exception suspends it.
# ---------------------------------------------------------------------------------------------------------------------
RUFF1 = '[{"code":"S101","filename":"src/m.py","location":{"row":1}}]'
MYPY_RED = "src/m.py:1: error: bad value  [assignment]" + NL + "Found 1 error in 1 file (checked 1 source file)"


def mv(commands, reports=None, rtype="maven"):
    return fixture(commands, reports, rtype=rtype, ignore_cfg=True)


def sp(n, mod="a"):
    """a spotbugs report with n findings in module `mod` (the Maven layout writes one report per module)"""
    return A("spotbugs", n, "%s/target/spotbugsXml.xml" % mod)


def mypy_ok2():
    """a clean mypy report whose bytes differ from MYPY_OK()'s, so a rewrite is born by its bytes on any file system"""
    return A("put", "reports/mypy.txt", "Success: no issues found in 2 source files", 0)


def again(d, commands, reports=None):
    """the next run of the same repo under another declaration (the config is git-ignored, so no code moves)"""
    c = json.loads(read(os.path.join(d, "uscha.config.json")))
    c["repos"][0]["static_commands"] = commands
    if reports is not None:
        c["repos"][0]["static_reports"] = reports
    write(os.path.join(d, "uscha.config.json"), json.dumps(c) + NL)
    return sr(d)


@templated
def ran_then(maker, then, *a, **k):
    """`ran(maker, ...)` followed by `again(d, then)`, whose result the caller does not read (the same sharing as `ran`)"""
    d = ran(maker, *a, **k)
    again(d, then)
    return d


def verdict(d):
    """(gated_open, the text says a finding still blocks, the text says none blocks)"""
    f, _ = facts(d)
    txt = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    return f.get("gated_open") or 0, "still block" in txt, "none blocking" in txt


def expect(p, label, d, lifts, want_open=None):
    g, sb, nb = verdict(d)
    if lifts and (g or sb):
        p.append("%s: the red was not lifted: gated_open %r still-block %r" % (label, g, sb))
    if not lifts and (not g or nb):
        p.append("%s: the red was lifted (or the text disagrees): gated_open %r none-blocking %r" % (label, g, nb))
    if want_open is not None and g != want_open:
        p.append("%s: gated_open %r, want %r" % (label, g, want_open))


def case42():
    """transition row 1: the red path rewritten clean -> LIFTS"""
    p = []
    d = ran(mv, [sp(1)])
    expect(p, "precondition", d, False, 1)
    again(d, [sp(0)])
    expect(p, "row", d, True)
    return not p, "; ".join(p) or "a path rewritten clean by a complete current run lifts its red"


def case43():
    """transition row 2: the red path rewritten and still red -> STAYS"""
    p = []
    d = ran_then(mv, [sp(2)], [sp(1)])
    expect(p, "row", d, False)
    return not p, "; ".join(p) or "a path rewritten red stays red"


def case44():
    """transition row 3: the red path left UNCHANGED while another tool of the run is written -> STAYS"""
    p = []
    d = ran_then(pyfixture, [mypy_ok2()], [A("ruff", 1), MYPY_OK()], ignore_cfg=True)
    rec = (runs(d) or [{}])[-1]
    if "reports/ruff.json" not in (rec.get("unchanged") or []):
        p.append("precondition: ruff.json is not reported unchanged: %r" % (rec.get("unchanged"),))
    expect(p, "row", d, False)
    return not p, "; ".join(p) or "an unchanged report keeps its red"


def case45():
    """transition row 4: the red path VANISHED (deleted) while a sibling path is rewritten clean -> that path STAYS red, the sibling is lifted"""
    p = []
    d = ran(mv, [sp(1, "a"), sp(1, "b")])
    expect(p, "precondition", d, False, 2)
    again(d, [A("rm", "a/target/spotbugsXml.xml"), sp(0, "b")])
    expect(p, "row", d, False, 1)
    return not p, "; ".join(p) or "a vanished path keeps its red (1 open), the rewritten sibling is lifted"


def case46():
    """transition row 5 (JD3-01): two reports of ONE tool (two modules), ONE declaration for all three runs (a lift by a run of another
    declaration is not current any more): only the first rewritten -> the second keeps its red and no `fixed` credit is given; rewriting the second lifts it"""
    p = []
    ctl = [os.path.join(tmp(), "slot%d.txt" % i) for i in (1, 2)]

    def plan(a, b):
        write(ctl[0], a + NL)
        write(ctl[1], b + NL)
    plan("spotbugs|1|a/target/spotbugsXml.xml", "spotbugs|1|b/target/spotbugsXml.xml")
    d = ran(mv, [A("ctl", ctl[0]), A("ctl", ctl[1])])
    plan("spotbugs|0|a/target/spotbugsXml.xml", "noop")
    sr(d)
    expect(p, "second report unchanged", d, False, 1)
    steps = [s for s in lint_steps(d) if s.get("tool") == "spotbugs" and s.get("run_id") == "SR-2"]
    if not steps or steps[0].get("fixed") != 0:
        p.append("fixed credit given for a path the run did not rewrite: %r" % ([s.get("fixed") for s in steps],))
    plan("noop", "spotbugs|0|b/target/spotbugsXml.xml")
    sr(d)
    expect(p, "both rewritten", d, True)
    return not p, "; ".join(p) or "per report path: a multi-module tool is lifted only when every red path was rewritten clean"


def case47():
    """transition row 6: the tool is DROPPED from static_commands -> STAYS"""
    p = []
    d = ran_then(pyfixture, [mypy_ok2()], [A("ruff", 1), MYPY_OK()], ignore_cfg=True)
    expect(p, "row", d, False)
    return not p, "; ".join(p) or "a dropped tool keeps its red"


def case48():
    """transition row 7: the override is RE-POINTED to a new clean path -> the old path keeps its red; rewriting the old path clean lifts it"""
    p = []
    d = ran(mv, [A("put", "reports/r1.json", RUFF1, 0)], reports={"ruff": "reports/r1.json"}, rtype="python")
    expect(p, "precondition", d, False, 1)
    again(d, [A("put", "reports/r2.json", "[]", 0)], reports={"ruff": "reports/r2.json"})
    expect(p, "re-pointed", d, False)
    again(d, [A("put", "reports/r1.json", "[]", 0)], reports={"ruff": "reports/r1.json"})
    current, floor, f = both_static(d)          # ADR-083: r2.json, left by the older declaration, is code no run has seen yet
    if current or "reports/r2.json" not in floor or "invalidated" not in floor:
        p.append("old path rewritten clean beside a leftover report: readiness current=%r, floor %r (want both to refuse)" % (current, floor))
    if not f.get("gated_open"):
        p.append("the red was lifted by a run that is not current: %r" % (f,))
    sr(d)
    expect(p, "old path rewritten clean", d, True)
    return not p, "; ".join(p) or ("a re-pointed override leaves the old path red until a run current for readiness and the floor rewrote that path clean")


def case49():
    """transition row 8: the analyzer exits 0 and writes nothing -> STAYS"""
    p = []
    d = ran_then(pyfixture, [A("noop"), mypy_ok2()], [A("ruff", 1), MYPY_OK()], ignore_cfg=True)
    expect(p, "row", d, False)
    return not p, "; ".join(p) or "exit 0 with no report never lifts"


def case50():
    """transition row 9 (JD3-02, IM3-03): a REJECTED report never lifts and its command is `missing`: empty from a failed command, zero findings
    from a failed command, mypy without a summary, a summary claiming N errors with fewer than N parsed -- the output names the file and why;
    the --show-error-end and module-level forms are findings"""
    p = []
    bad = (("empty+failed", A("emptyfail", "reports/mypy.txt"), "empty"),
           ("zero findings+failed", A("put", "reports/mypy.txt", "'mypy' is not recognized", 1), "summary"),
           ("no summary, exit 0", A("put", "reports/mypy.txt", "nothing to report", 0), "summary"),
           ("Found 2, none parsed", A("put", "reports/mypy.txt", "Found 2 errors in 1 file (checked 1 source file)", 0), "claims"),
           ("Found 2, one parsed", A("put", "reports/mypy.txt", "src/m.py:1: error: x  [a]" + NL + "Found 2 errors in 1 file", 0), "claims"),
           ("truncated after a warning, no summary", A("put", "reports/mypy.txt", "src/m.py:1: warning: x  [a]", 0), "summary"))
    for label, cmd, word in bad:
        d = ran(pyfixture, [A("put", "reports/mypy.txt", MYPY_RED, 1)], ignore_cfg=True)
        r = again(d, [cmd])
        rec = (runs(d) or [{}])[-1]
        out = r.stdout
        if len(rec.get("missing") or []) != 1:
            p.append("%s: the refused command is not missing: %r" % (label, rec.get("missing")))
        if "reports/mypy.txt" not in out or word not in out:
            p.append("%s: the output does not name the file and the reason (%r): %r" % (label, word, out[-200:]))
        expect(p, label, d, False)
    for label, body in (("--show-error-end", "src/m.py:3:5:3:9: error: bad  [assignment]" + NL + "Found 1 error in 1 file"),
                        ("module-level", 'src/m.py: error: Duplicate module named "m"' + NL + "Found 1 error in 1 file")):
        d = ran(pyfixture, [A("put", "reports/mypy.txt", body, 1)])
        steps = lint_steps(d)
        if [s.get("gated_reported") for s in steps] != [1]:
            p.append("%s: not parsed as a finding: %r" % (label, [(s.get("tool"), s.get("gated_reported")) for s in steps]))
    bom = b"\xef\xbb\xbfSuccess: no issues found in 1 source file".hex()          # PowerShell 5.1 `Out-File -Encoding utf8` writes a BOM
    d = pyfixture([A("putbytes", "reports/mypy.txt", bom, 0)])
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    if r.returncode != 0 or rec.get("missing") or [s.get("reported") for s in lint_steps(d)] != [0]:
        p.append("a BOM-prefixed clean report was not accepted: exit %r missing %r" % (r.returncode, rec.get("missing")))
    return not p, "; ".join(p) or "a refused or truncated report never lifts, its command is missing and the output names file and reason; the wider mypy forms and a BOM clean report parse"


def case51():
    """transition row 9b (IM3-01): a refused report makes ITS command missing even when another command of the run wrote a report"""
    p = []
    d = pyfixture([A("ruff", 0), A("put", "reports/mypy.txt", "'mypy' is not recognized", 0)])
    r = sr(d)
    rec = (runs(d) or [{}])[-1]
    txt = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    if [m.get("index") for m in rec.get("missing") or []] != [1]:
        p.append("the refused mypy command is not the one missing: %r" % ([m.get("index") for m in rec.get("missing") or []],))
    if "static missing" not in txt:
        p.append("the floor does not read the run as incomplete: %r" % ([x for x in txt.splitlines() if "completion floor" in x],))
    if "reports/mypy.txt" not in r.stdout:
        p.append("the output does not name the refused file: %r" % (r.stdout[-200:],))
    return not p, "; ".join(p) or "ruff clean + mypy refused: the run is not complete, the floor reads missing"


def case52():
    """transition row 10: the run is PARTIAL (a declared command missing) although the path was rewritten clean -> STAYS"""
    p = []
    d = ran_then(mv, [sp(0), A("exit", 3)], [sp(1)])
    expect(p, "row", d, False)
    return not p, "; ".join(p) or "a partial run never lifts"


def case53():
    """transition row 11: the run is STALE (source changed after it) -> the red STAYS, counted and worded as a stale run's red (no run lifted it)"""
    p = []
    d = ran(mv, [sp(1)])
    write(os.path.join(d, "src", "main", "java", "App.java"), "class App { int v; }" + NL)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "code")
    expect(p, "row", d, False, 1)
    g, sb, _nb = verdict(d)
    if not sb:
        p.append("the text does not say the red still blocks")
    ok, reasons, _e = conv_reasons(d)
    if ok or not any("another tree" in x and "lifted it" not in x for x in reasons):
        p.append("the reason does not name a stale run: %r" % (reasons,))
    f, _ = facts(d)
    if f.get("static_unmeasured") is not True:
        p.append("a stale run still measures static: %r" % (f.get("static_unmeasured"),))
    return not p, "; ".join(p) or "a stale run's red keeps blocking (gated_open and the text), worded as made at another tree"


def case54():
    """transition row 12: the declaration changed after the run (digest differs) -> the red STAYS"""
    p = []
    d = ran(mv, [sp(1)])
    c = json.loads(read(os.path.join(d, "uscha.config.json")))
    c["repos"][0]["static_commands"] = [sp(1), A("noop")]
    write(os.path.join(d, "uscha.config.json"), json.dumps(c) + NL)
    expect(p, "row", d, False, 1)
    g, sb, _nb = verdict(d)
    if not sb:
        p.append("the text does not say the red still blocks")
    f, _ = facts(d)
    if f.get("static_unmeasured") is not True:
        p.append("a run of another declaration measures static: %r" % (f.get("static_unmeasured"),))
    return not p, "; ".join(p) or "a run whose declaration digest differs from the declaration now is not current: its red keeps blocking"


@templated
def ingest_red_fixture(commands):
    d = mv(commands)
    write(os.path.join(d, "a", "target", "spotbugsXml.xml"), SPOTBUGS_XML)
    run_engine(ENG, d, "ingest-gate", "--ledger", "QA-LEDGER.json", "--repo", REPO, "--iteration", "1")
    return d


def case55():
    """transition row 13: an ingest-gate red, then a static-run that writes THAT path clean -> LIFTS"""
    p = []
    d = ingest_red_fixture([sp(0, "a")])
    expect(p, "precondition", d, False, 1)
    sr(d)
    expect(p, "row", d, True)
    return not p, "; ".join(p) or "an ingest-gate red is lifted by a run that rewrites its path clean"


def case56():
    """transition row 14: an ingest-gate red, then a static-run that writes ANOTHER path clean -> STAYS"""
    p = []
    d = ingest_red_fixture([sp(0, "b")])
    sr(d)
    expect(p, "row", d, False)
    return not p, "; ".join(p) or "an ingest-gate red stays when the run wrote another path"


def case57():
    """transition row 15 (pending owner decision): an `ingest-gate --combined` red (python-qa-gate) -> STAYS; the reason does not say static-run clears it"""
    p = []
    d = pyfixture([A("ruff", 0), MYPY_OK()], ignore_cfg=True)
    write(os.path.join(d, "reports", "ruff.json"), RUFF1)
    run_engine(ENG, d, "ingest-gate", "--ledger", "QA-LEDGER.json", "--repo", REPO, "--iteration", "1", "--combined")
    sr(d)
    expect(p, "row", d, False)
    ok, reasons, _e = conv_reasons(d)
    mine = [x for x in reasons if "python-qa-gate" in x]
    if ok or not mine:
        p.append("converged does not name the combined red: %r" % (reasons,))
    if any("run static-run to clear it" in x for x in mine) or not any("floor-exception" in x for x in mine):
        p.append("the reason promises an exit that does not exist: %r" % (mine,))
    return not p, "; ".join(p) or "a combined red stays; the reason names the exit that exists"


def human(d, *argv):
    saved = dict((k, os.environ.pop(k)) for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT") if k in os.environ)   # a human's own terminal
    try:
        return run_engine(ENG, d, "floor-exception", "--ledger", "QA-LEDGER.json", "--repo", REPO, "--tool", "static", *argv)
    finally:
        os.environ.update(saved)


def case58():
    """amendment G, transition row 16: an in-force human `floor-exception --tool static` SUSPENDS the static red everywhere (gated_open, text,
    converged, the score) and names the exception id; a pending agent request suspends nothing"""
    p = []
    d = ran_then(pyfixture, [mypy_ok2()], [A("ruff", 1), MYPY_OK()], ignore_cfg=True)
    expect(p, "precondition", d, False)
    d2 = ran_then(pyfixture, [mypy_ok2()], [A("ruff", 1), MYPY_OK()], ignore_cfg=True)
    human(d2, "--reason", "agent asks", "--requested-by", "agent")
    expect(p, "pending agent request", d2, False)
    r = human(d, "--reason", "analyzer retired", "--requested-by", "owner")
    if r.returncode != 0:
        p.append("the human exception was refused: %r" % ((r.stdout + r.stderr)[-160:],))
    f, dims = facts(d)
    txt = read_engine(d, "readiness", "--ledger", "QA-LEDGER.json").stdout
    ok, reasons, _e = conv_reasons(d)
    if f.get("gated_open") or "still block" in txt:
        p.append("the exception did not suspend the red: gated_open %r still-block %r" % (f.get("gated_open"), "still block" in txt))
    if "FE-1" not in txt or (f.get("static_exception") or {}).get("id") != "FE-1":
        p.append("readiness does not name the exception: fact %r" % (f.get("static_exception"),))
    if any("static-gate" in x for x in reasons):
        p.append("converged still counts the red: %r" % (reasons,))
    if dims.get("static_gate") != 1.0:
        p.append("the score still reads the red: static_gate %r" % (dims.get("static_gate"),))
    return not p, "; ".join(p) or "an in-force static exception suspends the red in gated_open, the text, converged and the score, naming FE-1; a pending one suspends nothing"


def case59():
    """amendment G, transition row 17: a code commit INVALIDATES the exception -> the red STAYS again"""
    p = []
    d = ran_then(pyfixture, [mypy_ok2()], [A("ruff", 1), MYPY_OK()], ignore_cfg=True)
    human(d, "--reason", "analyzer retired", "--requested-by", "owner")
    expect(p, "precondition: suspended", d, True)
    write(os.path.join(d, "src", "m.py"), "v = 2" + NL)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "code")
    expect(p, "after a code commit", d, False)
    return not p, "; ".join(p) or "the exception died with the code commit and the red blocks again"


def case60():
    """transition row 18 (JD4-01): a red RECORDED WITHOUT per-path results (older than this rule) is never lifted by another run: two modules, the record
    stripped of report_gated/report_unchanged, module a's report deleted, b written clean -> STAYS (its exit is the human exception)"""
    p = []
    ctl = [os.path.join(tmp(), "slot%d.txt" % i) for i in (1, 2)]

    def plan(a, b):
        write(ctl[0], a + NL)
        write(ctl[1], b + NL)
    plan("spotbugs|1|a/target/spotbugsXml.xml", "spotbugs|0|b/target/spotbugsXml.xml")
    d = ran(mv, [A("ctl", ctl[0]), A("ctl", ctl[1])])
    led = ledger(d)
    for st in led["repos"][REPO]["iterations"]:
        st.pop("report_gated", None)
        st.pop("report_unchanged", None)
    led.pop("integrity", None)
    write(os.path.join(d, "QA-LEDGER.json"), json.dumps(led))
    expect(p, "precondition: the stripped record is red", d, False, 1)
    plan("rm|a/target/spotbugsXml.xml", "spotbugs|0|b/target/spotbugsXml.xml")
    sr(d)
    expect(p, "row", d, False, 1)
    f, _ = facts(d)
    how = " ".join(u.get("how", "") for u in f.get("static_unwitnessed") or [] if u.get("tool") == "spotbugs")
    if "floor-exception" not in how or "run static-run" in how:
        p.append("the message does not say only the human exception clears it: %r" % (how,))
    return not p, "; ".join(p) or "a record with no per-path results is never lifted by a vanished report plus a clean sibling; the message names only the human exception"


def case61():
    """transition row 19 (JD4-03): a red lifted by a clean run REOPENS when that run goes stale, and the reason says so (the red may already be fixed)"""
    p = []
    d = ran_then(mv, [sp(0)], [sp(1)])
    expect(p, "precondition: lifted", d, True)
    write(os.path.join(d, "src", "main", "java", "App.java"), "class App { int v; }" + NL)
    git(d, "add", "-A")
    git(d, "commit", "-q", "-m", "code")
    expect(p, "row", d, False, 1)
    ok, reasons, _e = conv_reasons(d)
    mine = [x for x in reasons if "spotbugs" in x]
    if not mine or "no newer complete run lifted" in mine[0] or "no longer current" not in mine[0] or "run static-run" not in mine[0]:
        p.append("the reason does not say the lifting run is stale: %r" % (mine,))
    f, _ = facts(d)
    why = " ".join(u.get("why", "") for u in f.get("static_unwitnessed") or [])
    if "no longer current" not in why:
        p.append("the readiness fact does not say it: %r" % (why,))
    # the lifting run went stale because the declaration changed (the analyzer dropped): the wording says to re-declare it (JD5-03)
    d2 = ran_then(mv, [sp(0)], [sp(1)])
    c = json.loads(read(os.path.join(d2, "uscha.config.json")))
    c["repos"][0]["static_commands"] = [sp(0), A("noop")]
    write(os.path.join(d2, "uscha.config.json"), json.dumps(c) + NL)
    f2, _ = facts(d2)
    how2 = " ".join(u.get("how", "") for u in f2.get("static_unwitnessed") or [])
    if "re-declare" not in how2 or "SR-2" not in how2:
        p.append("a lift that went stale by a declaration change does not say to re-declare: %r" % (how2,))
    # a PARTIAL run never lifted anything: when it goes stale nobody may say it did (JD5-03)
    d3 = ran_then(mv, [sp(0), A("exit", 3)], [sp(1)])
    write(os.path.join(d3, "src", "main", "java", "App.java"), "class App { int v; }" + NL)
    git(d3, "add", "-A")
    git(d3, "commit", "-q", "-m", "code")
    f3, _ = facts(d3)
    txt3 = " ".join(u.get("why", "") + " " + u.get("how", "") for u in f3.get("static_unwitnessed") or [])
    if "lifted it" in txt3 or "no longer current" in txt3:
        p.append("a partial run is credited with a lift: %r" % (txt3,))
    return not p, "; ".join(p) or "a lift that went stale reopens the red, worded as a stale lifting run (re-declare when the declaration changed; a partial run never lifted)"


def legacy_fixture(strip_clean):
    """a 2.27-shaped ledger: an ingest-gate red, then an ingest-gate clean of the same tool, with the per-path results stripped from the red
    record (and from the clean one when `strip_clean`); a record written by 2.28 always carries them"""
    d = ingest_red_fixture([sp(0, "a")])
    path = os.path.join(d, "a", "target", "spotbugsXml.xml")
    write(path, '<BugCollection version="4.8"></BugCollection>')
    run_engine(ENG, d, "ingest-gate", "--ledger", "QA-LEDGER.json", "--repo", REPO, "--iteration", "1")
    led = ledger(d)
    steps = [x for x in led["repos"][REPO]["iterations"] if x.get("category") == "static-gate"]
    for x in steps[:2] if not strip_clean else steps:
        x.pop("report_gated", None)
        x.pop("report_unchanged", None)
    led.pop("integrity", None)
    write(os.path.join(d, "QA-LEDGER.json"), json.dumps(led))
    return d


def case62():
    """transition row 20 (CR6-01, migration): a ledger written before 2.28 keeps its verdicts -- a legacy red is superseded by a LATER legacy clean
    record of the same tool (LIFTS); a 2.28 clean ingest-gate record (it carries per-path data) never supersedes a legacy red (STAYS)"""
    p = []
    d = legacy_fixture(True)
    expect(p, "legacy red then legacy clean", d, True)
    d2 = legacy_fixture(False)
    expect(p, "legacy red then 2.28 clean", d2, False, 1)
    return not p, "; ".join(p) or "a legacy red is superseded by a later legacy clean record only; a 2.28 record does not"


def case63():
    """transition row 21 (JD5-02): a red path ABSENT from disk (a clean build) is cleared by a declared command that writes it again; while it is absent
    the message says so and still lists the other open paths"""
    p = []
    ctl = [os.path.join(tmp(), "slot%d.txt" % i) for i in (1, 2)]

    def plan(a, b):
        write(ctl[0], a + NL)
        write(ctl[1], b + NL)
    plan("spotbugs|1|a/target/spotbugsXml.xml", "spotbugs|1|b/target/spotbugsXml.xml")
    d = ran(mv, [A("ctl", ctl[0]), A("ctl", ctl[1])])
    os.remove(os.path.join(d, "a", "target", "spotbugsXml.xml"))
    plan("noop", "spotbugs|1|b/target/spotbugsXml.xml")
    sr(d)
    expect(p, "absent", d, False, 2)
    f, _ = facts(d)
    how = " ".join(u.get("how", "") for u in f.get("static_unwitnessed") or [] if u.get("tool") == "spotbugs")
    if "absent" not in how or "declared command writes it again" not in how or "b/target/spotbugsXml.xml" not in how:
        p.append("the message does not say the report is absent and keep the other open path: %r" % (how,))
    if "no run can rewrite" in how:
        p.append("the message still says no run can rewrite it: %r" % (how,))
    plan("spotbugs|0|a/target/spotbugsXml.xml", "spotbugs|0|b/target/spotbugsXml.xml")
    sr(d)
    expect(p, "written again", d, True)
    return not p, "; ".join(p) or "an absent report is cleared by a declared command that writes it clean; the message names the absence and the other open paths"


def run_case(fn):
    """(verdict, why): a broken case is RED, never a silent pass; T229_VERBOSE adds the case's own wall time"""
    t0 = time.time()
    try:
        v, w = fn()
    except Exception as exc:
        v, w = False, "case raised %s: %s" % (type(exc).__name__, exc)
    return v, w + (" [%.1fs]" % (time.time() - t0) if os.environ.get("T229_VERBOSE") else "")


CASES = [("AC-SR-01", case01), ("AC-SR-02", case02), ("AC-SR-03", case03), ("AC-SR-04", case04),
         ("AC-SR-05", case05), ("AC-SR-06", case06), ("AC-SR-07", case07), ("AC-SR-08", case08),
         ("AC-SR-09", case09), ("AC-SR-10", case10), ("AC-SR-11", case11), ("AC-SR-12", case12),
         ("AC-SR-13", case13), ("AC-SR-14", case14), ("AC-SR-15", case15), ("AC-SR-16", case16),
         ("AC-SR-17", case15b), ("AC-SR-18", case18), ("AC-SR-19", case19), ("AC-SR-20", case20),
         ("AC-SR-21", case21), ("AC-SR-22", case22),
         ("AC-SR-24", case24), ("AC-SR-25", case25), ("AC-SR-26", case26),
         ("AC-SR-29", case29), ("AC-SR-30", case30), ("AC-SR-31", case31), ("AC-SR-32", case32), ("AC-SR-33", case33),
         ("AC-SR-34", case34), ("AC-SR-35", case35), ("AC-SR-36", case36), ("AC-SR-37", case37), ("AC-SR-38", case38),
         ("AC-SR-39", case39), ("AC-SR-40", case40), ("AC-SR-41", case41),
         ("AC-SR-42", case42), ("AC-SR-43", case43), ("AC-SR-44", case44), ("AC-SR-45", case45), ("AC-SR-46", case46),
         ("AC-SR-47", case47), ("AC-SR-48", case48), ("AC-SR-49", case49), ("AC-SR-50", case50), ("AC-SR-51", case51),
         ("AC-SR-52", case52), ("AC-SR-53", case53), ("AC-SR-54", case54), ("AC-SR-55", case55), ("AC-SR-56", case56),
         ("AC-SR-57", case57), ("AC-SR-58", case58), ("AC-SR-59", case59), ("AC-SR-60", case60), ("AC-SR-61", case61), ("AC-SR-62", case62), ("AC-SR-63", case63)]
for ac, fn in CASES:
    res[ac], why[ac] = run_case(fn)
# the criteria the model replays are emitted as res["AC-..."] one by one (tools/model-check.py reads exactly that shape)
res["AC-SR-23"], why["AC-SR-23"] = run_case(case23)
res["AC-SR-27"], why["AC-SR-27"] = run_case(case27)
res["AC-SR-28"], why["AC-SR-28"] = run_case(case28)
for _t in TMPS:
    st.rmtree_robust(_t)
sidecar(kit, ".static-run-cases.json", res)
sidecar(kit, ".static-run-cost.json", {"engine_calls": ENGINE_CALLS[0], "cases": len(res)})
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T229_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
