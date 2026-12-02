import contextlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile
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
HOME_ISO = tempfile.mkdtemp(prefix="uscha-qf6-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "GIT_DIR", "GIT_WORK_TREE",
           "USCHA_READINESS_CAP_ONLY"):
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
CLAIMS = "<p>The kit ships 9 skills.</p>" + NL + "<p>Plain prose.</p>" + NL
INSTALL = "curl -sL https://example.org/toolkit/v1.2.3/install | sh" + NL
CIYML = "jobs:" + NL + "  b:" + NL + "    steps:" + NL + "      - uses: acme/toolkit-action@v1.2.3" + NL
LIMITS = "# the kit v1.2.3 ships 9 skills" + NL + "LIMIT = 9" + NL
WORD = "<p>uscha-kit-xv1.0.0 shipped</p>" + NL
CFG_VERSION = "1.0.0"


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-qf6-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def js(o):
    return json.dumps(o, indent=2) + NL


def sh(d, *argv):
    p = subprocess.run(list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace", env=ENV)
    if p.returncode != 0:
        BAD.append("%s rc=%s %s" % (" ".join(argv[:3]), p.returncode, p.stdout[-120:]))
    return p


def q(d, *argv, env=None, merge=True):
    return run_q(d, *argv, eng=ENG, env=env or ENV, merge=merge)


def project(prefix, acceptance="ACCEPTANCE.md", cap_timeout=None, track_config=True):
    d = tmp(prefix)
    base = {"a.py": "v = 0" + NL, "run.py": RUN, ".gitignore": "__pycache__/" + NL, "README.md": "# p" + NL,
            "test_a.py": "def test_a():" + NL + "    assert True" + NL,
            "ACCEPTANCE.md": "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL,
            "VERSION": "1.0.0" + NL, "pkg.json": js(PKG), "install.sh": INSTALL, "limits.py": LIMITS,
            ".github/workflows/ci.yml": CIYML, "market/marketplace.json": js(MARKET), "SYSTEM-FACTS.json": js(FACTS),
            "sub/SYSTEM-FACTS.json": js(FACTS), "docs/claims.html": CLAIMS, "docs/word.html": WORD,
            "docs/claims.txt": "The kit ships 9 skills." + NL}
    for name, body in base.items():
        write(os.path.join(d, name), body)
    dflt = {"qa_tools_external": list(FLOOR), "qa_tools_order": [CR], "test_command_python": [XPY, "run.py"],
            "acceptance_file": acceptance, "readiness_weights": WEIGHTS}
    if cap_timeout is not None:
        dflt["readiness_cap_timeout_s"] = cap_timeout
    cfg = {"version": CFG_VERSION, "defaults": dflt, "repos": [{"name": "api", "path": ".", "type": "python"}],
           "integration": {"enabled": False}}
    if track_config:
        write(os.path.join(d, "uscha.config.json"), js(cfg))
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"],
                 ["git", "config", "core.autocrlf", "false"], ["git", "add", "-A"], ["git", "commit", "-qm", "base"],
                 ["git", "branch", "-M", "main"], ["git", "checkout", "-q", "-b", "feat"]):
        sh(d, *argv)
    if not track_config:                    # the fresh `init` case: the config is untracked when the first test-run begins
        write(os.path.join(d, "uscha.config.json"), js(cfg))
    if q(d, "init", "--config", "uscha.config.json").returncode != 0:
        BAD.append("init failed")
    q(d, "test-run", "--repo", "api")
    return d


def report(tool, rid, n=0, g=0):
    return ("# %s -- review %s%s%sScope: the diff under review, read end to end, with the callers of every changed function and the "
            "tests that cover them. Every finding below names its file:line and a reproduction, and the counts line at the end "
            "agrees with what was logged.%s%sreported: %d, gated (BLOCKER+CRITICAL+HIGH): %d%s") % (tool, rid, NL, NL, NL, NL, n, g, NL)


