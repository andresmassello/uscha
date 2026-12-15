import io, json, os, re, shutil, subprocess, sys, tempfile
kit = os.path.abspath(sys.argv[1])
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, read_ledger, run_q
import _suite_tmp as st
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
INSTALLER = os.path.join(kit, "install-uscha.py")
NL = chr(10)
res, why = {}, {}
# ADR-086 (AC-UT-01..10): `readiness` lists the rules of CONSTITUTION.md that no measured criterion covers. A criterion is measured here with
# smoke-ingest (a green report on one repo closes the criteria it names, a red report on the other vetoes them): it is the shortest honest evidence.
OWN = tempfile.mkdtemp(prefix="uscha-ut-")          # every temp dir of this block lives under it
HOME_ISO = os.path.join(OWN, "home")
os.makedirs(HOME_ISO)
ENV = dict((k, v) for k, v in os.environ.items() if not k.startswith("GIT_"))
ENV.update(HOME=HOME_ISO, USERPROFILE=HOME_ISO, PYTHONIOENCODING="utf-8")
for _k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "USCHA_JOBS", "USCHA_LEDGER", "USCHA_QA_LEDGER"):
    ENV.pop(_k, None)
AGENT = dict(ENV, CLAUDECODE="1")
XPY = sys.executable.replace(chr(92), "/")
LEDGER = "QA-LEDGER.json"
N = [0]


def write(path, body, binary=False):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if binary:
        with open(path, "wb") as fh:
            fh.write(body)
    else:
        with io.open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(body)


def tmp(tag):
    N[0] += 1
    return tempfile.mkdtemp(prefix="%s%d-" % (tag, N[0]), dir=OWN)


def git(d, *a):
    p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"] + list(a),
                       cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV)
    if p.returncode != 0:
        raise RuntimeError("git %s rc=%s %s" % (" ".join(a[:3]), p.returncode, p.stdout.decode("utf-8", "replace")[-160:]))


def q(d, *argv):
    return run_q(d, *argv, eng=ENG, env=AGENT, merge=False)


def text(r):
    return (r.stdout or "") + (r.stderr or "")


BASE = tmp("base")
write(os.path.join(BASE, "a.py"), "v = 0" + NL)
write(os.path.join(BASE, "ACCEPTANCE.md"), "# Acceptance" + NL + "- [ ] AC-01 - it works" + NL)
write(os.path.join(BASE, ".gitignore"), "__pycache__/" + NL + ".uscha/" + NL)
write(os.path.join(BASE, "uscha.config.json"), json.dumps({
    "version": "1.0.0", "integration": {"enabled": False},
    "defaults": {"acceptance_file": "ACCEPTANCE.md", "test_command_python": [XPY, "-c", "pass"],
                 "readiness_weights": {"acceptance": 1, "adr": 0, "coverage": 1, "static_gate": 1, "convergence": 1, "integration": 0}},
    "repos": [{"name": "api", "path": ".", "type": "python"}, {"name": "web", "path": ".", "type": "python"}]}, indent=2) + NL)
git(BASE, "init", "-q")
git(BASE, "add", "-A", "-f", ".")
git(BASE, "commit", "-qm", "base")
git(BASE, "branch", "-M", "main")
_r = q(BASE, "init", "--config", "uscha.config.json")
if _r.returncode != 0:
    raise RuntimeError("init rc=%s %s" % (_r.returncode, text(_r)[-300:]))


def proj(tag, constitution=None, acceptance=None, green=(), red=(), binary=False):
    """a copy of the base project holding the given documents; `green` / `red` are criterion ids a smoke report measures"""
    d = os.path.join(tmp(tag), "p")
    shutil.copytree(BASE, d)
    if acceptance is not None:
        write(os.path.join(d, "ACCEPTANCE.md"), acceptance)
    if constitution is not None:
        write(os.path.join(d, "CONSTITUTION.md"), constitution, binary=binary)
    for repo, ids, ok in (("api", green, True), ("web", red, False)):
        if ids:
            rep = {"checks": [{"name": "%s measured" % i, "ok": ok} for i in ids]}
            write(os.path.join(d, "smoke-%s.json" % repo), json.dumps(rep))
            r = q(d, "smoke-ingest", "--repo", repo, "--report", "smoke-%s.json" % repo)
            if r.returncode not in (0, 1):
                raise RuntimeError("smoke-ingest rc=%s %s" % (r.returncode, text(r)[-200:]))
    return d


