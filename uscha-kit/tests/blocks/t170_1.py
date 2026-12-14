import ast, io, json, os, shutil, stat, subprocess, sys, tarfile, tempfile
kit, root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
INSTALLER = os.path.join(kit, "install-uscha.py")
NL = chr(10)
# the release before this one: the SHIPPED PROBE (AC-IX-10) runs its installer out of git. Pin
# the TAG, never HEAD -- in the release ritual HEAD becomes the NEW installer once X is committed.
PREV_TAG = "v2.6.0"
SKILLS = ("uscha-discovery", "uscha-adr-refine", "uscha-reverse-discovery", "uscha-characterize",
          "uscha-devloop", "uscha-sysdoc", "uscha-rubric", "uscha-mirador", "uscha-status", "uscha-exec-deck")
ORDER_NOTE = "the kit default order; your project" + chr(39) + "s risk profile may need fewer"
BUILTIN_ROW = "code-review    builtin-assumed -- assumed, harness-provided, not measured"
ENGRAM_MISSING = "engram (optional -- uscha does not require it): missing"
ENGRAM_PRESENT = "engram (optional -- uscha does not require it): present"
COMMANDS = ("claude plugin marketplace add Gentleman-Programming/engram",
            "claude plugin install engram",
            "engram setup claude-code")
BINARY_NOTE = "The engram binary itself is a separate download."
NOT_WIRED = "binary found, not wired into Claude"
CANNOT = "could not check extras"
TMPS = []
res, why = {}, {}


def tmp(prefix="uscha-ix-"):
    d = tempfile.mkdtemp(prefix=prefix)
    TMPS.append(d)
    return d


def write(path, body):
    dd = os.path.dirname(path)
    if dd and not os.path.isdir(dd):
        os.makedirs(dd)
    with io.open(path, "w", encoding="utf-8", newline=NL) as fh:
        fh.write(body)


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def env_for(home, path_dir=None, config_dir=None):
    """An ISOLATED environment: HOME/USERPROFILE at the case home, CLAUDE_CONFIG_DIR dropped (a
    value inherited from the dev box would point the resolver back at the real machine) unless
    the case sets it, and PATH at an empty directory so the engram binary probe is the CASE, not
    the machine running the suite. The installer is run by absolute interpreter path."""
    env = dict(os.environ, HOME=home, USERPROFILE=home, PYTHONIOENCODING="utf-8",
               PATH=path_dir or tmp("uscha-ix-path-"))
    env.pop("CLAUDE_CONFIG_DIR", None)
    # a harness that sets it hides the Windows cwd lookup the AC-IX-08 binary case must exercise
    # (os.environ upper-cases its keys on Windows, so the match ignores case)
    for k in [k for k in env if k.upper() == "NODEFAULTCURRENTDIRECTORYINEXEPATH"]:
        del env[k]
    if config_dir:
        env["CLAUDE_CONFIG_DIR"] = config_dir
    return env


def inst(argv, home, installer=None, path_dir=None, config_dir=None, cwd=None):
    return subprocess.run([sys.executable, installer or INSTALLER] + list(argv),
                          cwd=cwd or tmp("uscha-ix-cwd-"),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          encoding="utf-8", errors="replace",
                          env=env_for(home, path_dir, config_dir))


def install(home, *extra, **kw):
    return inst(["install", "--target", "claude", "--home", home] + list(extra), home, **kw)


def as_json(proc):
    try:
        return json.loads(proc.stdout)
    except ValueError:
        return {}


def lines_of(proc):
    return [ln.strip() for ln in proc.stdout.splitlines()]


def tool_row(proc, tool):
    for ln in lines_of(proc):
        if ln.startswith(tool + " "):
            return ln
    return ""


def files_in_place(home):
    sk = os.path.join(home, ".claude", "skills")
    missing = [s for s in SKILLS if not os.path.isfile(os.path.join(sk, s, "SKILL.md"))]
    if not os.path.isfile(os.path.join(home, ".claude", "uscha-install.json")):
        missing.append("uscha-install.json")
    return missing