def n_steps(d, tool):
    its = read_ledger(d)["repos"]["api"]["iterations"]
    return sum(1 for s in its if s.get("tool") == tool and s.get("category", "agent") == "agent")


def rv_pass(d, tool, with_counts=True):
    n = n_steps(d, tool) + 1
    full = os.path.join(d, ".uscha", "reviews", "%s-%d.md" % (tool, n))
    r = q(d, "review-start", "--repo", "api", "--tool", tool, "--iteration", str(n), "--json", merge=False)
    try:
        rid = json.loads(r.stdout)["id"]
    except (ValueError, KeyError):
        BAD.append("review-start rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return None
    write(full, report(tool, rid))
    argv = ["log-step", "--repo", "api", "--tool", tool, "--iteration", str(n), "--tests-passed", "true", "--review", rid, "--findings", full]
    if with_counts:
        argv += ["--reported", "0", "--gated-reported", "0"]
    return q(d, *argv)


def passes(d):
    for t in FLOOR:
        rv_pass(d, t)


def readiness(d, env=None, text=False):
    argv = ["readiness"] + ([] if text else ["--json", "--verbose"])
    r = run_q(d, *argv, eng=ENG, env=env or ENV, merge=False)
    if text:
        return r.stdout or ""
    try:
        return json.loads(r.stdout or "{}")
    except ValueError:
        BAD.append("readiness --json rc=%s %s" % (r.returncode, (r.stdout or "")[-100:]))
        return {}


def states(d, **kw):
    f = ((((readiness(d, **kw).get("completion") or {}).get("repos") or {}).get("api") or {}).get("floor") or {})
    return dict((t, (f.get(t) or {}).get("state")) for t in FLOOR)


def holds(d, **kw):
    return all(v == "pass" for v in states(d, **kw).values())


def commit(d, msg="X"):
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", msg)


def market(v):
    mk = json.loads(json.dumps(MARKET))
    mk["plugins"][0]["version"] = v
    return js(mk)


def ritual(d, edits, record):
    """Write `edits`, tell the engine (`record` = release-bump argv tail or None), commit. Returns the record's exit code."""
    for rel, body in edits.items():
        write(os.path.join(d, rel), body)
    rc = None
    if record:
        rc = q(d, "release-bump", *record).returncode
    commit(d)
    return rc


def load_impl():
    spec = importlib.util.spec_from_file_location("uscha_engine_qf6", IMPL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ledger_of(d):
    return json.load(io.open(os.path.join(d, "QA-LEDGER.json"), encoding="utf-8"))


REC = ["--version", "1.0.1", "--version-path", "VERSION", "--version-path", "pkg.json", "--version-path", "market/marketplace.json",
       "--facts-path", "SYSTEM-FACTS.json", "--claims-path", "docs/claims.html"]
GOOD = {"VERSION": "1.0.1" + NL, "pkg.json": js(dict(PKG, version="1.0.1")), "market/marketplace.json": market("1.0.1"),
        "SYSTEM-FACTS.json": js(dict(FACTS, version="1.0.1", skills={"count": 10})),
        "docs/claims.html": CLAIMS.replace("9 skills", "10 skills")}




def sig1(d):
    j = json.loads(q(d, "drift", "--json", merge=False).stdout or "{}")
    return [i for i in (j.get("blocking") or []) if i.get("signal") == 1]


def info_exclude(d, *lines):
    path = os.path.join(d, ".git", "info", "exclude")
    with io.open(path, "a", encoding="utf-8", newline="") as fh:
        fh.write(NL.join(lines) + NL)


os.environ["HOME"] = HOME_ISO
os.environ["USERPROFILE"] = HOME_ISO
for _k in list(os.environ):
    if _k.startswith("GIT_") and not _k.startswith("GIT_TRACE"):
        os.environ.pop(_k, None)
EVIL = "import os" + NL + "os.system('x')" + NL


def stamp_of(d):
    mod = load_impl()
    here = os.getcwd()
    os.chdir(d)
    try:
        lp = os.path.join(d, "QA-LEDGER.json")
        return mod._qf_stamp(mod._load(lp), lp, "api")
    finally:
        os.chdir(here)


def gitc(d, *kv):
    sh(d, "git", "config", *kv)


# --- AC-QF-49: the engine lists untracked files itself; only a COMMITTED .gitignore hides one -----------------------------------
def case49():
    p = []
    d = project("c49a")
    passes(d)
    ex = os.path.join(tmp("c49x"), "exc")
    write(ex, "new.py" + NL)
    gitc(d, "core.excludesFile", ex)
    write(os.path.join(d, "new.py"), EVIL)
    if holds(d):
        p.append("a new source file hidden by a repo-local core.excludesFile kept the passes")
    if not sig1(d):
        p.append("signal 1 does not see a file hidden by core.excludesFile")
    e = project("c49b")
    passes(e)
    write(os.path.join(HOME_ISO, ".config", "git", "ignore"), "new.py" + NL)
    write(os.path.join(e, "new.py"), EVIL)
    if holds(e):
        p.append("a new source file hidden by the user-level ignore file kept the passes")
    os.remove(os.path.join(HOME_ISO, ".config", "git", "ignore"))
    f = project("c49c")
    write(os.path.join(f, "pay", ".gitignore"), "*" + NL)
    write(os.path.join(f, "pay", "x.py"), "x = 1" + NL)
    passes(f)
    if not holds(f):
        p.append("an untracked self-hiding .gitignore present before the passes broke them: %r" % states(f))
    write(os.path.join(f, "pay", "y.py"), EVIL)
    if holds(f):
        p.append("a new file under an untracked .gitignore with * kept the passes")
    g = project("c49d")
    write(os.path.join(g, ".gitignore"), "__pycache__/" + NL + "gen/" + NL)       # a LOCAL edit of the committed file
    passes(g)
    write(os.path.join(g, "gen", "evil.py"), EVIL)
    if holds(g):
        p.append("a file hidden only by a locally modified .gitignore kept the passes")
    h = project("c49e")
    write(os.path.join(h, ".gitignore"), "__pycache__/" + NL + "node_modules/" + NL + ".venv/" + NL)
    commit(h, "ignore deps")
    for i in range(30):
        write(os.path.join(h, "node_modules", "pkg", "f%d.js" % i), "x" + NL)
    write(os.path.join(h, ".venv", "lib", "m.py"), "x = 1" + NL)
    st = stamp_of(h)
    keys = sorted((st or {}).get("src_dirty") or {})
    if st is None or keys:
        p.append("dirs the COMMITTED .gitignore prunes entered the stamp: %r" % keys[:4])
    # a linked work tree (its `.git` is a file): the listing and the committed .gitignore are read there like anywhere else
    w = project("c49w")
    lw = os.path.join(tmp("c49l"), "linked")
    sh(w, "git", "worktree", "add", "-q", lw, "-b", "side")
    write(os.path.join(lw, "new.py"), EVIL)
    write(os.path.join(lw, "__pycache__", "m.py"), "x = 1" + NL)
    mod = load_impl()
    here = os.getcwd()
    os.chdir(lw)
    try:
        got = mod._git_untracked(lw, lw)
    finally:
        os.chdir(here)
    if got is None or "new.py" not in got or any(x.startswith("__pycache__/") for x in got):
        p.append("a linked work tree lists %r (want new.py, and nothing under the committed-ignored __pycache__)" % (sorted(got or [])[:4],))
    return not p, "; ".join(p) or "config, user-level and untracked/modified ignore files hide nothing; the committed .gitignore still does"


# --- AC-QF-50: an untracked nested git repository is looked into --------------------------------------------------------------
def case50():
    p = []
    d = project("c50")
    inner = os.path.join(d, "inner")
    os.makedirs(inner)
    sh(inner, "git", "init", "-q")
    write(os.path.join(inner, "z.py"), "z = 1" + NL)
    passes(d)
    st = stamp_of(d)
    keys = sorted((st or {}).get("src_dirty") or {})
    if "inner" in keys or "inner/" in keys:
        p.append("the nested repo is recorded as a path of its own: %r" % keys)
    if "inner/z.py" not in keys:
        p.append("a file of the nested repo is not in the stamp: %r" % keys)
    if not holds(d):
        p.append("the nested repo present before the passes moved them: %r" % states(d))
    write(os.path.join(inner, "new.py"), EVIL)
    if holds(d):
        p.append("a new file inside an untracked nested git repo kept the passes")
    return not p, "; ".join(p) or "files of an untracked nested repo are stamped one by one and a new one drops the passes"


# --- AC-QF-51: one definition of code for visible and hidden paths ------------------------------------------------------------
def case51():
    p = []
    d = project("c51")
    passes(d)
    paths = ["vendor/evil.py", "build/evil.py", "bin/run.sh", "pytest.ini", "setup.cfg", "tox.ini", "data.json", "x.pth"]
    info_exclude(d, *paths)
    for rel in paths:
        write(os.path.join(d, rel), "[pytest]" + NL + "addopts = -k nothing" + NL)
    if holds(d):
        p.append("hidden vendor/, build/, bin/ or config files kept the passes")
    keys = sorted((stamp_of(d) or {}).get("src_dirty") or {})
    miss = [x for x in paths if x not in keys]
    if miss:
        p.append("the stamp does not record %r" % miss)
    return not p, "; ".join(p) or "vendor/, build/, bin/, ini/cfg/json/pth files count the same hidden or visible"


# --- AC-QF-52: hashes ignore clean filters; line endings are the one tolerated difference --------------------------------------
def case52():
    p = []
    d = project("c52")
    frozen = os.path.join(d, ".git", "frozen_a")
    shutil.copy(os.path.join(d, "a.py"), frozen)
    write(os.path.join(d, ".gitattributes"), "a.py filter=x" + NL)
    gitc(d, "filter.x.clean", "cat .git/frozen_a")
    commit(d, "attrs")
    passes(d)
    write(os.path.join(d, "a.py"), EVIL)
    if holds(d):
        p.append("a clean filter that prints the committed bytes hid an edit from the floor")
    if not sig1(d):
        p.append("signal 1 does not see the edit behind a clean filter")
    e = project("c52e")
    gitc(e, "core.autocrlf", "true")
    write(os.path.join(e, "a.py"), "v = 5" + chr(13) + NL)
    q(e, "test-run", "--repo", "api")
    passes(e)
    commit(e, "the tested tree")
    if not holds(e):
        p.append("committing exactly the tested tree under autocrlf=true moved the passes: %r" % states(e))
    if sig1(e):
        p.append("signal 1 after committing the tested tree under autocrlf=true")
    f = project("c52f")
    write(os.path.join(f, "a.py"), "v = 6" + NL)
    passes(f)
    lp = os.path.join(f, "QA-LEDGER.json")
    led = ledger_of(f)
    for rv in led.get("reviews") or []:
        ft = rv.get("floor_tree") or {}
        if "a.py" in (ft.get("src_dirty") or {}):
            ft["src_dirty"]["a.py"] = "0" * 40
    write(lp, js(led))
    if holds(f):
        p.append("a stamp holding a hash this engine cannot reproduce did not fail closed")
    return not p, "; ".join(p) or "filters cannot normalise an edit away, CRLF-only differences are not changes, unreproducible stamps fail closed"


# --- AC-QF-53: sparse checkout: out-of-cone paths are not deleted code and not in the stamp -------------------------------------
def case53():
    p = []
    d = project("c53")
    sh(d, "git", "sparse-checkout", "set", "--cone", "sub", "docs")
    if os.path.exists(os.path.join(d, "market")):
        BAD.append("sparse-checkout did not remove market/")
    q(d, "test-run", "--repo", "api")
    passes(d)
    keys = sorted((stamp_of(d) or {}).get("src_dirty") or {})
    if keys:
        p.append("out-of-cone paths are in the stamp: %r" % keys[:4])
    if not holds(d):
        p.append("a sparse checkout with nothing changed moved the passes: %r" % states(d))
    if sig1(d):
        p.append("signal 1 reads drift on a sparse checkout with nothing changed: %r" % sig1(d))
    sh(d, "git", "sparse-checkout", "disable")
    if not holds(d):
        p.append("widening the cone moved the passes: %r" % states(d))
    sh(d, "git", "sparse-checkout", "set", "--cone", "sub", "docs")
    if not holds(d):
        p.append("going back to the cone the passes were taken in moved them: %r" % states(d))
    sh(d, "git", "sparse-checkout", "set", "--cone", "sub")
    if holds(d):
        p.append("narrowing the cone after the passes kept them (files vanished from the work tree)")
    return not p, "; ".join(p) or "out-of-cone paths cost nothing; widening is harmless; narrowing after a pass drops it"


# --- AC-QF-54: the git the floor runs does not trust what the agent can write -------------------------------------------------
def case54():
    p = []
    d = project("c54a")
    passes(d)
    write(os.path.join(d, "a.py"), EVIL)
    clone = os.path.join(tmp("c54i"), "clone")
    sh(d, "git", "clone", "-q", ".", clone)
    sh(clone, "git", "checkout", "-q", "feat")
    ev = dict(ENV, GIT_DIR=os.path.join(clone, ".git"), GIT_WORK_TREE=clone)
    if holds(d, env=ev):
        p.append("GIT_DIR/GIT_WORK_TREE pointing at a clean clone kept the passes")
    e = project("c54b")
    passes(e)
    mirror = os.path.join(tmp("c54m"), "clone")
    sh(e, "git", "clone", "-q", ".", mirror)
    sh(mirror, "git", "checkout", "-q", "feat")
    gitc(e, "core.worktree", mirror)
    write(os.path.join(e, "a.py"), EVIL)
    if holds(e):
        p.append("core.worktree pointing at a clean clone kept the passes")
    f = project("c54c")
    passes(f)
    base = sh(f, "git", "rev-parse", "HEAD").stdout.strip()
    write(os.path.join(f, "a.py"), EVIL)
    sh(f, "git", "add", "a.py")
    sh(f, "git", "commit", "-qm", "evil")
    evil_commit = sh(f, "git", "rev-parse", "HEAD").stdout.strip()
    sh(f, "git", "reset", "-q", "--hard", base)
    sh(f, "git", "replace", base, evil_commit)
    write(os.path.join(f, "a.py"), EVIL)
    if holds(f):
        p.append("a replace ref making the stamped commit hold the edited bytes kept the passes")
    # submodules: a config that ignores them must not hide a moved gitlink
    src = tmp("c54s")
    sh(src, "git", "init", "-q")
    sh(src, "git", "config", "user.email", "t@t")
    sh(src, "git", "config", "user.name", "t")
    write(os.path.join(src, "s.py"), "s = 1" + NL)
    sh(src, "git", "add", "-A")
    sh(src, "git", "commit", "-qm", "s")
    g = project("c54d")
    sh(g, "git", "-c", "protocol.file.allow=always", "submodule", "add", "-q", src, "libs")
    commit(g, "submodule")
    q(g, "test-run", "--repo", "api")
    passes(g)
    lib = os.path.join(g, "libs")
    sh(lib, "git", "config", "user.email", "t@t")
    sh(lib, "git", "config", "user.name", "t")
    sh(lib, "git", "commit", "-q", "--allow-empty", "-m", "moved")
    gitc(g, "submodule.libs.ignore", "all")
    if holds(g):
        p.append("submodule.libs.ignore=all hid a moved gitlink from the floor")
    # argv evidence on every platform: the stat-trust overrides and --ignore-submodules=none are on the command line
    h = project("c54e")
    passes(h)
    log = os.path.join(tmp("c54t"), "t2.json")
    run_q(h, "readiness", "--json", eng=ENG, env=dict(ENV, GIT_TRACE2_EVENT=log), merge=False)
    starts = []
    with io.open(log, encoding="utf-8", errors="replace") as fh:
        for ln in fh:
            if '"event":"start"' in ln:
                starts.append(ln)
    stat_ok = [s for s in starts if "core.trustctime=true" in s and "core.checkStat=default" in s]
    if not starts or len(stat_ok) != len(starts):
        p.append("%d of %d git launches carry the stat-trust overrides" % (len(stat_ok), len(starts)))
    sub_ok = [s for s in starts if '"status"' in s and "--ignore-submodules=none" in s]
    if not sub_ok:
        p.append("no git status launch carries --ignore-submodules=none")
    if os.name == "posix":
        i = project("c54f")
        passes(i)
        gitc(i, "core.trustctime", "false")
        gitc(i, "core.checkStat", "minimal")
        fp = os.path.join(i, "a.py")
        st = os.stat(fp)
        write(fp, "v = 1" + NL)
        os.utime(fp, ns=(st.st_atime_ns, st.st_mtime_ns))
        if holds(i):
            p.append("trustctime=false and a restored mtime hid a same-size edit")
    return not p, "; ".join(p) or "index/work-tree redirects, replace refs, submodule ignore and stat-trust settings do not hide a change"


# --- AC-QF-55: the small findings of round 4 ----------------------------------------------------------------------------------
def case55():
    p = []
    mod = load_impl()
    # JD4R-06: a deeply nested JSON file is never exempt, and never an exception
    try:
        got = mod._qf_mask("pkg.json", b"[" * 200000 + b"]" * 200000, {"version"})
    except RecursionError:
        got = "RAISED"
    if got is not None:
        p.append("a deeply nested manifest masked as %r (want None, no exception)" % (got if got == "RAISED" else "a value"))
    # CR4-01: the report location and the carve-out agree
    d = project("c55")
    lp = os.path.join(d, "QA-LEDGER.json")
    here = os.getcwd()
    os.chdir(d)
    try:
        led = mod._load(lp)
        for rel in ("2026-12/cr.md", "cr.json", "cr.md.txt"):
            full = os.path.join(d, ".uscha", "reviews", rel)
            write(full, report(CR, "RV-9"))
            info, why_ = mod._qf_findings(led, lp, {"findings_before": {}}, full, 0, 0)
            if info is not None:
                p.append("--findings %s accepted although the carve-out would call it code" % rel)
    finally:
        os.chdir(here)
    # JD4R-05: a record under a NEW version string must name the version the files hold
    e = project("c55e")
    passes(e)
    write(os.path.join(e, "VERSION"), "1.0.9" + NL)
    r = q(e, "release-bump", "--version", "1.0.2", "--version-path", "VERSION")
    if r.returncode == 0:
        p.append("release-bump accepted version 1.0.2 for a VERSION file that holds 1.0.9")
    r = q(e, "release-bump", "--version", "1.0.9", "--version-path", "VERSION")
    if r.returncode != 0:
        p.append("release-bump refused a version the file holds: %s" % (r.stdout or "")[-100:])
    # CR4-03: a stamp of ANOTHER repo is not resolved against this work tree
    other = tmp("c55o")
    sh(other, "git", "init", "-q")
    sh(other, "git", "config", "user.email", "t@t")
    sh(other, "git", "config", "user.name", "t")
    write(os.path.join(other, "o.py"), "o = 1" + NL)
    sh(other, "git", "add", "-A")
    sh(other, "git", "commit", "-qm", "o")
    ohead = sh(other, "git", "rev-parse", "HEAD").stdout.strip()
    led = {"config": {"repos": [{"name": "api", "path": d}, {"name": "other", "path": other}]},
           mod.REVIEWS_KEY: [{"id": "RV-1", "repo": "other", "tool": CR,
                              "floor_tree": {"commit": ohead, "src_dirty": {}, "scope": "floor"}}]}
    old = {"id": "RB-1", "version": "1.0.1", "at": "x", "blobs": {"VERSION": "a" * 40}}
    work = os.path.realpath(d)
    msg = mod._rb_rebless(led, work, old, [("VERSION", "VERSION")], {"VERSION": "b" * 40})
    if msg:
        p.append("a stamp of another repo refused a re-record in this one: %s" % msg[:80])
    return not p, "; ".join(p) or "RecursionError never raises, the report location is one rule, a new version names the file's version, stamps are per repo"


# --- AC-QF-56: git launches stay within the owner's budget (one more per read) ------------------------------------------------
def traced(d, *argv):
    log = os.path.join(tmp("trace"), "t2.json")
    run_q(d, *argv, eng=ENG, env=dict(ENV, GIT_TRACE2_EVENT=log), merge=False)
    total, lsf, cat = 0, 0, 0
    try:
        with io.open(log, encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                if '"event":"version"' in ln:
                    total += 1
                if '"event":"cmd_name"' in ln and '"name":"ls-files"' in ln:
                    lsf += 1
                if '"event":"cmd_name"' in ln and '"name":"cat-file"' in ln:
                    cat += 1
    except OSError:
        return -1, -1, -1
    return total, lsf, cat


def case56():
    p = []
    rows = {}
    d = project("c56")
    passes(d)
    rows["clean"] = dict((k, traced(d, *a)) for k, a in (("readiness", ("readiness", "--json")), ("pr-gate", ("pr-gate", "--cwd", d)),
                         ("check-terminado", ("check-terminado",)), ("drift", ("drift", "--json")),
                         ("dashboard", ("dashboard", "--json"))))
    write(os.path.join(d, "a.py"), "v = 3" + NL)
    rows["dirty"] = {"readiness": traced(d, "readiness", "--json")}
    f = project("c56f")
    passes(f)
    info_exclude(f, "scratch.py")
    rows["info/exclude"] = {"readiness": traced(f, "readiness", "--json")}
    s = project("c56s")
    sh(s, "git", "sparse-checkout", "set", "--cone", "sub")
    passes(s)
    rows["sparse"] = {"readiness": traced(s, "readiness", "--json")}
    e = project("c56e")
    rows["failing"] = {"check-terminado": traced(e, "check-terminado")}
    why["AC-QF-56-numbers"] = "; ".join("%s: %s" % (st, ", ".join("%s=%d (ls-files %d, cat-file %d)" % (k, v[0], v[1], v[2])
                                                                  for k, v in sorted(r.items()))) for st, r in sorted(rows.items()))
    ceil = {"readiness": 7, "pr-gate": 8, "check-terminado": 10, "drift": 17}
    for k, c in ceil.items():
        tot, lsf, cat = rows["clean"][k]
        if tot < 0 or tot > c:
            p.append("%s launched %d git processes (ceiling %d)" % (k, tot, c))
        if lsf != 1:
            p.append("%s launched ls-files %d times (want exactly 1: flags and untracked in one read)" % (k, lsf))
        if cat > 1:
            p.append("%s launched cat-file %d times (one batch for the committed .gitignore files)" % (k, cat))
    # measured on 5fdac22 (before): dirty 10, info/exclude 7, sparse 7, failing 5; the budget is one more per read
    for st, c in (("dirty", 10), ("info/exclude", 7), ("sparse", 8)):
        tot, lsf, cat = rows[st]["readiness"]
        if tot > c or lsf != 1:
            p.append("readiness (%s) launched %d git processes, ls-files %d (ceiling %d, 1)" % (st, tot, lsf, c))
    if rows["failing"]["check-terminado"][0] > 6:
        p.append("a failing check-terminado launched %d (ceiling 6)" % rows["failing"]["check-terminado"][0])
    return not p, "; ".join(p) or "git launches: " + why["AC-QF-56-numbers"]


# --- AC-QF-57: the committed .gitignore matcher agrees with git ---------------------------------------------------------------
def case57():
    p = []
    d = project("c57")
    rules = ["*.log", "/build", "dist/", "!keep.log", "**/tmp", "a/**/b", "docs/*.txt", "?x.py", "[ab].py", "\\#hash.py",
             "out/*", "!out/keep/", "sp ace.py", "deep/**"]
    write(os.path.join(d, ".gitignore"), NL.join(rules) + NL)
    write(os.path.join(d, "sub", ".gitignore"), "local.py" + NL + "/only.py" + NL)
    commit(d, "rules")
    files = ["x.log", "keep.log", "build/o.py", "sub/build/o.py", "dist/o.py", "sub/dist/o.py", "tmp/o.py", "sub/tmp/o.py",
             "a/b/c.py", "a/q/b/c.py", "a/q/r/b", "docs/n.txt", "docs/sub/n.txt", "zx.py", "zzx.py", "a.py", "c.py", "#hash.py",
             "out/f.py", "out/keep/f.py", "sp ace.py", "deep/x/y.py", "sub/local.py", "sub/only.py", "sub/z/only.py", "sub/z/local.py",
             "new/ok.py", "plain.py"]
    for f in files:
        write(os.path.join(d, f), "x" + NL)
    mod = load_impl()
    here = os.getcwd()
    os.chdir(d)
    try:
        got = mod._git_untracked(d, d)
    except AttributeError:
        got = None
    finally:
        os.chdir(here)
    want = set(x for x in sh(d, "git", "ls-files", "-o", "--exclude-standard", "-z").stdout.split(chr(0)) if x)
    got = None if got is None else [x for x in got if not x.startswith(".uscha/")]
    want = set(x for x in want if not x.startswith(".uscha/"))
    if got is None:
        p.append("the engine has no untracked listing (_git_untracked)")
    elif set(got) != want:
        p.append("engine-only %r; git-only %r" % (sorted(set(got) - want)[:5], sorted(want - set(got))[:5]))
    return not p, "; ".join(p) or "the engine's committed-.gitignore matcher lists exactly what git lists over 28 paths and 14 rule shapes"


# --- AC-QF-58: the docs state round 4 and its residuals ----------------------------------------------------------------------
def case58():
    p = []
    docs = {"ADR": os.path.join(root, "docs", "adr", "ADR-070-quality-floor-at-completion.md"),
            "SPEC": os.path.join(root, "docs", "quality-floor", "SPEC.md"),
            "REFERENCE": os.path.join(root, "uscha-kit", "REFERENCE.md"),
            "CHANGELOG": os.path.join(root, "uscha-kit", "CHANGELOG-2.25.0.md")}
    if not all(os.path.isfile(x) for x in docs.values()):
        return True, "the docs are not in this tree: UNMEASURED"
    body = dict((k, io.open(v, encoding="utf-8").read()) for k, v in docs.items())
    for k in ("ADR", "SPEC", "REFERENCE"):
        for needle in ("committed `.gitignore`", "--no-filters", "replace", "core.worktree", "residual"):
            if needle not in body[k]:
                p.append("%s does not mention %s" % (k, needle))
    for needle in ("JD4R-01", "IM4-01", "CR4-03"):
        if needle not in body["CHANGELOG"]:
            p.append("CHANGELOG-2.25.0 does not name %s" % needle)
    return not p, "; ".join(p) or "ADR, SPEC, REFERENCE and the changelog state round 4 and its residuals"


def measured(fn):
    del BAD[:]
    try:
        ok, msg = fn()
        return (ok and not BAD), msg + ("" if not BAD else " bad=%r" % BAD[:2])
    except Exception as exc:
        import traceback
        return False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-300:].replace(NL, " | "))


try:
    _only = [int(x) for x in os.environ.get("T221_ONLY", "").split(",") if x.strip()]
    for _n, _fn in ((49, case49), (50, case50), (51, case51), (52, case52), (53, case53), (54, case54), (55, case55),
                    (56, case56), (57, case57), (58, case58)):
        if _only and _n not in _only:
            continue
        _k = "AC-QF-%d" % _n
        res[_k], why[_k] = measured(_fn)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".quality-floor6-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T221_VERBOSE"):
    for k in sorted(why):
        print(k, res.get(k), why[k])
