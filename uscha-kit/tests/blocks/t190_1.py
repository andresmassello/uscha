import contextlib, glob, hashlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_in, run_q_prof
ENGDIR = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(ENGDIR, "qa_ledger.py")
IMPL = os.path.join(ENGDIR, "_qa_ledger_impl.py")
INST = os.path.join(kit, "install-uscha.py")
NL = chr(10)
EXE = sys.executable.replace(chr(92), "/")
STEP = 1000000
TMPS = []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-prof-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8",
           GIT_AUTHOR_DATE="2026-01-01T00:00:00Z", GIT_COMMITTER_DATE="2026-01-01T00:00:00Z")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER_LOCK_TIMEOUT",
           "USCHA_LEDGER", "USCHA_PROFILE"):
    ENV.pop(_k, None)

SUITE = r"""
import os
os.makedirs(os.path.join("reports", "junit"), exist_ok=True)
open(os.path.join("reports", "junit", "TEST-x.xml"), "w").write(
    '<testsuite name="s" tests="1" failures="0" timestamp="2026-01-01T00:00:00Z"><testcase classname="c" name="t"/></testsuite>')
"""
BASE_IGNORE = "QA-LEDGER.json" + NL + "reports/" + NL + "QA-LEDGER*.json.lock" + NL


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-prof-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


sh = lambda d, *argv: run_in(d, *argv, env=ENV)


q = lambda d, *argv, **kw: run_q_prof(d, *argv, eng=ENG, env=ENV, prof=kw.get('prof'))


def text(p):
    return (p.stdout or "") + (p.stderr or "")


def load(name):
    spec = importlib.util.spec_from_file_location(name, IMPL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def mkrepo(prefix, gitignore=None, fast=False):
    d = tmp(prefix)
    write(os.path.join(d, "suite.py"), SUITE)
    write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL + NL + "- [ ] AC-01 - a" + NL)
    write(os.path.join(d, ".gitignore"), BASE_IGNORE if gitignore is None else gitignore)
    conf = {"project": "fx", "defaults": {"acceptance_file": "ACCEPTANCE.md"},
            "repos": [{"name": "backend-api", "path": ".", "type": "python", "test_command": [EXE, "suite.py"]}],
            "integration": {"enabled": False}}
    if fast:
        conf["defaults"]["fast_path"] = {"enabled": True, "max_files_changed": 3, "max_loc_delta": 80}
    write(os.path.join(d, "uscha.config.json"), json.dumps(conf, indent=2) + NL)
    for argv in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        sh(d, "git", *argv)
    p = q(d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json", prof=False)
    if p.returncode != 0:
        raise RuntimeError("init failed: " + text(p)[-200:])
    for argv in (["add", "-A"], ["commit", "-qm", "base"]):
        sh(d, "git", *argv)
    shutil.rmtree(os.path.join(d, ".uscha"), ignore_errors=True)
    return d


def plog(d, gen=""):
    return os.path.join(d, ".uscha", "profile.jsonl" + gen)


def lines(d, gen=""):
    try:
        with io.open(plog(d, gen), encoding="utf-8") as fh:
            return [json.loads(x) for x in fh.read().split(NL) if x.strip()]
    except (OSError, ValueError):
        return []


led = read_ledger


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def masked(s, *dirs):
    for d in dirs:
        for form in (d, d.replace(chr(92), "/"), os.path.realpath(d), os.path.realpath(d).replace(chr(92), "/")):
            s = s.replace(form.replace(chr(92), chr(92) * 2), "<D>")
            s = s.replace(form, "<D>")
    return s


def inproc(mod, d, argv, env=None):
    cwd, out, err, rc = os.getcwd(), io.StringIO(), io.StringIO(), 0
    saved = {}
    for k, v in (env or {}).items():
        saved[k] = os.environ.get(k)
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    try:
        os.chdir(d)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                mod.main(list(argv))
            except SystemExit as exc:
                rc = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    finally:
        os.chdir(cwd)
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return rc, out.getvalue(), err.getvalue()


def scripted(mod):
    c, w = [0], [1700000000 * 10**9]

    def pc():
        c[0] += STEP
        return c[0]

    def wall():
        w[0] += STEP
        return w[0]
    mod._PROF_CLOCK = (wall, pc)
    return pc


def run_case(fn):
    try:
        ok, note = fn()
        return bool(ok), note
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, str(exc)[:200])


