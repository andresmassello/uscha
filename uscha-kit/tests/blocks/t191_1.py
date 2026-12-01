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

BASE = 1700000000 * 10**9
WRITERS = ("review-start", "log-step", "init", "test-run")
CATS = ("tests", "tools", "startup", "lock_wait", "ledger_load", "ledger_save", "git", "walk")


def S(x):
    return int(round(x * 10**9))


def L(cmd, t0, wall, exit=0, req=None, ns=None, n=None, ledger="QA-LEDGER.json", repo=None, save=None):
    nn = {"ledger_load": 0, "ledger_save": 0, "git": 0, "walk": 0, "tests": 0, "tools": 0}
    wrote = (cmd in WRITERS and exit == 0) if save is None else bool(save)
    nn["ledger_save"] = 1 if wrote else 0
    nn.update(n or {})
    nsd = {k: 0 for k in CATS}
    for k, v in (ns or {}).items():
        nsd[k] = S(v)
    return {"v": 1, "kind": "call", "t0": BASE + S(t0), "wall_ns": S(wall), "pid": 1, "cmd": cmd, "req": req,
            "repo": repo, "ledger": ledger, "exit": exit, "ns": nsd, "n": nn}


def MK(op, feature, t0, ledger="QA-LEDGER.json"):
    return {"v": 1, "kind": "cycle", "op": op, "feature": feature, "t0": BASE + S(t0), "pid": 1, "ledger": ledger}


def mklog(rows, older=None, cfg=None, extra=None):
    d = tmp("agg")
    body = NL.join(json.dumps(r) for r in rows) + NL + (extra or "")
    write(plog(d), body)
    if older is not None:
        write(plog(d, ".1"), NL.join(json.dumps(r) for r in older) + NL)
    if cfg is not None:
        write(os.path.join(d, "uscha.config.json"), json.dumps(cfg) + NL)
    return d


def prof(d, *args):
    p = q(d, "profile", "--json", *args)
    try:
        return p.returncode, json.loads(p.stdout)
    except ValueError:
        return p.returncode, {"_raw": text(p)}


def cyc(js):
    return [((c["start_ns"] - BASE) / 1e9, (c["end_ns"] - BASE) / 1e9, c["state"]) for c in js.get("cycles", [])]


def D_row(rows, want, between=None, extra=None):
    d = mklog(rows)
    rc, js = prof(d)
    got = cyc(js)
    ok = rc == 0 and got == want and (between is None or js.get("between_cycles") == between)
    return ok, js, "got %s want %s between=%s" % (got, want, js.get("between_cycles"))


def c_d01():
    return D_row([L("phase", 0, 1), L("review-start", 10, 1), L("log-step", 20, 2), L("check-terminado", 30, 1)],
                 [(10, 31, "sealed")], 1)


def c_d02():
    return D_row([L("review-start", 0, 1), L("check-terminado", 10, 1), L("phase", 12, 1),
                  L("check-terminado", 20, 1), L("check-terminado", 30, 1), L("log-step", 40, 1)],
                 [(0, 31, "sealed"), (40, 41, "open")], 0)


def c_d03():
    return D_row([L("review-start", 0, 1), L("log-step", 100, 1), L("check-terminado", 200, 1, exit=1)],
                 [(0, 201, "open")])


def c_d04():
    return D_row([L("phase", 0, 1), L("phase", 5, 1), L("review-start", 10, 1)], [(10, 11, "open")], 2)


def c_d05():
    return D_row([L("review-start", 0, 1), L("log-step", 10, 1), L("init", 20, 1), L("log-step", 30, 1)],
                 [(0, 11, "unsealed"), (20, 31, "open")])


def c_d06():
    return D_row([L("review-start", 0, 1), L("log-step", 10, 1), L("phase", 20, 1, req="pr-ready"),
                  L("log-step", 30, 1), L("check-terminado", 40, 1)], [(0, 41, "sealed")])


