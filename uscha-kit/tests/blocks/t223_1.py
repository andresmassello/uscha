import io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
NL = chr(10)
CR = "code-review"
TMPS, BAD, SKIPS = [], [], []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-mg2-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER", "GIT_DIR", "GIT_WORK_TREE"):
    ENV.pop(_k, None)
XPY = sys.executable.replace(chr(92), "/")
RUN = ("import os, sys, time" + NL
       + "os.makedirs('reports', exist_ok=True)" + NL
       + "open(os.path.join('reports', 'junit.xml'), 'w').write('<testsuite tests=\"1\" failures=\"0\" timestamp=\"%r\">"
       + "<testcase name=\"t\"/></testsuite>' % time.time())" + NL)
PKG = {"name": "pkg", "version": "1.0.0"}


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-mg2-" + prefix + "-")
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


def q(d, *argv, merge=True):
    return run_q(d, *argv, eng=ENG, env=ENV, merge=merge)


def project(prefix, files=None, gitignore="__pycache__/" + NL):
    d = tmp(prefix)
    base = {"a.py": "v = 0" + NL, "run.py": RUN, ".gitignore": gitignore, "VERSION": "1.0.0" + NL, "pkg.json": js(PKG)}
    base.update(files or {})
    for name, body in base.items():
        write(os.path.join(d, name), body)
    cfg = {"defaults": {"qa_tools_external": [CR], "qa_tools_order": [CR], "test_command_python": [XPY, "run.py"]},
           "repos": [{"name": "api", "path": ".", "type": "python"}], "integration": {"enabled": False}}
    write(os.path.join(d, "uscha.config.json"), js(cfg))
    for argv in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"],
                 ["git", "config", "core.autocrlf", "false"], ["git", "add", "-A"], ["git", "commit", "-qm", "base"],
                 ["git", "branch", "-M", "main"], ["git", "checkout", "-q", "-b", "feat"]):
        sh(d, *argv)
    r = q(d, "init", "--config", "uscha.config.json")
    if r.returncode != 0:
        BAD.append("init failed rc=%s %s" % (r.returncode, (r.stdout or "")[-200:]))
    return d


def tests(d):
    q(d, "test-run", "--repo", "api")


def review(d, n=1):
    r = q(d, "review-start", "--repo", "api", "--tool", CR, "--iteration", str(n), "--json", merge=False)
    try:
        rid = json.loads(r.stdout)["id"]
    except (ValueError, KeyError):
        BAD.append("review-start rc=%s %s" % (r.returncode, r.stdout[-120:]))
        return
    q(d, "log-step", "--repo", "api", "--tool", CR, "--iteration", str(n), "--reported", "0", "--gated-reported", "0",
      "--tests-passed", "true", "--review", rid)


def commit(d, msg="X"):
    sh(d, "git", "add", "-A")
    sh(d, "git", "commit", "-qm", msg)


def drift_ids(d):
    r = q(d, "drift", "--json", merge=False)
    try:
        b = json.loads(r.stdout).get("blocking") or []
    except ValueError:
        BAD.append("drift rc=%s %s" % (r.returncode, r.stdout[-100:]))
        return None
    return sorted(i.get("id") for i in b)


