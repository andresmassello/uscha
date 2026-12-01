import io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
res = {}
TMPS = []
CFG = {"version": "1.0.0", "project": "lc-app",
       "defaults": {"acceptance_file": "ACCEPTANCE.md", "coverage_threshold": 60},
       "repos": [{"name": "app", "path": ".", "type": "python"}],
       "integration": {"enabled": False}}
SPEC_BODY = ("## Out of scope\n- nothing here\n\n## Acceptance\n"
             "- [ ] AC-01 - When a request arrives the system shall answer in less than 200 ms\n")


def write(p, body):
    with io.open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(body)


eng = lambda d, *a: run_engine(ENG, d, *a)


def adr_block(comps):
    out = ["---", "lifecycle:"]
    for c in comps:
        out.append("  - component: " + c[0])
        out.append("    version: " + chr(34) + c[1] + chr(34))
        if c[2] is not None:
            out.append("    eol: " + c[2])
        if c[3] is not None:
            out.append("    source: " + c[3])
        out.append("    checked: 2026-08-21")
    out += ["---", "# ADR-007: the stack this project fixes", ""]
    return "\n".join(out)


def fixture(comps, go_live="2026-12-01", adr=True, spec_head=None, init=True):
    d = tempfile.mkdtemp(prefix="uscha-lc-")
    TMPS.append(d)
    os.makedirs(os.path.join(d, "docs", "adr"))
    head = "# SPEC\n\n"
    if go_live:
        head += "**Go-live:** " + go_live + "\n\n"
    if spec_head is not None:      # 1.98.1: a SPEC that declares the go-live some other way
        head = spec_head
    write(os.path.join(d, "SPEC.md"), head + SPEC_BODY)
    write(os.path.join(d, "ACCEPTANCE.md"), "# ACCEPTANCE\n\n- [x] AC-01 - lifecycle\n")
    write(os.path.join(d, "c.json"), json.dumps(CFG))
    if adr:
        write(os.path.join(d, "docs", "adr", "ADR-007-stack.md"), adr_block(comps))
    if init:      # a parse-only case reads spec-check, which needs no ledger (1.98.1)
        eng(d, "init", "--config", "c.json", "--out", "L.json")
    return d


def sc(d):
    r = eng(d, "spec-check", "--spec", "SPEC.md")
    return r.returncode, r.stdout


def scj(d):
    return json.loads(eng(d, "spec-check", "--spec", "SPEC.md", "--json").stdout)["lifecycle"]


def ready(d):
    return eng(d, "readiness", "--ledger", "L.json").stdout


def dash(d):
    return json.loads(eng(d, "dashboard", "--ledger", "L.json", "--json").stdout)


def by_name(lc):
    return dict((c["component"], c["status"]) for c in lc["components"])


OK_C = ("JDK", "21.0.3", "2029-09-30", "https://example.org/jdk")
EXPIRED = ("WebFw", "3.2.5", "2026-06-30", "https://example.org/wf")
NO_EOL = ("Store", "16.3", None, "https://example.org/store")
UNKNOWN = ("Broker", "3.7", "unknown", "https://example.org/broker")
NO_SRC = ("Bundler", "5.9", "2027-01-31", None)
EXP_NO_SRC = ("Cache", "7.2", "2026-01-01", None)
BAD_DATE = ("Runtime", "1.0", "2025-13-40", "https://example.org/rt")  # calendar-invalid (1.94.0 review)

# --- AC-LC-01: a component that expires before the declared go-live is named on every surface,
# and the command still exits 0 -- an advisory that changes an exit code is a gate in disguise.
d1 = fixture([OK_C, EXPIRED])
rc1, t1 = sc(d1)
j1 = scj(d1)
r1 = ready(d1)
res["AC-LC-01"] = bool(rc1 == 0
                       and "expires before go-live" in t1
                       and j1["status"] == "measured" and j1["n_expiring"] == 1
                       and j1["go_live"] == "2026-12-01"
                       and by_name(j1)["WebFw"] == "expires before go-live"
                       and any(c["detail"] == "2026-06-30 < 2026-12-01"
                               for c in j1["components"])
                       and ("lifecycle: 2 component(s), 1 expire before go-live "
                            "2026-12-01 (advisory)") in r1)

