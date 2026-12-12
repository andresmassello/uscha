import ast, html, importlib.util, io, json, os, re, subprocess, sys, sysconfig, tempfile
kit = os.path.abspath(sys.argv[1])
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
SKILL = os.path.join(kit, ".claude", "skills", "uscha-exec-deck")
RENDER = os.path.join(SKILL, "exec-deck-render.py")
TEMPLATE = os.path.join(SKILL, "exec-deck.template.html")
NL = chr(10)
TMPS = []
res, why = {}, {}


def tmp():
    d = tempfile.mkdtemp(prefix="uscha-ed-")
    TMPS.append(d)
    return d


def write(path, body):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def read(path):
    with io.open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def jload(path):
    return json.loads(read(path))


# ---- the fixture datasets, with known values -------------------------------------------------------------------------
def rows_fixture(extra_open=0, no_open=False):
    """28 criteria: 17 green, 3 red, 2 unmeasured, 5 not-reported, 1 unlisted; 11 are open. `extra_open` adds not-reported rows."""
    rows = []

    def add(n, cap, status, tag):
        for i in range(n):
            rows.append({"ac": "AC-%s-%02d" % (tag, i + 1), "capability": cap, "area": "Area " + tag, "status": status,
                         "criterion": "criterion %s %d is described here." % (tag, i + 1)})
    add(10, "money", "green", "MG")
    if not no_open:
        add(2, "money", "red", "MR")
    add(7, "mail", "green", "NG")
    if not no_open:
        add(1, "mail", "red", "NR")
        add(2, "mail", "unmeasured", "NU")
        add(5, "mail", "not-reported", "NN")
        add(1, "unlisted", "unlisted", "ZZ")
        add(extra_open, "mail", "not-reported", "XX")
    return rows


CAPS = [{"capability": "money", "title": "Money is right", "promise": "Totals add up.", "order": 0},
        {"capability": "mail", "title": "People are told", "promise": "Events send a mail.", "order": 1},
        {"capability": "unlisted", "title": "Measured, not listed in the acceptance file", "promise": "", "order": 2}]
REASONS = ["completion gate: code-review never ran on the final tree",
           "completion gate: the last witnessed test-run TR-42 ran on older code (a.py changed since): run `test-run` again"]
STATUS = {"phase": "qa", "phaseLabel": "Quality assurance (review loop)", "loops": 6, "score": 63.7, "band": "IN PROGRESS",
          "acceptanceDone": 143, "acceptanceTotal": 212, "nextId": "AC-MR-1", "nextText": "a refund reverses the total.",
          "measuredAt": "2026-03-03T08:00:00+00:00", "lastRunId": "TR-42", "lastRunStatus": "PASSED",
          "lastRunAt": "2026-03-04T10:00:00+00:00", "lastRunMinutes": 12.5, "lastRelease": "2.31.4",
          "lastReleaseAt": "2026-02-27T09:00:00+00:00", "readinessReasons": REASONS, "evidenceCurrent": True,
          "evidenceReason": "the last witnessed test-run TR-42 ran on the current code"}
RUNS = [{"run": "TR-40", "repo": "api", "at": "2026-03-01T10:00:00+00:00", "status": "FAILED", "minutes": 7.2},
        {"run": "TR-41", "repo": "api", "at": "2026-03-02T10:00:00+00:00", "status": "PASSED", "minutes": 11.4},
        {"run": "TR-42", "repo": "api", "at": "2026-03-04T10:00:00+00:00", "status": "PASSED", "minutes": 12.5}]


def datasets(rows=None, status=None, runs=None, caps=None):
    s = dict(STATUS)
    s.update(status or {})
    return {"exec-acceptance.json": {"rows": rows if rows is not None else rows_fixture(),
                                     "meta": [{"label": "Input", "value": "ACCEPTANCE.md + acc.xml"},
                                              {"label": "Suite run", "value": "2026-03-02T09:00:00Z"}]},
            "exec-capabilities.json": {"rows": caps if caps is not None else CAPS, "meta": []},
            "exec-status.json": {"rows": [s], "meta": []},
            "exec-runs.json": {"rows": runs if runs is not None else RUNS, "meta": []}}