def rj(d):
    """the object `readiness --json` carries for the rules, or None"""
    r = q(d, "readiness", "--json")
    try:
        return json.loads(r.stdout).get("constitution_rules")
    except ValueError:
        raise RuntimeError("no JSON from readiness: %s" % text(r)[-300:])


CLASSES = ("tested", "failing", "unmeasured", "no_test", "not_testable")


def classes(o):
    return dict((k, list(o.get(k) or [])) for k in CLASSES) if o else None


def expect(o, want, label, bad):
    """`want` maps a class to its ids (a class not named must be empty)"""
    got = classes(o)
    if got is None:
        bad.append("%s: readiness --json carries no constitution_rules" % label)
        return
    for k in CLASSES:
        if sorted(got[k]) != sorted(want.get(k, [])):
            bad.append("%s: %s is %s, wanted %s" % (label, k, got[k], want.get(k, [])))


def rule(i, body=""):
    return "- **INV-%s — a rule.** %s%s" % (i, body, NL)


def acc(*lines):
    return "# Acceptance" + NL + NL.join(lines) + NL


# ---- AC-UT-01 --------------------------------------------------------------------------------------------------------------------------------
def case01():
    bad = []
    con = "# Constitution" + NL + rule("GRN-01") + rule("RED-01") + rule("NEV-01") + rule("TKD-01") + rule("WRP-01") + rule("NAM-01")
    ac = acc("- [ ] AC-01 - a green thing (INV-GRN-01)",
             "- [ ] AC-02 - a red thing (INV-RED-01)",
             "- [x] AC-03 - ticked, never measured (INV-NEV-01)",
             "- [ ] AC-04 - a criterion that wraps over",
             "  two lines and names INV-WRP-01 on the second",
             "- [x] AC-05 - ticked, never measured (INV-TKD-01)",
             "- [ ] AC-06 - no rule here")
    d = proj("c01", con, ac, green=["AC-01", "AC-04"], red=["AC-02"])
    expect(rj(d), {"tested": ["INV-GRN-01", "INV-WRP-01"], "failing": ["INV-RED-01"], "unmeasured": ["INV-NEV-01", "INV-TKD-01"],
                   "no_test": ["INV-NAM-01"]}, "measured", bad)
    # the same documents with no measurement at all: the criteria are named and never measured, nothing is tested
    d2 = proj("c01b", con, ac)
    expect(rj(d2), {"unmeasured": ["INV-GRN-01", "INV-RED-01", "INV-NEV-01", "INV-TKD-01", "INV-WRP-01"], "no_test": ["INV-NAM-01"]}, "unmeasured", bad)
    # a ticked box is a narration: ticking the green one changes nothing, unticking nothing either
    d3 = proj("c01c", con, ac.replace("- [ ] AC-01", "- [x] AC-01").replace("- [x] AC-03", "- [ ] AC-03"), green=["AC-01", "AC-04"], red=["AC-02"])
    if classes(rj(d3)) != classes(rj(d)):
        bad.append("the boxes moved a class")
    return (not bad), "; ".join(bad[:5]) or "named + green = tested, named + red = failing, named + never measured = unmeasured, the id on a continuation line counts, the box changes nothing"


