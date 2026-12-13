import io, json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
kit = os.path.abspath(sys.argv[1])
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
NL = chr(10)
CR, JD, IM = "code-review", "judgment-day", "improve"
FLOOR = (CR, JD, IM)
res, why = {}, {}
OWN = tempfile.mkdtemp(prefix="uscha-oc-")          # every temp dir of this block lives under it
HOME_ISO = os.path.join(OWN, "home")
os.makedirs(HOME_ISO)
ENV = dict((k, v) for k, v in os.environ.items() if not k.startswith("GIT_"))
ENV.update(HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER"):
    ENV.pop(_k, None)
XPY = sys.executable.replace(chr(92), "/")
RUN = ("import os, time" + NL + "os.makedirs('reports', exist_ok=True)" + NL
       + "open(os.path.join('reports', 'junit.xml'), 'w').write('<testsuite tests=\"1\" failures=\"0\" timestamp=\"%r\">"
       + "<testcase name=\"t\"/></testsuite>' % time.time())" + NL)
# the stand-in analyzer writes an empty ruff report with bytes of its own, so every run gives birth to one
ANALYZER = ("import os, time" + NL + "os.makedirs('reports', exist_ok=True)" + NL
            + "open(os.path.join('reports', 'ruff.json'), 'w').write('[]' + ' ' * (time.time_ns() % 997))" + NL)
PKG = {"name": "pkg", "version": "1.0.0", "scripts": {"t": "x"}}
GONE, GONE2, GONE3, STAGED, NEWF = "gone \u00f1.cov", "gone2.dat", "gone3.dat", "staged.cov", "new \u00f1 file.dat"     # a space and a non-ASCII letter on purpose
TIERS = {"default": "standard", "tools": {"standard": [CR]}}


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def js(o):
    return json.dumps(o, indent=2) + NL


def tmp(tag):
    return tempfile.mkdtemp(prefix=tag + "-", dir=OWN)


write(os.path.join(OWN, "an.py"), ANALYZER)


def git(d, *a):
    p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"] + list(a),
                       cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV)
    out = p.stdout.decode("utf-8", "replace")
    if p.returncode != 0:
        raise RuntimeError("git %s rc=%s %s" % (" ".join(a[:3]), p.returncode, out[-160:]))
    return out


def q(d, *argv, **kw):
    return run_q(d, *argv, eng=ENG, env=kw.get("env", ENV), merge=kw.get("merge", True))


def ok(d, *argv):
    r = q(d, *argv)
    if r.returncode != 0:
        raise RuntimeError("%s rc=%s %s" % (" ".join(argv[:4]), r.returncode, (r.stdout or "")[-300:]))
    return r


class Fx(object):
    """a throw-away project: a git repo with a commit, a ledger beside the config, the code under `sub` ('' = the git root)"""

    def __init__(self, d, sub):
        self.d, self.sub = d, sub

    def p(self, rel):
        return os.path.join(self.d, self.sub, rel)

    def g(self, rel):
        """the path as git names it"""
        return (self.sub + "/" if self.sub else "") + rel