def put(data):
    d = tmp()
    for name, body in data.items():
        write(os.path.join(d, name), json.dumps(body, ensure_ascii=False))
    return d


def render(data_dir, out=None, config=None, cwd=None):
    """(the deck text or None, the process). The renderer never opens a browser here."""
    out = out or os.path.join(tmp(), "deck.html")
    argv = [sys.executable, RENDER, "--data", data_dir, "--out", out, "--no-open"]
    if config is not None:
        argv += ["--config", config]
    p = subprocess.run(argv, cwd=cwd or tmp(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                       encoding="utf-8", errors="replace")
    return (read(out) if os.path.isfile(out) else None), p


def deck(data=None, config=None):
    """render the fixture (or `data`) and return the text; raises when the renderer is missing or refuses"""
    d = put(data if data is not None else datasets())
    text, p = render(d, config=config)
    if text is None:
        raise AssertionError("no deck written: exit %r %s" % (p.returncode, (p.stdout + p.stderr)[-300:]))
    return text


def slides(text):
    return [(m.group(1), m.group(2)) for m in re.finditer(r'<section class="slide" data-kind="([a-z]+)"[^>]*>(.*?)</section>', text, re.S)]


def plain(fragment):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)))


def lang_config(tag):
    d = tmp()
    write(os.path.join(d, "uscha.config.json"), json.dumps({"version": "1.0.0", "language": {"artifacts": tag}}) + NL)
    return os.path.join(d, "uscha.config.json")


DRAFT_EN = "Draft: the evidence is not current"
DRAFT_ES = "Borrador: la evidencia no está vigente"


def case01():
    """the same datasets give byte-identical HTML, wherever and whenever it is rendered; the renderer reads no clock"""
    d = put(datasets())
    a, pa = render(d)
    b, pb = render(d, cwd=tmp())
    if a is None or b is None:
        return False, "no deck: %r %r" % ((pa.stdout + pa.stderr)[-160:], (pb.stdout + pb.stderr)[-160:])
    if a.encode("utf-8") != b.encode("utf-8"):
        return False, "two renders of the same datasets differ (%d vs %d chars)" % (len(a), len(b))
    src = read(RENDER)
    clock = re.findall(r"\b(?:datetime|random|uuid)\b|\btime\.(?:time|strftime|ctime|localtime|gmtime)\b|\.(?:now|today|utcnow)\(", src)
    if clock:
        return False, "the renderer reads a clock or a random source: %r" % (clock[:3],)
    return True, "two renders byte-identical; no clock or random source in the renderer"


def case02():
    """zero external resources: no http(s):// anywhere in the deck or the template, no src/href/url()/@import to a remote"""
    text = deck()
    tpl = read(TEMPLATE)
    p = []
    for label, body in (("deck", text), ("template", tpl)):
        if re.search(r"https?://", body, re.I):
            p.append("%s carries an http(s):// URL: %r" % (label, re.findall(r".{20}https?://.{20}", body)[:1]))
        if re.search(r"(?:src|href)\s*=\s*[\"']?\s*(?:https?:)?//", body, re.I):
            p.append("%s has a remote src/href" % label)
        if re.search(r"url\(\s*[\"']?\s*(?:https?:)?//", body, re.I) or re.search(r"@import", body, re.I):
            p.append("%s has a remote url() or @import" % label)
        if re.search(r"<link\b|<iframe\b|<img\b|<script[^>]*\ssrc\s*=", body, re.I):
            p.append("%s loads a file through link/iframe/img/script src" % label)
    return not p, "; ".join(p[:3]) or "no http(s)://, no remote src/href/url()/@import, no link/iframe/img in the deck or the template"


