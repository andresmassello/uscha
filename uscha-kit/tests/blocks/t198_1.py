import contextlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
root = os.path.dirname(kit)
SK = os.path.join(kit, ".claude", "skills", "uscha-devloop")
IMPL = os.path.join(SK, "_qa_ledger_impl.py")
REL = "uscha-kit/.claude/skills/uscha-devloop/_qa_ledger_impl.py"
BASE_REFS = ("v2.20.2", "65955cc")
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


NEW = load(IMPL, "ux_new")
OLD = None
for _ref in BASE_REFS:
    _src = git_show(_ref + ":" + REL)
    if _src is not None:
        _od = tempfile.mkdtemp(prefix="uscha-ux-old-")
        TMPS.append(_od)
        with io.open(os.path.join(_od, "_qa_ledger_impl.py"), "wb") as fh:
            fh.write(_src)
        OLD = load(os.path.join(_od, "_qa_ledger_impl.py"), "ux_old")
        break

# the v2.20.2 messages of the derived phase and of convergence, as 2.21.0 prints them (the language moved, the
# structure did not): the text-equality halves compare the old output through this table
LEGACY = [
    ("ledger virgen para el repo — nada medido aun", "virgin ledger for the repo — nothing measured yet"),
    ("snapshots medidos, ningun paso de QA todavia", "measured snapshots, no QA step yet"),
    ("pasos de QA registrados, aun sin converger", "QA steps recorded, not yet converged"),
    ("la evidencia medida no contiene tests ejecutados", "the measured evidence contains no executed tests"),
    ("ciclo de agente limpio", "clean agent cycle"),
    ("tests verdes (medidos)", "green tests (measured)"),
    ("falta clean-room verde para", "no green clean-room for"),
]
LIVE = {"version": "0", "defaults": {}, "language": {"conversation": "es"},
        "repos": [{"name": "svc", "type": "python", "path": ".", "test_command": "live-cmd"}]}
BAD = b"{ this is not json"


def inproc(mod, argv, patches=None, cwd=None):
    """(exit code, stdout, stderr) of main(argv) in this interpreter; a str SystemExit is code 1"""
    out, err = io.StringIO(), io.StringIO()
    code = 0
    old = os.getcwd()
    saved = {}
    for k, v in (patches or {}).items():
        saved[k] = getattr(mod, k)
        setattr(mod, k, v)
    if cwd:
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
        os.chdir(old)
        for k, v in saved.items():
            setattr(mod, k, v)
    so, se = out.getvalue(), err.getvalue()
    if mod is OLD:     # 2.21.0 translated the engine messages: read the v2.20.2 text through the translation
        for a, b in LEGACY:
            so, se = so.replace(a, b), se.replace(a, b)
    return code, so, se


def mkproj(raw):
    """a project whose ledger was frozen from a plain config; raw=None removes the live config"""
    d = os.path.realpath(tempfile.mkdtemp(prefix="uscha-ux-"))
    TMPS.append(d)
    base = {"version": "0", "project": None, "defaults": {},
            "repos": [{"name": "svc", "type": "python", "path": d, "test_command": "frozen-cmd"}]}
    cp = os.path.join(d, "uscha.config.json")
    with io.open(cp, "w", encoding="utf-8") as fh:
        json.dump(base, fh)
    inproc(NEW, ["init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json"], cwd=d)
    if raw is None:
        os.remove(cp)
    else:
        with io.open(cp, "wb") as fh:
            fh.write(raw)
    return d


def norm(text, d):
    t = (text.replace(d.replace(chr(92), chr(92) * 2), "<D>").replace(d, "<D>")
         .replace(d.replace(chr(92), "/"), "<D>"))
    return re.sub(r"<D>[" + chr(92) * 2 + "/]+", "", t)       # the file is named relative or absolute: same words


def refusal_of(mod, d, fn):
    old = os.getcwd()
    os.chdir(d)
    try:
        try:
            return "ok", norm(repr(fn()), d)
        except SystemExit as exc:
            return "exit", norm(str(exc), d)
        except Exception as exc:
            return "raised " + type(exc).__name__, norm(str(exc), d)
    finally:
        os.chdir(old)


