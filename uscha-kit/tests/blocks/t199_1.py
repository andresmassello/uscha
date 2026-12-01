import io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
INSTALLER = os.path.join(kit, "install-uscha.py")
TREES = (os.path.join(kit, ".claude", "skills", "uscha-devloop"),)
res, why, TMPS = {}, {}, []


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def sections(text):
    # split a markdown body into (heading line, body) at every heading line
    out, cur, buf = [], None, []
    for ln in text.split(chr(10)):
        if ln.startswith("#"):
            if cur is not None:
                out.append((cur, chr(10).join(buf)))
            cur, buf = ln, []
        else:
            buf.append(ln)
    if cur is not None:
        out.append((cur, chr(10).join(buf)))
    return out


def slug(h):
    s = h.lstrip("#").strip().lower()
    s = re.sub(r"[^\w\- ]", "", s)
    return s.replace(" ", "-")


NAMES = ("slices.md", "rebuild-5b.md")
REFRE = re.compile(r"references/([A-Za-z0-9_.-]+[.]md)")
BODIES = [read(os.path.join(t, "SKILL.md")) for t in TREES]
named = sorted(set(REFRE.findall(BODIES[0])))


def case01():
    miss = []
    for n in NAMES:
        if n not in named:
            miss.append("SKILL.md does not name " + n)
    for n in named:
        if not os.path.isfile(os.path.join(TREES[0], "references", n)):
            miss.append(n + " missing")
    # nothing hides in a tree that SKILL.md does not name
    for t in TREES:
        rd = os.path.join(t, "references")
        extra = sorted(set(os.listdir(rd)) - set(named)) if os.path.isdir(rd) else ["no references/ folder"]
        if extra:
            miss.append("unnamed in references/: %r" % extra)
    return not miss, "; ".join(miss[:4]) or "%d reference files, one tree" % len(named)


def case02():
    bad = []
    secs = sections(BODIES[0])
    for n in NAMES:
        hit = [(h, b) for h, b in secs if ("references/" + n) in b]
        if len(hit) != 1:
            bad.append("%s named in %d sections" % (n, len(hit)))
            continue
        h, b = hit[0]
        flat = " ".join(b.split())
        if "WHEN THIS APPLIES:" not in flat:
            bad.append(n + ": stub carries no WHEN THIS APPLIES line")
        if "STOP and READ" not in flat:
            bad.append(n + ": stub carries no STOP and READ instruction")
        if len(b.split(chr(10))) > 24:
            bad.append(n + ": the stub grew back (%d lines)" % len(b.split(chr(10))))
        # the file itself still opens with the section it took
        body = read(os.path.join(TREES[0], "references", n))
        if "<!--" not in body.split(chr(10))[0] or not [x for x in body.split(chr(10)) if x.startswith("#")]:
            bad.append(n + ": the moved section header is gone")
    return not bad, "; ".join(bad[:4]) or "every stub states its trigger and the read-first instruction"


def case03():
    home = tempfile.mkdtemp(prefix="uscha-doc-home-")
    TMPS.append(home)
    env = dict(os.environ, HOME=home, USERPROFILE=home, PYTHONIOENCODING="utf-8")
    for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"):
        env.pop(k, None)
    inst = subprocess.run([sys.executable, INSTALLER, "install", "--target", "claude", "--home", home],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    got = os.path.join(home, ".claude", "skills", "uscha-devloop", "references")
    lacking = [n for n in NAMES if not os.path.isfile(os.path.join(got, n))
               or read(os.path.join(got, n)) != read(os.path.join(TREES[0], "references", n))]
    return inst.returncode == 0 and not lacking, "install rc=%s lacking=%r" % (inst.returncode, lacking)


def case04():
    rdm, ref = os.path.join(kit, "README.md"), os.path.join(kit, "REFERENCE.md")
    if not (os.path.isfile(rdm) and os.path.isfile(ref)):
        return False, "README.md or REFERENCE.md missing"
    rtxt, ftxt = read(rdm), read(ref)
    ref_heads = [l for l in ftxt.split(chr(10)) if l.startswith("## ") and l != "## Contents"]
    anchors = {slug(h) for h in ref_heads}
    links = re.findall(r"[(]REFERENCE[.]md#([^)\s]+)[)]", rtxt)
    bad = []
    if len(links) < 15:
        bad.append("README links %d REFERENCE sections" % len(links))
    for a in links:
        if a not in anchors:
            bad.append("README links #%s: no such heading" % a[:50])
    rdm_heads = {l for l in rtxt.split(chr(10)) if l.startswith("## ")}
    both = sorted(rdm_heads & set(ref_heads))
    if both:
        bad.append("headings in both pages: %r" % [x[:30] for x in both[:3]])
    if set(links) != anchors:
        bad.append("README does not list every REFERENCE section: %d vs %d" % (len(set(links)), len(anchors)))
    # repo-level pointers, only where the repo is present (an extracted kit has no root)
    gated = os.path.join(root, "tools", "facts-gated-files.txt")
    pkg = os.path.join(root, "package.json")
    if os.path.isfile(gated) and os.path.isfile(pkg):
        if "uscha-kit/REFERENCE.md" not in [l.strip() for l in read(gated).split(chr(10))]:
            bad.append("REFERENCE.md is not in tools/facts-gated-files.txt")
        files = json.loads(read(pkg)).get("files", [])
        if "uscha-kit/" not in files or [f for f in files if f.startswith("!") and "REFERENCE" in f]:
            bad.append("package.json files would not ship REFERENCE.md")
        for rel in ("README.md", os.path.join("docs", "adr", "INDEX.md")):
            p = os.path.join(root, rel)
            if os.path.isfile(p) and "REFERENCE.md" not in read(p):
                bad.append(rel + " does not link REFERENCE.md")
        return not bad, "; ".join(bad[:4]) or "%d links resolve, nothing duplicated, gated and shipped" % len(links)
    return (None if not bad else False), "; ".join(bad[:4]) or "kit-level checks hold; repo pointers UNMEASURED"


try:
    for key, fn in (("AC-DOC-01", case01), ("AC-DOC-02", case02), ("AC-DOC-03", case03), ("AC-DOC-04", case04)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".doc-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T199_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
