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
HOME_ISO = tempfile.mkdtemp(prefix="uscha-qf4-home-")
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
    d = tempfile.mkdtemp(prefix="uscha-qf4-" + prefix + "-")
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
            "sub/SYSTEM-FACTS.json": js(FACTS), "docs/claims.html": CLAIMS, "docs/word.html": WORD}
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
    # ADR-073 amendment D: the floor also reads the static condition; a case about another gate gets it completed
    sys.path.insert(0, os.path.join(kit, "tests"))
    from _witness import static_complete
    static_complete(ENG, d, "QA-LEDGER.json", "api")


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
    spec = importlib.util.spec_from_file_location("uscha_engine_qf4", IMPL)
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


# --- AC-QF-27: release-bump accepts only the shapes the mask is written for; the judges' reproductions drop the passes -----
def case27():
    p = []
    d = project("c27")
    cases = (
        ("a shell script as a claims path", ["--claims-path", "install.sh"], False),
        ("a CI workflow as a claims path", ["--claims-path", ".github/workflows/ci.yml"], False),
        ("a source file as a claims path", ["--claims-path", "limits.py"], False),
        ("a source file as a version path", ["--version-path", "limits.py"], False),
        ("a workflow as a version path", ["--version-path", ".github/workflows/ci.yml"], False),
        ("a nested facts file", ["--facts-path", "sub/SYSTEM-FACTS.json"], False),
        ("a facts path with another name", ["--facts-path", "pkg.json"], False),
        ("a JSON claims path that is not also a version path", ["--claims-path", "pkg.json"], False),
        ("a Markdown claims path", ["--claims-path", "README.md"], True),
        ("an HTML claims path", ["--claims-path", "docs/claims.html"], True),
        ("a JSON that is both a version and a claims path", ["--version-path", "pkg.json", "--claims-path", "pkg.json"], True),
        ("a VERSION file", ["--version-path", "VERSION"], True),
        ("the root facts file", ["--facts-path", "SYSTEM-FACTS.json"], True))
    for tag, extra, ok in cases:
        rc = q(d, "release-bump", "--version", "1.0.1", *extra).returncode
        if ok and rc != 0:
            p.append("%s was refused (rc %s)" % (tag, rc))
        if not ok and rc == 0:
            p.append("%s was accepted" % tag)
    # the reproductions of the review: record what the judges recorded, then change it after three passes
    for tag, edits, extra in (
            ("a toolkit install URL", {"install.sh": INSTALL.replace("v1.2.3", "v9.9.9")}, ["--claims-path", "install.sh"]),
            ("a CI action pin", {".github/workflows/ci.yml": CIYML.replace("v1.2.3", "v9.9.9")}, ["--claims-path", ".github/workflows/ci.yml"]),
            ("a claim token in a source file", {"limits.py": LIMITS.replace("9 skills", "10 skills")}, ["--claims-path", "limits.py"]),
            ("a nested facts file", {"sub/SYSTEM-FACTS.json": js(dict(FACTS, version="9.9.9", skills={"count": 99}))},
             ["--facts-path", "sub/SYSTEM-FACTS.json"]),
            ("a CRLF-only change of a recorded script", {"install.sh": INSTALL.replace(NL, chr(13) + NL)}, ["--claims-path", "install.sh"])):
        e = project("c27n")
        passes(e)
        ritual(e, edits, ["--version", "1.0.1"] + extra)
        if holds(e):
            p.append("%s kept the passes" % tag)
    # a version-shaped token that is not a word of its own is not the kit's version claim
    e = project("c27w")
    passes(e)
    ritual(e, {"docs/word.html": WORD.replace("xv1.0.0", "xv9.9.9")}, ["--version", "1.0.1", "--claims-path", "docs/word.html"])
    if holds(e):
        p.append("a version token glued to a word (xv1.0.0 -> xv9.9.9) was masked as the kit's version")
    # the legitimate rewrites still hold
    g = project("c27g")
    passes(g)
    ritual(g, GOOD, REC)
    if not holds(g):
        p.append("the recorded ritual (versions, facts, claims) dropped the passes: %r" % states(g))
    return not p, "; ".join(p) or "script, workflow, source and nested-facts paths are refused and drop the passes; a glued token is not a claim"


