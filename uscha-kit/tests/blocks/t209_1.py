import contextlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timedelta, timezone
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
from _witness import floor_complete
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
IMPL = os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py")
STOP = os.path.join(kit, "hooks", "stop-method-guard.py")
PRE = os.path.join(kit, "hooks", "guard-pr-gate.py")
INSTALL = os.path.join(kit, "install-uscha.py")
NL, DQ = chr(10), chr(34)
CR = "code-review"
TMPS, BAD = [], []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-mg-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER"):
    ENV.pop(_k, None)
AGENT = dict(ENV, CLAUDECODE="1")
XPY = sys.executable.replace(chr(92), "/")
EMIT = NL.join([
    "import os, time",
    "os.makedirs(" + DQ + "reports" + DQ + ", exist_ok=True)",
    "open(os.path.join(" + DQ + "reports" + DQ + ", " + DQ + "junit.xml" + DQ + "), " + DQ + "w"
    + DQ + ").write(" + DQ + "<testsuite tests=" + DQ + " + chr(34) + " + DQ + "1" + DQ
    + " + chr(34) + " + DQ + " timestamp=" + DQ + " + chr(34) + repr(time.time()) + chr(34) + "
    + DQ + "><testcase name=" + DQ + " + chr(34) + " + DQ + "t" + DQ + " + chr(34) + " + DQ
    + "/></testsuite>" + DQ + ")",
]) + NL


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-mg-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def sh(d, *argv, env=None):
    p = subprocess.run(list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace", env=env or ENV)
    if p.returncode != 0:
        BAD.append("%s rc=%s %s" % (" ".join(argv[:3]), p.returncode, p.stdout[-120:]))
    return p


def q(d, *argv, env=None, merge=True):
    return run_q(d, *argv, eng=ENG, env=env or ENV, merge=merge)


def must(p, what):
    if p.returncode != 0:
        BAD.append("%s rc=%s %s" % (what, p.returncode, (p.stdout or "")[-160:]))
    return p


def project(prefix, mg=None, run=True, review=False, accept=False):
    """A git repo at the project root (branch main with a base commit; the ledger and the config beside the code, as
    in this repo), a feature branch named feat, a ledger and -- unless run=False -- one witnessed test-run."""
    d = tmp(prefix)
    files = {"a.py": "v = 0", "b.py": "w = 0", "data.txt": "x", "run.py": EMIT, ".gitignore": "__pycache__/" + NL}
    if accept:
        files["ACCEPTANCE.md"] = "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL
    for name, body in files.items():
        write(os.path.join(d, name), body)
    conf = {"defaults": {"qa_tools_external": [CR], "qa_tools_order": [CR], "test_command_python": [XPY, "run.py"]},
            "repos": [{"name": "api", "path": ".", "type": "python"}], "integration": {"enabled": False}}
    if mg is not None:
        conf["method_guard"] = mg
    write(os.path.join(d, "uscha.config.json"), json.dumps(conf, indent=2) + NL)
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"],
                 ["git", "add", "-A"], ["git", "commit", "-qm", "base"], ["git", "branch", "-M", "main"],
                 ["git", "checkout", "-q", "-b", "feat"]):
        sh(d, *argv)
    must(q(d, "init", "--config", "uscha.config.json"), "init")
    if run:
        tests(d)
    if review:
        do_review(d)
    return d


def tests(d):
    return must(q(d, "test-run", "--repo", "api"), "test-run")


