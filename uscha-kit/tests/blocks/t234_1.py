import hashlib, io, json, os, subprocess, sys, tempfile, time
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
NL = chr(10)
PY = sys.executable
CR, JD, IM = "code-review", "judgment-day", "improve"
FLOOR = (CR, JD, IM)
OWN = tempfile.mkdtemp(prefix="uscha-af-")           # everything this block makes lives under one directory it removes at the end
HOME_ISO = os.path.join(OWN, "home")
os.makedirs(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "USCHA_PROFILE", "T234_FAIL"):
    ENV.pop(_k, None)
res, why = {}, {}
N = [0]
# ADR: architecture-fitness -- see docs/adr/ADR-078-architecture-fitness.md

# The fixture "architecture tool": a tiny Python script whose exit code is its verdict. It appends its tag and its working directory to a log
# (so the order and the cwd are observable), prints a marker the ledger must never hold, and then does what its mode says.
ARCH = NL.join([
    "import os, sys, time",
    "mode, tag, log = sys.argv[1], sys.argv[2], sys.argv[3]",
    "open(log, 'a').write(tag + ' ' + os.path.realpath(os.getcwd()) + chr(10))",
    "print('RULE-LAYERS ' + tag + ' SECRET-OUT-123')",
    "if mode == 'flag':",
    "    mode = open(log + '.flag').read().strip()",
    "if mode == 'emit':",
    "    open('arch-report.json', 'w').write('{}')",
    "if mode == 'flood':",
    "    for _ in range(9000):",
    "        print('X' * 999)",
    "if mode == 'fail':",
    "    sys.exit(1)",
    "if mode == 'sleep':",
    "    time.sleep(60)",
    "sys.exit(0)", ""])
RUN = NL.join(["import os, sys, time",
               "os.makedirs('reports', exist_ok=True)",
               "open(os.path.join('reports', 'junit.xml'), 'w').write('<testsuite tests=\"1\" failures=\"0\" timestamp=\"%r\"><testcase name=\"t\"/></testsuite>' % time.time())",
               "sys.exit(0)", ""])
# the score is the ACCEPTANCE checkbox ratio (every box ticked) plus a sliver of convergence, so a BROKEN run, which also stops the repo from
# converging, leaves a raw score of 99 and the cap at 65 is what the reader sees
WEIGHTS = {"acceptance": 0, "adr": 99, "coverage": 0, "static_gate": 0, "convergence": 1, "integration": 0}


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def sh(d, *argv):
    return subprocess.run(list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                          encoding="utf-8", errors="replace", env=ENV)


def q(d, *argv, env=None):
    return run_q(d, *argv, eng=ENG, env=env or ENV, merge=False)


def fresh(label):
    N[0] += 1
    d = os.path.join(OWN, "%s-%d" % (label, N[0]))
    os.makedirs(d)
    return d


_SCRIPT = []


def script():
    if not _SCRIPT:
        d = fresh("tool")
        write(os.path.join(d, "arch-fit.py"), ARCH)
        _SCRIPT.append(os.path.join(d, "arch-fit.py"))
    return _SCRIPT[0]


def cmd(mode, tag, log):
    return [PY, script(), mode, tag, log]


def git_init(d):
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"],
                 ["git", "config", "commit.gpgsign", "false"], ["git", "add", "-A"], ["git", "commit", "-qm", "base"]):
        sh(d, *argv)


def redeclare(d, cmds):
    """rewrite the live config's architecture_commands for repo `api` (what a project does when it edits uscha.config.json)"""
    cfgp = os.path.join(d, "uscha.config.json")
    cfg = json.loads(read(cfgp))
    cfg["repos"][0]["architecture_commands"] = cmds
    write(cfgp, json.dumps(cfg, indent=2) + NL)