# ---- AC-UT-02 --------------------------------------------------------------------------------------------------------------------------------
def case02():
    bad = []
    con = "# Constitution" + NL + "".join(rule(i) for i in ("GRRD-01", "RDGR-01", "GRUN-01", "UNGR-01", "RDUN-01", "GRGR-01"))
    ac = acc("- [ ] AC-01 - green one (INV-GRRD-01) (INV-GRUN-01) (INV-GRGR-01) (INV-UNGR-01)",
             "- [ ] AC-02 - red one (INV-RDGR-01) (INV-RDUN-01)",
             "- [ ] AC-03 - never measured (INV-RDUN-01) (INV-UNGR-01)",
             "- [ ] AC-04 - green two (INV-GRGR-01)",
             "- [ ] AC-05 - red two (INV-GRRD-01)",
             "- [ ] AC-06 - green three (INV-RDGR-01)",
             "- [ ] AC-07 - never measured two (INV-GRUN-01)")
    d = proj("c02", con, ac, green=["AC-01", "AC-04", "AC-06"], red=["AC-02", "AC-05"])
    expect(rj(d), {"failing": ["INV-GRRD-01", "INV-RDGR-01", "INV-RDUN-01"], "unmeasured": ["INV-GRUN-01", "INV-UNGR-01"],
                   "tested": ["INV-GRGR-01"]}, "worst wins", bad)
    return (not bad), "; ".join(bad[:5]) or "red beats green and unmeasured, unmeasured beats green, whatever the order of the criteria"


# ---- AC-UT-03 --------------------------------------------------------------------------------------------------------------------------------
def case03():
    bad = []
    ids = ("TST-01", "PRO-01", "FNC-01", "CMT-01", "NOA-01", "HEA-01", "OTH-01", "CON-01")
    con = "# Constitution" + NL + "".join(rule(i) for i in ids)
    ac = acc("- [ ] AC-01 - names a rule on its own line (INV-CON-01)",
             "",
             "A paragraph that says INV-PRO-01 is covered. It is prose, not a criterion.",
             "",
             "### INV-HEA-01 in a heading",
             "",
             "```",
             "- [ ] AC-09 - a criterion inside a code block (INV-FNC-01)",
             "```",
             "- [ ] AC-02 - the comment hides it <!-- INV-CMT-01 -->",
             "- [ ] no id here, so no criterion: INV-NOA-01",
             "- a plain bullet INV-OTH-01")
    d = proj("c03", con, ac, green=["AC-01", "AC-02", "AC-09"])
    write(os.path.join(d, "tests", "test_rules.py"), "# INV-TST-01" + NL + "def test_x():" + NL + "    assert 'INV-TST-01'" + NL)
    expect(rj(d), {"tested": ["INV-CON-01"], "no_test": ["INV-TST-01", "INV-PRO-01", "INV-FNC-01", "INV-CMT-01", "INV-NOA-01", "INV-HEA-01", "INV-OTH-01"]},
           "no test", bad)
    return (not bad), "; ".join(bad[:5]) or "a mention in a test file, in prose, in a heading, in a code block, in a comment, on a plain bullet or on a checkbox with no AC id is no test"


# ---- AC-UT-04 --------------------------------------------------------------------------------------------------------------------------------
def case04():
    bad = []
    con = ("# Constitution" + NL
           + "- **INV-OK-01 — one.** a sentence" + NL + "  (not testable: a person applies it)" + NL
           + rule("EMP-01", "(not testable:)") + rule("BLK-01", "(not testable:    )") + rule("NOC-01", "(not testable) it has no colon")
           + rule("AGT-01", "(not testable: reason) (origin: agent)")
           + rule("AGC-01", "(not testable: reason) (origin: agent, confirmed: 2026-12-13)")
           + rule("AGB-01", "(not testable: reason) (origin: agent, confirmed: soon)")
           + "- **INV-FNC-01 — in a fence.** x" + NL + "  ```" + NL + "  (not testable: the fence hides it)" + NL + "  ```" + NL
           + rule("CMT-01", "<!-- (not testable: the comment hides it) -->")
           + rule("NXT-01")
           + rule("NAM-01", "(not testable: but a criterion names it)"))
    ac = acc("- [ ] AC-01 - names a marked rule (INV-NAM-01)")
    d = proj("c04", con, ac, green=["AC-01"])
    expect(rj(d), {"not_testable": ["INV-OK-01", "INV-AGC-01"], "tested": ["INV-NAM-01"],
                   "no_test": ["INV-EMP-01", "INV-BLK-01", "INV-NOC-01", "INV-AGT-01", "INV-AGB-01", "INV-FNC-01", "INV-CMT-01", "INV-NXT-01"]},
           "marks", bad)
    return (not bad), "; ".join(bad[:5]) or "a mark with a reason (and, from an agent, a valid confirmed date) is its own class, on the line or a continuation line; no reason, no colon, an unconfirmed or malformed agent mark, a fence or a comment do not count; the mark does not hide a rule a criterion names"