def project(sub="", tiers=None, weights=None):
    f = Fx(tmp("p"), sub)
    body = {"a.py": "v = 0" + NL, "run.py": RUN, "test_a.py": "def test_a():" + NL + "    assert True" + NL, "VERSION": "1.0.0" + NL,
            "package.json": js(PKG), "other.json": js({"version": "1.0.0"}), "data.dat": "d" + NL, "data.cov": "d" + NL,
            GONE: "g" + NL, GONE2: "g" + NL, GONE3: "g" + NL}
    for rel, text in body.items():
        write(f.p(rel), text)
    write(os.path.join(f.d, ".gitignore"), "__pycache__/" + NL + "*.cov" + NL + ".uscha/" + NL)
    write(os.path.join(f.d, "ACCEPTANCE.md"), "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL)
    dflt = {"qa_tools_external": list(FLOOR), "qa_tools_order": [CR], "test_command_python": [XPY, "run.py"],
            "acceptance_file": "ACCEPTANCE.md", "readiness_weights": weights or {"acceptance": 0, "adr": 0, "coverage": 1, "static_gate": 1, "convergence": 1, "integration": 0}}
    cfg = {"version": "1.0.0", "defaults": dflt, "integration": {"enabled": False},
           "repos": [{"name": "api", "path": sub or ".", "type": "python", "static_commands": [[XPY, os.path.join(OWN, "an.py").replace(chr(92), "/")]]}]}
    if tiers:
        cfg["review_tiers"] = tiers
    write(os.path.join(f.d, "uscha.config.json"), js(cfg))
    git(f.d, "init", "-q")
    git(f.d, "config", "core.autocrlf", "false")
    git(f.d, "add", "-A", "-f", ".")
    git(f.d, "commit", "-qm", "base")
    git(f.d, "branch", "-M", "main")
    ok(f.d, "init", "--config", "uscha.config.json")
    return f


def rv_start(f, tool):
    n = 1 + sum(1 for s in read_ledger(f.d)["repos"]["api"]["iterations"] if s.get("tool") == tool and s.get("category", "agent") == "agent")
    r = q(f.d, "review-start", "--repo", "api", "--tool", tool, "--iteration", str(n), "--json", merge=False)
    if r.returncode != 0:
        raise RuntimeError("review-start rc=%s %s %s" % (r.returncode, r.stdout[-200:], r.stderr[-200:]))
    return json.loads(r.stdout), n


def rv_log(f, tool, rec, n):
    full = os.path.join(f.d, ".uscha", "reviews", "%s-%d.md" % (tool, n))
    write(full, "# %s -- review %s%s%sScope: the fixture diff, read end to end, with the callers of every changed function and the tests that "
                "cover them. Every finding below names its file:line and a reproduction, and the counts line at the end agrees with what was "
                "logged.%s%sreported: 0, gated (BLOCKER+CRITICAL+HIGH): 0%s" % (tool, rec["id"], NL, NL, NL, NL, NL))
    ok(f.d, "log-step", "--repo", "api", "--tool", tool, "--iteration", str(n), "--tests-passed", "true", "--review", rec["id"],
       "--findings", full, "--reported", "0", "--gated-reported", "0")


def rv(f, tool):
    rec, n = rv_start(f, tool)
    rv_log(f, tool, rec, n)
    return rec


def test_run(f):
    ok(f.d, "test-run", "--repo", "api")


def passes(f):
    """one green test-run, one complete static-run and one real pass of every floor tool, over the tree as it is"""
    test_run(f)
    ok(f.d, "static-run", "--repo", "api")
    for t in FLOOR:
        rv(f, t)


def commit(f, msg="x"):
    git(f.d, "add", "-A")
    git(f.d, "commit", "-qm", msg)


def copy(f):
    d = os.path.join(tmp("c"), "p")
    shutil.copytree(f.d, d)
    return Fx(d, f.sub)


def clone(f):
    d = os.path.join(tmp("k"), "p")
    git(f.d, "clone", "-q", "-c", "core.autocrlf=false", f.d, d)
    return Fx(d, f.sub)


def bump(f, version="1.0.1", pkg=None, record=("VERSION", "package.json")):
    """what the ritual does: write the version values, tell the engine which paths it wrote"""
    write(f.p("VERSION"), version + NL)
    write(f.p("package.json"), js(dict(pkg or PKG, version=version)))
    argv = ["release-bump", "--version", version]
    for rel in record:
        argv += ["--version-path", f.g(rel)]
    ok(f.d, *argv)


def released(f):
    """the ritual's shape: the bump is committed, the suite runs again, its evidence is committed"""
    commit(f, "X")
    test_run(f)
    commit(f, "X+1")


def unmark(f, keys=("removed", "added"), whole=False):
    """the ledger a release before ADR-083 left: no marks on any stamp (or, `whole`, no floor_tree on the reviews and the static runs)"""
    path = os.path.join(f.d, "QA-LEDGER.json")
    led = read_ledger(f.d)
    for rec in led.get("reviews", []) + led.get("static_runs", []) + led.get("test_runs", []):
        ft = rec.get("floor_tree")
        for k in keys:
            (ft or {}).pop(k, None)
        if whole and "command_origin" not in rec:
            rec.pop("floor_tree", None)
    led.pop("integrity", None)
    write(path, json.dumps(led, indent=2))


class Read(object):
    """the three answers to "did the code change since the last pass?", asked through the real verbs over the project at `f`"""

    def __init__(self, f):
        s = q(f.d, "check-terminado", "--json")
        m = q(f.d, "pr-gate", "--cwd", f.d, merge=False)
        r = q(f.d, "readiness", "--json", "--verbose", merge=False)
        self.seal, self.seal_text = s.returncode == 0, s.stdout or ""
        try:
            self.seal_text = json.dumps(json.loads(self.seal_text), ensure_ascii=False)
        except ValueError:
            pass
        pay = json.loads(m.stdout)
        self.merge, self.missing = m.returncode == 0 and pay["ok"], pay["repos"][0]["missing"]
        self.anchor = [x for x in self.missing if "saw a different source than the tree now" in x or "recorded no comparable tree" in x]
        self.same_tool = [x for x in self.missing if "SameTool" in x]
        doc = json.loads(r.stdout)
        self.doc = doc
        self.floor = doc["completion"]["repos"]["api"]["floor"]
        self.static = not doc["by_repo"]["api"]["facts"].get("static_unmeasured")
        self.static_floor = self.floor["static"]["state"] == "pass"

    def floor_names(self, rel):
        return [t for t in FLOOR if rel in str(self.floor[t].get("reason"))]


def green(tag, r):
    """every read is green, whole verbs, not only the reason that interests the case"""
    p = []
    if not r.seal:
        p.append("%s: check-terminado is red: %s" % (tag, r.seal_text[-260:]))
    if not r.merge:
        p.append("%s: pr-gate is red: %s" % (tag, " / ".join(r.missing)[:260]))
    if not r.static or not r.static_floor:
        p.append("%s: static current in readiness %s, in the floor %s" % (tag, r.static, r.static_floor))
    return p


def red(tag, r, rel):
    """every read is red AND names the path"""
    p = []
    if r.seal or rel not in r.seal_text or "predates a code change" not in r.seal_text:
        p.append("%s: check-terminado %s does not name %s as a change: %s" % (tag, "green" if r.seal else "red", rel, r.seal_text[-260:]))
    if r.merge or not any(rel in x for x in r.anchor):
        p.append("%s: the anchor of pr-gate does not name %s: %s" % (tag, rel, (r.anchor or r.missing)[:2]))
    if r.static or r.static_floor:
        p.append("%s: static current in readiness %s, in the floor %s" % (tag, r.static, r.static_floor))
    return p


READS = []                 # (tag, Read) of every scenario of AC-OC-01..04: AC-OC-05 asks them all
_T = {}


def template(name):
    return copy(_T[name])


def build(name):
    """the states a pass can see; each is built once, with its passes logged and nothing committed after them"""
    f = project(sub="svc" if name in ("sub", "link-sub") else "", tiers=TIERS if name == "link-sub" else None)
    if name == "new":
        write(f.p(NEWF), "n" + NL)
    elif name == "removed":                         # seen by the pass: GONE leaves git and stays on disk (an ignore rule hides it), GONE2 is deleted, GONE3 only from disk
        git(f.d, "rm", "-q", "--cached", f.g(GONE))
        git(f.d, "rm", "-q", f.g(GONE2))
        os.remove(f.p(GONE3))
    elif name == "staged":
        write(f.p(STAGED), "s" + NL)
        git(f.d, "add", "-f", f.g(STAGED))
    elif name == "renamed":                         # git names both halves in one line: `R  data.cov -> staged.cov`
        write(f.p(STAGED), "d" + NL)
        git(f.d, "rm", "-q", "--cached", f.g("data.cov"))
        git(f.d, "rm", "-q", "--cached", f.g("data.dat"))
        git(f.d, "add", "-f", f.g(STAGED))
        if "R  data." not in git(f.d, "status", "--porcelain"):
            raise RuntimeError("the fixture is no rename: " + git(f.d, "status", "--porcelain"))
    elif name in ("link", "link-sub"):              # `lib` is a repo of its own (a gitlink, what a submodule is) and the pass sees its pointer moved
        sub = f.p("lib")
        os.makedirs(sub)
        git(sub, "init", "-q")
        step(sub, "one")
        git(f.d, "add", f.g("lib"))
        git(f.d, "commit", "-qm", "link")
        step(sub, "two")
        if git(f.d, "status", "--porcelain", "--", f.g("lib")) != " M %s" % f.g("lib") + NL:
            raise RuntimeError("the fixture has no moved pointer: " + git(f.d, "status", "--porcelain"))
    passes(f)
    return f


def step(sub, text):
    """one more commit in the repo at `sub`"""
    write(os.path.join(sub, "x.txt"), text + NL)
    git(sub, "add", "-A")
    git(sub, "commit", "-qm", text)


def look(tag, f, want, rel=None, both=True, clone_want=None):
    """read the work tree and (`both`) a clean clone; `want` / `clone_want`: True = green, False = red naming `rel`"""
    p = []
    places = [("work", f, want)] + ([("clone", clone(f), want if clone_want is None else clone_want)] if both else [])
    for place, g, w in places:
        r = Read(g)
        t = "%s [%s]" % (tag, place)
        READS.append((t, r))
        p += green(t, r) if w else red(t, r, rel)
    return p


# --- AC-OC-01: after a recorded release bump nothing asks for another review ----------------------------------------------------
def sc_bump(name):
    """tooth-merge-gate-red-after-release, tooth-static-stale-after-release"""
    f = template(name)
    bump(f)
    released(f)
    p = look("bump/%s" % name, f, True)
    ph = q(f.d, "phase", "--repo", "api", "--require", "pr-ready")
    if ph.returncode != 0 or "saw a different source" in ph.stdout:
        p.append("phase --require pr-ready rc=%s %s" % (ph.returncode, ph.stdout[-200:]))
    return p


# --- AC-OC-02: a new file read while untracked, then committed as it was read ---------------------------------------------------
def sc_new():
    """tooth-merge-gate-red-after-new-file"""
    f = template("new")
    commit(f)
    p = look("new file committed", f, True)
    g = template("new")                             # the guard: other bytes than the pass read are a change
    write(g.p(NEWF), "other" + NL)
    commit(g)
    return p + look("new file committed with other bytes", g, False, NEWF, both=False)


# --- AC-OC-03: what must never pass ---------------------------------------------------------------------------------------------
def sc_edit():
    f = template("base")
    write(f.p("a.py"), "v = 1" + NL)
    commit(f)
    return look("(1) edit alone", f, False, "a.py")


def sc_edit_bump():
    f = template("base")
    write(f.p("a.py"), "v = 1" + NL)
    bump(f)
    released(f)
    return look("(1) edit and bump", f, False, "a.py", both=False)


def sc_edit_in_manifest():
    """tooth-edit-excused-as-bump: the edit sits in the very file the ritual then rewrites and records"""
    f = template("base")
    bump(f, pkg=dict(PKG, scripts={"t": "y"}))
    released(f)
    return look("(1) edit inside the bumped file", f, False, "package.json")


def sc_left(rel, keep, done=True):
    """tooth-removal-after-pass-unnoticed"""
    f = template("base")
    commit(f, "evidence")
    git(f.d, "rm", "-q", *((["--cached"] if keep else []) + [f.g(rel)]))
    if done:
        git(f.d, "commit", "-qm", "untrack")
    return look("(2) %s left git, copy %s, %s" % (rel, "kept" if keep else "gone", "committed" if done else "staged"), f, False, rel, both=done)


def sc_left_version():
    """a bump excuses a version value, never that the file left git: the copy on disk holds exactly the recorded bytes"""
    f = template("base")
    bump(f)
    released(f)
    git(f.d, "rm", "-q", "--cached", "VERSION")
    git(f.d, "commit", "-qm", "untrack")
    test_run(f)
    return look("(2) a recorded version file left git", f, False, "VERSION", both=False)


def sc_left_sub():
    f = template("sub")
    commit(f, "evidence")
    git(f.d, "rm", "-q", "--cached", f.g("data.cov"))
    git(f.d, "commit", "-qm", "untrack")
    return look("(2) data.cov left git in a subdirectory repo", f, False, "data.cov")


def sc_staged_left():
    """tooth-staged-file-left-git: in no commit, in the index at the pass, out of it now"""
    f = template("staged")
    git(f.d, "rm", "-q", "--cached", f.g(STAGED))
    commit(f, "evidence")
    return look("(2) staged at the pass, out of the index", f, False, STAGED)


def sc_staged_kept():
    f = template("staged")
    commit(f)
    return look("staged at the pass, committed as it was", f, True)


def sc_renamed():
    """both halves of a staged rename are marks: the old name came back, the new name left"""
    f = template("renamed")
    old = re.search(r"R  (data\.\w+) -> ", git(f.d, "status", "--porcelain")).group(1)
    g = template("renamed")
    git(f.d, "add", "-f", f.g(old))
    git(f.d, "commit", "-qm", "back")
    git(g.d, "rm", "-q", "--cached", g.g(STAGED))
    return (look("(3) the old name of a rename came back", f, False, old, both=False)
            + look("(2) the new name of a rename left the index", g, False, STAGED, both=False))


def sc_came_back(after_commit):
    """tooth-seen-removal-came-back"""
    f = template("removed")
    if after_commit:
        commit(f, "evidence")
    git(f.d, "add", "-f", f.g(GONE))
    commit(f, "back")
    return look("(3) came back %s" % ("after the removal was committed" if after_commit else "before it was committed"), f, False, GONE, both=after_commit)


def sc_unrecorded():
    """tooth-bump-path-not-recorded"""
    f = template("base")
    write(f.p("other.json"), js({"version": "1.0.1"}))
    bump(f)
    released(f)
    return look("(4) a path no record names", f, False, "other.json")


def sc_other_bytes():
    """tooth-bump-path-other-bytes: only a version value, in a recorded path, and not the value the ritual wrote"""
    f = template("base")
    bump(f)
    write(f.p("VERSION"), "1.0.2" + NL)
    released(f)
    return look("(4) a recorded path with other bytes", f, False, "VERSION")


def merge_gate(tag, f, rel=None):
    """the merge gate alone, through `pr-gate` and `phase`: red naming `rel`, or green (None). The floor reads what is no regular file on disk as
    "deleted" whatever it holds, so the seal and the static run do not see these changes (a recorded limit of ADR-083, as in 2.29.0)"""
    r = Read(f)
    ph = q(f.d, "phase", "--repo", "api", "--require", "pr-ready")
    if rel is None:
        return [] if r.merge and ph.returncode == 0 else ["%s: the merge gate is red: %s / phase rc=%s" % (tag, " / ".join(r.missing)[:260], ph.returncode)]
    if r.merge or ph.returncode == 0 or not any(rel in x for x in r.anchor):
        return ["%s: the merge gate does not name %s: pr-gate %s %s, phase rc=%s" % (tag, rel, "green" if r.merge else "red", (r.anchor or r.missing)[:2], ph.returncode)]
    return []


def sc_link(name):
    """the pass stamped the moved pointer "deleted"; the pointer moves again and is committed"""
    f = template(name)
    p = merge_gate("the pointer as the pass saw it", f)
    step(f.p("lib"), "three")
    commit(f)
    p += merge_gate("a pointer moved after the pass", f, "lib")
    passes(f)
    return p + merge_gate("the moved pointer, reviewed", f)


def sc_link_added():
    """the pass never saw the link: the floor reads it as "deleted" then and "deleted" now"""
    f = template("base")
    sub = f.p("lib")
    os.makedirs(sub)
    git(sub, "init", "-q")
    step(sub, "one")
    commit(f)
    return merge_gate("a link added after the pass", f, "lib")


def sc_hidden_deletion():
    """GONE3 was deleted from disk only when the pass looked. `skip-worktree` then hides from git that it is gone"""
    f = template("removed")
    p = merge_gate("deleted on disk at the pass, untouched", f)
    git(f.d, "update-index", "--skip-worktree", f.g(GONE3))
    p += merge_gate("a deletion hidden after the pass", f, GONE3)
    g = template("removed")
    commit(g, "evidence")
    return p + look("deleted on disk at the pass, then committed", g, True, both=False)


# --- AC-OC-04: a removal the pass saw is a removal ------------------------------------------------------------------------------
def sc_seen_removal():
    """tooth-today-clone-disagrees"""
    f = template("removed")
    p = []
    commit(f, "evidence")
    if not os.path.isfile(f.p(GONE)):
        p.append("the fixture lost its copy on disk")
    p += look("seen removal, copy on disk", f, True)
    os.remove(f.p(GONE))
    p += look("seen removal, copy deleted", f, True, both=False)
    write(f.p(GONE), "rewritten by a tool" + NL)            # ci-limit-ignored-copy-rewritten: the recorded limit
    return p + look("seen removal, copy rewritten", f, False, GONE, clone_want=True)


# --- AC-OC-06: SameTool never asks for a file the next review is not handed -----------------------------------------------------
def asked(f):
    """the files SameTool names now (it prints four and a count: the case keeps under that)"""
    out = set()
    for x in Read(f).same_tool:
        m = re.search(r"%s: (.*) changed after its clean review" % CR, x)
        out |= set(m.group(1).split(", ")) if m else {"unparsed: " + x}
    return out


def round_trip(tag, f, must):
    """after a change: what SameTool asks for, the scope the next review is handed, and that the review clears it"""
    p = []
    want = asked(f)
    if not must <= want:
        p.append("%s: SameTool asks for %s, not for %s" % (tag, sorted(want), sorted(must)))
    rec, n = rv_start(f, CR)
    if not want <= set(rec["scope"]):
        p.append("%s: SameTool asks for %s and the review is handed %s" % (tag, sorted(want), rec["scope"]))
    rv_log(f, CR, rec, n)
    left = asked(f)
    if left:
        p.append("%s: after the review SameTool still asks for %s" % (tag, sorted(left)))
    return p


def sc_scope(sub):
    f = project(sub=sub, tiers=TIERS)
    git(f.d, "rm", "-q", "--cached", f.g(GONE))
    test_run(f)
    ok(f.d, "static-run", "--repo", "api")
    rv(f, CR)
    commit(f, "evidence")
    tag = "scope in %s" % (sub or "the root")
    p = []
    write(f.p(NEWF), "n" + NL)                               # the floor counts it, the review's own comparison does not
    write(f.p("a.py"), "v = 2" + NL)
    p += round_trip(tag + ", a new file", f, {NEWF, "a.py"})
    write(os.path.join(f.p("docs"), "n.md"), "# prose" + NL)  # the review counts prose under review_tiers, the floor never does
    git(f.d, "add", "-A")
    p += round_trip(tag + ", prose", f, {"docs/n.md"})
    commit(f, "more")
    # the first clean pass saw the removal, the later ones never heard of the file: only the first asks for it
    write(f.p(GONE), "rewritten by a tool" + NL)
    p += round_trip(tag + ", a copy rewritten", f, {GONE})
    git(f.d, "rm", "-q", "--cached", f.g("data.cov"))
    p += round_trip(tag + ", a file out of git", f, {"data.cov"})
    return p


# --- AC-OC-07: a record without the marks answers as 2.29.0 did ------------------------------------------------------------------
def sc_old(tag, **kw):
    p = []
    f = template("base")
    unmark(f, **kw)
    commit(f, "evidence")
    git(f.d, "rm", "-q", "--cached", f.g("data.cov"))
    git(f.d, "commit", "-qm", "untrack")
    r = Read(f)                                              # the copy is on disk: the floor's content comparison finds the same bytes
    if r.merge or not any("data.cov" in x for x in r.anchor):
        p.append("%s: pr-gate is not red over a file removed from git after the pass: %s" % (tag, r.missing[:2]))
    if not r.seal:
        p.append("%s: check-terminado does not answer as 2.29.0 over the removal (it read the copy): %s" % (tag, r.seal_text[-200:]))
    if not r.static or not r.static_floor:
        p.append("%s: static after the removal: %s / %s" % (tag, r.static, r.static_floor))
    g = template("base")
    unmark(g, **kw)
    bump(g)
    released(g)
    r = Read(g)
    if not r.seal or r.merge or not r.anchor:
        p.append("%s: after a bump 2.29.0 is sealed and red in pr-gate; now sealed=%s merge=%s anchor=%s" % (tag, r.seal, r.merge, r.anchor[:1]))
    if r.static or not r.static_floor:
        p.append("%s: after a bump 2.29.0 reads the static run stale in readiness and current in the floor; now %s / %s" % (tag, r.static, r.static_floor))
    return p


def sc_broken_marks():
    """a hand-edited list of marks with an element that is no path is a record without marks, never a traceback"""
    p = []
    for keys in (("removed",), ("added",)):
        f = template("new")
        led = read_ledger(f.d)
        for rec in led.get("reviews", []) + led.get("static_runs", []) + led.get("test_runs", []):
            for k in keys:
                (rec.get("floor_tree") or {})[k] = [["a.py"], {"a": 1}]
        led.pop("integrity", None)
        write(os.path.join(f.d, "QA-LEDGER.json"), json.dumps(led, indent=2))
        commit(f, "evidence")
        for argv in (("check-terminado",), ("readiness", "--json"), ("pr-gate", "--cwd", f.d)):
            r = q(f.d, *argv)
            if r.returncode not in (0, 1) or "Traceback" in r.stdout:
                p.append("`%s` over a broken `%s`: rc=%s %s" % (argv[0], keys[0], r.returncode, r.stdout[-200:]))
        if not p and not Read(f).seal:                       # the floor compares by content alone, as for any record without marks
            p.append("a broken `%s` unsealed a tree that no record without marks unseals" % keys[0])
    return p


# --- AC-OC-05: the same answer wherever `readiness` is run from ----------------------------------------------------------------
def sc_relative_ledger():
    """a relative --ledger in another directory is the same ledger: never a path the comparison takes for changed code"""
    f = template("base")
    here = tmp("elsewhere")
    p = []
    for d, led in ((f.d, "QA-LEDGER.json"), (here, os.path.join(f.d, "QA-LEDGER.json")), (here, os.path.relpath(os.path.join(f.d, "QA-LEDGER.json"), here))):
        doc = json.loads(q(d, "readiness", "--ledger", led, "--json", "--verbose", merge=False).stdout)
        if doc["by_repo"]["api"]["facts"].get("static_unmeasured") or doc["completion"]["repos"]["api"]["floor"]["static"]["state"] != "pass":
            p.append("--ledger %s: static unmeasured %s, floor %s" % (led, doc["by_repo"]["api"]["facts"].get("static_unmeasured"),
                                                                       doc["completion"]["repos"]["api"]["floor"]["static"]))
    out = tmp("ev")                                          # `exec-view` reads the floor too, and never through the loader that names the ledger
    ok(here, "exec-view", "--ledger", led, "--out", out, "--junit", f.p("reports/junit.xml"), "--repo", "api")
    with io.open(os.path.join(out, "exec-status.json"), encoding="utf-8") as fh:
        row = json.load(fh)["rows"][0]
    if row["evidenceCurrent"] is not True:
        p.append("exec-view: evidenceCurrent %s, %s" % (row["evidenceCurrent"], row["evidenceReason"]))
    return p


# --- AC-OC-08: readiness says why a tree whose floor holds scores low -----------------------------------------------------------
LINE = "the score is not the seal"


def sc_line():
    p = []
    f = template("base")
    commit(f, "evidence")
    t = q(f.d, "readiness", merge=False)
    j = q(f.d, "readiness", "--json", merge=False)
    doc = json.loads(j.stdout)
    hit = [x for x in t.stdout.splitlines() if LINE in x]
    if doc["status"] == "READY" or len(hit) != 1 or "coverage" not in hit[0] or "static_gate" in hit[0] or "convergence" in hit[0]:
        p.append("floor holds, %s %s: the line reads %r (want one, naming coverage only)" % (doc["status"], doc["score"], hit))
    if t.returncode != 0 or j.returncode != 0:
        p.append("exit codes %s/%s" % (t.returncode, j.returncode))
    # the score is what the weighted dimensions make it, and the default payload carries no new key
    want = round(sum(x["contribution"] for x in doc["dimensions"].values()), 1)
    if abs(doc["score"] - want) > 0.2 or doc["cap_reason"] or "READINESS: %s/100" % doc["score"] not in t.stdout or LINE in j.stdout:
        p.append("score %s, dimensions %s, cap %r, text %r" % (doc["score"], want, doc["cap_reason"], t.stdout.splitlines()[:1]))
    write(f.p("a.py"), "v = 1" + NL)                        # the floor no longer holds
    if LINE in q(f.d, "readiness", merge=False).stdout:
        p.append("the line is printed while the floor does not hold")
    g = template("base")                                    # READY: coverage weighs nothing
    led = read_ledger(g.d)
    led["config"]["defaults"]["readiness_weights"]["coverage"] = 0
    led.pop("integrity", None)
    write(os.path.join(g.d, "QA-LEDGER.json"), json.dumps(led, indent=2))
    out = q(g.d, "readiness", merge=False).stdout
    if "READY" not in out.splitlines()[0] or "NOT READY" in out.splitlines()[0] or LINE in out:
        p.append("READY and the line: %r" % [x for x in out.splitlines() if LINE in x or "READINESS" in x])
    return p


# --- AC-OC-09: git launches -----------------------------------------------------------------------------------------------------
def traced(f, *argv):
    log = os.path.join(tmp("trace"), "t2.json")
    q(f.d, *argv, env=dict(ENV, GIT_TRACE2_EVENT=log))
    try:
        with io.open(log, encoding="utf-8", errors="replace") as fh:
            rows = fh.read().splitlines()
    except OSError:
        return -1, -1
    return (sum(1 for ln in rows if '"event":"version"' in ln), sum(1 for ln in rows if '"event":"cmd_name"' in ln and '"name":"ls-files"' in ln))


NUM = {}


def sc_git():
    """the ceilings of AC-QF-56 in the state that criterion measures (nothing committed after the passes): readiness 7, pr-gate 8, readiness
    over an edited tree 10; `converged` 7, the floor's reads being 3 more than 2.29.0 launches there. The other two states are held at what
    2.29.0 launches over them (its pr-gate stops red before the end of the last one; `converged` 3 more again): one more after a commit (the
    diff between the two commits), two when what the pass saw dirty was committed (the listing of the commit, for the old bytes)"""
    p = []

    def count(key, f, top, *argv):
        NUM[key], listings = traced(f, *argv)
        if not 0 < NUM[key] <= top:
            p.append("%s launched %d git processes (ceiling %d)" % (key, NUM[key], top))
        if listings != 1:
            p.append("%s launched `git ls-files` %d times (want 1)" % (key, listings))

    for name, extra, state in (("base", 0, "as AC-QF-56"), ("base", 1, "committed"), ("removed", 2, "marks, committed")):
        f = template(name)
        if extra:
            commit(f, "evidence")
        count("readiness, " + state, f, 7 + extra, "readiness", "--json")
        count("pr-gate, " + state, f, 8 + extra, "pr-gate", "--cwd", f.d)
        count("converged, " + state, f, 7 + extra, "converged", "--repo", "api")
        if not extra:                                       # its `readiness --cap-only` child does not compute the floor a second time
            count("check-terminado, " + state, f, 10, "check-terminado")
        write(f.p("a.py"), "v = 3" + NL)
        count("readiness over an edit, " + state, f, 10 + extra, "readiness", "--json")
    f = template("base")                                    # a second round over an edit, as the loop leaves it
    write(f.p("a.py"), "v = 2" + NL)
    commit(f, "the fix")
    passes(f)
    commit(f, "evidence")
    count("converged, two rounds", f, 11, "converged", "--repo", "api")
    many = []                                               # what a review is handed is computed with no git process per changed file
    for n in (2, 8):
        f = project(tiers=TIERS)
        passes(f)
        for i in range(n):
            write(f.p("m%d.py" % i), "v = %d" % i + NL)
        git(f.d, "add", "-A")
        commit(f, "more files")
        many.append(traced(f, "review-start", "--repo", "api", "--tool", CR, "--iteration", "2")[0])
        NUM["review-start, %d changed files" % n] = many[-1]
    if many[0] != many[1] or many[0] <= 0:
        p.append("review-start under tiers launches %d git processes for 2 changed files and %d for 8" % tuple(many))
    return p


# --- AC-OC-10: the model, its vacuity configs and its teeth ---------------------------------------------------------------------
def case10():
    """the static half: no Java here. The CI `models` job runs TLC over the `ci` tier, and it blocks the publish."""
    tool = os.path.join(root, "tools", "model-check.py")
    man_path = os.path.join(root, "docs", "one-code-change", "models", "models.json")
    if not os.path.isfile(tool) or not os.path.isfile(man_path):
        return None, "tools/model-check.py or the model manifest is not in this tree (an extracted kit): UNMEASURED"
    p = []
    r = subprocess.run([sys.executable, tool, "check", "--root", root, "--manifest", "docs/one-code-change/models/models.json"],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV)
    out = r.stdout.decode("utf-8", "replace")
    if r.returncode != 0 or "0 finding" not in out:
        p.append("model-check check rc=%s %s" % (r.returncode, out.strip()[-200:]))
    with io.open(man_path, encoding="utf-8") as fh:
        cfgs = dict((c["cfg"], c) for c in json.load(fh)["configs"])
    if cfgs.get("ci-shipped.cfg", {}).get("expect") != "no-error" or cfgs["ci-shipped.cfg"].get("tier") != "ci":
        p.append("ci-shipped.cfg is not a ci config that expects no error")
    for prop in ("NoUnseenChange", "OneAnswer", "CloneAgrees"):
        if not any(c.get("vacuity") and c["tier"] == "ci" and c["expect"] == "violated: " + prop for c in cfgs.values()):
            p.append("no vacuity config breaks %s" % prop)
    want = {"tooth-edit-excused-as-bump": "AC-OC-03", "tooth-removal-after-pass-unnoticed": "AC-OC-03", "tooth-staged-file-left-git": "AC-OC-03",
            "tooth-seen-removal-came-back": "AC-OC-03", "tooth-bump-path-other-bytes": "AC-OC-03", "tooth-bump-path-not-recorded": "AC-OC-03",
            "tooth-merge-gate-red-after-release": "AC-OC-01", "tooth-merge-gate-red-after-new-file": "AC-OC-02",
            "tooth-static-stale-after-release": "AC-OC-05", "tooth-today-three-answers": "AC-OC-05", "tooth-today-clone-disagrees": "AC-OC-04"}
    teeth = dict((k[:-4], c.get("replays")) for k, c in cfgs.items() if k.startswith("tooth-"))
    if teeth != dict((k, [v]) for k, v in want.items()):
        p.append("the teeth and what replays them moved: %r" % sorted(set(teeth) ^ set(want)))
    if any(not c["expect"].startswith("violated: ") or c["tier"] != "ci" for k, c in cfgs.items() if k.startswith("tooth-")):
        p.append("a tooth does not expect a violation in the ci tier")
    with io.open(os.path.join(root, ".github", "workflows", "smoke.yml"), encoding="utf-8") as fh:
        if "model-check.py run --tier ci" not in fh.read():
            p.append("the CI models job does not run the ci tier")
    return not p, "; ".join(p) or "the manifest checks, each property has a config that breaks it, 11 teeth replayed by the cases above"


SCENARIOS = [
    ("AC-OC-01", "bump", lambda: sc_bump("base")), ("AC-OC-01", "bump-sub", lambda: sc_bump("sub")),
    ("AC-OC-02", "new", sc_new),
    ("AC-OC-03", "edit", sc_edit), ("AC-OC-03", "edit-bump", sc_edit_bump), ("AC-OC-03", "edit-in-manifest", sc_edit_in_manifest),
    ("AC-OC-03", "left-ignored-kept", lambda: sc_left("data.cov", True)), ("AC-OC-03", "left-ignored-gone", lambda: sc_left("data.cov", False)),
    ("AC-OC-03", "left-seen-kept", lambda: sc_left("data.dat", True)), ("AC-OC-03", "left-seen-gone", lambda: sc_left("data.dat", False)),
    ("AC-OC-03", "left-staged-only", lambda: sc_left("data.cov", True, False)), ("AC-OC-03", "left-sub", sc_left_sub),
    ("AC-OC-03", "left-version", sc_left_version),
    ("AC-OC-03", "staged-left", sc_staged_left), ("AC-OC-03", "staged-kept", sc_staged_kept),
    ("AC-OC-03", "came-back", lambda: sc_came_back(True)), ("AC-OC-03", "came-back-uncommitted", lambda: sc_came_back(False)),
    ("AC-OC-03", "renamed", sc_renamed), ("AC-OC-03", "unrecorded", sc_unrecorded), ("AC-OC-03", "other-bytes", sc_other_bytes),
    ("AC-OC-03", "link", lambda: sc_link("link")), ("AC-OC-03", "link-sub", lambda: sc_link("link-sub")), ("AC-OC-03", "link-added", sc_link_added),
    ("AC-OC-03", "hidden-deletion", sc_hidden_deletion),
    ("AC-OC-04", "seen-removal", sc_seen_removal),
    ("AC-OC-06", "scope-root", lambda: sc_scope("")), ("AC-OC-06", "scope-sub", lambda: sc_scope("svc")),
    ("AC-OC-07", "no-marks", lambda: sc_old("no marks")), ("AC-OC-07", "no-removed", lambda: sc_old("no `removed`", keys=("removed",))),
    ("AC-OC-07", "no-added", lambda: sc_old("no `added`", keys=("added",))), ("AC-OC-07", "no-floor-tree", lambda: sc_old("no floor_tree", whole=True)),
    ("AC-OC-07", "broken-marks", sc_broken_marks), ("AC-OC-05", "relative-ledger", sc_relative_ledger),
    ("AC-OC-08", "line", sc_line), ("AC-OC-09", "git", sc_git)]
ONLY = [x for x in os.environ.get("T236_ONLY", "").split(",") if x]
found = {}


def run_one(fn):
    """[problems]: a case that raises is RED, never a silent pass"""
    t0 = time.time()
    try:
        return fn(), time.time() - t0
    except Exception as exc:
        import traceback
        return ["raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-260:].replace(NL, " | "))], time.time() - t0


# every case works over project copies of its own and only waits for child processes, so a few run at a time
with ThreadPoolExecutor(1 if os.environ.get("USCHA_JOBS") == "1" else min(4, os.cpu_count() or 1)) as pool:
    names = ("base", "new", "removed", "staged", "renamed", "sub", "link", "link-sub")
    for _n, _f in zip(names, pool.map(build, names)):
        _T[_n] = _f
    todo = [s for s in SCENARIOS if not ONLY or s[1] in ONLY]
    for (_ac, _name, _fn), (_p, _s) in zip(todo, pool.map(lambda s: run_one(s[2]), todo)):
        found.setdefault(_ac, []).append((_name, _p, _s))


def verdict(ac, good):
    rows = found.get(ac) or []
    bad_ = ["%s: %s" % (n, "; ".join(p)) for n, p, _s in rows if p]
    return (bool(rows) and not bad_), " ## ".join(bad_) or good


def case05():
    """tooth-static-stale-after-release, tooth-today-three-answers: the static run in readiness is current exactly when the floor says so, in every
    read of AC-OC-01..04, both answers seen, and wherever the ledger is named from"""
    off = ["%s: %s" % (n, "; ".join(p)) for n, p, _s in found.get("AC-OC-05") or [] if p]
    off += ["%s: readiness %s, floor %s" % (t, r.static, r.static_floor) for t, r in READS if r.static != r.static_floor]
    both = set(r.static_floor for _t, r in READS)
    return (not off and both == {True, False}), "; ".join(off) or "%d reads, the same answer in each" % len(READS)


# one literal res[...] assignment per criterion: the model manifest's replays name these ids (tools/model-check.py)
res["AC-OC-01"], why["AC-OC-01"] = verdict("AC-OC-01", "a recorded bump leaves pr-gate, phase and the seal green, in the work tree and in a clean clone")
res["AC-OC-02"], why["AC-OC-02"] = verdict("AC-OC-02", "a file read while untracked and committed unchanged is no change; other bytes are")
res["AC-OC-03"], why["AC-OC-03"] = verdict("AC-OC-03", "an edit, a file out of git, a removal undone and an unrecorded or other-bytes bump are red and named")
res["AC-OC-04"], why["AC-OC-04"] = verdict("AC-OC-04", "a seen removal answers the same with the copy, without it and in a clone; a rewritten copy is red here only")
res["AC-OC-05"], why["AC-OC-05"] = case05()
res["AC-OC-06"], why["AC-OC-06"] = verdict("AC-OC-06", "every file SameTool asks for is in the scope handed, and the review clears it")
res["AC-OC-07"], why["AC-OC-07"] = verdict("AC-OC-07", "records without the marks answer as 2.29.0, and a removal after the pass stays red in pr-gate")
res["AC-OC-08"], why["AC-OC-08"] = verdict("AC-OC-08", "the line is printed once, only with the floor held and the verdict not READY; score and exit code as before")
res["AC-OC-09"], why["AC-OC-09"] = verdict("AC-OC-09", "git launches within the ceilings")
why["AC-OC-09"] += " | " + ", ".join("%s=%d" % kv for kv in sorted(NUM.items()))
res["AC-OC-10"], why["AC-OC-10"] = case10()
st.rmtree_robust(OWN)
sidecar(kit, ".one-code-change-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k][:600] for k in sorted(bad)))
if os.environ.get("T236_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
    for k in sorted(found):
        for n, p, s in found[k]:
            print("   %s %-22s %5.1fs %s" % (k, n, s, "; ".join(p) or "ok"))
    print("   reads: " + " | ".join("%s seal=%s merge=%s static=%s/%s" % (t, r.seal, r.merge, r.static, r.static_floor) for t, r in READS))