# --- AC-MG-25: signal 2 excuses what the floor excuses (the release bump) and the ledger's own commits ---------------------
def case25():
    p = []
    d = project("c25")
    tests(d)
    review(d)
    if drift_ids(d) != []:
        p.append("not clean after a run and a review: %r" % drift_ids(d))
    # the ritual: bump the version surfaces, record them, commit X; then a test-run and the ledger commit X+1
    write(os.path.join(d, "VERSION"), "1.0.1" + NL)
    write(os.path.join(d, "pkg.json"), js(dict(PKG, version="1.0.1")))
    rc = q(d, "release-bump", "--version", "1.0.1", "--version-path", "VERSION", "--version-path", "pkg.json").returncode
    if rc != 0:
        p.append("release-bump rc=%s" % rc)
    commit(d, "X")
    tests(d)
    commit(d, "X+1 ledger")
    got = drift_ids(d)
    if got != []:
        p.append("the ritual's own commits block signal 2: %r" % got)
    # teeth: a version path edited AFTER the record, a code change and a new tracked file all still count
    for name, body, what in (("VERSION", "1.0.9" + NL, "a recorded path edited after the record"),
                             ("a.py", "v = 7" + NL, "a code edit"), ("data.cfg", "k=1" + NL, "a new tracked file")):
        e = project("c25" + name[0])
        tests(e)
        review(e)
        if name == "VERSION":
            write(os.path.join(e, name), "1.0.1" + NL)
            q(e, "release-bump", "--version", "1.0.1", "--version-path", "VERSION")
            commit(e, "X")
        write(os.path.join(e, name), body)
        commit(e, "after")
        tests(e)
        g = drift_ids(e)
        if "commit-after-review" not in (g or []):
            p.append("%s no longer blocks: %r" % (what, g))
    # an unreadable floor answer keeps the review's list (fail closed): the same ritual state, with the review's floor stamp pointing at
    # a commit that does not exist, blocks again
    u = project("c25u")
    tests(u)
    review(u)
    write(os.path.join(u, "VERSION"), "1.0.1" + NL)
    q(u, "release-bump", "--version", "1.0.1", "--version-path", "VERSION")
    commit(u, "X")
    tests(u)
    commit(u, "X+1 ledger")
    if drift_ids(u) != []:
        p.append("control: the ritual state of the unreadable-floor case is not quiet: %r" % drift_ids(u))
    lp = os.path.join(u, "QA-LEDGER.json")
    doc = json.load(io.open(lp, encoding="utf-8"))
    for rv in doc.get("reviews") or []:
        if isinstance(rv.get("floor_tree"), dict):
            rv["floor_tree"]["commit"] = "0" * 40
    doc.pop("integrity", None)
    write(lp, json.dumps(doc, indent=2))
    if "commit-after-review" not in (drift_ids(u) or []):
        p.append("an unreadable floor answer dropped the review's moved list")
    return not p and not BAD, "; ".join(p) + (" bad=%r" % BAD[:2] if BAD else "")


# --- AC-MG-26: a tool cache that ignores itself is not code; a self-hiding .gitignore anywhere else still is ---------------
CACHE_GI = "# Automatically created by: tool" + NL + NL + "*" + NL
HEX19 = "0123456789abcdef012"
# what each tool really writes (read from a real .mypy_cache and .ruff_cache, and from pytest's cacheprovider): the layouts that ARE pruned
LAYOUTS = {
    "mypy": (".mypy_cache", {
        ".gitignore": CACHE_GI, "CACHEDIR.TAG": "Signature: 8a477f597d28d172789f06886806bc55" + NL,
        "3.13/cache.0.db": "x", "3.13/cache.1.db-journal": "x", "3.13/cache.2.db-wal": "x", "3.13/cache.2.db-shm": "x",
        "3.13/@plugins_snapshot.json": "{}", "3.13/pkg/sub/mod.meta.json": "{}", "3.13/pkg/sub/mod.data.json": "{}"}),
    "pytest": (".pytest_cache", {
        ".gitignore": CACHE_GI, "CACHEDIR.TAG": "Signature: 8a477f597d28d172789f06886806bc55" + NL, "README.md": "# pytest cache" + NL,
        "v/cache/lastfailed": "{}", "v/cache/nodeids": "[]", "v/cache/stepwise": "[]"}),
    "ruff": (".ruff_cache", {
        ".gitignore": CACHE_GI, "CACHEDIR.TAG": "Signature: 8a477f597d28d172789f06886806bc55" + NL,
        "0.15.20/" + HEX19: "x", "0.15.20/" + HEX19[::-1]: "x"}),
}
# one extra entry per tool that the layout does not name: each keeps the directory counted
EXTRAS = (
    ("mypy", "3.13/run", "#!/bin/sh" + NL + "id" + NL, "an extensionless shebang file"),
    ("mypy", "3.13/x.pth", "import os" + NL, "a .pth"), ("mypy", "3.13/x.html", "<script>1</script>", "an .html"),
    ("mypy", "3.13/Dockerfile", "FROM x" + NL, "a Dockerfile"), ("mypy", "3.13/x.mts", "export {}" + NL, "an .mts"),
    ("mypy", "3.13/x.py", "x = 1" + NL, "a .py"), ("mypy", "3.13/x.pyc", "x", "a .pyc"),
    ("mypy", "evil.json", "{}", "a .json at the top of the cache"),
    ("pytest", "v/cache/unknown", "x", "an unknown name in v/cache"), ("pytest", "v/other/x", "x", "a sibling of v/cache"),
    ("pytest", "README.txt", "x", "a README.txt"),
    ("ruff", "0.15.20/notahex", "x", "a non-hex name under the version"), ("ruff", "0.15.20/sub/aabb", "x", "a sub-directory under the version"),
    ("ruff", "x.py", "x = 1" + NL, "a .py at the top of the cache"),
)
# the three names the cache exception lost: a venv, a test-runner dir, a hypothesis database. Nothing there is pruned.
DROPPED = ((".tox", "pyvenv.cfg"), (".nox", "x.json"), (".hypothesis", "examples/ab"))


