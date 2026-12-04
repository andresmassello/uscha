import io, os, re, shutil, subprocess, sys, tempfile, warnings
kit = os.path.abspath(sys.argv[1])
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
import _suite_tmp as st
NL = chr(10)
TMPS, BAD, SKIPS = [], [], []
res, why = {}, {}


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-rp-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def sh(d, *argv):
    p = subprocess.run(list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        BAD.append("%s rc=%s %s" % (" ".join(argv[:3]), p.returncode, p.stdout[-120:]))
    return p


def lean(prefix, files=None, gitignore="__pycache__/" + NL):
    """A repository with one committed file and the given committed .gitignore: the untracked listing holds what a test plants."""
    d = tmp(prefix)
    write(os.path.join(d, "a.py"), "v = 0" + NL)
    write(os.path.join(d, ".gitignore"), gitignore)
    for argv in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
        sh(d, "git", "-c", "user.email=t@t", "-c", "user.name=t", *argv)
    for rel, body in (files or {}).items():
        write(os.path.join(d, *rel.split("/")), body)
    return d


def load_impl():
    import importlib.util
    spec = importlib.util.spec_from_file_location("uscha_engine_rp", os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- AC-QF-61 (CR5-02): the committed .gitignore matcher knows POSIX bracket classes ---------------------------------------------
CLASS_RULES = ["*.py", "![[:alpha:]]*.py", "[[:digit:]]*.log", "[![:digit:]]x.txt", "[[:upper:][:digit:]]*.dat", "[a-c[:digit:]]z",
               "[[:space:]]sp.cfg", "[^[:lower:]]q.ini", "[[:alnum:]_]k.md", "[]x]y.bin", "[[:punct:]]p.sh", "[[:xdigit:]]h.out"]
CLASS_FILES = ["a1.py", "B2.py", "3c.py", "_u.py", "n1.log", "7x.log", "ax.txt", "5x.txt", "_x.txt", "Q1.dat", "9z.dat", "a1.dat",
               "az", "bz", "3z", "dz", " sp.cfg", "xsp.cfg", "Aq.ini", "aq.ini", "9q.ini", "_k.md", "-k.md", "]y.bin", "xy.bin", "zy.bin",
               "-p.sh", "ap.sh", "fh.out", "gh.out", "9h.out"]


def case61():
    p = []
    mod = load_impl()
    with warnings.catch_warnings():
        warnings.simplefilter("error")                     # Python 3.13 prints a FutureWarning for `[[` in a class (JD5R-06)
        try:
            for rule in CLASS_RULES:
                mod._ig_compile(rule + NL)
        except Warning as exc:
            p.append("compiling a bracket rule warns: %s" % exc)
    # the oracle runs with core.ignorecase=false: the engine matches case exactly (git on Windows defaults to true, which also hides a
    # lower-case name under `[[:upper:]]` and shows `Aq.ini` under `[^[:lower:]]`: the named residual of the matcher)
    d = lean("c61", files=dict((f, "x" + NL) for f in CLASS_FILES), gitignore=NL.join(CLASS_RULES) + NL)
    want = set(x for x in sh(d, "git", "-c", "core.ignorecase=false", "ls-files", "-o", "--exclude-standard", "-z").stdout.split(chr(0)) if x)
    got = set(mod._git_untracked_all(d) or ())
    if got != want:
        p.append("engine-only %r; git-only %r" % (sorted(got - want)[:6], sorted(want - got)[:6]))
    # the fail-open shape itself: a NEGATED class rule must show the file git shows
    if "a1.py" not in got or "3c.py" in got:
        p.append("`![[:alpha:]]*.py` over `*.py`: a1.py listed=%s, 3c.py listed=%s (git: True, False)" % ("a1.py" in got, "3c.py" in got))
    # round 1 (JDA11-01/02/03, CR19-01/03): a bracket never matches `/`; inside it `\x` is the literal x; `[b-a]` is just `b`; an unterminated `[` never
    # matches. One rule per directory (each directory has its own committed .gitignore), so the shapes do not interact; git is the oracle
    shapes = [("a[[:punct:]]b", ["a/b", "a.b", "axb"]), ("x/a[[:punct:]]b", ["x/a/b", "x/a.b", "x/axb"]),
              ("src/a[!x]b", ["src/a/b", "src/ayb", "src/axb"]), ("src/a[^x]b", ["src/a/b", "src/ayb", "src/axb"]),
              ("src/a[--0]b", ["src/a/b", "src/a.b", "src/a0b", "src/a-b"]), ("a/b[0-9]/c", ["a/b5/c", "a/b/c", "a/bx/c"]),
              ("a/[!a-c]x/d", ["a/zx/d", "a/ax/d", "a/b/x/d"]), ("a[\\]]b", ["a]b", "ab", "axb"]), ("a[\\-x]b", ["a-b", "axb", "ayb"]),
              ("a[x\\]]b", ["a]b", "axb", "ayb"]), ("a[b-a]b", ["aab", "abb", "acb"]), ("a[c-a]b", ["acb", "aab", "abb"]),
              ("a[abc", ["a[abc", "aa", "ab"]), ("a[]b", ["a[]b", "a]b", "ab"]), ("a[]", ["a[]", "a]"]), ("a[[:foo:]]b", ["a1b", "afb"]),
              ("a[a-]b", ["aab", "a-b", "acb"]), ("a[!]x]b", ["a]b", "axb", "ayb"]), ("a[[:alpha:]-9]b", ["a5b", "a-b", "aab"]),
              # round 2 (JDA12-01, CR20-01): wildmatch reads BYTES, so `?` and a bracket consume ONE byte of a multi-byte name. The names are
              # written as \u escapes so this file stays ASCII; a bracket with a non-ASCII member or range is read byte by byte too
              ("a?b", ["aéb", "axb", "aééb"]), ("a[^x]b", ["aéb", "axb"]), ("a[!x]b", ["aéb", "axb"]),
              ("?.txt", ["é.txt", "a.txt"]), ("a??b", ["aéb", "aééb", "axyb"]), ("a[é]b", ["aéb", "aeb"]),
              ("a[à-ÿ]b", ["aéb", "aÿb", "aeb"]), ("a*b", ["aéb", "axb"]), ("src/é?/z", ["src/éx/z", "src/éé/z"])]
    tree = dict(("r%02d/.gitignore" % k, rule + NL) for k, (rule, _) in enumerate(shapes))
    tree["keep.py"] = "v = 0" + NL
    s = tmp("c61s")
    for rel, body in tree.items():
        write(os.path.join(s, *rel.split("/")), body)
    for argv in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
        sh(s, "git", "-c", "user.email=t@t", "-c", "user.name=t", *argv)
    for k, (rule, files) in enumerate(shapes):
        for f in files:
            write(os.path.join(s, "r%02d" % k, *f.split("/")), "x" + NL)
    want = set(x for x in sh(s, "git", "-c", "core.ignorecase=false", "ls-files", "-o", "--exclude-standard", "-z").stdout.split(chr(0)) if x)
    got = set(mod._git_untracked_all(s) or ())
    if got != want:
        p.append("shapes: engine hides %r that git lists (fail open); engine lists %r that git ignores" % (sorted(want - got)[:6], sorted(got - want)[:6]))
    return not p and not BAD, "; ".join(p) + (" bad=%r" % BAD[:2] if BAD else "")


# --- AC-MG-30: the origin dirt check and the footprint predicate, where they were untested (IM9-03/05/11) ----------------------------
def sub_repo(prefix, commit=True):
    """A repository whose ledger lives in `pkg/` (a subdirectory of the work tree)."""
    d = tmp(prefix)
    write(os.path.join(d, "pkg", "a.py"), "v = 0" + NL)
    for argv in ((["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]) if commit else (["init", "-q"],)):
        sh(d, "git", "-c", "user.email=t@t", "-c", "user.name=t", *argv)
    return d


def case30():
    p = []
    mod = load_impl()

    def dirty(d, lp="pkg/QA-LEDGER.json"):
        return mod._evidence_origin(os.path.join(d, "pkg"), os.path.join(d, *lp.split("/")))["dirty"]
    # IM9-03: the `--show-prefix` branch. The ledger's own lock beside it is not dirt; the same name in another directory, and any other file, are
    d = sub_repo("c30a")
    write(os.path.join(d, "pkg", "QA-LEDGER.json.lock"), "")
    if dirty(d) is not False:
        p.append("a lock beside the ledger in a subdirectory of the work tree reads as dirt (prefix branch): %r" % dirty(d))
    write(os.path.join(d, "pkg", "notes.txt"), "x")
    if dirty(d) is not True:
        p.append("an ordinary untracked file in the subdirectory does not read as dirt: %r" % dirty(d))
    e = sub_repo("c30b")
    write(os.path.join(e, "pkg", "deep", "QA-LEDGER.json.lock"), "")
    if dirty(e) is not True:
        p.append("a lock-named file in a directory that is not the ledger's reads as footprint: %r" % dirty(e))
    # the bare untracked `.uscha/`: its content decides. Engine state is footprint; an unknown file and a link are not
    g = sub_repo("c30e")
    write(os.path.join(g, "pkg", ".uscha", "profile.jsonl"), "{}" + NL)
    if dirty(g) is not False:
        p.append("a `.uscha/` that holds only engine state reads as dirt: %r" % dirty(g))
    write(os.path.join(g, "pkg", ".uscha", "stray.py"), "x = 1" + NL)
    if dirty(g) is not True:
        p.append("a `.uscha/` that holds a file the engine does not write reads as footprint: %r" % dirty(g))
    h = sub_repo("c30f")
    write(os.path.join(h, "pkg", ".uscha", "profile.jsonl"), "{}" + NL)
    target = os.path.join(h, "pkg", "elsewhere.txt")
    write(target, "x")
    try:
        os.symlink(target, os.path.join(h, "pkg", ".uscha", "link.md"))
        linked = True
    except (OSError, NotImplementedError, AttributeError) as exc:
        linked = False
        SKIPS.append("the symlink branch of the bare .uscha rule: no symlink can be made here (%s)" % type(exc).__name__)
    if linked:
        # `elsewhere.txt` is untracked too, so judge the `.uscha/` entry alone: the tree check, which is what reads the link
        if mod._uscha_tree_is_ours(os.path.join(h, "pkg", ".uscha"), ["pkg", ".uscha"]):
            p.append("a link inside `.uscha/` is read as engine state")
    # IM9-05: the walk is bounded (fails closed), it does not follow an unbounded tree
    k = sub_repo("c30g")
    for i in range(6):
        write(os.path.join(k, "pkg", ".uscha", "reviews", "r%d.md" % i), "x")
    here = os.path.join(k, "pkg", ".uscha")
    if not mod._uscha_tree_is_ours(here, ["pkg", ".uscha"]):
        p.append("control: a `.uscha/` of six pass reports is not engine state")
    saved = mod._UNTRACKED_CAP
    mod._UNTRACKED_CAP = 3
    try:
        if mod._uscha_tree_is_ours(here, ["pkg", ".uscha"]):
            p.append("the `.uscha/` walk is not bounded by the untracked cap")
    finally:
        mod._UNTRACKED_CAP = saved
    # IM9-11: a ledger with another name is anchored by ITS basename; the generic QA-LEDGER.json.* prefix is not what decides then
    lp = "/w/pkg/team.ledger.json"
    stamp = "recovery-test-20260101T000000Z-1.json"
    for path, want in (("pkg/team.ledger.json.lock", True), ("pkg/team.ledger.json." + stamp, True), ("pkg/team.ledger.json.zzzzzzzz.tmp", True),
                       ("pkg/team.ledger.json.notes", False), ("pkg/other.json.lock", False), ("deep/team.ledger.json.lock", False)):
        if bool(mod._footprint_in(path, ["pkg"], lp)) is not want:
            p.append("_footprint_in(%r, ['pkg'], %r) is not %s" % (path, lp, want))
    return not p and not BAD, "; ".join(p) + (" bad=%r" % BAD[:2] if BAD else "")


# --- AC-SM-32 (IM6-05): the published claims do not drift back to macOS, and the publish receipt says what it leans on --------------------
RETRACTED = re.compile(r"unsupported|not supported|not measured|no longer|not claimed|2\.25\.0", re.I)
PUBLISHED = ("README.md", "CONTRIBUTING.md", "SECURITY.md", "llms.txt", os.path.join("site", "llms.txt"), os.path.join("site", "index.html"),
             os.path.join("site", "es", "index.html"))


def macos_claims(text):
    """Line numbers that name macOS with no retraction (unsupported, not measured, no longer, 2.25.0) on the line or within three lines of it."""
    lines = text.split(NL)
    out = []
    for i, ln in enumerate(lines):
        if re.search(r"mac\s?os", ln, re.I) and not RETRACTED.search(" ".join(lines[max(0, i - 3):i + 4])):
            out.append(i + 1)
    return out


def ci_macos_labels(text):
    """Runner labels `macos-*` on a line that is not a comment."""
    return [i + 1 for i, ln in enumerate(text.split(NL)) if re.search(r"macos-", ln, re.I) and not ln.lstrip().startswith("#")]


def case32():
    flows = os.path.join(root, ".github", "workflows")
    if not os.path.isdir(flows):
        return None, "the workflows are not in this tree (an extracted kit has no .github/): UNMEASURED"
    p = []
    for rel in PUBLISHED:
        full = os.path.join(root, rel)
        if os.path.isfile(full):
            with io.open(full, encoding="utf-8") as fh:
                bad = macos_claims(fh.read())
            if bad:
                p.append("%s names macOS with no retraction near line %s" % (rel.replace(os.sep, "/"), bad[:3]))
    for name in sorted(os.listdir(flows)):
        if name.endswith((".yml", ".yaml")):
            with io.open(os.path.join(flows, name), encoding="utf-8") as fh:
                labels = ci_macos_labels(fh.read())
            if labels:
                p.append("%s runs a macOS runner (line %s)" % (name, labels[:3]))
    with io.open(os.path.join(flows, "publish.yml"), encoding="utf-8") as fh:
        publish = fh.read()
    for needle in ("name: Receipt of the measurement this publish relies on", "name: Receipt of the FALLBACK measurement",
                   "a tag run is the full grid: ubuntu and windows x python 3.8/3.13", "NOT the 4-cell matrix"):
        if needle not in publish:
            p.append("publish.yml lost its receipt line %r" % needle)
    # teeth, on literal text: a claim that macOS is supported is found, a retraction is not, a runner label is found, a comment is not
    if not macos_claims("It runs on Windows, Linux and macOS." + NL) or macos_claims("macOS is unsupported since 2.25.1." + NL):
        p.append("teeth: macos_claims misreads a claim or a retraction")
    if macos_claims("a" + NL + "b" + NL + "macOS cells were measured up to 2.25.0" + NL):
        p.append("teeth: a retraction on the same line is not read")
    if not ci_macos_labels("    runs-on: macos-latest" + NL) or ci_macos_labels("    # macos-latest was dropped" + NL):
        p.append("teeth: ci_macos_labels misreads a runner label or a comment")
    return not p, "; ".join(p)


def measured(fn):
    del BAD[:]
    n = len(SKIPS)
    try:
        ok, msg = fn()
        if ok and len(SKIPS) > n:
            return None, "UNMEASURED, a leg could not run: " + "; ".join(SKIPS[n:])
        return ok, msg
    except Exception as exc:
        import traceback
        return False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-300:].replace(NL, " | "))


CASES = [("AC-QF-61", case61), ("AC-MG-30", case30), ("AC-SM-32", case32)]
try:
    for _k, _fn in CASES:
        res[_k], why[_k] = measured(_fn)
finally:
    for _t in TMPS:
        st.rmtree_robust(_t)
sidecar(kit, ".residuals-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases%s" % (len(res), (" (skipped: " + "; ".join(SKIPS) + ")") if SKIPS else "")) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