def case03():
    """every number comes from the datasets: a fixture with known values, each asserted on the slide that owns it"""
    text = deck()
    by = {}
    for kind, inner in slides(text):
        by.setdefault(kind, []).append(plain(inner))
    p = []

    def has(kind, *tokens):
        got = " ".join(by.get(kind) or [])
        for t in tokens:
            if re.search(r"(?<![\w.])%s(?![\w.]*\w)" % re.escape(t), got) is None:
                p.append("%s: %r missing" % (kind, t))
    has("cover", "17", "28", "2026-03-02")
    has("glance", "17", "11", "TR-42", "12.5", "2.31.4", "2026-03-04", "2026-02-27")
    has("capabilities", "10/12", "7/15", "Money is right", "Totals add up.", "People are told", "Events send a mail.")
    has("runs", "TR-40", "TR-41", "TR-42", "FAILED", "PASSED", "7.2", "11.4", "12.5")
    has("readiness", "143/212", "63.7", "IN PROGRESS")
    opened = " ".join(by.get("open") or [])
    for cid in ("AC-MR-01", "AC-MR-02", "AC-NR-01", "AC-NU-01", "AC-NU-02", "AC-NN-05", "AC-ZZ-01"):
        if cid not in opened:
            p.append("open: %s missing" % cid)
    for cid in ("AC-MG-01", "AC-NG-07"):
        if cid in opened:
            p.append("open: the green %s is listed as open" % cid)
    # a value that is NOT in the datasets must not appear: change the numbers, the old ones must vanish and the new ones show
    d2 = deck(datasets(status={"score": 41.2, "acceptanceDone": 99, "lastRunId": "TR-77", "lastRelease": "9.9.9"}))
    sl2 = dict((k, plain(i)) for k, i in slides(d2))
    both = sl2.get("glance", "") + " " + sl2.get("readiness", "")
    for gone in ("63.7", "143/212", "2.31.4"):
        if gone in both:
            p.append("%r survived a change of the dataset" % gone)
    for new in ("41.2", "99/212", "TR-77", "9.9.9"):
        if new not in both:
            p.append("%r from the changed dataset is not shown" % new)
    return not p, "; ".join(p[:4]) or "every figure of the fixture is on the slide that owns it and follows the datasets when they change"


def case04():
    """text from a dataset is escaped wherever it lands: criterion, title, promise, run id, reasons, evidence reason, config language"""
    xss = "<script>alert(1)</script>"
    rows = rows_fixture()
    rows[-2]["criterion"] = xss                      # open rows only: a green row is never listed
    rows[-1]["criterion"] = '"><img src=x onerror=alert(2)>'
    caps = json.loads(json.dumps(CAPS))
    caps[0]["title"] = "<b>bold</b>"
    caps[0]["promise"] = "</section><script>alert(3)</script>"
    runs = json.loads(json.dumps(RUNS))
    runs[0]["run"] = "TR-<i>40</i>"
    status = {"readinessReasons": ["reason <u>underlined</u> & more"], "evidenceCurrent": False, "evidenceReason": "why <em>not</em> current",
              "nextText": "<a href=x>next</a>", "lastRelease": "1.0<0>"}
    base = deck(datasets())
    text = deck(datasets(rows=rows, status=status, runs=runs, caps=caps))
    p = []
    for raw in (xss, "<img src=x", "<b>bold</b>", "<i>40</i>", "<u>underlined</u>", "<em>not</em>", "<a href=x>", "alert(3)</script>"):
        if raw in text:
            p.append("raw %r in the deck" % raw)
    for esc in ("&lt;script&gt;alert(1)&lt;/script&gt;", "&lt;b&gt;bold&lt;/b&gt;", "reason &lt;u&gt;underlined&lt;/u&gt; &amp; more",
                "why &lt;em&gt;not&lt;/em&gt; current"):
        if esc not in text:
            p.append("escaped %r missing" % esc)
    # the number of script elements is the template's own: the data adds none
    n_base, n_text = len(re.findall(r"<script\b", base)), len(re.findall(r"<script\b", text))
    if n_base != n_text:
        p.append("script elements %d -> %d: data created markup" % (n_base, n_text))
    if len(slides(text)) < 8:
        p.append("the deck lost slides to the markup: %d" % len(slides(text)))
    # the language tag of the config lands in an attribute and a note: escaped too
    t3 = deck(datasets(), config=lang_config('x"><script>alert(4)</script>'))
    if "alert(4)</script>" in t3 or '"><script>alert(4)' in t3:
        p.append("the language tag was not escaped")
    return not p, "; ".join(p[:3]) or "every dataset string and the language tag come out escaped; no script element is added by data"