LOGSTEP = ["log-step", "--repo", "backend-api", "--tool", "code-review", "--iteration", "1"]

FIELDS = {"v", "kind", "t0", "wall_ns", "pid", "cmd", "req", "repo", "ledger", "exit", "ns", "n"}
NS_KEYS = {"startup", "lock_wait", "ledger_load", "ledger_save", "git", "walk", "tests", "tools"}
N_KEYS = {"ledger_load", "ledger_save", "git", "walk", "tests", "tools"}


def case01():
    d = mkrepo("r01")
    mod = load("prof01")
    app = getattr(mod, "_prof_append", None)
    if app is None:
        return False, "no _prof_append seam: the engine has no recorder"
    appended, made = [], []
    real_mkdir = os.mkdir

    def counting_mkdir(p, *a, **k):
        if ".uscha" in str(p):
            made.append(str(p))
        return real_mkdir(p, *a, **k)

    def counting_app(*a, **k):
        appended.append(1)
        return app(*a, **k)
    mod._prof_append = counting_app
    os.mkdir = counting_mkdir
    per = []
    try:
        for argv in (LOGSTEP, ["phase", "--repo", "backend-api"], ["no-such-command"]):
            a0, m0 = len(appended), len(made)
            inproc(mod, d, argv)
            per.append((len(appended) - a0, len(made) - m0))
    finally:
        os.mkdir = real_mkdir
    ls = lines(d)
    shape = (len(ls) == 3 and all(set(x) >= FIELDS and x["v"] == 1 and x["kind"] == "call" for x in ls)
             and all(set(x["ns"]) == NS_KEYS and set(x["n"]) == N_KEYS for x in ls))
    vals = (shape and [x["cmd"] for x in ls] == ["log-step", "phase", None] and ls[2]["exit"] == 2
            and ls[0]["repo"] == "backend-api" and ls[0]["ledger"] == "QA-LEDGER.json"
            and ls[0]["req"] is None and ls[0]["pid"] == os.getpid() and ls[0]["ns"]["startup"] is None
            and ls[0]["exit"] == 0 and ls[0]["n"]["ledger_save"] >= 1 and ls[1]["n"]["ledger_save"] == 0)
    inner = os.path.join(d, ".uscha", ".gitignore")
    own = os.path.isfile(inner) and io.open(inner, encoding="utf-8").read().strip() == "*"
    ok = bool(vals) and [p[0] for p in per] == [1, 1, 1] and [p[1] for p in per] == [1, 0, 0] and own
    return ok, "lines=%d per(append,mkdir)=%s shape=%s vals=%s self-ignore=%s" % (len(ls), per, bool(shape), bool(vals), own)


SEQ02 = [["review-start", "--repo", "backend-api", "--tool", "code-review", "--iteration", "1"],
         LOGSTEP + ["--review", "RV-1"],
         ["phase", "--repo", "backend-api", "--require", "pr-ready"],
         ["check-terminado"],
         ["log-step", "--tool", "code-review", "--iteration", "1"]]


def norm_ledger(d):
    def walk(o):
        if isinstance(o, dict):
            return {k: walk(v) for k, v in o.items()
                    if not (k in ("at", "integrity", "run_id") or k.endswith("_at"))}
        if isinstance(o, list):
            return [walk(v) for v in o]
        return o
    return walk(led(d))


def case02():
    a0, a1, b = mkrepo("r02a"), mkrepo("r02b"), mkrepo("r02c")
    kept, same, rcs = 0, True, []
    for argv in SEQ02:
        p0, p1 = q(a0, *argv, prof=False), q(a1, *argv, prof=False)
        pb = q(b, *argv)
        o0, o1 = masked(p0.stdout, a0), masked(p1.stdout, a1)
        e0, e1 = masked(p0.stderr, a0), masked(p1.stderr, a1)
        rcs.append(pb.returncode)
        if (o0, e0, p0.returncode) != (o1, e1, p1.returncode):
            continue
        kept += 1
        if (masked(pb.stdout, b), masked(pb.stderr, b), pb.returncode) != (o0, e0, p0.returncode):
            same = False
    live = len(lines(b)) == len(SEQ02)
    eq = norm_ledger(a0) == norm_ledger(b)
    ok = kept >= 4 and same and live and eq and set(rcs) >= {0, 1, 2}
    return ok, "kept=%d identical=%s live=%s ledger-equal=%s rcs=%s" % (kept, same, live, eq, rcs)


