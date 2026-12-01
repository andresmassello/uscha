import io, os, subprocess, sys
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
LIST = os.path.join(root, "tools", "narrated-claims.txt")
res, why = {}, {}


def parse(path):
    """(base ref, retired [(path, phrase)], twins [(pathA, pathB)]). A file it cannot parse
    raises: an unreadable criterion is a red one, never an empty pass."""
    base, retired, twins, section = None, [], [], None
    with io.open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line in ("[retired]", "[twins]"):
                section = line
                continue
            if section is None and line.split("=")[0].strip() == "base":
                base = line.split("=", 1)[1].strip()
                continue
            if " :: " not in line:
                raise ValueError("unparsable entry: " + line)
            left, right = line.split(" :: ", 1)
            if section == "[retired]":
                retired.append((left.strip(), right))
            elif section == "[twins]":
                twins.append((left.strip(), right.strip()))
            else:
                raise ValueError("entry outside a section: " + line)
    return base, retired, twins


def git(*a):
    """(returncode, stdout). A git binary that is not on PATH at all comes back as rc 127, so
    the criterion reports UNMEASURED for it exactly as it does for a ref it cannot resolve --
    a traceback there would have read as a red instead of an absence."""
    try:
        r = subprocess.run(["git"] + list(a), cwd=root, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8",
                           errors="replace")
    except OSError:
        return 127, ""
    return r.returncode, r.stdout


def changed(ref, rel):
    """(added, removed) for one path between ref and the WORKING TREE. An unchanged file
    prints nothing, which is (0, 0). A binary file prints - -, which is not measurable here
    and raises rather than counting as zero."""
    out = git("diff", "--numstat", ref, "--", rel)[1]
    add = rem = 0
    for ln in out.split(chr(10)):
        parts = ln.split(chr(9))
        if len(parts) < 3:
            continue
        if parts[0] == "-" or parts[1] == "-":
            raise ValueError("binary diff for " + rel)
        add += int(parts[0])
        rem += int(parts[1])
    return add, rem


base, retired, twins = None, [], []
try:
    base, retired, twins = parse(LIST)
    parsed = None
except (OSError, ValueError) as exc:
    parsed = "%s: %s" % (type(exc).__name__, exc)

# --- AC-VC-01: every retired phrase is ABSENT from the file it was retired from, and every
# listed path still exists (a row pointing at a deleted file would pass by accident, which is
# the whole failure mode this list exists to refuse).
problems = []
if parsed:
    problems.append("tools/narrated-claims.txt unreadable -- " + parsed)
elif not retired:
    problems.append("no [retired] entries: the list is the criterion, an empty one measures "
                    "nothing")
else:
    for rel, phrase in retired:
        p = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.isfile(p):
            problems.append("%s: listed path does not exist" % rel)
            continue
        with io.open(p, encoding="utf-8", errors="replace") as fh:
            body = fh.read()
        if phrase in body:
            problems.append("%s still carries the retired claim %r" % (rel, phrase[:60]))
res["AC-VC-01"] = not problems
why["AC-VC-01"] = "; ".join(problems[:4]) or ("%d retired claim(s) absent" % len(retired))

# --- AC-VC-02: repo rule 3 -- the twins travel together. Each ES/EN pair is diffed against the
# base ref and the changed-line counts must MATCH. An edit that landed in one language and not
# the other is invisible until a reader who only speaks the other one finds it.
# Not a git checkout (no repository, no git binary), or a base ref this clone cannot resolve
# (unfetched tag, shallow clone) -> None = UNMEASURED, never a silent pass.
if parsed or not twins or git("rev-parse", "--verify", "--quiet", base or "")[0] != 0:
    res["AC-VC-02"] = None
    why["AC-VC-02"] = "not a git checkout, or base ref %r unresolvable" % base
else:
    tp = []
    for a, b in twins:
        if not (os.path.isfile(os.path.join(root, a.replace("/", os.sep)))
                and os.path.isfile(os.path.join(root, b.replace("/", os.sep)))):
            tp.append("%s / %s: one twin is missing" % (a, b))
            continue
        ca, cb = changed(base, a), changed(base, b)
        if ca != cb:
            tp.append("%s +%d-%d vs %s +%d-%d since %s"
                      % (a, ca[0], ca[1], b, cb[0], cb[1], base))
    res["AC-VC-02"] = not tp
    why["AC-VC-02"] = "; ".join(tp[:3]) or ("%d twin pair(s) moved together" % len(twins))

sidecar(kit, ".vc-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
