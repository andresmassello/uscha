import io, json, os, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine, run_in_text
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
res = {}
w = tempfile.mkdtemp(); repo = os.path.join(w, "r")
os.makedirs(os.path.join(repo, "src")); os.makedirs(os.path.join(repo, "docs", "adr"))

sh = lambda *a: run_in_text(repo, *a)

eng = lambda *a: run_engine(ENG, w, *a)

sh("git", "init", "-b", "main"); sh("git", "config", "user.email", "t@t")
sh("git", "config", "user.name", "t")
io.open(os.path.join(repo, "src", "app.py"), "w").write(
    "def facturar(total):\n    return total\n")
# ACCEPTANCE: two id'd criteria + one checkbox WITHOUT an id (must land in untyped)
io.open(os.path.join(repo, "ACCEPTANCE.md"), "w").write(
    "# Acceptance\n\n- [x] AC-01 - facturar returns the total\n"
    "- [ ] AC-DD-07 - a bounded scan\n- [ ] a checkbox with no traceable id\n")
# CONSTITUTION: one invariant heading
io.open(os.path.join(repo, "CONSTITUTION.md"), "w").write(
    "# Constitution\n\n- **INV-CURATION-01 \x2d\x2d nothing promotes unjudged.** body\n")
# an ADR that governs the invariant and references an AC
io.open(os.path.join(repo, "docs", "adr", "ADR-001-x.md"), "w").write(
    "---\ngovity: x\n---\n# ADR-001: the curation gate\n\n## Status: Accepted\n\n"
    "Enforces INV-CURATION-01. Verifies (AC-01).\n")
io.open(os.path.join(repo, "ACCEPTANCE.md"), "a").write("")
sh("git", "add", "-A"); sh("git", "commit", "-m", "base")
io.open(os.path.join(w, "c.json"), "w").write(json.dumps({
    "defaults": {}, "repos": [{"name": "r", "path": "r", "type": "python"}],
    "integration": {"enabled": False}}))
eng("init", "--config", "c.json", "--out", "L.json")

# --- AC-IR-01: well-formed typed graph; every node has id/type/source, edges resolvable
r1 = eng("ir-extract", "--ledger", "L.json", "--repo", "r", "--json")
IRP = os.path.join(repo, "ir", "IR.json")
g = json.load(io.open(IRP, encoding="utf-8"))
node_ids = {nd["id"] for nd in g["nodes"]}
res["AC-IR-01"] = (r1.returncode == 0 and g["schema_version"] == "0.1"
                   and g["nodes"] and all(nd.get("id") and nd.get("type") in
                       ("REQ", "INV", "AC", "CONTRACT", "DECISION", "NFR", "GOLDEN",
                        "OBS", "CURATION", "EVIDENCE") and nd.get("source", {}).get("file")
                       for nd in g["nodes"])
                   and all(e["from"] in node_ids and e["to"] in node_ids
                           for e in g["edges"] if e["type"] != "supersedes"))

# --- AC-IR-02: the id-less checkbox lands in untyped, counted, never guessed
res["AC-IR-02"] = (any("no traceable id" in u["text"] for u in g["untyped"])
                   and g["stats"]["untyped"] >= 1
                   and g["stats"]["untyped_rate"] > 0
                   and not any(nd["statement"] == "a checkbox with no traceable id"
                               for nd in g["nodes"]))

# --- AC-IR-03: native ids reused (not content-addressed); re-extraction byte-identical;
# edges derived from real references (ADR-001 governs INV-CURATION-01, references AC-01)
have = {nd["id"] for nd in g["nodes"]}
b1 = io.open(IRP, "rb").read()
eng("ir-extract", "--ledger", "L.json", "--repo", "r")
res["AC-IR-03"] = ({"AC-01", "AC-DD-07", "INV-CURATION-01", "ADR-001"} <= have
                   and io.open(IRP, "rb").read() == b1
                   and any(e["from"] == "ADR-001" and e["to"] == "INV-CURATION-01"
                           and e["type"] == "DECISION->INV" for e in g["edges"])
                   and any(e["from"] == "ADR-001" and e["to"] == "AC-01"
                           for e in g["edges"]))

# --- AC-IR-04: ir-render regenerates; extract -> render -> extract is stable
eng("ir-render", "--ledger", "L.json", "--repo", "r")
eng("ir-extract", "--ledger", "L.json", "--repo", "r")
res["AC-IR-04"] = io.open(IRP, "rb").read() == b1 and os.path.isfile(
    os.path.join(repo, "ir", "IR.md"))