def case03():
    notes, oks = [], []
    ctl = mkrepo("r03c")
    q(ctl, *LOGSTEP)
    oks.append(len(lines(ctl)) == 1)
    d_off, d_on = mkrepo("r03a"), mkrepo("r03b")
    write(os.path.join(d_on, ".uscha"), "i am a file")
    p0 = q(d_off, *LOGSTEP, prof=False)
    p1 = q(d_on, *LOGSTEP)
    same = (masked(p0.stdout, d_off), masked(p0.stderr, d_off), p0.returncode) == \
           (masked(p1.stdout, d_on), masked(p1.stderr, d_on), p1.returncode)
    kept = io.open(os.path.join(d_on, ".uscha"), encoding="utf-8").read() == "i am a file"
    oks.append(same and kept and "Traceback" not in p1.stderr)
    notes.append("file-case same=%s kept=%s" % (same, kept))
    # the append raising OSError, in-process
    m_off, m_on = load("prof03a"), load("prof03b")
    e_off, e_on = mkrepo("r03d"), mkrepo("r03e")
    r0 = inproc(m_off, e_off, LOGSTEP, env={"USCHA_PROFILE": "0"})
    attempts = []

    def failing(*a, **k):
        attempts.append(1)
        raise OSError(28, "No space left on device")
    if not hasattr(m_on, "_prof_append"):
        return False, "no _prof_append seam"
    m_on._prof_append = failing
    r1 = inproc(m_on, e_on, LOGSTEP)
    oks.append(r0 == r1 and len(attempts) == 1 and "Traceback" not in r1[2])
    notes.append("oserror same=%s attempts=%d" % (r0 == r1, len(attempts)))
    return all(oks), "; ".join(notes)


def case04():
    oks, notes = [], []
    d = mkrepo("r04a")
    q(d, *LOGSTEP, prof=False)
    off_clean = not os.path.exists(os.path.join(d, ".uscha"))
    q(d, "phase", "--repo", "backend-api")
    live = len(lines(d)) == 1
    oks.append(off_clean and live)
    notes.append("off-clean=%s then-live=%s" % (off_clean, live))
    e = tmp("r04b")
    p = q(e, "spec-check", "--spec", "x.md")
    oks.append(p.returncode == 2 and not os.path.exists(os.path.join(e, ".uscha")) and live)
    notes.append("empty-dir rc=%s no-uscha=%s" % (p.returncode, not os.path.exists(os.path.join(e, ".uscha"))))
    return all(oks), "; ".join(notes)


def case05():
    d = mkrepo("r05")
    q(d, "test-run", "--repo", "backend-api")
    lp = os.path.join(d, "QA-LEDGER.json")
    lock = lp + ".lock"
    if os.path.exists(lock):
        os.remove(lock)
    before = (sha(lp), os.stat(lp).st_mtime_ns)
    n0 = len(lines(d))
    for argv in (["phase", "--repo", "backend-api"], ["readiness", "--json"],
                 ["converged", "--repo", "backend-api"], ["check-terminado"]):
        q(d, *argv)
    after = (sha(lp), os.stat(lp).st_mtime_ns)
    added = len(lines(d)) - n0
    ok = before == after and not os.path.exists(lock) and added == 4
    return ok, "ledger-unchanged=%s lock-created=%s appended=%d" % (before == after, os.path.exists(lock), added)


def spy_run(mod, d, argv, env):
    real, cnt = subprocess.run, [0]
    ids0 = (os.walk, glob.glob, os.listdir, os.scandir)

    def spy(*a, **k):
        av = a[0] if a else k.get("args")
        if isinstance(av, (list, tuple)) and av and os.path.basename(str(av[0])).lower().replace(".exe", "") == "git":
            cnt[0] += 1
        return real(*a, **k)
    subprocess.run = spy
    try:
        out = inproc(mod, d, argv, env=env)
        restored = (subprocess.run is spy and os.walk is ids0[0] and glob.glob is ids0[1]
                    and os.listdir is ids0[2] and os.scandir is ids0[3])
    finally:
        subprocess.run = real
    return out, cnt[0], restored