# ---- AC-UT-05 --------------------------------------------------------------------------------------------------------------------------------
def case05():
    bad = []
    con = ("# Constitution" + NL + "## Security" + NL
           + "- [ ] **INV-A-01 — with an id.** x" + NL
           + "- [x] **INV-B-01 — ticked.** x" + NL
           + "- [ ] Secrets never in logs          <!-- CWE-532 -->" + NL
           + "- [ ] Another one without an id" + NL
           + "  - [ ] a nested one without an id" + NL + "- [ ]" + NL        # an empty box is no item without an id
           + "- **INV-C-01 — a plain bold bullet.**" + NL
           + "- A plain bullet with no id" + NL
           + "A paragraph that says INV-D-01 is a rule." + NL + NL
           + "```" + NL + "- [ ] a checkbox in a code block" + NL + "- [ ] **INV-F-01 — in a code block**" + NL + "```" + NL
           + "<!-- - [ ] a commented checkbox -->" + NL + "<!--" + NL + "- [ ] a checkbox in a multi-line comment" + NL + "-->" + NL
           + "- [ ] **INV-A-01 — a second rule with the same id.**" + NL
           + "- **INV-W-01 — a title that wraps" + NL + "  over two lines.** body" + NL
           + "- [ ] **INV-X-01 — a checkbox title that wraps" + NL + "  over two lines.** body" + NL)
    d = proj("c05", con, acc("- [ ] AC-01 - nothing"))
    o = rj(d)
    expect(o, {"no_test": ["INV-A-01", "INV-B-01", "INV-C-01", "INV-W-01", "INV-X-01"]}, "ids", bad)
    if o and o.get("without_id") != 3:
        bad.append("without_id is %r, wanted 3" % o.get("without_id"))
    if o and o.get("duplicate_ids") != ["INV-A-01"]:
        bad.append("duplicate_ids is %r, wanted ['INV-A-01']" % o.get("duplicate_ids"))
    if o and o.get("total") != 5:
        bad.append("total is %r, wanted 5 (a duplicated id is one rule)" % o.get("total"))
    d2 = proj("c05b", con.replace(NL, chr(13) + NL), acc("- [ ] AC-01 - nothing"))
    if classes(rj(d2)) != classes(o) or (rj(d2) or {}).get("without_id") != 3:
        bad.append("a CRLF file reads differently")
    # the id is read whole whatever follows it: a colon, the closing bold, more text; in a plain bullet too (JA2-03). A plain bullet with no BOLD id is prose.
    con3 = ("# Constitution" + NL + "- [ ] **INV-SEC-01: a colon.** x" + NL + "- [ ] **INV-SEC-02: another.** x" + NL + "- [ ] **INV-SEC-03** closed first" + NL
            + "- [ ] INV-SEC-04: no bold" + NL + "- **INV-SEC-05: a plain bullet with a colon.**" + NL + "- **INV-SEC-06**: a plain bullet closed first" + NL
            + "- **INV-SEC-07 - a hyphen.** x" + NL + "- **INV-SEC-08--no space.** x" + NL)
    o3 = rj(proj("c05d", con3, acc("- [ ] AC-01 - (INV-SEC-01)")))
    expect(o3, {"unmeasured": ["INV-SEC-01"], "no_test": ["INV-SEC-02", "INV-SEC-03", "INV-SEC-04", "INV-SEC-05", "INV-SEC-06", "INV-SEC-07", "INV-SEC-08"]}, "what follows the id", bad)
    if o3 and (o3.get("without_id") != 0 or o3.get("duplicate_ids")):
        bad.append("what follows the id: without_id %r, duplicates %r" % (o3.get("without_id"), o3.get("duplicate_ids")))
    with io.open(os.path.join(kit, "REFERENCE.md"), encoding="utf-8") as fh:
        ref = " ".join(fh.read().split())
    if "a plain bullet is seen only when its id is in bold" not in ref:
        bad.append("REFERENCE.md does not say which forms are seen")
    return (not bad), "; ".join(bad[:8]) or "checkbox items with no INV id are counted (nested too); a plain bullet, a paragraph, a code block and a comment are not; a title that wraps over lines still has its id; a duplicated id is one rule and is named"


