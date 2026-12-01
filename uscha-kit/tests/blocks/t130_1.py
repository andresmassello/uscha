import io, json, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar, run_engine
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
BENCH = os.path.join(kit, "tests", "fixtures", "diamond-bench")
res = {}
w = tempfile.mkdtemp(prefix="uscha-bc-")
try:
    shutil.copytree(os.path.join(BENCH, "guard"), os.path.join(w, "guard"))
    run = lambda *a: run_engine(ENG, None, *a)
    def bc(*a):
        return run("bench-curate", "--bench", w, "--entry", "guard", *a)
    lst = bc("--dir", "c-opus", "--list")
    obs_lines = [ln for ln in lst.stdout.splitlines() if ln.strip().startswith("OBS-")]
    ids = [ln.split()[0] for ln in obs_lines]
    if len(ids) < 2 or lst.returncode != 0:
        raise RuntimeError("no curable observations listed")
    # --dir and its --compilation alias must behave identically (1.82.0): bench --dir means
    # the bench root, bench-curate --dir means the compilation subdir -- a copy-paste hazard
    # the 1.80.0 review flagged; --compilation disambiguates without breaking --dir.
    lst_alias = bc("--compilation", "c-opus", "--list")
    res["AC-BC-04"] = (lst_alias.returncode == lst.returncode
                       and lst_alias.stdout == lst.stdout)
    r1 = bc("--dir", "c-opus", "--obs", ids[0], "--verdict", "preserve", "--human", "smoke")
    r2 = bc("--dir", "c-opus", "--obs", ids[1], "--verdict", "fix", "--human", "smoke")
    rb = bc("--dir", "c-opus", "--obs", "OBS-a,OBS-b", "--verdict", "preserve")
    ru = bc("--dir", "c-opus", "--obs", "OBS-000000000000", "--verdict", "preserve")
    store_p = os.path.join(w, "BENCH-CURATION.json")
    def nrec():
        with io.open(store_p, encoding="utf-8") as fh:
            return len(json.load(fh)["records"])
    n2 = nrec()
    rs = bc("--dir", "c-opus", "--obs", ids[1], "--verdict", "preserve", "--human", "smoke")
    n3 = nrec()
    good = io.open(store_p, encoding="utf-8").read()
    io.open(store_p, "w", encoding="utf-8").write(json.dumps({"records": "nope"}))
    rml = bc("--dir", "c-opus", "--list")
    rmb = run("bench", "--dir", w, "--fidelity", "--json")
    # a plain bench run never reads the store: a corrupt store must not block it (the
    # review caught the unconditional load exceeding what ADR-023 promises)
    rplain = run("bench", "--dir", w, "--json")
    # a directory occupying the store path is malformed, not absent: exit 2 everywhere,
    # never a silent UNMEASURED read or an unhandled traceback on write (review catch)
    os.remove(store_p)
    os.makedirs(store_p)
    rdl = bc("--dir", "c-opus", "--list")
    rdf = run("bench", "--dir", w, "--fidelity", "--json")
    rdw = bc("--dir", "c-opus", "--obs", ids[0], "--verdict", "preserve")
    os.rmdir(store_p)
    rws = bc("--dir", "c-opus", "--obs", " " + ids[0] + " ", "--verdict", "preserve")
    io.open(store_p, "w", encoding="utf-8").write(good)
    res["AC-BC-01"] = (r1.returncode == 0 and r2.returncode == 0
                       and rb.returncode == 2 and ru.returncode == 2
                       and n2 == 2 and rs.returncode == 0 and n3 == 3
                       and "supersedes" in rs.stdout
                       and rml.returncode == 2 and rmb.returncode == 2
                       and rplain.returncode == 0
                       and rdl.returncode == 2 and rdf.returncode == 2
                       and rdw.returncode == 2 and "Traceback" not in rdw.stderr
                       and rws.returncode == 2 and "whitespace" in rws.stderr)
    rf = run("bench", "--dir", w, "--fidelity", "--json")
    raw = json.loads(rf.stdout)["raw"]
    comps = dict((c["dir"], c) for r in raw for c in r["compilations"])
    op = comps["c-opus"].get("fidelity") or {}
    others_un = all((comps[x].get("fidelity") or {}).get("curation_closure") == "UNMEASURED"
                    and "curation" not in (comps[x].get("fidelity") or {})
                    for x in ("c-sonnet", "c-haiku"))
    cl, cu = op.get("curation_closure"), op.get("curation") or {}
    verd_store = dict((r["archetype"], r["verdict"]) for r in raw)
    os.remove(store_p)
    rf0 = run("bench", "--dir", w, "--fidelity", "--json")
    verd_none = dict((r["archetype"], r["verdict"]) for r in json.loads(rf0.stdout)["raw"])
    io.open(store_p, "w", encoding="utf-8").write(good)
    res["AC-BC-02"] = (isinstance(cl, float) and cu.get("judged") == 2
                       and cl == round(2.0 / max(cu.get("total", 1), 1), 3)
                       and others_un and verd_store == verd_none)
    m = re.search(r"defines function (\w+)", obs_lines[0])
    if not m:
        raise RuntimeError("first observation is not a function definition")
    fname = m.group(1)
    gp = os.path.join(w, "guard", "c-opus", "source", "guard.py")
    src = io.open(gp, encoding="utf-8").read()
    io.open(gp, "w", encoding="utf-8").write(
        src.replace("def " + fname + "(", "def " + fname + "_zz(", 1))
    r3 = bc("--dir", "c-opus", "--obs", ids[0], "--verdict", "preserve")
    lst2 = bc("--dir", "c-opus", "--list")
    res["AC-BC-03"] = (r3.returncode == 2 and lst2.returncode == 0
                       and "STALE" in lst2.stdout)
finally:
    shutil.rmtree(w, ignore_errors=True)
sidecar(kit, ".bench-curate-cases.json", res)
bad = [k for k, v in res.items() if not v]
print("OK %d cases" % len(res) if not bad else "BAD " + ",".join(sorted(bad)))