def rawledger(led):
    """the ledger as written, without _load: _load itself refuses a malformed config, and each consumer
    must be shown refusing on its own"""
    with io.open(led, encoding="utf-8") as fh:
        return json.load(fh)


def case_01():
    d = mkproj(BAD)
    led = os.path.join(d, "QA-LEDGER.json")
    outs = {}
    for name, fn in (
            ("language", lambda: NEW._live_language(led)),
            ("review_tiers", lambda: NEW._tiers_cfg_from(None, led)),
            ("slices_declared", lambda: NEW._slices_declared(rawledger(led), led)),
            ("slices_cfg", lambda: NEW._slices_cfg(rawledger(led), led)),
            ("model_check", lambda: NEW._mk_config(led)),
            ("test_command", lambda: NEW._resolve_test_command(rawledger(led), "svc", led)),
            ("qa_tools_external", lambda: NEW._effective_qa_external(None, led))):
        outs[name] = refusal_of(NEW, d, fn)
    bad = [k for k, v in outs.items() if v[0] != "exit"]
    if bad:
        return False, "consumers that did not refuse: " + ", ".join("%s=%r" % (k, outs[k]) for k in bad)
    msgs = set(v[1] for v in outs.values())
    if len(msgs) != 1:
        return False, "the consumers do not share one message: %r" % (sorted(msgs),)
    msg = msgs.pop()
    for frag in ("uscha.config.json", "invalid JSON", "line 1 column 3"):
        if frag not in msg:
            return False, "the message lacks %r: %r" % (frag, msg)
    # the commands: exit 1, the same message on stderr, nothing on stdout
    live_off = {"_live_language": lambda *a, **k: dict((x, ("en", "default")) for x in ("conversation", "artifacts"))}
    cli = (("phase", ["phase", "--repo", "svc", "--ledger", led], None),
           ("converged", ["converged", "--repo", "svc", "--ledger", led], None),
           ("profile (consumer alone)", ["profile", "--ledger", led], live_off),
           ("fidelity (consumer alone)", ["fidelity", "--ledger", led, "--repo", "svc",
                                          "--config", "uscha.config.json"], live_off),
           ("model-check (consumer alone)", ["model-check", "--ledger", led, "--root", d,
                                             "--from-adr", "ADR-001"], live_off),
           ("slice-plan (consumer alone)", ["slice-plan", "--ledger", led], live_off))
    for label, argv, patches in cli:
        code, so, se = inproc(NEW, argv, patches=patches, cwd=d)
        if code != 1 or so.strip() != "" or msg not in norm(se, d):
            return False, "%s: exit %s, stdout %r, stderr %r (want exit 1, empty stdout, %r)" % (
                label, code, so[:80], norm(se, d)[:160], msg[:80])
    if OLD is None:
        return None, "the v2.20.2 reference is not in git: the RED half is UNMEASURED"
    swallowed = []
    for name, fn in (("language", lambda: OLD._live_language(led)),
                     ("review_tiers", lambda: OLD._tiers_cfg_from(None, led)),
                     ("slices_declared", lambda: OLD._slices_declared(rawledger(led), led)),
                     ("model_check", lambda: OLD._mk_config(led))):
        if refusal_of(OLD, d, fn)[0] == "ok":
            swallowed.append(name)
    code, so, se = inproc(OLD, ["profile", "--ledger", led], patches={
        "_live_language": live_off["_live_language"]}, cwd=d)
    if code in (0, 2) and "is corrupt" not in so + se:
        swallowed.append("profile")
    code, so, se = inproc(OLD, ["fidelity", "--ledger", led, "--repo", "svc", "--config",
                                "uscha.config.json"], patches={
        "_live_language": live_off["_live_language"]}, cwd=d)
    if code == 2 and "unreadable" in se:
        swallowed.append("fidelity(exit 2)")
    if len(swallowed) < 6:
        return False, "the detector sees too few swallowing consumers in v2.20.2: %r" % (swallowed,)
    return True, "9 consumers refuse with exit 1 and one message; v2.20.2 swallowed: " + ", ".join(swallowed)