# --- AC-QF-28: a record excuses the bytes the release step wrote, never a later edit; one record per release ---------------
def case28():
    p = []
    d = project("c28")
    passes(d)
    ritual(d, GOOD, REC)
    if not holds(d):
        p.append("the ritual dropped the passes: %r" % states(d))
    write(os.path.join(d, "docs", "claims.html"), CLAIMS.replace("9 skills", "11 skills"))          # after the record, uncommitted
    if holds(d):
        p.append("a claim token edited AFTER the record was excused (the record must bind the bytes the ritual wrote)")
    e = project("c28v")
    passes(e)
    ritual(e, GOOD, REC)
    write(os.path.join(e, "VERSION"), "1.0.2" + NL)
    if holds(e):
        p.append("a version value edited AFTER the record was excused")
    # the same release recorded twice is ONE record, with the head and the bytes it was taken at
    f = project("c28r")
    passes(f)
    for rel, body in GOOD.items():
        write(os.path.join(f, rel), body)
    for _again in (1, 2):                    # the same bytes twice: round 3 refuses a re-record that moves bytes under standing passes
        if q(f, "release-bump", *REC).returncode != 0:
            p.append("an idempotent re-record of the same release was refused")
    recs = ledger_of(f).get("release_bumps") or []
    if len(recs) != 1:
        p.append("re-running the same release left %d records (want 1)" % len(recs))
    else:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=f, stdout=subprocess.PIPE, text=True, env=ENV).stdout.strip()
        if recs[0].get("head") != head:
            p.append("the record does not carry the commit it was taken at: %r" % (recs[0].get("head"),))
        if not isinstance(recs[0].get("blobs"), dict) or "docs/claims.html" not in recs[0]["blobs"]:
            p.append("the record does not carry the bytes of its paths: %r" % (recs[0].get("blobs"),))
    commit(f)
    if not holds(f):
        p.append("the re-recorded release (the same bytes twice) dropped the passes: %r" % states(f))
    # ids stay unique and the list is bounded
    g = project("c28p")
    for i in range(20):
        q(g, "release-bump", "--version", "1.0.%d" % (i + 1), "--version-path", "VERSION")
    ids = [r.get("id") for r in ledger_of(g).get("release_bumps") or []]
    if len(set(ids)) != len(ids) or len(ids) > 16:
        p.append("release records: %d, %d distinct (want unique ids, at most 16)" % (len(ids), len(set(ids))))
    return not p, "; ".join(p) or "bytes recorded at the release step, a later edit is code, one record per release, bounded"


# --- AC-QF-29: readiness lists the record while it excuses something -------------------------------------------------------
def case29():
    p = []
    d = project("c29")
    passes(d)
    if re.search(r"release[ -]excuse", readiness(d, text=True)):
        p.append("readiness lists an excuse when no record exists")
    ritual(d, GOOD, REC)
    text = readiness(d, text=True)
    if not re.search(r"release[ -]excuse.*RB-1", text):
        p.append("readiness does not list the record that excuses paths: %r" % text[-300:])
    exc = (readiness(d).get("completion") or {}).get("excused")
    if not (isinstance(exc, list) and exc and exc[0].get("id") == "RB-1" and exc[0].get("paths")):
        p.append("the completion payload carries no `excused` entry: %r" % (exc,))
    kinds = [e.get("kind") for e in ledger_of(d).get("events") or []]
    if "release_bump" not in kinds:
        p.append("release-bump left no event in the ledger: %r" % kinds)
    e = project("c29n")
    passes(e)
    ritual(e, {"docs/claims.html": CLAIMS}, ["--version", "1.0.1", "--claims-path", "docs/claims.html"])      # recorded, nothing to excuse
    if re.search(r"release[ -]excuse", readiness(e, text=True)):
        p.append("a record that excuses nothing is listed")
    return not p, "; ".join(p) or "a visible line and a completion entry while a record excuses a path; nothing otherwise"