def arch_project(cmds, timeout=None, path=".", label="af", git=True):
    """a git repo with the real engine's ledger: a python repo `api` (source under `path`) declaring `cmds` as architecture_commands"""
    d = fresh(label)
    write(os.path.join(d, path, "m.py"), "v = 0" + NL)
    write(os.path.join(d, "ACCEPTANCE.md"), "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL)
    entry = {"name": "api", "path": path, "type": "python"}
    if cmds is not None:
        entry["architecture_commands"] = cmds
    cfg = {"defaults": {"acceptance_file": "ACCEPTANCE.md"}, "repos": [entry], "integration": {"enabled": False}}
    if timeout is not None:
        cfg["architecture"] = {"timeout_s": timeout}
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    if git:
        git_init(d)
    r = q(d, "init", "--config", "uscha.config.json")
    assert r.returncode == 0, r.stdout + r.stderr
    return d


def runs(d):
    return read_ledger(d).get("arch_runs") or []


def raw(d):
    with io.open(os.path.join(d, "QA-LEDGER.json"), "rb") as fh:
        return fh.read()


def rj(d, *flags):
    r = q(d, "readiness", "--json", *flags)
    try:
        return json.loads(r.stdout)
    except ValueError:
        return {"_unparsed": r.stdout + r.stderr}


def out(r):
    return r.stdout + r.stderr


def lines(path):
    return read(path).splitlines() if os.path.isfile(path) else []


# -- a complete project: every other condition of pr-ready is met, so what moves pr-ready is the architecture state ----------------
def report(tool, rid):
    return ("# %s report %s%s%sScope: the diff under review, read end to end, with the callers of every changed function and the tests that "
            "cover them. Every finding below names its file:line and a reproduction.%s%sreported: 0, gated (BLOCKER+CRITICAL+HIGH): 0%s"
            % (tool, rid, NL, NL, NL, NL, NL))


def n_steps(d, tool):
    return sum(1 for s in read_ledger(d)["repos"]["api"]["iterations"] if s.get("tool") == tool and s.get("category", "agent") == "agent")


def rv_pass(d, tool):
    it = n_steps(d, tool) + 1
    rid = json.loads(q(d, "review-start", "--repo", "api", "--tool", tool, "--iteration", str(it), "--json").stdout)["id"]
    full = os.path.join(d, ".uscha", "reviews", "%s-%d.md" % (tool, it))
    write(full, report(tool, rid))
    return q(d, "log-step", "--repo", "api", "--tool", tool, "--iteration", str(it), "--reported", "0", "--gated-reported", "0",
             "--tests-passed", "true", "--review", rid, "--findings", full)


def complete_project(cmds, timeout=None):
    """a project every condition of pr-ready holds for: green witnessed tests, the three floor passes over the final code, a witnessed
    static run (the same fixture T212 uses for a finished project) -- with `cmds` declared as architecture_commands"""
    from _witness import static_complete
    d = fresh("done")
    for name, body in (("a.py", "v = 0" + NL), ("run.py", RUN), (".gitignore", "__pycache__/" + NL), ("README.md", "# p" + NL),
                       ("test_a.py", "def test_a():" + NL + "    assert True" + NL),
                       ("ACCEPTANCE.md", "# Acceptance" + NL + "- [x] AC-01 - it works" + NL)):
        write(os.path.join(d, name), body)
    dflt = {"qa_tools_external": list(FLOOR), "qa_tools_order": [CR], "test_command_python": [PY.replace(chr(92), "/"), "run.py"],
            "acceptance_file": "ACCEPTANCE.md", "readiness_weights": WEIGHTS}
    cfg = {"defaults": dflt, "repos": [{"name": "api", "path": ".", "type": "python", "architecture_commands": cmds}],
           "integration": {"enabled": False}}
    if timeout is not None:
        cfg["architecture"] = {"timeout_s": timeout}
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    git_init(d)
    r = q(d, "init", "--config", "uscha.config.json")
    assert r.returncode == 0, r.stdout + r.stderr
    r = q(d, "test-run", "--repo", "api")
    assert r.returncode == 0, out(r)[-300:]
    for t in FLOOR:
        r = rv_pass(d, t)
        assert r.returncode == 0, out(r)[-300:]
    static_complete(ENG, d, "QA-LEDGER.json", "api")
    return d


def phase(d, env=None):
    return q(d, "phase", "--repo", "api", "--require", "pr-ready", env=env)


def arch_state(d):
    return ((rj(d).get("architecture") or {}).get("api") or {})


# ------------------------------------------------------------------------------------------------------------------------------
def case01():
    """arch-run runs every declared command in order in the repo's path, whatever the earlier ones exit, and records each exit code and duration"""
    p = []
    log = os.path.join(fresh("log"), "order.log")
    d = arch_project([cmd("ok", "T1", log), cmd("fail", "T2", log), cmd("ok", "T3", log)], path="svc")
    r = q(d, "arch-run", "--repo", "api")
    got = [x.split()[0] for x in lines(log)]
    if got != ["T1", "T2", "T3"]:
        p.append("the commands ran as %r, expected T1 T2 T3 (a failing command must not stop the rest)" % (got,))
    want = os.path.realpath(os.path.join(d, "svc"))
    bad = [x for x in lines(log) if os.path.normcase(x.split(" ", 1)[1]) != os.path.normcase(want)]
    if bad:
        p.append("a command did not run in the repo's path %s: %r" % (want, bad))
    rec = (runs(d) or [{}])[-1]
    cm = rec.get("commands") or []
    if [c.get("exit_code") for c in cm] != [0, 1, 0]:
        p.append("the record holds exit codes %r, expected [0, 1, 0]" % ([c.get("exit_code") for c in cm],))
    if any(not isinstance(c.get("wall_ms"), int) for c in cm) or len(cm) != 3:
        p.append("the record does not hold a duration per command: %r" % (cm,))
    if r.returncode != 1 or rec.get("id") != "AR-1":
        p.append("rc=%s id=%r" % (r.returncode, rec.get("id")))
    return not p, "; ".join(p) or "three commands ran in order in svc/ although the second exited 1; the record holds [0, 1, 0] and a duration each"


def case02():
    """every command exiting 0 is HOLDS (exit 0); any non-zero is BROKEN (exit 1) naming the command"""
    p = []
    log = os.path.join(fresh("log"), "o.log")
    d = arch_project([cmd("ok", "A", log), cmd("ok", "B", log)])
    r = q(d, "arch-run", "--repo", "api")
    if r.returncode != 0 or "HOLDS" not in out(r) or (runs(d) or [{}])[-1].get("status") != "HOLDS":
        p.append("all green: rc=%s status=%r %r" % (r.returncode, (runs(d) or [{}])[-1].get("status"), out(r)[-160:]))
    d = arch_project([cmd("ok", "A", log), cmd("fail", "B", log)])
    r = q(d, "arch-run", "--repo", "api")
    rec = (runs(d) or [{}])[-1]
    if r.returncode != 1 or "BROKEN" not in out(r) or rec.get("status") != "BROKEN":
        p.append("one non-zero: rc=%s status=%r %r" % (r.returncode, rec.get("status"), out(r)[-160:]))
    if "fail B" not in out(r) and "fail" not in out(r).split("broken:")[-1]:
        p.append("the verdict does not name the broken command: %r" % (out(r)[-240:],))
    return not p, "; ".join(p) or "all exit 0 -> HOLDS, rc 0; one exit 1 -> BROKEN, rc 1, the broken command named"


def case03():
    """a command past architecture.timeout_s, or one that cannot start, makes the run UNMEASURED (exit 2) naming the command and the cause"""
    p = []
    log = os.path.join(fresh("log"), "o.log")
    d = arch_project([cmd("sleep", "S", log), cmd("ok", "AFTER", log)], timeout=2)
    t0 = time.time()
    r = q(d, "arch-run", "--repo", "api")
    took = time.time() - t0
    rec = (runs(d) or [{}])[-1]
    if r.returncode != 2 or rec.get("status") != "UNMEASURED":
        p.append("a timeout: rc=%s status=%r %r" % (r.returncode, rec.get("status"), out(r)[-200:]))
    if "timed out" not in out(r) or "sleep" not in out(r):
        p.append("the timeout does not name the command and the cause: %r" % (out(r)[-240:],))
    if took > 40:
        p.append("a 2 s timeout took %.0f s: the command was not killed" % took)
    if "AFTER" not in " ".join(lines(log)):
        p.append("the command after the timed-out one did not run")
    if any(s.get("tool") == "gate:architecture" for s in read_ledger(d)["repos"]["api"]["iterations"]):
        p.append("an UNMEASURED run wrote a gate record (it is neither holds nor broken)")
    d = arch_project([["uscha-no-such-arch-tool-xyz", "--go"], cmd("ok", "AFTER", log)])
    r = q(d, "arch-run", "--repo", "api")
    rec = (runs(d) or [{}])[-1]
    if r.returncode != 2 or rec.get("status") != "UNMEASURED":
        p.append("a command that cannot start: rc=%s status=%r %r" % (r.returncode, rec.get("status"), out(r)[-200:]))
    if "uscha-no-such-arch-tool-xyz" not in out(r) or "could not start" not in out(r):
        p.append("the refusal does not name the command and the cause: %r" % (out(r)[-240:],))
    # JD-03 / CR-01: the string form goes through the platform shell (cmd.exe on Windows exits 1 or 9009, sh exits 127 for a missing tool):
    # on every platform it is UNMEASURED, not a measured break. A tool that EXISTS and exits 1 stays BROKEN.
    d = arch_project(["uscha-no-such-arch-tool-xyz --go", " ".join([PY, script(), "fail", "REAL", log])])
    r = q(d, "arch-run", "--repo", "api")
    rec = (runs(d) or [{}])[-1]
    if r.returncode != 1 or rec.get("status") != "BROKEN":
        p.append("a string command that cannot start next to a real failure: rc=%s status=%r (the real exit 1 must stay a measured break) %r"
                 % (r.returncode, rec.get("status"), out(r)[-200:]))
    if [c.get("cause") for c in rec.get("commands") or []][:1] == [None]:
        p.append("a string command naming a missing tool carries no could-not-start cause: %r" % ((rec.get("commands") or [{}])[0],))
    d = arch_project(["uscha-no-such-arch-tool-xyz --go"])
    r = q(d, "arch-run", "--repo", "api")
    rec = (runs(d) or [{}])[-1]
    if r.returncode != 2 or rec.get("status") != "UNMEASURED":
        p.append("a string command naming a missing tool: rc=%s status=%r %r" % (r.returncode, rec.get("status"), out(r)[-200:]))
    if "could not start" not in out(r):
        p.append("the string-form refusal does not name the cause: %r" % (out(r)[-240:],))
    return not p, "; ".join(p) or "a 2 s timeout and a command that cannot start (argv or string form, whatever the shell) are each UNMEASURED, rc 2, named with their cause, killed in time, the rest still run and no gate record is written; a real exit 1 stays BROKEN"


def case04():
    """nothing declared: arch-run exits 2 and writes nothing, and readiness shows `architecture: not declared` without moving the score or an exit code"""
    p = []
    d = arch_project(None)
    before_json = rj(d)
    before_rc = q(d, "readiness").returncode
    before = raw(d)
    r = q(d, "arch-run", "--repo", "api")
    if r.returncode != 2:
        p.append("arch-run with nothing declared: rc=%s" % r.returncode)
    if raw(d) != before:
        p.append("arch-run with nothing declared wrote the ledger")
    if os.path.exists(os.path.join(d, ".uscha", "arch")):
        p.append("arch-run with nothing declared made .uscha/arch")
    t = q(d, "readiness")
    if "--- architecture: not declared" not in t.stdout:
        p.append("readiness does not say `architecture: not declared`: %r" % (t.stdout[-300:],))
    after_json = rj(d)
    for key in ("score", "raw", "status", "cap_reason"):
        if before_json.get(key) != after_json.get(key):
            p.append("%s moved: %r -> %r" % (key, before_json.get(key), after_json.get(key)))
    if t.returncode != before_rc:
        p.append("the readiness exit code moved: %s -> %s" % (before_rc, t.returncode))
    if "architecture" in after_json:
        p.append("readiness --json carries an `architecture` key for a project that declares nothing")
    ph = out(phase(d))
    if "architecture" in ph:
        p.append("pr-ready names architecture for a repo that declares nothing: %r" % (ph[-200:],))
    return not p, "; ".join(p) or "undeclared: rc 2, ledger and .uscha untouched, the readiness line says so, score / cap / exit code / JSON shape unchanged, pr-ready never names it"


def case05():
    """the output goes to .uscha/arch/AR-n.log; the ledger record holds its path and sha256 and none of the output text"""
    p = []
    log = os.path.join(fresh("log"), "o.log")
    d = arch_project([cmd("ok", "X", log)])
    q(d, "arch-run", "--repo", "api")
    q(d, "arch-run", "--repo", "api")
    f1, f2 = os.path.join(d, ".uscha", "arch", "AR-1.log"), os.path.join(d, ".uscha", "arch", "AR-2.log")
    if not (os.path.isfile(f1) and os.path.isfile(f2)):
        return False, "the logs .uscha/arch/AR-1.log and AR-2.log do not both exist"
    body = read(f1)
    if "SECRET-OUT-123" not in body:
        p.append("the log does not hold the command's output: %r" % (body[:160],))
    rec = runs(d)[0]
    lg = rec.get("log") or {}
    with io.open(f1, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    if lg.get("path") != ".uscha/arch/AR-1.log" or lg.get("sha256") != sha:
        p.append("the record's log is %r, expected path .uscha/arch/AR-1.log and sha256 %s" % (lg, sha))
    if "SECRET-OUT-123" in read(os.path.join(d, "QA-LEDGER.json")) or "RULE-LAYERS" in read(os.path.join(d, "QA-LEDGER.json")):
        p.append("the ledger holds text the command printed")
    # JD-05 / CR-06: a log that crosses the cap is cut WITH a marker, never silently
    d = arch_project([cmd("flood", "BIG", log)])
    q(d, "arch-run", "--repo", "api")
    big = os.path.join(d, ".uscha", "arch", "AR-1.log")
    if not os.path.isfile(big):
        p.append("the flooding command left no log")
    else:
        body = read(big)
        if "[the log is cut here" not in body:
            p.append("an over-cap log (%d bytes) carries no cut marker" % len(body))
        if len(body.encode("utf-8")) > 8 * 1024 * 1024 + 4096:
            p.append("an over-cap log kept %d bytes" % len(body.encode("utf-8")))
    return not p, "; ".join(p) or "the output is in .uscha/arch/AR-1.log (AR-2 for the second run); the record has its path and sha256 and the ledger holds none of the output; a log past the cap is cut with a marker"


def case06_to_09():
    """one complete project walked through every state: absent, UNMEASURED, HOLDS, BROKEN, HOLDS again, stale. Returns the verdict of
    AC-AF-06, 07, 08, 09 and the pieces of AC-AF-10 that need a pr-ready fixture"""
    v = {"06": [], "07": [], "08": [], "09": [], "10": []}
    log = os.path.join(fresh("log"), "o.log")
    flag = log + ".flag"
    write(flag, "ok")
    d = complete_project([cmd("flag", "F", log)], timeout=3)

    # AC-AF-07: declared and no run
    r = phase(d)
    if r.returncode == 0 or "arch-run" not in out(r):
        v["07"].append("declared with no run: pr-ready rc=%s %r" % (r.returncode, out(r)[-240:]))
    if arch_state(d).get("state") != "absent":
        v["10"].append("the JSON state of a declared repo with no run is %r, expected absent" % (arch_state(d).get("state"),))
    # AC-AF-07: an UNMEASURED latest run
    write(flag, "sleep")
    r = q(d, "arch-run", "--repo", "api")
    if r.returncode != 2:
        v["07"].append("fixture: the sleeping command was not UNMEASURED (rc=%s)" % r.returncode)
    r = phase(d)
    if r.returncode == 0 or "UNMEASURED" not in out(r):
        v["07"].append("an UNMEASURED latest run: pr-ready rc=%s %r" % (r.returncode, out(r)[-240:]))
    j = rj(d)
    if "architecture" in str(j.get("cap_reason")) or j.get("score") != 100.0:
        v["07"].append("an UNMEASURED run moved the score or the cap: %r %r" % (j.get("score"), j.get("cap_reason")))
    # control: with the command green, nothing else stands in the way of pr-ready
    write(flag, "ok")
    r = q(d, "arch-run", "--repo", "api")
    j = rj(d)
    if r.returncode != 0 or phase(d).returncode != 0 or j.get("score") != 100.0 or j.get("cap_reason"):
        v["09"].append("control: a HOLDS run did not leave pr-ready: arch-run rc=%s phase rc=%s score=%r cap=%r"
                       % (r.returncode, phase(d).returncode, j.get("score"), j.get("cap_reason")))
    # AC-AF-06: BROKEN
    write(flag, "fail")
    r = q(d, "arch-run", "--repo", "api")
    if r.returncode != 1:
        v["06"].append("fixture: the failing command was not BROKEN (rc=%s)" % r.returncode)
    j = rj(d)
    if j.get("score") != 65.0 or "BLOCKER" not in str(j.get("cap_reason")):
        v["06"].append("BROKEN did not cap readiness at 65: score %r cap %r" % (j.get("score"), j.get("cap_reason")))
    ph = phase(d)
    if ph.returncode == 0 or "arch-fit.py" not in out(ph):
        v["06"].append("BROKEN: pr-ready rc=%s and does not name the command: %r" % (ph.returncode, out(ph)[-300:]))
    cv = q(d, "converged", "--repo", "api")
    if cv.returncode == 0 or "arch-fit.py" not in out(cv):
        v["06"].append("BROKEN: converged rc=%s and does not name the command: %r" % (cv.returncode, out(cv)[-300:]))
    if not any(g.get("tool") == "gate:architecture" and g.get("blocking") for g in j.get("gates") or []):
        v["10"].append("the gates rollup does not count the broken run as a blocking fact gate: %r" % (j.get("gates"),))
    if arch_state(d).get("state") != "broken":
        v["10"].append("the JSON state after a BROKEN run is %r" % (arch_state(d).get("state"),))
    if "--- architecture: broken AR-3:" not in q(d, "readiness").stdout:
        v["10"].append("the readiness line does not read `broken AR-3: <command>`: %r" % ([x for x in q(d, "readiness").stdout.splitlines() if "architecture" in x],))
    if "architecture" in " ".join(((rj(d, "--verbose").get("completion") or {}).get("reasons")) or []):
        v["10"].append("the architecture state is part of the completion floor")
    # AC-AF-09: a later HOLDS clears it
    write(flag, "ok")
    r = q(d, "arch-run", "--repo", "api")
    j = rj(d)
    cv = q(d, "converged", "--repo", "api")
    if r.returncode != 0 or j.get("score") != 100.0 or j.get("cap_reason") or phase(d).returncode != 0 or cv.returncode != 0:
        v["09"].append("a later HOLDS did not clear BROKEN: rc=%s score=%r cap=%r phase=%s converged=%s"
                       % (r.returncode, j.get("score"), j.get("cap_reason"), phase(d).returncode, cv.returncode))
    if "--- architecture: holds AR-4" not in q(d, "readiness").stdout:
        v["10"].append("the readiness line does not read `holds AR-4`: %r" % ([x for x in q(d, "readiness").stdout.splitlines() if "architecture" in x],))
    # AC-AF-08: stale only by a code change
    ignore = os.path.join(d, ".uscha", ".gitignore")
    if os.path.isfile(ignore):
        os.remove(ignore)                 # the log must not read as code even where the directory does not ignore itself
    r = phase(d, env=dict(ENV, USCHA_PROFILE="0"))
    if r.returncode != 0:
        v["08"].append("writing the log made the run stale (the .uscha/arch log must be outside the code predicate): %r" % (out(r)[-300:],))
    q(d, "readiness")                     # a normal call: the profiler writes the directory's self-ignore again before anything is committed
    write(os.path.join(d, "README.md"), "# p, edited" + NL)
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", "docs")
    if phase(d).returncode != 0 or arch_state(d).get("state") != "holds":
        v["08"].append("a Markdown-only change made the run stale: phase rc=%s state=%r" % (phase(d).returncode, arch_state(d).get("state")))
    write(os.path.join(d, "a.py"), "v = 1" + NL)
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", "code")
    st_ = arch_state(d)
    ph = phase(d)
    if st_.get("state") != "stale" or ph.returncode == 0 or "stale" not in out(ph):
        v["08"].append("a code change after HOLDS: state=%r phase rc=%s %r" % (st_.get("state"), ph.returncode, out(ph)[-300:]))
    if "--- architecture: stale" not in q(d, "readiness").stdout:
        v["10"].append("the readiness line does not read `stale` after a code change")
    v["08"] += stale_extras()
    return v


def stale_extras():
    """AC-AF-08 extras: a HOLDS is stale when the commands declared now differ from the ones it ran (JD-02), when git can be stamped now
    and could not then (JD-04), and a file the commands themselves wrote is not a code change (CR-04)"""
    p = []
    log = os.path.join(fresh("log"), "o.log")
    a, b, c = cmd("ok", "A", log), cmd("ok", "B", log), cmd("ok", "C", log)
    for label, new in (("added", [a, b, c]), ("removed", [a]), ("changed", [a, cmd("ok", "B2", log)])):
        d = arch_project([a, b])
        q(d, "arch-run", "--repo", "api")
        if arch_state(d).get("state") != "holds":
            p.append("fixture: %s: the run is not holds (%r)" % (label, arch_state(d).get("state")))
            continue
        redeclare(d, new)
        got = arch_state(d)
        if got.get("state") != "stale" or "declared command" not in str(got.get("reason")):
            p.append("a command %s after a HOLDS: state %r reason %r (expected stale, naming the declared commands)"
                     % (label, got.get("state"), got.get("reason")))
    # JD-04: no git at run time -> a run with no stamp; git readable now -> it cannot be shown to describe the code
    d = arch_project([a], git=False)
    r = q(d, "arch-run", "--repo", "api")
    if r.returncode != 0 or arch_state(d).get("state") != "holds":
        p.append("fixture: no git: rc=%s state %r" % (r.returncode, arch_state(d).get("state")))
    else:
        git_init(d)
        if arch_state(d).get("state") != "stale":
            p.append("a HOLDS recorded with no stamp stayed %r after git became readable" % (arch_state(d).get("state"),))
    # CR-04: what the commands wrote is the run's own footprint
    d = arch_project([cmd("emit", "E", log)])
    r = q(d, "arch-run", "--repo", "api")
    if r.returncode != 0 or not os.path.isfile(os.path.join(d, "arch-report.json")):
        p.append("fixture: the emitting command: rc=%s" % r.returncode)
    elif arch_state(d).get("state") != "holds":
        p.append("a file the command wrote made its own run %r: %r" % (arch_state(d).get("state"), arch_state(d).get("reason")))
    else:
        write(os.path.join(d, "arch-report.json"), '{"edited": true}')
        if arch_state(d).get("state") != "stale":
            p.append("a later hand edit of the file the run wrote stayed %r (it is code again)" % (arch_state(d).get("state"),))
    return p


def case11():
    """REFERENCE.md documents the declaration, the verb, its exit codes and the three stack examples"""
    path = os.path.join(kit, "REFERENCE.md")
    if not os.path.isfile(path):
        return None, "REFERENCE.md is absent"
    t = read(path)
    p = []
    for needle in ("architecture_commands", "architecture.timeout_s", "arch-run", "HOLDS", "BROKEN", "UNMEASURED", ".uscha/arch/AR-",
                   "ArchUnit", "import-linter", "dependency-cruiser", "gate:architecture", "not declared", "completion floor"):
        if needle not in t:
            p.append("REFERENCE.md does not mention %r" % needle)
    return not p, "; ".join(p) or "REFERENCE.md documents the declaration, the verb, exit codes 0/1/2, the log, the gate and the Java / Python / JavaScript examples"


cases = [("AC-AF-01", case01), ("AC-AF-02", case02), ("AC-AF-03", case03), ("AC-AF-04", case04), ("AC-AF-05", case05)]
for ac, fn in cases:
    try:
        v, w = fn()
    except Exception as exc:                     # a broken case is RED, never a silent pass
        v, w = False, "case raised %s: %s" % (type(exc).__name__, exc)
    res[ac], why[ac] = v, w
try:
    walk = case06_to_09()
except Exception as exc:
    walk = None
    for k in ("06", "07", "08", "09", "10"):
        res["AC-AF-" + k], why["AC-AF-" + k] = False, "the walk raised %s: %s" % (type(exc).__name__, exc)
if walk is not None:
    ok = {"06": "BROKEN caps readiness at 65 (score 65), blocks converged and pr-ready, each naming the command",
          "07": "no run and an UNMEASURED run each refuse pr-ready naming why; neither moves the score",
          "08": "writing the log is not a code change, a Markdown commit keeps the run current, a code commit makes it stale and pr-ready refuses; so does a changed declaration or a git that became readable; a file the commands wrote is not code",
          "09": "a later HOLDS clears the cap, the refusal and the convergence block",
          "10": "one `--- architecture:` line per repo and the JSON field, broken / holds / stale, the gates rollup, not part of the floor"}
    for k, fine in ok.items():
        res["AC-AF-" + k] = not walk[k]
        why["AC-AF-" + k] = "; ".join(walk[k]) or fine
try:
    v, w = case11()
except Exception as exc:
    v, w = False, "case raised %s: %s" % (type(exc).__name__, exc)
res["AC-AF-11"], why["AC-AF-11"] = v, w
st.rmtree_robust(OWN)
sidecar(kit, ".arch-fitness-cases.json", dict((k, res[k]) for k in sorted(res)))
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T234_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
