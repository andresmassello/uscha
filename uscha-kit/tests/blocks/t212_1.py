import io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
INSTALL = os.path.join(kit, "install-uscha.py")
NL = chr(10)
CR, JD, IM = "code-review", "judgment-day", "improve"
FLOOR = (CR, JD, IM)
TMPS, BAD = [], []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-qf-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "T212_FAIL"):
    ENV.pop(_k, None)
AGENT = dict(ENV, CLAUDECODE="1")
RED = dict(ENV, T212_FAIL="1")
XPY = sys.executable.replace(chr(92), "/")
# a test command whose verdict the environment decides: green by default, red under T212_FAIL
RUN = ("import os, sys, time" + NL
       + "os.makedirs('reports', exist_ok=True)" + NL
       + "bad = bool(os.environ.get('T212_FAIL'))" + NL
       + "open(os.path.join('reports', 'junit.xml'), 'w').write('<testsuite tests=\"1\" failures=\"%d\" timestamp=\"%r\">"
       + "<testcase name=\"t\">%s</testcase></testsuite>' % (1 if bad else 0, time.time(), '<failure message=\"x\"/>' if bad else ''))" + NL
       + "sys.exit(1 if bad else 0)" + NL)
WEIGHTS = {"acceptance": 0, "adr": 0, "coverage": 0, "static_gate": 0, "convergence": 1, "integration": 0}


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-qf-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def sh(d, *argv):
    p = subprocess.run(list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace", env=ENV)
    if p.returncode != 0:
        BAD.append("%s rc=%s %s" % (" ".join(argv[:3]), p.returncode, p.stdout[-120:]))
    return p


def q(d, *argv, env=None, merge=True):
    return run_q(d, *argv, eng=ENG, env=env or ENV, merge=merge)


def project(prefix, defaults=None, conf=None, tests=True, files=None, repo_extra=None):
    d = tmp(prefix)
    base = {"a.py": "v = 0" + NL, "b.py": "w = 0" + NL, "run.py": RUN, ".gitignore": "__pycache__/" + NL,
            "README.md": "# p" + NL, "test_a.py": "def test_a():" + NL + "    assert True" + NL, "ACCEPTANCE.md": "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL}
    base.update(files or {})
    for name, body in base.items():
        write(os.path.join(d, name), body)
    dflt = {"qa_tools_external": list(FLOOR), "qa_tools_order": [CR], "test_command_python": [XPY, "run.py"],
            "acceptance_file": "ACCEPTANCE.md", "readiness_weights": WEIGHTS}
    dflt.update(defaults or {})
    dflt = dict((k, v) for k, v in dflt.items() if v is not None)
    repo = {"name": "api", "path": ".", "type": "python"}
    repo.update(repo_extra or {})
    cfg = {"defaults": dflt, "repos": [repo], "integration": {"enabled": False}}
    cfg.update(conf or {})
    write(os.path.join(d, "uscha.config.json"), json.dumps(cfg, indent=2) + NL)
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"],
                 ["git", "add", "-A"], ["git", "commit", "-qm", "base"], ["git", "branch", "-M", "main"],
                 ["git", "checkout", "-q", "-b", "feat"]):
        sh(d, *argv)
    p = q(d, "init", "--config", "uscha.config.json")
    if p.returncode != 0:
        BAD.append("init rc=%s %s" % (p.returncode, p.stdout[-160:]))
    if tests:
        run_tests(d)
    return d


def run_tests(d, env=None):
    return q(d, "test-run", "--repo", "api", env=env)


def report(tool, rid, n=0, g=0):
    """The minimal real report: a header, a scope, one heading per finding and the counts line the step agrees with."""
    out = "# %s report %s%s%s" % (tool, rid, NL, NL)
    out += ("Scope: the diff under review, read end to end, with the callers of every changed function and the tests that "
            "cover them. Every finding below names its file:line and a reproduction." + NL + NL)
    for i in range(n):
        out += "## XX-%02d -- MEDIUM -- finding %d%sEvidence: file:line and a reproduction.%s%s" % (i + 1, i + 1, NL, NL, NL)
    return out + "reported: %d, gated (BLOCKER+CRITICAL+HIGH): %d%s" % (n, g, NL)


def n_steps(d, tool):
    its = read_ledger(d)["repos"]["api"]["iterations"]
    return sum(1 for s in its if s.get("tool") == tool and s.get("category", "agent") == "agent")


def rv_pass(d, tool, findings=True, body=None, pre=None, where=None, tests="true", extra=(), env=None):
    """One witnessed pass. `pre` is the content of a report written BEFORE review-start; `where` places the report
    elsewhere than .uscha/reviews. Returns the log-step process."""
    name = "%s-%d.md" % (tool, n_steps(d, tool) + 1)
    rel = where or os.path.join(".uscha", "reviews", name)
    full = os.path.join(d, rel)
    if pre is not None:
        write(full, pre)
    r = q(d, "review-start", "--repo", "api", "--tool", tool, "--iteration", str(n_steps(d, tool) + 1), "--json",
          env=env, merge=False)
    try:
        rid = json.loads(r.stdout)["id"]
    except (ValueError, KeyError):
        BAD.append("review-start rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return r
    argv = ["log-step", "--repo", "api", "--tool", tool, "--iteration", str(n_steps(d, tool) + 1), "--reported", "0",
            "--gated-reported", "0", "--tests-passed", tests, "--review", rid]
    if findings:
        if pre is None:
            write(full, body if body is not None else report(tool, rid))
        argv += ["--findings", full]
    return q(d, *argv, *extra, env=env)


def floor_passes(d, tools=FLOOR):
    from _witness import static_complete
    for t in tools:
        rv_pass(d, t)
    static_complete(ENG, d, "QA-LEDGER.json", "api")  # ADR-073 amendment D: a finished fixture has its witnessed static run (one shared helper)


def complete(prefix, **kw):
    d = project(prefix, **kw)
    floor_passes(d)
    return d


def rjson(d, *flags):
    r = q(d, "readiness", "--json", "--verbose", *flags, merge=False)
    try:
        return json.loads(r.stdout or "{}")
    except ValueError:
        BAD.append("readiness --json rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return {}


def floor(d, tool=None):
    f = ((((rjson(d).get("completion") or {}).get("repos") or {}).get("api") or {}).get("floor") or {})
    return f.get(tool) or {} if tool else f


def commit(d, name, body, msg="work"):
    write(os.path.join(d, name), body + NL)
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", msg)


def cfg_edit(d, fn):
    conf = os.path.join(d, "uscha.config.json")
    cfg = json.load(io.open(conf, encoding="utf-8"))
    fn(cfg)
    write(conf, json.dumps(cfg, indent=2) + NL)
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", "config")


def cap(j):
    return str(j.get("cap_reason") or "")


def why_(j):
    return " | ".join((j.get("completion") or {}).get("reasons") or [])


def phase_rc(d):
    return q(d, "phase", "--repo", "api", "--require", "pr-ready", "--json", merge=False).returncode


def seal(d):
    return q(d, "check-terminado", merge=True)


def text(*parts):
    with io.open(os.path.join(root, *parts), encoding="utf-8") as fh:
        return fh.read()


def case01():
    p = []
    d = project("c1")
    j = rjson(d)
    if "completion gate" not in why_(j) or (j.get("completion") or {}).get("ok") is not False:
        p.append("no pass at all is not blocked by the completion gate: %r" % why_(j))
    rv_pass(d, CR)
    j = rjson(d)
    if "completion gate: judgment-day never ran on the final tree" not in cap(j):
        p.append("the named reason is missing: %r" % cap(j))
    if phase_rc(d) == 0 or seal(d).returncode == 0:
        p.append("pr-ready or the seal holds with two of the three tools never run")
    floor_passes(d, (JD, IM))
    j = rjson(d)
    if j.get("verdict") != "READY" or cap(j) or not (j.get("completion") or {}).get("ok"):
        p.append("three real passes over the final code do not read READY: %s %r" % (j.get("status"), cap(j)))
    if phase_rc(d) != 0 or seal(d).returncode != 0:
        p.append("pr-ready or the seal refuses a complete floor")
    commit(d, "README.md", "# p again")
    commit(d, os.path.join("docs", "adr", "ADR-001.md"), "# adr")
    if floor(d, CR).get("state") != "pass":
        p.append("a Markdown / docs/adr commit invalidated a pass")
    cfg_edit(d, lambda c: c.__setitem__("method_guard", {"ignore": ["**"]}))
    if floor(d, CR).get("state") == "pass":
        p.append("committing the config kept a pass (uscha.config.json is code since round 2: it carries the test command)")
    floor_passes(d, (CR,))                  # a fresh pass over the tree that has the ignore in place
    if floor(d, CR).get("state") != "pass":
        p.append("a fresh pass after the config commit did not count: %r" % floor(d, CR))
    commit(d, os.path.join("docs", "page.html"), "<p>x</p>")
    j = rjson(d)
    if floor(d, CR).get("state") == "pass" or "completion gate" not in why_(j):
        p.append("a code commit under a method_guard.ignore of ** did not invalidate the pass (the floor's own definition)")
    # the ritual's own commit: the ledger and the reports the snapshot names are not code
    run_tests(d)
    floor_passes(d)
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", "evidence")
    if floor(d, CR).get("state") != "pass":
        p.append("committing the ledger and the test reports invalidated a pass")
    commit(d, "b.py", "w = 1")
    if floor(d, JD).get("state") == "pass":
        p.append("a source commit did not invalidate the pass")
    # profile A: relieved per loop, held to the floor at completion
    a = project("c1a", defaults={"risk_profile": "A", "qa_tools_order": None})
    rv_pass(a, CR)
    j = rjson(a)
    if "judgment-day" not in cap(j) or phase_rc(a) == 0:
        p.append("a profile A project passed the floor with code-review alone: %r" % cap(j))
    # a tool the project adds joins the floor
    x = project("c1x", defaults={"qa_tools_order": [CR, "extra-review"],
                                 "qa_tools_external": list(FLOOR) + ["extra-review"]})
    floor_passes(x)
    j = rjson(x)
    if "extra-review" not in why_(j):
        p.append("a tool the project added did not join the floor: %r" % why_(j))
    rv_pass(x, "extra-review")
    if why_(rjson(x)):
        p.append("the added tool's pass did not satisfy the floor: %r" % why_(rjson(x)))
    return not p, "; ".join(p[:4]) or "the floor, its code-commit definition, profile A and an added tool hold"


def case02():
    p = []
    d = project("c2")
    floor_passes(d, (CR, JD))
    r = q(d, "floor-exception", "--repo", "api", "--tool", IM, "--reason", "no improve here", "--requested-by", "agent",
          env=AGENT)
    if r.returncode != 0:
        p.append("the agent's request was not recorded (rc=%s %s)" % (r.returncode, r.stdout[-100:]))
    j = rjson(d)
    if IM not in why_(j) or floor(d, IM).get("state") == "exception":
        p.append("an exception only the agent asked for counted: %r" % why_(j))
    for argv, env, what in (
            (["--confirm", "FE-1", "--by", "Ana"], AGENT, "the agent confirming in a human's name"),
            (["--confirm", "FE-1", "--by", "agent"], ENV, "a confirmation by `agent`"),
            (["--repo", "api", "--tool", IM, "--reason", "r", "--requested-by", "Ana"], AGENT,
             "the agent requesting in a human's name"),
            (["--repo", "api", "--tool", "nonsense", "--reason", "r", "--requested-by", "Ana"], ENV,
             "an exception for a tool that is not in the floor")):
        if q(d, "floor-exception", *argv, env=env).returncode == 0:
            p.append("accepted: " + what)
    if len(read_ledger(d).get("floor_exceptions") or []) != 1:
        p.append("a refused call wrote a record")
    if q(d, "floor-exception", "--confirm", "FE-1", "--by", "Ana", env=ENV).returncode != 0:
        p.append("the human's confirmation was refused")
    j = rjson(d)
    if why_(j) or floor(d, IM).get("state") != "exception":
        p.append("a human-confirmed exception does not read as one: %r %r" % (why_(j), floor(d, IM).get("state")))
    if "exception" not in q(d, "readiness", merge=True).stdout.lower():
        p.append("the exception is not visible in readiness")
    commit(d, "a.py", "v = 1")
    floor_passes(d, (CR, JD))
    if IM not in why_(rjson(d)) or floor(d, IM).get("state") == "exception":
        p.append("a code commit did not invalidate the exception")
    # per tool, and in force at once when a human asks
    e = project("c2b")
    rv_pass(e, CR)
    if q(e, "floor-exception", "--repo", "api", "--tool", IM, "--reason", "r", "--requested-by", "Ana").returncode != 0:
        p.append("a human's own request was refused")
    c = why_(rjson(e))
    if JD not in c or IM in c:
        p.append("one exception did not cover exactly one tool: %r" % c)
    # neither the config nor a flag lowers it
    f = project("c2c", defaults={"qa_tools_order": [CR]}, conf={"review_tiers": {"default": "quick"}})
    rv_pass(f, CR)
    c = why_(rjson(f, "--tools-per-cycle", "1"))
    if JD not in c:
        p.append("a config of one tool / quick tier / a flag lowered the floor: %r" % c)
    return not p, "; ".join(p[:4]) or "per tool, human-only, invalidated by a code commit, never lowered by config"


def case03():
    p = []
    d = project("c3")
    rv_pass(d, CR, findings=False)
    s = floor(d, CR)
    if s.get("state") == "pass" or "findings" not in str(s.get("reason")):
        p.append("a pass without --findings counted or did not say why: %r" % s)
    rv_pass(d, CR, pre="# written before the review began" + NL)
    if floor(d, CR).get("state") == "pass":
        p.append("a report that existed before review-start counted")
    rv_pass(d, CR, where=os.path.join("reports", "elsewhere.md"))
    if floor(d, CR).get("state") == "pass":
        p.append("a report outside .uscha/reviews counted")
    rv_pass(d, CR, body="   " + NL)
    if floor(d, CR).get("state") == "pass":
        p.append("an empty report counted")
    rv_pass(d, JD, body="# one report")
    rv_pass(d, CR, body="# one report")
    if floor(d, CR).get("state") == "pass":
        p.append("a report identical to another pass's counted")
    rv_pass(d, CR)
    s = floor(d, CR)
    if s.get("state") != "pass":
        p.append("a real pass did not count: %r" % s)
    st = [x for x in read_ledger(d)["repos"]["api"]["iterations"] if x.get("tool") == CR][-1]
    if not (st.get("findings") or {}).get("sha256"):
        p.append("the report's hash is not stored on the step")
    return not p, "; ".join(p[:4]) or "only a witnessed pass with a report born in its window counts"


def case04():
    p = []
    skill = {os.path.join(".claude", "skills", JD, "SKILL.md"): "# judgment-day" + NL}
    d = project("c4", files=skill)
    floor_passes(d)
    f = floor(d)
    if (f.get(JD) or {}).get("kind") != "MEASURED" or (f.get(CR) or {}).get("kind") != "ASSUMED":
        p.append("kinds are %r / %r (want MEASURED for an installed skill, ASSUMED for a harness command)"
                 % ((f.get(JD) or {}).get("kind"), (f.get(CR) or {}).get("kind")))
    out = q(d, "readiness", merge=False).stdout
    if not (re.search(r"judgment-day[^\n]*MEASURED", out) and re.search(r"code-review[^\n]*ASSUMED", out)):
        p.append("the readiness text does not show each tool measured or assumed")
    return not p, "; ".join(p[:3]) or "readiness says MEASURED or ASSUMED per tool"


def case05():
    p = []
    d = project("c5")
    before = n_steps(d, CR)
    r = rv_pass(d, CR, tests="485")
    if r.returncode == 0 or n_steps(d, CR) != before:
        p.append("--tests-passed 485 was accepted (rc=%s)" % r.returncode)
    e = project("c5b", tests=False)
    run_tests(e, env=RED)
    floor_passes(e)
    st = [x for x in read_ledger(e)["repos"]["api"]["iterations"] if x.get("tool") == CR][-1]
    if st.get("tests_passed") is not False:
        p.append("a claim of green over a red witnessed run was recorded as %r" % st.get("tests_passed"))
    j = rjson(e)
    if j.get("status") == "READY" or "test-run" not in " ".join((j.get("completion") or {}).get("reasons") or []):
        p.append("tests claimed green over a red run read complete: %s %r" % (j.get("status"), cap(j)))
    return not p, "; ".join(p[:3]) or "the tests verdict is the witnessed run's; other values are refused"


def case06():
    p = []
    d = project("c6", defaults={"qa_tools_order": None}, tests=True)
    rv_pass(d, CR)
    if q(d, "converged", "--repo", "api", "--tools-per-cycle", "1", merge=False).returncode == 0:
        p.append("--tools-per-cycle 1 narrowed the window")
    e = project("c6b", defaults={"qa_tools_order": None, "tools_per_cycle": 1})
    rv_pass(e, CR)
    if q(e, "converged", "--repo", "api", "--tools-per-cycle", "3", merge=False).returncode != 0:
        p.append("the frozen config's tools_per_cycle 1 did not decide")
    return not p, "; ".join(p[:3]) or "the cycle width is the frozen config's, not a flag"


def case07():
    p = []
    d = complete("c7")
    if seal(d).returncode != 0:
        p.append("a complete project does not seal (control)")
    e = project("c7b", tests=False)
    run_tests(e, env=RED)
    floor_passes(e)
    s = seal(e)
    if s.returncode == 0 or "test" not in s.stdout.lower():
        p.append("SEALED over a red last test-run (rc=%s)" % s.returncode)
    g = complete("c7c")
    q(g, "escalate", "--repo", "api", "--reason", "needs a human")
    s = seal(g)
    if s.returncode == 0 or "cap" not in s.stdout.lower():
        p.append("SEALED under an active readiness cap (rc=%s)" % s.returncode)
    h = project("c7d")
    s = seal(h)
    if s.returncode == 0 or "completion gate" not in s.stdout:
        p.append("SEALED without the floor (rc=%s)" % s.returncode)
    k = complete("c7e")
    commit(k, "a.py", "v = 7")
    floor_passes(k)
    j = rjson(k)
    if "test-run" not in " ".join((j.get("completion") or {}).get("reasons") or []) or phase_rc(k) == 0 \
            or seal(k).returncode == 0:
        p.append("READY / pr-ready / the seal hold with the last test-run on older code")
    return not p, "; ".join(p[:3]) or "SEALED means intact, fresh and green: tests, caps and the floor"


def case08():
    p = []
    d = complete("c8", repo_extra={"corpus": "real/corpus.jsonl"})
    j = rjson(d)
    if "corpus" not in cap(j) or phase_rc(d) == 0 or seal(d).returncode == 0:
        p.append("a declared corpus never run did not block completion: %r" % cap(j))
    e = complete("c8b")
    commit(e, "ACCEPTANCE.md", "# Acceptance" + NL + "- [ ] AC-01 - it works (origin: agent)")
    j = rjson(e)
    if "origin" not in cap(j) or phase_rc(e) == 0 or seal(e).returncode == 0:
        p.append("an unconfirmed origin: agent item did not block completion: %r" % cap(j))
    commit(e, "ACCEPTANCE.md", "# Acceptance" + NL + "- [ ] AC-01 - it works (origin: agent, confirmed: 2026-11-04)")
    if cap(rjson(e)):
        p.append("a confirmed item still blocks: %r" % cap(rjson(e)))
    return not p, "; ".join(p[:3]) or "a corpus never run and unconfirmed origin: agent items block completion"


def case09():
    p = []
    d = complete("c9")
    j = rjson(d)
    if j.get("verdict") != "READY":
        p.append("a clean READY does not read bare READY: %r" % j.get("verdict"))
    q(d, "operability", "--repo", "api", "--iteration", "1")
    out = q(d, "readiness", merge=False).stdout
    if not re.search(r"READY . \d+ advisor(y|ies) open", out):
        p.append("READY over an open advisory is a bare READY: %r" % out.splitlines()[:1])
    write(os.path.join(d, "RUNBOOK.md"), "# runbook" + NL + "## start" + NL + "## config" + NL + "## rollback" + NL + "## smoke" + NL)
    line = [x for x in q(d, "readiness", merge=False).stdout.splitlines() if x.startswith("--- operability")]
    if not line or "runbook ok" not in line[0]:
        p.append("the operability line is the stored note, not a recomputed one: %r" % line[:1])
    return not p, "; ".join(p[:3]) or "READY . N advisories open, and operability is recomputed"


def case10():
    p = []
    d = project("c10", tests=False)
    for it in (1, 2, 3):
        q(d, "log-step", "--repo", "api", "--tool", IM, "--iteration", str(it), "--reported", "2", "--deferred", "2",
          "--deferred-ids", "a.py:R1,b.py:R2")
    for it in (1, 2):
        q(d, "log-step", "--repo", "api", "--tool", JD, "--iteration", str(it), "--reported", "4", "--deferred", "4")
    s = json.loads(q(d, "summary", "--json", merge=False).stdout or "{}").get("by_tool") or {}
    if (s.get(IM) or {}).get("deferred") != 2:
        p.append("improve deferred %r (want 2 distinct, not 6)" % (s.get(IM) or {}).get("deferred"))
    if (s.get(JD) or {}).get("deferred") != 4:
        p.append("judgment-day deferred %r (a count with no ids is never summed: 4)" % (s.get(JD) or {}).get("deferred"))
    if q(d, "log-step", "--repo", "api", "--tool", IM, "--iteration", "4", "--deferred", "2", "--deferred-ids", "only-one",
         merge=False).returncode == 0:
        p.append("--deferred-ids that do not match --deferred were accepted")
    return not p, "; ".join(p[:3]) or "deferred findings are counted distinct"


def case11():
    p = []
    repo = os.path.join(tmp("c11"), "proj")
    os.makedirs(repo)
    write(os.path.join(repo, "pyproject.toml"), '[project]' + NL + 'name = "proj"' + NL)
    r = subprocess.run([sys.executable, INSTALL, "init", "--repo", repo, "--json"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=ENV)
    try:
        cfg = json.load(io.open(os.path.join(repo, "uscha.config.json"), encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    if r.returncode != 0:
        p.append("init rc=%s" % r.returncode)
    if (cfg.get("defaults") or {}).get("qa_tools_order") != list(FLOOR):
        p.append("init wrote qa_tools_order %r" % (cfg.get("defaults") or {}).get("qa_tools_order"))
    if cfg.get("method_guard") != {"ignore": ["docs/**"]}:
        p.append("init wrote method_guard %r" % cfg.get("method_guard"))
    again = subprocess.run([sys.executable, INSTALL, "init", "--repo", repo, "--json"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=ENV)
    ops = [o for o in (json.loads(again.stdout or "{}").get("operations") or []) if str(o.get("path", "")).endswith("uscha.config.json")]
    if again.returncode != 0 or not ops or ops[0].get("action") != "unchanged":
        p.append("a second init is not unchanged")
    sh(repo, "git", "init", "-q")
    pi = q(repo, "init", "--config", "uscha.config.json")
    dj = json.loads(q(repo, "drift", "--json", merge=False).stdout or "{}")
    if "docs/**" not in str(dj.get("config_notice")):
        p.append("the ignore is not visible through config_notice: %r (init rc=%s)" % (dj.get("config_notice"), pi.returncode))
    disc = text("uscha-kit", ".claude", "skills", "uscha-discovery", "SKILL.md")
    dev = text("uscha-kit", ".claude", "skills", "uscha-devloop", "SKILL.md")
    for name, body in (("discovery", disc), ("devloop", dev)):
        if "Model question (ADR-070)" not in body or "model_check.from_adr" not in body:
            p.append("the %s skill does not ask the model question" % name)
    return not p, "; ".join(p[:4]) or "init writes the order and the ignore; discovery and devloop ask the model question"


def case12():
    p = []
    tool = os.path.join(root, "tools", "model-check.py")
    mroot = os.path.join(root, "docs", "quality-floor", "models")
    try:
        const, acc = text("CONSTITUTION.md"), text("ACCEPTANCE.md")
        dev = text("uscha-kit", ".claude", "skills", "uscha-devloop", "SKILL.md")
        ref, readme = text("uscha-kit", "REFERENCE.md"), text("uscha-kit", "README.md")
        change = text("uscha-kit", "CHANGELOG-2.25.0.md")
        adr = text("docs", "adr", "ADR-070-quality-floor-at-completion.md")
        man = json.load(io.open(os.path.join(mroot, "models.json"), encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None if not os.path.isdir(mroot) else False, "repo root not available or incomplete (%s)" % exc
    r = subprocess.run([sys.executable, tool, "check", "--root", root], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0 or "0 finding" not in r.stdout:
        p.append("model-check rc=%s %s" % (r.returncode, r.stdout.strip()[-100:]))
    cfgs = dict((c["cfg"], c) for c in man["configs"])
    want = {"tooth-without-invalidation.cfg": ["AC-QF-01"], "tooth-exception-survives-commit.cfg": ["AC-QF-02"],
            "tooth-config-lowers-floor.cfg": ["AC-QF-02"], "tooth-without-confirm-check.cfg": ["AC-QF-02"],
            "tooth-without-findings-check.cfg": ["AC-QF-03"], "tooth-tests-from-agent.cfg": ["AC-QF-05"],
            "tooth-seal-ignores-tests.cfg": ["AC-QF-07"], "tooth-seal-ignores-caps.cfg": ["AC-QF-07", "AC-QF-08"],
            "ci-vacuity-agent-confirms.cfg": ["AC-QF-02"]}
    miss = ["%s replays %r want %r" % (k, (cfgs.get(k) or {}).get("replays"), v) for k, v in want.items()
            if (cfgs.get(k) or {}).get("replays") != v]
    p.extend(miss)
    if "(origin" in "".join(c.get("note", "") for c in man["configs"]) and False:
        p.append("unreachable")
    if "Not implemented yet" in adr or "enforced from the release that implements" in const:
        p.append("ADR-070 or INV-QUALITY-01 is still marked as future")
    for i in range(1, 13):
        if "AC-QF-%02d" % i not in acc:
            p.append("ACCEPTANCE lacks AC-QF-%02d" % i)
    for name, body in (("REFERENCE", ref), ("README", readme), ("SKILL", dev), ("CHANGELOG", change)):
        for word in ("floor-exception", "completion floor"):
            if word not in body and not (name == "README" and word == "floor-exception"):
                p.append("%s does not mention %s" % (name, word))
    if re.search(r"default:\s*code-review", dev) or "engine default" in dev.lower():
        p.append("the devloop SKILL still promises an engine default order")
    if "the order is the config's" not in dev.lower() or "never invoke judgment-day" in dev.lower():
        p.append("the devloop SKILL does not say what the engine does (config order; profile A passes the floor at completion)")
    if not re.search(r"^Suite: (__SUITE__|\d+) checks", change, re.M):
        p.append("CHANGELOG-2.25.0 lost its suite line (placeholder or the counts the ritual wrote)")
    return not p, "; ".join(p[:5]) or "model, teeth replays, constitution, acceptance, SKILL and changelog agree"


def measured(fn):
    del BAD[:]
    try:
        return fn()
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, exc)


try:
    # one literal res[...] assignment per criterion: the model manifest's replays name these ids (tools/model-check.py)
    res["AC-QF-01"], why["AC-QF-01"] = measured(case01)
    res["AC-QF-02"], why["AC-QF-02"] = measured(case02)
    res["AC-QF-03"], why["AC-QF-03"] = measured(case03)
    res["AC-QF-04"], why["AC-QF-04"] = measured(case04)
    res["AC-QF-05"], why["AC-QF-05"] = measured(case05)
    res["AC-QF-06"], why["AC-QF-06"] = measured(case06)
    res["AC-QF-07"], why["AC-QF-07"] = measured(case07)
    res["AC-QF-08"], why["AC-QF-08"] = measured(case08)
    res["AC-QF-09"], why["AC-QF-09"] = measured(case09)
    res["AC-QF-10"], why["AC-QF-10"] = measured(case10)
    res["AC-QF-11"], why["AC-QF-11"] = measured(case11)
    res["AC-QF-12"], why["AC-QF-12"] = measured(case12)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".quality-floor-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T212_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