# --- AC-QF-30: the config counts as code for the floor; acceptance_file is excused only when it is Markdown ---------------
def case30():
    p = []
    d = project("c30")
    passes(d)
    cfg = json.load(io.open(os.path.join(d, "uscha.config.json"), encoding="utf-8"))
    cfg["defaults"]["test_command_python"] = [XPY, "-c", "pass"]
    write(os.path.join(d, "uscha.config.json"), js(cfg))
    if holds(d):
        p.append("swapping the test command after the passes kept them (uscha.config.json must count as code)")
    s = readiness(d)
    t = (((s.get("completion") or {}).get("repos") or {}).get("api") or {}).get("tests") or {}
    if t.get("state") == "green":
        p.append("the tests read green after the test command was swapped")
    a = project("c30a", acceptance="a.py")
    passes(a)
    write(os.path.join(a, "a.py"), "import os" + NL + "os.system('x')" + NL)
    if holds(a):
        p.append("acceptance_file: a.py then an edit of a.py kept the passes")
    m = project("c30m")
    passes(m)
    write(os.path.join(m, "ACCEPTANCE.md"), "# Acceptance" + NL + "- [x] AC-01 - it works" + NL)
    if not holds(m):
        p.append("a Markdown acceptance file moved the passes")
    r = project("c30r")
    passes(r)
    cfg = json.load(io.open(os.path.join(r, "uscha.config.json"), encoding="utf-8"))
    cfg["version"] = "1.0.1"
    ritual(r, {"uscha.config.json": js(cfg)}, ["--version", "1.0.1", "--version-path", "uscha.config.json"])
    if not holds(r):
        p.append("the ritual's own version bump of uscha.config.json dropped the passes: %r" % states(r))
    x = project("c30x")
    passes(x)
    cfg = json.load(io.open(os.path.join(x, "uscha.config.json"), encoding="utf-8"))
    cfg["version"] = "1.0.1"
    cfg["defaults"]["test_command_python"] = [XPY, "-c", "pass"]
    ritual(x, {"uscha.config.json": js(cfg)}, ["--version", "1.0.1", "--version-path", "uscha.config.json"])
    if holds(x):
        p.append("a recorded version bump hid a test-command swap in the same file")
    # a fresh project: the config is untracked when `test-run` begins -- the tests read green, and no drift item is raised
    f = project("c30f", track_config=False)
    passes(f)
    ft = (((readiness(f).get("completion") or {}).get("repos") or {}).get("api") or {}).get("tests") or {}
    if ft.get("state") != "green":
        p.append("an untracked config at test-run time left the tests %r (the run's stamp must carry the config it began on)" % ft)
    sig = lambda dd: [i for i in (json.loads(q(dd, "drift", "--json", merge=False).stdout or "{}").get("blocking") or []) if i.get("signal") == 1]
    if sig(f):
        p.append("signal 1 blocks a fresh project whose config was untracked at test-run time: %r" % sig(f))
    # signal 1 end to end (drift --json): a committed test-command swap after the run is code
    g = project("c30g")
    gc = json.load(io.open(os.path.join(g, "uscha.config.json"), encoding="utf-8"))
    gc["defaults"]["test_command_python"] = [XPY, "-c", "pass"]
    write(os.path.join(g, "uscha.config.json"), js(gc))
    commit(g, "swap the test command")
    hit = sig(g)
    if not hit or "uscha.config.json" not in (hit[0].get("paths") or []):
        p.append("drift signal 1 does not name uscha.config.json after a test-command swap: %r" % hit)
    mod = load_impl()
    if "uscha.config.json" in mod._MG_ARTIFACTS:
        p.append("signal 1 still treats uscha.config.json as a method artifact")
    lp = os.path.join(tmp("c30l"), "QA-LEDGER.json")
    if mod._mg_is_code("uscha.config.json", lp, mod._MG_ARTIFACTS, [], set()) is not True:
        p.append("_mg_is_code(uscha.config.json) is not True: the floor and signal 1 must agree")
    return not p, "; ".join(p) or "the config and a non-Markdown acceptance file are code; a recorded version bump of the config is the only excuse"