def do_review(d, it=1):
    r = q(d, "review-start", "--repo", "api", "--tool", CR, "--iteration", str(it), "--json", merge=False)
    try:
        rid = json.loads(r.stdout)["id"]
    except (ValueError, KeyError):
        BAD.append("review-start rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return None
    must(q(d, "log-step", "--repo", "api", "--tool", CR, "--iteration", str(it), "--reported", "0",
           "--gated-reported", "0", "--tests-passed", "true", "--review", rid), "log-step")
    return rid


def edit(d, name, body):
    write(os.path.join(d, name), body + NL)


def commit(d, msg="work"):
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", msg)


def drift(d, env=None):
    r = q(d, "drift", "--json", env=env, merge=False)
    try:
        return json.loads(r.stdout)
    except ValueError:
        BAD.append("drift rc=%s %s %s" % (r.returncode, r.stdout[-120:], r.stderr[-120:]))
        return {}


def ids(items):
    return sorted(i.get("id") for i in items or [])


def stop(d, active=False, env=None, cwd=None, payload=None):
    body = payload if payload is not None else {"hook_event_name": "Stop", "stop_hook_active": active,
                                                "cwd": cwd or d, "session_id": "mg"}
    return subprocess.run([sys.executable, STOP], input=body if isinstance(body, str) else json.dumps(body),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=d,
                          env=env or ENV)


def pre(command, cwd=None, env=None):
    payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
               "cwd": cwd or tempfile.gettempdir()}
    return subprocess.run([sys.executable, PRE], input=json.dumps(payload), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env or ENV).returncode


def events(d, kind=None):
    return [e for e in (read_ledger(d).get("events") or []) if isinstance(e, dict)
            and (kind is None or e.get("kind") == kind)]


def backdate(d, rid, hours):
    p = os.path.join(d, "QA-LEDGER.json")
    data = read_ledger(d)
    for r in data.get("method_exits") or []:
        if r.get("id") == rid:
            r["requested_at"] = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="seconds")
    data.pop("integrity", None)
    with io.open(p, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2))


def readiness(d, *flags):
    return q(d, "readiness", *flags, merge=False)