def c_d07():
    return D_row([L("review-start", 0, 1), L("check-terminado", 10, 1), L("readiness", 20, 1, save=0),
                  L("log-step", 30, 1, exit=2, save=0)], [(0, 11, "sealed")], 2)


def c_d08():
    return D_row([L("review-start", 0, 1, repo="backend-api"), L("phase", 10, 1, req="pr-ready", repo="backend-api"),
                  L("log-step", 20, 1, repo="mobile-app"), L("phase", 30, 1, req="pr-ready", repo="mobile-app"),
                  L("log-step", 40, 1)], [(0, 41, "open")])


def case10():
    notes, oks = [], []
    for name, fn in (("D-1", c_d01), ("D-2", c_d02), ("D-3", c_d03), ("D-4", c_d04), ("D-5", c_d05),
                     ("D-6", c_d06), ("D-7", c_d07), ("D-8", c_d08)):
        ok, js, note = fn()
        oks.append(ok)
        if not ok:
            notes.append(name + ": " + note)
    d = mklog([L("review-start", 0, 1, repo="backend-api"), L("phase", 10, 1, req="pr-ready", repo="backend-api"),
               L("log-step", 20, 1, repo="mobile-app")])
    p = q(d, "profile", "--last")
    oks.append(p.returncode == 0 and "open" in p.stdout)
    return all(oks), "; ".join(notes) or "8 rows ok"


def case11():
    notes, oks = [], []

    def row(name, rows, want, flags=None, unmatched=None, features=None):
        d = mklog(rows)
        rc, js = prof(d)
        got = cyc(js)
        cs = js.get("cycles", [])
        ok = rc == 0 and got == want
        if flags is not None:
            ok = ok and [sorted(c.get("flags", [])) for c in cs] == flags
        if unmatched is not None:
            ok = ok and js.get("unmatched_end") == unmatched
        if features is not None:
            ok = ok and [c.get("feature") for c in cs] == features
        oks.append(ok)
        if not ok:
            notes.append("%s: got %s flags=%s unmatched=%s" % (name, got, [c.get("flags") for c in cs], js.get("unmatched_end")))
    row("M-1", [MK("start", "rate-limit", 0), L("review-start", 5, 1), L("check-terminado", 10, 1), L("log-step", 15, 1),
                MK("end", "rate-limit", 20)], [(0, 20, "closed")], features=["rate-limit"])
    row("M-2", [MK("start", "rate-limit", 0), L("log-step", 5, 1)], [(0, 6, "open")], features=["rate-limit"])
    row("M-3", [MK("start", "rate-limit", 0), L("log-step", 5, 1), MK("start", "export-csv", 10), L("log-step", 15, 1),
                MK("end", "rate-limit", 20), MK("end", "export-csv", 25)],
        [(0, 10, "closed"), (10, 25, "closed")], flags=[["closed_by_next_start"], []], unmatched=1,
        features=["rate-limit", "export-csv"])
    row("M-4", [MK("end", "export-csv", 0), L("review-start", 5, 1), L("check-terminado", 9, 1)], [(5, 10, "sealed")],
        unmatched=1)
    row("M-5", [L("review-start", 0, 1), L("log-step", 10, 1), MK("start", "rate-limit", 20), L("log-step", 25, 1),
                MK("end", "rate-limit", 30)], [(0, 11, "unsealed"), (20, 30, "closed")],
        flags=[["cut_by_marker"], []], features=[None, "rate-limit"])
    return all(oks), "; ".join(notes) or "5 rows ok"


def rows_of(c):
    return {k: c["rows_ns"][k] for k in c["rows_ns"]}


