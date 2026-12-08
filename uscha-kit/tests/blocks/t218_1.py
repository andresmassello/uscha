import contextlib, importlib.util, io, json, os, re, shutil, stat, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
IMPL = os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py")
NL = chr(10)
CR, JD, IM = "code-review", "judgment-day", "improve"
FLOOR = (CR, JD, IM)
PFX = {CR: "CR", JD: "JD", IM: "IM"}
TMPS, BAD = [], []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-qf3-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "GIT_DIR", "GIT_WORK_TREE"):
    ENV.pop(_k, None)
XPY = sys.executable.replace(chr(92), "/")
RUN = ("import os, sys, time" + NL
       + "os.makedirs('reports', exist_ok=True)" + NL
       + "open(os.path.join('reports', 'junit.xml'), 'w').write('<testsuite tests=\"1\" failures=\"0\" timestamp=\"%r\">"
       + "<testcase name=\"t\"/></testsuite>' % time.time())" + NL)
WEIGHTS = {"acceptance": 0, "adr": 0, "coverage": 0, "static_gate": 0, "convergence": 1, "integration": 0}
FACTS = {"_derivation": {"skills": "SKILL.md inventory"}, "skills": {"count": 9}, "version": "1.0.0"}
MARKET = {"name": "m", "plugins": [{"name": "p", "version": "1.0.0", "source": "./k"}]}
PKG = {"name": "pkg", "version": "1.0.0", "scripts": {"t": "x"}}
LOCK = {"name": "pkg", "version": "1.0.0", "packages": {"node_modules/lodash": {"version": "4.17.20"}}}
CLAIMS = "<p>The kit ships 9 skills.</p>" + NL + "<p>Plain prose.</p>" + NL
INSTALL = "curl -sL https://example.org/toolkit/v1.2.3/install | sh" + NL


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-qf3-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def js(o):
    return json.dumps(o, indent=2) + NL