def empty_home_problems(proc, home):
    """The AC-IX-01 contract over one install run on an EMPTY home. Shared with the RED PROBE
    (AC-IX-09), which must find problems here when detection is forced to report present."""
    p = []
    ls = lines_of(proc)
    if proc.returncode != 0:
        p.append("exit %s, expected 0" % proc.returncode)
    if not any(ORDER_NOTE in ln for ln in ls):
        p.append("the kit-default-order note is absent")
    for tool in ("judgment-day", "improve"):
        row = tool_row(proc, tool)
        if not row.endswith(" MISSING"):
            p.append("%s row %r is not MISSING" % (tool, row))
    if BUILTIN_ROW not in ls:
        p.append("code-review is not reported builtin-assumed/not measured: %r"
                 % tool_row(proc, "code-review"))
    if ENGRAM_MISSING not in ls:
        p.append("engram is not reported missing")
    for c in COMMANDS:
        if c not in ls:
            p.append("command %r not printed" % c)
    if BINARY_NOTE not in ls:
        p.append("the separate-download note is absent")
    if any(CANNOT in ln for ln in ls):
        p.append("detection failed on a clean home: %r" % [ln for ln in ls if CANNOT in ln])
    gone = files_in_place(home)
    if gone:
        p.append("install incomplete: %s" % gone)
    sk = os.path.join(home, ".claude", "skills")
    # every skill DIRECTORY (the kit also drops its .uscha-kit-VERSION file there)
    landed = (set(n for n in os.listdir(sk) if os.path.isdir(os.path.join(sk, n)))
              if os.path.isdir(sk) else set())
    if landed != set(SKILLS):
        p.append("skills/ is not exactly the ten kit skill dirs: extra %r, missing %r"
                 % (sorted(landed - set(SKILLS)), sorted(set(SKILLS) - landed)))
    return p


def plant_engram_plugin(home, enabled=True, v1=False, mcp=True, stale=False):
    """A fabricated installed engram plugin under an isolated home -- it NEVER references the
    real machine's plugins. Ships the .mcp.json a real engram plugin carries. stale=True leaves
    the registry naming an installPath that does not exist on disk."""
    ip = os.path.join(home, ".claude", "plugins", "cache", "engram", "engram", "0.1.0")
    if not stale:
        os.makedirs(ip)
    if mcp and not stale:
        write(os.path.join(ip, ".mcp.json"),
              json.dumps({"mcpServers": {"engram": {"command": "engram", "args": ["mcp"]}}}))
    rec = {"scope": "user", "installPath": ip, "version": "0.1.0"}
    write(os.path.join(home, ".claude", "plugins", "installed_plugins.json"),
          json.dumps({"version": 1 if v1 else 2,
                      "plugins": {"engram@engram": rec if v1 else [rec]}}))
    write(os.path.join(home, ".claude", "settings.json"),
          json.dumps({"enabledPlugins": {"engram@engram": bool(enabled)}}))


def kit_copy(mutate=None):
    """The working kit (tests excluded) copied to a temp dir, optionally with one file rewritten:
    the injected-failure case and the RED PROBE run a COPY, never the tree under test."""
    dest = os.path.join(tmp("uscha-ix-kit-"), "uscha-kit")
    shutil.copytree(kit, dest, ignore=shutil.ignore_patterns("tests", "__pycache__", "reports"))
    if mutate:
        rel, old, new = mutate
        path = os.path.join(dest, rel)
        body = read(path)
        if body.count(old) != 1:
            return None
        with io.open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(body.replace(old, new))
    return os.path.join(dest, "install-uscha.py")