# ---- AC-UT-06 --------------------------------------------------------------------------------------------------------------------------------
HEAD = re.compile(r"^  ([!·]) rules without a test \(CONSTITUTION\.md, ADR-086\): (\d+) with an id -- (\d+) tested, (\d+) failing, (\d+) unmeasured, (\d+) no test, (\d+) not testable; (\d+) without an id$")


def block_lines(out):
    return [ln for ln in out.splitlines() if "rules without a test" in ln or re.match(r"^    (failing|unmeasured|no test|declared twice|not readable): ", ln)]


def all_classes_project(tag):
    con = ("# Constitution" + NL + rule("TST-01") + rule("RED-01") + rule("NEV-01") + rule("NON-01") + rule("NOT-01", "(not testable: a person applies it)")
           + "- [ ] a rule with no id" + NL + rule("NON-01"))
    ac = acc("- [ ] AC-01 - (INV-TST-01)", "- [ ] AC-02 - (INV-RED-01)", "- [ ] AC-03 - (INV-NEV-01)")
    return proj(tag, con, ac, green=["AC-01"], red=["AC-02"])


def case06():
    bad = []
    d = all_classes_project("c06")
    out = text(q(d, "readiness"))
    lines = block_lines(out)
    m = HEAD.match(lines[0]) if lines else None
    if not m:
        bad.append("no header line: %r" % lines[:2])
    else:
        got = tuple(m.group(i) for i in range(2, 9))
        if got != ("5", "1", "1", "1", "1", "1", "1"):
            bad.append("the counts read %s, wanted 5 with an id, 1 tested, 1 failing, 1 unmeasured, 1 no test, 1 not testable, 1 without an id" % (got,))
        if m.group(1) != "!":
            bad.append("a project with something to do is marked %r" % m.group(1))
    for want in ("    failing: INV-RED-01", "    unmeasured: INV-NEV-01", "    no test: INV-NON-01", "    declared twice: INV-NON-01"):
        if want not in lines:
            bad.append("missing line %r in %s" % (want, lines))
    if any(ln.startswith("    tested") or ln.startswith("    not testable") for ln in lines):
        bad.append("a class that needs no action is listed by id")
    j = json.loads(q(d, "readiness", "--json").stdout)
    o = j.get("constitution_rules") or {}
    for k in ("file", "advisory", "total", "without_id", "duplicate_ids") + CLASSES:
        if k not in o:
            bad.append("--json lacks %s" % k)
    # nothing to do: a calm header, no lists
    con = "# Constitution" + NL + rule("TST-01")
    dc = proj("c06c", con, acc("- [ ] AC-01 - (INV-TST-01)"), green=["AC-01"])
    lc = block_lines(text(q(dc, "readiness")))
    mc = HEAD.match(lc[0]) if lc else None
    if len(lc) != 1 or not mc or mc.group(1) != "·":
        bad.append("a fully tested project prints %r" % lc)
    # no CONSTITUTION.md: nothing is printed and the text is the one from before (the same project's text minus the block)
    dn = proj("c06n", None, acc("- [ ] AC-01 - (INV-TST-01)"), green=["AC-01"])
    tn = text(q(dn, "readiness"))
    if block_lines(tn) or "constitution_rules" in json.loads(q(dn, "readiness", "--json").stdout):
        bad.append("a project with no CONSTITUTION.md prints or carries the block")
    write(os.path.join(dn, "CONSTITUTION.md"), con)
    tw = text(q(dn, "readiness"))
    kept = [ln for ln in tw.splitlines() if ln not in block_lines(tw)]
    if kept != tn.splitlines():
        bad.append("with a file the text differs from the one without it beyond the block")
    # an unreadable file and a badly encoded one do not break the command
    rc0 = q(dn, "readiness").returncode
    for label, setup in (("a directory", lambda p: os.makedirs(p)),
                         ("bytes that are not UTF-8", lambda p: write(p, b"\xff\xfe- **INV-X-01 \x80 broken**" + NL.encode() + b"\x81" + NL.encode(), binary=True))):
        dd = proj("c06u", None, acc("- [ ] AC-01 - (INV-TST-01)"), green=["AC-01"])
        setup(os.path.join(dd, "CONSTITUTION.md"))
        r = q(dd, "readiness")
        rj_ = q(dd, "readiness", "--json")
        if "Traceback" in text(r) or "Traceback" in text(rj_) or r.returncode != rc0 or rj_.returncode != rc0:
            bad.append("%s: rc=%s/%s (plain %s) %s" % (label, r.returncode, rj_.returncode, rc0, text(r)[-120:]))
        else:
            json.loads(rj_.stdout)
    return (not bad), "; ".join(bad[:5]) or "one header with the counts and one line each for failing, unmeasured, no test and declared twice; the same in --json; calm when there is nothing to do; nothing without a file; an unreadable or badly encoded file breaks nothing"


