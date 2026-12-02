import importlib.util, io, json, os, re, shutil, stat, subprocess, sys, tempfile, time
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _suite_tmp as st
IMPL = os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py")
res, why, TMPS = {}, {}, []


def sandbox():
    d = tempfile.mkdtemp(prefix="uscha-tm-sb-")
    TMPS.append(d)
    return d


def tree(path, readonly=True):
    """a nested tree with a read-only file at the bottom: what a git object or a report looks like on Windows."""
    deep = os.path.join(path, "a", "b")
    os.makedirs(deep, exist_ok=True)
    f = os.path.join(deep, "locked.txt")
    with io.open(f, "w", encoding="utf-8") as fh:
        fh.write("x")
    if readonly:
        os.chmod(f, stat.S_IREAD)
    return f


# --- AC-TM-02: the helper -------------------------------------------------------------------------------
def case02():
    p = []
    sb = sandbox()
    base = os.path.join(sb, st.BASE_NAME)
    now = int(time.time())
    names = {"stale": "r%d-11" % (now - 48 * 3600), "fresh": "r%d-22" % now, "almost": "r%d-33" % (now - 23 * 3600),
             "foreign": "uscha-ff-abc123", "short": "r12-3", "plain": "keepme"}
    for n in names.values():
        tree(os.path.join(base, n))
    with io.open(os.path.join(base, "r%d-44" % (now - 72 * 3600)), "w", encoding="utf-8") as fh:
        fh.write("a FILE named like a stale root")
    gone = st.sweep(base)
    left = sorted(os.listdir(base))
    if gone != [names["stale"]]:
        p.append("the sweep removed %r (only %r is a stale run root)" % (gone, names["stale"]))
    for k in ("fresh", "almost", "foreign", "short", "plain"):
        if names[k] not in left:
            p.append("the sweep removed %s (%s), which is not a stale run root" % (k, names[k]))
    if "r%d-44" % (now - 72 * 3600) not in left:
        p.append("the sweep removed a file")
    # start(): the root is created under <temp>/uscha-suite, named as a run id, and the stale one goes
    here = tempfile.tempdir
    tempfile.tempdir = sb
    try:
        tree(os.path.join(base, "r%d-55" % (now - 90 * 3600)))
        root = st.start()
    finally:
        tempfile.tempdir = here
    if os.path.dirname(os.path.realpath(root)) != os.path.realpath(base) or not st.RUN_ID.match(os.path.basename(root)) \
            or not os.path.isdir(root):
        p.append("start() made %r" % root)
    if os.path.exists(os.path.join(base, "r%d-55" % (now - 90 * 3600))):
        p.append("start() did not sweep a stale root")
    # the command line: stop removes a run root with a read-only tree, and refuses everything else
    env = dict(os.environ, TEMP=sb, TMP=sb, TMPDIR=sb)
    script = os.path.join(kit, "tests", "_suite_tmp.py")
    out = subprocess.run([sys.executable, script, "start"], capture_output=True, text=True, env=env)
    cli_root = out.stdout.strip()
    if out.returncode != 0 or not os.path.isdir(cli_root):
        p.append("the start command failed: %r %r" % (out.stdout, out.stderr[-100:]))
    else:
        tree(os.path.join(cli_root, "deep"))
        subprocess.run([sys.executable, script, "stop", cli_root], capture_output=True, text=True, env=env)
        if os.path.exists(cli_root):
            p.append("stop left the run root with its read-only tree")
    keep = os.path.join(base, names["plain"])
    outside = os.path.join(sb, "r%d-66" % now)
    tree(outside)
    for target in (keep, outside, sb):
        subprocess.run([sys.executable, script, "stop", target], capture_output=True, text=True, env=env)
    if not os.path.isdir(keep) or not os.path.isdir(outside) or not os.path.isdir(sb):
        p.append("stop removed a directory that is not a run root of the suite")
    # the snapshot lists one directory, by prefix, and ignores the base
    snap_env = dict(env, USCHA_SUITE_PARENT_TMP=sb)
    os.makedirs(os.path.join(sb, "uscha-zz-1"), exist_ok=True)
    os.makedirs(os.path.join(sb, "unrelated"), exist_ok=True)
    snap = json.loads(subprocess.run([sys.executable, script, "snapshot"], capture_output=True, text=True,
                                     env=snap_env).stdout or "{}")
    if "uscha-zz-1" not in snap or "unrelated" in snap or st.BASE_NAME in snap:
        p.append("the snapshot is %r" % sorted(snap))
    return not p, "; ".join(p) or "the sweep removed only the stale run root, start and stop work on read-only trees, stop refuses anything else"


# --- AC-TM-03: the engine removes its own temp directories robustly -------------------------------------
def case03():
    p = []
    spec = importlib.util.spec_from_file_location("uscha_engine_tm", IMPL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sb = sandbox()
    target = os.path.join(sb, "uscha-tlc-probe")
    tree(target)
    if not mod._rmtree_robust(target) or os.path.exists(target):
        p.append("_rmtree_robust left a tree with a read-only file")
    if mod._rmtree_robust(os.path.join(sb, "never-existed")) is not True:
        p.append("_rmtree_robust of a missing path is not True")
    with io.open(IMPL, encoding="utf-8") as fh:
        src = fh.read()
    for chunk in src.split(chr(10) + "def "):
        if "tempfile.mkdtemp(" in chunk and "_rmtree_robust(" not in chunk:
            p.append("a function makes a temp directory without _rmtree_robust: " + chunk.split("(", 1)[0][:40])
    if re.search(r"rmtree\((meta|out_dir|tmp|wt)\s*,\s*ignore_errors=True", src):
        p.append("an engine temp directory is still removed with ignore_errors=True")
    return not p, "; ".join(p) or "the engine's temp directories are removed by a helper that survives read-only and retried files"


def measured(fn):
    try:
        return fn()
    except Exception as exc:
        return False, "raised %s: %s" % (type(exc).__name__, exc)


try:
    res["AC-TM-02"], why["AC-TM-02"] = measured(case02)
    res["AC-TM-03"], why["AC-TM-03"] = measured(case03)
finally:
    for t in TMPS:
        st.rmtree_robust(t)
sidecar(kit, ".suite-tmp-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