def case06():
    on_d, off_d = mkrepo("r06a"), mkrepo("r06b")
    for dd in (on_d, off_d):
        q(dd, "test-run", "--repo", "backend-api", prof=False)
    m_on, m_off = load("prof06a"), load("prof06b")
    o1, c_on, r_on = spy_run(m_on, on_d, ["readiness", "--json"], {"USCHA_PROFILE": None})
    o2, c_off, r_off = spy_run(m_off, off_d, ["readiness", "--json"], {"USCHA_PROFILE": "0"})
    ls = lines(on_d)
    # a failure half-way through the install leaves the caller's undo list holding what was swapped
    import types
    m_part = load("prof06c")
    run0, walk0 = subprocess.run, os.walk
    undo, raised = [], False
    m_part.glob = types.SimpleNamespace()
    try:
        m_part._prof_install(m_part._Prof(lambda: 0), undo)
    except AttributeError:
        raised = True
    m_part._prof_restore(undo)
    partial = raised and len(undo) == 2 and subprocess.run is run0 and os.walk is walk0
    ok = (c_on > 0 and c_on == c_off and len(ls) == 1 and ls[0]["n"]["git"] == c_on and r_on and r_off and partial)
    return ok, "spy on=%d off=%d recorded=%s restored=%s/%s partial-install=%s (undo=%d)" % (
        c_on, c_off, ls[0]["n"]["git"] if ls else None, r_on, r_off, partial, len(undo))


def case07():
    notes, oks = [], []
    results = []
    for tag in ("a", "b"):
        d = mkrepo("r07" + tag)
        mod = load("prof07" + tag)
        scripted(mod)
        inproc(mod, d, LOGSTEP)
        results.append(lines(d))
    ok_a = all(len(r) == 1 for r in results)
    if not ok_a:
        return False, "no line recorded in-process"
    a = results[0][0]
    vals = [v for v in a["ns"].values() if v is not None]
    oks.append(all(v % STEP == 0 for v in vals) and a["wall_ns"] - sum(vals) >= 0 and a["ns"]["startup"] is None
               and a["wall_ns"] % STEP == 0)
    oks.append(results[0][0]["ns"] == results[1][0]["ns"] and results[0][0]["n"] == results[1][0]["n"]
               and results[0][0]["wall_ns"] == results[1][0]["wall_ns"])
    notes.append("multiples+twin ok=%s" % oks)
    # a hooked _load that calls glob.glob once: the interval is charged to walk only
    d = mkrepo("r07c")
    mod = load("prof07c")
    scripted(mod)
    orig = mod._load

    def load_with_glob(*aa, **kk):
        glob.glob(os.path.join(d, "*.md"))
        return orig(*aa, **kk)
    mod._load = load_with_glob
    mod.cmd_phase = lambda args: mod._load(os.path.join(d, "QA-LEDGER.json"))
    inproc(mod, d, ["phase", "--repo", "backend-api"])
    ls = lines(d)
    if len(ls) != 1:
        return False, "nested case wrote %d lines" % len(ls)
    x = ls[0]
    nested = (x["n"]["walk"] == 1 and x["ns"]["walk"] == STEP
              and x["ns"]["ledger_load"] == (x["n"]["ledger_load"] + 1) * STEP)
    oks.append(nested)
    notes.append("nested walk=%s/%s load=%s/%s" % (x["n"]["walk"], x["ns"]["walk"], x["n"]["ledger_load"], x["ns"]["ledger_load"]))
    # through the shim: startup is stamped and non-null
    d = mkrepo("r07d")
    q(d, "phase", "--repo", "backend-api")
    ls = lines(d)
    st = ls[0]["ns"]["startup"] if ls else None
    oks.append(isinstance(st, int) and st >= 0)
    notes.append("shim startup=%r" % (st,))
    return all(oks), "; ".join(notes)