def case_02():
    d = mkproj(None)
    led = os.path.join(d, "QA-LEDGER.json")
    if NEW._live_language(led) != dict((k, ("en", "default")) for k in ("conversation", "artifacts")):
        return False, "a missing config no longer reads as the default language"
    if NEW._tiers_cfg_from(None, led) is not None or NEW._mk_config(led) is not None:
        return False, "a missing config declares review_tiers or model_check"
    if NEW._slices_declared(NEW._load(led), led) is not False:
        return False, "a missing config declares slices"
    seen = {}
    shutil.rmtree(os.path.join(d, ".uscha"), ignore_errors=True)
    for label, argv in (("profile", ["profile", "--ledger", led]),
                        ("fidelity", ["fidelity", "--ledger", led, "--repo", "svc"]),
                        ("phase", ["phase", "--repo", "svc", "--ledger", led]),
                        ("converged", ["converged", "--repo", "svc", "--ledger", led])):
        code, so, se = inproc(NEW, argv, cwd=d)
        if "is corrupt" in so + se:
            return False, "%s refused a MISSING config: %r" % (label, (so + se)[:120])
        seen[label] = (code, norm(so, d), norm(se, d))
    if seen["profile"][0] != 2 or "no profile data" not in seen["profile"][1]:
        return False, "profile on a missing config: %r" % (seen["profile"],)
    if OLD is None:
        return None, "the v2.20.2 reference is not in git: the equality half is UNMEASURED"
    for label, argv in (("profile", ["profile", "--ledger", led]),
                        ("fidelity", ["fidelity", "--ledger", led, "--repo", "svc"]),
                        ("phase", ["phase", "--repo", "svc", "--ledger", led]),
                        ("converged", ["converged", "--repo", "svc", "--ledger", led])):
        if label == "profile":
            shutil.rmtree(os.path.join(d, ".uscha"), ignore_errors=True)
        code, so, se = inproc(OLD, argv, cwd=d)
        if (code, norm(so, d), norm(se, d)) != seen[label]:
            return False, "%s differs from v2.20.2 on a MISSING config: %r vs %r" % (
                label, seen[label], (code, norm(so, d), norm(se, d)))
    return True, "a missing config answers exactly as v2.20.2 in 4 commands and 4 consumers"


# --- item 13: --json on the read verbs -----------------------------------------------------------
def pair(argv, patches=None, cwd=None, old=True):
    """text run + json run on NEW, and the text run on OLD: returns (text, json_run, old_text)"""
    t = inproc(NEW, argv, patches=patches, cwd=cwd)
    j = inproc(NEW, argv + ["--json"], patches=patches, cwd=cwd)
    o = inproc(OLD, argv, patches=patches, cwd=cwd) if (old and OLD is not None) else None
    return t, j, o


def judge_json(label, t, j, o, want_verdict, need):
    """the shared checks: same exit code, stdout is one JSON document, text byte-identical to v2.20.2,
    and the verdict plus every key in need is present"""
    if j[0] != t[0]:
        return "%s: exit %s in json, %s in text" % (label, j[0], t[0])
    try:
        doc = json.loads(j[1])
    except ValueError:
        return "%s: stdout is not one JSON document: %r" % (label, j[1][:100])
    if j[1] != json.dumps(doc, indent=2, ensure_ascii=False) + "\n" and \
            j[1] != json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n":
        return "%s: not the json layout of the engine (indent 2)" % label
    if doc.get("verdict") != want_verdict:
        return "%s: verdict %r, want %r" % (label, doc.get("verdict"), want_verdict)
    for k in need:
        if k not in doc:
            return "%s: key %r missing from %r" % (label, k, sorted(doc))
    if o is not None and (o[0], o[1], o[2]) != (t[0], t[1], t[2]):
        return "%s: the text mode moved since v2.20.2" % label
    return None