def case12():
    notes, oks = [], []
    c1 = [L("review-start", 0, 2, ns={"git": 1}, n={"git": 1}), L("log-step", 5, 1), L("check-terminado", 1000, 1)]
    d = mklog(c1)
    rc, js = prof(d)
    c = (js.get("cycles") or [{}])[0]
    r = c.get("rows_ns") or {}
    s = 10**9
    sumrows = sum(r.get(k, 0) for k in CATS + ("other",)) - r.get("overlap", 0) + r.get("outside", 0) + r.get("wait", 0)
    oks.append(rc == 0 and c.get("wall_ns") == 1001 * s and sumrows == 1001 * s and r.get("outside") == 3 * s
               and r.get("wait") == 994 * s and r.get("git") == 1 * s and r.get("other") == 3 * s and r.get("overlap") == 0)
    notes.append("C-1 rows=%s" % r)
    d = mklog([L("test-run", 0, 100, ns={"tests": 90}), L("log-step", 10, 1), L("check-terminado", 101, 1)])
    rc, js = prof(d)
    c = (js.get("cycles") or [{}])[0]
    r = c.get("rows_ns") or {}
    sumrows = sum(r.get(k, 0) for k in CATS + ("other",)) - r.get("overlap", 0) + r.get("outside", 0) + r.get("wait", 0)
    oks.append(c.get("wall_ns") == 102 * s and r.get("tests") == 90 * s and r.get("other") == 12 * s
               and r.get("overlap") == 1 * s and r.get("outside") == 1 * s and sumrows == 102 * s)
    notes.append("C-2 rows=%s" % r)
    sl = "QA-LEDGER.slice-a.json"
    d = mklog([L("review-start", 0, 1), L("review-start", 2, 1, ledger=sl), L("check-terminado", 10, 1),
               L("log-step", 12, 1, ledger=sl), L("check-terminado", 20, 1, ledger=sl)])
    rc1, j1 = prof(d)
    rc2, j2 = prof(d, "--ledger", sl)
    oks.append(cyc(j1) == [(0, 11, "sealed")] and cyc(j2) == [(2, 21, "sealed")])
    notes.append("C-3 default=%s slice=%s" % (cyc(j1), cyc(j2)))
    d = mklog([L("review-start", 100, 1), L("log-step", 50, 1)])
    rc, js = prof(d)
    c = (js.get("cycles") or [{}])[0]
    r = c.get("rows_ns") or {}
    oks.append(js.get("clock_anomalies") == 1 and c.get("wall_ns") == 51 * s and r.get("outside") == 49 * s
               and r.get("outside", -1) >= 0 and r.get("wait") == 0)
    notes.append("C-4 anomalies=%s wall=%s outside=%s" % (js.get("clock_anomalies"), c.get("wall_ns"), r.get("outside")))
    # threshold: the flag beats the config, the config beats the default (a 300 s gap)
    rows = [L("review-start", 0, 1), L("check-terminado", 301, 1)]
    cfg1 = {"defaults": {"profile": {"wait_threshold_min": 1}}}
    d = mklog(rows, cfg=cfg1)
    _a, byflag = prof(d, "--wait-threshold", "10")
    _b, bycfg = prof(d)
    d2 = mklog(rows)
    _c, bydef = prof(d2)
    _d, byflag2 = prof(d2, "--wait-threshold", "1")
    g = lambda js: ((js.get("cycles") or [{}])[0].get("rows_ns") or {})
    oks.append(g(byflag).get("outside") == 300 * s and g(bycfg).get("wait") == 300 * s
               and g(bydef).get("outside") == 300 * s and g(byflag2).get("wait") == 300 * s
               and bycfg.get("threshold_s") == 60 and bydef.get("threshold_s") == 600)
    notes.append("C-5 flag=%s cfg=%s default=%s" % (g(byflag).get("outside"), g(bycfg).get("wait"), g(bydef).get("outside")))
    return all(oks), "; ".join(notes)