def case08():
    d, t = mkrepo("r08a"), mkrepo("r08b")
    mod, twin = load("prof08a"), load("prof08b")
    pc = scripted(mod)
    real = mod._run_declared

    def held(*aa, **kk):
        for _ in range(3):
            pc()
        return real(*aa, **kk)
    mod._run_declared = held
    rc1, _o, _e = inproc(mod, d, ["test-run", "--repo", "backend-api"])
    rc2, _o2, _e2 = inproc(twin, t, ["test-run", "--repo", "backend-api"], env={"USCHA_PROFILE": "0"})
    ls = lines(d)
    if len(ls) != 1:
        return False, "wrote %d lines" % len(ls)
    x = ls[0]
    r1, r2 = led(d)["test_runs"][0], led(t)["test_runs"][0]
    same = all(r1.get(k) == r2.get(k) for k in ("id", "status")) and \
        sorted(str(i.get("path") if isinstance(i, dict) else i).replace(chr(92), "/").rsplit("/", 1)[-1]
               for i in r1.get("reports") or []) == \
        sorted(str(i.get("path") if isinstance(i, dict) else i).replace(chr(92), "/").rsplit("/", 1)[-1]
               for i in r2.get("reports") or [])
    ok = x["n"]["tests"] == 1 and x["ns"]["tests"] == 4 * STEP and same and rc1 == rc2 == 0 and x["n"]["git"] > 0
    return ok, "n.tests=%s ns.tests=%s (want %d) git=%s same-record=%s rc=%s/%s" % (
        x["n"]["tests"], x["ns"]["tests"], 4 * STEP, x["n"]["git"], same, rc1, rc2)