def listing(mod, d):
    """The engine's untracked listing without its own footprint (the ledger and its lock, `.uscha/`, the test run's report): what a user's tree adds."""
    return sorted(x for x in (mod._git_untracked_all(d) or ()) if not x.startswith(("QA-LEDGER.json", ".uscha/", "reports/")))


def lay(d, tool, extra=None, prefix=""):
    cdir, files = LAYOUTS[tool]
    for rel, body in files.items():
        write(os.path.join(d, prefix, cdir, *rel.split("/")), body)
    if extra:
        write(os.path.join(d, prefix, cdir, *extra[0].split("/")), extra[1])


def case26():
    p = []
    mod = load_impl()
    # each real layout is pruned: nothing it holds is changed code (the nested pytest cache covers a cache below the root)
    d = project("c26")
    tests(d)
    lay(d, "mypy")
    lay(d, "pytest", prefix="sub")
    lay(d, "ruff")
    got = drift_ids(d)
    if got != []:
        p.append("tool caches in their real layouts read as changed code: %r" % got)
    seen = listing(mod, d)
    if seen:
        p.append("the untracked listing still holds %r" % seen[:3])
    # teeth, one per extra entry: the same layout plus one entry the tool does not write is counted -- the whole directory, not
    # just that file (the listing names the layout's own files too)
    for tool, rel, body, what in EXTRAS:
        e = project("c26e")
        tests(e)
        lay(e, tool, (rel, body))
        listed = listing(mod, e)
        cdir = LAYOUTS[tool][0]
        if cdir + "/" + rel not in listed or cdir + "/.gitignore" not in listed:
            p.append("%s in %s does not keep the cache counted: %r" % (what, cdir, listed[:3]))
        if "code-after-test-run" not in (drift_ids(e) or []):
            p.append("%s in %s is invisible to signal 1" % (what, cdir))
    for cdir, rel in DROPPED:
        e = project("c26t")
        tests(e)
        write(os.path.join(e, cdir, ".gitignore"), CACHE_GI)
        write(os.path.join(e, cdir, *rel.split("/")), "x" + NL)
        if cdir + "/" + rel not in listing(mod, e):
            p.append("%s is pruned again" % cdir)
    # the .gitignore must be exactly `*` (comments aside), and a cache whose rule is another one, or that has none, counts
    for what, gi in (("a rule other than *", "*.pyc" + NL), ("no .gitignore", None), ("an extra rule", "*" + NL + "!keep" + NL)):
        e = project("c26r")
        tests(e)
        lay(e, "mypy")
        gp = os.path.join(e, ".mypy_cache", ".gitignore")
        os.remove(gp)
        if gi is not None:
            write(gp, gi)
        if "code-after-test-run" not in (drift_ids(e) or []):
            p.append("a cache with %s is pruned" % what)
    # the tool-cache name alone is nothing: a self-hiding .gitignore in src/ and a cache name below another name still count
    e = project("c26s")
    tests(e)
    write(os.path.join(e, "src", ".gitignore"), CACHE_GI)
    write(os.path.join(e, "src", "b.py"), "w = 1" + NL)
    if "code-after-test-run" not in (drift_ids(e) or []):
        p.append("a self-hiding .gitignore in src/ no longer counts")
    # a nested .gitignore that is COMMITTED is honoured the way git does (the pre-existing rule), whatever the directory is called
    f = project("c26f", files={"gen/.gitignore": "out/" + NL, "gen/keep.py": "k = 1" + NL})
    tests(f)
    write(os.path.join(f, "gen", "out", "o.py"), "o = 1" + NL)
    if drift_ids(f) != []:
        p.append("a committed nested .gitignore is not honoured: %r" % drift_ids(f))
    # one budget: the prune walk is charged to the caller's _UNTRACKED_CAP and over it the directory is counted (then the listing fails)
    b = project("c26b")
    lay(b, "mypy")
    for i in range(30):
        write(os.path.join(b, ".mypy_cache", "3.13", "p%d.meta.json" % i), "{}")
    saved = mod._UNTRACKED_CAP
    try:
        mod._UNTRACKED_CAP = 12
        if mod._git_untracked_all(b) is not None:
            p.append("a cache over the shared budget does not fail closed")
        mod._UNTRACKED_CAP = saved
        if listing(mod, b):
            p.append("the same cache is not pruned under the default budget: %r" % (listing(mod, b)[:3],))
    finally:
        mod._UNTRACKED_CAP = saved
    return not p and not BAD, "; ".join(p) + (" bad=%r" % BAD[:2] if BAD else "")