def case01():
    notes = []
    d = project("c01")
    clean = drift(d)
    ok = clean.get("blocking") == [] and clean.get("blocks_turn") is False
    notes.append("clean after a run: %r" % ids(clean.get("blocking")))
    edit(d, "a.py", "v = 1")
    b = drift(d)
    ok &= ids(b.get("blocking")) == ["code-after-test-run"] and b.get("blocks_turn") is True
    ok &= "a.py" in json.dumps(b.get("blocking"))
    notes.append("code edited: %r" % ids(b.get("blocking")))
    tests(d)
    ok &= drift(d).get("blocking") == []
    # committing exactly the tested tree is not a change
    commit(d)
    ok &= "code-after-test-run" not in ids(drift(d).get("blocking"))
    # Markdown, the method's artifacts and the ignore list are not code
    d2 = project("c01b", mg={"ignore": ["gen/**"]})
    edit(d2, "NOTES.md", "# notes")
    edit(d2, os.path.join("docs", "adr", "ADR-001-x.md"), "# adr")
    edit(d2, "ACCEPTANCE.md", "# acc")
    edit(d2, os.path.join("gen", "out.txt"), "g")
    ok &= drift(d2).get("blocking") == []
    notes.append("docs+ignore: %r" % ids(drift(d2).get("blocking")))
    # a non-source tracked file counts (ADR-069 decision 1: any tracked file, not only the stamp's set)
    edit(d2, "data.txt", "changed")
    ok &= ids(drift(d2).get("blocking")) == ["code-after-test-run"]
    # the same edit under gen/ with no ignore entry blocks
    d3 = project("c01c")
    edit(d3, os.path.join("gen", "out.txt"), "g")
    ok &= ids(drift(d3).get("blocking")) == ["code-after-test-run"]
    # no test-run was ever witnessed and the branch carries code: the field failure's first fact
    d4 = project("c01d", run=False)
    edit(d4, "a.py", "v = 9")
    commit(d4)
    ok &= "code-without-test-run" in ids(drift(d4).get("blocking"))
    notes.append("no run: %r" % ids(drift(d4).get("blocking")))
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case02():
    notes = []
    d = project("c02", review=True)
    ok = drift(d).get("blocking") == []
    edit(d, "a.py", "v = 2")
    tests(d)
    commit(d)
    b = drift(d)
    ok &= ids(b.get("blocking")) == ["commit-after-review"] and b.get("blocks_turn") is True
    notes.append("commit after review: %r" % ids(b.get("blocking")))
    do_review(d, 2)
    ok &= drift(d).get("blocking") == []
    # a docs-only commit after a review leaves it current
    edit(d, "README.md", "# docs")
    commit(d, "docs")
    ok &= drift(d).get("blocking") == []
    # commits on the branch and no review at all
    d2 = project("c02b")
    edit(d2, "a.py", "v = 3")
    tests(d2)
    commit(d2)
    b2 = drift(d2)
    ok &= ids(b2.get("blocking")) == ["commits-without-review"]
    notes.append("no review: %r" % ids(b2.get("blocking")))
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case03():
    notes = []
    d = project("c03", review=True, accept=True)
    edit(d, "a.py", "v = 4")
    edit(d, "test_x.py", "def test_x():" + NL + "    assert True")
    tests(d)
    commit(d)
    do_review(d, 2)
    dr = drift(d)
    adv = ids(dr.get("advisory"))
    ok = dr.get("blocking") == [] and "acceptance-unchanged" in adv and "untagged-tests" in adv
    ok &= all(i.get("blocking") is False for i in dr.get("advisory") or [])
    notes.append("advisory: %r" % adv)
    # signal 4: an agent decision no human confirmed
    edit(d, "ACCEPTANCE.md", "# Acceptance" + NL + "- [ ] AC-01 - it works (origin: agent)")
    commit(d, "acc")
    do_review(d, 3)
    tests(d)
    dr = drift(d)
    ok &= "agent-decisions-unconfirmed" in ids(dr.get("advisory")) and dr.get("blocking") == []
    notes.append("signal 4: %r" % ids(dr.get("advisory")))
    # signal 5: five commits and no seal (no test-run was ever recorded, so the repo is not sealed)
    d5 = project("c03e", run=False)
    for i in range(MG_FIVE):
        sh(d5, "git", "commit", "-q", "--allow-empty", "-m", "c%d" % i)
    dr5 = drift(d5)
    s5 = [i for i in dr5.get("advisory") or [] if i.get("signal") == 5]
    ok &= dr5.get("blocking") == [] and len(s5) == 1 and s5[0].get("blocking") is False
    # ... and none once the repo is sealed
    ok &= not [i for i in drift(d).get("advisory") or [] if i.get("signal") == 5]
    notes.append("signal 5: %d item(s) unsealed, check-terminado rc=%s" % (len(s5), q(d5, "check-terminado").returncode))
    h = stop(d5)
    ok &= h.returncode == 0
    notes.append("stop with advisory only: rc=%s" % h.returncode)
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


MG_FIVE = 5