# --- AC-IR-05: an unknown schema_version / hand edit is exit 2, never mis-read
gg = json.load(io.open(IRP, encoding="utf-8"))
gg["schema_version"] = "9.9"
io.open(IRP, "w", encoding="utf-8").write(json.dumps(gg))
r5a = eng("ir-render", "--ledger", "L.json", "--repo", "r")
gg["schema_version"] = "0.1"; gg["nodes"][0]["statement"] = "TAMPERED"
io.open(IRP, "w", encoding="utf-8").write(json.dumps(gg))
r5b = eng("ir-render", "--ledger", "L.json", "--repo", "r")
# a doctored SUMMARY (stats) must also trip the seal -- ir-render would faithfully print a
# lie otherwise (fresh-review MEDIUM, reproduced pre-release)
eng("ir-extract", "--ledger", "L.json", "--repo", "r")
gg2 = json.load(io.open(IRP, encoding="utf-8"))
gg2["stats"]["nodes"] = 999; gg2["stats"]["untyped_rate"] = 0.9999
io.open(IRP, "w", encoding="utf-8").write(json.dumps(gg2))
r5c = eng("ir-render", "--ledger", "L.json", "--repo", "r")
res["AC-IR-05"] = (r5a.returncode == 2 and "schema_version" in r5a.stderr
                   and r5b.returncode == 2 and "seal" in r5b.stderr
                   and r5c.returncode == 2 and "seal" in r5c.stderr)

# --- AC-IR-06: fidelity --ir reproduces v0's curation_closure via graph path query
eng("ir-extract", "--ledger", "L.json", "--repo", "r")     # restore a valid graph
io.open(os.path.join(w, "narr.json"), "w").write(json.dumps([
    {"type": "behavior", "statement": "facturar returns the total",
     "files": ["src/app.py:1"]}]))
eng("discover", "--ledger", "L.json", "--repo", "r", "--narrated",
    os.path.join(w, "narr.json"))
dl = json.load(io.open(os.path.join(repo, "discovery", "CANDIDATE-DELTA.json"),
                       encoding="utf-8"))
for o in dl["observations"]:
    eng("curate", "--ledger", "L.json", "--repo", "r", "--obs", o["id"],
        "--verdict", "preserve")
eng("promote", "--ledger", "L.json", "--repo", "r")
v0 = json.loads(eng("fidelity", "--ledger", "L.json", "--repo", "r",
                    "--json").stdout)["dimensions"]["curation_closure"]["value"]
vir = json.loads(eng("fidelity", "--ledger", "L.json", "--repo", "r", "--ir",
                     "--json").stdout)["dimensions"]["curation_closure"]
res["AC-IR-06"] = (v0 == 1.0 and vir["value"] == v0
                   and "IR path query" in vir["provenance"])