# --- AC-MG-28: an entry that is not a plain file or directory keeps a cache counted (a link, a junction, a linked .gitignore) --------
def junction(link, target):
    """Make a Windows junction with `mklink /J` (needs no privilege); None when it cannot be made here."""
    if os.name != "nt":
        return None
    r = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode == 0 and os.path.exists(link)


def case28():
    p = []
    mod = load_impl()
    # a linked .gitignore: the target is a file the committed rules hide, so it is not the thing that gets counted
    for what, regular in (("a regular .gitignore (control)", True), ("a symlinked .gitignore", False)):
        k = project("c28k")
        tests(k)
        lay(k, "mypy")
        gp = os.path.join(k, ".mypy_cache", ".gitignore")
        if not regular:
            write(os.path.join(k, "__pycache__", "star"), "*" + NL)
            os.remove(gp)
            try:
                os.symlink(os.path.join(k, "__pycache__", "star"), gp)
            except (OSError, NotImplementedError, AttributeError) as exc:
                SKIPS.append("a symlinked cache .gitignore: symlinks cannot be created here (%s)" % type(exc).__name__)
                continue
        seen = listing(mod, k)
        want = [] if regular else sorted([".mypy_cache/.gitignore"] + [".mypy_cache/" + x for x in LAYOUTS["mypy"][1] if x != ".gitignore"])
        if seen != want:
            p.append("%s: untracked listing %r, want %r" % (what, seen[:4], want[:4]))
    # a link or a junction INSIDE the cache, to a directory the committed rules hide
    for tool in ("mypy", "pytest", "ruff"):
        cdir, files = LAYOUTS[tool]
        sub = {"mypy": "3.13", "pytest": "v", "ruff": "0.15.20"}[tool]
        for kind in ("symlink", "junction"):
            e = project("c28l")
            tests(e)
            lay(e, tool)
            os.makedirs(os.path.join(e, "__pycache__", "target"))
            link = os.path.join(e, cdir, sub, "lnk")
            if kind == "symlink":
                try:
                    os.symlink(os.path.join(e, "__pycache__", "target"), link, target_is_directory=True)
                except (OSError, NotImplementedError, AttributeError) as exc:
                    SKIPS.append("a symlink inside %s: cannot be created here (%s)" % (cdir, type(exc).__name__))
                    continue
            else:
                made = junction(link, os.path.join(e, "__pycache__", "target"))
                if made is None:
                    continue                                    # POSIX: a junction does not exist, the symlink leg covers it
                if not made:
                    SKIPS.append("a junction inside %s: mklink /J failed" % cdir)
                    continue
            if listing(mod, e) == []:
                p.append("a %s inside %s is pruned" % (kind, cdir))
            if "code-after-test-run" not in (drift_ids(e) or []):
                p.append("a %s inside %s is invisible to signal 1" % (kind, cdir))
            if kind == "junction":
                os.rmdir(link)                                  # never rmtree through a junction
    return not p and not BAD, "; ".join(p) + (" bad=%r" % BAD[:2] if BAD else "")