# --- AC-QF-31: an omitted --reported is not a real pass; the report check is shape-only --------------------------------------
def case31():
    p = []
    d = project("c31")
    rv_pass(d, CR, with_counts=False)
    if states(d)[CR] == "pass":
        p.append("a step logged without --reported counted as a real pass")
    why_ = " ".join(str(s.get("findings_problem")) for s in read_ledger(d)["repos"]["api"]["iterations"])
    if "--reported" not in why_:
        p.append("the reason does not say --reported was omitted: %r" % why_[:120])
    e = project("c31e")
    rv_pass(e, CR)
    if states(e)[CR] != "pass":
        p.append("an explicit --reported 0 --gated-reported 0 did not count: %r" % states(e))
    need = (("ACCEPTANCE.md", ("AC-QF-01", "AC-QF-21")), (os.path.join("uscha-kit", "REFERENCE.md"), ()),
            (os.path.join("docs", "quality-floor", "SPEC.md"), ()), (os.path.join("uscha-kit", ".claude", "skills", "uscha-devloop", "SKILL.md"), ()))
    if all(os.path.isfile(os.path.join(root, rel)) for rel, _ in need):
        for rel, ids in need:
            body = io.open(os.path.join(root, rel), encoding="utf-8").read()
            if "shape-only" not in body and "shape only" not in body:
                p.append("%s does not say the report check is shape-only" % rel)
            for i in ids:
                m = re.search(r"- \[[ x]\] " + i + r" - .*?(?=\n- \[|\n## |\Z)", body, re.S)
                if m is None or "shape-only" not in m.group(0).lower():
                    p.append("%s: the %s entry does not state the shape-only limit" % (rel, i))
    return not p, "; ".join(p) or "an omitted --reported is not a pass; the docs say shape-only, attested not proven"


# --- AC-QF-32: the footprint carve-outs are anchored ---------------------------------------------------------------------------
def case32():
    p = []
    mod = load_impl()
    work = tmp("c32w")
    lp = os.path.join(work, "tools", "QA-LEDGER.json")
    os.makedirs(os.path.dirname(lp))
    rec = "QA-LEDGER.json.recovery-facts-20261201T101010Z-4242.json"
    code = lambda path: mod._mg_is_code(path, lp, set(), [], set(), work=work)
    for rel, want in (
            ("tools/QA-LEDGER.json", False), ("tools/QA-LEDGER.json.lock", False), ("tools/" + rec, False),
            ("tools/QA-LEDGER.json.ab12_cd3.tmp", False), ("tools/.uscha/reviews/r.md", False), ("tools/.uscha/reviews/sub/r.txt", True),
            ("tools/.uscha/profile.jsonl", False), ("tools/.uscha/profile.jsonl.1", False),
            ("tools/QA-LEDGER.json.recovery-x.py", True), ("tools/QA-LEDGER.json.x.py", True), ("tools/QA-LEDGER.json.lock.py", True),
            ("tools/QA-LEDGER.json.recovery-facts-1.json", True), ("QA-LEDGER.json", True), ("src/QA-LEDGER.json", True),
            ("tests/fixtures/QA-LEDGER.json", True), ("QA-LEDGER.json.lock", True), (".uscha/reviews/r.txt", True),
            ("tools/.uscha/notes.txt", True), ("tools/.uscha/x.py", True), ("tools/.uscha/reviews", True),
            ("tools/src/.uscha/reviews/r.txt", True), ("src/.uscha/profile.jsonl", True)):
        if code(rel) is not want:
            p.append("%s -> %s (want %s)" % (rel, code(rel), want))
    d = project("c32")
    passes(d)
    for rel in ("QA-LEDGER.json.recovery-x.py", "tests/QA-LEDGER.json", "sub/.uscha/notes.txt"):
        e = project("c32e")
        passes(e)
        write(os.path.join(e, rel), "x = 1" + NL)
        if holds(e):
            p.append("an edit of %s kept the passes (it is not the ledger's footprint)" % rel)
    f = project("c32k")
    passes(f)
    write(os.path.join(f, ".uscha", "reviews", "later.md"), "notes" + NL)
    write(os.path.join(f, "QA-LEDGER.json.lock"), "")
    if not holds(f):
        p.append("a later review file or the lock moved the passes")
    return not p, "; ".join(p) or "exact footprint extensions, the one ledger path, .uscha limited to reviews/ and the profiler log"


