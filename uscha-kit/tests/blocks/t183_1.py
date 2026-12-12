import io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_q, qf_norm
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
INST = os.path.join(kit, "install-uscha.py")
PREV_TAG = "v2.17.1"
NL = chr(10)
TMPS = []
res, why = {}, {}
HOME_ISO = tempfile.mkdtemp(prefix="uscha-lg-home-")
TMPS.append(HOME_ISO)
ENV = dict(os.environ, HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS"):
    ENV.pop(_k, None)
BAD = []
LANG_LINE = "[OK] language: "


def tmp(prefix):
    d = tempfile.mkdtemp(prefix="uscha-lg-" + prefix + "-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def git(d, *argv):
    p = subprocess.run(["git"] + list(argv), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, encoding="utf-8", errors="replace", env=ENV)
    if p.returncode != 0:
        BAD.append("git %s rc=%s %s" % (" ".join(argv[:2]), p.returncode, p.stdout[-100:]))
    return p


q = lambda d, *argv, **kw: run_q(d, *argv, eng=kw.get('eng', ENG), env=ENV)


def sig(p):
    # 2.22.0: the security readiness line; 2.25.0: the floor's own lines
    return (p.returncode, qf_norm(p.stdout.replace("--- security: not declared\n", "").replace("no witnessed static run in:", "static gate NEVER ran in:")), p.stderr)


def cfg_path(d):
    return os.path.join(d, "uscha.config.json")


def read_cfg(d):
    with io.open(cfg_path(d), encoding="utf-8") as fh:
        return json.load(fh)


def set_lang(d, value, present=True):
    conf = read_cfg(d)
    if present:
        conf["language"] = value
    else:
        conf.pop("language", None)
    write(cfg_path(d), json.dumps(conf, indent=2) + NL)


def proj(prefix):
    """one git repo with backend-api in a sub-folder and a ledger initialised from a config that has
    NO language key; the language block, when a case needs one, is written AFTER init (live)"""
    d = tmp(prefix)
    write(os.path.join(d, "b", "a.py"), "v = 0" + NL)
    conf = {"defaults": {"qa_tools_external": ["code-review", "judgment-day", "improve"],
                         "qa_tools_order": ["code-review"]},
            "repos": [{"name": "backend-api", "path": "b", "type": "python"}],
            "integration": {"enabled": False}}
    write(cfg_path(d), json.dumps(conf, indent=2) + NL)
    for argv in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                 ["add", "-A"], ["commit", "-qm", "base"]):
        git(d, *argv)
    p = q(d, "init", "--config", "uscha.config.json")
    if p.returncode != 0:
        BAD.append("engine init rc=%s %s" % (p.returncode, p.stderr[-160:]))
    return d


def ledger_bytes(d):
    with io.open(os.path.join(d, "QA-LEDGER.json"), "rb") as fh:
        return fh.read()


def lang_lines(out):
    return [l.strip() for l in out.split(NL) if l.strip().startswith(LANG_LINE)]


def dproject(out, strip_lang):
    """the engine-path-independent part of a doctor readout: from the project line to the line before
    the RESULT summary (the summary counts the machine checks above that line, which differ for a copy
    of the previous engine in a temp folder; every line below the project line is its own count);
    with strip_lang the language line is removed"""
    lines = out.split(NL)
    if strip_lang:
        lines = [l for l in lines if not l.strip().startswith(LANG_LINE)]
        # 2.19.0 (ADR-065) adds one advisory line to doctor, and a gitignore advice (title + detail) when a
        # lock exists in a work tree whose .gitignore does not list it: both are masked here, and every
        # other line must still equal the previous engine's
        kept, skip_detail = [], False
        for l in lines:
            if skip_detail and l.startswith("       "):
                skip_detail = False
                continue
            skip_detail = False
            t = l.strip()
            if t.startswith("[OK] ledger writers: "):
                continue
            if t.startswith("[ !] .gitignore does not ignore"):
                skip_detail = True
                continue
            # 2.28.0 (ADR-073) adds one advisory warn row (title + detail) naming a lint-capable repo with no static_commands
            if t.startswith("[ !] static_commands not declared for:"):
                skip_detail = True
                continue
            # ADR-075 adds one always-shown advisory row (title + detail): java and the pinned TLC jar
            if t.startswith("[OK] model checking (optional):"):
                skip_detail = True
                continue
            kept.append(l)
        lines = kept
    i = next((k for k, l in enumerate(lines) if "[OK] project:" in l), None)
    if i is None:
        return None
    return NL.join(l for l in lines[i:] if not l.startswith("RESULT:"))


CMDS = {"readiness": ["readiness"], "phase": ["phase", "--repo", "backend-api"],
        "doctor": ["doctor"], "init": ["init", "--config", "uscha.config.json", "--out", "L2.json"]}


def measure():
    # --- AC-LG-01: an invalid value in either setting refuses, exit 2, stderr names the file and the key,
    # on every command that loads the config; well-formed unusual tags are accepted (same exit code as
    # the project without the block, no config complaint)
    d = proj("refuse")
    base_rc = dict((n, q(d, *a).returncode) for n, a in CMDS.items() if n != "init")
    bad_cases = [
        ("spanish-conv", {"conversation": "spanish"}, "language.conversation"),
        ("empty-conv", {"conversation": ""}, "language.conversation"),
        ("number-conv", {"conversation": 5}, "language.conversation"),
        ("short-conv", {"conversation": "e"}, "language.conversation"),
        ("spanish-art", {"artifacts": "spanish"}, "language.artifacts"),
        ("empty-art", {"artifacts": ""}, "language.artifacts"),
        ("number-art", {"artifacts": 7}, "language.artifacts"),
        ("underscore-art", {"artifacts": "es_ES!"}, "language.artifacts"),
        ("string-lang", "es", "language"),
        ("empty-string-lang", "", "language"),
        ("number-lang", 5, "language"),
        ("unknown-key", {"chat": "es"}, "chat"),
    ]
    fails = []
    for name, value, key in bad_cases:
        set_lang(d, value)
        for cname, argv in CMDS.items():
            p = q(d, *argv)
            if not (p.returncode == 2 and "uscha.config.json" in p.stderr and key in p.stderr
                    and "Traceback" not in p.stderr):
                fails.append("%s/%s rc=%s err=%r" % (name, cname, p.returncode, p.stderr[-90:]))
    ok_cases = [{"conversation": "eu", "artifacts": "eu"}, {"conversation": "pt-BR", "artifacts": "zh-Hans"},
                {"conversation": "es"}, {"artifacts": "fr"}, {}]
    for value in ok_cases:
        set_lang(d, value)
        for cname in ("readiness", "phase", "doctor"):
            p = q(d, *CMDS[cname])
            if p.returncode != base_rc[cname] or "invalid config" in p.stderr:
                fails.append("accepted %r on %s rc=%s err=%r" % (value, cname, p.returncode, p.stderr[-90:]))
    res["AC-LG-01"] = bool(not fails and not BAD)
    why["AC-LG-01"] = "%d failures; first: %r bad=%r" % (len(fails), fails[:3], BAD[:2])

    # --- AC-LG-02: no language key -> the output of readiness, phase and doctor is the v2.17.1 engine's,
    # byte for byte (doctor: the lines from the project line down, minus its one new line and RESULT)
    pv = None
    try:
        r0 = subprocess.run(["git", "-C", root, "show",
                             PREV_TAG + ":uscha-kit/skills/uscha-devloop/qa_ledger.py"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace")
        pv = r0.stdout if r0.returncode == 0 else None
    except OSError:
        pv = None
    if pv is None:
        res["AC-LG-02"] = None
        why["AC-LG-02"] = PREV_TAG + " engine not reachable (no git, or the tag is absent)"
    else:
        pe = os.path.join(tmp("prev-eng"), "qa_ledger.py")
        write(pe, __import__("_legacy_en").to_english(pv))
        d = proj("noblock")
        argvs = (["readiness"], ["readiness", "--json"], ["phase", "--repo", "backend-api"],
                 ["phase", "--repo", "backend-api", "--json"], ["converged", "--repo", "backend-api"],
                 ["phase", "--repo", "nope"])
        diffs = [" ".join(a) for a in argvs if sig(q(d, *a)) != sig(q(d, *a, eng=pe))]
        dn = dproject(q(d, "doctor").stdout, True)
        do = dproject(q(d, "doctor", eng=pe).stdout, False)
        if dn is None or dn != do:
            diffs.append("doctor")
        res["AC-LG-02"] = bool(not diffs and not BAD)
        why["AC-LG-02"] = "diffs=%r bad=%r" % (diffs, BAD[:2])

    # --- AC-LG-03: init flags write the settings; a specific flag overrides --language; no flag, no key
    def iinit(*flags):
        d = tmp("init")
        p = subprocess.run([sys.executable, INST, "init", "--repo", d, "--json"] + list(flags),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           encoding="utf-8", errors="replace", env=ENV, timeout=120)
        conf = None
        if os.path.isfile(cfg_path(d)):
            try:
                conf = read_cfg(d)
            except ValueError:
                conf = None
        return p.returncode, conf

    expect = [
        (["--language", "es"], {"conversation": "es", "artifacts": "es"}),
        (["--conversation-language", "fr", "--artifacts-language", "en"], {"conversation": "fr", "artifacts": "en"}),
        (["--language", "es", "--artifacts-language", "en"], {"conversation": "es", "artifacts": "en"}),
        (["--language", "es", "--conversation-language", "fr"], {"conversation": "fr", "artifacts": "es"}),
        (["--conversation-language", "fr"], {"conversation": "fr"}),
        (["--artifacts-language", "pt-BR"], {"artifacts": "pt-BR"}),
    ]
    miss = []
    for flags, want in expect:
        rc, conf = iinit(*flags)
        if not (rc == 0 and isinstance(conf, dict) and conf.get("language") == want):
            miss.append("%s -> rc=%s language=%r" % (" ".join(flags), rc, (conf or {}).get("language")))
    rc, conf = iinit()
    if not (rc == 0 and isinstance(conf, dict) and "language" not in conf):
        miss.append("no flag -> rc=%s has_language=%s" % (rc, isinstance(conf, dict) and "language" in conf))
    res["AC-LG-03"] = bool(not miss)
    why["AC-LG-03"] = "; ".join(miss[:3])

    # --- AC-LG-04: doctor prints both settings with their origin on one line; its exit code is the same
    # with and without the block
    d = proj("doctor")
    p0 = q(d, "doctor")
    forms = [
        (None, "[OK] language: conversation=en (default), artifacts=en (default)"),
        ({"conversation": "es"}, "[OK] language: conversation=es (live-config), artifacts=en (default)"),
        ({"artifacts": "fr"}, "[OK] language: conversation=en (default), artifacts=fr (live-config)"),
        ({"conversation": "pt-BR", "artifacts": "zh-Hans"},
         "[OK] language: conversation=pt-BR (live-config), artifacts=zh-Hans (live-config)"),
    ]
    miss = []
    for value, line in forms:
        set_lang(d, value, present=value is not None)
        p = q(d, "doctor")
        if not (lang_lines(p.stdout) == [line] and p.returncode == p0.returncode):
            miss.append("%r -> lines=%r rc=%s (base rc=%s)" % (value, lang_lines(p.stdout), p.returncode, p0.returncode))
    res["AC-LG-04"] = bool(not miss and not BAD)
    why["AC-LG-04"] = "; ".join(miss[:2])

    # --- AC-LG-05: the block is set AFTER init: doctor reflects it, a second edit is reflected too, the
    # ledger is byte for byte what init wrote, and its frozen config never carries the key
    d = proj("live")
    b0 = ledger_bytes(d)
    set_lang(d, {"conversation": "es"})
    p1 = q(d, "doctor")
    q(d, "readiness")
    q(d, "phase", "--repo", "backend-api")
    set_lang(d, {"conversation": "fr", "artifacts": "es"})
    p2 = q(d, "doctor")
    try:
        frozen = json.loads(b0.decode("utf-8")).get("config", {})
    except ValueError:
        frozen = {"language": "unreadable"}
    # init FROM a config that already carries a language block: validated, but never frozen
    set_lang(d, {"conversation": "es", "artifacts": "fr"})
    pi = q(d, "init", "--config", "uscha.config.json", "--out", "L3.json")
    try:
        with io.open(os.path.join(d, "L3.json"), encoding="utf-8") as fh:
            frozen_init = json.load(fh).get("config", {})
    except (OSError, ValueError):
        frozen_init = {"language": "unreadable"}
    set_lang(d, {"conversation": "fr", "artifacts": "es"})
    res["AC-LG-05"] = bool(
        lang_lines(p1.stdout) == ["[OK] language: conversation=es (live-config), artifacts=en (default)"]
        and lang_lines(p2.stdout) == ["[OK] language: conversation=fr (live-config), artifacts=es (live-config)"]
        and "integrity OK" in p2.stdout and ledger_bytes(d) == b0 and "language" not in frozen
        and pi.returncode == 0 and "language" not in frozen_init and not BAD)
    why["AC-LG-05"] = "l1=%r l2=%r same=%s frozen=%s bad=%r" % (
        lang_lines(p1.stdout), lang_lines(p2.stdout), ledger_bytes(d) == b0, "language" in frozen, BAD[:2])

    # --- AC-LG-06: non-English settings change nothing the engine prints: readiness, phase and one
    # refusal (stdout, stderr, exit code) are byte-identical to the project without the block. Vacuity
    # guard: the block must be READ (doctor shows it), else an engine that ignores the key passes.
    d = proj("english")
    argvs = (["readiness"], ["phase", "--repo", "backend-api"], ["phase", "--repo", "nope"])
    before = [sig(q(d, *a)) for a in argvs]
    steady = before == [sig(q(d, *a)) for a in argvs]
    refusal_real = before[2][0] != 0 and before[2][2].strip() != ""
    same = True
    read = True
    for value, line in (({"conversation": "es", "artifacts": "fr"},
                         "[OK] language: conversation=es (live-config), artifacts=fr (live-config)"),
                        ({"conversation": "zh-Hans", "artifacts": "pt-BR"},
                         "[OK] language: conversation=zh-Hans (live-config), artifacts=pt-BR (live-config)")):
        set_lang(d, value)
        same = same and before == [sig(q(d, *a)) for a in argvs]
        read = read and lang_lines(q(d, "doctor").stdout) == [line]
    res["AC-LG-06"] = bool(steady and refusal_real and same and read and not BAD)
    why["AC-LG-06"] = "steady=%s refusal_real=%s same=%s block_read=%s bad=%r" % (
        steady, refusal_real, same, read, BAD[:2])

    # --- AC-LG-07: the generated orientation block (both templates and every rendered region) states
    # the precedence and the scope; the README calls the setting an instruction, not a fact gate
    def norm(s):
        return " ".join(s.split())

    M = ("an explicit request in the session wins over language.conversation",
         "with no setting, mirror the operator",
         "language.artifacts covers only the method documents")
    README_PHRASE = "language is an instruction, not a fact gate"
    begin = "<!-- uscha:orientation-block:begin -->"
    end = "<!-- uscha:orientation-block:end -->"
    texts = {}
    for name in ("orientation-block.md", "orientation-block-short.md"):
        with io.open(os.path.join(root, "tools", "skill-blocks", name), encoding="utf-8") as fh:
            texts["template " + name] = fh.read()
    regions = 0
    for tree in (os.path.join(kit, ".claude", "skills"),):
        for sk in sorted(os.listdir(tree)):
            f = os.path.join(tree, sk, "SKILL.md")
            if not os.path.isfile(f):
                continue
            with io.open(f, encoding="utf-8") as fh:
                body = fh.read()
            a, b = body.find(begin), body.find(end)
            if a >= 0 and b > a:
                regions += 1
                texts[os.path.relpath(f, kit)] = body[a:b]
    lacking = [k + ": " + m[:24] for k, t in sorted(texts.items()) for m in M if m not in norm(t)]
    # 2.21.0: the per-feature sections moved to uscha-kit/REFERENCE.md; the phrase may live in either
    readme_ok = False
    for _rn in ("README.md", "REFERENCE.md"):
        with io.open(os.path.join(kit, _rn), encoding="utf-8") as fh:
            readme_ok = readme_ok or README_PHRASE in norm(fh.read())
    res["AC-LG-07"] = bool(regions >= 9 and not lacking and readme_ok)
    why["AC-LG-07"] = "regions=%d lacking=%d first=%r readme=%s" % (regions, len(lacking), lacking[:2], readme_ok)


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".projlang-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
