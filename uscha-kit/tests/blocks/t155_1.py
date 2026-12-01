import importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
res, why, TMPS = {}, {}, []
NL = chr(10)


def workspace():
    w = tempfile.mkdtemp(prefix="uscha-de-")
    TMPS.append(w)
    repo = os.path.join(w, "r")
    os.makedirs(os.path.join(repo, "src"))
    for a in (("git", "init", "-b", "main"), ("git", "config", "user.email", "t@t"),
              ("git", "config", "user.name", "t")):
        subprocess.run(list(a), cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    io.open(os.path.join(repo, "src", "app.py"), "w").write(
        "def total(items):" + NL + "    return sum(items)" + NL)
    io.open(os.path.join(repo, "ACCEPTANCE.md"), "w").write("- [ ] AC-1 - total sums" + NL)
    subprocess.run(["git", "add", "-A"], cwd=repo, stdout=subprocess.PIPE)
    subprocess.run(["git", "commit", "-m", "base"], cwd=repo, stdout=subprocess.PIPE,
                   stderr=subprocess.PIPE)
    # the repo path is ABSOLUTE on purpose: these cases run the engine from a foreign cwd, and
    # a repo resolved relative to it would confound what is being measured with what is not.
    io.open(os.path.join(w, "uscha.config.json"), "w").write(json.dumps(
        {"defaults": {"acceptance_file": "ACCEPTANCE.md"},
         "repos": [{"name": "r", "path": repo, "type": "python"}],
         "integration": {"enabled": False}}))
    eng(w, "init", "--config", os.path.join(w, "uscha.config.json"),
        "--out", os.path.join(w, "L.json"))
    return w, repo


def eng(cwd, *a):
    return subprocess.run([sys.executable, ENG] + list(a), cwd=cwd, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8",
                          errors="replace")


def discover(w, statements):
    narr = os.path.join(w, "narr.json")
    io.open(narr, "w").write(json.dumps(
        [{"type": "behavior", "statement": s, "files": ["src/app.py:1"]}
         for s in statements]))
    r = eng(w, "discover", "--ledger", os.path.join(w, "L.json"), "--repo", "r",
            "--narrated", narr)
    return r


def measure():
    # --- AC-DE-01: a statement carrying an interior newline renders as ONE table row -------
    # A markdown row ENDS at a newline, so the old renderer split the observation across two
    # physical lines and every column after the break landed in the wrong one. The JSON and
    # the OBS id always survived; the twin is the artifact the HUMAN curates from.
    w, repo = workspace()
    multi = "total() never rounds" + NL + "and never mutates its argument"
    r = discover(w, [multi])
    dpath = os.path.join(repo, "discovery", "CANDIDATE-DELTA.json")
    tpath = os.path.join(repo, "discovery", "CANDIDATE-DELTA.md")
    obs = json.load(io.open(dpath, encoding="utf-8"))["observations"]
    md = io.open(tpath, encoding="utf-8").read()
    rows = [ln for ln in md.split(NL) if ln.startswith("| OBS-")]
    # a well-formed row is six cells, so seven pipes, and it closes with one
    whole = [ln for ln in rows if ln.count("|") == 7 and ln.rstrip().endswith("|")]
    flat = multi.replace(NL, " ")
    res["AC-DE-01"] = bool(r.returncode == 0 and obs and len(rows) == len(obs)
                           and len(whole) == len(obs) and flat in md)
    why["AC-DE-01"] = "rc=%s obs=%d rows=%d whole=%d flat=%s" % (
        r.returncode, len(obs), len(rows), len(whole), flat in md)

    # --- AC-DE-02: the ISSUES-DEFERRED dedupe matches the WORK ITEM, not the text -----------
    # Two halves. End to end: an OBS id merely MENTIONED in prose in that file used to
    # suppress its work item forever -- a fix verdict that quietly produced nothing. And at
    # the function level, the boundary a raw substring cannot express: OBS-1 is not OBS-10.
    w2, repo2 = workspace()
    discover(w2, ["total() must reject a non-numeric item"])
    d2 = json.load(io.open(os.path.join(repo2, "discovery", "CANDIDATE-DELTA.json"),
                           encoding="utf-8"))
    ids = [o["id"] for o in d2["observations"]]
    target = ids[0]
    for oid in ids:
        eng(w2, "curate", "--ledger", os.path.join(w2, "L.json"), "--repo", "r",
            "--obs", oid, "--verdict", "fix")
    dfile = os.path.join(repo2, "ISSUES-DEFERRED.md")
    io.open(dfile, "w", encoding="utf-8").write(
        "# ISSUES-DEFERRED" + NL + NL
        + "The review discussed " + target + " at length and decided nothing." + NL)
    p1 = eng(w2, "promote", "--ledger", os.path.join(w2, "L.json"), "--repo", "r", "--json")
    wrote = json.loads(p1.stdout).get("fix_deferred") if p1.returncode == 0 else None
    p2 = eng(w2, "promote", "--ledger", os.path.join(w2, "L.json"), "--repo", "r", "--json")
    again = json.loads(p2.stdout).get("fix_deferred") if p2.returncode == 0 else None
    body = io.open(dfile, encoding="utf-8").read()
    once = body.count("- [ ] " + target) == 1
    spec = importlib.util.spec_from_file_location("ql_de", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
    ql = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ql)
    carries = getattr(ql, "_deferred_carries", None)
    boundary = bool(carries
                    and carries("- [ ] OBS-10 (curated fix): x" + NL, "OBS-10") is True
                    and carries("- [ ] OBS-10 (curated fix): x" + NL, "OBS-1") is False
                    and carries("see OBS-1 in the discussion" + NL, "OBS-1") is False)
    res["AC-DE-02"] = bool(wrote == ids and again == [] and once and boundary)
    why["AC-DE-02"] = "wrote=%s again=%s once=%s boundary=%s" % (wrote, again, once, boundary)

    # --- AC-DE-03: fidelity finds the config beside the LEDGER, and names what it read ------
    # The default resolved against the cwd alone, so running from anywhere but the project
    # root meant defaults.fidelity.gate was never read and the INV-ADVISORY-01 refusal never
    # fired: a gate silently not declared, indistinguishable from no gate at all.
    w3, repo3 = workspace()
    far = tempfile.mkdtemp(prefix="uscha-de-far-")
    TMPS.append(far)
    led = os.path.join(w3, "L.json")
    cfgp = os.path.join(w3, "uscha.config.json")
    plain = io.open(cfgp, encoding="utf-8").read()
    # 1. no config resolvable from either place -> the absence is NAMED, not implied
    bare = os.path.join(far, "L2.json")
    shutil.copyfile(led, bare)
    none_run = eng(far, "fidelity", "--ledger", bare, "--repo", "r")
    named_absence = bool(none_run.returncode == 0
                         and "none (looked for" in none_run.stdout)
    # 2. the config beside the ledger IS read from a foreign cwd, and it is named
    seen = eng(far, "fidelity", "--ledger", led, "--repo", "r")
    seen_json = eng(far, "fidelity", "--ledger", led, "--repo", "r", "--json")
    said = [ln for ln in seen.stdout.split(NL) if ln.strip().startswith("config ")]
    named = bool(seen.returncode == 0 and len(said) == 1
                 and os.path.realpath(said[0].split(None, 1)[1].strip())
                 == os.path.realpath(cfgp))
    reported = None
    if seen_json.returncode == 0:
        got = json.loads(seen_json.stdout).get("config")
        reported = bool(got and os.path.realpath(got) == os.path.realpath(cfgp))
    # 3. and BECAUSE it is read, a gate declared there refuses from the foreign cwd too
    io.open(cfgp, "w", encoding="utf-8").write(json.dumps(
        dict(json.loads(plain), defaults={"acceptance_file": "ACCEPTANCE.md",
                                          "fidelity": {"gate": ["semantic"]}})))
    gated = eng(far, "fidelity", "--ledger", led, "--repo", "r")
    res["AC-DE-03"] = bool(named_absence and named and reported
                           and gated.returncode == 2
                           and "INV-ADVISORY-01" in gated.stderr)
    why["AC-DE-03"] = "absence=%s named=%s reported=%s gated_rc=%s out=%r" % (
        named_absence, named, reported, gated.returncode, seen.stdout[-160:])


    # --- AC-DE-04: the SAME cell writer everywhere a value reaches a one-line surface ---------
    # AC-DE-01 fixed the delta twin. Two neighbours carried the identical bug and were found by
    # a fresh review of the fix, not by the fix: the IR twin escaped a pipe and never touched a
    # newline, and promote wrote the raw statement into a markdown CHECKLIST item -- which ends
    # at a newline exactly as a table row does, so a multi-line statement split the work item in
    # two and left the half _deferred_carries recognises without its text. A one-off fix at the
    # site that was reported is how the second and third copies survive.
    spec2 = importlib.util.spec_from_file_location("ql_ir", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
    q2 = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(q2)
    node_txt = "the scheduler holds a slot" + NL + "and never double-books it"
    graph = {"stats": {"nodes": 1, "edges": 0, "untyped": 1, "untyped_rate": 0.5},
             "nodes": [{"id": "REQ-1", "type": "REQ", "statement": node_txt,
                        "source": {"file": "SPEC.md", "line": 3}}],
             "edges": [],
             "untyped": [{"text": "a convention" + NL + "spanning two lines",
                          "source": {"file": "SPEC.md", "line": 9},
                          "reason": "no typed" + NL + "anchor"}]}
    ir_md = q2._render_ir_md(graph)
    ir_rows = [ln for ln in ir_md.split(NL) if ln.startswith("| REQ-1 ")]
    ir_untyped = [ln for ln in ir_md.split(NL) if ln.startswith("| a convention ")]
    ir_ok = (len(ir_rows) == 1 and ir_rows[0].count("|") == 5
             and ir_rows[0].rstrip().endswith("|")
             and node_txt.replace(NL, " ") in ir_rows[0]
             and len(ir_untyped) == 1 and ir_untyped[0].count("|") == 4
             and ir_untyped[0].rstrip().endswith("|"))

    # and the work item promote appends stays ONE line, still recognised on the second run
    w4, repo4 = workspace()
    multi4 = "totals are rounded at the boundary" + NL + "which the human ruled a defect"
    discover(w4, [multi4])
    d4 = json.load(io.open(os.path.join(repo4, "discovery", "CANDIDATE-DELTA.json"),
                           encoding="utf-8"))
    ids4 = [o["id"] for o in d4["observations"]]
    for oid in ids4:
        eng(w4, "curate", "--ledger", os.path.join(w4, "L.json"), "--repo", "r",
            "--obs", oid, "--verdict", "fix")
    eng(w4, "promote", "--ledger", os.path.join(w4, "L.json"), "--repo", "r", "--json")
    body4 = io.open(os.path.join(repo4, "ISSUES-DEFERRED.md"), encoding="utf-8").read()
    items = [ln for ln in body4.split(NL) if ln.startswith("- [ ] OBS-")]
    stray = [ln for ln in body4.split(NL)
             if ln.strip() and not ln.startswith("- [ ] OBS-")]
    p4b = eng(w4, "promote", "--ledger", os.path.join(w4, "L.json"), "--repo", "r", "--json")
    again4 = json.loads(p4b.stdout).get("fix_deferred") if p4b.returncode == 0 else None
    bullet_ok = (len(items) == len(ids4) and not stray and again4 == []
                 and any(multi4.replace(NL, " ") in ln for ln in items))
    res["AC-DE-04"] = bool(ir_ok and bullet_ok)
    why["AC-DE-04"] = "ir=%s bullet=%s items=%d stray=%d again=%s" % (
        ir_ok, bullet_ok, len(items), len(stray), again4)


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".de-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