def case05():
    """evidenceCurrent false: the draft band with the reason is on EVERY slide; true: no band"""
    band = 'class="draft-band"'
    reason = "the last witnessed test-run TR-42 ran on older code (a.py changed since)"
    text = deck(datasets(status={"evidenceCurrent": False, "evidenceReason": reason}))
    sl = slides(text)
    p = []
    if not sl:
        return False, "no slides"
    if text.count(band) != len(sl):
        p.append("%d bands for %d slides" % (text.count(band), len(sl)))
    for kind, inner in sl:
        if band not in inner or DRAFT_EN not in plain(inner) or reason not in plain(inner):
            p.append("slide %s has no band with the reason" % kind)
            break
    if "cover" not in [k for k, _ in sl] or band not in dict(sl)["cover"]:
        p.append("the cover carries no band")
    ok = deck(datasets(status={"evidenceCurrent": True, "evidenceReason": "current"}))
    if band in ok or DRAFT_EN in ok:
        p.append("a current deck carries the band")
    # evidence that cannot be shown current is a draft too: null and an absent field
    nul = deck(datasets(status={"evidenceCurrent": None, "evidenceReason": "no ledger at x"}))
    if nul.count(band) != len(slides(nul)) or "no ledger at x" not in nul:
        p.append("a null evidenceCurrent is not shown as a draft with its reason")
    gone = datasets()
    del gone["exec-status.json"]["rows"][0]["evidenceCurrent"]
    del gone["exec-status.json"]["rows"][0]["evidenceReason"]
    ab = deck(gone)
    if ab.count(band) != len(slides(ab)):
        p.append("datasets without the evidence fields do not read as a draft")
    return not p, "; ".join(p[:3]) or "the band with the reason is on every slide when the evidence is not current, absent when it is, shown when unknown"


def case06():
    """the readiness slide is always there, with the reasons from readinessReasons"""
    p = []
    for label, status in (("reasons", {}), ("empty", {"readinessReasons": []}), ("null", {"readinessReasons": None})):
        sl = slides(deck(datasets(status=status)))
        ready = [i for k, i in sl if k == "readiness"]
        if len(ready) != 1:
            p.append("%s: %d readiness slides" % (label, len(ready)))
            continue
        t = plain(ready[0])
        if label == "reasons":
            for r in REASONS:
                if r not in t:
                    p.append("reason missing: %r" % r[:40])
            if ready[0].count("<li") < len(REASONS):
                p.append("reasons are not a list")
        if label == "empty" and "63.7" not in t:
            p.append("an empty list hides the numbers")
        if label == "null" and "not measured" not in t:
            p.append("null reasons are not 'not measured'")
    # even with no open criteria, no capabilities and no runs the slide exists
    sl = slides(deck(datasets(rows=rows_fixture(no_open=True), runs=[], caps=[])))
    if "readiness" not in [k for k, _ in sl]:
        p.append("no readiness slide on a thin dataset")
    kinds = [k for k, _ in slides(deck())]
    if kinds != ["cover", "glance", "capabilities", "rule", "open", "runs", "readiness", "reading"]:
        p.append("slide order %r" % (kinds,))
    return not p, "; ".join(p[:3]) or "readiness is always the seventh of the eight slides, with its reasons, an empty list or 'not measured'"