# --- AC-LC-02: eol at or after go-live WITH a source cited reads ok, and nothing is flagged.
d2 = fixture([OK_C])
rc2, t2 = sc(d2)
j2 = scj(d2)
res["AC-LC-02"] = bool(rc2 == 0 and j2["status"] == "measured" and j2["n_expiring"] == 0
                       and [c["status"] for c in j2["components"]] == ["ok"]
                       and "expires before go-live" not in t2)

# --- AC-LC-03: the two named absences. A missing or `unknown` or unparseable eol is `no EOL
# cited`; an eol nobody sourced is `no source cited`. And the sharper fact keeps the label: a date
# that ALREADY expires is reported as expiring even when its source is missing too.
d3 = fixture([NO_EOL, UNKNOWN, NO_SRC, EXP_NO_SRC])
_rc3, t3 = sc(d3)
j3 = scj(d3)
st3 = by_name(j3)
d3b = fixture([BAD_DATE])
_rc3b, _t3b = sc(d3b)
st3b = by_name(scj(d3b))
res["AC-LC-03"] = bool(st3["Store"] == "no EOL cited" and st3["Broker"] == "no EOL cited"
                       and st3["Bundler"] == "no source cited"
                       and st3["Cache"] == "expires before go-live"
                       and j3["n_expiring"] == 1
                       and "no EOL cited" in t3 and "no source cited" in t3
                       and st3b["Runtime"] == "no EOL cited")   # 2025-13-40 is NOT a date

# --- AC-LC-04: silence is never a pass. No go-live declared and no lifecycle: block anywhere both
# read UNMEASURED with the reason named -- and the SAME fixture WITH a go-live reads measured, so
# the go-live parse is proved to be doing work rather than failing quietly.
d4 = fixture([OK_C, EXPIRED], go_live=None)
_rc4, t4 = sc(d4)
j4 = scj(d4)
j4b = scj(fixture([OK_C, EXPIRED]))
d4c = fixture([], adr=False)
j4c = scj(d4c)
res["AC-LC-04"] = bool(j4["status"] == "UNMEASURED" and "go-live" in (j4["reason"] or "")
                       and "UNMEASURED" in t4
                       and j4b["status"] == "measured"
                       and j4c["status"] == "UNMEASURED" and j4c["declared"] is False
                       and "lifecycle: block" in (j4c["reason"] or ""))

# --- AC-LC-05: advisory means the number does not move. Two fixtures identical but for one eol
# date; the READINESS line is byte-compared. And the payload key is CONDITIONAL (the fast_path /
# spec_drift rule): a project that declares nothing keeps the exact prior text and payload.
d5a = fixture([OK_C, EXPIRED])
d5b = fixture([OK_C, ("WebFw", "3.2.5", "2029-06-30", "https://example.org/wf")])
sa = [ln for ln in ready(d5a).split("\n") if ln.startswith("READINESS:")]
sb = [ln for ln in ready(d5b).split("\n") if ln.startswith("READINESS:")]
d5c = fixture([], adr=False)
res["AC-LC-05"] = bool(sa and sa == sb
                       and dash(d5a).get("lifecycle", {}).get("n_expiring") == 1
                       and "lifecycle" not in ready(d5c)
                       and "lifecycle" not in dash(d5c))


def lc_line(out):
    """The one advisory line as the reader sees it, with whatever bullet precedes it stripped.
    Both surfaces render the SAME _lifecycle_summary, so comparing them is the pin."""
    hit = [ln[ln.index("lifecycle:"):].strip() for ln in out.split("\n") if "lifecycle:" in ln]
    return hit[0] if hit else None