def case_03():
    d = mkproj(json.dumps(LIVE).encode("utf-8"))
    led = os.path.join(d, "QA-LEDGER.json")
    argv = ["converged", "--repo", "svc", "--ledger", led]
    t, j, o = pair(argv, cwd=d)
    err = judge_json("converged (not)", t, j, o, "NOT-CONVERGED", ("repo", "converged", "reasons"))
    if err:
        return False, err
    doc = json.loads(j[1])
    if "; ".join(doc["reasons"]) not in t[1] or not doc["reasons"] or doc["converged"] is not False:
        return False, "the reasons differ from the text: %r vs %r" % (doc, t[1])
    P = {"_converged": lambda *a, **k: (True, [])}
    t, j, o = pair(argv, patches=P, cwd=d)
    err = judge_json("converged (yes)", t, j, o, "CONVERGED", ("repo", "converged", "reasons"))
    if err or t[0] != 0 or json.loads(j[1])["converged"] is not True:
        return False, err or "converged: exit %s" % t[0]
    if OLD is not None and inproc(OLD, argv + ["--json"], cwd=d)[0] != 2:
        return False, "v2.20.2 accepts converged --json (the RED half has nothing to prove)"
    return True, "converged: verdict, repo and %d reason(s); exit 1/0 as the text" % len(doc["reasons"])


def case_04():
    d = mkproj(json.dumps(LIVE).encode("utf-8"))
    led = os.path.join(d, "QA-LEDGER.json")

    def ledger_with(sets):
        its = [{"tool": "code-review", "fingerprint": "fp%d" % i, "finding_ids": ids}
               for i, ids in enumerate(sets)]
        return {"repos": {"svc": {"iterations": its}}, "config": {}}
    argv = ["oscillation", "--repo", "svc", "--tool", "code-review", "--ledger", led]
    same = [["a", "b"]] * 4
    cases = ((same, "OSCILLATING", 1, True), ([["a"], ["b"]], "CLEAR", 0, False), ([], "UNMEASURED", 2, None))
    for sets, verdict, code, osc in cases:
        L = ledger_with(sets)
        P = {"_load": lambda *a, **k: L}
        t, j, o = pair(argv, patches=P, cwd=d)
        err = judge_json("oscillation " + verdict, t, j, o, verdict, ("repo", "tool", "oscillating", "detail"))
        if err:
            return False, err
        if t[0] != code or json.loads(j[1])["oscillating"] != osc:
            return False, "oscillation %s: exit %s oscillating %r" % (verdict, t[0], json.loads(j[1])["oscillating"])
        det = json.loads(j[1])["detail"]
        if det and det not in t[1] + t[2]:
            return False, "the detail %r is not in the text %r" % (det, t[1])
    return True, "oscillation: OSCILLATING / CLEAR / UNMEASURED, exit 1/0/2 as the text"


def case_05():
    d = mkproj(json.dumps(LIVE).encode("utf-8"))
    led = os.path.join(d, "QA-LEDGER.json")
    argv = ["check-coverage", "--repo", "svc", "--ledger", led]
    for pct, verdict, code in ((80.0, "OK", 0), (40.0, "BELOW", 1)):
        P = {"_coverage_live": lambda *a, **k: {"pct": pct, "report_found": True}}
        t, j, o = pair(argv, patches=P, cwd=d)
        err = judge_json("check-coverage " + verdict, t, j, o, verdict, ("repo", "coverage_pct", "threshold"))
        if err or t[0] != code:
            return False, err or "check-coverage %s: exit %s" % (verdict, t[0])
        doc = json.loads(j[1])
        if doc["coverage_pct"] != pct or ("coverage %s%% vs threshold %s%%" % (pct, doc["threshold"])) not in t[1]:
            return False, "the numbers differ from the text: %r vs %r" % (doc, t[1])
    for label, cov in (("no report", {"pct": 0.0, "report_found": False}),
                       ("unattested", {"pct": 0.0, "report_found": True, "unattested": "hand-written"})):
        P = {"_coverage_live": lambda *a, **k: cov}
        t, j, o = pair(argv, patches=P, cwd=d)
        err = judge_json("check-coverage " + label, t, j, o, "UNMEASURED", ("repo", "reason"))
        if err or t[0] != 2:
            return False, err or "check-coverage %s: exit %s" % (label, t[0])
        if json.loads(j[1])["reason"] not in t[1]:
            return False, "the reason is not in the text: %r" % (t[1],)
    return True, "check-coverage: OK / BELOW / UNMEASURED(x2), exit 0/1/2 as the text"


