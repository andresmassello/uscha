import builtins, contextlib, importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
IMPL = os.path.join(kit, ".claude", "skills", "uscha-devloop", "_qa_ledger_impl.py")
OLD_REF = "v2.20.1:uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py"
BOM = b"\xef\xbb\xbf"
TMPS, res, why = [], {}, {}


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE)
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


NEW = load(IMPL, "cfg_new")
OLDSRC = git_show(OLD_REF)
OLD = None
if OLDSRC is not None:
    _od = tempfile.mkdtemp(prefix="uscha-cfg-old-")
    TMPS.append(_od)
    with io.open(os.path.join(_od, "_qa_ledger_impl.py"), "wb") as fh:
        fh.write(__import__("_legacy_en").to_english(OLDSRC))
    OLD = load(os.path.join(_od, "_qa_ledger_impl.py"), "cfg_old")

LIVE = {"version": "0", "defaults": {"qa_tools_external": ["judgment-day"],
                                     "fidelity": {"gate": ["semantic"]}},
        "repos": [{"name": "svc", "type": "python", "path": ".", "test_command": "live-cmd"}],
        "language": {"conversation": "es"}, "review_tiers": {"default": "standard"},
        "slices": {"parallel": "auto", "max_parallel": 3}, "model_check": {"mode": "gate"}}


def quiet_main(mod, argv):
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            mod.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue()


def mkproj(raw, bom):
    """a project whose ledger was frozen from a plain config, then its LIVE config replaced by raw"""
    d = os.path.realpath(tempfile.mkdtemp(prefix="uscha-cfg-"))
    TMPS.append(d)
    base = {"version": "0", "project": None, "defaults": {},
            "repos": [{"name": "svc", "type": "python", "path": d, "test_command": "frozen-cmd"}]}
    cp = os.path.join(d, "uscha.config.json")
    with io.open(cp, "w", encoding="utf-8") as fh:
        json.dump(base, fh)
    old = os.getcwd()
    os.chdir(d)
    try:
        quiet_main(NEW, ["init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json"])
    finally:
        os.chdir(old)
    put(d, raw, bom)
    return d


def put(d, raw, bom):
    with io.open(os.path.join(d, "uscha.config.json"), "wb") as fh:
        fh.write((BOM if bom else b"") + raw)


def jraw(doc):
    return json.dumps(doc, indent=2).encode("utf-8")


def norm(val, d):
    return (repr(val).replace(d.replace(chr(92), chr(92) * 2), "<D>").replace(d, "<D>")
            .replace(d.replace(chr(92), "/"), "<D>"))


def consumers(mod, d):
    """{name: outcome} for each consumer, run in the project directory, one call each"""
    led = os.path.join(d, "QA-LEDGER.json")
    old = os.getcwd()
    os.chdir(d)
    out = {}
    try:
        with io.open(led, encoding="utf-8") as fh:
            ledger = json.load(fh)             # raw: _load itself refuses a malformed config (2.21.0)

        def run(name, fn):
            try:
                out[name] = ("ok", norm(fn(), d))
            except SystemExit as exc:
                out[name] = ("exit", norm(str(exc), d))
            except Exception as exc:
                out[name] = ("raised " + type(exc).__name__, norm(str(exc), d))
        run("language", lambda: mod._live_language(led))
        run("review_tiers", lambda: mod._tiers_cfg_from(None, led))
        run("test_command", lambda: mod._resolve_test_command(ledger, "svc", led))
        run("qa_tools_external", lambda: mod._effective_qa_external(None, led))
        run("slices_declared", lambda: mod._slices_declared(ledger, led))
        run("slices_cfg", lambda: mod._slices_cfg(ledger, led))
        run("model_check", lambda: mod._mk_config(led))
        code, text = quiet_main(mod, ["fidelity", "--ledger", led, "--repo", "svc",
                                      "--config", "uscha.config.json"])
        out["fidelity"] = ("exit %s" % code, norm(text, d))
        code, text = quiet_main(mod, ["doctor", "--ledger", led, "--json"])
        try:
            seen = json.loads(text)
            mine = [c for c in seen.get("checks") or []
                    if c.get("title", "").startswith(("project", "language", "effective", "review_tiers",
                                                      "risk profile", "QA tools"))]
            out["doctor"] = ("checks", norm([seen.get("effective"), mine], d))
        except ValueError:
            out["doctor"] = ("exit %s" % code, norm(text, d))
    finally:
        os.chdir(old)
    return out


def case_a():
    plain = mkproj(jraw(LIVE), False)
    bommed = mkproj(jraw(LIVE), True)
    p, b = consumers(NEW, plain), consumers(NEW, bommed)
    want = {"language": "es", "review_tiers": "standard", "test_command": "live-cmd",
            "qa_tools_external": "judgment-day", "slices_declared": "True", "slices_cfg": "auto",
            "model_check": "gate"}
    for k, frag in want.items():
        if p[k][0] != "ok" or frag not in p[k][1]:
            return False, "the BOM-less control reads %s as %r" % (k, p[k])
    if not p["fidelity"][0].endswith("2") or "ADVISORY" not in p["fidelity"][1]:
        return False, "the BOM-less control did not read the fidelity gate: %r" % (p["fidelity"],)
    diff = [k for k in sorted(p) if p[k] != b[k]]
    if diff:
        return False, "BOM differs from BOM-less in: " + ", ".join(
            "%s (%r vs %r)" % (k, b[k][0], p[k][0]) for k in diff)
    if OLD is None:
        return None, "v2.20.1 tag not in git: the RED half is UNMEASURED"
    po, bo = consumers(OLD, plain), consumers(OLD, bommed)
    if po != p:
        return False, "the BOM-less answers moved since v2.20.1: %r / %r " % (po["doctor"], p["doctor"]) + ", ".join(
            k for k in sorted(p) if po[k] != p[k])
    odiff = [k for k in sorted(po) if po[k] != bo[k]]
    if not odiff or not set(odiff) <= set(p) or not {"language", "review_tiers", "test_command", "qa_tools_external", "slices_declared",
            "slices_cfg", "model_check"} <= set(odiff):
        return False, "the detector does not flag v2.20.1: it differs only in %r" % (odiff,)
    return True, "%d consumers equal with a BOM; v2.20.1 differed in %s" % (len(p), ", ".join(odiff))