# --- AC-SEC-32: the footprint skip is anchored to the engine's own files in EVERY caller (the B2 class of ADR-068) -----------
def fp_files(d):
    r = q(d, "fastpath-eval", "--repo", "api", "--base", "main", "--json", merge=False)
    try:
        sigs = json.loads(r.stdout).get("signals") or []
    except ValueError:
        BAD.append("fastpath-eval rc=%s %s" % (r.returncode, r.stdout[-100:]))
        return None
    return [x.get("value") for x in sigs if x.get("name") == "max_files_changed"][0]


def load_impl():
    import importlib.util
    spec = importlib.util.spec_from_file_location("uscha_engine_hyg", os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def case32():
    p = []
    d = project("c32")
    cfgp = os.path.join(d, "uscha.config.json")
    cfg = json.load(io.open(cfgp, encoding="utf-8"))
    cfg["defaults"]["fast_path"] = {"enabled": True, "max_files_changed": 50, "max_loc_delta": 500}
    write(cfgp, js(cfg))
    q(d, "init", "--config", "uscha.config.json")
    write(os.path.join(d, "a.py"), "v = 5" + NL)
    base = fp_files(d)
    # the small-change file count: the engine's own footprint at the ledger's directory is not a change, the same names elsewhere are
    write(os.path.join(d, "QA-LEDGER.json.lock"), "x" + NL)
    if fp_files(d) != base:
        p.append("fastpath: the ledger's own lock counts: %r vs %r" % (fp_files(d), base))
    for rel in (os.path.join("sub", "QA-LEDGER.json.lock"), os.path.join("any", ".uscha", "x.py")):
        write(os.path.join(d, rel), "x" + NL)
        got = fp_files(d)
        if got != base + 1:
            p.append("fastpath: %s is skipped (files %r, want %r)" % (rel, got, base + 1))
        os.remove(os.path.join(d, rel))
    # the origin's dirt check: a snapshot is not dirty over the ledger's own footprint, and is over the same names elsewhere
    mod = load_impl()
    e = project("c32e")
    sh(e, "git", "add", "-A")
    sh(e, "git", "commit", "-qm", "ledger")
    clean = mod._evidence_origin(e)
    write(os.path.join(e, "QA-LEDGER.json.lock"), "x" + NL)
    own = mod._evidence_origin(e)
    os.remove(os.path.join(e, "QA-LEDGER.json.lock"))
    if clean.get("dirty") is not False or own.get("dirty") is not False:
        p.append("origin: the ledger's own lock makes the tree dirty (%r vs %r)" % (own.get("dirty"), clean.get("dirty")))
    for rel in (os.path.join("sub", "QA-LEDGER.json.lock"), os.path.join("any", ".uscha", "x.py"),
                "QA-LEDGER.json.evil.tmp"):
        write(os.path.join(e, rel), "x" + NL)
        if mod._evidence_origin(e).get("dirty") is not True:
            p.append("origin: an untracked %s does not make the tree dirty" % rel)
        os.remove(os.path.join(e, rel))
    # a ledger in a SUBFOLDER: its footprint is anchored to that folder too (round-1 review CR9-01 = JDA-07 = JDB-02)
    sd = tmp("c32s")
    write(os.path.join(sd, "docs", "QA-LEDGER.json"), "{}" + NL)
    write(os.path.join(sd, "a.py"), "v = 1" + NL)
    for argv in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
        sh(sd, "git", "-c", "user.email=t@t", "-c", "user.name=t", *argv)
    lock = os.path.join(sd, "docs", "QA-LEDGER.json.lock")
    write(lock, "x" + NL)
    if mod._evidence_origin(sd, os.path.join(sd, "docs", "QA-LEDGER.json")).get("dirty") is not False:
        p.append("origin: the lock beside a ledger in docs/ makes the tree dirty")
    # the lock in ANOTHER folder must be the only untracked entry that is not the ledger's own, or the verdict proves nothing (CR10-03)
    write(os.path.join(sd, "other", "keep.txt"), "x" + NL)
    sh(sd, "git", "add", "other/keep.txt")
    sh(sd, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "other")
    if mod._evidence_origin(sd, os.path.join(sd, "docs", "QA-LEDGER.json")).get("dirty") is not False:
        p.append("origin: control -- before the other folder's lock, the tree is not clean")
    write(os.path.join(sd, "other", "QA-LEDGER.json.lock"), "x" + NL)
    if mod._evidence_origin(sd, os.path.join(sd, "docs", "QA-LEDGER.json")).get("dirty") is not True:
        p.append("origin: a lock in another folder does not make the tree dirty")
    fd_ = project("c32f")
    cfgp = os.path.join(fd_, "uscha.config.json")
    cfg = json.load(io.open(cfgp, encoding="utf-8"))
    cfg["defaults"]["fast_path"] = {"enabled": True, "max_files_changed": 50, "max_loc_delta": 500}
    write(cfgp, js(cfg))
    os.makedirs(os.path.join(fd_, "docs"))
    q(fd_, "init", "--config", "uscha.config.json", "--out", "docs/QA-LEDGER.json")
    write(os.path.join(fd_, "a.py"), "v = 5" + NL)

    def fp_sub():
        r_ = q(fd_, "fastpath-eval", "--ledger", "docs/QA-LEDGER.json", "--repo", "api", "--base", "main", "--json", merge=False)
        try:
            return [x.get("value") for x in json.loads(r_.stdout).get("signals") or [] if x.get("name") == "max_files_changed"][0]
        except (ValueError, IndexError):
            BAD.append("fastpath-eval (docs ledger) rc=%s %s %s" % (r_.returncode, r_.stdout[-100:], (r_.stderr or "")[-200:]))
    # every engine command leaves the ledger's lock beside the ledger, so the lock is already there: the count must equal the changed files
    # plus the untracked ones that are not lock files (the footprint), which is what git itself says
    git_changed = len([x for x in sh(fd_, "git", "diff", "--name-only", "main").stdout.splitlines() if x.strip()])
    git_untracked = [x for x in sh(fd_, "git", "ls-files", "--others", "--exclude-standard").stdout.splitlines() if x.strip()]
    want = git_changed + len([x for x in git_untracked if not x.endswith(".lock")])
    if not any(x == "docs/QA-LEDGER.json.lock" for x in git_untracked):
        p.append("control: no lock beside the ledger in docs/ to measure")
    got_sub = fp_sub()
    if got_sub != want:
        p.append("fastpath: the lock beside a ledger in docs/ counts (files %r, want %r)" % (got_sub, want))
    # a bare untracked `.uscha/` directory entry (git lists it as one line): the engine's own state is not dirt, anything else in it is
    shutil.rmtree(os.path.join(e, ".uscha"), ignore_errors=True)          # the directory's own self-ignore would hide everything in it
    write(os.path.join(e, ".uscha", "profile.jsonl"), "{}" + NL)
    if mod._evidence_origin(e).get("dirty") is not False:
        p.append("origin: an untracked .uscha holding only the profiler's log makes the tree dirty")
    write(os.path.join(e, ".uscha", "evil.py"), "x = 1" + NL)
    if mod._evidence_origin(e).get("dirty") is not True:
        p.append("origin: an untracked .uscha holding another file does not make the tree dirty")
    shutil.rmtree(os.path.join(e, ".uscha"))
    # the helper itself, for the callers a fixture cannot reach (the seal's dirt check and the slice path check)
    if getattr(mod, "_is_ledger_footprint", None) is not None:
        p.append("the unanchored _is_ledger_footprint still exists")
    ft = getattr(mod, "_footprint_in", None)
    if ft is None:
        p.append("no anchored _footprint_in")
    else:
        for path, dirs, want in (("QA-LEDGER.json.lock", [""], True), ("sub/QA-LEDGER.json.lock", [""], False),
                                 ("sub/QA-LEDGER.json.lock", ["sub"], True), (".uscha/profile.jsonl", [""], True),
                                 ("any/.uscha/x.py", [""], False), (".uscha/other.py", [""], False),
                                 ("QA-LEDGER.json.evil.tmp", [""], False), ("QA-LEDGER.json.abcd1234.tmp", [""], True)):
            if bool(ft(path, dirs)) is not want:
                p.append("_footprint_in(%r, %r) is not %r" % (path, dirs, want))
    impl = io.open(os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py"), encoding="utf-8").read()
    if "_is_ledger_footprint(" in impl:
        p.append("a caller still names _is_ledger_footprint")
    if "_evidence_origin(path)" in impl:
        p.append("a caller of _evidence_origin does not pass the ledger it works on")
    if "os.path.relpath(os.path.realpath(os.path.dirname(os.path.abspath(args.ledger)))" in impl:
        p.append("the fast-path count hand-rolls the ledger folder's relative path instead of _seal_rel")
    return not p and not BAD, "; ".join(p) + (" bad=%r" % BAD[:2] if BAD else "")


# --- AC-MG-27: the committed .gitignore keeps hiding .claude/worktrees/ (an untracked agent worktree is not changed code) ---
def worktree_hidden(gitignore):
    """True when, under this .gitignore, an untracked file in .claude/worktrees/<name>/ does not read as code after a test-run."""
    d = project("c27", gitignore=gitignore)
    tests(d)
    write(os.path.join(d, ".claude", "worktrees", "agent-1", "uscha-kit", "x.py"), "x = 1" + NL)
    return drift_ids(d) == []


def case27():
    try:
        r = subprocess.run(["git", "show", "HEAD:.gitignore"], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ENV)
    except OSError:
        return None, "UNMEASURED: no git"
    if r.returncode != 0:
        return None, "UNMEASURED: the kit is not inside the repo (no committed .gitignore)"
    text = r.stdout.decode("utf-8", "replace")
    p = []
    if not worktree_hidden(text):
        p.append("an untracked .claude/worktrees/ file reads as changed code under the committed .gitignore")
    stripped = NL.join(ln for ln in text.splitlines() if ln.strip().rstrip("/") != ".claude/worktrees")
    if worktree_hidden(stripped):
        p.append("teeth: without the rule the worktree file is still hidden, so the test measures nothing")
    return not p and not BAD, "; ".join(p) + (" bad=%r" % BAD[:2] if BAD else "")


def measured(fn):
    del BAD[:]
    n = len(SKIPS)
    try:
        ok, msg = fn()
        if ok and len(SKIPS) > n:
            return None, "UNMEASURED, a leg could not run: " + "; ".join(SKIPS[n:])     # a skipped leg is never a pass
        return ok, msg
    except Exception as exc:
        import traceback
        return False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-300:].replace(NL, " | "))


CASES = [("AC-MG-25", case25), ("AC-MG-26", case26), ("AC-MG-28", case28), ("AC-SEC-32", case32), ("AC-MG-27", case27)]
try:
    for _k, _fn in CASES:
        res[_k], why[_k] = measured(_fn)
finally:
    for _t in TMPS:
        st.rmtree_robust(_t)
sidecar(kit, ".hygiene-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases%s" % (len(res), (" (skipped: " + "; ".join(SKIPS) + ")") if SKIPS else "")) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