def case_06():
    r = os.path.realpath(tempfile.mkdtemp(prefix="uscha-ux-mk-"))
    TMPS.append(r)
    adr = os.path.join(r, "docs", "adr")
    os.makedirs(adr)

    def put(name, body):
        with io.open(os.path.join(adr, name), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body)
    put("ADR-001-decided.md", "---\nmodel: not-needed -- a pure rename\n---\n# ADR-001\n")
    argv = ["model-check", "--root", r, "--from-adr", "ADR-001"]
    t, j, o = pair(argv, cwd=r)
    err = judge_json("model-check ok", t, j, o, "OK", ("from_adr", "manifests", "adrs", "findings", "advisories"))
    if err or t[0] != 0 or json.loads(j[1])["findings"] != []:
        return False, err or "model-check ok: exit %s %r" % (t[0], j[1][:120])
    put("ADR-002-undecided.md", "---\nstatus: Proposed\n---\n# ADR-002\n")
    t, j, o = pair(argv, cwd=r)
    err = judge_json("model-check fail", t, j, o, "FAIL", ("from_adr", "findings"))
    if err or t[0] != 1:
        return False, err or "model-check fail: exit %s" % t[0]
    doc = json.loads(j[1])
    if not doc["findings"] or any(("MODEL-CHECK: " + f) not in t[1] for f in doc["findings"]):
        return False, "the findings differ from the text: %r vs %r" % (doc["findings"], t[1])
    t, j, o = pair(["model-check", "--root", r], cwd=r)
    err = judge_json("model-check none", t, j, o, "NOT-DECLARED", ("from_adr",))
    if err or t[0] != 0:
        return False, err or "model-check none: exit %s" % t[0]
    code, so, se = inproc(NEW, argv + ["--run", "--json"], cwd=r)
    if code != 2 or so.strip() != "" or "--json" not in se:
        return False, "--run --json: exit %s stdout %r stderr %r (want a usage refusal, exit 2)" % (code, so, se[:100])
    return True, "model-check: OK / FAIL / NOT-DECLARED, exit 0/1/0 as the text; --run --json refused"


