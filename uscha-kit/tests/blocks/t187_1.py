import ast, contextlib, glob, hashlib, io, json, os, re, shutil, signal, subprocess, sys, tempfile, time
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_in
ENGDIR = os.path.join(kit, ".claude", "skills", "uscha-devloop")
ENG = os.path.join(ENGDIR, "qa_ledger.py")
IMPL = os.path.join(ENGDIR, "_qa_ledger_impl.py")
INST = os.path.join(kit, "install-uscha.py")
NL = chr(10)
EXE = sys.executable.replace(chr(92), "/")
TMPS = []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-lk-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER_LOCK_TIMEOUT", "USCHA_LEDGER"):
    ENV.pop(_k, None)
WAIT_S = 180
ADD = ["--repo", "backend-api", "--tool", "code-review"]

# The handshake suite the engine runs as the declared test command. It waits on a file the
# harness creates (never a sleep that a loaded machine could lose), or, in nested mode, calls the
# engine on the same ledger before writing its report.
SUITE = r"""
import json, os, subprocess, sys, time
tag = os.environ.get("RUN_TAG", "a")
mode = os.environ.get("SUITE_MODE", "hold")
if mode == "nested":
    eng = os.environ["ENGINE"]
    out = []
    for argv in (["review-start", "--repo", "backend-api", "--tool", "code-review", "--iteration", "1"],
                 ["log-step", "--repo", "backend-api", "--tool", "code-review", "--iteration", "1",
                  "--reported", "0", "--gated-reported", "0", "--review", "RV-1"]):
        t0 = time.time()
        r = subprocess.run([sys.executable, eng] + argv, capture_output=True, text=True)
        out.append({"rc": r.returncode, "text": r.stdout + r.stderr, "secs": time.time() - t0})
    open("nested.json", "w").write(json.dumps(out))
else:
    open("started-" + tag, "w").write("1")
    dead = time.time() + 240
    while not os.path.exists("go-" + tag):
        if time.time() > dead:
            sys.exit(3)
        time.sleep(0.05)
os.makedirs(os.path.join("reports", "junit"), exist_ok=True)
open(os.path.join("reports", "junit", "TEST-" + tag + ".xml"), "w").write(
    '<testsuite name="s" tests="1" failures="0" timestamp="%r"><testcase classname="c" name="t"/></testsuite>' % time.time())
"""

REPSRC = r"""
import os, time
os.makedirs(os.path.join("reports", "junit"), exist_ok=True)
open(os.path.join("reports", "junit", "TEST-x.xml"), "w").write(
    '<testsuite name="s" tests="1" failures="0" timestamp="%r"><testcase classname="c" name="t"/></testsuite>' % time.time())
"""

# An INDEPENDENT implementation of the lock protocol of ADR-065 decision 1 (so the lock cases do
# not depend on the engine helper they measure): one byte at a high offset on Windows, flock on
# POSIX, the holder info as one JSON line at offset 0.
HOLDER = r"""
import json, os, sys, time
lockpath, command, flag = sys.argv[1], sys.argv[2], sys.argv[3]
fd = os.open(lockpath, os.O_RDWR | os.O_CREAT, 0o644)
if os.name == "nt":
    import msvcrt
    os.lseek(fd, 0x7FFFFFF0, 0)
    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
else:
    import fcntl
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
info = (json.dumps({"pid": os.getpid(), "command": command,
                    "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + chr(10)).encode()
os.lseek(fd, 0, 0)
os.write(fd, info)
os.ftruncate(fd, len(info))
open(flag + ".held", "w").write("1")
dead = time.time() + 300
while not os.path.exists(flag + ".release") and time.time() < dead:
    time.sleep(0.05)
"""


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-lk-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


sh = lambda d, *argv: run_in(d, *argv, env=ENV)


def q(d, *argv, **kw):
    env = dict(ENV)
    env.update(kw.get("env") or {})
    return subprocess.run([sys.executable, ENG] + list(argv), cwd=d, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                          env=env, timeout=kw.get("timeout", 240), stdin=subprocess.DEVNULL)


def text(p):
    return (p.stdout or "") + (p.stderr or "")


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


led = read_ledger


