import contextlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile, time
from datetime import datetime, timedelta, timezone
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
IMPL = os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py")
STOP = os.path.join(kit, "hooks", "stop-method-guard.py")
PRE = os.path.join(kit, "hooks", "guard-pr-gate.py")
INSTALL = os.path.join(kit, "install-uscha.py")
NL, DQ = chr(10), chr(34)
CR = "code-review"
TMPS, BAD = [], []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-mg2-home-")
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
    d = tempfile.mkdtemp(prefix="uscha-mg2-" + prefix + "-")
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


DOL, BT = chr(36), chr(96)


def cfg_edit(d, mg):
    conf = os.path.join(d, "uscha.config.json")
    cfg = json.load(io.open(conf, encoding="utf-8"))
    cfg["method_guard"] = mg
    write(conf, json.dumps(cfg, indent=2) + NL)


def prgate(d):
    r = q(d, "pr-gate", merge=False)
    try:
        return json.loads(r.stdout or "{}")
    except ValueError:
        BAD.append("pr-gate rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return {}


def rjson(d):
    try:
        return json.loads(readiness(d, "--json").stdout or "{}")
    except ValueError:
        BAD.append("readiness --json is not JSON")
        return {}


def guard_stderr(d):
    p = subprocess.run([sys.executable, PRE], input=json.dumps({
        "hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": d,
        "tool_input": {"command": "gh pr create --title t --body b"}}), capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=ENV)
    return p.stderr


def text(*parts):
    with io.open(os.path.join(root, *parts), encoding="utf-8") as fh:
        return fh.read()


def strip_integrity(d):
    p = os.path.join(d, "QA-LEDGER.json")
    data = read_ledger(d)
    data.pop("integrity", None)
    with io.open(p, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2))
    return data


