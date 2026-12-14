import contextlib, importlib.util, io, json, os, re, shlex, shutil, subprocess, sys, tempfile, time
from pathlib import PureWindowsPath
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
SK = os.path.join(kit, ".claude", "skills", "uscha-devloop")
IMPL = os.path.join(SK, "_qa_ledger_impl.py")
REL = "uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py"
BASE_REFS = ("1ca9649",)
HOOKS = os.path.join(kit, "hooks")
GUARDS = ("block-approved-writes.py", "guard-pr-gate.py")
BAD = b"{ this is not json"
GOOD = b'{"version": "0", "defaults": {}, "repos": []}'
TMPS, res, why = [], {}, {}


def tmp(prefix):
    d = os.path.realpath(tempfile.mkdtemp(prefix=prefix))
    TMPS.append(d)
    return d


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def old_engine():
    """the base engine inside a copy of the kit layout (skills, hooks, VERSION), so its checks see what the new one sees"""
    for ref in BASE_REFS:
        src = git_show(ref + ":" + REL)
        if src is not None:
            d = tmp("uscha-dh-old-")
            shutil.copytree(os.path.dirname(SK), os.path.join(d, ".claude", "skills"),
                            ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(HOOKS, os.path.join(d, "hooks"), ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copy(os.path.join(kit, "VERSION"), os.path.join(d, "VERSION"))
            dest = os.path.join(d, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py")
            with io.open(dest, "wb") as fh:
                fh.write(src)
            return load(dest, "dh_old"), os.path.join(d, ".claude", "skills", "uscha-devloop")
    return None, None


NEW = load(IMPL, "dh_new")
OLD, OLD_DIR = old_engine()


def inproc(mod, argv, cwd, env=None, patches=None):
    """(exit code, stdout, stderr) of main(argv) in this interpreter; a str SystemExit is code 1"""
    out, err = io.StringIO(), io.StringIO()
    code = 0
    old_cwd = os.getcwd()
    saved, saved_env = {}, {}
    for k, v in (patches or {}).items():
        saved[k] = getattr(mod, k)
        setattr(mod, k, v)
    for k, v in (env or {}).items():
        saved_env[k] = os.environ.get(k)
        os.environ[k] = v
    os.chdir(cwd)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                mod.main(argv)
            except SystemExit as exc:
                if isinstance(exc.code, str):
                    err.write(exc.code)
                    code = 1
                else:
                    code = exc.code or 0
    finally:
        os.chdir(old_cwd)
        for k, v in saved.items():
            setattr(mod, k, v)
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return code, out.getvalue(), err.getvalue()


def mkproj(raw):
    d = tmp("uscha-dh-proj-")
    if raw is not None:
        with io.open(os.path.join(d, "uscha.config.json"), "wb") as fh:
            fh.write(raw)
    return d


def mkproj_led(raw):
    """a project whose ledger was frozen from a plain config, then the live config replaced by raw"""
    d = tmp("uscha-dh-led-")
    base = {"version": "0", "project": None, "defaults": {},
            "repos": [{"name": "svc", "type": "python", "path": d, "test_command": "frozen-cmd"}]}
    cp = os.path.join(d, "uscha.config.json")
    with io.open(cp, "w", encoding="utf-8") as fh:
        json.dump(base, fh)
    code, so, se = inproc(NEW, ["init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json"], d,
                          env={"USCHA_PROFILE": "0"})
    with io.open(cp, "wb") as fh:
        fh.write(raw)
    return d


def posix(p):
    return PureWindowsPath(p).as_posix() if os.name == "nt" else p


def good_cmd(script):
    """the command the installer writes: a quoted interpreter and script, forward slashes"""
    return " ".join(shlex.quote(posix(x)) for x in (sys.executable, script))


def register(home, cmds):
    groups = [{"matcher": "*", "hooks": [{"type": "command", "command": c}]} for c in cmds]
    with io.open(os.path.join(home, ".claude", "settings.json"), "w", encoding="utf-8") as fh:
        json.dump({"hooks": {"PreToolUse": groups}}, fh)


def mkhome():
    """a HOME holding the two shipped hooks under .claude/hooks and no settings.json"""
    home = tmp("uscha-dh-home-")
    hd = os.path.join(home, ".claude", "hooks")
    os.makedirs(hd)
    for n in GUARDS:
        shutil.copy(os.path.join(HOOKS, n), os.path.join(hd, n))
    return home, hd


def run(mod, proj, home, argv, env=None, patches=None):
    e = {"HOME": home, "USERPROFILE": home, "USCHA_PROFILE": "0"}
    e.update(env or {})
    return inproc(mod, argv, proj, env=e, patches=patches)


def hook_rows(doc, name):
    return [r for r in doc["checks"] if r["title"].startswith("hook " + name + ":")]


def no_shell(rows):
    return any(r["level"] == "warn" and "no shell" in r["detail"] for r in rows)


def errors(doc):
    return [r for r in doc["checks"] if r["level"] == "error"]


def norm(text, pairs):
    for p, tag in pairs:
        p = os.path.abspath(p)
        for form in (p, p.replace(chr(92), "/"), p.replace(chr(92), chr(92) * 2)):
            text = text.replace(form, tag)
    return text


def case20():
    proj = mkproj_led(BAD)
    home, hd = mkhome()
    code, so, se = run(NEW, proj, home, ["doctor", "--json"], env={"USCHA_PROFILE": "1"})
    if code != 1:
        return False, "doctor on a malformed config exited %s (want 1)" % code
    doc = json.loads(so)
    cfg = [r for r in errors(doc) if "uscha.config.json" in r["title"]]
    if len(cfg) != 1 or "line 1 column 3" not in cfg[0]["detail"]:
        return False, "no single error check naming the file and the JSON error: %r" % (cfg,)
    titles = [r["title"] for r in doc["checks"]]
    for want in ("Python", "engine:", "skills "):
        if not any(t.startswith(want) for t in titles):
            return False, "the %r check did not run: %r" % (want, titles[:6])
    for gone in ("project:", "language:", "risk profile"):
        if any(t.startswith(gone) for t in titles):
            return False, "a check that needs the parsed config ran: " + gone
    if doc["verdict"] != "ERROR" or doc["errors"] < 1:
        return False, "verdict %r, errors %r" % (doc["verdict"], doc["errors"])
    code, so, se = run(NEW, proj, home, ["doctor"])
    if code != 1 or not so.startswith("USCHA DOCTOR") or "[ X] uscha.config.json" not in so \
            or "RESULT:" not in so or "errors to fix" not in so:
        return False, "the text mode does not report the config and finish: exit %s, %r" % (code, so[:120])
    code, so, se = run(NEW, proj, home, ["phase", "--repo", "svc", "--ledger", os.path.join(proj, "QA-LEDGER.json")])
    if code != 1 or so.strip() != "" or "line 1 column 3" not in se:
        return False, "another command no longer refuses: exit %s, stdout %r" % (code, so[:60])
    if OLD is None:
        return None, "the base engine is not in git: the RED half is UNMEASURED"
    code, so, se = run(OLD, proj, home, ["doctor", "--json"])
    if code != 1 or so.strip() != "" or "line 1 column 3" not in se:
        return False, "the base doctor did not stop at the refusal: exit %s, stdout %r" % (code, so[:60])
    return True, "error check + the other checks + exit 1; the base printed only the refusal"


MK_ROW = "model checking (optional):"


def drop_mk_row(text, as_json):
    """ADR-075 adds one advisory `ok` row to every doctor readout (java + the pinned TLC jar). Remove it, and the one it adds to
    the ok count, so the rest of the readout is still compared byte for byte with the base engine."""
    if as_json:
        doc = json.loads(text)
        kept = [c for c in doc.get("checks", []) if not str(c.get("title", "")).startswith(MK_ROW)]
        doc["ok"] = doc.get("ok", 0) - (len(doc.get("checks", [])) - len(kept))
        doc["checks"] = kept
        return json.dumps(doc, indent=2, ensure_ascii=False)
    out, skip, gone = [], False, 0
    for ln in text.split(chr(10)):
        if skip and ln.startswith("       "):
            skip = False
            continue
        skip = False
        if ln.strip().startswith("[OK] " + MK_ROW):
            skip, gone = True, gone + 1
            continue
        m = re.match(r"^RESULT: (\d+) ok", ln)
        if m and gone:
            ln = "RESULT: %d ok" % (int(m.group(1)) - gone) + ln[m.end():]
        out.append(ln)
    return chr(10).join(out)


def case21():
    if OLD is None:
        return None, "the base engine is not in git: the comparison is UNMEASURED"
    proj = mkproj(GOOD)
    home, hd = mkhome()
    # the comparison must not depend on what else sits in the system temp: since 2.25.3 `doctor` warns about `uscha-*` entries older than
    # 24 h there, and another block (or an earlier run) can leave one in the run root. The check gives both engines an empty temp of
    # its own (`iso` below), so it never reads the run root. It does NOT measure parity with a stale entry present: the base engine
    # has no such advisory, and the advisory itself is AC-TM-08 (T224). Nothing is planted in the shared run root (CR14-01, JDA6-01).
    pairs_new = [(SK, "<E>"), (home, "<H>"), (proj, "<P>")]
    pairs_old = [(OLD_DIR, "<E>"), (home, "<H>"), (proj, "<P>")]
    iso = tmp("uscha-dh-iso-")                    # an empty temp of the check's own: both engines see the same, empty, system temp
    for extra in (["--json"], []):
        saved_td, tempfile.tempdir = tempfile.tempdir, iso
        try:
            cn, on, en = run(NEW, proj, home, ["doctor"] + extra)
            co, oo, eo = run(OLD, proj, home, ["doctor"] + extra)
        finally:
            tempfile.tempdir = saved_td
        # the base engine (1ca9649) still printed this one title in Spanish; T200 made it English
        oo = oo.replace("QA tools no instaladas", "QA tools not installed")
        # ADR-074 registers a tenth skill: a COMPLETE skill set reads alike whatever its size (a partial one, n/m, still differs)
        on, oo = (re.sub(r"skills (\d+)/\1 next to the engine", "skills all next to the engine", x) for x in (on, oo))
        on = on.replace("uscha-status, uscha-exec-deck", "uscha-status")   # ...and its name closes the detail list
        on = drop_mk_row(on, bool(extra))         # ADR-075: the one always-shown row the base engine does not have
        if extra:                                 # both sides re-dumped alike, so only content is compared
            base_doc = json.loads(oo)
            rows = {r["target"]: r for r in base_doc["skills_installed"]}
            if not all(rows[t]["status"] == "not installed" for t in ("codex", "pi")):
                return False, "the fake home is not empty: %r" % (rows,)
            # ADR-088: codex and pi read one folder, so the base's two rows are one row that names both
            rows["codex"].update(root=rows["pi"]["root"], shared_with=["pi"])
            base_doc["skills_installed"].remove(rows["pi"])
            oo = json.dumps(base_doc, indent=2, ensure_ascii=False)
        if (cn, norm(on, pairs_new), en) != (co, norm(oo, pairs_old), eo):
            return False, "a healthy config with no registered hook reads differently (%s): exit %s vs %s" % (
                "json" if extra else "text", cn, co)
    return True, "text and json byte-identical to the base"


def case22():
    home, hd = mkhome()
    register(home, [good_cmd(os.path.join(hd, n)) for n in GUARDS])
    proj = mkproj(GOOD)
    code, so, se = run(NEW, proj, home, ["doctor", "--json"])
    doc = json.loads(so)
    for n in GUARDS:
        rows = hook_rows(doc, n)
        if no_shell(rows):
            return None, "no bash to run the hooks through: UNMEASURED"
        if len(rows) != 1 or rows[0]["level"] != "ok" or "runs" not in rows[0]["title"]:
            return False, "%s: %r" % (n, rows)
    if errors(doc) or code != 0:
        return False, "a healthy install reads exit %s, errors %r" % (code, errors(doc))
    if OLD is not None:
        code, so, se = run(OLD, proj, home, ["doctor", "--json"])
        if any("runs" in r["title"] for r in json.loads(so)["checks"] if r["title"].startswith("hook ")):
            return False, "the base already ran the hooks"
    # a PLUGIN install: the engine sits under ~/.claude/plugins/<root>/.claude/skills and the guards come
    # from <root>/hooks/hooks.json with the root variable the host expands. The guards here are shell stubs.
    home2 = tmp("uscha-dh-plug-")
    plug = os.path.join(home2, ".claude", "plugins", "uscha")
    os.makedirs(os.path.join(plug, "hooks"))
    shutil.copytree(os.path.dirname(SK), os.path.join(plug, ".claude", "skills"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(IMPL, os.path.join(plug, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py"))
    shutil.copy(os.path.join(kit, "VERSION"), os.path.join(plug, "VERSION"))
    var = chr(36) + "{CLAUDE_PLUGIN_ROOT}"
    groups = []
    for n in GUARDS:
        stub = os.path.join(plug, "hooks", n)
        with io.open(stub, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("#!/bin/sh\nexit 0\n")
        os.chmod(stub, 0o755)
        groups.append({"matcher": "*", "hooks": [{"type": "command", "command": '"' + var + "/hooks/" + n + '"'}]})
    with io.open(os.path.join(plug, "hooks", "hooks.json"), "w", encoding="utf-8") as fh:
        json.dump({"hooks": {"PreToolUse": groups}}, fh)
    plug_mod = load(os.path.join(plug, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py"), "dh_plug")
    code, so, se = run(plug_mod, proj, home2, ["doctor", "--json"])
    pdoc = json.loads(so)
    for n in GUARDS:
        rows = hook_rows(pdoc, n)
        if len(rows) != 1 or rows[0]["level"] != "ok":
            return False, "plugin install, %s: %r" % (n, rows)
    return True, "both guards ran (settings.json install and plugin hooks.json), exit 0"


def case23():
    proj = mkproj(GOOD)
    home, hd = mkhome()
    # (a) the interpreter is missing: bash exits 127 -- the registered-but-dead guard of the Windows field bug
    a = "/nonexistent/uscha-python " + shlex.quote(posix(os.path.join(hd, GUARDS[0])))
    # (b) a backslash path: bash strips the backslashes and the script is not where the command says
    b = shlex.quote(posix(sys.executable)) + " " + (hd + os.sep + GUARDS[1]).replace("/", chr(92))
    for label, cmd, name in (("missing interpreter", a, GUARDS[0]), ("backslash path", b, GUARDS[1])):
        register(home, [cmd])
        code, so, se = run(NEW, proj, home, ["doctor", "--json"])
        doc = json.loads(so)
        rows = hook_rows(doc, name)
        if no_shell(rows):
            return None, "no bash to run the hooks through: UNMEASURED"
        if len(rows) != 1 or rows[0]["level"] != "error" or "NOT RUNNABLE" not in rows[0]["title"]:
            return False, "%s: not reported as NOT RUNNABLE: %r" % (label, rows)
        if "exit " not in rows[0]["detail"] or code != 1:
            return False, "%s: detail %r, exit %s" % (label, rows[0]["detail"][:80], code)
        if label == "missing interpreter" and "127" not in rows[0]["detail"]:
            return False, "the 127 is not named: %r" % rows[0]["detail"][:80]
        if OLD is not None and label == "missing interpreter":
            co, oo, eo = run(OLD, proj, home, ["doctor", "--json"])
            od = json.loads(oo)
            if co != 0 or errors(od) or any("NOT RUNNABLE" in r["title"] for r in od["checks"]):
                return False, "the base doctor was not green on a dead hook (exit %s)" % co
    if OLD is None:
        return None, "the base engine is not in git: the RED half is UNMEASURED"
    return True, "NOT RUNNABLE for a missing interpreter (127) and a backslash path; the base said healthy"


def case24():
    proj = mkproj(GOOD)
    home, hd = mkhome()
    stub = os.path.join(hd, GUARDS[1])
    with io.open(stub, "w", encoding="utf-8") as fh:
        fh.write("import time\ntime.sleep(40)\n")
    register(home, [good_cmd(stub)])
    t0 = time.time()
    code, so, se = run(NEW, proj, home, ["doctor", "--json"], patches={"HOOK_PROBE_TIMEOUT": 1})
    took = time.time() - t0
    rows = hook_rows(json.loads(so), GUARDS[1])
    if no_shell(rows):
        return None, "no bash to run the hooks through: UNMEASURED"
    if len(rows) != 1 or rows[0]["level"] != "error" or "timed out" not in rows[0]["detail"] or code != 1:
        return False, "a hook that never answers: %r exit %s" % (rows, code)
    if took > 15:
        return False, "doctor waited %.0f s for a hook that sleeps 40 s under a 1 s timeout" % took
    return True, "timeout reported as NOT RUNNABLE, exit 1, doctor back in %.0f s" % took


def case25():
    proj = mkproj(GOOD)
    home, hd = mkhome()
    stub = os.path.join(hd, GUARDS[1])
    rec = os.path.join(tmp("uscha-dh-rec-"), "record.json")
    m1 = os.path.join(tmp("uscha-dh-m1-"), "marker1")
    m2 = os.path.join(tmp("uscha-dh-m2-"), "marker2")
    m3 = os.path.join(tmp("uscha-dh-m3-"), "marker3")
    m4 = os.path.join(tmp("uscha-dh-m4-"), "marker4")
    marker = "import sys\nopen(sys.argv[1] if len(sys.argv) > 1 else " + repr(m3) + ", 'w').close()\n"
    outside = os.path.join(tmp("uscha-dh-out-"), GUARDS[1])     # a guard-named script outside the hook dirs
    with io.open(outside, "w", encoding="utf-8") as fh:
        fh.write(marker)
    with io.open(stub, "w", encoding="utf-8") as fh:
        fh.write("import json, os, sys\nwith open(os.environ['USCHA_T201_RECORD'], 'w') as fh:\n"
                 "    json.dump({'cwd': os.getcwd(), 'stdin': sys.stdin.read()}, fh)\n")
    inline = shlex.quote(posix(sys.executable)) + " -c " + shlex.quote("open(" + repr(posix(m4)) + ", 'w').close()") \
        + " #/" + GUARDS[1]
    register(home, [good_cmd(stub), good_cmd(stub) + " ; touch " + shlex.quote(posix(m1)),
                    "touch " + shlex.quote(posix(m2)), good_cmd(outside), inline])
    code, so, se = run(NEW, proj, home, ["doctor", "--json"], env={"USCHA_T201_RECORD": posix(rec)})
    rows = hook_rows(json.loads(so), GUARDS[1])
    if no_shell(rows):
        return None, "no bash to run the hooks through: UNMEASURED"
    if not os.path.isfile(rec):
        return False, "the plain hook was not run: %r" % rows
    with io.open(rec, encoding="utf-8") as fh:
        got = json.load(fh)
    cwd = os.path.normcase(os.path.realpath(got["cwd"]))
    if cwd == os.path.normcase(os.path.realpath(proj)) or \
            not cwd.startswith(os.path.normcase(os.path.realpath(tempfile.gettempdir()))):
        return False, "the probe did not run in a temp cwd: %r" % got["cwd"]
    if os.path.exists(got["cwd"]):
        return False, "the probe cwd was left behind"
    payload = json.loads(got["stdin"])
    if payload.get("tool_name") != "Read" or payload.get("hook_event_name") != "PreToolUse" \
            or not os.path.normcase(os.path.realpath(payload["tool_input"]["file_path"])).startswith(cwd):
        return False, "the payload is not a Read inside the probe cwd: %r" % got["stdin"][:120]
    if any(os.path.exists(m) for m in (m1, m2, m3, m4)):
        return False, "doctor ran a command it must not run (operator, foreign hook, script outside the hook dirs, -c)"
    skipped = [r for r in rows if r["level"] == "warn" and "not probed" in r["title"]]
    if len(skipped) != 3 or sum("shell operator" in r["detail"] for r in skipped) != 1 \
            or sum("not a plain" in r["detail"] for r in skipped) != 2:
        return False, "the commands that must not run are not all reported as not probed: %r" % rows
    return True, "Read payload, temp cwd; operator, -c, outside-script and foreign commands never run"


def case26():
    names = sorted(n for n in os.listdir(HOOKS) if n.endswith(".py"))
    if names != sorted(NEW.HOOK_PROBE_SCRIPTS):
        return False, "hooks/ holds %r, doctor probes %r" % (names, sorted(NEW.HOOK_PROBE_SCRIPTS))
    d = tmp("uscha-dh-ro-")
    payload = NEW._doctor_probe_payload(d)
    for n in names:
        p = subprocess.run([sys.executable, os.path.join(HOOKS, n)], input=payload, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, cwd=d, env=dict(os.environ, USCHA_LEDGER=""))
        if p.returncode != 0 or p.stdout or p.stderr or os.listdir(d):
            return False, "%s: exit %s, wrote %r %r, left %r" % (n, p.returncode, p.stdout[:40], p.stderr[:40],
                                                                os.listdir(d))
    return True, "%d shipped hooks allow the probe, silent and without a file" % len(names)


try:
    for key, fn in (("AC-UX-20", case20), ("AC-UX-21", case21), ("AC-UX-22", case22), ("AC-UX-23", case23),
                    ("AC-UX-24", case24), ("AC-UX-25", case25), ("AC-UX-26", case26)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            res[key], why[key] = False, "raised %s: %s" % (type(exc).__name__, exc)
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".doctor-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T201_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
