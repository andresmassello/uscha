import io, os, re, shlex, shutil, subprocess, sys, tempfile
kit, root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
EN = os.path.join(root, "docs", "FIRST-USE-EN.md")
ES = os.path.join(root, "docs", "FIRST-USE.md")
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py").replace(chr(92), "/")
INST = os.path.join(kit, "install-uscha.py").replace(chr(92), "/")
BT = chr(96) * 3
SKILL_RE = re.compile(chr(96) + r"/uscha-([a-z-]+)" + chr(96))
TIME_RE = re.compile(r"(\d[^\n]{0,24}(minutes|minutos|minute|minuto))"
                     r"|((minutes|minutos|minute|minuto)[^\n]{0,24}\d)", re.I)
res, why, TMPS = {}, {}, []


def read(path):
    with io.open(path, encoding="utf-8") as fh:
        return fh.read()


def fences(text):
    """(language, [lines]) for every fenced block, in document order."""
    out, lang, buf, inside = [], None, [], False
    for line in text.split(chr(10)):
        if line.startswith(BT):
            if inside:
                out.append((lang, buf))
                buf, inside = [], False
            else:
                lang, inside = line[3:].strip(), True
            continue
        if inside:
            buf.append(line)
    return out


def commands(text):
    """Every non-blank, non-comment line inside a bash fence."""
    out = []
    for lang, buf in fences(text):
        if lang != "bash":
            continue
        for line in buf:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                out.append(stripped)
    return out


def tmp():
    d = tempfile.mkdtemp(prefix="uscha-fu-")
    TMPS.append(d)
    return d