def case07():
    """the open criteria are paginated 12 per slide; none open gives the message"""
    p = []
    for extra, want in ((0, 1), (1, 1), (2, 2), (13, 2), (14, 3)):
        # 11 open without extras: 11 -> 1 page, 12 -> 1, 13 -> 2, 24 -> 2, 25 -> 3
        text = deck(datasets(rows=rows_fixture(extra_open=extra)))
        pages = [i for k, i in slides(text) if k == "open"]
        n_open = 11 + extra
        rows = sum(i.count('class="crit"') for i in pages)
        if len(pages) != -(-n_open // 12) or rows != n_open or any(i.count('class="crit"') > 12 for i in pages):
            p.append("%d open -> %d pages, %d rows" % (n_open, len(pages), rows))
    text = deck(datasets(rows=rows_fixture(no_open=True)))
    pages = [i for k, i in slides(text) if k == "open"]
    if len(pages) != 1 or "No criteria are open." not in plain(pages[0]) or 'class="crit"' in pages[0]:
        p.append("zero open: %d pages, message %r" % (len(pages), plain(pages[0])[:80] if pages else None))
    # the order of the dataset is kept across pages
    text = deck(datasets(rows=rows_fixture(extra_open=20)))
    ids = re.findall(r'class="crit"[^>]*data-ac="([^"]+)"', text)
    want = [r["ac"] for r in rows_fixture(extra_open=20) if r["status"] != "green"]
    if ids != want:
        p.append("order or content of the open list differs: %d vs %d ids" % (len(ids), len(want)))
    return not p, "; ".join(p[:3]) or "12 per slide (11, 12, 13, 24, 25 open), dataset order kept, a message for none"


def case08():
    """language.artifacts picks the copy table: en by default, es, a regional es, an unknown tag falls back to English with a note"""
    p = []
    en = deck()
    if '<html lang="en">' not in en or DRAFT_ES in en:
        p.append("default is not English")
    es = deck(datasets(status={"evidenceCurrent": False, "evidenceReason": "r"}), config=lang_config("es"))
    if '<html lang="es">' not in es or DRAFT_ES not in es or DRAFT_EN in es:
        p.append("es: lang attribute or copy not Spanish")
    es_rows = deck(datasets(rows=rows_fixture(no_open=True)), config=lang_config("es"))
    if "No hay criterios abiertos." not in es_rows:
        p.append("es: the none-open message is not Spanish")
    ar = deck(datasets(), config=lang_config("es-AR"))
    if '<html lang="es">' not in ar:
        p.append("es-AR does not pick Spanish")
    d = put(datasets(status={"evidenceCurrent": False, "evidenceReason": "r"}))
    text, proc = render(d, config=lang_config("fr"))
    if text is None or '<html lang="en">' not in text or DRAFT_EN not in text:
        p.append("fr: not English")
    elif not re.search(r'class="lang-note"[^>]*>[^<]*\bfr\b', text):
        p.append("fr: no note names the unknown language")
    if "fr" not in (proc.stderr or ""):
        p.append("fr: the renderer says nothing on stderr")
    # the two copy tables carry the same keys, so a third language is one more table
    tpl = read(TEMPLATE)
    m = re.search(r"<!--COPY_START(.*?)COPY_END-->", tpl, re.S)
    try:
        tables = json.loads(m.group(1)) if m else None
    except ValueError:
        tables = None
    if not isinstance(tables, dict) or set(tables) != {"en", "es"}:
        p.append("the template has no en/es copy tables between COPY_START and COPY_END")
    elif set(tables["en"]) != set(tables["es"]):
        p.append("the tables differ in keys: %r" % sorted(set(tables["en"]) ^ set(tables["es"]))[:4])
    elif any(not isinstance(v, str) or not v for t in tables.values() for v in t.values()):
        p.append("a copy value is empty or not text")
    return not p, "; ".join(p[:3]) or "en by default, es and es-AR Spanish, fr falls back with a note and a stderr line; the tables share their keys"


def fixture_repo(ledger=True, acceptance=True):
    d = tmp()
    if acceptance:
        write(os.path.join(d, "ACCEPTANCE.md"), "# A" + NL + "## Billing" + NL + "- [ ] AC-BL-01 - an invoice is totalled once." + NL
              + "- [ ] AC-BL-02 - a refund reverses it." + NL)
    write(os.path.join(d, "reports", "junit", "acc.xml"),
          '<testsuite timestamp="2026-01-02T03:04:05Z"><testcase name="AC-BL-01_t"/></testsuite>')
    write(os.path.join(d, "uscha.config.json"), json.dumps({"version": "1.0.0", "project": "backend-api", "defaults": {"acceptance_file": "ACCEPTANCE.md"},
                                                            "repos": [{"name": "backend-api", "path": ".", "type": "python"}]}) + NL)
    if ledger:
        r = run_engine(ENG, d, "init", "--config", "uscha.config.json", "--out", "QA-LEDGER.json")
        assert r.returncode == 0, r.stdout + r.stderr
    return d


def case09():
    """no ACCEPTANCE.md: exit 2 and nothing written; no ledger: 'not measured', never an invented number"""
    p = []
    d = fixture_repo(acceptance=False)
    out = os.path.join(tmp(), "exec")
    r = run_engine(ENG, d, "exec-view", "--ledger", "QA-LEDGER.json", "--out", out)
    if r.returncode != 2 or os.path.exists(out):
        p.append("exec-view without an acceptance file: exit %r, out exists %r" % (r.returncode, os.path.exists(out)))
    # the renderer over a directory with no acceptance dataset: exit 2, no deck, no directory made
    empty = tmp()
    target = os.path.join(tmp(), "reports", "exec", "exec-deck.html")
    text, proc = render(empty, out=target)
    if proc.returncode != 2 or text is not None or os.path.exists(os.path.dirname(target)):
        p.append("renderer over no datasets: exit %r, wrote %r" % (proc.returncode, os.path.exists(target)))
    broken = put(datasets())
    write(os.path.join(broken, "exec-status.json"), "{not json")
    t2, p2 = render(broken, out=os.path.join(tmp(), "d.html"))
    if p2.returncode != 2 or t2 is not None or "exec-status.json" not in p2.stderr:
        p.append("a malformed dataset: exit %r, stderr %r" % (p2.returncode, p2.stderr[-100:]))
    # no ledger: the real exec-view, then the real renderer
    d2 = fixture_repo(ledger=False)
    out2 = os.path.join(tmp(), "exec")
    r2 = run_engine(ENG, d2, "exec-view", "--ledger", "QA-LEDGER.json", "--out", out2)
    if r2.returncode != 0:
        return False, "exec-view with no ledger: exit %r %s" % (r2.returncode, (r2.stdout + r2.stderr)[-160:])
    text, proc = render(out2)
    if text is None:
        return False, "no deck from a ledger-less dataset: %r" % ((proc.stdout + proc.stderr)[-200:],)
    by = dict((k, plain(i)) for k, i in slides(text))
    for kind in ("glance", "runs", "readiness"):
        if "not measured" not in by.get(kind, ""):
            p.append("%s does not say 'not measured'" % kind)
    if re.search(r"\bTR-\d|\b\d+\.\d+\.\d+\b|\bIN PROGRESS\b|\bREADY\b|\d+(?:\.\d+)?/100", by.get("glance", "") + by.get("readiness", "") + by.get("runs", "")):
        p.append("a ledger-derived figure was invented: %r" % re.findall(r"TR-\d|\d+\.\d+\.\d+|IN PROGRESS|READY", by.get("glance", "") + by.get("readiness", ""))[:3])
    if 'class="draft-band"' not in text:
        p.append("a deck with no ledger is not marked as a draft")
    if not any(k == "readiness" for k, _ in slides(text)):
        p.append("no readiness slide with no ledger")
    return not p, "; ".join(p[:3]) or "no acceptance file exits 2 and writes nothing; no ledger reads 'not measured' on slides 2, 6 and 7 and the deck is a draft"


def case10():
    """the renderer imports only the standard library (and nothing newer than Python 3.8 needs)"""
    tree = ast.parse(read(RENDER))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                return False, "a relative import in the renderer"
            names.add((node.module or "").split(".")[0])
    stdlib = sysconfig.get_paths()["stdlib"]
    p = []
    for n in sorted(names):
        if n == "__future__" or n in sys.builtin_module_names:
            continue
        spec = importlib.util.find_spec(n)
        origin = getattr(spec, "origin", None)
        if spec is None:
            p.append("%s: not importable" % n)
        elif origin not in ("built-in", "frozen") and not os.path.realpath(origin).startswith(os.path.realpath(stdlib)):
            p.append("%s: not in the standard library (%s)" % (n, origin))
        elif origin and "site-packages" in origin:
            p.append("%s: in site-packages" % n)
    for node in ast.walk(tree):                              # syntax newer than 3.8 is also caught by running this block on 3.8
        if node.__class__.__name__ in ("Match", "TryStar"):
            p.append("syntax newer than 3.8: %s" % node.__class__.__name__)
    return not p and bool(names), "; ".join(p[:3]) or "imports %s: all standard library" % ", ".join(sorted(names))


def case11():
    """the skill is registered: skills.json, the generated block and its dated marker, the installer, and every published count says ten"""
    tools = os.path.join(root, "tools")
    if not os.path.isdir(tools) or not os.path.isfile(os.path.join(root, "SYSTEM-FACTS.json")):
        return None, "tools/ or SYSTEM-FACTS.json is not in this tree (an extracted kit): UNMEASURED"
    p = []
    table = jload(os.path.join(tools, "skill-blocks", "skills.json"))
    ent = table.get("uscha-exec-deck") or {}
    if ent.get("variant") != "short" or ent.get("name") != "exec-deck":
        p.append("skills.json entry: %r" % (ent,))
    for f in ("SKILL.md", "exec-deck.template.html", "exec-deck-render.py"):
        if not os.path.isfile(os.path.join(SKILL, f)):
            p.append("%s is missing from the skill" % f)
    if p:
        return False, "; ".join(p[:3])
    sk = read(os.path.join(SKILL, "SKILL.md"))
    ver = read(os.path.join(kit, "VERSION")).strip().split()[-1]
    if not re.match(r"---\nname: uscha-exec-deck\n", sk.replace("\r\n", "\n")):
        p.append("SKILL.md frontmatter does not name uscha-exec-deck")
    if "<!-- uscha kit: %s " % ver not in sk or "[uscha · exec-deck · step" not in sk:
        p.append("the generated block is missing, undated or names another skill")
    for needle in ("exec-view", "exec-deck-render.py", "uscha-devloop/qa_ledger.py"):
        if needle not in sk:
            p.append("SKILL.md does not mention %s" % needle)
    g = subprocess.run([sys.executable, os.path.join(tools, "gen-skill-blocks.py"), "--check"], cwd=root, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, universal_newlines=True)
    if g.returncode != 0:
        p.append("gen-skill-blocks --check exit %r: %s" % (g.returncode, g.stderr[-120:]))
    inst = read(os.path.join(kit, "install-uscha.py"))
    m = re.search(r"^SKILLS = \[(.*?)\]", inst, re.S | re.M)
    listed = re.findall(r'"(uscha-[a-z-]+)"', m.group(1)) if m else []
    if "uscha-exec-deck" not in listed or len(listed) != 10:
        p.append("install-uscha.py SKILLS has %d entries, exec-deck listed: %r" % (len(listed), "uscha-exec-deck" in listed))
    facts = jload(os.path.join(root, "SYSTEM-FACTS.json"))
    if (facts.get("skills") or {}).get("count") != 10 or "uscha-exec-deck" not in (facts.get("skills") or {}).get("list", []):
        p.append("SYSTEM-FACTS.json says %r skills" % ((facts.get("skills") or {}).get("count"),))
    gated = [l.strip() for l in read(os.path.join(tools, "facts-gated-files.txt")).splitlines() if l.strip() and not l.lstrip().startswith("#")]
    c = run_engine(ENG, root, "facts", "--check", *gated)
    if c.returncode != 0:
        p.append("facts --check over the gated files exit %r: %s" % (c.returncode, (c.stdout + c.stderr)[-160:]))
    stale = []
    for rel in gated:
        body = read(os.path.join(root, rel))
        for m2 in re.finditer(r"\b(?:nine|nueve|9)\s+(?:agent\s+)?skills\b|\b9 skills\b", body, re.I):
            stale.append("%s: %r" % (rel, m2.group(0)))
    if stale:
        p.append("a published nine-skills claim is left: %r" % (stale[:2],))
    return not p, "; ".join(p[:3]) or "skills.json, the dated block, the installer, SYSTEM-FACTS and every gated claim agree on ten skills"


for ac, fn in (("AC-ED-01", case01), ("AC-ED-02", case02), ("AC-ED-03", case03), ("AC-ED-04", case04), ("AC-ED-05", case05),
               ("AC-ED-06", case06), ("AC-ED-07", case07), ("AC-ED-08", case08), ("AC-ED-09", case09), ("AC-ED-10", case10),
               ("AC-ED-11", case11)):
    try:
        v, w = fn()
    except Exception as exc:                     # a broken case is RED, never a silent pass
        v, w = False, "case raised %s: %s" % (type(exc).__name__, exc)
    res[ac], why[ac] = v, w
for _t in TMPS:
    st.rmtree_robust(_t)
sidecar(kit, ".exec-deck-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
if os.environ.get("T230_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