def case04():
    notes = []
    # the field failure: code changed, no test-run, no review, the agent ends its turn
    d = project("c04", run=False)
    edit(d, "a.py", "v = 1")
    commit(d)
    edit(d, "b.py", "w = 1")
    first = stop(d)
    ok = first.returncode == 2 and "code-without-test-run" in first.stderr and "test-run" in first.stderr
    ok &= events(d, "drift_ignored") == []
    notes.append("first attempt rc=%s" % first.returncode)
    second = stop(d, active=True)
    ign = events(d, "drift_ignored")
    ok &= second.returncode == 0 and len(ign) == 1
    notes.append("second attempt rc=%s, drift_ignored=%d" % (second.returncode, len(ign)))
    rj = json.loads(readiness(d, "--json").stdout or "{}")
    mg = rj.get("method_guard") or {}
    ok &= any(e.get("kind") == "drift_ignored" for e in mg.get("events") or [])
    rt = readiness(d).stdout
    ok &= "drift_ignored" in rt
    notes.append("readiness shows it: %s" % ("drift_ignored" in rt))
    # the second attempt after the drift was fixed passes and records nothing
    d2 = project("c04b")
    edit(d2, "a.py", "v = 2")
    ok &= stop(d2).returncode == 2
    tests(d2)
    ok &= stop(d2, active=True).returncode == 0 and events(d2, "drift_ignored") == []
    # a turn that only touches documents, advisory and off modes are not blocked
    d3 = project("c04c")
    edit(d3, "NOTES.md", "# n")
    ok &= stop(d3).returncode == 0
    for mode in ("advisory", "off"):
        dm = project("c04" + mode, mg={"mode": mode})
        edit(dm, "a.py", "v = 7")
        ok &= stop(dm).returncode == 0
    # once the repo is sealed the event is no longer shown
    commit(d)
    tests(d)
    floor_complete(ENG, d, "QA-LEDGER.json", "api", ENV, include_order=True)    # 2.25.0 (ADR-070): SEALED also means the floor
    sealed = q(d, "check-terminado").returncode == 0
    shown = "drift_ignored" in readiness(d).stdout
    ok &= sealed and not shown
    notes.append("after the seal: sealed=%s shown=%s" % (sealed, shown))
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case05():
    notes = []
    d = project("c05")
    edit(d, "a.py", "v = 5")
    r = q(d, "method-exit", "--reason", "pilot", "--requested-by", "agent", env=AGENT)
    rec = (read_ledger(d).get("method_exits") or [{}])[-1]
    ok = r.returncode == 0 and rec.get("origin") == "agent" and not rec.get("confirmed_by")
    dr = drift(d)
    ok &= (dr.get("exit") or {}).get("state") == "pending" and dr.get("suspends") is False
    # P2 (SuspensionNeedsHuman): an unconfirmed agent request suspends nothing
    ok &= stop(d).returncode == 2
    notes.append("agent request alone: rc=%s" % stop(d).returncode)
    # a human confirms: now it suspends, and the pass records no drift_ignored
    c = q(d, "method-exit", "--confirm", rec.get("id", "ME-1"), "--by", "Ana")
    ok &= c.returncode == 0 and stop(d).returncode == 0 and events(d, "drift_ignored") == []
    notes.append("confirmed: rc=%s" % stop(d).returncode)
    # P3 (ExpiredSuspendsNothing): after exit_ttl_h (default 8) it suspends nothing
    backdate(d, rec.get("id"), 9)
    dr = drift(d)
    ok &= (dr.get("exit") is None) and dr.get("suspends") is False and stop(d).returncode == 2
    notes.append("expired: rc=%s" % stop(d).returncode)
    # a request that already expired cannot be confirmed
    d2 = project("c05b")
    q(d2, "method-exit", "--reason", "pilot", "--requested-by", "agent", env=AGENT)
    backdate(d2, "ME-1", 9)
    late = q(d2, "method-exit", "--confirm", "ME-1", "--by", "Ana")
    ok &= late.returncode == 2 and "expired" in late.stdout
    # the configured ttl is used, counted from the request
    d3 = project("c05c", mg={"exit_ttl_h": 2})
    q(d3, "method-exit", "--reason", "x", "--requested-by", "Ana")
    ok &= (drift(d3).get("exit") or {}).get("state") == "in-force"
    backdate(d3, "ME-1", 3)
    ok &= drift(d3).get("exit") is None
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case06():
    notes = []
    eng = ENG.replace(chr(92), "/")
    base = XPY + " " + eng + " method-exit "
    blocked = [
        base + "--confirm ME-1 --by Ana",
        base + "--reason x --requested-by Ana",
        base + "--reason x --requested-by=Ana",
        base + "--conf ME-1 --by Ana",
        base + "--reason x --req Ana",
        "cd /tmp && " + base + "--confirm ME-1 --by Ana",
        "bash -c " + chr(39) + base + "--confirm ME-1 --by Ana" + chr(39),
        "uscha method-exit --confirm ME-1 --by Ana",
        base + "--reason x --requested-by " + chr(34) + "$WHO" + chr(34),
        "QA_X=1 " + base + "--reason x --requested-by claude",
    ]
    allowed = [
        base + "--reason x --requested-by agent",
        base + "--reason x --requested-by=agent",
        base + "--reason x --requested-by Agent",
        XPY + " " + eng + " method-resume",
        XPY + " " + eng + " drift --json",
        "echo method-exit is mentioned here",
        "git commit -m " + chr(34) + "docs: explain method-exit --confirm" + chr(34),
    ]
    bad = [c for c in blocked if pre(c) != 2]
    nope = [c for c in allowed if pre(c) != 0]
    ok = not bad and not nope
    notes.append("blocked %d/%d, allowed %d/%d" % (len(blocked) - len(bad), len(blocked), len(allowed) - len(nope), len(allowed)))
    if bad or nope:
        notes.append("wrong: %r %r" % (bad[:2], nope[:2]))
    # the engine refuses the same acts in a known agent shell (a second layer, like confirm-deferral)
    d = project("c06")
    q(d, "method-exit", "--reason", "p", "--requested-by", "agent", env=AGENT)
    r1 = q(d, "method-exit", "--confirm", "ME-1", "--by", "Ana", env=AGENT)
    r2 = q(d, "method-exit", "--reason", "x", "--requested-by", "Ana", env=AGENT)
    ok &= r1.returncode == 2 and r2.returncode == 2 and "agent's shell" in r1.stdout + r2.stdout
    # a human's own exit is in force at once, with no separate confirm
    d2 = project("c06b")
    edit(d2, "a.py", "v = 6")
    r = q(d2, "method-exit", "--reason", "owner asked", "--requested-by", "Ana")
    ex = drift(d2).get("exit") or {}
    ok &= r.returncode == 0 and ex.get("state") == "in-force" and stop(d2).returncode == 0
    # the ttl counts from the request, not from the confirmation
    d3 = project("c06c")
    q(d3, "method-exit", "--reason", "p", "--requested-by", "agent", env=AGENT)
    backdate(d3, "ME-1", 7)
    q(d3, "method-exit", "--confirm", "ME-1", "--by", "Ana")
    e3 = drift(d3).get("exit") or {}
    want = datetime.fromisoformat(e3.get("since")) + timedelta(hours=8)
    got = datetime.fromisoformat(e3.get("expires_at"))
    ok &= e3.get("state") == "in-force" and want == got
    notes.append("ttl from request: %s" % (want == got))
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case07():
    notes = []
    d = project("c07", review=True)
    base_gate = q(d, "pr-gate", merge=False)
    base_ct = q(d, "check-terminado")
    q(d, "method-exit", "--reason", "pilot", "--requested-by", "Ana")
    gate = q(d, "pr-gate", merge=False)
    ct = q(d, "check-terminado")
    try:
        a, b = json.loads(base_gate.stdout), json.loads(gate.stdout)
    except ValueError:
        return False, "pr-gate output is not JSON"
    mg = b.pop("method_guard", None)
    ok = a == b and base_gate.returncode == gate.returncode and bool(mg and mg.get("off_method"))
    ok &= base_ct.stdout == ct.stdout and base_ct.returncode == ct.returncode
    notes.append("pr-gate rc %s/%s, check-terminado rc %s/%s" % (base_gate.returncode, gate.returncode,
                                                                 base_ct.returncode, ct.returncode))
    # resume lists the drift accumulated during the exit
    edit(d, "a.py", "v = 8")
    rs = q(d, "method-resume")
    ok &= rs.returncode == 0 and "code-after-test-run" in rs.stdout and "a.py" in rs.stdout
    ok &= drift(d).get("exit") is None and stop(d).returncode == 2
    again = q(d, "method-resume")
    ok &= again.returncode == 0 and "no exit is open" in again.stdout
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case08():
    notes = []
    d = project("c08")
    q(d, "method-exit", "--reason", "pilot-xyz", "--requested-by", "Ana")
    rt = readiness(d).stdout
    rj = (json.loads(readiness(d, "--json").stdout or "{}").get("method_guard") or {}).get("off_method") or {}
    ok = "OFF-METHOD" in rt and "pilot-xyz" in rt and "Ana" in rt
    ok &= rj.get("reason") == "pilot-xyz" and rj.get("requested_by") == "Ana" and bool(rj.get("since"))
    dr = drift(d).get("exit") or {}
    ok &= dr.get("reason") == "pilot-xyz" and dr.get("state") == "in-force"
    notes.append("readiness text/json/drift: %s" % ok)
    # the PR guard's message carries it, whether the call passes or blocks
    p = subprocess.run([sys.executable, PRE], input=json.dumps({
        "hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": d,
        "tool_input": {"command": "gh pr create --title t --body b"}}), capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=ENV)
    ok &= p.returncode == 2 and "OFF-METHOD" in p.stderr and "pilot-xyz" in p.stderr
    notes.append("pr guard rc=%s mentions=%s" % (p.returncode, "OFF-METHOD" in p.stderr))
    # a branch that lowered the mode (the base has no method_guard block: block) shows it everywhere
    d2 = project("c08b")
    conf = os.path.join(d2, "uscha.config.json")
    cfg = json.load(io.open(conf, encoding="utf-8"))
    cfg["method_guard"] = {"mode": "advisory"}
    write(conf, json.dumps(cfg, indent=2) + NL)
    rt2 = readiness(d2).stdout
    low = (drift(d2).get("mode_lowered") or {})
    gj = json.loads(q(d2, "pr-gate", merge=False).stdout or "{}")
    ok &= "lowered" in rt2 and low.get("to") == "advisory" and low.get("from") == "block"
    ok &= ((gj.get("method_guard") or {}).get("mode_lowered") or {}).get("to") == "advisory"
    p2 = subprocess.run([sys.executable, PRE], input=json.dumps({
        "hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": d2,
        "tool_input": {"command": "gh pr create --title t --body b"}}), capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=ENV)
    ok &= "lowered" in p2.stderr
    # a mode that the base branch already had is not a lowering
    sh(d2, "git", "add", "-A")
    sh(d2, "git", "commit", "-qm", "advisory")
    sh(d2, "git", "branch", "-f", "main", "HEAD")
    ok &= drift(d2).get("mode_lowered") is None
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case09():
    notes = []
    nolg = tmp("c09-empty")
    ok = stop(nolg, cwd=nolg).returncode == 0
    # the engine fails (a method_guard block that cannot be read): block once naming it, then pass with a record
    d = project("c09")
    conf = os.path.join(d, "uscha.config.json")
    cfg = json.load(io.open(conf, encoding="utf-8"))
    cfg["method_guard"] = {"mode": "sometimes"}
    write(conf, json.dumps(cfg, indent=2) + NL)
    f1 = stop(d)
    ok &= f1.returncode == 2 and "method_guard" in f1.stderr
    f2 = stop(d, active=True)
    ge = events(d, "guard_error")
    ok &= f2.returncode == 0 and len(ge) == 1
    notes.append("engine error: first rc=%s second rc=%s guard_error=%d" % (f1.returncode, f2.returncode, len(ge)))
    # the engine is not there at all
    d2 = project("c09b")
    env2 = dict(ENV, USCHA_QA_LEDGER=os.path.join(d2, "no-such-engine.py"))
    ok &= stop(d2, env=env2).returncode == 2 and stop(d2, active=True, env=env2).returncode == 0
    # an unreadable payload cannot be told from a second attempt: it must not trap the agent
    ok &= stop(d2, payload="{not json").returncode == 0
    # outside Claude Code there is no blocking hook: doctor says so
    home = tmp("c09-home")
    out = {}
    for tgt in ("codex", "cursor", "claude"):
        subprocess.run([sys.executable, INSTALL, "install", "--target", tgt, "--home", home], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
        r = subprocess.run([sys.executable, INSTALL, "doctor", "--target", tgt, "--home", home, "--json"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        try:
            out[tgt] = json.loads(r.stdout)["targets"][tgt]
        except (ValueError, KeyError):
            out[tgt] = {}
    ok &= out["codex"].get("method_guard") == "advisory" and out["cursor"].get("method_guard") == "advisory"
    ok &= "method_guard" not in out["claude"] and out["claude"].get("healthy") is True
    notes.append("doctor: codex=%s cursor=%s claude=%s" % (out["codex"].get("method_guard"),
                                                           out["cursor"].get("method_guard"),
                                                           out["claude"].get("method_guard", "absent")))
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case10():
    """The drift read is bounded by what it launches, not by a clock: git processes only, no test and no scanner."""
    d = project("c10", review=True)
    for i in range(150):
        write(os.path.join(d, "pkg%d" % (i % 10), "m%d.py" % i), "x = %d" % i + NL)
    commit(d)
    tests(d)
    do_review(d, 2)
    edit(d, "a.py", "v = 11")
    spec = importlib.util.spec_from_file_location("uscha_engine_mg", IMPL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    launches = {"git": 0, "other": 0}
    real_run = subprocess.run

    def counting(argv, *a, **kw):
        first = os.path.basename(str(argv[0] if isinstance(argv, (list, tuple)) else argv)).lower()
        launches["git" if first in ("git", "git.exe") else "other"] += 1
        return real_run(argv, *a, **kw)
    here = os.getcwd()
    buf = io.StringIO()
    t0 = time.perf_counter()
    try:
        os.chdir(d)
        subprocess.run = counting
        with contextlib.redirect_stdout(buf):
            try:
                mod._main_run(["drift", "--json"])
            except SystemExit:
                pass
    finally:
        subprocess.run = real_run
        os.chdir(here)
    ms = (time.perf_counter() - t0) * 1000
    try:
        got = json.loads(buf.getvalue())
    except ValueError:
        return False, "drift printed no JSON in-process"
    ok = ids(got.get("blocking")) == ["code-after-test-run"] and launches["other"] == 0 and launches["git"] <= 16 and ms < 3000
    return bool(ok and not BAD), "git launches=%d (ceiling 16) non-git=%d (want 0) wall=%.0f ms (net 3000; the observed time is reported, not the gate)" % (
        launches["git"], launches["other"], ms)


def case11():
    mroot = os.path.join(root, "docs", "method-guard", "models")
    tool = os.path.join(root, "tools", "model-check.py")
    if not os.path.isfile(tool) or not os.path.isdir(mroot):
        return None, "repo root not available"
    r = subprocess.run([sys.executable, tool, "check", "--root", root], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    man = json.load(io.open(os.path.join(mroot, "models.json"), encoding="utf-8"))
    cfgs = dict((c["cfg"], c) for c in man["configs"])
    want = {"tooth-without-confirm-check.cfg": ["AC-MG-05"], "tooth-without-expiry.cfg": ["AC-MG-05"],
            "tooth-without-ignored-record.cfg": ["AC-MG-04"], "ci-vacuity-agent-confirms.cfg": ["AC-MG-06"]}
    miss = ["%s replays %r want %r" % (k, (cfgs.get(k) or {}).get("replays"), v) for k, v in want.items()
            if (cfgs.get(k) or {}).get("replays") != v]
    ok = r.returncode == 0 and "0 finding" in r.stdout and not miss
    ok &= not (cfgs.get("ci-vacuity-agent-confirms.cfg") or {}).get("vacuity")
    ok &= all((cfgs.get(k) or {}).get("vacuity") for k in ("ci-reachable-ignored.cfg", "ci-reachable-exit.cfg"))
    return bool(ok), "model-check rc=%s %s; manifest: %s" % (r.returncode, r.stdout.strip()[-80:], "; ".join(miss) or "teeth carry their replays")


def case12():
    def text(*parts):
        with io.open(os.path.join(root, *parts), encoding="utf-8") as fh:
            return fh.read()
    try:
        docs = dict(const=text("CONSTITUTION.md"), acc=text("ACCEPTANCE.md"), ref=text("uscha-kit", "REFERENCE.md"),
                    readme=text("uscha-kit", "README.md"), skill=text("uscha-kit", ".claude", "skills", "uscha-devloop", "SKILL.md"),
                    status=text("uscha-kit", ".claude", "skills", "uscha-status", "SKILL.md"),
                    change=text("uscha-kit", "CHANGELOG-2.23.0.md"), hooks=text("uscha-kit", "hooks", "hooks.json"))
    except OSError as exc:
        return None, "repo root not available (%s)" % exc
    miss = []
    if "INV-METHOD-01" not in docs["const"] or "enforced from 2.23.0" in docs["const"]:
        miss.append("CONSTITUTION INV-METHOD-01 is absent or still marked as future")
    for i in range(1, 13):
        if "AC-MG-%02d" % i not in docs["acc"]:
            miss.append("ACCEPTANCE lacks AC-MG-%02d" % i)
    for name in ("ref", "readme", "skill", "change"):
        for word in ("method-exit", "method_guard"):
            if word not in docs[name]:
                miss.append("%s does not mention %s" % (name, word))
    for word in ("drift", "OFF-METHOD"):
        if word not in docs["status"]:
            miss.append("uscha-status skill does not mention %s" % word)
    if "stop-method-guard" not in docs["hooks"]:
        miss.append("hooks.json does not register the Stop hook")
    # the ritual fills the placeholder in X+1 (the tagged commit): either form is the suite line
    if not re.search(r"^Suite: (__SUITE__|\d+) checks", docs["change"], re.M):
        miss.append("CHANGELOG-2.23.0 lost its suite line (placeholder or the counts the ritual wrote)")
    home = tmp("c12-home")
    subprocess.run([sys.executable, INSTALL, "install", "--target", "claude", "--home", home], capture_output=True,
                   text=True, encoding="utf-8", errors="replace")
    try:
        sj = json.load(io.open(os.path.join(home, ".claude", "settings.json"), encoding="utf-8"))
        stop_cmds = [h.get("command", "") for g in sj["hooks"].get("Stop", []) for h in g.get("hooks", [])]
        pre_cmds = [h.get("command", "") for g in sj["hooks"].get("PreToolUse", []) for h in g.get("hooks", [])]
    except (OSError, ValueError, KeyError):
        stop_cmds, pre_cmds = [], []
    if not any("stop-method-guard.py" in c for c in stop_cmds):
        miss.append("the installer does not register the Stop hook")
    if not any("guard-pr-gate.py" in c for c in pre_cmds):
        miss.append("the installer lost the PreToolUse guard")
    if not os.path.isfile(os.path.join(home, ".claude", "hooks", "stop-method-guard.py")):
        miss.append("the Stop hook is not copied to ~/.claude/hooks")
    return not miss, "; ".join(miss) or "constitution, acceptance, docs, hooks.json and the installer agree"


def measured(fn):
    del BAD[:]
    try:
        return fn()
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, exc)


try:
    # one literal res[...] assignment per criterion: the model manifest's replays name these ids (tools/model-check.py)
    res["AC-MG-01"], why["AC-MG-01"] = measured(case01)
    res["AC-MG-02"], why["AC-MG-02"] = measured(case02)
    res["AC-MG-03"], why["AC-MG-03"] = measured(case03)
    res["AC-MG-04"], why["AC-MG-04"] = measured(case04)
    res["AC-MG-05"], why["AC-MG-05"] = measured(case05)
    res["AC-MG-06"], why["AC-MG-06"] = measured(case06)
    res["AC-MG-07"], why["AC-MG-07"] = measured(case07)
    res["AC-MG-08"], why["AC-MG-08"] = measured(case08)
    res["AC-MG-09"], why["AC-MG-09"] = measured(case09)
    res["AC-MG-10"], why["AC-MG-10"] = measured(case10)
    res["AC-MG-11"], why["AC-MG-11"] = measured(case11)
    res["AC-MG-12"], why["AC-MG-12"] = measured(case12)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".method-guard-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T209_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