def case13():
    oks, notes = [], []
    d = mkrepo("r13")
    os.makedirs(os.path.join(d, ".uscha"))
    big = b"x" * 5242880
    with open(plog(d), "wb") as fh:
        fh.write(big)
    q(d, *LOGSTEP)
    old = open(plog(d, ".1"), "rb").read() if os.path.isfile(plog(d, ".1")) else b""
    oks.append(old == big and len(lines(d)) == 1)
    notes.append("O-1 kept=%s current=%d" % (old == big, len(lines(d))))
    # a rotation that cannot happen (.1 is a directory) never drops the line
    d = mkrepo("r13b")
    os.makedirs(os.path.join(d, ".uscha", "profile.jsonl.1"))
    with open(plog(d), "wb") as fh:
        fh.write(big + NL.encode("utf-8"))
    p_ = q(d, *LOGSTEP)
    tail = open(plog(d), "rb").read().split(b"\n")
    try:
        last = json.loads(tail[-2].decode("utf-8"))
    except (ValueError, IndexError):
        last = {}
    oks.append(p_.returncode == 0 and last.get("cmd") == "log-step" and "Traceback" not in p_.stderr)
    notes.append("O-1b rc=%s appended=%s" % (p_.returncode, last.get("cmd")))
    # first line of .1 is judged per ledger: a slice line first must not hide the truncated default cycle
    sl = "QA-LEDGER.slice-a.json"
    d = mklog([L("check-terminado", 30, 1)], older=[L("phase", 0, 1, ledger=sl), L("log-step", 10, 1)])
    rc, js = prof(d)
    cs = js.get("cycles") or []
    oks.append(bool(cs) and "possibly_truncated" in cs[0].get("flags", []))
    notes.append("O-5 flags=%s" % [c.get("flags") for c in cs])
    d = mklog([L("log-step", 20, 1), L("check-terminado", 30, 1)],
              older=[L("phase", 0, 1), L("review-start", 5, 1), L("log-step", 10, 1)])
    rc, js = prof(d)
    cs = js.get("cycles") or []
    oks.append(cyc(js) == [(5, 31, "sealed")] and cs and "possibly_truncated" not in cs[0].get("flags", []))
    notes.append("O-2 %s" % cyc(js))
    d = mklog([L("check-terminado", 30, 1)], older=[L("log-step", 10, 1)])
    rc, js = prof(d)
    cs = js.get("cycles") or []
    oks.append(bool(cs) and "possibly_truncated" in cs[0].get("flags", []))
    notes.append("O-3 flags=%s" % [c.get("flags") for c in cs])
    d = mklog([L("review-start", 5, 1), L("log-step", 10, 1), L("log-step", 20, 1), L("check-terminado", 30, 1)],
              older=[L("phase", 0, 1)])
    _r, j1 = prof(d)
    id1 = (j1.get("cycles") or [{}])[0].get("id")
    d2 = mklog([L("phase", 40, 1)], older=[L("review-start", 5, 1), L("log-step", 10, 1), L("log-step", 20, 1),
                                           L("check-terminado", 30, 1)])
    _r, j2 = prof(d2)
    c2 = (j2.get("cycles") or [{}])[0]
    pick = q(d2, "profile", "--cycle", str(id1), "--json")
    oks.append(bool(id1) and c2.get("id") == id1 and pick.returncode == 0)
    notes.append("O-4 id %s -> %s" % (id1, c2.get("id")))
    return all(oks), "; ".join(notes)


def case14():
    good = [L("review-start", 0, 1), L("check-terminado", 10, 1)]
    torn = '{"v":1,"kind":"call","t0":17' + NL + "garbage" + NL + json.dumps(dict(L("log-step", 2, 1), v=2)) + NL
    d = mklog(good, extra=torn)
    p = q(d, "profile", "--json")
    try:
        js = json.loads(p.stdout)
    except ValueError:
        return False, "no json: " + text(p)[:120]
    ok2, note2 = case14b()
    return (p.returncode == 0 and js.get("unreadable_lines") == 3 and len(js.get("cycles", [])) == 1 and ok2), \
        "rc=%s unreadable=%s cycles=%d | corrupt values: %s" % (p.returncode, js.get("unreadable_lines"),
                                                                 len(js.get("cycles", [])), note2)