# ---- AC-UT-07 --------------------------------------------------------------------------------------------------------------------------------
def norm(out, *dirs):
    for d in dirs:
        for base in (d, os.path.realpath(d)):
            for form in (base.replace(chr(92), chr(92) * 2), base, base.replace(chr(92), "/")):
                out = out.replace(form, "<D>")
    return out


def case07():
    bad = []
    prose = "# Constitution" + NL + "Nothing here is a rule with an id." + NL
    rules = ("# Constitution" + NL + rule("TST-01") + rule("RED-01") + rule("NEV-01") + rule("NON-01") + "- [ ] no id" + NL)
    ac = acc("- [ ] AC-01 - (INV-TST-01)", "- [ ] AC-02 - (INV-RED-01)", "- [ ] AC-03 - (INV-NEV-01)")
    a = proj("c07a", prose, ac, green=["AC-01"], red=["AC-02"])
    b = proj("c07b", rules, ac, green=["AC-01"], red=["AC-02"])
    verbs = (("readiness", ["readiness"]), ("readiness-json", ["readiness", "--json"]), ("pr-gate", ["pr-gate", "--cwd", None]),
             ("converged", ["converged", "--repo", "api", "--json"]), ("phase", ["phase", "--repo", "api"]),
             ("phase-pr-ready", ["phase", "--repo", "api", "--require", "pr-ready"]), ("check-terminado", ["check-terminado", "--json"]))
    for name, argv in verbs:
        outs = []
        for d in (a, b):
            r = q(d, *[d if x is None else x for x in argv])
            o = norm(text(r), a, b)
            if name == "readiness":
                o = NL.join(ln for ln in o.splitlines() if ln not in block_lines(o))
            if name == "readiness-json":
                o = json.dumps(dict((k, v) for k, v in json.loads(r.stdout).items() if k != "constitution_rules"), sort_keys=True)
            outs.append((r.returncode, o))
        if outs[0] != outs[1]:
            bad.append("%s differs: rc %s/%s%s" % (name, outs[0][0], outs[1][0], "" if outs[0][0] != outs[1][0] else " (same exit code, other text)"))
    ja = json.loads(q(a, "readiness", "--json").stdout)
    jb = json.loads(q(b, "readiness", "--json").stdout)
    # the comparison is only worth something if the second project really has rules without a test
    if (jb.get("constitution_rules") or {}).get("failing") != ["INV-RED-01"] or (jb.get("constitution_rules") or {}).get("no_test") != ["INV-NON-01"]:
        bad.append("the project with rules does not list them, so the comparison measures nothing")
    if (ja.get("score"), ja.get("caps"), ja.get("status")) != (jb.get("score"), jb.get("caps"), jb.get("status")):
        bad.append("score, caps or status moved: %r vs %r" % ((ja.get("score"), ja.get("caps")), (jb.get("score"), jb.get("caps"))))
    return (not bad), "; ".join(bad[:5]) or "two projects that differ only in their rules answer the same score, caps and exit codes from readiness, pr-gate, converged, phase and check-terminado"


