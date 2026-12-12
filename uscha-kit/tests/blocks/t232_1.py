import ast, contextlib, hashlib, importlib.util, inspect, io, json, os, re, shutil, subprocess, sys, tempfile
kit = os.path.abspath(sys.argv[1])
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
REL = os.path.join(root, "tools", "release.py")
MCW = os.path.join(root, "tools", "model-check.py")
NL = chr(10)
PY = sys.executable
OWN = tempfile.mkdtemp(prefix="uscha-kl-")           # everything this block makes lives under one directory it removes at the end
res, why = {}, {}
N = [0]

# AC-KL-01: the 2.28.2 T229 made BASE_CALLS engine subprocess invocations -- every subprocess.run whose argv names qa_ledger.py, counted
# over the whole block by the same counter T229 carries now (measured once, by splicing that counter into `git show v2.28.2:` of the
# block). It asserted the 63 ids below. Now T229 counts its own invocations and writes them where this case reads them.
BASE_CALLS = 531
BASE_IDS = ["AC-SR-%02d" % i for i in range(1, 64)]
BASE_APPENDS = 193                                   # `p.append(` sites of t229_1.py at 2.28.2: a proxy for "every assertion is still there"


def fresh(label):
    N[0] += 1
    d = os.path.join(OWN, "%s-%d" % (label, N[0]))
    os.makedirs(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def git(d, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"] + list(a), cwd=d,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


def load_release(repo, state):
    """tools/release.py as a module, pointed at a fixture repo: the block never runs the real ritual, a nested suite or TLC"""
    N[0] += 1
    spec = importlib.util.spec_from_file_location("uscha_release_t232_%d" % N[0], REL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.REPO, mod.STATE = repo, state
    return mod


def fake_py(ver):
    """a stand-in interpreter that only answers --version"""
    d = fresh("py")
    if os.name == "nt":
        p = os.path.join(d, "python.cmd")
        write(p, "@echo off" + NL + "echo Python %s" % ver + NL + "exit /b 0" + NL)
    else:
        p = os.path.join(d, "python")
        write(p, "#!/bin/sh" + NL + "echo 'Python %s'" % ver + NL)
        os.chmod(p, 0o755)
    return p


FAKE_SUITE = NL.join(["#!/bin/bash", 'echo "suite PYTHON=$PYTHON" >> calls.log',
                      '[ -f silent.txt ] || { echo "RESULT: 5 ok - 0 fail"; echo "ACCEPTANCE: 3/3 criteria"; }',
                      'exit "$(cat suite-exit.txt 2>/dev/null || echo 0)"', ""])
FAKE_MC = NL.join(["import os, sys",
                   "open('calls.log', 'a').write('models ' + ' '.join(sys.argv[1:]) + chr(10))",
                   "if os.path.exists('models-out.txt'):",
                   "    sys.stdout.write(open('models-out.txt').read())",
                   "sys.exit(int(open('models-exit.txt').read()) if os.path.exists('models-exit.txt') else 0)", ""])
PLACEHOLDER = "Suite: __SUITE__ checks " + chr(183) + " 0 fail; acceptance __ACC__."
_BASE = []


def base_repo():
    """a git repo + a bare origin where step 1 passes, whose suite and model-check are stand-ins that log what ran"""
    if _BASE:
        return _BASE[0]
    d = fresh("rel")
    write(os.path.join(d, "uscha-kit", "tests", "smoke-engine.sh"), FAKE_SUITE)
    write(os.path.join(d, "tools", "model-check.py"), FAKE_MC)
    write(os.path.join(d, "uscha-kit", "CHANGELOG-1.0.1.md"), "# 1.0.1" + NL + NL + PLACEHOLDER + NL)
    write(os.path.join(d, "README.md"), "a repo" + NL)
    for a in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "base"]):
        git(d, *a)
    bare = fresh("origin")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main"], cwd=bare, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    git(d, "remote", "add", "origin", bare)
    git(d, "push", "-q", "-u", "origin", "main")
    git(d, "checkout", "-q", "-b", "wip/1.0.1")
    _BASE.append(d)
    return d


def clone(src):
    d = fresh("fx")
    shutil.rmtree(d)
    shutil.copytree(src, d)
    return d


def calls(d):
    p = os.path.join(d, "calls.log")
    return read(p).splitlines() if os.path.isfile(p) else []


def run_main(d, argv, py38=None, suite_exit=0, models_exit=0, models_out="", silent=False):
    """release.main(argv) over fixture repo `d`: (exit code, stdout, the state file, what the stand-ins logged)"""
    if silent:
        write(os.path.join(d, "silent.txt"), "1")                 # the stand-in suite prints no summary line
    write(os.path.join(d, "suite-exit.txt"), str(suite_exit))
    write(os.path.join(d, "models-exit.txt"), str(models_exit))
    write(os.path.join(d, "models-out.txt"), models_out)
    st_path = os.path.join(fresh("state"), "state.json")
    mod = load_release(d, st_path)
    buf, code = io.StringIO(), 0
    old = os.environ.get("USCHA_PY38")
    if py38 is None:
        os.environ.pop("USCHA_PY38", None)
    else:
        os.environ["USCHA_PY38"] = py38
    try:
        with contextlib.redirect_stdout(buf):
            try:
                mod.main(argv)
            except SystemExit as ex:
                code = ex.code if isinstance(ex.code, int) else 1
    finally:
        if old is None:
            os.environ.pop("USCHA_PY38", None)
        else:
            os.environ["USCHA_PY38"] = old
    state = json.loads(read(st_path)) if os.path.isfile(st_path) else {}
    return code, buf.getvalue(), state, calls(d)


V = ["1.0.1", "--to-step", "1"]
SKIP = ["--skip-py38", "t232 no py38 here", "--skip-models", "t232 no java here"]
OK38 = None                                            # a fake 3.8 interpreter, made on first use


def py38_ok():
    global OK38
    if OK38 is None:
        OK38 = fake_py("3.8.20")
    return OK38


def need_release():
    return None if os.path.isfile(REL) else (None, "tools/release.py is absent (an extracted kit): the ritual is unmeasurable")


def missing_api(*names):
    m = load_release(base_repo(), os.path.join(OWN, "s.json"))
    gone = [n for n in names if not hasattr(m, n)]
    return "tools/release.py has no " + ", ".join(gone) if gone else None


# ----------------------------------------------------------------------------------------------------------------------------
def case01():
    """T229 makes >= 30 % fewer engine subprocess invocations than at 2.28.2 and asserts every AC-SR id it asserted then"""
    p = []
    side = os.path.join(kit, "reports", "junit")
    cost_p, cases_p = os.path.join(side, ".static-run-cost.json"), os.path.join(side, ".static-run-cases.json")
    if not os.path.isfile(cost_p):
        return False, "T229 recorded no cost (.static-run-cost.json): it runs before this block and counts its engine invocations"
    cost = json.loads(read(cost_p))
    n = cost.get("engine_calls")
    limit = BASE_CALLS * 7 // 10
    if not isinstance(n, int) or n > limit:
        p.append("T229 made %r engine invocations, the budget is %d (70 %% of %d at 2.28.2)" % (n, limit, BASE_CALLS))
    if cost.get("cases") != len(BASE_IDS):
        p.append("the cost covers %r cases, 2.28.2 ran %d" % (cost.get("cases"), len(BASE_IDS)))
    if os.path.isfile(cases_p):
        got = json.loads(read(cases_p))
        for i in BASE_IDS:
            if i not in got:
                p.append("%s is no longer asserted" % i)
            elif got[i] is not True and not (got[i] is None and not os.path.isfile(os.path.join(root, "README.md"))):
                p.append("%s reads %r" % (i, got[i]))
    else:
        p.append("T229 wrote no verdicts")
    src = read(os.path.join(kit, "tests", "blocks", "t229_1.py"))
    if src.count("p.append(") < BASE_APPENDS:
        p.append("t229_1.py has %d assertion sites, 2.28.2 had %d" % (src.count("p.append("), BASE_APPENDS))
    return not p, "; ".join(p) or "T229: %d engine invocations against 531 at 2.28.2 (budget %d), all 63 ids asserted, no assertion site dropped" % (n, limit)


# -- static step (I10) -------------------------------------------------------------------------------------------------------
AN = NL.join(["import os, sys", "mode = sys.argv[1]",
              "if mode == 'ruff':",
              "    n = int(sys.argv[2])",
              "    os.makedirs('reports', exist_ok=True)",
              "    open('reports/ruff.json', 'w').write('[' + ','.join('{\"code\":\"S101\",\"filename\":\"src/m.py\",\"location\":{\"row\":%d}}' % (i + 1) for i in range(n)) + ']')",
              "if mode == 'noisy':",
              "    print('{\"tool\": \"noise\"}')",
              "    os.makedirs('reports', exist_ok=True)",
              "    open('reports/ruff.json', 'w').write('[]')",
              "", ""])


def an_script():
    d = fresh("an")
    write(os.path.join(d, "an.py"), AN)
    return os.path.join(d, "an.py")


def static_repo(commands, extra=()):
    """a real git repo with the real engine's ledger, a python repo `uscha` declaring `commands` (and `extra` repos beside it)"""
    d = fresh("sr")
    write(os.path.join(d, ".gitignore"), NL.join([".uscha-release-state.json", "__pycache__/", ".uscha/", "QA-LEDGER*.json.lock",
                                                    "QA-LEDGER*.json.*.tmp", "QA-LEDGER*.json.recovery-*", ""]))
    write(os.path.join(d, "src", "m.py"), "v = 1" + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL)
    write(os.path.join(d, "uscha-kit", "CHANGELOG-1.0.1.md"), "# 1.0.1" + NL + NL + PLACEHOLDER + NL)
    entry = {"name": "uscha", "path": ".", "type": "python"}
    if commands is not None:
        entry["static_commands"] = commands
    write(os.path.join(d, "uscha.config.json"), json.dumps({"project": "rl", "defaults": {"acceptance_file": "ACCEPTANCE.md"},
                                                            "repos": [entry] + list(extra), "integration": {"enabled": False}}))
    for a in (["init", "-q", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
              ["config", "commit.gpgsign", "false"]):
        git(d, *a)
    r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    assert r.returncode == 0, r.stdout + r.stderr
    git(d, "add", "-A")
    git(d, "commit", "-qm", "base")
    return d


def run_static(d):
    """(the refusal or None, stdout) of release.run_static over `d`"""
    mod = load_release(d, os.path.join(OWN, "s.json"))
    buf = io.StringIO()
    refusal = None
    with contextlib.redirect_stdout(buf):
        try:
            mod.run_static(False)
        except mod.Refused as exc:
            refusal = exc
    return refusal, buf.getvalue()


def case02():
    """step 5 runs static-run for every repo that declares static_commands, after the suite's test-run, and the record is in X+1"""
    gone = need_release() or missing_api("run_static")
    if isinstance(gone, tuple):
        return gone
    if gone:
        return False, gone
    p = []
    d = static_repo([[PY, an_script(), "ruff", "0"]])
    x_sha = git(d, "rev-parse", "HEAD").stdout.strip()
    when = git(d, "log", "-1", "--format=%cI", "HEAD").stdout.strip()
    mod = load_release(d, os.path.join(OWN, "s.json"))
    args = mod.build_parser().parse_args(["1.0.1"])
    buf = io.StringIO()
    code = None
    with contextlib.redirect_stdout(buf):
        try:
            mod.step5(args, False, {"code_commit": {"sha": x_sha, "committed": when},
                                    "suite": {"checks": 7, "fails": 0, "acceptance": "5/5"}})
        except mod.Refused as exc:
            code = "%s: %s" % (exc.inv, exc)
    if code:
        return False, "step 5 refused: " + code[:240]
    names = git(d, "show", "--name-only", "--format=%s", "HEAD").stdout.split(NL)
    if not names or not names[0].startswith("chore(ledger): 1.0.1"):
        p.append("HEAD is not the X+1 commit: %r" % (names[:1],))
    if "QA-LEDGER.json" not in names:
        p.append("X+1 does not carry the ledger: %r" % (names,))
    led = json.loads(git(d, "show", "HEAD:QA-LEDGER.json").stdout or "{}")
    runs = led.get("static_runs") or []
    if len(runs) != 1 or runs[-1].get("status") != "COMPLETED" or runs[-1].get("repo") != "uscha":
        p.append("the ledger of X+1 holds %r" % ([(r.get("id"), r.get("status"), r.get("repo")) for r in runs],))
    elif runs[-1].get("commit") != x_sha:
        p.append("the static run was made at %s, X is %s" % (str(runs[-1].get("commit"))[:7], x_sha[:7]))
    if "static-run" not in buf.getvalue() and "I10" not in buf.getvalue():
        p.append("step 5 does not say it ran the static step: %r" % (buf.getvalue()[-160:],))
    # the order: the static step is the first thing step 5 does, before the readiness record and the commit
    src = inspect.getsource(mod.step5)
    i_static, i_ready = src.find("run_static("), src.find('"readiness"')
    if i_static < 0 or i_ready < 0 or i_static > i_ready:
        p.append("step5 does not call run_static before it records readiness")
    return not p, "; ".join(p) or "step 5 ran static-run for the declaring repo before the readiness record; the COMPLETED run at X is in the ledger X+1 commits"


def case03():
    """a static-run that is not COMPLETED, or that leaves a gated finding, is a refusal naming I10; a repo with no static_commands is named and skipped"""
    gone = need_release() or missing_api("run_static")
    if isinstance(gone, tuple):
        return gone
    if gone:
        return False, gone
    p = []
    an = an_script()
    for label, cmds, word in (("a gated finding", [[PY, an, "ruff", "2"]], "gated"),
                              ("no report born", [[PY, an, "noop"]], "NO_REPORT"),
                              ("a command that cannot start", [["uscha-no-such-analyzer-xyz", "--go"]], "FAILED")):
        d = static_repo(cmds)
        refusal, out = run_static(d)
        if refusal is None or refusal.inv != "I10":
            p.append("%s: %r" % (label, refusal if refusal is None else "%s: %s" % (refusal.inv, refusal)))
        elif word not in str(refusal):
            p.append("%s: the refusal does not say %r: %s" % (label, word, str(refusal)[:160]))
    # a COMPLETED run that names a `missing` command is refused too: the floor does not accept it (a second command exits 3, writes no report)
    d = static_repo([[PY, an, "ruff", "0"], [PY, "-c", "import sys; sys.exit(3)"]])
    refusal, out = run_static(d)
    if refusal is None or refusal.inv != "I10":
        p.append("a run naming a missing command: %r" % (refusal if refusal is None else "%s: %s" % (refusal.inv, refusal)))
    elif "missing" not in str(refusal):
        p.append("a run naming a missing command: the refusal does not say `missing`: %s" % str(refusal)[:160])
    # CR-03: an analyzer that prints a line starting with `{` BEFORE the engine's record must not be read as the record
    d = static_repo([[PY, an, "noisy"]])
    refusal, out = run_static(d)
    if refusal is not None:
        p.append("a clean run whose analyzer printed a line starting with `{` was refused: %s: %s" % (refusal.inv, str(refusal)[:160]))
    # a clean run passes; a second repo with no static_commands is named and skipped, not refused
    other = {"name": "docs-site", "path": ".", "type": "node"}
    d = static_repo([[PY, an, "ruff", "0"]], extra=[other])
    refusal, out = run_static(d)
    if refusal is not None:
        p.append("a clean run was refused: %s: %s" % (refusal.inv, refusal))
    if "docs-site" not in out or "skip" not in out.lower():
        p.append("the repo with no static_commands is not named and skipped: %r" % (out[-200:],))
    if "uscha" not in out:
        p.append("the repo that ran is not named: %r" % (out[-200:],))
    return not p, "; ".join(p) or "a gated finding, NO_REPORT and FAILED each refuse naming I10; a clean run passes; a repo without static_commands is named and skipped"


def case04():
    """release.py --wait-ci polls 55 minutes, the value publish.yml waits"""
    gone = need_release()
    if gone:
        return gone
    p = []
    mod = load_release(base_repo(), os.path.join(OWN, "s.json"))
    dflt = inspect.signature(mod.wait_for_smoke).parameters["minutes"].default
    if dflt != 55:
        p.append("wait_for_smoke polls %r minutes by default" % (dflt,))
    seen = []
    real_sleep = mod.time.sleep
    mod.smoke_conclusion = lambda sha: (seen.append(1), ("in_progress", "none", "http://run"))[1]
    mod.time.sleep = lambda s: None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            mod.wait_for_smoke("a" * 40)
        p.append("a run that never completes did not refuse")
    except mod.Refused as exc:
        if exc.inv != "I8" or "55 minutes" not in str(exc):
            p.append("the refusal is %s: %s" % (exc.inv, str(exc)[:120]))
    finally:
        mod.time.sleep = real_sleep
    if len(seen) != 55:
        p.append("polled %d times, expected 55" % len(seen))
    s6 = ast.parse(inspect.getsource(mod.step6))
    for c in ast.walk(s6):
        if isinstance(c, ast.Call) and getattr(c.func, "id", None) == "wait_for_smoke" and (len(c.args) != 1 or c.keywords):
            p.append("step 6 passes its own number of minutes to wait_for_smoke")
    wf = os.path.join(root, ".github", "workflows", "publish.yml")
    if os.path.isfile(wf) and not re.search(r"\b55\b", read(wf)):
        p.append("publish.yml no longer waits 55 minutes: the two numbers disagree")
    return not p, "; ".join(p) or "wait_for_smoke polls 55 times by default, step 6 uses the default, and the refusal says 55 minutes"


def case05():
    """deep-shipped-wide.cfg lists INVARIANT StaticHolds; its manifest entry has a `measured` record whose inputs_sha256 matches the module and the config"""
    base = os.path.join(root, "docs", "quality-floor", "models")
    if not os.path.isfile(os.path.join(base, "models.json")):
        return None, "docs/quality-floor/models is not in this tree (an extracted kit): UNMEASURED"
    p = []
    cfg = read(os.path.join(base, "deep-shipped-wide.cfg"))
    if not re.search(r"^\s*INVARIANT\s+StaticHolds\s*$", cfg, re.M):
        p.append("deep-shipped-wide.cfg does not list INVARIANT StaticHolds")
    man = json.loads(read(os.path.join(base, "models.json")))
    ent = [c for c in man.get("configs", []) if c.get("cfg") == "deep-shipped-wide.cfg"]
    if len(ent) != 1:
        return False, "models.json carries %d entries for deep-shipped-wide.cfg" % len(ent)
    meas = ent[0].get("measured") or {}
    h = hashlib.sha256()
    for f in ("QualityFloor.tla", "deep-shipped-wide.cfg"):
        with open(os.path.join(base, f), "rb") as fh:
            h.update(fh.read())
        h.update(b"\0")
    if meas.get("inputs_sha256") != h.hexdigest():
        p.append("measured.inputs_sha256 is %r, the module and config hash to %s" % (meas.get("inputs_sha256"), h.hexdigest()))
    if not isinstance(meas.get("distinct_states"), int) or meas.get("distinct_states", 0) <= 0:
        p.append("measured.distinct_states is %r" % (meas.get("distinct_states"),))
    if meas.get("tlc") != "1.7.4" or not re.match(r"^\d{4}-\d\d-\d\d$", str(meas.get("date"))):
        p.append("measured.tlc/date are %r/%r" % (meas.get("tlc"), meas.get("date")))
    if "StaticHolds" not in str(ent[0].get("note", "")):
        p.append("the entry's note does not say the run now checks StaticHolds")
    return not p, "; ".join(p) or "the wide config checks StaticHolds and its recorded deep run is of exactly this module and config"


# -- model-check --manifest -----------------------------------------------------------------------------------------------
TLA = "---- MODULE M ----" + NL + "VARIABLE x" + NL + "Init == x = 0" + NL + "Next == x' = x" + NL + "Spec == Init /\\ [][Next]_x" + NL + "===="
FAKE_TLC = NL.join(["import sys",
                    "a = sys.argv[1:]",
                    "cfg = a[a.index('-config') + 1]",
                    "open('tlc.log', 'a').write(cfg + chr(10))",
                    "if cfg == 'vac.cfg':",
                    "    print('State 1: <Initial predicate>'); print('State 2: <Next>'); print('Error: Invariant Reach is violated.')",
                    "else:",
                    "    print('Model checking completed. No error has been found.')", ""])


def mc_feature(d, name, good=True):
    base = os.path.join(d, "docs", name, "models")
    write(os.path.join(base, "M.tla"), TLA)
    write(os.path.join(base, "safe.cfg"), "SPECIFICATION Spec" + NL + "INVARIANT Safe" + NL)
    write(os.path.join(base, "vac.cfg"), "SPECIFICATION Spec" + NL + "INVARIANT Reach" + NL)
    man = {"schema": "uscha/models@1", "adr": "ADR-001", "module": "M.tla" if good else "Gone.tla",
           "configs": [{"cfg": "safe.cfg", "tier": "ci", "expect": "no-error"},
                       {"cfg": "vac.cfg", "tier": "ci", "expect": "violated: Reach", "vacuity": True}]}
    write(os.path.join(base, "models.json"), json.dumps(man, indent=2))
    return "docs/%s/models/models.json" % name


def mc(d, *argv):
    r = subprocess.run([PY, ENG, "model-check", "--root", d, "--from-adr", "ADR-001"] + list(argv), cwd=d, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, universal_newlines=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr


def tlc_runs(d):
    p = os.path.join(d, "docs")
    n = []
    for a, _, fs in os.walk(p):
        if "tlc.log" in fs:
            n += read(os.path.join(a, "tlc.log")).split()
    return sorted(n)


def case06():
    """model-check --manifest PATH limits `check` and `--run` to the named manifests; an undeclared path is exit 2 naming it; without the flag nothing changes"""
    p = []
    d = fresh("mc")
    a, b = mc_feature(d, "a", True), mc_feature(d, "b", False)
    write(os.path.join(d, "NOTES.md"), "not a manifest" + NL)
    rc0, o0 = mc(d, "--strict-names")
    if rc0 != 1 or "2 manifest(s)" not in o0 or "docs/b/models/models.json" not in o0:
        p.append("without the flag: rc %r %r" % (rc0, o0[-200:]))
    rc_a, o_a = mc(d, "--manifest", a)
    if rc_a != 0 or "1 manifest(s)" not in o_a or "docs/b/" in o_a:
        p.append("--manifest a: rc %r %r" % (rc_a, o_a[-200:]))
    rc_b, o_b = mc(d, "--manifest", b)
    if rc_b != 1 or "1 manifest(s)" not in o_b or "Gone.tla" not in o_b:
        p.append("--manifest b: rc %r %r" % (rc_b, o_b[-200:]))
    rc_ab, o_ab = mc(d, "--manifest", a, "--manifest", b, "--strict-names")
    if (rc_ab, o_ab) != (rc0, o0):
        p.append("naming every manifest differs from naming none: %r vs %r" % (o_ab[-120:], o0[-120:]))
    for bad in ("docs/zzz/models/models.json", "NOTES.md"):
        rc_x, o_x = mc(d, "--manifest", bad)
        if rc_x != 2 or bad not in o_x:
            p.append("%s: rc %r, not exit 2 naming it: %r" % (bad, rc_x, o_x[-160:]))
    rc_j, o_j = mc(d, "--manifest", a, "--json")
    try:
        doc = json.loads(o_j)
    except ValueError:
        doc = {}
    if rc_j != 0 or doc.get("manifests") != 1 or doc.get("verdict") != "OK":
        p.append("--json --manifest a: rc %r %r" % (rc_j, doc))
    # --run, with a stand-in TLC (ad-hoc --tlc-cmd: runs, is never recorded, never needs Java or the jar)
    tl = os.path.join(fresh("tlc"), "fake_tlc.py")
    write(tl, FAKE_TLC)
    cmd = "%s %s" % (PY.replace(chr(92), "/"), tl.replace(chr(92), "/"))
    rc_r, o_r = mc(d, "--run", "--tier", "ci", "--tlc-cmd", cmd, "--manifest", a)
    ran_a = tlc_runs(d)
    if rc_r != 0 or ran_a != ["safe.cfg", "vac.cfg"] or "2 ci config(s) run" not in o_r:
        p.append("--run --manifest a: rc %r ran %r %r" % (rc_r, ran_a, o_r[-160:]))
    for a_, _, fs in os.walk(os.path.join(d, "docs")):
        if "tlc.log" in fs:
            os.remove(os.path.join(a_, "tlc.log"))
    rc_all, o_all = mc(d, "--run", "--tier", "ci", "--tlc-cmd", cmd)
    ran_all = tlc_runs(d)
    if rc_all != 0 or len(ran_all) != 4 or "4 ci config(s) run" not in o_all:
        p.append("--run without the flag: rc %r ran %r %r" % (rc_all, ran_all, o_all[-160:]))
    rc_u, o_u = mc(d, "--run", "--tier", "ci", "--tlc-cmd", cmd, "--manifest", "docs/zzz/models/models.json")
    if rc_u != 2 or "docs/zzz/models/models.json" not in o_u:
        p.append("--run with an undeclared manifest: rc %r %r" % (rc_u, o_u[-160:]))
    # the thin wrapper passes it through, and REFERENCE.md says it (truth-pass)
    if os.path.isfile(MCW):
        w = subprocess.run([PY, MCW, "check", "--root", d, "--manifest", a], cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, encoding="utf-8", errors="replace")
        if w.returncode != 0 or "1 manifest(s)" not in w.stdout:
            p.append("tools/model-check.py does not pass --manifest through: rc %r %r" % (w.returncode, w.stdout[-160:]))
    ref = os.path.join(kit, "REFERENCE.md")
    if os.path.isfile(ref) and "--manifest" not in read(ref):
        p.append("REFERENCE.md does not document model-check --manifest")
    return not p, "; ".join(p) or "--manifest limits check and --run to the named manifests, an undeclared path is exit 2 naming it, naming all of them equals naming none, the wrapper passes it through"


# -- the portability preflight (I11, I12) and its two skips -------------------------------------------------------------------
def case07():
    """the preflight runs the full suite under USCHA_PY38 before X is committed; a non-zero exit is a refusal naming I11"""
    gone = need_release() or missing_api("portability_preflight")
    if isinstance(gone, tuple):
        return gone
    if gone:
        return False, gone
    p = []
    py = py38_ok()
    d = clone(base_repo())
    head = git(d, "rev-parse", "HEAD").stdout.strip()
    code, out, state, log = run_main(d, V + ["--skip-models", "t232 models are not under test"], py38=py)
    if code != 0 or log != ["suite PYTHON=" + py]:
        p.append("a green suite: exit %r, the stand-in logged %r (want the suite run once with PYTHON=%s)" % (code, log, py))
    # JD-12: an exit 0 with no RESULT / ACCEPTANCE summary line measured nothing
    d3 = clone(base_repo())
    code3, out3, _s3, _l3 = run_main(d3, V + ["--skip-models", "t232 models are not under test"], py38=py, silent=True)
    if code3 != 2 or "I11" not in out3 or "RESULT" not in out3:
        p.append("a suite that exited 0 and printed no summary line: exit %r, output %r" % (code3, out3[-200:]))
    d2 = clone(base_repo())
    code2, out2, state2, log2 = run_main(d2, V + ["--skip-models", "t232 models are not under test"], py38=py, suite_exit=3)
    if code2 != 2 or "I11" not in out2 or "REFUSED" not in out2:
        p.append("a red suite: exit %r, output %r" % (code2, out2[-200:]))
    if git(d2, "rev-parse", "HEAD").stdout.strip() != head or git(d2, "status", "--porcelain", "--untracked-files=no").stdout.strip():
        p.append("the preflight changed the repo (X is committed after it, never before it)")
    mod = load_release(d, os.path.join(OWN, "s.json"))
    for fn in ("portability_preflight", "py38_interpreter"):
        src = inspect.getsource(getattr(mod, fn)) if hasattr(mod, fn) else ""
        if re.search(r"\bENGINE\b|\bengine\(|test-run", src):
            p.append("%s touches the engine or the ledger: this run records nothing" % fn)
    s1 = inspect.getsource(mod.step1)
    if "portability_preflight(" not in s1:
        p.append("step 1 does not call the portability preflight")
    return not p, "; ".join(p) or "the suite ran once under USCHA_PY38 in step 1, a failing suite refuses naming I11, the repo is untouched and the ledger is not involved"


def case08():
    """USCHA_PY38 unset, missing, or not a Python 3.8 is a refusal naming I11 and how to set it; the suite does not run"""
    gone = need_release() or missing_api("portability_preflight")
    if isinstance(gone, tuple):
        return gone
    if gone:
        return False, gone
    p = []
    wrong = fake_py("3.13.1")
    cases = (("unset", None), ("missing", os.path.join(OWN, "no-such-python-38")), ("a 3.13", wrong))
    for label, val in cases:
        d = clone(base_repo())
        code, out, state, log = run_main(d, V + ["--skip-models", "t232 models are not under test"], py38=val)
        if code != 2 or "I11" not in out or "USCHA_PY38" not in out:
            p.append("%s: exit %r, output %r" % (label, code, out[-200:]))
        elif not re.search(r"export USCHA_PY38=|USCHA_PY38=<", out):
            p.append("%s: the refusal does not say how to set it: %r" % (label, out[-240:]))
        if log:
            p.append("%s: the suite ran anyway: %r" % (label, log))
    return not p, "; ".join(p) or "an unset, a missing and a non-3.8 USCHA_PY38 each refuse naming I11 and the way to set it, with nothing run"


def case09():
    """the preflight runs the model-check ci tier; red, over its limit, or a missing Java or jar is a refusal naming I12 (the jar case names --fetch-tlc)"""
    gone = need_release() or missing_api("portability_preflight")
    if isinstance(gone, tuple):
        return gone
    if gone:
        return False, gone
    p = []
    sk = ["--skip-py38", "t232 the suite is not under test"]
    d = clone(base_repo())
    code, out, state, log = run_main(d, V + sk, models_exit=0)
    if code != 0 or len(log) != 1 or not log[0].startswith("models ") or log[0].split()[1:4] != ["run", "--tier", "ci"]:
        p.append("a green ci tier: exit %r, the wrapper was called as %r" % (code, log))
    for label, rc, text, must in (
            ("red", 1, "MODEL-CHECK FAIL docs/x/models/models.json: tooth.cfg: no-error, expected violated: FloorHolds", ()),
            ("over its limit", 1, "MODEL-CHECK FAIL x.cfg: no-error in 61.2s -- over the 60s measured limit", ()),
            ("no jar", 2, "MODEL-CHECK: no tla2tools.jar at 'C:/h/.uscha/tlc/1.7.4/tla2tools.jar' -- UNMEASURED", ("--fetch-tlc",)),
            ("no java", 2, "MODEL-CHECK: no Java at 'java' -- the models are UNMEASURED, not passed.", ("Java",))):
        d = clone(base_repo())
        code, out, state, log = run_main(d, V + sk, models_exit=rc, models_out=text)
        if code != 2 or "I12" not in out or "REFUSED" not in out:
            p.append("%s: exit %r, output %r" % (label, code, out[-200:]))
        for m in must:
            if m not in out:
                p.append("%s: the refusal does not name %r: %r" % (label, m, out[-240:]))
    return not p, "; ".join(p) or "a green tier passes, red / over-limit / no jar / no Java each refuse naming I12, the jar case names --fetch-tlc"


def case10():
    """--skip-py38 / --skip-models each skip only their own check, the reason is printed and written to the state file, nothing is skipped without them"""
    gone = need_release() or missing_api("portability_preflight")
    if isinstance(gone, tuple):
        return gone
    if gone:
        return False, gone
    p = []
    py = py38_ok()
    d = clone(base_repo())
    code, out, state, log = run_main(d, V + ["--skip-py38", "no 3.8 on this box"], py38=None)
    if code != 0 or [x.split()[0] for x in log] != ["models"] or state.get("skipped") != {"py38": "no 3.8 on this box"}:
        p.append("--skip-py38: exit %r ran %r state.skipped %r" % (code, log, state.get("skipped")))
    if "no 3.8 on this box" not in out:
        p.append("--skip-py38: the reason is not printed: %r" % (out[-200:],))
    d = clone(base_repo())
    code, out, state, log = run_main(d, V + ["--skip-models", "no java on this box"], py38=py)
    if code != 0 or [x.split()[0] for x in log] != ["suite"] or state.get("skipped") != {"models": "no java on this box"}:
        p.append("--skip-models: exit %r ran %r state.skipped %r" % (code, log, state.get("skipped")))
    if "no java on this box" not in out:
        p.append("--skip-models: the reason is not printed: %r" % (out[-200:],))
    d = clone(base_repo())
    code, out, state, log = run_main(d, V, py38=py)
    if code != 0 or sorted(x.split()[0] for x in log) != ["models", "suite"] or state.get("skipped"):
        p.append("no flag: exit %r ran %r state.skipped %r (both checks must run, nothing skipped)" % (code, log, state.get("skipped")))
    # a skip is for ITS check only: skipping the suite does not excuse a red model, and the reverse
    d = clone(base_repo())
    code, out, state, log = run_main(d, V + ["--skip-py38", "x"], py38=None, models_exit=1, models_out="MODEL-CHECK FAIL a")
    if code != 2 or "I12" not in out:
        p.append("--skip-py38 excused a red model: exit %r %r" % (code, out[-160:]))
    d = clone(base_repo())
    code, out, state, log = run_main(d, V + ["--skip-models", "x"], py38=py, suite_exit=1)
    if code != 2 or "I11" not in out:
        p.append("--skip-models excused a red suite: exit %r %r" % (code, out[-160:]))
    # a blank reason is not a reason, and a dry run runs neither check
    d = clone(base_repo())
    code, out, state, log = run_main(d, V + ["--skip-py38", "  "], py38=None)
    if code == 0:
        p.append("a blank --skip-py38 reason was accepted")
    d = clone(base_repo())
    code, out, state, log = run_main(d, V + ["--dry-run"], py38=py)
    if log:
        p.append("a dry run ran the checks: %r" % (log,))
    return not p, "; ".join(p) or "each skip flag skips its own check only, prints the reason and writes it to the state; no flag skips nothing; a blank reason and a dry-run run nothing"


for ac, fn in (("AC-KL-01", case01), ("AC-KL-02", case02), ("AC-KL-03", case03), ("AC-KL-04", case04), ("AC-KL-05", case05),
               ("AC-KL-06", case06), ("AC-KL-07", case07), ("AC-KL-08", case08), ("AC-KL-09", case09), ("AC-KL-10", case10)):
    try:
        v, w = fn()
    except Exception as exc:                     # a broken case is RED, never a silent pass
        v, w = False, "case raised %s: %s" % (type(exc).__name__, exc)
    res[ac], why[ac] = v, w
st.rmtree_robust(OWN)
sidecar(kit, ".ritual-limits-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T232_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