def case_07():
    r = os.path.realpath(tempfile.mkdtemp(prefix="uscha-ux-fx-"))
    TMPS.append(r)
    out = os.path.join(r, "F.json")
    code, so, se = inproc(NEW, ["facts", "--out", out], cwd=r)
    if code != 0 or not os.path.isfile(out):
        return False, "could not derive the facts: exit %s %r" % (code, (so + se)[:120])
    clean = os.path.join(r, "claims.md")
    with io.open(clean, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("nothing the facts gate recognises\n")
    argv = ["facts", "--out", out, "--check", clean]
    t, j, o = pair(argv, cwd=r, old=False)       # the facts derive from the tree the engine sits in: no v2.20.2 twin here
    if t[1] != "FACTS: 1 file(s) checked, every claim matches the derived facts" + chr(10):
        return False, "the facts text moved: %r" % (t[1],)
    err = judge_json("facts ok", t, j, o, "OK", ("files_checked", "problems"))
    if err or t[0] != 0 or json.loads(j[1])["files_checked"] != 1:
        return False, err or "facts ok: exit %s %r" % (t[0], j[1][:100])
    with io.open(out, "a", encoding="utf-8") as fh:
        fh.write("\n")
    t, j, o = pair(argv, cwd=r, old=False)
    err = judge_json("facts drift", t, j, o, "DRIFT", ("files_checked", "problems"))
    if err or t[0] != 1:
        return False, err or "facts drift: exit %s" % t[0]
    doc = json.loads(j[1])
    p0 = (doc["problems"] or [{}])[0]
    for k in ("file", "line", "claim", "claimed", "actual"):
        if k not in p0:
            return False, "a problem lacks %r: %r" % (k, p0)
    if ("FACTUAL DRIFT: %d claim(s)" % len(doc["problems"])) not in t[1]:
        return False, "the count differs from the text: %r vs %r" % (len(doc["problems"]), t[1])
    for extra in (["--write", clean], []):
        code, so, se = inproc(NEW, ["facts", "--out", out, "--json"] + extra, cwd=r)
        if code != 2 or so.strip() != "" or "--check" not in se:
            return False, "facts --json outside --check: exit %s stdout %r stderr %r" % (code, so[:60], se[:100])
    return True, "facts --check: OK / DRIFT, exit 0/1 as the text; --json outside --check refused"


def case_08():
    """the verbs that are not readers stay as they are; the reader that is already JSON stays so"""
    for verb, argv in (("cycle", ["cycle", "start", "x", "--json"]),
                       ("review-tier", ["review-tier", "--repo", "svc", "--tier", "deep", "--json"])):
        code, so, se = inproc(NEW, argv)
        if code != 2 or "unrecognized arguments" not in se:
            return False, "%s grew a --json flag: exit %s %r" % (verb, code, se[:100])
    d = mkproj(json.dumps(LIVE).encode("utf-8"))
    code, so, se = inproc(NEW, ["pr-gate", "--cwd", d], cwd=d)
    try:
        doc = json.loads(so)
    except ValueError:
        return False, "pr-gate no longer prints one JSON document: %r" % so[:80]
    if "ok" not in doc:
        return False, "pr-gate JSON lost its verdict: %r" % sorted(doc)
    return True, "cycle and review-tier (writers) take no --json; pr-gate already prints JSON only"


# --- item 20b: TRACED and TAGGED are gone ---------------------------------------------------------
def case_09():
    LADDER = ("UNMEASURED", "MEASURED_PASS", "MEASURED_FAIL", "QUARANTINE")
    if tuple(NEW.TOP_STATES) != LADDER:
        return False, "TOP_STATES is %r" % (NEW.TOP_STATES,)
    sys.path.insert(0, SK)
    import uscha_top
    if set(uscha_top.PALETTE) != set(LADDER) or set(uscha_top.ACTIONS) != set(LADDER):
        return False, "palette %r / actions %r are not the ladder" % (sorted(uscha_top.PALETTE), sorted(uscha_top.ACTIONS))
    # nothing can produce either state: no source line of either file names one as a value
    word = ("TRA" + "CED", "TAG" + "GED")
    for p in (IMPL, os.path.join(SK, "uscha_top.py")):
        with io.open(p, encoding="utf-8") as fh:
            body = fh.read()
        for w in word:
            if w in body:
                return False, "%s still names %s" % (os.path.basename(p), w)
    fx = os.path.join(kit, "tests", "fixtures", "uscha-top")
    gone = [os.path.join(fx, "state", "state-traced-tagged.json"),
            os.path.join(fx, "golden", "traced-tagged-100x32.golden.txt"),
            os.path.join(fx, "golden", "traced-tagged-80x24.golden.txt")]
    if any(os.path.exists(g) for g in gone):
        return False, "a fixture for the removed rungs is still in the tree"
    src = os.path.join(fx, "fixture-healthy")
    d = os.path.realpath(tempfile.mkdtemp(prefix="uscha-ux-top-"))
    TMPS.append(d)
    shutil.copytree(src, os.path.join(d, "p"))
    code, so, se = inproc(NEW, ["top", "--json", "--ledger", "QA-LEDGER.json"], cwd=os.path.join(d, "p"))
    try:
        doc = json.loads(so)
    except ValueError:
        return False, "top --json is not JSON: exit %s %r" % (code, (so + se)[:120])
    counts = doc.get("counts") or {}
    if "traced" in counts or "tagged" in counts:
        return False, "top --json counts still carry %r" % sorted(counts)
    if any(o.get("state") not in LADDER for o in doc.get("obligations") or []):
        return False, "an obligation state is outside the ladder"
    if OLD is not None and tuple(OLD.TOP_STATES) == LADDER:
        return False, "v2.20.2 already had the short ladder (the RED half has nothing to prove)"
    return True, "top ladder is %d states; palette, hints, counts and fixtures carry no other" % len(LADDER)


try:
    for key, fn in (("AC-UX-01", case_01), ("AC-UX-02", case_02), ("AC-UX-03", case_03),
                    ("AC-UX-04", case_04), ("AC-UX-05", case_05), ("AC-UX-06", case_06),
                    ("AC-UX-07", case_07), ("AC-UX-08", case_08), ("AC-UX-09", case_09)):
        try:
            res[key], why[key] = fn()
        except Exception as exc:
            import traceback
            res[key], why[key] = False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-500:])
finally:
    os.chdir(root)
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".ux-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T198_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