def dirty_values(d):
    out = []

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("origin"), dict) and "dirty" in o["origin"]:
                out.append(o["origin"]["dirty"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(led(d))
    return out


def no_at(raw):
    try:
        obj = json.loads(raw)
    except ValueError:
        return raw

    def walk(o):
        if isinstance(o, dict):
            return {k: walk(v) for k, v in o.items() if k != "at"}
        if isinstance(o, list):
            return [walk(v) for v in o]
        return o
    return walk(obj)


def case09():
    notes, oks = [], []
    # (0) a fresh repo with NO project .gitignore: after a profiled call the tree is clean and nothing stages
    f = tmp("r09f")
    write(os.path.join(f, "ACCEPTANCE.md"), "# A" + NL + NL + "- [ ] AC-01 - a" + NL)
    write(os.path.join(f, "uscha.config.json"), json.dumps({"project": "fx", "defaults": {"acceptance_file": "ACCEPTANCE.md"},
          "repos": [{"name": "backend-api", "path": ".", "type": "python"}], "integration": {"enabled": False}}) + NL)
    for argv in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        sh(f, "git", *argv)
    q(f, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json", prof=False)
    sh(f, "git", "add", "-A")
    sh(f, "git", "commit", "-qm", "base")
    q(f, "phase", "--repo", "backend-api")
    st = sh(f, "git", "status", "--porcelain").stdout.strip()
    sh(f, "git", "add", "-A")
    staged = sh(f, "git", "diff", "--cached", "--name-only").stdout.strip()
    oks.append(os.path.isfile(plog(f)) and st == "" and staged == "")
    notes.append("no-gitignore repo status=%r staged=%r" % (st, staged))
    # (1) a CLEAN tree, profiled vs not, with the self-ignore file REMOVED after the profiled call so that the
    # engine's own footprint predicate is what keeps .uscha/ out of the measurement
    cx, cy = mkrepo("r09cx"), mkrepo("r09cy")
    csig = {}
    for tag, d, prof in (("x", cx, True), ("y", cy, False)):
        q(d, *LOGSTEP, prof=prof)
        if tag == "x":
            os.remove(os.path.join(d, ".uscha", ".gitignore"))
        q(d, "test-run", "--repo", "backend-api", prof=False)
        ct = q(d, "check-terminado", prof=False)
        csig[tag] = (ct.returncode, dirty_values(d))
    live = os.path.isfile(plog(cx)) and not os.path.exists(os.path.join(cy, ".uscha"))
    unignored = "?? .uscha/" in sh(cx, "git", "status", "--porcelain").stdout
    # 2.25.0 (ADR-070): the seal's exit code also reads the completion floor, so it is the SAME with and without the
    # profiler (what this case measures), not 0
    oks.append(live and unignored and csig["x"] == csig["y"] and csig["x"][1] == [False])
    notes.append("clean pair live=%s unignored=%s x=%s y=%s" % (live, unignored, csig["x"], csig["y"]))
    mod = load("prof09")
    lp = os.path.join(cx, "QA-LEDGER.json")
    with_log = mod._review_stamp(cx, "python", lp)
    shutil.rmtree(os.path.join(cx, ".uscha"), ignore_errors=True)
    oks.append(with_log == mod._review_stamp(cx, "python", lp))
    q(cx, *LOGSTEP)
    ex = mod._review_exclusions(cx, "python", lp, mod._repo_git_toplevel(cx))
    oks.append(any(str(e).replace(chr(92), "/").startswith(".uscha/") for e in ex))
    notes.append("stamp equal=%s exclusions=%s" % (oks[-2], sorted(str(e) for e in ex)[:4]))
    # (2) the fast-path untracked count, with one real untracked file beside an unignored log
    x, y = mkrepo("r09x", fast=True), mkrepo("r09y", fast=True)
    fsig = {}
    for tag, d, prof in (("x", x, True), ("y", y, False)):
        write(os.path.join(d, "new.txt"), "x" + NL)
        q(d, *LOGSTEP, prof=prof)
        if tag == "x":
            os.remove(os.path.join(d, ".uscha", ".gitignore"))
        fp = q(d, "fastpath-eval", "--repo", "backend-api", "--base", "HEAD", "--json", prof=False)
        fsig[tag] = (no_at(fp.stdout), fp.returncode)
    try:
        files = [s_["value"] for s_ in fsig["x"][0]["signals"] if s_["name"] == "max_files_changed"]
    except (TypeError, KeyError):
        files = None
    oks.append(os.path.isfile(plog(x)) and fsig["x"] == fsig["y"] and files == [1])
    notes.append("fast-path files=%s equal=%s" % (files, fsig["x"] == fsig["y"]))
    repo = os.path.join(tmp("r09g"), "backend-api")
    write(os.path.join(repo, "pyproject.toml"), "[project]" + NL + "name = 1" + NL)
    p = subprocess.run([sys.executable, INST, "init", "--repo", repo, "--json"], cwd=repo, env=ENV,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    gi = os.path.join(repo, ".gitignore")
    body = io.open(gi, encoding="utf-8").read() if os.path.isfile(gi) else ""
    oks.append(p.returncode == 0 and ".uscha/" in [s_.strip() for s_ in body.split(NL)])
    repo2 = os.path.join(tmp("r09h"), "backend-api")
    write(os.path.join(repo2, "pyproject.toml"), "[project]" + NL + "name = 1" + NL)
    write(os.path.join(repo2, ".gitignore"), "custom-content" + NL)
    subprocess.run([sys.executable, INST, "init", "--repo", repo2, "--json"], cwd=repo2, env=ENV,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    oks.append(io.open(os.path.join(repo2, ".gitignore"), encoding="utf-8").read() == "custom-content" + NL)
    # (3) doctor: quiet while the directory ignores itself, advises once the self-ignore is gone, exit unchanged
    z = mkrepo("r09z")
    d0 = q(z, "doctor", prof=False)
    q(z, *LOGSTEP)
    quiet = q(z, "doctor", prof=False)
    os.remove(os.path.join(z, ".uscha", ".gitignore"))
    d1 = q(z, "doctor", prof=False)
    adv = ("does not ignore .uscha/" in text(d1) and "does not ignore .uscha/" not in text(d0)
           and "does not ignore .uscha/" not in text(quiet))
    oks.append(d0.returncode == d1.returncode == quiet.returncode and adv)
    notes.append("installer ok=%s existing-kept=%s doctor rc=%s/%s advisory=%s" % (oks[-3], oks[-2], d0.returncode, d1.returncode, adv))
    return all(oks), "; ".join(notes)


def case17():
    oks, notes = [], []
    d = mkrepo("r17")
    lp = os.path.join(d, "QA-LEDGER.json")
    h0 = sha(lp)
    p1 = q(d, "cycle", "start", "rate-limit")
    p2 = q(d, "cycle", "end", "rate-limit")
    ls = lines(d)
    mk = (len(ls) == 2 and all(x.get("kind") == "cycle" and x.get("v") == 1 and x.get("feature") == "rate-limit"
                               and x.get("ledger") == "QA-LEDGER.json" and "t0" in x and "pid" in x for x in ls)
          and [x.get("op") for x in ls] == ["start", "end"])
    one = all(len([s for s in p.stdout.split(NL) if s.strip()]) == 1 and p.returncode == 0 for p in (p1, p2))
    oks.append(mk and one and sha(lp) == h0)
    notes.append("markers=%s one-line=%s ledger-same=%s" % (mk, one, sha(lp) == h0))
    n0 = len(lines(d))
    p3 = q(d, "cycle", "start", "rate limit!")
    oks.append(p3.returncode == 2 and "^[A-Za-z0-9._-]{1,64}$" in text(p3) and len(lines(d)) == n0)
    notes.append("invalid rc=%s names-rule=%s" % (p3.returncode, "^[A-Za-z0-9._-]{1,64}$" in text(p3)))
    return all(oks), "; ".join(notes)


def case18():
    d = mkrepo("r18")
    q(d, *LOGSTEP, "--note", "SENTINEL-7f3a")
    q(d, "escalate", "--repo", "backend-api", "--reason", "SENTINEL-9b2c")
    q(d, "review-tier", "--repo", "backend-api", "--tier", "high", "--human", "SENTINEL-HUMAN", "--note", "SENTINEL-WHY")
    raw = io.open(plog(d), encoding="utf-8").read() if os.path.isfile(plog(d)) else ""
    ls = lines(d)
    clean = raw != "" and not any(s in raw for s in ("SENTINEL-7f3a", "SENTINEL-9b2c", "SENTINEL-HUMAN", "SENTINEL-WHY"))
    keys = len(ls) == 3 and all(set(x) == FIELDS for x in ls)
    return clean and keys, "lines=%d clean=%s keys-exact=%s" % (len(ls), clean, keys)


def case19():
    oks, notes = [], []
    d, t = mkrepo("r19a"), mkrepo("r19b")
    q(d, *LOGSTEP)
    q(t, *LOGSTEP, prof=False)
    n0 = len(lines(d))
    for argv in (["dashboard", "--json"], ["top", "--json"], ["profile", "--last"]):
        q(d, *argv)
        q(t, *argv, prof=False)
    obs = len(lines(d)) - n0
    q(d, "cycle", "start", "rate-limit")
    kinds = [x.get("kind") for x in lines(d)[n0:]]
    n_bad = len(lines(d))
    for argv in (["profile", "--bogus"], ["cycle", "badop"], ["dashboard", "--bogus"], ["top", "--bogus"]):
        q(d, *argv)
    refused = len(lines(d)) - n_bad
    oks.append(obs == 0 and kinds == ["cycle"] and refused == 0)
    notes.append("observers added %d, then kinds=%s, refused observers added %d" % (obs, kinds, refused))
    n1 = len(lines(d))
    same = []
    for argv in (["phase", "--repo", "backend-api"], ["pr-gate", "--cwd", "."]):
        a, b = q(d, *argv), q(t, *argv, prof=False)
        same.append((masked(a.stdout, d), a.returncode) == (masked(b.stdout, t), b.returncode))
    added = [x.get("cmd") for x in lines(d)[n1:]]
    oks.append(added == ["phase", "pr-gate"] and all(same))
    notes.append("then calls=%s outputs-equal=%s" % (added, same))
    return all(oks), "; ".join(notes)


def measure():
    for cid, fn in (("AC-PROF-01", case01), ("AC-PROF-02", case02), ("AC-PROF-03", case03),
                    ("AC-PROF-04", case04), ("AC-PROF-05", case05), ("AC-PROF-06", case06),
                    ("AC-PROF-07", case07), ("AC-PROF-08", case08), ("AC-PROF-09", case09),
                    ("AC-PROF-17", case17), ("AC-PROF-18", case18), ("AC-PROF-19", case19)):
        res[cid], why[cid] = run_case(fn)


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".prof-rec-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))