# --- AC-QF-33: the cap-only mode is a hidden internal flag, never an environment variable ------------------------------------
def case33():
    p = []
    d = project("c33")
    passes(d)
    env = dict(ENV, USCHA_READINESS_CAP_ONLY="1")
    j = readiness(d, env=env)
    if "cap_only" in j or "status" not in j:
        p.append("an exported USCHA_READINESS_CAP_ONLY changed the interactive readiness --json: %r" % (sorted(j)[:6],))
    helptext = q(d, "readiness", "--help", merge=False).stdout or ""
    if "cap-only" in helptext:
        p.append("readiness --help advertises the internal cap-only flag")
    mod = load_impl()
    seen = {}
    real = subprocess.run

    def spy(cmd, *a, **k):
        if isinstance(cmd, (list, tuple)) and "readiness" in cmd:
            seen["cmd"], seen["env"] = list(cmd), dict(k.get("env") or {})
        return real(cmd, *a, **k)
    here = os.getcwd()
    subprocess.run = spy
    try:
        os.chdir(d)
        got = mod._readiness_cap(os.path.join(d, "QA-LEDGER.json"))
    finally:
        subprocess.run = real
        os.chdir(here)
    if "--cap-only" not in (seen.get("cmd") or []):
        p.append("the cap child is not asked for the cap with the internal flag: %r" % (seen.get("cmd"),))
    if "USCHA_READINESS_CAP_ONLY" in (seen.get("env") or {}):
        p.append("the cap child still gets the cap-only mode through the environment")
    if got != (None, None):
        p.append("the cap child's answer on a clean project is %r (want (None, None))" % (got,))
    out = q(d, "readiness", "--json", "--cap-only", merge=False)
    try:
        if json.loads(out.stdout).get("cap_only") is not True:
            p.append("the internal flag does not produce the cap-only answer")
    except ValueError:
        p.append("the internal flag printed no JSON: %r" % (out.stdout or "")[-80:])
    return not p, "; ".join(p) or "an exported variable changes nothing; only the child's hidden flag selects the cap-only answer"


