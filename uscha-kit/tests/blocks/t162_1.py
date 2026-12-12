import io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
GEN = os.path.join(root, "tools", "gen-skill-blocks.py")
INSTALLER = os.path.join(kit, "install-uscha.py")
PREV_TAG = "v2.1.0"
MARK = re.compile(r"uscha kit:\s*(\d+\.\d+\.\d+)")
# The NAMESPACED name the installer writes the kit version under (2.2.0). It was the bare
# `VERSION` until the fresh review; AC-SK-08 is why it is not any more.
COPY_NAME = ".uscha-kit-VERSION"
BEGIN = "<!-- uscha:orientation-block:begin -->"
END = "<!-- uscha:orientation-block:end -->"
TREES = (os.path.join("uscha-kit", ".claude", "skills"),)
NL = chr(10)
res, why, TMPS = {}, {}, []


def tmp():
    d = tempfile.mkdtemp(prefix="uscha-sk-")
    TMPS.append(d)
    return d


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def write(path, body):
    dd = os.path.dirname(path)
    if dd and not os.path.isdir(dd):
        os.makedirs(dd)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8",
                           errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def gen(*argv):
    return subprocess.run([sys.executable, GEN] + list(argv), cwd=root, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))


def doctor(cwd, argv, engine=None):
    return subprocess.run([sys.executable, engine or ENG, "doctor"] + list(argv), cwd=cwd,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace",
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"))


def gen_root():
    """A throwaway root holding what the generator reads: the templates, uscha-kit/VERSION and
    the 10 SKILL.md files. Same shape T152 uses -- the generator opens nothing else."""
    d = tmp()
    write(os.path.join(d, "uscha-kit", "VERSION"), read(os.path.join(kit, "VERSION")))
    src_blocks = os.path.join(root, "tools", "skill-blocks")
    for name in sorted(os.listdir(src_blocks)):
        write(os.path.join(d, "tools", "skill-blocks", name),
              read(os.path.join(src_blocks, name)))
    with io.open(os.path.join(src_blocks, "skills.json"), encoding="utf-8") as fh:
        skills = sorted(json.load(fh))
    rels = []
    for tree in TREES:
        for skill in skills:
            rel = os.path.join(tree, skill, "SKILL.md")
            write(os.path.join(d, rel), read(os.path.join(root, rel)))
            rels.append(rel)
    return d, rels


def plant(version, skills=("uscha-devloop", "uscha-status"), marker=True):
    """An install root shaped like the installer's output, stamped with `version` (or with the
    pre-2.2.0 shape -- a block carrying no marker at all -- when marker is False)."""
    d = tmp()
    stamp = ("<!-- uscha kit: " + version + " -->" + NL) if marker else ""
    for s in skills:
        write(os.path.join(d, s, "SKILL.md"),
              "---" + NL + "name: " + s + NL + "---" + NL + NL
              + BEGIN + NL + stamp + "block" + NL + END + NL)
    return d


def rows(out):
    try:
        return json.loads(out).get("skills_installed") or []
    except ValueError:
        return []


def measure():
    kit_version = read(os.path.join(kit, "VERSION")).strip().split()[-1]

    # --- AC-SK-01: every rendered block carries the kit version, and it is RENDERED ---------
    # The 9 runtime files must agree with uscha-kit/VERSION, and the stamp must come from the
    # ONE template -- 9 hand-typed version strings would be the duplication 1.97.0 removed,
    # wearing a new hat.
    tpl = [read(os.path.join(root, "tools", "skill-blocks", n))
           for n in ("orientation-block.md", "orientation-block-short.md")]
    seen, bad = [], []
    for tree in TREES:
        for skill in sorted(os.listdir(os.path.join(root, tree))):
            path = os.path.join(root, tree, skill, "SKILL.md")
            if not os.path.isfile(path):
                continue
            body = read(path)
            if BEGIN not in body:
                continue
            region = body.split(BEGIN, 1)[1].split(END, 1)[0]
            m = MARK.search(region)
            seen.append(path)
            if m is None:
                bad.append(skill + ": no `uscha kit:` marker in the generated region")
            elif m.group(1) != kit_version:
                bad.append("%s: block says %s, VERSION says %s"
                           % (skill, m.group(1), kit_version))
    res["AC-SK-01"] = bool(len(seen) == 10 and not bad
                           and all("{{version}}" in t for t in tpl))
    why["AC-SK-01"] = "files=%d templated=%s %s" % (
        len(seen), [("{{version}}" in t) for t in tpl], "; ".join(bad[:3]) or "all in step")

    # --- AC-SK-02: --check goes RED when VERSION moves and the blocks do not ----------------
    d, rels = gen_root()
    control = gen("--check", "--root", d)
    write(os.path.join(d, "uscha-kit", "VERSION"), "uscha-kit 99.0.0" + NL)
    before = dict((rel, read(os.path.join(d, rel))) for rel in rels)
    drift = gen("--check", "--root", d)
    after = dict((rel, read(os.path.join(d, rel))) for rel in rels)
    fix = gen("--root", d)
    stamped = []
    for rel in rels:
        m = MARK.search(read(os.path.join(d, rel)))
        stamped.append(m.group(1) if m else None)
    green = gen("--check", "--root", d)
    res["AC-SK-02"] = bool(
        control.returncode == 0 and drift.returncode == 1
        and "region(s) differ" in drift.stdout and len(rels) == 10
        and after == before                      # a checker that repaired it is not a checker
        and fix.returncode == 0 and green.returncode == 0
        and stamped == ["99.0.0"] * 10)
    why["AC-SK-02"] = "control=%s drift=%s fix=%s green=%s stamps=%s" % (
        control.returncode, drift.returncode, fix.returncode, green.returncode,
        sorted(set(stamped)))

    # --- AC-SK-03: doctor reports outdated with BOTH versions, and current, exit 0 both -----
    work = tmp()
    old_root = plant("1.54.0")
    new_root = plant(kit_version)
    r_old = doctor(work, ["--installed", old_root, "--json"])
    r_new = doctor(work, ["--installed", new_root, "--json"])
    r_txt = doctor(work, ["--installed", old_root])
    ro = rows(r_old.stdout)
    rn = rows(r_new.stdout)
    res["AC-SK-03"] = bool(
        r_old.returncode == 0 and r_new.returncode == 0 and r_txt.returncode == 0
        and len(ro) == 1 and ro[0]["status"] == "outdated"
        and ro[0]["installed"] == "1.54.0" and ro[0]["kit"] == kit_version
        and len(rn) == 1 and rn[0]["status"] == "current"
        and rn[0]["installed"] == kit_version
        and "SKILLS OUTDATED" in r_txt.stdout
        and "1.54.0" in r_txt.stdout and kit_version in r_txt.stdout
        and "Traceback" not in r_txt.stdout)
    why["AC-SK-03"] = "rc=(%s,%s,%s) old=%r new=%r" % (
        r_old.returncode, r_new.returncode, r_txt.returncode,
        ro[:1], rn[:1])

    # --- AC-SK-04: a missing install dir is `not installed`, never an error -----------------
    gone = os.path.join(tmp(), "no-such-root")
    empty = tmp()
    r_abs = doctor(work, ["--installed", gone, "--installed", empty, "--json"])
    ra = rows(r_abs.stdout)
    res["AC-SK-04"] = bool(
        r_abs.returncode == 0 and len(ra) == 2
        and all(x["status"] == "not installed" and x["installed"] is None for x in ra)
        and "Traceback" not in r_abs.stdout
        and "error" not in json.loads(r_abs.stdout)["verdict"].lower())
    why["AC-SK-04"] = "rc=%s rows=%r" % (r_abs.returncode, ra)

    # --- AC-SK-05: a block with NO marker is outdated with a NAMED absence, never a version -
    # Every install that predates 2.2.0 looks like this. Reporting it as `current` would be the
    # silent green the field case already paid for; inventing a number for it would be worse.
    pre = plant("unused", marker=False)
    r_pre = doctor(work, ["--installed", pre, "--json"])
    rp = rows(r_pre.stdout)
    res["AC-SK-05"] = bool(
        r_pre.returncode == 0 and len(rp) == 1 and rp[0]["status"] == "outdated"
        and rp[0]["installed"] is None and sorted(rp[0]["unmarked"]) == [
            "uscha-devloop", "uscha-status"]
        and "SKILLS OUTDATED" in doctor(work, ["--installed", pre]).stdout)
    why["AC-SK-05"] = "rc=%s row=%r" % (r_pre.returncode, rp[:1])

    # --- AC-SK-06: the RED PROBE -- the PREV_TAG engine cannot answer the question ----------
    prev = git_show(PREV_TAG + ":uscha-kit/skills/uscha-devloop/qa_ledger.py")
    if prev is None:
        res["AC-SK-06"] = None
        why["AC-SK-06"] = PREV_TAG + " engine not reachable (no git, or a shallow clone)"
    else:
        old_eng = os.path.join(tmp(), "prev_engine.py")
        write(old_eng, prev)
        p_flag = doctor(work, ["--installed", old_root, "--json"], engine=old_eng)
        p_bare = doctor(work, ["--json"], engine=old_eng)
        try:
            bare = json.loads(p_bare.stdout)
        except ValueError:
            bare = {}
        res["AC-SK-06"] = bool(
            p_flag.returncode != 0 and "--installed" in p_flag.stdout
            and "skills_installed" not in bare)
        why["AC-SK-06"] = "flag rc=%s keys=%s out=%r" % (
            p_flag.returncode, sorted(bare), p_flag.stdout[-120:])

    # --- AC-SK-07: a REAL install answers the question, and without the copy it does not -----
    # Found by running the first-use guide end to end (U-05): every planted fixture above
    # passes while the thing a reader actually does -- install, then doctor -- reported
    # "kit VERSION not readable ... UNMEASURED". The installed skills carried their marker;
    # the KIT side of the comparison was missing, because nothing put uscha-kit/VERSION where
    # an installed engine could reach it. So this case installs for real and reads the
    # INSTALLED engine, which is the only shape that could have caught it.
    home = tmp()
    inst = subprocess.run(
        [sys.executable, INSTALLER, "install", "--target", "claude", "--home", home],
        cwd=home, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace",
        env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    sroot = os.path.join(home, ".claude", "skills")
    ieng = os.path.join(sroot, "uscha-devloop", "qa_ledger.py")
    if inst.returncode != 0 or not os.path.isfile(ieng):
        res["AC-SK-07"] = None
        why["AC-SK-07"] = "install did not complete (rc=%s): %s" % (
            inst.returncode, inst.stdout[-160:])
    else:
        r_in = doctor(home, ["--installed", sroot, "--json"], engine=ieng)
        try:
            got = json.loads(r_in.stdout)
        except ValueError:
            got = {}
        ri = (got.get("skills_installed") or [{}])[0]
        vfile = os.path.join(sroot, COPY_NAME)
        copied = os.path.isfile(vfile)
        green = bool(r_in.returncode == 0 and copied
                     and got.get("kit_version") == kit_version
                     and ri.get("status") == "current")
        # the RED PROBE for this case: delete every source this engine can reach inside the
        # install tree and the SAME engine over the SAME tree must go back to UNMEASURED,
        # naming the directories it read. A green half alone would not prove the copy is what
        # answers the question. Since 2.2.0 there are TWO of them here -- the namespaced copy
        # and `uscha-install.json`'s `version` -- and a probe that removed only the first would
        # be silently answered by the second. (The kit checkout is not a third: this is a COPY
        # install, so no link leads back to it.) Guarded on `copied`, so an installer that
        # writes NO copy reports this case as a named red instead of dying on the remove --
        # which is exactly how the 2.1.0 installer behaves, and a crash there would report the
        # failure as a broken block, not a broken install.
        after, r_text, red = {}, None, False
        if copied:
            os.remove(vfile)
            marker9 = os.path.join(home, ".claude", "uscha-install.json")
            if os.path.isfile(marker9):
                os.remove(marker9)
            r_gone = doctor(home, ["--installed", sroot, "--json"], engine=ieng)
            try:
                after = json.loads(r_gone.stdout)
            except ValueError:
                after = {}
            r_text = doctor(home, ["--installed", sroot], engine=ieng)
            red = bool(after.get("kit_version") is None
                       and (after.get("skills_installed") or [{}])[0].get("status") == "unknown"
                       and "looked in:" in r_text.stdout
                       and sroot.replace("/", os.sep) in r_text.stdout)
        res["AC-SK-07"] = green and red
        why["AC-SK-07"] = "copied=%s green=%s red=%s kit=%r->%r status=%r" % (
            copied, green, red, got.get("kit_version"), after.get("kit_version"),
            ri.get("status"))

    # --- AC-SK-08: the installer owns its own prefix, and NOTHING else ----------------------
    # The copy AC-SK-07 introduced was called `VERSION` -- a bare, shared name written into a
    # directory the kit does not own. Whatever else lived under it in `~/.claude/skills/` was
    # overwritten by an install and DELETED by an uninstall. So a foreign file is planted
    # under that exact name and must come back byte-identical from both halves of the cycle.
    # The RED PROBE is the old behaviour itself: an installer that still wrote `VERSION` would
    # clobber it here, which is what this case exists to make impossible to reintroduce.
    home8 = tmp()
    sroot8 = os.path.join(home8, ".claude", "skills")
    foreign = os.path.join(sroot8, "VERSION")
    FOREIGN_BODY = "other 4.2.1" + NL
    write(foreign, FOREIGN_BODY)
    p8 = []
    i8 = subprocess.run(
        [sys.executable, INSTALLER, "install", "--target", "claude", "--home", home8],
        cwd=home8, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace",
        env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    if i8.returncode != 0:
        res["AC-SK-08"] = None
        why["AC-SK-08"] = "install did not complete (rc=%s): %s" % (
            i8.returncode, i8.stdout[-160:])
    else:
        if not os.path.isfile(os.path.join(sroot8, COPY_NAME)):
            p8.append("the installer wrote no %s beside the skills" % COPY_NAME)
        if not os.path.isfile(foreign) or read(foreign) != FOREIGN_BODY:
            p8.append("install overwrote the foreign VERSION: %r"
                      % (read(foreign) if os.path.isfile(foreign) else None))
        u8 = subprocess.run(
            [sys.executable, INSTALLER, "uninstall", "--target", "claude", "--home", home8],
            cwd=home8, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace",
            env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        if u8.returncode != 0:
            p8.append("uninstall rc=%s: %s" % (u8.returncode, u8.stdout[-120:]))
        if not os.path.isfile(foreign) or read(foreign) != FOREIGN_BODY:
            p8.append("uninstall DELETED the foreign VERSION: %r"
                      % (read(foreign) if os.path.isfile(foreign) else None))
        if os.path.isfile(os.path.join(sroot8, COPY_NAME)):
            p8.append("uninstall left the kit's own %s behind" % COPY_NAME)
        res["AC-SK-08"] = not p8
        why["AC-SK-08"] = "; ".join(p8[:3]) or ("a foreign VERSION survives install and "
                                                "uninstall byte-identically; the kit's own "
                                                "copy is written and removed")

    # --- AC-SK-09: a LINK install resolves the kit it points into ---------------------------
    # Under --mode link the installed skill directory is a junction/symlink into the kit
    # checkout. The walk-up used to start at abspath(__file__), so it climbed the AGENT's tree
    # and could only ever find what the installer had copied there -- the kit on the other end
    # of the link was unreachable. It starts at realpath now. Measured with the copy AND the
    # install marker removed, so the only source left is the kit root the link points into: an
    # abspath walk answers from the install home, or not at all.
    home9 = tmp()
    i9 = subprocess.run(
        [sys.executable, INSTALLER, "install", "--target", "claude", "--home", home9,
         "--mode", "link"],
        cwd=home9, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace",
        env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    sroot9 = os.path.join(home9, ".claude", "skills")
    ieng9 = os.path.join(sroot9, "uscha-devloop", "qa_ledger.py")
    if i9.returncode != 0 or not os.path.isfile(ieng9):
        # no junction/symlink privilege on this machine -> UNMEASURED, never a silent pass
        res["AC-SK-09"] = None
        why["AC-SK-09"] = "link install did not complete (rc=%s): %s" % (
            i9.returncode, i9.stdout[-160:])
    else:
        for leftover in (os.path.join(sroot9, COPY_NAME),
                         os.path.join(home9, ".claude", "uscha-install.json")):
            if os.path.isfile(leftover):
                os.remove(leftover)
        probe = os.path.join(tmp(), "probe.py")
        write(probe,
              "import importlib.util, json, sys" + NL
              + "spec = importlib.util.spec_from_file_location('ql_probe', sys.argv[1])" + NL
              + "m = importlib.util.module_from_spec(spec)" + NL
              + "spec.loader.exec_module(m)" + NL
              + "v, where = m._engine_kit_version()" + NL
              + "print(json.dumps({'v': v, 'where': where}))" + NL)
        r9 = subprocess.run([sys.executable, probe, os.path.join(os.path.dirname(ieng9), "_qa_ledger_impl.py")], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace",
                            env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        try:
            got9 = json.loads(r9.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            got9 = {}
        p9 = []
        if got9.get("v") != kit_version:
            p9.append("the link install cannot read its kit version: %r (%s)"
                      % (got9.get("v"), r9.stdout[-120:]))
        where9 = got9.get("where")
        if not isinstance(where9, str) or os.path.realpath(where9) != os.path.realpath(kit):
            p9.append("resolved from %r, expected the kit checkout %r -- an abspath walk "
                      "answers from the install home" % (where9, kit))
        res["AC-SK-09"] = not p9
        why["AC-SK-09"] = "; ".join(p9[:3]) or ("a link install with no copy and no marker "
                                                "resolves the kit through realpath")


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".sk-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