def sh(d, *argv, env=None):
    p = subprocess.run(list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace", env=env or ENV)
    if p.returncode != 0:
        BAD.append("%s rc=%s %s" % (" ".join(argv[:3]), p.returncode, p.stdout[-120:]))
    return p


def q(d, *argv, env=None, merge=True):
    return run_q(d, *argv, eng=ENG, env=env or ENV, merge=merge)


def project(prefix, git=True):
    d = tmp(prefix)
    base = {"a.py": "v = 0" + NL, "run.py": RUN, ".gitignore": "__pycache__/" + NL, "README.md": "# p" + NL,
            "test_a.py": "def test_a():" + NL + "    assert True" + NL,
            "ACCEPTANCE.md": "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL,
            "VERSION": "1.0.0" + NL, "pkg.json": js(PKG), "package-lock.json": js(LOCK), "install.sh": INSTALL,
            "market/marketplace.json": js(MARKET), "SYSTEM-FACTS.json": js(FACTS), "sub/SYSTEM-FACTS.json": js(FACTS),
            "docs/claims.html": CLAIMS}
    for name, body in base.items():
        write(os.path.join(d, name), body)
    dflt = {"qa_tools_external": list(FLOOR), "qa_tools_order": [CR], "test_command_python": [XPY, "run.py"],
            "acceptance_file": "ACCEPTANCE.md", "readiness_weights": WEIGHTS}
    cfg = {"defaults": dflt, "repos": [{"name": "api", "path": ".", "type": "python"}], "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), js(cfg))
    if git:
        for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"],
                     ["git", "config", "core.autocrlf", "false"], ["git", "add", "-A"], ["git", "commit", "-qm", "base"],
                     ["git", "branch", "-M", "main"], ["git", "checkout", "-q", "-b", "feat"]):
            sh(d, *argv)
    if q(d, "init", "--config", "uscha.config.json").returncode != 0:
        BAD.append("init failed")
    q(d, "test-run", "--repo", "api")
    return d


def report(tool, rid, n=0, g=0, ids=True, counts=True, pad=True):
    """A findings report in the format the three real passes of 2.25.0 use: a header, a scope sentence, one heading per
    finding, and the counts line the log-step must agree with."""
    out = "# %s -- review %s%s%s" % (tool, rid, NL, NL)
    if pad:
        out += "Scope: the diff under review, read end to end, with the callers of every changed function and the tests that cover them. Every finding below names its file:line and a reproduction, and the counts line at the end agrees with what was logged." + NL + NL
    if ids:
        for i in range(n):
            out += "## %s-%02d -- MEDIUM -- finding number %d" % (PFX.get(tool, "XX"), i + 1, i + 1) + NL + "Evidence: file:line and the command that reproduces it." + NL + NL
    if counts:
        out += "reported: %d, gated (BLOCKER+CRITICAL+HIGH): %d" % (n, g) + NL
    return out


def n_steps(d, tool):
    its = read_ledger(d)["repos"]["api"]["iterations"]
    return sum(1 for s in its if s.get("tool") == tool and s.get("category", "agent") == "agent")


def rv_pass(d, tool, body=None, reported=0, gated=0, pre=None, rel=None, **kw):
    n = n_steps(d, tool) + 1
    full = os.path.join(d, rel or os.path.join(".uscha", "reviews", "%s-%d.md" % (tool, n)))
    if pre is not None:
        write(full, pre)
    r = q(d, "review-start", "--repo", "api", "--tool", tool, "--iteration", str(n), "--json", merge=False)
    try:
        rid = json.loads(r.stdout)["id"]
    except (ValueError, KeyError):
        BAD.append("review-start rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return None
    if pre is None:
        write(full, body if body is not None else report(tool, rid, reported, gated, **kw))
    return q(d, "log-step", "--repo", "api", "--tool", tool, "--iteration", str(n), "--reported", str(reported),
             "--gated-reported", str(gated), "--tests-passed", "true", "--review", rid, "--findings", full)


def passes(d):
    from _witness import static_complete
    for t in FLOOR:
        rv_pass(d, t)
    static_complete(ENG, d, "QA-LEDGER.json", "api")  # ADR-073 amendment D: a finished fixture has its witnessed static run (one shared helper)


def readiness(d, env=None, cwd=None, ledger=None):
    argv = ["readiness", "--json", "--verbose"] + (["--ledger", ledger] if ledger else [])
    r = run_q(cwd or d, *argv, eng=ENG, env=env or ENV, merge=False)
    try:
        return json.loads(r.stdout or "{}")
    except ValueError:
        BAD.append("readiness --json rc=%s %s" % (r.returncode, (r.stdout or "")[-100:]))
        return {}


def floor_of(j):
    return (((j.get("completion") or {}).get("repos") or {}).get("api") or {})


def states(d, **kw):
    f = floor_of(readiness(d, **kw)).get("floor") or {}
    return dict((t, (f.get(t) or {}).get("state")) for t in FLOOR)


def holds(d, **kw):
    return all(v == "pass" for v in states(d, **kw).values())


def tests_state(d, **kw):
    return (floor_of(readiness(d, **kw)).get("tests") or {}).get("state")


def commit(d, msg="X"):
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", msg)


# --- AC-QF-18: the floor and the green-tests rule fail CLOSED when git is unreachable but the ledger holds a stamp -------
def case18():
    p = []
    d = project("c18")
    passes(d)
    if not holds(d):
        p.append("three passes over a clean tree do not hold: %r" % states(d))
    # git unreachable NOW (a broken HEAD: git answers "not a git repository"; since round 4 the engine drops GIT_DIR from the
    # environment, so naming a bogus GIT_DIR no longer breaks it): the stamps carry a commit -> nothing may read pass / green
    write(os.path.join(d, ".git", "HEAD"), "garbage" + NL)
    st = states(d)
    if any(v == "pass" for v in st.values()):
        p.append("with git unreachable (a broken HEAD) a pass still reads pass: %r" % st)
    if tests_state(d) == "green":
        p.append("with git unreachable the tests still read green")
    if floor_of(readiness(d)).get("reasons") == [] :
        p.append("no reason names the unreadable git")
    # the .git directory moved away: the same
    e = project("c18m")
    passes(e)
    os.rename(os.path.join(e, ".git"), os.path.join(e, ".git-gone"))
    if any(v == "pass" for v in states(e).values()) or tests_state(e) == "green":
        p.append("with .git gone a stamped pass still reads pass / the tests green")
    # readiness --ledger <abs> from a directory that is not a git tree resolves the repo from the ledger directory
    f = project("c18l")
    passes(f)
    elsewhere = tmp("c18x")
    led = os.path.join(f, "QA-LEDGER.json")
    if not holds(f, cwd=elsewhere, ledger=led):
        p.append("readiness --ledger from a non-git cwd does not resolve the repo from the ledger directory: %r" % states(f, cwd=elsewhere, ledger=led))
    write(os.path.join(f, "a.py"), "v = 99" + NL)
    if any(v == "pass" for v in states(f, cwd=elsewhere, ledger=led).values()):
        p.append("from a non-git cwd a code edit after the passes is not seen (fail open)")
    # never had git: no stamp carries a commit -> today's behaviour (pass with a note)
    g = project("c18n", git=False)
    passes(g)
    if not holds(g) or tests_state(g) != "green":
        p.append("a project that never had git lost its note-only pass: %r %r" % (states(g), tests_state(g)))
    return not p, "; ".join(p) or "git unreachable now with a stamp fails closed; never-had-git keeps the note; paths resolve from the ledger directory"


# --- AC-QF-19: the release exemption covers exactly the paths the ritual recorded, and only version-shaped values ------
GOOD = {"VERSION": "1.0.1" + NL, "pkg.json": js(dict(PKG, version="1.0.1")), "market/marketplace.json": None,
        "SYSTEM-FACTS.json": js(dict(FACTS, version="1.0.1", skills={"count": 10})),
        "docs/claims.html": CLAIMS.replace("9 skills", "10 skills")}
REC = ["--version", "1.0.1", "--version-path", "VERSION", "--version-path", "pkg.json", "--version-path", "market/marketplace.json",
       "--facts-path", "SYSTEM-FACTS.json", "--claims-path", "docs/claims.html"]


def market(v):
    mk = json.loads(json.dumps(MARKET))
    mk["plugins"][0]["version"] = v
    return js(mk)


def ritual(d, edits, record=REC):
    for rel, body in edits.items():
        write(os.path.join(d, rel), body)
    if record:
        r = q(d, "release-bump", *record)
        if r.returncode != 0:
            BAD.append("release-bump rc=%s %s" % (r.returncode, r.stdout[-160:]))
    commit(d)


def case19():
    p = []
    d = project("c19")
    passes(d)
    ritual(d, dict(GOOD, **{"market/marketplace.json": market("1.0.1")}))
    if not holds(d):
        p.append("the recorded ritual (versions, facts, claims) invalidated the passes: %r" % states(d))
    bad = [
        ("a VERSION file holding a payload", {"VERSION": "import os; os.system(1)" + NL}, REC),
        ("a VERSION file that is not semver on the new side", {"VERSION": "1.0.1; rm" + NL}, REC),
        ("a lockfile dependency pin (even when the lockfile is listed)", {"package-lock.json": js(dict(LOCK, packages={"node_modules/lodash": {"version": "9.9.9"}}))},
         REC + ["--version-path", "package-lock.json"]),
        ("a lockfile dependency pin, unlisted", {"package-lock.json": js(dict(LOCK, packages={"node_modules/lodash": {"version": "9.9.9"}}))}, REC),
        ("a toolkit install URL", {"install.sh": INSTALL.replace("v1.2.3", "v9.9.9")}, REC),
        ("a nested-directory SYSTEM-FACTS.json", {"sub/SYSTEM-FACTS.json": js(dict(FACTS, version="9.9.9", skills={"count": 99}))}, REC),
        ("a plain version bump with no recorded release", {"VERSION": "1.0.1" + NL}, None),
        ("a recorded JSON whose version is not semver", {"pkg.json": js(dict(PKG, version="latest"))}, REC),
        ("a recorded JSON with another key changed beside the version", {"pkg.json": js(dict(PKG, version="1.0.1", name="other"))}, REC),
        ("code beside the bump", {"a.py": "v = 3" + NL, "VERSION": "1.0.1" + NL}, REC),
    ]
    for tag, edits, rec in bad:
        e = project("c19n")
        passes(e)
        ritual(e, edits, rec)
        if holds(e):
            p.append("%s kept the passes" % tag)
    # the kit's own VERSION file reads `uscha-kit X.Y.Z`: the word is part of what must stay equal
    for tag, new, want in (("a `<word> <semver>` VERSION", "uscha-kit 1.0.1" + NL, True),
                           ("a `<word> <semver>` VERSION whose word changed", "other-kit 1.0.1" + NL, False)):
        g = project("c19w")
        write(os.path.join(g, "VERSION"), "uscha-kit 1.0.0" + NL)
        commit(g, "prefixed VERSION")
        passes(g)
        ritual(g, {"VERSION": new}, ["--version", "1.0.1", "--version-path", "VERSION"])
        if holds(g) is not want:
            p.append("%s: passes %s" % (tag, "dropped" if want else "kept"))
    # the verb refuses a path that leaves the project
    f = project("c19v")
    r = q(f, "release-bump", "--version", "1.0.1", "--version-path", "../outside.json")
    if r.returncode == 0:
        p.append("release-bump accepted a path outside the project")
    return not p, "; ".join(p) or "the recorded ritual keeps the passes; payloads, lockfile pins, toolkit URLs and nested facts files drop them"


# --- AC-QF-20: CRLF working bytes against the LF stamp are not a change in what the ritual wrote ------------------------
def case20():
    p = []
    d = project("c20")
    passes(d)
    crlf = lambda s: s.replace(NL, chr(13) + NL)
    ritual(d, {"VERSION": "1.0.1" + chr(13) + NL, "pkg.json": crlf(js(dict(PKG, version="1.0.1"))),
               "market/marketplace.json": crlf(market("1.0.1")),
               "docs/claims.html": crlf(CLAIMS.replace("9 skills", "10 skills")),
               "SYSTEM-FACTS.json": crlf(js(dict(FACTS, version="1.0.1")))})
    if not holds(d):
        p.append("a ritual written with CRLF line endings invalidated the passes: %r" % states(d))
    e = project("c20n")
    passes(e)
    write(os.path.join(e, "a.py"), "v = 0" + chr(13) + NL)
    commit(e)
    if holds(e):
        p.append("a CRLF-only edit of ordinary code kept the passes")
    return not p, "; ".join(p) or "CRLF is normalised on both sides of a masked comparison and nowhere else"


# --- AC-QF-21: a real pass has a minimal structure ----------------------------------------------------------------------
def case21():
    p = []
    d = project("c21")
    short = "reported: 0, gated (BLOCKER+CRITICAL+HIGH): 0" + NL
    for tag, kw, want_fail in (
            ("a report with no counts line", dict(counts=False), True),
            ("a report below the minimum size", dict(body=short), True),
            ("a report with N>0 and no finding ids", dict(reported=2, ids=False), True),
            ("a well-formed report with two findings", dict(reported=2), False),
            ("a well-formed empty report", dict(), False)):
        e = project("c21a")
        r = rv_pass(e, CR, **kw)
        s = states(e)[CR]
        if want_fail and s == "pass":
            p.append("%s counted as a real pass (%s)" % (tag, (r.stdout or "")[-100:] if r else ""))
        if not want_fail and s != "pass":
            p.append("%s did not count: %s" % (tag, s))
    # the counts line must agree with the step's own --reported / --gated-reported
    e = project("c21m")
    rv_pass(e, CR, body=report(CR, "RV-x", 0, 0), reported=1, gated=0)
    if states(e)[CR] == "pass":
        p.append("a counts line that disagrees with --reported counted")
    # a report whose bytes were already in the before-inventory under another name is a copy
    e = project("c21c")
    old = report(IM, "RV-old", 0, 0)
    write(os.path.join(e, ".uscha", "reviews", "old-report.md"), old)
    rv_pass(e, JD, body=old)
    if states(e)[JD] == "pass":
        p.append("a copy of a report already present when the review began counted")
    return not p, "; ".join(p) or "a report needs a counts line that agrees with the step, ids when N>0, a minimum size, and bytes not seen before"


# --- AC-QF-22: the readiness cap of the seal is bounded and fails closed -------------------------------------------------
def load_impl():
    spec = importlib.util.spec_from_file_location("uscha_engine_qf3", IMPL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def case22():
    p = []
    d = project("c22")
    passes(d)
    led = os.path.join(d, "QA-LEDGER.json")
    mod = load_impl()
    real = subprocess.run
    seen = {}

    def fake(kind):
        def run(cmd, *a, **k):
            if isinstance(cmd, (list, tuple)) and "readiness" in cmd:
                seen["kw"] = dict(k)
                if kind == "timeout":
                    raise subprocess.TimeoutExpired(cmd, 1)
                if kind == "oserror":
                    raise OSError("boom")
                if kind == "garbage":
                    return subprocess.CompletedProcess(cmd, 0, stdout="not json", stderr="")
                if kind == "crash":
                    return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="Traceback")
            return real(cmd, *a, **k)
        return run
    here = os.getcwd()
    try:
        os.chdir(d)
        for kind in ("timeout", "oserror", "garbage", "crash"):
            subprocess.run = fake(kind)
            try:
                got = mod._readiness_cap(led)
            finally:
                subprocess.run = real
            if not (isinstance(got, tuple) and len(got) == 2 and got[1]):
                p.append("a %s of the cap child is not reported as a failure: %r" % (kind, got))
        subprocess.run = fake("ok")
        try:
            mod._readiness_cap(led)
        finally:
            subprocess.run = real
        if not (seen.get("kw") or {}).get("timeout"):
            p.append("the cap child is launched with no timeout")
        # a failure to read the cap is never a silent pass
        ledger = mod._load(led)
        mod._readiness_cap = lambda lp, timeout=None: (None, "readiness could not be read (test)")
        sealed = mod._qf_seal(ledger, led, {"ok": True, "reasons": [], "repo": "api", "commit": "x", "note": None})
        if sealed.get("ok") is True or not any("could not be read" in r for r in sealed.get("reasons") or []):
            p.append("a cap that could not be read left the seal SEALED: %r" % (sealed,))
    finally:
        os.chdir(here)
        subprocess.run = real
    # no child when the seal already fails; at most one when it does not
    kids = {"n": 0}

    def counting(cmd, *a, **k):
        if isinstance(cmd, (list, tuple)) and "readiness" in cmd and "--json" in cmd:
            kids["n"] += 1
        return real(cmd, *a, **k)
    e = project("c22n")                                 # no passes: the floor already fails
    mod2 = load_impl()
    subprocess.run = counting
    try:
        os.chdir(e)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:
                mod2.main(["check-terminado"])
            except SystemExit:
                pass
    finally:
        subprocess.run = real
        os.chdir(here)
    if kids["n"]:
        p.append("check-terminado spawned %d readiness child(ren) for a seal that already fails" % kids["n"])
    return not p, "; ".join(p) or "the cap child has a timeout, every failure is a named reason, and a failing seal spawns none"


# --- AC-QF-23: the floor's code definition has narrow carve-outs; signal 1 reads the same function ------------------------
def case23():
    p = []
    # round 4: `.uscha/reviews/notes.txt` was never listed (the directory's self-ignore hid it) and is code now that no untracked ignore file hides anything
    for rel in ("src/.uscha/x.py", "QA-LEDGER.json.py", "docs/adr/helper.py", ".uscha/reviews/notes.txt"):
        d = project("c23")
        passes(d)
        write(os.path.join(d, rel), "x = 1" + NL)
        if holds(d):
            p.append("%s was not code (an uncommitted edit kept the passes)" % rel)
    for rel in (".uscha/reviews/notes.md", "docs/adr/ADR-001.md"):
        d = project("c23k")
        passes(d)
        write(os.path.join(d, rel), "notes" + NL)
        if not holds(d):
            p.append("%s moved the passes (it is not code)" % rel)
    mod = load_impl()
    lp = os.path.join(tmp("c23l"), "QA-LEDGER.json")
    code = lambda path: mod._mg_is_code(path, lp, set(), [], set())
    for rel, want in (("src/.uscha/x.py", True), ("QA-LEDGER.json.py", True), ("docs/adr/helper.py", True),
                      (".uscha/profile.jsonl", False), ("QA-LEDGER.json", False), ("docs/adr/ADR-001.md", False),
                      ("QA-LEDGER.json.lock", False)):
        if code(rel) is not want:
            p.append("signal 1's definition: %s -> %s (want %s)" % (rel, code(rel), want))
    return not p, "; ".join(p) or "root .uscha, exact ledger names and docs/adr markdown only; signal 1 agrees"


# --- AC-QF-24: the default readiness --json says READY with its advisories -----------------------------------------------
def case24():
    p = []
    d = project("c24")
    passes(d)
    r = q(d, "readiness", "--json", merge=False)
    try:
        j = json.loads(r.stdout)
    except ValueError:
        return False, "readiness --json is not JSON: %s" % r.stdout[-80:]
    if j.get("status") == "READY" and j.get("verdict", "READY") != "READY":
        p.append("a clean READY carries verdict %r in the default JSON" % j.get("verdict"))
    if "verdict" in j and j["verdict"] == j.get("status"):
        p.append("the default JSON repeats the status as verdict (the entry golden pins that shape)")
    q(d, "operability", "--repo", "api", "--iteration", "1")
    j = json.loads(q(d, "readiness", "--json", merge=False).stdout)
    if not re.search(r"READY . \d+ advisor(y|ies) open", str(j.get("verdict"))):
        p.append("the default JSON says %r over an open advisory" % j.get("verdict"))
    return not p, "; ".join(p) or "verdict is in the default payload"


# --- AC-QF-25: removal robustness and the suite root ----------------------------------------------------------------------
def case25():
    p = []
    mod = load_impl()
    # JD-12: a secret-scan temp dir that cannot be removed is named on stderr
    base = tmp("c25s")
    mod._rmtree_robust = lambda path, attempts=4: False
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        mod._sec_run_one("probe", ["no-such-scanner-binary-xyz"], base, 5, {}, ("a",), os.path.join(base, ".uscha"))
    if "sec-tmp-" not in err.getvalue():
        p.append("a failed removal of the secret-scan temp dir is silent: %r" % err.getvalue()[:80])
    mod = load_impl()
    # JD-10: a read-only parent directory is made writable (the usual POSIX cause), a symlink is never chmod-ed through
    t = tmp("c25r")
    sub = os.path.join(t, "tree", "sub")
    write(os.path.join(sub, "f.txt"), "x")
    outside = os.path.join(t, "outside.txt")
    write(outside, "keep")
    linked = False
    try:
        os.symlink(outside, os.path.join(sub, "link"))
        linked = True
    except (OSError, NotImplementedError, AttributeError):
        pass
    before = os.stat(outside).st_mode
    os.chmod(sub, 0o500)
    try:
        gone = mod._rmtree_robust(os.path.join(t, "tree"))
    finally:
        try:
            os.chmod(sub, 0o700)
        except OSError:
            pass
    if not gone:
        p.append("a tree under a read-only directory was not removed")
    if linked and os.path.exists(outside) and os.stat(outside).st_mode != before:
        p.append("the engine chmod-ed through a symlink")
    # JD-11: the suite root is made by mkdtemp under an owner-checked base
    import _suite_tmp as st
    fake_tmp = tmp("c25t")
    real_gettemp, real_uid = tempfile.gettempdir, getattr(os, "getuid", None)
    tempfile.gettempdir = lambda: fake_tmp
    try:
        a, b = st.start(), st.start()
        if a == b or not st.RUN_ID.match(os.path.basename(a)):
            p.append("the suite root is predictable or not a run id: %s %s" % (a, b))
        if os.name != "nt" and (os.stat(a).st_mode & 0o077):
            p.append("the suite root is not private")
        os.getuid = lambda: os.stat(st.base_dir()).st_uid + 1
        try:
            st.start()
            p.append("a base directory owned by someone else was accepted")
        except (SystemExit, OSError):
            pass
    finally:
        tempfile.gettempdir = real_gettemp
        if real_uid is None:
            del os.getuid
        else:
            os.getuid = real_uid
    return not p, "; ".join(p) or "removal failures are named, parents are made writable, the suite root is private"


# --- AC-QF-26: git launches (the whole process tree) of the three gates --------------------------------------------------
def traced(d, *argv):
    log = os.path.join(tmp("trace"), "t2.json")
    env = dict(ENV, GIT_TRACE2_EVENT=log)
    run_q(d, *argv, eng=ENG, env=env, merge=False)
    try:
        with io.open(log, encoding="utf-8", errors="replace") as fh:
            return sum(1 for ln in fh if '"event":"version"' in ln)
    except OSError:
        return -1


def case26():
    p = []
    d = project("c26")
    passes(d)
    n = {"readiness": traced(d, "readiness", "--json"), "pr-gate": traced(d, "pr-gate", "--cwd", d),
         "check-terminado": traced(d, "check-terminado")}
    e = project("c26e")                                  # a failing seal: no cap child
    n["check-terminado (failing)"] = traced(e, "check-terminado")
    why["AC-QF-26-numbers"] = ", ".join("%s=%d" % kv for kv in sorted(n.items()))
    # measured before the review fixes: readiness 5, pr-gate 6, check-terminado 9 (9 when the seal already failed); after: 5, 6, 8, 4;
    # after round 3's one `git ls-files -v` (AC-QF-40): 6, 7, 9, 5 -- the ceilings did not move;
    # round 4 (AC-QF-56) adds the one `git cat-file --batch` of the committed .gitignore files: 7, 8, 10, 6 (the owner's budget: +1)
    for k, ceiling in (("readiness", 7), ("pr-gate", 8), ("check-terminado", 10), ("check-terminado (failing)", 6)):
        if n[k] < 0:
            p.append("%s: git trace unavailable" % k)
        elif n[k] > ceiling:
            p.append("%s launched %d git processes (ceiling %d)" % (k, n[k], ceiling))
    return not p, "; ".join(p) or "git launches: " + why["AC-QF-26-numbers"]


# --- AC-MG-24: the guard reads the verb position through a bare flag, and refuses a built verb ----------------------------
def case_mg():
    p = []
    spec = importlib.util.spec_from_file_location("uscha_guard_for_t218", os.path.join(kit, "hooks", "guard-pr-gate.py"))
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    D, E = chr(36), "python qa_ledger.py "
    must_pass = [E + "--json facts --check " + D + "(cat list)", E + "--json facts --check " + D + "A " + D + "B",
                 E + "--ledger L.json facts --check " + D + "(cat list)", E + "--cwd " + D + "PWD facts --check x",
                 E + "--check --json test-run --repo " + D + "R"]
    must_block = [E + D + "V", E + D + "V --reason x", E + "--json " + D + "V", E + "--ledger L.json " + D + "V",
                  E + D + "(echo method-exit)", E + "--json " + D + "V --check"]
    for c in must_pass:
        got = guard.method_exit_intent(c)
        if got is not None:
            p.append("false positive %r -> %s" % (c, got))
    for c in must_block:
        if guard.method_exit_intent(c) is None:
            p.append("a built verb passes: %r" % c)
    return not p, "; ".join(p) or "%d commands pass, %d built verbs refused" % (len(must_pass), len(must_block))


def measured(fn):
    del BAD[:]
    try:
        ok, msg = fn()
        return (ok and not BAD), msg + ("" if not BAD else " bad=%r" % BAD[:2])
    except Exception as exc:
        import traceback
        return False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-300:].replace(NL, " | "))


try:
    res["AC-QF-18"], why["AC-QF-18"] = measured(case18)
    res["AC-QF-19"], why["AC-QF-19"] = measured(case19)
    res["AC-QF-20"], why["AC-QF-20"] = measured(case20)
    res["AC-QF-21"], why["AC-QF-21"] = measured(case21)
    res["AC-QF-22"], why["AC-QF-22"] = measured(case22)
    res["AC-QF-23"], why["AC-QF-23"] = measured(case23)
    res["AC-QF-24"], why["AC-QF-24"] = measured(case24)
    res["AC-QF-25"], why["AC-QF-25"] = measured(case25)
    res["AC-QF-26"], why["AC-QF-26"] = measured(case26)
    res["AC-MG-24"], why["AC-MG-24"] = measured(case_mg)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".quality-floor3-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T218_VERBOSE"):
    for k in sorted(why):
        print(k, res.get(k), why[k])