def git_launches(d):
    """(git launches, non-git launches) of one in-process drift --json in d."""
    spec = importlib.util.spec_from_file_location("uscha_engine_mg2", IMPL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    n = {"git": 0, "other": 0}
    real_run = subprocess.run

    def counting(argv, *a, **kw):
        first = os.path.basename(str(argv[0] if isinstance(argv, (list, tuple)) else argv)).lower()
        n["git" if first in ("git", "git.exe") else "other"] += 1
        return real_run(argv, *a, **kw)
    here = os.getcwd()
    try:
        os.chdir(d)
        subprocess.run = counting
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                mod._main_run(["drift", "--json"])
            except SystemExit:
                pass
    finally:
        subprocess.run = real_run
        os.chdir(here)
    return n["git"], n["other"]


def case13():
    """method_guard.ignore (and any other key of the block) is not an invisible kill switch: a change against the base
    branch is listed everywhere a lowered mode is."""
    notes = []
    d = project("c13")
    cfg_edit(d, {"ignore": ["**"]})
    edit(d, "a.py", "v = 1")
    dj = drift(d)
    cc = dj.get("config_changed") or {}
    ok = "ignore" in json.dumps(cc.get("changes")) and "method_guard.ignore" in json.dumps(cc)
    rt = readiness(d).stdout
    ok &= "method_guard.ignore" in rt
    ok &= "ignore" in json.dumps(((rjson(d).get("method_guard") or {}).get("config_changed") or {}).get("changes"))
    ok &= "ignore" in json.dumps(((prgate(d).get("method_guard") or {}).get("config_changed") or {}).get("changes"))
    ok &= "method_guard.ignore" in guard_stderr(d)
    notes.append("ignore list: drift=%s readiness=%s" % (bool(cc), "method_guard.ignore" in rt))
    # any key: the TTL of an exit is one too
    d2 = project("c13b")
    cfg_edit(d2, {"exit_ttl_h": 999})
    ok &= "exit_ttl_h" in json.dumps((drift(d2).get("config_changed") or {}).get("changes"))
    ok &= "method_guard.exit_ttl_h" in readiness(d2).stdout
    # a block the base branch already had is not a change; neither is an equal one
    d3 = project("c13c", mg={"ignore": ["gen/**"]})
    ok &= drift(d3).get("config_changed") is None
    cfg_edit(d3, {"ignore": ["gen/**"], "mode": "block"})
    ok &= drift(d3).get("config_changed") is None
    # no block anywhere: nothing to show, the payload keeps its shape
    d4 = project("c13d")
    ok &= drift(d4).get("config_changed") is None and "method_guard" not in rjson(d4)
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case19():
    """What the guard is not watching is always on screen: a non-empty ignore or a non-default exit_ttl_h is a
    base-independent notice, including one committed straight onto the base branch."""
    notes = []
    d = project("c19")
    cfg_edit(d, {"ignore": ["**"], "exit_ttl_h": 99})
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", "ignore everything")
    sh(d, "git", "branch", "-f", "main", "HEAD")
    dj = drift(d)
    note = str(dj.get("config_notice"))
    ok = dj.get("config_changed") is None and '"**"' in note and "99" in note and "method_guard.ignore" in note
    rt = readiness(d).stdout
    ok &= "method_guard.ignore" in rt and "99" in rt
    ok &= "**" in str((rjson(d).get("method_guard") or {}).get("config_notice"))
    ok &= "**" in str((prgate(d).get("method_guard") or {}).get("config_notice"))
    ok &= "method_guard.ignore" in guard_stderr(d)
    notes.append("notice: %s" % note[:90])
    # a TTL alone, and an ignore alone
    d2 = project("c19b", mg={"exit_ttl_h": 2})
    ok &= "2" in str(drift(d2).get("config_notice")) and "exit_ttl_h" in str(drift(d2).get("config_notice"))
    d3 = project("c19c", mg={"ignore": ["gen/**"]})
    ok &= "gen/**" in str(drift(d3).get("config_notice"))
    # the defaults say nothing, and the default TTL written out says nothing
    d4 = project("c19d", mg={"exit_ttl_h": 8, "mode": "block", "ignore": []})
    ok &= drift(d4).get("config_notice") is None and "method_guard" not in rjson(d4)
    ok &= drift(project("c19e")).get("config_notice") is None
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case20():
    """A verb the shell builds is still method-exit intent; marker removal is read past an option argument and in
    PowerShell; the signal-1 limits are named; config_changed.text is never empty."""
    eng = "python qa_ledger.py"
    blocked = [
        "M=method-exit; env -u CLAUDECODE " + eng + " " + DOL + "M --reason x --requested-by bob",
        eng + " " + DOL + "{M:-method}-exit --reason x --requested-by bob",
        eng + " " + DOL + "(echo method-exit) --requested-by bob",
        eng + " " + DOL + "M ME-1 " + DOL + "(echo --confirm) --by Ana",
        "env -C /tmp -u CLAUDECODE " + eng + " method-exit --reason x --requested-by agent",
        "env --chdir /tmp --unset=CLAUDECODE " + eng + " method-exit --reason x --requested-by agent",
        DOL + "env:CLAUDECODE=" + chr(39) + chr(39) + "; " + eng + " method-exit --reason x --requested-by agent",
        "Remove-Item Env:CLAUDECODE; " + eng + " method-exit --reason x --requested-by agent",
        "env -u CLAUDECODE " + eng + " " + DOL + "M --reason x --requested-by agent",
        eng + " " + DOL + "M --reason x --requested-by agent",       # a built verb is refused at the verb position (AC-MG-24)
    ]
    passes = [
        eng + " test-run --repo " + DOL + "REPO",
        "env -C /tmp ls",
        "Remove-Item Env:FOO; echo hi",
    ]
    miss = ["not blocked: " + c for c in blocked if pre(c) != 2] + ["blocked: " + c for c in passes if pre(c) != 0]
    d = project("c20")
    cfg_edit(d, {"mode": "advisory"})
    if not str((drift(d).get("config_changed") or {}).get("text")).strip().strip("None"):
        miss.append("config_changed.text is empty when only the mode changed")
    try:
        ref = text("uscha-kit", "REFERENCE.md")
    except OSError:
        return (None if not miss else False), "repo root not available"
    for word in ("skip-worktree", "info/exclude", "docs/adr/"):
        if word not in ref:
            miss.append("REFERENCE does not name the signal-1 limit %r" % word)
    return not miss, "; ".join(miss) or "built verbs, option arguments and PowerShell marker removal are read; limits named"


def case14():
    """drift --json always carries mode_lowered; a mode that is not block is a visible line wherever the base stands."""
    notes = []
    d = project("c14")
    cfg_edit(d, {"mode": "off"})
    dj = drift(d)
    ok = "mode_lowered" in dj and (dj.get("mode_lowered") or {}).get("to") == "off"
    notes.append("off: key present=%s" % ("mode_lowered" in dj))
    # a lowered mode committed straight onto the base branch: merge-base == HEAD, no comparison sees it
    d2 = project("c14b")
    cfg_edit(d2, {"mode": "advisory"})
    sh(d2, "git", "add", "-A")
    sh(d2, "git", "commit", "-qm", "advisory")
    sh(d2, "git", "branch", "-f", "main", "HEAD")
    dj2 = drift(d2)
    ok &= dj2.get("mode_lowered") is None and "advisory" in str(dj2.get("mode_notice"))
    ok &= "method_guard.mode is advisory" in readiness(d2).stdout
    ok &= "advisory" in str((rjson(d2).get("method_guard") or {}).get("mode_notice"))
    ok &= "advisory" in str((prgate(d2).get("method_guard") or {}).get("mode_notice"))
    ok &= "method_guard.mode is advisory" in guard_stderr(d2)
    notes.append("base == HEAD: notice=%s" % dj2.get("mode_notice"))
    # the default says nothing
    d3 = project("c14c")
    ok &= drift(d3).get("mode_notice") is None and "method_guard" not in rjson(d3)
    # a block that can loosen with no base to compare against says so; deleting a block lists nothing
    d5 = project("c14e", mg={"ignore": ["gen/**"]})
    sh(d5, "git", "branch", "-m", "main", "trunk")
    nb = drift(d5).get("config_changed") or {}
    ok &= nb.get("base_unknown") is True and "no base branch" in str(nb.get("text"))
    d6 = project("c14f", mg={"ignore": ["**"]})
    conf6 = os.path.join(d6, "uscha.config.json")
    cfg6 = json.load(io.open(conf6, encoding="utf-8"))
    cfg6.pop("method_guard", None)
    write(conf6, json.dumps(cfg6, indent=2) + NL)
    ok &= drift(d6).get("config_changed") is None
    # reading the block against the base costs git reads: the ceiling of AC-MG-10 still holds with a block present
    d4 = project("c14d", mg={"ignore": ["gen/**"]}, review=True)
    edit(d4, "a.py", "v = 11")
    g, other = git_launches(d4)
    ok &= other == 0 and g <= 16
    notes.append("git launches with a method_guard block=%d (ceiling 16) non-git=%d" % (g, other))
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case15():
    """A ledger carrying a method exit (or a drift event) and no integrity key is shown as unverifiable."""
    notes = []
    d = project("c15")
    must(q(d, "method-exit", "--reason", "pilot", "--requested-by", "Ana"), "method-exit")
    clean = rjson(d)
    ok = "integrity_missing" not in json.dumps(clean.get("method_guard")) and "integrity" in read_ledger(d)
    ok &= drift(d).get("integrity_missing") is not True
    data = read_ledger(d)
    data.pop("integrity", None)
    data["method_exits"][0]["confirmed_by"] = "Boss"
    with io.open(os.path.join(d, "QA-LEDGER.json"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2))
    rt = readiness(d)
    ok &= rt.returncode == 0 and "integrity" in rt.stdout and "method_exits" in rt.stdout
    ok &= (rjson(d).get("method_guard") or {}).get("integrity_missing") is True
    ok &= drift(d).get("integrity_missing") is True
    ok &= (prgate(d).get("method_guard") or {}).get("integrity_missing") is True
    ok &= "integrity" in guard_stderr(d)
    notes.append("forged: readiness mentions integrity=%s" % ("integrity" in rt.stdout))
    # an older ledger with no exit and no event stays as quiet as before
    d2 = project("c15b")
    strip_integrity(d2)
    ok &= drift(d2).get("integrity_missing") is not True and "method_guard" not in rjson(d2)
    # drift events count the same
    d3 = project("c15c")
    must(q(d3, "drift-record", "--kind", "guard_error", "--note", "x"), "drift-record")
    strip_integrity(d3)
    ok &= drift(d3).get("integrity_missing") is True
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case16():
    """The PreToolUse guard also blocks an engine method-exit run with the agent marker removed or a flag assembled by
    the shell; the limits that remain are written down."""
    eng = "python qa_ledger.py method-exit"
    blocked = [
        "env -u CLAUDECODE " + eng + " --reason x --requested-by agent",
        "env -i " + eng + " --reason x --requested-by agent",
        "env --unset=CLAUDE_CODE_ENTRYPOINT " + eng + " --reason x --requested-by agent",
        "unset CLAUDECODE; " + eng + " --reason x --requested-by agent",
        "unset CLAUDE_CODE_ENTRYPOINT && " + eng + " --reason x --requested-by agent",
        "CLAUDECODE= " + eng + " --reason x --requested-by agent",
        eng + " --reason x --requested-by agent --" + DOL + "{X}confirm ME-1 --by Ana",
        eng + " ME-1 " + DOL + "(echo --confirm) --by Ana",
        eng + " ME-1 " + BT + "echo --confirm" + BT + " --by Ana",
        eng + " --reason x --" + DOL + "{X}irm agent",
        eng + " " + DOL + "{X}irm ME-1 --by Ana",
        eng + " --reason x --requested-by agent " + DOL + "ARGS",
        eng + " --reason " + chr(34) + "costs " + DOL + "5" + chr(34) + " --requested-by agent",
    ]
    passes = [
        eng + " --reason x --requested-by agent",
        eng + " --reason " + chr(34) + "needs five dollars" + chr(34) + " --requested-by agent",
        "env FOO=1 " + eng + " --reason x --requested-by agent",
        "unset FOO; echo hi",
        "env -u CLAUDECODE ls",
    ]
    miss = ["not blocked: " + c for c in blocked if pre(c) != 2] + ["blocked: " + c for c in passes if pre(c) != 0]
    try:
        doc = text("uscha-kit", "hooks", "guard-pr-gate.py") + text("uscha-kit", "REFERENCE.md")
    except OSError:
        return (None if not miss else False), "repo root not available"
    for word in ("xargs", "python -c", "copied engine"):
        if word not in doc:
            miss.append("the remaining limit %r is not documented" % word)
    return not miss, "; ".join(miss) or "env removal, unset, assembled flags blocked; the limits are written down"


def case17():
    """Signal 1 does not use the engine's shared skip list: code under bin, out, build, vendor, generated, coverage
    counts, tracked or untracked and not ignored; a git-ignored directory does not."""
    notes = []
    subs = ("bin", "build", "vendor", "generated", "coverage", "testdata", "out")
    d = project("c17")
    for sub in subs:
        write(os.path.join(d, sub, "m.py"), "x = 1" + NL)
    commit(d, "dirs")
    do_review(d)
    tests(d)
    ok = drift(d).get("blocking") == []
    for sub in subs:
        edit(d, os.path.join(sub, "m.py"), "x = 2")
    got = drift(d)
    paths = json.dumps(got.get("blocking"))
    miss = [s for s in subs if s + "/m.py" not in paths]
    ok &= ids(got.get("blocking")) == ["code-after-test-run"] and not miss
    notes.append("tracked edits missing from the item: %r" % miss)
    # untracked and not ignored counts; ignored does not
    d2 = project("c17b")
    write(os.path.join(d2, ".gitignore"), "__pycache__/" + NL + "ign/" + NL)
    commit(d2, "ignore")
    do_review(d2)
    tests(d2)
    write(os.path.join(d2, "ign", "m.py"), "x = 1" + NL)
    ok &= drift(d2).get("blocking") == []
    write(os.path.join(d2, "vendor", "n.py"), "x = 1" + NL)
    got2 = drift(d2)
    ok &= ids(got2.get("blocking")) == ["code-after-test-run"] and "vendor/n.py" in json.dumps(got2.get("blocking"))
    # Markdown, the method artifacts and method_guard.ignore are still not code
    d3 = project("c17c", mg={"ignore": ["vendor/**"]})
    edit(d3, os.path.join("vendor", "z.py"), "x")
    edit(d3, "NOTES.md", "n")
    ok &= drift(d3).get("blocking") == []
    return bool(ok and not BAD), "; ".join(notes) + (" bad=%r" % BAD[:2] if BAD else "")


def case18():
    """The performance claim says what is measured; ADR-069 carries the four dated amendments; the docs say it."""
    try:
        docs = dict(spec=text("docs", "method-guard", "SPEC.md"), acc=text("ACCEPTANCE.md"),
                    ref=text("uscha-kit", "REFERENCE.md"), change=text("uscha-kit", "CHANGELOG-2.23.0.md"),
                    adr=text("docs", "adr", "ADR-069-method-guard-leaving-the-method-needs-a-human.md"))
    except OSError as exc:
        return None, "repo root not available (%s)" % exc
    miss = []
    for name in ("spec", "acc", "ref", "change", "adr"):
        if re.search(r"about 300 ?ms", docs[name]):
            miss.append("%s still claims about 300 ms" % name)
    for name in ("acc", "ref", "change"):
        if "git-launch" not in docs[name]:
            miss.append("%s does not state the git-launch ceiling" % name)
    adr = docs["adr"].lower()
    if "amendment" not in adr or "2026-12-01" not in adr:
        miss.append("ADR-069 carries no dated amendment")
    for word in ("content-aware", "constant 5", "unreadable stop payload", "inherits claudecode"):
        if word not in adr:
            miss.append("ADR-069 amendment lacks %r" % word)
    if "integrity" not in docs["ref"] or "recompute" not in docs["ref"]:
        miss.append("REFERENCE does not say what the integrity checksum does not catch")
    for i in range(13, 21):
        if "AC-MG-%02d" % i not in docs["acc"]:
            miss.append("ACCEPTANCE lacks AC-MG-%02d" % i)
    for word in ("config_changed", "mode_notice", "integrity_missing", "config_notice"):
        if word not in docs["ref"]:
            miss.append("REFERENCE does not mention %s" % word)
    return not miss, "; ".join(miss) or "claims, amendments and criteria agree"


def measured(fn):
    del BAD[:]
    try:
        return fn()
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, exc)


try:
    res["AC-MG-13"], why["AC-MG-13"] = measured(case13)
    res["AC-MG-14"], why["AC-MG-14"] = measured(case14)
    res["AC-MG-15"], why["AC-MG-15"] = measured(case15)
    res["AC-MG-16"], why["AC-MG-16"] = measured(case16)
    res["AC-MG-17"], why["AC-MG-17"] = measured(case17)
    res["AC-MG-18"], why["AC-MG-18"] = measured(case18)
    res["AC-MG-19"], why["AC-MG-19"] = measured(case19)
    res["AC-MG-20"], why["AC-MG-20"] = measured(case20)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".method-guard2-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T211_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