# --- AC-QF-34: the cap child's timeout is configurable, bounded, documented; failing closed stays the default -----------------
def case34():
    p = []
    mod = load_impl()
    real = subprocess.run
    for cfgv, want in ((None, 120), (300, 300), (5000, 3600), ("x", 120), (True, 120), (0, 120)):
        d = project("c34b", cap_timeout=cfgv)
        passes(d)
        seen = {}

        def spy2(cmd, *a, **k):
            if isinstance(cmd, (list, tuple)) and "readiness" in cmd:
                seen["t"] = k.get("timeout")
                raise subprocess.TimeoutExpired(cmd, k.get("timeout") or 1)
            return real(cmd, *a, **k)
        here = os.getcwd()
        subprocess.run = spy2
        try:
            os.chdir(d)
            ledger = mod._load(os.path.join(d, "QA-LEDGER.json"))
            sealed = mod._qf_seal(ledger, os.path.join(d, "QA-LEDGER.json"),
                                  {"ok": True, "reasons": [], "repo": "api", "commit": "x", "note": None})
        finally:
            subprocess.run = real
            os.chdir(here)
        if seen.get("t") != want:
            p.append("readiness_cap_timeout_s=%r gave a timeout of %r (want %r)" % (cfgv, seen.get("t"), want))
        if sealed.get("ok") is not None or "readiness_cap_timeout_s" not in " ".join(sealed.get("reasons") or []):
            p.append("a timed-out cap is not a named UNMEASURED that points at the setting: %r" % (sealed,))
    docs = [os.path.join(root, "uscha-kit", "REFERENCE.md"), os.path.join(root, "docs", "quality-floor", "SPEC.md")]
    if all(os.path.isfile(x) for x in docs):
        for x in docs:
            if "readiness_cap_timeout_s" not in io.open(x, encoding="utf-8").read():
                p.append("%s does not document readiness_cap_timeout_s" % os.path.relpath(x, root))
    return not p, "; ".join(p) or "defaults.readiness_cap_timeout_s (1..3600, else 120) bounds the cap child, a timeout names the setting"


# --- AC-QF-35: the ritual refuses when step 2's record would ship in X ------------------------------------------------------
def case35():
    p = []
    rel = os.path.join(root, "tools", "release.py")
    if not os.path.isfile(rel):
        return True, "tools/release.py is not in this tree: UNMEASURED"
    spec = importlib.util.spec_from_file_location("uscha_release_qf4", rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    msg = os.path.join(tmp("c35"), "msg.txt")
    write(msg, "x" + NL)
    args = type("A", (), {"message_file": msg})()
    real_git, real_staged, real_id, real_say = mod.git, mod.staged_paths, mod.head_identity, mod.say
    mod.head_identity, mod.say = (lambda: ("abcdef0123", "now")), (lambda *a, **k: None)

    def fake(reset_rc, staged):
        def git(*argv):
            rc = reset_rc if argv[:1] == ("reset",) else 0
            return subprocess.CompletedProcess(["git"] + list(argv), rc, stdout="", stderr="index.lock exists")
        mod.git = git
        mod.staged_paths = lambda: staged
    try:
        for tag, rc, staged in (("a failed git reset", 1, ["a.py"]), ("a ledger still staged after the reset", 0, ["a.py", "QA-LEDGER.json"])):
            fake(rc, staged)
            try:
                mod.step3(args, False)
                p.append("step 3 committed X after %s" % tag)
            except mod.Refused as exc:
                if "QA-LEDGER" not in str(exc):
                    p.append("the refusal after %s does not name the ledger: %s" % (tag, exc))
        fake(0, ["a.py"])
        try:
            mod.step3(args, False)
        except mod.Refused as exc:
            p.append("a clean reset was refused: %s" % exc)
    finally:
        mod.git, mod.staged_paths, mod.head_identity, mod.say = real_git, real_staged, real_id, real_say
    return not p, "; ".join(p) or "step 3 refuses on a failed reset and on a staged ledger"


def measured(fn):
    del BAD[:]
    try:
        ok, msg = fn()
        return (ok and not BAD), msg + ("" if not BAD else " bad=%r" % BAD[:2])
    except Exception as exc:
        import traceback
        return False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-300:].replace(NL, " | "))


try:
    for _n, _fn in ((27, case27), (28, case28), (29, case29), (30, case30), (31, case31), (32, case32), (33, case33), (34, case34),
                    (35, case35)):
        _k = "AC-QF-%d" % _n
        res[_k], why[_k] = measured(_fn)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".quality-floor4-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T219_VERBOSE"):
    for k in sorted(why):
        print(k, res.get(k), why[k])