def case14b():
    good = [L("review-start", 0, 1), L("check-terminado", 10, 1)]
    bad = [dict(L("log-step", 2, 1), t0=10**30), dict(L("log-step", 3, 1), ns={"git": -5, "startup": 0}),
           dict(L("log-step", 4, 1), n={"git": "many"}), dict(L("log-step", 5, 1), wall_ns=-1)]
    d = mklog(good, extra=NL.join(json.dumps(b) for b in bad) + NL)
    p = q(d, "profile", "--json")
    try:
        js = json.loads(p.stdout)
    except ValueError:
        return False, "no json: " + text(p)[:160]
    return (p.returncode == 0 and js.get("unreadable_lines") == 4 and len(js.get("cycles", [])) == 1
            and "Traceback" not in p.stderr), "rc=%s unreadable=%s" % (p.returncode, js.get("unreadable_lines"))


def case15():
    oks, notes = [], []
    d = mklog([L("review-start", 0, 2, ns={"git": 1}, n={"git": 1}), L("log-step", 5, 1), L("check-terminado", 1000, 1)])
    rc, js = prof(d, "--last")
    c = js.get("cycle") or {}
    rows = c.get("rows") or {}
    want = {"tests": 0.0, "tools": 0.0, "startup": 0.0, "lock_wait": 0.0, "ledger_load": 0.0, "ledger_save": 0.0,
            "git": 1.0, "walk": 0.0, "other": 3.0, "overlap": 0.0, "outside": 3.0, "wait": 994.0}
    top = c.get("top") or []
    oks.append(rc == 0 and js.get("status") == "ok" and rows == want and c.get("wall_s") == 1001.0
               and c.get("state") == "sealed" and c.get("index") == 1 and c.get("counts", {}).get("calls") == 3
               and [t.get("cmd") for t in top] == ["review-start", "check-terminado", "log-step"]
               and top[0].get("dominant") == "git" and top[0].get("engine_s") == 2.0)
    notes.append("P-1 rc=%s rows=%s" % (rc, rows))
    rows7 = [L("review-start", 0, 1)] + [L("cmd%d" % i, 10 + i, 1 + i) for i in range(1, 7)] + [L("check-terminado", 100, 1)]
    d = mklog(rows7)
    p = q(d, "profile", "--last")
    section = []
    on = False
    for ln in p.stdout.split(NL):
        if "top" in ln and "engine" in ln:
            on = True
            continue
        if on:
            if not ln.strip():
                break
            section.append(ln.split()[0])
    _r, j7 = prof(d, "--last")
    jt = [t["cmd"] for t in (j7.get("cycle") or {}).get("top", [])]
    labels = all(x in p.stdout for x in ("other Python (remainder)", "outside the engine (unattributed)",
                                        "wait / human (> 10 min)"))
    oks.append(p.returncode == 0 and len(section) == 5 and section == jt and len(jt) == 5 and labels)
    notes.append("P-2 text-top=%s json-top=%s labels=%s" % (section, jt, labels))
    e = tmp("p3")
    p1, p2 = q(e, "profile", "--last"), q(e, "profile", "--last", "--json")
    try:
        j = json.loads(p2.stdout)
    except ValueError:
        j = {}
    oks.append(p1.returncode == 2 and p2.returncode == 2 and "no profile data (.uscha/profile.jsonl absent)" in text(p1)
               and j.get("status") == "no-data")
    notes.append("P-3 rc=%s/%s json=%s" % (p1.returncode, p2.returncode, j.get("status")))
    return all(oks), "; ".join(notes)


def case16():
    texts = []
    p = os.path.join(kit, ".claude", "skills", "uscha-status", "SKILL.md")
    try:
        texts.append(io.open(p, encoding="utf-8", newline="").read())
    except OSError:
        return False, "missing " + p
    both = all("profile --last --json" in t and "no profile data" in t and "the one engine read" in t for t in texts)
    return both, "instructs=%s" % both


def measure():
    for cid, fn in (("AC-PROF-10", case10), ("AC-PROF-11", case11), ("AC-PROF-12", case12), ("AC-PROF-13", case13),
                    ("AC-PROF-14", case14), ("AC-PROF-15", case15), ("AC-PROF-16", case16)):
        res[cid], why[cid] = run_case(fn)


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".prof-agg-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))