# --- AC-IR-07: `ir-extract` reads the same rules as `readiness`, whole, from one reader: the plain bullet and the checkbox, a title that wraps, a
# fenced block and an HTML comment alike (the template ships 39 rules; a project that follows it must get a graph with rules)
import importlib.util
_sp = importlib.util.spec_from_file_location("impl125", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
impl = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(impl)
w7 = tempfile.mkdtemp()
files7 = set()


def ir_rules(text):
    d = tempfile.mkdtemp(dir=w7)
    io.open(os.path.join(d, "CONSTITUTION.md"), "w", newline="", encoding="utf-8").write(text)
    nodes = [nd for nd in impl._extract_ir(d, {})["nodes"] if nd["type"] == "INV"]
    files7.update(nd["source"]["file"] for nd in nodes)
    rows = [(nd["id"], nd["statement"], nd["source"]["line"]) for nd in nodes]
    return sorted(rows, key=lambda r: r[2])          # the graph lists its nodes by id; the file order is the line


def ready_ids(text):
    out = []
    for rid, _ in impl._ut_read_rules(text)[0]:
        if rid not in out:
            out.append(rid)
    return out


con7 = ("# Constitution\n\n- **INV-SEC-01:** a colon outside the bold\n- **INV-SEC-02.** a full stop\n- **INV-SEC-03** closed first\n"
        "- **INV-SEC-04 \x2d\x2d a dash.** x\n- **INV-SEC-05: a colon inside the bold.** x\n- **INV-SEC-06-b:** a longer id\n"
        "- INV-SEC-07: no bold on the id is prose\n- **INV-SEC-08 text** the id is followed by a word\n"
        "- [ ] **INV-CB-01 \x2d\x2d a checkbox title.** body\n- [x] **INV-CB-02: ticked.** body\n- [ ] INV-CB-03: no bold\n"
        "- **INV-WR-01 \x2d\x2d a title that wraps\n  over two lines.** body\n"
        "- [ ] **INV-WR-02 \x2d\x2d a checkbox title that wraps\n  over three\n  lines.** body\n"
        "```\n- **INV-FE-01 \x2d\x2d in a fence.**\n- [ ] **INV-FE-02 \x2d\x2d in a fence.**\n```\n"
        "<!-- - **INV-HC-01 \x2d\x2d in a comment.** -->\n<!--\n- [ ] **INV-HC-02 \x2d\x2d in a comment.**\n-->\n"
        "- **INV-SEC-01 \x2d\x2d declared twice.** y\n+ **INV-SEC-09:** a plus bullet\n")
got7 = ir_rules(con7)
ids7 = [r[0] for r in got7]
st7 = dict((r[0], r[1]) for r in got7)
want7 = ["INV-SEC-01", "INV-SEC-02", "INV-SEC-03", "INV-SEC-04", "INV-SEC-05", "INV-SEC-06-B", "INV-CB-01", "INV-CB-02", "INV-CB-03", "INV-WR-01", "INV-WR-02", "INV-SEC-09"]
ok7 = (ids7 == want7 and ids7 == ready_ids(con7)
       and st7["INV-SEC-01"] == "a colon outside the bold" and st7["INV-SEC-04"] == "a dash" and st7["INV-SEC-05"] == "a colon inside the bold"
       and st7["INV-CB-01"] == "a checkbox title" and st7["INV-WR-01"] == "a title that wraps over two lines"
       and st7["INV-WR-02"] == "a checkbox title that wraps over three lines" and st7["INV-CB-03"] == "no bold" and st7["INV-SEC-09"] == "a plus bullet"
       and dict((r[0], r[2]) for r in got7)["INV-WR-01"] == 14)
# the statement of a rule (CR-04, JA-02, JA-03, JB-01, JB-02, IM-01, IM-02): the title ends at the closing `**` only when the id sat inside the bold;
# after a closed bold ONE separator goes and a hyphen that starts a word stays; a rule that is an id alone has an empty statement
con8 = ("- **INV-ST-01** \u2014 a dash after the closed bold\n- **INV-ST-02 \u2013 an en dash title.** x\n- [ ] INV-ST-03 \u2014 foo **bar**\n- **INV-ST-04**\n"
        "- [ ] INV-ST-05 -- foo **bar** baz\n- **INV-ST-06- \u2014 T.** x\n- [ ] INV-ST-07 must hold; **never** break it\n"
        "- **INV-ST-08** -h flag is rejected\n- **INV-ST-09 -- a title that\n\n  continues after a blank line.** body\n- **INV-ST-10 :** a space before the colon\n"
        "- **INV-ST-11 .** a space before the full stop\n- **INV-ST-12 -- never closed, and still said\n- **INV-ST-13 -- a title ** x\n"
        "- **INV-ST-14 \u2014 an em dash title.** x\n- **INV-ST-15 -- --flag is rejected.** b\n- [ ] INV-ST-16. a full stop after the id\n"
        "- [ ] INV-ST-17 \u2013 an en dash after the id\n- [ ] INV-ST-18 --flag is a word\n- [ ] INV-ST-19 -h flag\n- [ ] INV-ST-20 -- -- one separator goes\n")
st8 = dict((r[0], r[1]) for r in ir_rules(con8))
want8 = {"INV-ST-01": "a dash after the closed bold", "INV-ST-02": "an en dash title", "INV-ST-03": "foo **bar**", "INV-ST-04": "",
         "INV-ST-05": "foo **bar** baz", "INV-ST-06": "T", "INV-ST-07": "must hold; **never** break it", "INV-ST-08": "-h flag is rejected",
         "INV-ST-09": "a title that", "INV-ST-10": "a space before the colon", "INV-ST-11": "a space before the full stop",
         "INV-ST-12": "never closed, and still said", "INV-ST-13": "a title",
         "INV-ST-14": "an em dash title", "INV-ST-15": "--flag is rejected", "INV-ST-16": "a full stop after the id",
         "INV-ST-17": "an en dash after the id", "INV-ST-18": "--flag is a word", "INV-ST-19": "-h flag", "INV-ST-20": "-- one separator goes"}
ok7 = ok7 and st8 == want8 and files7 == {"CONSTITUTION.md"}
if st8 != want8:
    print("AC-IR-07 statements", dict((k, (st8.get(k), v)) for k, v in want8.items() if st8.get(k) != v))
shipped = [os.path.join(kit, "templates", "CONSTITUTION.md"), os.path.join(os.path.dirname(kit), "CONSTITUTION.md")]
nshipped = []
for path in shipped:
    if os.path.isfile(path):
        text = io.open(path, encoding="utf-8-sig").read()
        same = [r[0] for r in ir_rules(text)] == ready_ids(text)
        nshipped.append(len(ready_ids(text)))
        ok7 = ok7 and same and len(ready_ids(text)) > 0
res["AC-IR-07"] = ok7
if not ok7:
    print("AC-IR-07 got", got7, "readiness", ready_ids(con7), "shipped rules", nshipped)

sidecar(kit, ".ir-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