def old_kit_installer():
    """The kit as it shipped at PREV_TAG, via git archive. None (no git, a shallow clone, an
    extracted kit) is UNMEASURED, never a silent pass."""
    dest = tmp("uscha-ix-old-")
    try:
        proc = subprocess.run(["git", "-C", root, "archive", PREV_TAG, "uscha-kit"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError:
        return None
    if proc.returncode != 0 or not proc.stdout:
        return None
    try:
        tf = tarfile.open(fileobj=io.BytesIO(proc.stdout))
        try:
            tf.extractall(dest, filter="data")
        except TypeError:
            tf.extractall(dest)   # Python < 3.12: no filter= kwarg
    except (tarfile.TarError, OSError):
        return None
    old = os.path.join(dest, "uscha-kit", "install-uscha.py")
    return old if os.path.isfile(old) else None


def engram_signals(proc):
    eg = (as_json(proc).get("extras") or {}).get("engram") or {}
    return eg.get("present"), eg.get("signals") or {}


def fake_bin(sentinel):
    """claude and engram stand-ins that record ANY invocation: if the installer ever ran one of
    the commands it prints, the sentinel would exist."""
    d = tmp("uscha-ix-fakebin-")
    for name in ("claude", "engram"):
        sh = os.path.join(d, name)
        write(sh, "#!/bin/sh" + NL + "echo " + name + " >> " + json.dumps(sentinel) + NL)
        os.chmod(sh, os.stat(sh).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        write(os.path.join(d, name + ".cmd"),
              "@echo " + name + ">> " + json.dumps(sentinel) + NL)
    return d


def tree(path):
    out = []
    for dp, dns, fns in os.walk(path):
        for n in dns + fns:
            out.append(os.path.relpath(os.path.join(dp, n), path))
    return sorted(out)


def measure():
    # --- AC-IX-01: an EMPTY home -- judgment-day and improve MISSING, code-review
    #     builtin-assumed (not measured), engram missing with the three commands, exit 0. ------
    h = tmp("uscha-ix-home-")
    r = install(h)
    p1 = empty_home_problems(r, h)
    rj = install(h, "--json")
    ex = as_json(rj).get("extras") or {}
    srcs = {t.get("tool"): t.get("source") for t in (ex.get("qa_tools") or {}).get("tools", [])}
    if srcs != {"code-review": "builtin-assumed", "judgment-day": "MISSING", "improve": "MISSING"}:
        p1.append("--json sources %r" % srcs)
    if (ex.get("engram") or {}).get("present") is not False:
        p1.append("--json engram.present is not false")
    res["AC-IX-01"] = not p1
    why["AC-IX-01"] = "; ".join(p1[:3]) or "empty home: MISSING x2, builtin-assumed, engram missing"

    # --- AC-IX-02: a planted ~/.claude/skills/judgment-day/SKILL.md resolves global-skill
    #     (root claude) with its path -- the engine resolver answering, not a second one. -------
    h = tmp("uscha-ix-home-")
    sk = os.path.join(h, ".claude", "skills", "judgment-day", "SKILL.md")
    write(sk, "# judgment-day" + NL)
    r = install(h, "--json")
    rows = {t.get("tool"): t for t in ((as_json(r).get("extras") or {}).get("qa_tools") or {}).get("tools", [])}
    jd = rows.get("judgment-day") or {}
    p2 = []
    if r.returncode != 0:
        p2.append("exit %s" % r.returncode)
    if jd.get("source") != "global-skill" or jd.get("root") != "claude":
        p2.append("judgment-day source=%r root=%r" % (jd.get("source"), jd.get("root")))
    if not jd.get("path") or os.path.realpath(jd["path"]) != os.path.realpath(sk):
        p2.append("path %r is not the planted skill" % jd.get("path"))
    if not (isinstance(jd.get("sha256"), str) and len(jd["sha256"]) == 64):
        p2.append("no sha256")
    if (rows.get("improve") or {}).get("source") != "MISSING":
        p2.append("improve is not MISSING")
    rt = install(h)
    if not tool_row(rt, "judgment-day").startswith("judgment-day   global-skill -- (claude) "):
        p2.append("text row %r" % tool_row(rt, "judgment-day"))
    res["AC-IX-02"] = not p2
    why["AC-IX-02"] = "; ".join(p2[:3]) or "planted claude-root skill -> global-skill with path+hash"

    # --- AC-IX-03: a planted installed+enabled engram plugin -> present, plugin and MCP (its
    #     own .mcp.json) yes, no commands; disabled -> missing; a version-1 registry -> present.
    p3 = []
    h = tmp("uscha-ix-home-")
    plant_engram_plugin(h)
    r = install(h)
    ls = lines_of(r)
    if r.returncode != 0:
        p3.append("exit %s" % r.returncode)
    if ENGRAM_PRESENT not in ls:
        p3.append("engram not reported present")
    if not any("plugin installed and enabled: yes" in ln and "MCP server in the Claude config: yes" in ln
               for ln in ls):
        p3.append("plugin/MCP signals not both yes")
    if any(c in ls for c in COMMANDS):
        p3.append("add commands printed although engram is present")
    h = tmp("uscha-ix-home-")
    plant_engram_plugin(h, enabled=False)
    r = install(h, "--json")
    eg = (as_json(r).get("extras") or {}).get("engram") or {}
    if eg.get("present") is not False or (eg.get("signals") or {}).get("plugin") is not False:
        p3.append("a DISABLED plugin counted: %r" % eg.get("signals"))
    h = tmp("uscha-ix-home-")
    plant_engram_plugin(h, v1=True, mcp=False)
    r = install(h, "--json")
    eg = (as_json(r).get("extras") or {}).get("engram") or {}
    if eg.get("present") is not True or (eg.get("signals") or {}).get("plugin") is not True:
        p3.append("a version-1 registry entry did not count: %r" % eg.get("signals"))
    # binary-only: an engram on PATH that nothing wires into Claude is NOT usable -> missing,
    # with the not-wired line and the commands
    h = tmp("uscha-ix-home-")
    fb3 = fake_bin(os.path.join(tmp("uscha-ix-sent-"), "invoked.txt"))
    r = install(h, path_dir=fb3)
    ls = lines_of(r)
    if ENGRAM_MISSING not in ls or NOT_WIRED not in ls or not all(c in ls for c in COMMANDS):
        p3.append("binary-only is not missing + not-wired + commands")
    if not any("binary on PATH: yes" in ln for ln in ls):
        p3.append("binary-only: the stand-in on PATH was not seen")
    # a stale registry entry: enabled, but its installPath is gone -> missing
    h = tmp("uscha-ix-home-")
    plant_engram_plugin(h, stale=True)
    pres, sig = engram_signals(install(h, "--json"))
    if pres is not False or sig.get("plugin") is not False:
        p3.append("a stale installPath counted: %r" % sig)
    # a user-level MCP server named exactly engram -> present via mcp alone
    h = tmp("uscha-ix-home-")
    write(os.path.join(h, ".claude.json"),
          json.dumps({"mcpServers": {"engram": {"command": "engram", "args": ["mcp"]}}}))
    pres, sig = engram_signals(install(h, "--json"))
    if pres is not True or sig.get("mcp") is not True or sig.get("plugin") is not False:
        p3.append("a user-level engram MCP server did not count: %r" % sig)
    # a name that merely CONTAINS engram is not the engram server -> missing
    h = tmp("uscha-ix-home-")
    write(os.path.join(h, ".claude.json"),
          json.dumps({"mcpServers": {"not-an-engramatic-thing": {"command": "x"},
                                     "engram-tools": {"command": "x"}}}))
    pres, sig = engram_signals(install(h, "--json"))
    if pres is not False or sig.get("mcp") is not False:
        p3.append("a substring-only MCP name counted: %r" % sig)
    res["AC-IX-03"] = not p3
    why["AC-IX-03"] = "; ".join(p3[:3]) or ("enabled plugin present; disabled, stale, binary-only "
                                              "and substring MCP missing; user MCP and v1 read")

    # --- AC-IX-04: --dry-run writes nothing and LISTS the checks without resolving any. --------
    p4 = []
    base = tmp("uscha-ix-dry-")
    h = os.path.join(base, "home")
    r = install(h, "--dry-run")
    ls = lines_of(r)
    if r.returncode != 0:
        p4.append("exit %s" % r.returncode)
    if tree(base):
        p4.append("dry-run wrote %r" % tree(base)[:3])
    if not any(ln.startswith("Extras -- would be checked") for ln in ls):
        p4.append("no would-check header")
    if not any(ORDER_NOTE in ln and "code-review, judgment-day, improve" in ln for ln in ls):
        p4.append("the QA tool order is not listed")
    if not any(ln.startswith("engram (optional") and "binary on PATH" in ln for ln in ls):
        p4.append("the engram checks are not listed")
    if any(ln.endswith(" MISSING") or ln.startswith("To add it") for ln in ls):
        p4.append("dry-run resolved or advised instead of listing")
    rj = install(h, "--dry-run", "--json")
    ex = as_json(rj).get("extras") or {}
    if ex.get("checked") is not False or ex.get("planned") is not True or tree(base):
        p4.append("--json dry-run extras %r" % ex)
    res["AC-IX-04"] = not p4
    why["AC-IX-04"] = "; ".join(p4[:3]) or "dry-run lists the checks and writes nothing"

    # --- AC-IX-05: an injected detection failure (a copy whose engine raises on import) prints
    #     "could not check extras", and the install still exits 0 with every file in place;
    #     doctor prints it too and keeps its own exit code. ---------------------------------
    p5 = []
    bad = kit_copy((os.path.join(".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py"),
                    "import argparse" + NL,
                    "raise RuntimeError(" + json.dumps("injected extras failure") + ")" + NL
                    + "import argparse" + NL))
    if bad is None:
        p5.append("the injection anchor moved -- update the probe")
    else:
        h = tmp("uscha-ix-home-")
        r = inst(["install", "--target", "claude", "--home", h], h, installer=bad)
        if r.returncode != 0:
            p5.append("install exit %s with detection failing" % r.returncode)
        if not any(ln.startswith(CANNOT + ": ") and "injected extras failure" in ln
                   for ln in lines_of(r)):
            p5.append("no could-not-check line: %r" % r.stdout[-200:])
        gone = files_in_place(h)
        if gone:
            p5.append("files missing after a failed detection: %s" % gone)
        d = inst(["doctor", "--target", "claude", "--home", h], h, installer=bad)
        if d.returncode != 0 or not any(ln.startswith(CANNOT) for ln in lines_of(d)):
            p5.append("doctor exit %s / no could-not-check line" % d.returncode)
        dj = inst(["doctor", "--target", "claude", "--home", h, "--json"], h, installer=bad)
        dex = as_json(dj).get("extras") or {}
        if dj.returncode != 0 or dex.get("checked") is not False or "injected" not in str(dex.get("error")):
            p5.append("doctor --json exit %s extras %r" % (dj.returncode, dex))
    res["AC-IX-05"] = not p5
    why["AC-IX-05"] = "; ".join(p5[:3]) or "detection failure reported; install exit 0, files in place"

    # --- AC-IX-06: the HARD BOUNDARY. Statically: no process-running call in the installer
    #     carries a claude/engram string or the command table. Dynamically: claude and engram
    #     stand-ins on PATH are never invoked by install or doctor. And the three commands ARE in
    #     the source, so dropping them is a red, not a silent narrowing. ---------------------
    p6 = []
    src = read(INSTALLER)
    tree_ = ast.parse(src)
    runners = {"run", "call", "check_call", "check_output", "Popen", "system", "popen",
               "spawnl", "spawnv", "spawnvp", "execv", "execvp", "execl", "execlp", "startfile"}
    for node in ast.walk(tree_):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
        if name not in runners:
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                word = sub.value
            elif isinstance(sub, ast.Name):
                word = sub.id
            elif isinstance(sub, ast.Attribute):
                word = sub.attr
            else:
                continue
            low = word.lower()
            if "engram" in low or "claude plugin" in low or "add_command" in low:
                p6.append("line %s: a process call carries %r" % (node.lineno, word))
    for node in ast.walk(tree_):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
        if name == "input":
            p6.append("line %s: a call to input() -- the installer shows no prompt" % node.lineno)
        if name == "add_argument":
            for arg in node.args:
                if (isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                        and (arg.value == "--with" or arg.value.startswith("--with-"))):
                    p6.append("line %s: argparse registers %r -- the installer has no --with"
                              % (node.lineno, arg.value))
    for c in COMMANDS:
        if src.count(json.dumps(c)) != 1:
            p6.append("command %r is not in the installer source exactly once" % c)
    sentinel = os.path.join(tmp("uscha-ix-sent-"), "invoked.txt")
    fb = fake_bin(sentinel)
    h = tmp("uscha-ix-home-")
    r1 = install(h, path_dir=fb)
    r2 = inst(["doctor", "--target", "claude", "--home", h], h, path_dir=fb)
    if r1.returncode != 0 or r2.returncode != 0:
        p6.append("install/doctor exit %s/%s with stand-ins on PATH" % (r1.returncode, r2.returncode))
    if os.path.exists(sentinel):
        p6.append("a claude/engram stand-in was INVOKED: %r" % read(sentinel)[:80])
    if not any("binary on PATH: yes" in ln for ln in lines_of(r1)):
        p6.append("the engram stand-in on PATH was not seen (the probe did not exercise PATH)")
    if ENGRAM_MISSING not in lines_of(r1) or NOT_WIRED not in lines_of(r1):
        p6.append("a bare engram binary on PATH read as present")
    res["AC-IX-06"] = not p6
    why["AC-IX-06"] = "; ".join(p6[:3]) or "no process call names claude/engram; no --with, no input(); stand-ins never run"

    # --- AC-IX-07: exit codes are untouched and both callers share one path. -----------------
    p7 = []
    h = tmp("uscha-ix-home-")
    for argv, want in ((["doctor", "--target", "claude", "--home", h], 1),
                       (["doctor", "--target", "claude", "--home", h, "--json"], 1)):
        d = inst(argv, h)
        if d.returncode != want:
            p7.append("unhealthy doctor %s exit %s, expected %s" % (argv[-1], d.returncode, want))
        if "--json" in argv:
            dj = as_json(d)
            if dj.get("ok") is not False or not (dj.get("extras") or {}).get("checked"):
                p7.append("unhealthy doctor --json ok/extras %r" % dj.get("ok"))
        elif not any(ln.startswith("Extras -- reported only, never installed (advisory") for ln in lines_of(d)):
            p7.append("unhealthy doctor printed no advisory extras block")
    write(os.path.join(h, ".claude", "skills", "judgment-day", "SKILL.md"), "# jd" + NL)
    plant_engram_plugin(h)
    ij = install(h, "--json")
    dj = inst(["doctor", "--target", "claude", "--home", h, "--json"], h)
    if ij.returncode != 0 or dj.returncode != 0:
        p7.append("healthy install/doctor exit %s/%s" % (ij.returncode, dj.returncode))
    ie, de = as_json(ij).get("extras") or {}, as_json(dj).get("extras") or {}
    if not ie.get("checked") or ie.get("qa_tools") != de.get("qa_tools") or ie.get("engram") != de.get("engram"):
        p7.append("install and doctor disagree on the extras")
    if as_json(dj).get("ok") is not True:
        p7.append("healthy doctor ok is not true")
    bh = tmp("uscha-ix-home-")
    write(os.path.join(bh, ".claude", "settings.json"), "{not json")      # a marketplace nobody can read refuses nothing since 2.31.0
    b = inst(["install", "--target", "claude", "--home", bh], bh)
    if b.returncode != 1:
        p7.append("a refused install exits %s, expected 1" % b.returncode)
    if "Extras" in b.stdout or CANNOT in b.stdout:
        p7.append("a refused install still reported extras")
    res["AC-IX-07"] = not p7
    why["AC-IX-07"] = "; ".join(p7[:3]) or "doctor 1/0 and install 1 unchanged; one detection path"

    # --- AC-IX-08: the report describes the TARGET machine. A cwd carrying a project skill and
    #     project settings does not leak in, an inherited CLAUDE_CONFIG_DIR is set aside for an
    #     explicit --home, and honoured when the target IS this machine (no --home). ----------
    p8 = []
    cw = tmp("uscha-ix-proj-")
    write(os.path.join(cw, ".claude", "skills", "judgment-day", "SKILL.md"), "# jd" + NL)
    h = tmp("uscha-ix-home-")
    plant_engram_plugin(h, enabled=False)
    write(os.path.join(cw, ".claude", "settings.json"),
          json.dumps({"enabledPlugins": {"engram@engram": True}}))
    r = inst(["install", "--target", "claude", "--home", h, "--json"], h, cwd=cw)
    ex = as_json(r).get("extras") or {}
    jd = {t.get("tool"): t.get("source") for t in (ex.get("qa_tools") or {}).get("tools", [])}
    if jd.get("judgment-day") != "MISSING":
        p8.append("a cwd project skill leaked in: %r" % jd.get("judgment-day"))
    if (ex.get("engram") or {}).get("present") is not False:
        p8.append("cwd project settings enabled a plugin in the machine report")
    cfg = tmp("uscha-ix-cfg-")
    write(os.path.join(cfg, "skills", "improve", "SKILL.md"), "# improve" + NL)
    h = tmp("uscha-ix-home-")
    r = inst(["install", "--target", "claude", "--home", h, "--json"], h, config_dir=cfg)
    src_ = {t.get("tool"): t.get("source") for t in (((as_json(r).get("extras") or {}).get("qa_tools") or {}).get("tools", []))}
    if src_.get("improve") != "MISSING":
        p8.append("an inherited CLAUDE_CONFIG_DIR leaked into an explicit --home: %r" % src_.get("improve"))
    h = tmp("uscha-ix-home-")
    r = inst(["doctor", "--target", "claude", "--json"], h, config_dir=cfg)
    src_ = {t.get("tool"): t.get("source") for t in (((as_json(r).get("extras") or {}).get("qa_tools") or {}).get("tools", []))}
    if src_.get("improve") != "global-skill":
        p8.append("CLAUDE_CONFIG_DIR not honoured without --home: %r" % src_.get("improve"))
    # an engram binary in the CWD (a Windows .cmd and an sh script), with PATH lacking it, is not
    # on PATH -- py3.8 shutil.which on Windows found the .cmd
    cw = tmp("uscha-ix-cwdbin-")
    write(os.path.join(cw, "engram.cmd"), "@echo engram" + NL)
    write(os.path.join(cw, "engram"), "#!/bin/sh" + NL + "echo engram" + NL)
    os.chmod(os.path.join(cw, "engram"), 0o755)
    h = tmp("uscha-ix-home-")
    r = inst(["install", "--target", "claude", "--home", h], h, cwd=cw)
    if not any(ln.startswith("binary on PATH: no") for ln in lines_of(r)):
        p8.append("an engram in the cwd read as on PATH")
    # an MCP server under ANOTHER project in .claude.json serves THAT project, not this machine
    h = tmp("uscha-ix-home-")
    write(os.path.join(h, ".claude.json"), json.dumps({"projects": {os.path.join(h, "other"): {
        "mcpServers": {"engram": {"command": "engram", "args": ["mcp"]}}}}}))
    pres, sig = engram_signals(install(h, "--json"))
    if pres is not False or sig.get("mcp") is not False:
        p8.append("another project" + chr(39) + "s MCP server counted: %r" % sig)
    res["AC-IX-08"] = not p8
    why["AC-IX-08"] = "; ".join(p8[:3]) or "machine scope: cwd, cwd binary, other-project MCP and inherited config dir do not leak"

    # --- AC-IX-09: RED PROBE -- a copy whose detection reports EVERYTHING present makes the
    #     AC-IX-01 contract go red on the same empty home. Proof the contract is load-bearing. ---
    p9 = []
    src_line = "        tools = [eng.resolve_qa_tool(t, (), project_root=scope, home=str(home)) for t in order]" + NL
    forced = kit_copy(("install-uscha.py", src_line,
                       "        tools = [dict(tool=t, source=" + json.dumps("global-skill")
                       + ", root=" + json.dumps("claude") + ", path=None, sha256=None) for t in order]" + NL))
    if forced is not None:
        body = read(forced)
        old = "\"present\": usable,"
        if body.count(old) == 1:
            with io.open(forced, "w", encoding="utf-8", newline="") as fh:
                fh.write(body.replace(old, "\"present\": True,"))
        else:
            forced = None
    if forced is None:
        p9.append("the red-probe anchors moved -- update the probe")
    else:
        h = tmp("uscha-ix-home-")
        rb = inst(["install", "--target", "claude", "--home", h], h, installer=forced)
        probs = empty_home_problems(rb, h)
        if not any("judgment-day row" in x for x in probs) or not any("engram is not reported missing" in x for x in probs):
            p9.append("a forced-present installer still satisfies the empty-home contract: %r" % probs[:3])
    res["AC-IX-09"] = not p9
    why["AC-IX-09"] = "; ".join(p9[:3]) or "forced-present detection turns the empty-home case red"

    # --- AC-IX-10: SHIPPED PROBE -- the v2.6.0 installer out of git prints no extras report
    #     and carries no extras key. Without git: None = UNMEASURED, never a silent pass. ------
    old = old_kit_installer()
    if old is None:
        res["AC-IX-10"] = None
        why["AC-IX-10"] = "no git / no %s tag -- UNMEASURED" % PREV_TAG
    else:
        p10 = []
        h = tmp("uscha-ix-home-")
        r = inst(["install", "--target", "claude", "--home", h], h, installer=old)
        rj = inst(["install", "--target", "claude", "--home", h, "--json"], h, installer=old)
        if r.returncode != 0 or rj.returncode != 0:
            p10.append("the %s installer failed: %s/%s" % (PREV_TAG, r.returncode, rj.returncode))
        if "Extras" in r.stdout or "engram" in r.stdout:
            p10.append("the %s installer already reports extras" % PREV_TAG)
        if "extras" in as_json(rj):
            p10.append("the %s installer already carries an extras key" % PREV_TAG)
        res["AC-IX-10"] = not p10
        why["AC-IX-10"] = "; ".join(p10[:3]) or "%s had no extras report" % PREV_TAG

    # --- AC-IX-11..14 (2.15.1): the doctor TEXT says WHY a target is WARN. The reason is built
    #     only from what target_status already collected; OK lines and the JSON stay as they were.
    kit_version = read(os.path.join(kit, "VERSION")).strip().split()[-1]
    # (a) AC-IX-11: an outdated install names both versions
    p11 = []
    h11 = tmp("uscha-ix-home-")
    if install(h11).returncode != 0:
        p11.append("setup install failed")
    mk = os.path.join(h11, ".claude", "uscha-install.json")
    mdata = json.loads(read(mk))
    mdata["version"] = "2.0.0"
    write(mk, json.dumps(mdata))
    d11 = inst(["doctor", "--target", "claude", "--home", h11], h11)
    want11 = "  WARN claude -- installed 2.0.0 < kit %s" % kit_version
    if want11 not in d11.stdout.splitlines():
        p11.append("outdated line %r absent from %r" % (want11, d11.stdout[:200]))
    if d11.returncode != 1:
        p11.append("outdated doctor exit %s, expected 1" % d11.returncode)
    res["AC-IX-11"] = not p11
    why["AC-IX-11"] = "; ".join(p11[:3]) or "outdated install reads installed X < kit Y"
    # (b) AC-IX-12: a current install with a piece missing names the piece
    p12 = []
    h12 = tmp("uscha-ix-home-")
    if install(h12).returncode != 0:
        p12.append("setup install failed")
    os.remove(os.path.join(h12, ".claude", "hooks", "block-approved-writes.py"))
    shutil.rmtree(os.path.join(h12, ".claude", "skills", "uscha-status"))
    d12 = inst(["doctor", "--target", "claude", "--home", h12], h12)
    want12 = "  WARN claude -- missing: skill uscha-status, hook_file"
    if want12 not in d12.stdout.splitlines():
        p12.append("missing line %r absent from %r" % (want12, d12.stdout[:200]))
    d12b = inst(["doctor", "--target", "claude", "--home", h12], h12)
    if d12b.stdout.splitlines()[:3] != d12.stdout.splitlines()[:3]:
        p12.append("the reason is not deterministic across runs")
    res["AC-IX-12"] = not p12
    why["AC-IX-12"] = "; ".join(p12[:3]) or "missing pieces are named, in a fixed order"
    # (c) AC-IX-13: a never-installed target reads not installed, not a list of failing checks
    p13 = []
    h13 = tmp("uscha-ix-home-")
    for tgt in ("claude", "codex", "cursor"):
        d13 = inst(["doctor", "--target", tgt, "--home", h13], h13)
        want13 = "  WARN %s -- not installed" % tgt
        if want13 not in d13.stdout.splitlines():
            p13.append("%s: %r absent from %r" % (tgt, want13, d13.stdout[:200]))
        if "missing:" in d13.stdout:
            p13.append("%s: a never-installed target lists failing checks" % tgt)
    res["AC-IX-13"] = not p13
    why["AC-IX-13"] = "; ".join(p13[:3]) or "never-installed targets read not installed"
    # (d) AC-IX-14: a healthy target keeps its bare OK line, exit 0, and the JSON gains no key
    p14 = []
    h14 = tmp("uscha-ix-home-")
    if install(h14).returncode != 0:
        p14.append("setup install failed")
    d14 = inst(["doctor", "--target", "claude", "--home", h14], h14)
    if "  OK claude" not in d14.stdout.splitlines():
        p14.append("OK line changed: %r" % d14.stdout[:200])
    if d14.returncode != 0:
        p14.append("healthy doctor exit %s" % d14.returncode)
    keys14 = set(["healthy", "installed", "install_root", "installed_version", "source_version",
                  "version_match", "checks", "golden_guard", "pr_guard", "content_integrity"])
    for hh in (h14, h11):
        tj = (as_json(inst(["doctor", "--target", "claude", "--home", hh, "--json"], hh))
              .get("targets") or {}).get("claude") or {}
        if set(tj) != keys14:
            p14.append("JSON target keys changed: %r" % sorted(set(tj) ^ keys14))
    res["AC-IX-14"] = not p14
    # (e) AC-IX-15: a marker that EXISTS but is unreadable or mismatched is not "not installed"
    p15 = []
    for label, mutate in (("corrupt JSON", lambda m: "{not json"),
                          ("no version key", lambda m: json.dumps(dict((k, v) for k, v in m.items() if k != "version"))),
                          ("wrong target", lambda m: json.dumps(dict(m, target="codex")))):
        h15 = tmp("uscha-ix-home-")
        if install(h15).returncode != 0:
            p15.append("setup install failed")
        mk15 = os.path.join(h15, ".claude", "uscha-install.json")
        write(mk15, mutate(json.loads(read(mk15))))
        d15 = inst(["doctor", "--target", "claude", "--home", h15], h15)
        want15 = "  WARN claude -- install marker unreadable or mismatched"
        if want15 not in d15.stdout.splitlines():
            p15.append("%s: %r absent from %r" % (label, want15, d15.stdout[:160]))
        if "not installed" in d15.stdout:
            p15.append("%s: read as not installed" % label)
    res["AC-IX-15"] = not p15
    why["AC-IX-15"] = "; ".join(p15[:3]) or "a bad marker is named, not read as not installed"
    why["AC-IX-14"] = "; ".join(p14[:3]) or "OK line, exit codes and JSON shape unchanged"


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".ix-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