def wait_for(path, proc=None):
    t0 = time.time()
    while not os.path.exists(path):
        if proc is not None and proc.poll() is not None and not os.path.exists(path):
            raise RuntimeError("process ended before " + os.path.basename(path))
        if time.time() - t0 > WAIT_S:
            raise RuntimeError("handshake timeout " + os.path.basename(path))
        time.sleep(0.05)


def fixture(prefix, gitignore=None):
    d = tmp(prefix)
    write(os.path.join(d, "src", "app.py"), "x = 1" + NL)
    write(os.path.join(d, "suite.py"), SUITE)
    conf = {"project": "fx", "defaults": {"acceptance_file": "ACCEPTANCE.md"},
            "repos": [{"name": "backend-api", "path": ".", "type": "python",
                       "test_command": [EXE, "suite.py"]}],
            "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), json.dumps(conf, indent=2) + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL + NL + "- [ ] AC-01 - a" + NL)
    write(os.path.join(d, ".gitignore"),
          gitignore if gitignore is not None else "QA-LEDGER*" + NL + "reports/" + NL + "started-*" + NL
          + "go-*" + NL + "nested.json" + NL + "hold-*" + NL)
    for argv in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        sh(d, "git", *argv)
    p = q(d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
    if p.returncode != 0:
        raise RuntimeError("init failed: " + text(p)[-200:])
    for argv in (["add", "-A"], ["commit", "-qm", "base"]):
        sh(d, "git", *argv)
    return d


def start_run(d, tag, mode="hold", timeout=None):
    env = dict(ENV, RUN_TAG=tag, SUITE_MODE=mode, ENGINE=ENG)
    if timeout is not None:
        env["USCHA_LEDGER_LOCK_TIMEOUT"] = str(timeout)
    log = open(os.path.join(d, "hold-run-" + tag + ".log"), "w")
    proc = subprocess.Popen([sys.executable, ENG, "test-run", "--repo", "backend-api"], cwd=d,
                            stdout=log, stderr=subprocess.STDOUT, env=env, stdin=subprocess.DEVNULL)
    return proc, log


def finish_run(proc, log, d, tag):
    proc.wait(timeout=WAIT_S)
    log.close()
    with io.open(os.path.join(d, "hold-run-" + tag + ".log"), encoding="utf-8", errors="replace") as fh:
        return proc.returncode, fh.read()


def release_run(d, tag):
    write(os.path.join(d, "go-" + tag), "1")


HOLD_N = [0]


def hold(d, command):
    HOLD_N[0] += 1
    flag = os.path.join(d, "hold-lock-%d" % HOLD_N[0])
    proc = subprocess.Popen([sys.executable, "-c", HOLDER, os.path.join(d, "QA-LEDGER.json.lock"),
                             command, flag], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, env=ENV)
    wait_for(flag + ".held", proc)
    return proc, flag


def release_hold(proc, flag):
    write(flag + ".release", "1")
    proc.wait(timeout=60)


def kill_hard(proc):
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/PID", str(proc.pid)], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE)
    else:
        os.kill(proc.pid, signal.SIGKILL)
    proc.wait(timeout=60)


sys.path.insert(0, ENGDIR)
import qa_ledger as eng


def inproc(d, argv):
    """run main() inside this process, in directory d: (exit code, stdout, stderr, exception)"""
    old = os.getcwd()
    os.chdir(d)
    out, err = io.StringIO(), io.StringIO()
    rc, exc = 0, None
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            eng.main(list(argv))
    except SystemExit as e:
        if isinstance(e.code, int):
            rc = e.code
        elif e.code is None:
            rc = 0
        else:
            rc = 1
            err.write(str(e.code))
    except Exception as e:
        exc, rc = e, -1
    finally:
        os.chdir(old)
    return rc, out.getvalue(), err.getvalue(), exc


def run_case(fn):
    try:
        ok, note = fn()
        return bool(ok), note
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, str(exc)[:200])


def steps_of(L):
    return [(s.get("n"), s.get("kind")) for s in L.get("steps") or []]


def case_lk01():
    d = fixture("lk01")
    proc, log = start_run(d, "a")
    wait_for(os.path.join(d, "started-a"), proc)
    rcs = []
    for i in (1, 2, 3):
        rcs.append(q(d, "review-start", *ADD, "--iteration", str(i)).returncode)
        rcs.append(q(d, "log-step", *ADD, "--iteration", str(i), "--reported", "0",
                     "--gated-reported", "0", "--review", "RV-%d" % i).returncode)
    release_run(d, "a")
    rc, out = finish_run(proc, log, d, "a")
    L = led(d)
    n_rev = len(L.get("reviews") or [])
    n_qa = len(L["repos"]["backend-api"]["iterations"])
    runs = [r.get("id") for r in L.get("test_runs") or []]
    st = steps_of(L)
    ns = [n for n, _ in st]
    ok = (rcs == [0] * 6 and rc == 0 and n_rev == 3 and n_qa == 3 and runs == ["TR-1"]
          and len(ns) == len(set(ns)) and st and st[-1][1] == "snapshot"
          and [k for _, k in st].count("qa-step") == 3)
    return ok, "short rcs=%s run rc=%s reviews=%d qa-steps=%d runs=%s steps=%s" % (rcs, rc, n_rev, n_qa, runs, st)


def case_lk02():
    d = fixture("lk02")
    pa, la = start_run(d, "A")
    wait_for(os.path.join(d, "started-A"), pa)
    pb, lb = start_run(d, "B")
    wait_for(os.path.join(d, "started-B"), pb)
    release_run(d, "A")
    rca, _oa = finish_run(pa, la, d, "A")
    release_run(d, "B")
    rcb, _ob = finish_run(pb, lb, d, "B")
    L = led(d)
    runs = [r.get("id") for r in L.get("test_runs") or []]
    snaps = [s for s in L.get("steps") or [] if s.get("kind") == "snapshot"]
    ns = [s.get("n") for s in L.get("steps") or []]
    ok = (rca == 0 and rcb == 0 and sorted(runs) == ["TR-1", "TR-2"] and len(snaps) == 2
          and len(ns) == len(set(ns)))
    return ok, "rc=%s/%s runs=%s snapshot steps=%d steps=%s" % (rca, rcb, runs, len(snaps), steps_of(L))


def case_lk03():
    d = fixture("lk03")
    proc, log = start_run(d, "a", mode="nested")
    rc, out = finish_run(proc, log, d, "a")
    nested = []
    try:
        with io.open(os.path.join(d, "nested.json"), encoding="utf-8") as fh:
            nested = json.load(fh)
    except (OSError, ValueError):
        pass
    L = led(d)
    ids = [r.get("id") for r in L.get("reviews") or []]
    ok = (rc == 0 and len(nested) == 2 and all(n["rc"] == 0 and "waiting for" not in n["text"] for n in nested)
          and ids == ["RV-1"] and len(L["repos"]["backend-api"]["iterations"]) == 1)
    return ok, "run rc=%s nested=%s reviews=%s qa-steps=%d" % (
        rc, [(n["rc"], round(n["secs"], 1)) for n in nested], ids, len(L["repos"]["backend-api"]["iterations"]))


def case_lk04():
    d = fixture("lk04")
    holder, flag = hold(d, "log-step")
    before = sha(os.path.join(d, "QA-LEDGER.json"))
    p = q(d, "log-step", *ADD, "--iteration", "1", "--reported", "0", "--gated-reported", "0",
          env={"USCHA_LEDGER_LOCK_TIMEOUT": "0"})
    same = sha(os.path.join(d, "QA-LEDGER.json")) == before
    refused = p.returncode == 2 and ("pid %d" % holder.pid) in text(p) and "log-step" in text(p)
    release_hold(holder, flag)
    p2 = q(d, "log-step", *ADD, "--iteration", "1", "--reported", "0", "--gated-reported", "0",
           env={"USCHA_LEDGER_LOCK_TIMEOUT": "0"})
    # a short writer on a ledger that does not exist leaves no lock file behind
    p3 = q(d, "log-step", "--ledger", "typo.json", *ADD[0:0], "--repo", "backend-api", "--tool", "code-review",
           "--iteration", "1", "--reported", "0", "--gated-reported", "0")
    no_stray = p3.returncode != 0 and not os.path.exists(os.path.join(d, "typo.json.lock"))
    # a filesystem that cannot lock: the refusal names the errno and says so
    import errno
    real_try = eng._lock_try

    def no_locks(fd):
        raise OSError(errno.ENOLCK, "No locks available")
    eng._lock_try = no_locks
    try:
        rc4, out4, err4, exc4 = inproc(d, ["review-start"] + ADD + ["--iteration", "2"])
    finally:
        eng._lock_try = real_try
    enolck = (exc4 is None and rc4 == 2 and "ENOLCK" in out4 + err4 and "does not support locking" in out4 + err4)
    # POSIX: the lock file is created 0666 minus the umask, so a second user of a shared repo can open it
    mode_ok = True
    if os.name != "nt":
        mask = os.umask(0)
        os.umask(mask)
        mode_ok = (os.stat(os.path.join(d, "QA-LEDGER.json.lock")).st_mode & 0o777) == (0o666 & ~mask)
    ok = refused and same and p2.returncode == 0 and no_stray and enolck and mode_ok
    return ok, "held rc=%s names-holder=%s unchanged=%s; after release rc=%s; typo ledger leaves no lock=%s; ENOLCK named=%s (rc %s); mode ok=%s | %s" % (
        p.returncode, refused, same, p2.returncode, no_stray, enolck, rc4, mode_ok, text(p)[-160:].replace(NL, " "))


def case_lk05():
    d = fixture("lk05")
    holder, flag = hold(d, "review-start")
    kill_hard(holder)
    p = q(d, "review-start", *ADD, "--iteration", "1", env={"USCHA_LEDGER_LOCK_TIMEOUT": "0"})
    lockp = os.path.join(d, "QA-LEDGER.json.lock")
    lock_kept = os.path.isfile(lockp)
    info = {}
    try:
        with open(lockp, "rb") as fh:
            info = json.loads(fh.read().split(bytes([10]))[0].decode("utf-8"))
    except (OSError, ValueError):
        pass
    took_it = info.get("command") == "review-start" and info.get("pid") != holder.pid
    ok = p.returncode == 0 and lock_kept and took_it and len(led(d).get("reviews") or []) == 1
    return ok, "rc after crash=%s lock file kept=%s next writer wrote its holder info=%s | %s" % (
        p.returncode, lock_kept, took_it, text(p)[-120:].replace(NL, " "))


def case_lk06():
    d = fixture("lk06")
    path = os.path.join(d, "QA-LEDGER.json")
    real_save = eng._save

    def foreign_then_save(p, data):
        with io.open(p, encoding="utf-8") as fh:
            obj = json.load(fh)
        obj["foreign_marker"] = "x"
        obj["integrity"] = {"sha256": eng._integrity_hash(obj)}
        with io.open(p, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(obj, indent=2))
        return real_save(p, data)
    eng._save = foreign_then_save
    try:
        rc, out, err, exc = inproc(d, ["review-start"] + ADD + ["--iteration", "1"])
    finally:
        eng._save = real_save
    after = led(d)
    ok = (exc is None and rc == 2 and "lock protocol" in out + err and after.get("foreign_marker") == "x"
          and not after.get("reviews"))
    return ok, "rc=%s exc=%s foreign kept=%s reviews=%s | %s" % (
        rc, type(exc).__name__ if exc else None, after.get("foreign_marker"), len(after.get("reviews") or []),
        (out + err)[-160:].replace(NL, " "))


def replace_spy(plan, seen, real):
    def fake(src, dst, *a, **k):
        if os.path.basename(str(dst)) == "QA-LEDGER.json":
            seen.append(str(src))
            step = plan(len(seen))
            if step is not None:
                raise step
        return real(src, dst, *a, **k)
    return fake


def winerr(code):
    e = PermissionError(13, "Permission denied")
    e.winerror = code
    return e


def case_lk07():
    notes = []
    real = os.replace
    real_sleep, real_mono = getattr(eng, "_sleep", None), getattr(eng, "_mono", None)
    eng._sleep = lambda s: None
    try:
        # (a) two failures, then success on the third try
        d = fixture("lk07a")
        seen = []
        os.replace = replace_spy(lambda n: winerr(32) if n <= 2 else None, seen, real)
        try:
            rc, out, err, exc = inproc(d, ["review-start"] + ADD + ["--iteration", "1"])
        finally:
            os.replace = real
        stray = glob.glob(os.path.join(d, "QA-LEDGER.json*.tmp")) + glob.glob(os.path.join(d, "QA-LEDGER.json.tmp"))
        a_ok = exc is None and rc == 0 and len(seen) == 3 and not stray and len(led(d).get("reviews") or []) == 1
        notes.append("a: rc=%s exc=%s replace calls=%d stray=%d" % (rc, type(exc).__name__ if exc else None, len(seen), len(stray)))
        # (b) always failing, the budget clock runs out at once
        d = fixture("lk07b")
        before = sha(os.path.join(d, "QA-LEDGER.json"))
        seen = []
        ticks = [0.0]

        def mono():
            ticks[0] += 1000.0
            return ticks[0]
        eng._mono = mono
        os.replace = replace_spy(lambda n: winerr(32), seen, real)
        try:
            rc, out, err, exc = inproc(d, ["review-start"] + ADD + ["--iteration", "1"])
        finally:
            os.replace = real
            if real_mono is not None:
                eng._mono = real_mono
            else:
                del eng._mono
        stray = glob.glob(os.path.join(d, "QA-LEDGER.json*.tmp")) + glob.glob(os.path.join(d, "QA-LEDGER.json.tmp"))
        msg = out + err
        b_ok = (exc is None and rc == 2 and "a reader holds QA-LEDGER.json open (winerror 32)" in msg
                and not stray and sha(os.path.join(d, "QA-LEDGER.json")) == before)
        notes.append("b: rc=%s exc=%s stray=%d unchanged=%s | %s" % (
            rc, type(exc).__name__ if exc else None, len(stray), sha(os.path.join(d, "QA-LEDGER.json")) == before,
            msg[-120:].replace(NL, " ")))
        # (c) two saves never share a tmp name, and none is the old shared one
        d = fixture("lk07c")
        seen = []
        os.replace = replace_spy(lambda n: None, seen, real)
        try:
            inproc(d, ["review-start"] + ADD + ["--iteration", "1"])
            inproc(d, ["review-start"] + ADD + ["--iteration", "2"])
        finally:
            os.replace = real
        shared = os.path.join(d, "QA-LEDGER.json.tmp")
        c_ok = (len(seen) == 2 and len(set(seen)) == 2
                and all(os.path.normcase(os.path.abspath(s)) != os.path.normcase(shared) for s in seen))
        notes.append("c: tmp names=%s" % [os.path.basename(s) for s in seen])
    finally:
        os.replace = real
        if real_sleep is not None:
            eng._sleep = real_sleep
        elif hasattr(eng, "_sleep"):
            del eng._sleep
    return a_ok and b_ok and c_ok, "; ".join(notes)


def savers_of_engine():
    """the subcommands whose body reaches _save, read off the engine source: a call graph over
    the module-level functions that never follows a cmd_ function (dashboard calls readiness)"""
    with io.open(IMPL, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    calls = {k: {c.func.id for c in ast.walk(n) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
             for k, n in funcs.items()}

    def reaches(name, seen):
        if name in seen:
            return False
        seen.add(name)
        if "_save" in calls.get(name, ()):
            return True
        return any(reaches(c, seen) for c in calls.get(name, ()) if c in funcs and not c.startswith("cmd_"))
    import argparse
    sub = [a for a in eng.build_parser()._actions if isinstance(a, argparse._SubParsersAction)][0]
    out = set()
    for name, sp in sub.choices.items():
        fn = sp.get_default("func")
        if fn is not None and fn.__name__ in funcs and reaches(fn.__name__, set()):
            out.add(name)
    return out


def case_lk08():
    d = fixture("lk08")
    path = os.path.join(d, "QA-LEDGER.json")
    notes = []
    before = sha(path)
    data = led(d)
    data["step_counter"] = 99
    try:
        eng._save(path, data)
        a_ok = False
        notes.append("a: _save without the lock wrote")
    except Exception as exc:
        a_ok = sha(path) == before
        notes.append("a: raised %s, unchanged=%s" % (type(exc).__name__, a_ok))
    orig = getattr(eng, "_SHORT_WRITERS", None)
    eng._SHORT_WRITERS = frozenset(set(orig or ()) - {"review-start"})
    before = sha(path)
    try:
        rc, out, err, exc = inproc(d, ["review-start"] + ADD + ["--iteration", "1"])
    finally:
        if orig is not None:
            eng._SHORT_WRITERS = orig
        else:
            del eng._SHORT_WRITERS
    b_ok = exc is not None and "review-start" in str(exc) and sha(path) == before
    notes.append("b: unclassified review-start exc=%s unchanged=%s" % (type(exc).__name__ if exc else None, sha(path) == before))
    short = set(getattr(eng, "_SHORT_WRITERS", ()))
    long_ = set(getattr(eng, "_LONG_WRITERS", ()))
    savers = savers_of_engine()
    c_ok = bool(short) and bool(long_) and not (short & long_) and (short | long_) == savers
    notes.append("c: savers=%d classified=%d (short %d, long %d) missing=%s extra=%s" % (
        len(savers), len(short | long_), len(short), len(long_), sorted(savers - short - long_)[:4],
        sorted((short | long_) - savers)[:4]))
    return a_ok and b_ok and c_ok, "; ".join(notes)


def case_lk09():
    notes, oks = [], []
    # the generated .gitignore, and an existing one left alone
    repo = os.path.join(tmp("lk09a"), "backend-api")
    write(os.path.join(repo, "pyproject.toml"), "[project]" + NL + "name = 1" + NL)
    p = subprocess.run([sys.executable, INST, "init", "--repo", repo, "--json"], cwd=repo, env=ENV,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    gi = os.path.join(repo, ".gitignore")
    body = io.open(gi, encoding="utf-8").read() if os.path.isfile(gi) else ""
    pats = ("QA-LEDGER*.json.lock", "QA-LEDGER*.json.*.tmp", "QA-LEDGER*.json.recovery-*")
    lines = [ln.strip() for ln in body.split(NL)]
    oks.append(p.returncode == 0 and all(x in lines for x in pats))
    notes.append("generated lists=%s" % [x for x in pats if x in lines])
    repo2 = os.path.join(tmp("lk09b"), "backend-api")
    write(os.path.join(repo2, "pyproject.toml"), "[project]" + NL + "name = 1" + NL)
    write(os.path.join(repo2, ".gitignore"), "custom-content" + NL)
    subprocess.run([sys.executable, INST, "init", "--repo", repo2, "--json"], cwd=repo2, env=ENV,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    oks.append(io.open(os.path.join(repo2, ".gitignore"), encoding="utf-8").read() == "custom-content" + NL)
    # the review exclusions name the footprint
    d = fixture("lk09c", gitignore="QA-LEDGER.json" + NL + "reports/" + NL + "started-*" + NL + "go-*" + NL)
    lp = os.path.join(d, "QA-LEDGER.json")
    foot = [lp + ".lock", lp + ".abc123.tmp", lp + ".recovery-test-run-20261126T000000Z-1.json"]
    for f in foot:
        write(f, "x")
    work = eng._repo_git_toplevel(d)
    ex = eng._review_exclusions(d, "python", lp, work)
    names = [os.path.basename(f) for f in foot]
    oks.append(all(n in ex for n in names))
    notes.append("exclusions=%s" % sorted(n for n in names if n in ex))
    # this repo's own .gitignore
    rgi = os.path.join(root, ".gitignore")
    if os.path.isfile(rgi):
        rl = [ln.strip() for ln in io.open(rgi, encoding="utf-8").read().split(NL)]
        oks.append(all(x in rl for x in pats))
        notes.append("repo .gitignore carries=%s" % [x for x in pats if x in rl])
    # the footprint moves neither a review tree nor the origin nor the seal
    d = fixture("lk09d", gitignore="QA-LEDGER.json" + NL + "reports/" + NL + "started-*" + NL + "go-*" + NL)
    q(d, "review-start", *ADD, "--iteration", "1")
    lock = os.path.join(d, "QA-LEDGER.json.lock")
    made = os.path.isfile(lock)
    oks.append(made)
    stamp_with = eng._review_stamp(d, "python", os.path.join(d, "QA-LEDGER.json"))
    saved = io.open(lock, "rb").read() if made else b""
    if made:
        os.remove(lock)
    stamp_without = eng._review_stamp(d, "python", os.path.join(d, "QA-LEDGER.json"))
    if made:
        with open(lock, "wb") as fh:
            fh.write(saved)
    oks.append(stamp_with == stamp_without)
    q(d, "snapshot", "--repo", "backend-api", "--phase", "pre")
    origin = led(d)["repos"]["backend-api"]["snapshots"][-1].get("origin") or {}
    seal = q(d, "check-terminado", "--json")
    oks.append(origin.get("dirty") is False and ".lock" not in text(seal))
    notes.append("lock created=%s stamp equal=%s origin.dirty=%s seal mentions lock=%s" % (
        made, stamp_with == stamp_without, origin.get("dirty"), ".lock" in text(seal)))
    return all(oks), "; ".join(notes) + " | oks=%s" % oks


def read_recovery(d, command):
    found = sorted(glob.glob(os.path.join(d, "QA-LEDGER.json.recovery-" + command + "-*.json")))
    if not found:
        return None, None
    with io.open(found[-1], encoding="utf-8") as fh:
        return found[-1], json.load(fh)


def case_lk10():
    d = fixture("lk10")
    path = os.path.join(d, "QA-LEDGER.json")
    proc, log = start_run(d, "a")
    wait_for(os.path.join(d, "started-a"), proc)
    make = getattr(eng, "_ledger_lock", None)
    cm = make(path, "helper") if make else contextlib.nullcontext()
    with cm:
        L = eng._load(path)
        del L["repos"]["backend-api"]
        eng._save(path, L)
    release_run(d, "a")
    rc, out = finish_run(proc, log, d, "a")
    after = led(d)
    rpath, rec = read_recovery(d, "test-run")
    record = (rec or {}).get("record") or {}
    # a failure AFTER the record was appended (the snapshot) must not leave a TR in the ledger AND a
    # recovery file claiming it did not land: the run lands once, or not at all
    d2 = fixture("lk10b")
    write(os.path.join(d2, "rep.py"), REPSRC)
    conf = json.load(io.open(os.path.join(d2, "uscha.config.json"), encoding="utf-8"))
    conf["repos"][0]["test_command"] = [EXE, "rep.py"]
    write(os.path.join(d2, "uscha.config.json"), json.dumps(conf, indent=2) + NL)
    real_snap = eng._snapshot

    def exploding(L, n, *rest):
        raise SystemExit("[qa_ledger] snapshot exploded")
    eng._snapshot = exploding
    try:
        rc2, out2, err2, exc2 = inproc(d2, ["test-run", "--repo", "backend-api"])
    finally:
        eng._snapshot = real_snap
    after2 = led(d2)
    rp2, _rec2 = read_recovery(d2, "test-run")
    once = exc2 is None and rc2 == 2 and rp2 is not None and not after2.get("test_runs")
    ok = (once and rc == 2 and "backend-api" in out and "unknown repo" in out and not after.get("test_runs")
          and not [s for s in after.get("steps") or [] if s.get("kind") == "snapshot"]
          and rpath is not None and "id" not in record and record.get("exit_code") == 0
          and bool(record.get("reports")))
    return ok, "failure after the append: rc=%s recovery=%s runs in ledger=%d; rc=%s runs=%s snapshot steps=%d recovery=%s record keys=%s | %s" % (
        rc2, bool(rp2), len(after2.get("test_runs") or []), rc, len(after.get("test_runs") or []), len([s for s in after.get("steps") or [] if s.get("kind") == "snapshot"]),
        os.path.basename(rpath) if rpath else None, sorted(record)[:6], out[-140:].replace(NL, " "))


def case_lk11():
    d = fixture("lk11")
    proc, log = start_run(d, "a", timeout=0)
    wait_for(os.path.join(d, "started-a"), proc)
    holder, flag = hold(d, "log-step")
    before = sha(os.path.join(d, "QA-LEDGER.json"))
    release_run(d, "a")
    rc, out = finish_run(proc, log, d, "a")
    same = sha(os.path.join(d, "QA-LEDGER.json")) == before
    release_hold(holder, flag)
    rpath, rec = read_recovery(d, "test-run")
    record = (rec or {}).get("record") or {}
    # an invalid USCHA_LEDGER_LOCK_TIMEOUT refuses at the START of a long command (before minutes of work)
    d3 = fixture("lk11b")
    proc3, log3 = start_run(d3, "a", mode="nested", timeout="abc")
    rc3, out3 = finish_run(proc3, log3, d3, "a")
    early = (rc3 == 2 and "USCHA_LEDGER_LOCK_TIMEOUT" in out3 and not os.path.exists(os.path.join(d3, "nested.json"))
             and read_recovery(d3, "test-run")[0] is None and not led(d3).get("test_runs"))
    cr = q(d3, "cleanroom", "--repo", "backend-api", "--run", "echo x", env={"USCHA_LEDGER_LOCK_TIMEOUT": "abc"})
    early_cr = (cr.returncode == 2 and "USCHA_LEDGER_LOCK_TIMEOUT" in text(cr) and "NOT land" not in text(cr)
                and read_recovery(d3, "cleanroom")[0] is None)
    ok = early and early_cr and (rc == 2 and ("pid %d" % holder.pid) in out and "recovery" in out and same and rpath is not None
          and os.path.basename(rpath) in out.replace(NL, " ") and "id" not in record and "n" not in record
          and record.get("exit_code") == 0)
    return ok, "bad timeout refuses early: test-run=%s cleanroom=%s (rc %s/%s); rc=%s names holder=%s unchanged=%s recovery=%s | %s" % (
        early, early_cr, rc3, cr.returncode, rc, ("pid %d" % holder.pid) in out, same, os.path.basename(rpath) if rpath else None,
        out[-200:].replace(NL, " "))


def case_lk12():
    d = fixture("lk12")
    emp = tmp("lk12-empty")
    old = tmp("lk12-old")
    write(os.path.join(old, "uscha-devloop", "SKILL.md"), "<!-- uscha kit: 2.17.0 -->" + NL)
    plain = q(d, "doctor", "--installed", emp)
    rx = re.compile(r"engines at 2\.18\.3 or older take no lock")
    n_plain = len(rx.findall(text(plain)))
    outd = q(d, "doctor", "--installed", old)
    n_out = len(rx.findall(text(outd)))
    names_root = old in text(outd) or os.path.normcase(old) in os.path.normcase(text(outd))
    same_rc = plain.returncode == outd.returncode
    # the gitignore advice: the lock exists, the project .gitignore does not ignore it
    q(d, "review-start", *ADD, "--iteration", "1")
    write(os.path.join(d, ".gitignore"), "QA-LEDGER.json" + NL + "reports/" + NL)
    adv = q(d, "doctor", "--installed", emp)
    advised = ".gitignore" in text(adv) and "QA-LEDGER" in text(adv) and ".lock" in text(adv)
    write(os.path.join(d, ".gitignore"), "QA-LEDGER*" + NL + "reports/" + NL)
    quiet = q(d, "doctor", "--installed", emp)
    not_advised = text(quiet).count("does not ignore") == 0
    ok = n_plain == 1 and n_out == 1 and names_root and same_rc and advised and not_advised
    return ok, "line once=%s/%s names outdated root=%s same exit=%s advises=%s quiet when ignored=%s" % (
        n_plain, n_out, names_root, same_rc, advised, not_advised)


def measure():
    res["AC-LK-01"], why["AC-LK-01"] = run_case(case_lk01)
    res["AC-LK-02"], why["AC-LK-02"] = run_case(case_lk02)
    res["AC-LK-03"], why["AC-LK-03"] = run_case(case_lk03)
    res["AC-LK-04"], why["AC-LK-04"] = run_case(case_lk04)
    res["AC-LK-05"], why["AC-LK-05"] = run_case(case_lk05)
    res["AC-LK-06"], why["AC-LK-06"] = run_case(case_lk06)
    res["AC-LK-07"], why["AC-LK-07"] = run_case(case_lk07)
    res["AC-LK-08"], why["AC-LK-08"] = run_case(case_lk08)
    res["AC-LK-09"], why["AC-LK-09"] = run_case(case_lk09)
    res["AC-LK-10"], why["AC-LK-10"] = run_case(case_lk10)
    res["AC-LK-11"], why["AC-LK-11"] = run_case(case_lk11)
    res["AC-LK-12"], why["AC-LK-12"] = run_case(case_lk12)


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".lk-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