# --- AC-LC-06 (1.98.1, field report): the same SPEC must read the same on BOTH surfaces.
# readiness reads SPEC.md itself, and it used to glue a newline in FRONT of the file: the
# opening fence was no longer line 0, the frontmatter went invisible, and a SPEC that
# spec-check measured read "UNMEASURED - no go-live declared" under readiness. The pin
# compares the two surfaces against EACH OTHER, not against a literal, so a reworded line
# cannot make it pass or fail for the wrong reason.
d6 = fixture([OK_C, EXPIRED],
             spec_head="---\ngo_live: 2026-12-01\n---\n\n# SPEC\n\n")
j6 = scj(d6)
l6 = lc_line(ready(d6))
res["AC-LC-06"] = bool(j6["status"] == "measured" and j6["go_live"] == "2026-12-01"
                       and l6 and l6 == lc_line(sc(d6)[1])
                       and "UNMEASURED" not in l6)

def go_live_of(head):
    """What the engine reads as the declared go-live of a SPEC that opens with `head`.
    Parse-only, so the fixture skips `init`: spec-check takes --spec and needs no ledger."""
    return scj(fixture([OK_C, EXPIRED], spec_head=head, init=False))["go_live"]


# --- AC-LC-07 (1.98.1, field report): the inline form is a declaration wherever a human
# writes it -- as a list item of any marker, inside a blockquote, and with prose after the
# date. Every prefix the pattern claims is MEASURED here rather than narrated in a comment.
# The date stays a WHOLE token: 2026-12-011 is not a go-live with a stray digit, it is not
# a go-live at all.
d7 = fixture([OK_C, EXPIRED],
             spec_head="# SPEC\n\n- **Go-live:** 2026-12-01 (delivery 1). The rest is prose.\n\n")
j7 = scj(d7)
l7 = lc_line(ready(d7))
res["AC-LC-07"] = bool(j7["status"] == "measured" and j7["go_live"] == "2026-12-01"
                       and l7 and l7 == lc_line(sc(d7)[1])
                       and go_live_of("# S\n\n* **Go-live:** 2026-12-01\n") == "2026-12-01"
                       and go_live_of("# S\n\n1. **Go-live:** 2026-12-01\n") == "2026-12-01"
                       and go_live_of("# S\n\n> **Go-live:** 2026-12-01\n") == "2026-12-01"
                       and go_live_of("# S\n\n> - **Go-live:** 2026-12-01\n") == "2026-12-01"
                       and go_live_of("# S\n\n   **Go-live:** 2026-12-01\n") == "2026-12-01"
                       and go_live_of("# S\n\n- **Go-live:** 2026-12-011\n") is None)

# --- AC-LC-08 (1.98.1): where the pattern must NOT fire. A SPEC that QUOTES the template is
# showing the form, not declaring a date -- and the quoted line comes FIRST, so a scan that
# read it would let an example beat the real declaration below. Both fence markers are
# skipped; an indented block is the same thing without a fence (four spaces or a tab opens
# one, which is why the prefix allows at most three spaces and never a tab); and a marker
# glued to the label is not a list item.
BT = chr(96) * 3
FENCED = ("# S\n\n" + BT + "\n**Go-live:** 2020-01-01\n" + BT
          + "\n\n**Go-live:** 2026-12-01\n")
TILDED = "# S\n\n~~~\n**Go-live:** 2020-01-01\n~~~\n\n**Go-live:** 2026-12-01\n"
res["AC-LC-08"] = bool(go_live_of(FENCED) == "2026-12-01"
                       and go_live_of(TILDED) == "2026-12-01"
                       and go_live_of("# S\n\n    **Go-live:** 2026-12-01\n") is None
                       and go_live_of("# S\n\n\t**Go-live:** 2026-12-01\n") is None
                       and go_live_of("# S\n\n-**Go-live:** 2026-12-01\n") is None)

sidecar(kit, ".lc-cases.json", res, merge=True)
bad = [k for k, v in res.items() if v is False]
skip = [k for k, v in res.items() if v is None]
tail = " (%d unmeasured: %s)" % (len(skip), ",".join(sorted(skip))) if skip else ""
for _t in TMPS:
    shutil.rmtree(_t, ignore_errors=True)
print(("OK %d cases" % len(res)) + tail if not bad else "BAD " + ",".join(sorted(bad)))