def case_b():
    raw = b"{ this is not json"
    d = mkproj(raw, False)
    new = consumers(NEW, d)
    # 2.21.0: a malformed config is refused by every consumer (T198 / AC-UX-01 measures the one message and
    # exit code and the v2.20.2 swallowing); here the table of consumers stays whole, none answers
    for k in ("language", "review_tiers", "test_command", "qa_tools_external", "slices_declared", "model_check"):
        if new[k][0] != "exit" or "is corrupt (invalid JSON" not in new[k][1]:
            return False, "%s did not refuse a malformed config: %r" % (k, new[k])
    if new["slices_cfg"][0] != "exit" or "is corrupt (invalid JSON" not in new["slices_cfg"][1]:
        return False, "slices_cfg did not refuse: %r" % (new["slices_cfg"],)
    if "is corrupt (invalid JSON" not in new["fidelity"][0] + new["fidelity"][1]:
        return False, "fidelity did not refuse: %r" % (new["fidelity"],)
    return True, "%d consumers refuse a malformed config (exit 1, one message)" % len(new)


def counting_open():
    calls = []
    real = builtins.open

    def spy(file, *a, **kw):
        if isinstance(file, (str, bytes, os.PathLike)):
            calls.append(os.path.realpath(os.fsdecode(file)))
        return real(file, *a, **kw)
    return calls, real, spy


def opens_of_config(mod, d, argv):
    led = os.path.join(d, "QA-LEDGER.json")
    cfg = os.path.realpath(os.path.join(d, "uscha.config.json"))
    calls, real, spy = counting_open()
    old = os.getcwd()
    os.chdir(d)
    builtins.open = spy
    io.open = spy
    try:
        code, text = quiet_main(mod, [argv[0], "--ledger", led] + argv[1:])
    finally:
        builtins.open = real
        io.open = real
        os.chdir(old)
    return calls.count(cfg), code


def case_c():
    d = mkproj(jraw(LIVE), False)
    n, code = opens_of_config(NEW, d, ["doctor", "--json"])
    if n != 1:
        return False, "doctor opened the config %d times (want 1; exit %s)" % (n, code)
    n2, code2 = opens_of_config(NEW, d, ["qa-tools-check", "--repo", "svc", "--json"])
    if n2 > 1:
        return False, "qa-tools-check opened the config %d times (want at most 1)" % n2
    if OLD is None:
        return None, "v2.20.1 tag not in git: the RED half is UNMEASURED (new opens: %d / %d)" % (n, n2)
    o, _c = opens_of_config(OLD, d, ["doctor", "--json"])
    if o <= 1:
        return False, "the counter does not see v2.20.1 reading it %d times" % o
    return True, "doctor: %d open (v2.20.1: %d); qa-tools-check: %d" % (n, o, n2)


def case_d():
    d = mkproj(jraw(LIVE), False)
    led = os.path.join(d, "QA-LEDGER.json")
    seen = []
    for mod in ([NEW] + ([OLD] if OLD is not None else [])):
        os.chdir(d)
        try:
            put(d, jraw(LIVE), False)
            c1, t1 = quiet_main(mod, ["doctor", "--ledger", led, "--json"])
            tiers1 = mod._tiers_cfg_from(None, led)
            edited = json.loads(json.dumps(LIVE))
            edited["language"]["conversation"] = "pt-BR"
            edited["review_tiers"] = {"default": "deep"}
            put(d, jraw(edited), False)
            c2, t2 = quiet_main(mod, ["doctor", "--ledger", led, "--json"])
            tiers2 = mod._tiers_cfg_from(None, led)
        finally:
            os.chdir(os.path.dirname(d))
        lang_seen = "pt-BR" in t2 and "pt-BR" not in t1
        seen.append((lang_seen, tiers1, tiers2))
    new = seen[0]
    if not (new[0] and new[1] == {"default": "standard"} and new[2] == {"default": "deep"}):
        return False, "the second command did not see the edit: %r" % (new,)
    if OLD is None:
        return None, "v2.20.1 tag not in git: the RED half is UNMEASURED"
    if seen[1][2] == {"default": "deep"}:
        return False, "the detector sees no staleness in v2.20.1: %r" % (seen[1],)
    return True, "an edit between two commands is seen; v2.20.1 kept review_tiers %r" % (seen[1][2],)


try:
    for key, fn in (("AC-SM-05", case_a), ("AC-SM-06", case_b), ("AC-SM-07", case_c), ("AC-SM-08", case_d)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            import traceback
            res[key], why[key] = False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-400:])
finally:
    os.chdir(os.path.dirname(kit))
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".config-reader-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T195_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