# ---- AC-UT-08 --------------------------------------------------------------------------------------------------------------------------------
def case08():
    bad = []
    tpl_path = os.path.join(kit, "templates", "CONSTITUTION.md")
    with io.open(tpl_path, encoding="utf-8", newline="") as fh:
        tpl = fh.read()
    lines = tpl.split(NL)
    fence, boxes = False, 0
    for ln in lines:
        if ln.strip().startswith("```"):
            fence = not fence
        elif not fence and re.match(r"^\s*[-*]\s*\[[ xX]\]", ln):
            boxes += 1
    d = proj("c08", tpl, acc("- [ ] AC-01 - nothing"))
    o = rj(d) or {}
    if boxes < 20:
        bad.append("the template has %d checkbox rules (the test expects the whole list)" % boxes)
    if o.get("without_id") != 0:
        bad.append("%r checkbox rule(s) of the template have no id" % o.get("without_id"))
    if o.get("duplicate_ids"):
        bad.append("duplicated ids: %s" % o.get("duplicate_ids"))
    if o.get("total") != boxes:
        bad.append("%r rules with an id for %d checkbox lines" % (o.get("total"), boxes))
    flat = " ".join(tpl.split()).lower()
    if "engine does not read this file" in flat:
        bad.append("the template still says that the engine does not read the file")
    if "not testable:" not in flat or "ac-" not in flat:
        bad.append("the template does not say how to link a rule to a criterion and how to mark one that cannot be tested")
    # the real `init`: an existing file is left byte for byte, a missing one is the template
    repo = tmp("c08i")
    mine = b"# my own constitution" + NL.encode() + b"- [ ] a rule I wrote without an id" + NL.encode()
    write(os.path.join(repo, "CONSTITUTION.md"), mine, binary=True)
    r = subprocess.run([sys.executable, INSTALLER, "init", "--repo", repo, "--json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ENV)
    with open(os.path.join(repo, "CONSTITUTION.md"), "rb") as fh:
        after = fh.read()
    if after != mine:
        bad.append("init changed an existing CONSTITUTION.md (rc=%s)" % r.returncode)
    fresh = tmp("c08j")
    r2 = subprocess.run([sys.executable, INSTALLER, "init", "--repo", fresh, "--json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ENV)
    with open(os.path.join(fresh, "CONSTITUTION.md"), "rb") as fh, open(tpl_path, "rb") as ft:
        if fh.read() != ft.read():
            bad.append("init did not install the template as it is (rc=%s)" % r2.returncode)
    return (not bad), "; ".join(bad[:5]) or "all %d checkbox rules of the template carry a unique id, the sentence is gone, the template says how to link and mark, and the real init leaves an existing file as it was" % boxes


# ---- AC-UT-09 --------------------------------------------------------------------------------------------------------------------------------
def case09():
    con_p, acc_p, ref_p = (os.path.join(root, "CONSTITUTION.md"), os.path.join(root, "ACCEPTANCE.md"), os.path.join(kit, "REFERENCE.md"))
    if not (os.path.isfile(con_p) and os.path.isfile(acc_p)):
        return None, "UNMEASURED: CONSTITUTION.md and ACCEPTANCE.md are not in this tree (an extracted kit)"
    bad = []
    ledger_p = os.path.join(root, LEDGER)
    before = open(ledger_p, "rb").read() if os.path.isfile(ledger_p) else None
    with io.open(con_p, encoding="utf-8", newline="") as fh:
        con = fh.read()
    with io.open(acc_p, encoding="utf-8", newline="") as fh:
        accept = fh.read()
    fresh_ = proj("c09a", con, accept)
    # the same documents beside a ledger that holds a red measurement of some criterion: no_test and without_id cannot move
    other = re.search(r"AC-[A-Z]+-\d+", accept)
    stale = proj("c09b", con, accept, red=[other.group(0)] if other else [])
    o1, o2 = rj(fresh_) or {}, rj(stale) or {}
    if not o1:
        bad.append("readiness over this repo's documents carries no constitution_rules")
    else:
        if o1.get("no_test"):
            bad.append("rules with no test: %s" % ", ".join(o1["no_test"]))
        if o1.get("without_id"):
            bad.append("%s rule(s) without an id" % o1["without_id"])
        if o1.get("duplicate_ids"):
            bad.append("duplicated ids: %s" % o1["duplicate_ids"])
        if not o1.get("total"):
            bad.append("no rule with an id was read")
        if (o1.get("no_test"), o1.get("without_id")) != (o2.get("no_test"), o2.get("without_id")):
            bad.append("no_test or without_id depend on the ledger")
    after = open(ledger_p, "rb").read() if os.path.isfile(ledger_p) else None
    if before != after:
        bad.append("this repo's ledger was written")
    with io.open(ref_p, encoding="utf-8") as fh:
        ref = fh.read()
    i = ref.find("## Rules without a test (ADR-086)")
    area = " ".join(ref[i:i + 9000].lower().split()) if i >= 0 else ""
    for need in ("names a rule", "does not judge whether", "prose"):
        if need not in area:
            bad.append("REFERENCE.md does not say %r" % need)
    return (not bad), "; ".join(bad[:5]) or "over this repo's own documents %s rule(s) have an id, none is without a test or without an id, with or without a measurement beside them, and REFERENCE.md states the three limits" % o1.get("total")


# ---- AC-UT-10 --------------------------------------------------------------------------------------------------------------------------
def case10():
    bad = []
    con = ("# Constitution" + NL + "- **INV-SEC-01:** a colon after the id, outside the bold" + NL + "- **INV-SEC-02.** a full stop after the id" + NL
           + "- **INV-SEC-03** the bold closes at the id" + NL + "+ **INV-SEC-04:** a plus bullet" + NL + "- **INV-SEC-05-b:** a longer id is read whole" + NL
           + "- INV-SEC-06: no bold on the id is prose" + NL + "- **INV-SEC-08 text** the id is followed by a space and a word" + NL
           + "- **INV-SEC-09:** a rule" + NL + "- **INV-SEC-11 \u2013 an en dash title.** x" + NL + "- **INV-SEC-12 :** a space before the colon" + NL
           + "- **INV-SEC-13 .** a space before the full stop" + NL + "- A plain bullet naming INV-SEC-10 in passing" + NL)
    o = rj(proj("c10", con, acc("- [ ] AC-01 - (INV-SEC-05-B)")))
    expect(o, {"unmeasured": ["INV-SEC-05-B"], "no_test": ["INV-SEC-01", "INV-SEC-02", "INV-SEC-03", "INV-SEC-04", "INV-SEC-09", "INV-SEC-11", "INV-SEC-12", "INV-SEC-13"]}, "bold id then : . or **", bad)
    if o and (o.get("total") != 9 or o.get("without_id") != 0):
        bad.append("total %r (wanted 9), without_id %r (wanted 0)" % (o.get("total"), o.get("without_id")))
    return (not bad), "; ".join(bad[:5]) or "a plain bullet whose bold id is followed by a colon, a full stop or the closing bold is a rule with its whole id; no bold id, and an id followed by a space and a word are not"


def safe(fn):
    try:
        return fn()
    except Exception as exc:
        import traceback
        return False, "raised %s: %s %s" % (type(exc).__name__, exc, traceback.format_exc()[-260:].replace(NL, " | "))


res["AC-UT-01"], why["AC-UT-01"] = safe(case01)
res["AC-UT-02"], why["AC-UT-02"] = safe(case02)
res["AC-UT-03"], why["AC-UT-03"] = safe(case03)
res["AC-UT-04"], why["AC-UT-04"] = safe(case04)
res["AC-UT-05"], why["AC-UT-05"] = safe(case05)
res["AC-UT-06"], why["AC-UT-06"] = safe(case06)
res["AC-UT-07"], why["AC-UT-07"] = safe(case07)
res["AC-UT-08"], why["AC-UT-08"] = safe(case08)
res["AC-UT-09"], why["AC-UT-09"] = safe(case09)
res["AC-UT-10"], why["AC-UT-10"] = safe(case10)
st.rmtree_robust(OWN)
sidecar(kit, ".rules-without-test-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | " + " ; ".join(k + ": " + why[k][:600] for k in sorted(bad)))
if os.environ.get("T239_VERBOSE"):
    for k in sorted(why):
        print(k, res[k], why[k])
