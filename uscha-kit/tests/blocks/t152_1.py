import io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
GEN = os.path.join(root, "tools", "gen-skill-blocks.py")
BEGIN = "<!-- uscha:orientation-block:begin -->"
MARK = "## Orientation markers (non-negotiable)"   # present in BOTH template variants
TREES = (os.path.join("uscha-kit", ".claude", "skills"),)
res, why, TMPS = {}, {}, []


def gen(*argv):
    return subprocess.run([sys.executable, GEN] + list(argv), cwd=root,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"))


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def copy_tree():
    """A throwaway root holding exactly what the generator reads: tools/skill-blocks/,
    uscha-kit/VERSION (the block carries `uscha kit: X.Y.Z` since 2.2.0) and the 10 SKILL.md
    files, at the same relative paths. Copying the trees whole would drag in every asset those
    skills ship for no gain -- the generator opens nothing else."""
    d = tempfile.mkdtemp(prefix="uscha-dc-")
    TMPS.append(d)
    os.makedirs(os.path.join(d, "uscha-kit"))
    shutil.copyfile(os.path.join(kit, "VERSION"), os.path.join(d, "uscha-kit", "VERSION"))
    src_blocks = os.path.join(root, "tools", "skill-blocks")
    dst_blocks = os.path.join(d, "tools", "skill-blocks")
    os.makedirs(dst_blocks)
    for name in sorted(os.listdir(src_blocks)):
        shutil.copyfile(os.path.join(src_blocks, name), os.path.join(dst_blocks, name))
    with io.open(os.path.join(src_blocks, "skills.json"), encoding="utf-8") as fh:
        skills = sorted(json.load(fh))
    rels = []
    for tree in TREES:
        for skill in skills:
            rel = os.path.join(tree, skill, "SKILL.md")
            dst = os.path.join(d, rel)
            os.makedirs(os.path.dirname(dst))
            shutil.copyfile(os.path.join(root, rel), dst)
            rels.append(rel)
    return d, rels


def measure():
    # --- AC-DC-01: the live repo is generated-and-in-step, checked by the real command ---
    live = gen("--check")
    res["AC-DC-01"] = bool(live.returncode == 0 and "matches the template" in live.stdout)
    why["AC-DC-01"] = "rc=%s out=%r" % (live.returncode, live.stdout[-160:])

    # --- AC-DC-02: one word changed inside one region is a NAMED drift, and --check writes ---
    # nothing while saying so (a checker that repairs what it reports is not a checker).
    d, rels = copy_tree()
    control = gen("--check", "--root", d)
    target = rels[0]
    body = read(os.path.join(d, target))
    mutated = body.replace(MARK, MARK.replace("non-negotiable", "negotiable"), 1)
    with io.open(os.path.join(d, target), "w", encoding="utf-8", newline="") as fh:
        fh.write(mutated)
    before = dict((rel, read(os.path.join(d, rel))) for rel in rels)
    drift = gen("--check", "--root", d)
    after = dict((rel, read(os.path.join(d, rel))) for rel in rels)
    res["AC-DC-02"] = bool(
        control.returncode == 0 and mutated != body
        and drift.returncode == 1
        and target.replace(os.sep, "/") in drift.stdout
        and "region(s) differ" in drift.stdout
        and after == before)
    why["AC-DC-02"] = "control=%s drift=%s named=%s untouched=%s out=%r" % (
        control.returncode, drift.returncode, target.replace(os.sep, "/") in drift.stdout,
        after == before, drift.stdout[-200:])

    # --- AC-DC-03: an absent marker is a CONFIGURATION fault (exit 2), never a drift ---
    d2, rels2 = copy_tree()
    victim = rels2[0]
    lines = read(os.path.join(d2, victim)).split(chr(10))
    lines = [ln for ln in lines if ln.strip() != BEGIN]
    with io.open(os.path.join(d2, victim), "w", encoding="utf-8", newline="") as fh:
        fh.write(chr(10).join(lines))
    fault = gen("--check", "--root", d2)
    res["AC-DC-03"] = bool(fault.returncode == 2
                           and victim.replace(os.sep, "/") in fault.stdout
                           and "region(s) differ" not in fault.stdout)
    why["AC-DC-03"] = "rc=%s out=%r" % (fault.returncode, fault.stdout[-200:])

    # --- AC-DC-04: docs/adr/INDEX.md is the map over a FLAT folder, so nothing but a check ---
    # keeps it a true one. It claims to cover every decision and to copy each status verbatim;
    # both are mechanical. ADR-041 shipped in 1.96.0 with no row at all, and 1.97.0 first put
    # its amendment in the INDEX row only -- an index that says something its source does not.
    adr_dir = os.path.join(root, "docs", "adr")
    index = os.path.join(adr_dir, "INDEX.md")
    problems = []
    if not os.path.isfile(index):
        problems.append("INDEX.md missing")
    else:
        rows = {}
        for ln in read(index).split(chr(10)):
            m = re.match(r"\|\s*\[\*\*(ADR-\d+)\*\*\]\(([^)]+)\)", ln)
            if not m:
                continue
            cells = [c.strip() for c in ln.strip().strip("|").split(" | ")]
            rows.setdefault(m.group(1), []).append((m.group(2), cells[-1].strip("| ").strip()))
        files = sorted(f for f in os.listdir(adr_dir)
                       if f.startswith("ADR-") and f.endswith(".md"))
        for f in files:
            aid = f[:7]
            got = rows.get(aid) or []
            if len(got) != 1:
                problems.append("%s: %d row(s), expected exactly 1" % (aid, len(got)))
                continue
            link, cell = got[0]
            if link != f:
                problems.append("%s: row links %r, file is %r" % (aid, link, f))
            elif not os.path.isfile(os.path.join(adr_dir, link)):
                problems.append("%s: row link does not resolve" % aid)
            ms = re.search(r"(?m)^##\s*Status:\s*(.+?)\s*$", read(os.path.join(adr_dir, f)))
            want = ms.group(1) if ms else None
            if want is None:
                problems.append("%s: no '## Status:' line to copy" % aid)
            elif cell != want:
                problems.append("%s: row status %r != ADR status %r" % (aid, cell, want))
        for aid in sorted(set(rows) - set(f[:7] for f in files)):
            problems.append("%s: row with no ADR file" % aid)
    res["AC-DC-04"] = not problems
    why["AC-DC-04"] = "; ".join(problems[:4]) or "clean"


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".dc-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
