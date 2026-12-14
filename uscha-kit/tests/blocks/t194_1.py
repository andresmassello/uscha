import ast, importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
IMPL = os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py")
OLD_REF = "v2.20.1:uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py"
TMPS, res, why = [], {}, {}


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def dup_names(text):
    seen, dups = set(), []
    for node in ast.parse(text).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in seen and node.name not in dups:
                dups.append(node.name)
            seen.add(node.name)
    return dups


OLD = git_show(OLD_REF)


def case01():
    new1 = dup_names(read(IMPL))
    if new1:
        return False, "defined twice: %r" % (new1,)
    if OLD is None:
        return None, "v2.20.1 tag not in git: the RED half is UNMEASURED"
    old = dup_names(OLD)
    if "_sha256_file" not in old:
        return False, "the detector does not flag the v2.20.1 engine: %r" % (old,)
    return True, "v2.20.1 flagged %r, the current engine has none" % (old,)


def case02():
    if "_ir_node_id" in read(IMPL) or "NODE-" in read(IMPL):
        return False, "the dead NODE- helper is back in the engine"
    for base, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in (".git", "node_modules", "__pycache__", "reports", "worktrees")]
        for f in files:
            if f.endswith((".py", ".md")) and "_ir_node_id" in read(os.path.join(base, f)) \
                    and f != "ACCEPTANCE.md" and not f.startswith(("CHANGELOG-", "ADR-015", "t194_")):
                return False, "a reference to _ir_node_id exists: " + os.path.join(base, f)
    adr = read(os.path.join(root, "docs", "adr", "ADR-015-uscha-ir-v0.1-canonical-graph.md"))
    if "Amendment (2026-11-27" not in adr or "never wired" not in adr:
        return False, "ADR-015 carries no amendment saying the NODE- scheme was never wired"
    return True, "no helper, no caller, ADR-015 amended"


def mkrepo(kind):
    """ignored / notignored / norepo: a directory with a ledger, its lock and a .uscha dir"""
    d = os.path.realpath(tempfile.mkdtemp(prefix="uscha-sm3-"))
    TMPS.append(d)
    for name in ("QA-LEDGER.json", "QA-LEDGER.json.lock"):
        with io.open(os.path.join(d, name), "w", encoding="utf-8") as fh:
            fh.write("{}")
    os.makedirs(os.path.join(d, ".uscha"))
    if kind != "norepo":
        subprocess.run(["git", "init", "-q", d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        body = ("QA-LEDGER*.json.lock" + chr(10) + ".uscha/" + chr(10)) if kind == "ignored" else ("# none" + chr(10))
        with io.open(os.path.join(d, ".gitignore"), "w", encoding="utf-8") as fh:
            fh.write(body)
    return os.path.join(d, "QA-LEDGER.json")


def case03():
    new = load(IMPL, "sm_new")
    if not hasattr(new, "_ignore_advice"):
        return False, "no _ignore_advice"
    oldmod = None
    if OLD is not None:
        od = tempfile.mkdtemp(prefix="uscha-sm3-old-")
        TMPS.append(od)
        op = os.path.join(od, "_qa_ledger_impl.py")
        with io.open(op, "w", encoding="utf-8", newline="") as fh:
            fh.write(OLD)
        oldmod = load(op, "sm_old")
    for kind in ("ignored", "notignored", "norepo"):
        led = mkrepo(kind)
        for fn in ("_lock_ignore_advice", "_profile_ignore_advice"):
            got = getattr(new, fn)(led)
            if kind == "notignored" and (not got or not got[0].startswith(".gitignore does not ignore ")):
                return False, "%s on %s printed %r" % (fn, kind, got)
            if kind != "notignored" and got is not None:
                return False, "%s on %s printed %r, expected None" % (fn, kind, got)
            if oldmod is not None and got != getattr(oldmod, fn)(led):
                return False, "%s on %s differs from v2.20.1" % (fn, kind)
    if oldmod is None:
        return None, "v2.20.1 tag not in git: the comparison is UNMEASURED (the not-ignored texts were asserted)"
    return True, "6 outputs identical to v2.20.1"


def case04():
    spec = importlib.util.spec_from_file_location("iu_sm", os.path.join(kit, "install-uscha.py"))
    iu = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(iu)
    shipped = json.loads(read(os.path.join(kit, ".codex-plugin", "plugin.json")))
    if shipped.get("version") != iu.source_version():
        return False, "the shipped manifest says %s, VERSION says %s" % (shipped.get("version"), iu.source_version())
    if "status" not in shipped["interface"]["longDescription"]:
        return False, "longDescription does not name the status skill"
    # since 2.31.0 (ADR-088) the installer writes no manifest, so there is no second copy to drift
    home = tempfile.mkdtemp(prefix="uscha-sm04-")
    TMPS.append(home)
    p = subprocess.run([sys.executable, os.path.join(kit, "install-uscha.py"), "install", "--target", "codex", "--home", home, "--json"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    found = [os.path.join(dp, f) for dp, _dn, fs in os.walk(home) for f in fs if f == "plugin.json"]
    if p.returncode != 0 or found or "longDescription" in read(os.path.join(kit, "install-uscha.py")):
        return False, "install exit %s; manifests written: %s" % (p.returncode, found[:2])
    return True, "one manifest, the shipped one, at the version of VERSION"


try:
    for key, fn in (("AC-SM-01", case01), ("AC-SM-02", case02), ("AC-SM-03", case03), ("AC-SM-04", case04)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".simplify-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T194_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