def measure():
    en, es = read(EN), read(ES)

    # --- AC-FU-01: reachable from README and BOTH homepages ---------------------------------
    surfaces = {
        "README.md": "docs/FIRST-USE-EN.md",
        os.path.join("site", "index.html"): "docs/FIRST-USE-EN.md",
        os.path.join("site", "es", "index.html"): "docs/FIRST-USE.md",
    }
    missing = []
    for rel, needle in surfaces.items():
        try:
            body = read(os.path.join(root, rel))
        except OSError:
            missing.append(rel + " (unreadable)")
            continue
        if needle not in body:
            missing.append(rel + " -> " + needle)
    res["AC-FU-01"] = not missing
    why["AC-FU-01"] = "missing links: %r" % (missing,)

    # --- AC-FU-02: the page's own engine/installer commands still exit 0 ---------------------
    # In scope: the lines that drive the ENGINE (through the QL variable the guide defines) or
    # the INSTALLER. Out of scope, and NAMED rather than dropped: npx (it reaches the npm
    # registry), cd, pytest, and the /uscha-* agent invocations -- no agent runs in this suite.
    cmds = commands(en)
    binding = [c for c in cmds if c.startswith("QL=")]
    in_scope, excluded = [], []
    for c in cmds:
        if c.startswith("QL="):
            excluded.append(c + "   [variable binding; rebound to the kit under test]")
        elif " test-run " in c:
            # 2.10.0 (ADR-055): test-run EXECUTES the project's declared test command -- pytest
            # here, which is out of scope for the same reason the pytest line was
            excluded.append(c + "   [runs the project's declared test command (pytest)]")
        elif ('"$QL"' in c) or ("install-uscha.py" in c):
            in_scope.append(c)
        elif c.startswith("/uscha-"):
            excluded.append(c + "   [agent-skill invocation; no agent is exercised here]")
        elif c.startswith("npx "):
            excluded.append(c + "   [reaches the npm registry]")
        else:
            excluded.append(c + "   [neither the engine nor the installer]")
    proj = os.path.join(tmp(), "backend-api")
    os.makedirs(proj)
    with io.open(os.path.join(proj, "pyproject.toml"), "w", encoding="utf-8") as fh:
        fh.write("[project]" + chr(10) + 'name = "backend-api"' + chr(10)
                 + 'version = "0.1.0"' + chr(10))
    # uscha init is the SETUP step -- the same installer code path the guide npx line routes
    # to. It has to succeed for the extracted engine lines to have a config to read.
    setup = subprocess.run([sys.executable, INST, "init", "--repo", proj],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, cwd=proj)
    ran, failed = [], []
    if setup.returncode == 0 and binding and len(in_scope) >= 3:
        for c in in_scope:
            line = c.replace('"$QL"', ENG).replace("$QL", ENG)
            argv = shlex.split(line, posix=True)
            if argv and argv[0] in ("python", "python3"):
                argv[0] = sys.executable
            elif argv and argv[0].endswith("install-uscha.py"):
                argv = [sys.executable] + argv
            out = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 universal_newlines=True, cwd=proj)
            ran.append((c, out.returncode))
            if out.returncode != 0:
                failed.append((c, out.returncode, out.stdout[-200:]))
    res["AC-FU-02"] = bool(setup.returncode == 0 and binding and len(in_scope) >= 3 and not failed)
    why["AC-FU-02"] = ("setup rc=%s binding=%s in_scope=%d failed=%r | excluded: %s"
                       % (setup.returncode, bool(binding), len(in_scope), failed,
                          " ; ".join(excluded)))

    # --- AC-FU-03: the three routes name skills that exist -----------------------------------
    named = sorted(set(SKILL_RE.findall(en)) | set(SKILL_RE.findall(es)))
    absent = [n for n in named
              if not os.path.isfile(os.path.join(kit, ".claude", "skills", "uscha-" + n, "SKILL.md"))]
    required = ("discovery", "adr-refine", "characterize", "devloop")
    lacking = [n for n in required if n not in named]
    res["AC-FU-03"] = not absent and not lacking
    why["AC-FU-03"] = "named=%r absent=%r lacking=%r" % (named, absent, lacking)

    # --- AC-FU-04: the twins agree, and every fence renders under 120 columns -----------------
    fen_en, fen_es = fences(en), fences(es)
    langs_ok = [l for l, _ in fen_en] == [l for l, _ in fen_es]
    cmds_ok = commands(en) == commands(es)
    wide = []
    for label, blocks in (("EN", fen_en), ("ES", fen_es)):
        for lang, buf in blocks:
            for line in buf:
                if len(line) > 120:
                    wide.append((label, lang, len(line)))
    res["AC-FU-04"] = bool(len(fen_en) == len(fen_es) and langs_ok and cmds_ok and not wide)
    why["AC-FU-04"] = ("fences %d/%d langs=%s cmds=%s wide=%r"
                       % (len(fen_en), len(fen_es), langs_ok, cmds_ok, wide))

    # --- AC-FU-05: no completion-time promise in either twin ---------------------------------
    hits = []
    for label, body in (("EN", en), ("ES", es)):
        for m in TIME_RE.finditer(body):
            hits.append((label, m.group(0)))
    res["AC-FU-05"] = not hits
    why["AC-FU-05"] = "time promises: %r" % (hits,)

    # --- AC-FU-06: the readiness transcripts are the ENGINE's sentence, still -----------------
    # The page promises real output. It was carrying the pre-2.2.0 `narrated-only` line months
    # after ADR-046 and ADR-047 widened it: a claim of real output is only worth what a machine
    # can re-check, so this case re-derives the sentence from the engine and compares.
    # Normalised for two things and nothing else: the ID LIST (the guide's fixture is not this
    # fixture) and WHITESPACE, which is how the guide's wrap convention is undone.
    def records(buf):
        """A text fence split into the records readiness prints: a line at indent <= 2 opens
        one, deeper lines are the wrapped continuations of it. Whitespace is collapsed."""
        out, cur = [], None
        for line in buf:
            if not line.strip():
                continue
            if len(line) - len(line.lstrip()) <= 2:
                if cur is not None:
                    out.append(" ".join(cur.split()))
                cur = line
            elif cur is not None:
                cur = cur + " " + line
        if cur is not None:
            out.append(" ".join(cur.split()))
        return out

    HEAD = "! narrated-only:"

    def sentence(record):
        """the record with its ID LIST replaced -- what is compared is the SENTENCE."""
        rest = record[len(HEAD):].split(" " + chr(8212) + " ", 1)
        return HEAD + " <ids> " + chr(8212) + " " + (rest[1] if len(rest) > 1 else "")

    # the engine's own line, MEASURED: a ticked criterion with no evidence anywhere
    fix = tmp()
    os.makedirs(os.path.join(fix, "app"))
    with io.open(os.path.join(fix, "uscha.config.json"), "w", encoding="utf-8") as fh:
        fh.write('{"version": "1.0.0", "project": "fu",'
                 ' "defaults": {"acceptance_file": "ACCEPTANCE.md"},'
                 ' "repos": [{"name": "app", "path": "app", "type": "python"}]}' + chr(10))
    with io.open(os.path.join(fix, "ACCEPTANCE.md"), "w", encoding="utf-8") as fh:
        fh.write("# ACCEPTANCE" + chr(10) + chr(10) + "- [x] AC-01 - one" + chr(10))
    subprocess.run([sys.executable, ENG, "init", "--config", "uscha.config.json",
                    "--out", "L.json"], cwd=fix, stdout=subprocess.PIPE,
                   stderr=subprocess.STDOUT, universal_newlines=True)
    # decoded as UTF-8 on BOTH ends: the sentence carries an em dash, and letting the child's
    # bytes come back through the locale codec turns it into a different character on Windows
    # -- a comparison that then fails for a reason nobody wrote down.
    rr = subprocess.run([sys.executable, ENG, "readiness", "--ledger", "L.json"], cwd=fix,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        universal_newlines=True, encoding="utf-8", errors="replace",
                        env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    live = [sentence(" ".join(ln.split()))
            for ln in rr.stdout.split(chr(10)) if ln.strip().startswith(HEAD)]
    p6 = []
    if len(live) != 1:
        p6.append("the engine printed %d narrated-only lines on the fixture: %r"
                  % (len(live), rr.stdout[-200:]))
    else:
        for label, body in (("EN", en), ("ES", es)):
            shown = [sentence(r) for _lang, buf in fences(body) for r in records(buf)
                     if r.startswith(HEAD)]
            if not shown:
                p6.append("%s shows no narrated-only transcript at all" % label)
            for got in shown:
                if got != live[0]:
                    p6.append("%s prints a sentence the engine no longer does: %r != %r"
                              % (label, got, live[0]))
    res["AC-FU-06"] = not p6
    why["AC-FU-06"] = "; ".join(p6[:3]) or ("both twins print the sentence this engine prints: "
                                            + (live[0] if live else "?"))


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".fu-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
