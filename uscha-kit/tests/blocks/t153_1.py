import importlib.util, io, os, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
root = os.path.dirname(kit)
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
CR, NL = chr(13), chr(10)
FW_PREV_TAG = "v2.1.0"
res, why, TMPS = {}, {}, []


def git_show(ref_path):
    try:
        p = subprocess.run(["git", "-C", root, "show", ref_path], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, encoding="utf-8",
                           errors="replace")
    except OSError:
        return None
    return p.stdout if p.returncode == 0 else None


def eng(*argv):
    return subprocess.run([sys.executable, ENG] + list(argv), cwd=root, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                          errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))


def tmp():
    d = tempfile.mkdtemp(prefix="uscha-fw-")
    TMPS.append(d)
    return d


def write(path, body):
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(body)


def read(path):
    with io.open(path, "rb") as fh:
        return fh.read()


def spell(n):
    """The engine's own speller, loaded from the engine -- a test that re-typed the word list
    would pass while the engine spelled a different number."""
    spec = importlib.util.spec_from_file_location("ql_fw", os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod._spell(n)


def measure():
    d = tmp()
    facts_out = os.path.join(d, "SYSTEM-FACTS.json")
    made = eng("facts", "--out", facts_out)
    if made.returncode != 0:
        raise RuntimeError("facts --out failed: " + made.stdout)
    import json
    with io.open(facts_out, encoding="utf-8") as fh:
        facts = json.load(fh)
    version = facts["version"]
    nskills = facts["skills"]["count"]
    nsubs = facts["subcommands"]["count"]

    # --- AC-FW-01: a stale claim is rewritten and the implied --check then passes ------------
    # CRLF on purpose: the gated set mixes LF sources with CRLF-checked-out HTML, and a writer
    # that normalised line endings would turn a one-token fix into a whole-file diff.
    stale = os.path.join(d, "stale.md")
    body = ("uscha-kit v0.0.1 is the release." + CR + NL
            + "It ships seven skills and 3 subcommands." + CR + NL
            + "Prose that claims nothing at all." + CR + NL)
    write(stale, body)
    w = eng("facts", "--write", stale, "--out", facts_out)
    got = io.open(stale, encoding="utf-8", newline="").read()
    want = ("uscha-kit v" + version + " is the release." + CR + NL
            + "It ships " + spell(nskills) + " skills and " + str(nsubs) + " subcommands." + CR + NL
            + "Prose that claims nothing at all." + CR + NL)
    after = eng("facts", "--check", stale, "--out", facts_out)
    res["AC-FW-01"] = bool(w.returncode == 0 and got == want and after.returncode == 0
                           and "claim(s) rewritten" in w.stdout)
    why["AC-FW-01"] = "rc=%s recheck=%s got=%r" % (w.returncode, after.returncode, got)

    # --- AC-FW-02: a file with no claims is left byte-identical -----------------------------
    clean = os.path.join(d, "clean.md")
    write(clean, "No counts here, no version here, nothing to rewrite." + CR + NL)
    before_bytes = read(clean)
    w2 = eng("facts", "--write", clean, "--out", facts_out)
    res["AC-FW-02"] = bool(w2.returncode == 0 and read(clean) == before_bytes
                           and clean not in w2.stdout)
    why["AC-FW-02"] = "rc=%s identical=%s out=%r" % (
        w2.returncode, read(clean) == before_bytes, w2.stdout[-120:])

    # --- AC-FW-03: a SPELLED-OUT count is a claim; a wrong one is red -----------------------
    # This is the gap the paper review found: docs/paper/uscha-paper.tex said "nine agent skills"
    # and "53 subcommands" in one sentence, and a digits-only gate read half of it.
    spelled = os.path.join(d, "spelled.tex")
    wrong = spell(7 if nskills != 7 else 6)
    write(spelled, "A reference implementation (" + wrong + " agent skills)." + NL)
    red = eng("facts", "--check", spelled, "--out", facts_out)
    right = os.path.join(d, "right.tex")
    write(right, "A reference implementation (" + spell(nskills) + " agent skills)." + NL)
    green = eng("facts", "--check", right, "--out", facts_out)
    res["AC-FW-03"] = bool(red.returncode == 1 and "skills.count" in red.stdout
                           and wrong in red.stdout and green.returncode == 0)
    why["AC-FW-03"] = "red=%s green=%s out=%r" % (red.returncode, green.returncode,
                                                  red.stdout[-160:])

    # --- AC-FW-04: ONE gated list, and the writer reaches the CANONICAL side of it ---------
    # Parsed the way tools/release.py parses it, by importing release.py's own function -- a
    # second copy of that list here would be the very thing the single-list change removed.
    # The section split is the load-bearing part: `site/docs/*` was build output that
    # site/sync-docs.sh deletes and regenerates, so a rewrite that lands only there is undone by
    # the next deploy. Since 2.25.0 it is not committed and not listed (AC-FW-09/10 hold that);
    # a deployed path under it would still need its canonical twin in the list.
    spec = importlib.util.spec_from_file_location("uscha_release_for_t153",
                                                  os.path.join(root, "tools", "release.py"))
    rel = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rel)
    sections = rel.facts_gated_sections() or {"canonical": [], "deployed": []}
    gated = rel.facts_check_files() or []
    need = ("docs/paper/uscha-paper.tex", "docs/paper/uscha-paper.html")
    missing = [f for f in need if f not in gated]
    absent = [f for f in gated if not os.path.isfile(os.path.join(root, f))]
    # a deployed copy is written only because its source is written too
    orphans = [f for f in sections["deployed"]
               if f.startswith("site/docs/") and f[len("site/"):] not in sections["canonical"]]
    # and the written set IS the checked set: one list, no subset anywhere
    same = sorted(gated) == sorted(sections["canonical"] + sections["deployed"])
    res["AC-FW-04"] = bool(gated and sections["canonical"] and sections["deployed"]
                           and not missing and not absent and not orphans and same)
    why["AC-FW-04"] = "n=%d canon=%d dep=%d missing=%s absent=%s orphans=%s same=%s" % (
        len(gated), len(sections["canonical"]), len(sections["deployed"]),
        missing, absent, orphans, same)

    # --- AC-FW-05: a byte that is not UTF-8 is a NAMED skip, never a traceback -------------
    # --check reads the gated files with errors="replace" and would still report their claims;
    # --write must not, because writing a replaced byte back destroys data to fix a version
    # number. The file is named and left alone, the rest of the list is still written, and the
    # exit code says the claim set was not fully written (release.py refuses on it, I3).
    bad = os.path.join(d, "bad.md")
    with io.open(bad, "wb") as fh:
        fh.write(("uscha-kit v0.0.1 caf" + chr(10)).encode("utf-8").replace(
            b"caf", b"caf" + bytes(bytearray([0xE9]))))
    ok2 = os.path.join(d, "alongside.md")
    write(ok2, "uscha-kit v0.0.1 here." + NL)
    before_bad = read(bad)
    w5 = eng("facts", "--write", bad, ok2, "--out", facts_out)
    res["AC-FW-05"] = bool(
        w5.returncode == 2
        and "not valid UTF-8" in w5.stdout and "bad.md" in w5.stdout
        and "Traceback" not in w5.stdout
        and read(bad) == before_bad                      # not touched, not truncated
        and version in io.open(ok2, encoding="utf-8").read())   # the rest still written
    why["AC-FW-05"] = "rc=%s bytes-intact=%s out=%r" % (
        w5.returncode, read(bad) == before_bad, w5.stdout[-200:])

    # --- AC-FW-06: the Diamond headline is DERIVED, never typed ----------------------------
    # The homepage said 9/12 for nine releases after ADR-042 moved `transformer` to PARTIAL. The
    # fix is only worth anything if the number now comes from the bench's own recorded verdicts,
    # so this case doctors a COPY of DIAMOND-BENCH.md -- one row PASS -> FAIL -- inside a
    # throwaway kit and asserts the derived fact MOVES with it. A fact that stayed 8 there would
    # be a constant with a comment, which is what was replaced.
    live = json.loads(io.open(facts_out, encoding="utf-8").read())["diamond"]
    doc = os.path.join(root, "DIAMOND-BENCH.md")
    body_doc = io.open(doc, encoding="utf-8").read()
    rows = [ln for ln in body_doc.split(NL)
            if ln.startswith("|") and (" PASS " in ln or " PARTIAL " in ln)]
    n_pass = sum(1 for ln in rows if " PASS " in ln)
    n_part = sum(1 for ln in rows if " PARTIAL " in ln)

    def kit_tree(engine_src, bench_body):
        """A throwaway kit the facts derivation can locate itself in: VERSION beside an engine,
        and the bench report one level above it, exactly where the real repo puts it."""
        base = tmp()
        edir = os.path.join(base, "uscha-kit", ".claude", "skills", "uscha-devloop")
        os.makedirs(edir)
        write(os.path.join(base, "uscha-kit", "VERSION"), "uscha-kit 9.9.9" + NL)
        write(os.path.join(edir, "_qa_ledger_impl.py"), engine_src)
        shutil.copyfile(ENG, os.path.join(edir, "qa_ledger.py"))
        write(os.path.join(base, "DIAMOND-BENCH.md"), bench_body)
        return base, os.path.join(edir, "qa_ledger.py")

    def facts_json(engine_path, cwd):
        out = os.path.join(cwd, "f.json")
        subprocess.run([sys.executable, engine_path, "facts", "--out", out], cwd=cwd,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       encoding="utf-8", errors="replace",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        if not os.path.isfile(out):
            return out, None
        return out, json.loads(io.open(out, encoding="utf-8").read())

    here_src = io.open(os.path.join(os.path.dirname(ENG), "_qa_ledger_impl.py"), encoding="utf-8", newline="").read()
    first = rows[0]
    fake_root, fake_eng = kit_tree(
        here_src, body_doc.replace(first, first.replace(" PASS ", " FAIL ", 1), 1))
    _fk, fake_facts = facts_json(fake_eng, fake_root)
    doctored = (fake_facts or {}).get("diamond")
    res["AC-FW-06"] = bool(
        live and doctored
        # the live fact equals the report's own rows, counted independently here
        and live["pass"] == n_pass and live["partial"] == n_part and live["entries"] == len(rows)
        # and it MOVES when the recorded verdicts move: one row less PASS, one more FAIL
        and doctored["pass"] == n_pass - 1 and doctored["fail"] == 1
        and doctored["entries"] == live["entries"])
    why["AC-FW-06"] = "live=%r rows=(%d,%d,%d) doctored=%r" % (
        live, n_pass, n_part, len(rows), doctored)

    # --- AC-FW-07: the `<n>/12 archetypes` grammar, and what it must NOT touch --------------
    # The claim lives across markup on the homepage (`9<small>/12</small></div><div ...
    # >archetypes`), which is exactly why no gate saw it. The neighbours in this fixture are the
    # two sentences a wider recogniser DID catch when it was tried: the repo's own historical
    # "It was 9 of 12 until ..." and the paper's "nine archetypes PASS ... three PARTIAL".
    site = os.path.join(d, "page.html")
    stale_line = ('<div class="stat"><div class="v">9<small>/12</small></div>'
                  + '<div class="k">archetypes regenerate</div></div>')
    keep = ("It was 9 of 12 until ADR-042 moved transformer." + NL
            + "nine archetypes PASS (three oracle-green)," + NL
            + "implementations of the same system), three PARTIAL." + NL)
    write(site, stale_line + NL + keep)
    chk = eng("facts", "--check", site, "--out", facts_out)
    wr = eng("facts", "--write", site, "--out", facts_out)
    after_w = io.open(site, encoding="utf-8", newline="").read()
    want_line = stale_line.replace(">9<", ">%d<" % live["pass"])
    res["AC-FW-07"] = bool(
        chk.returncode == 1 and "diamond.pass" in chk.stdout and "page.html:1" in chk.stdout
        and "'9'" in chk.stdout.replace(chr(34), chr(39))
        and wr.returncode == 0 and after_w == want_line + NL + keep)
    why["AC-FW-07"] = "chk=%s wr=%s line=%r kept=%s" % (
        chk.returncode, wr.returncode, after_w.split(NL)[0][-70:],
        after_w.endswith(keep))

    # --- AC-FW-08: the RED PROBE -- the PREV_TAG engine cannot see that claim ---------------
    prev = git_show(FW_PREV_TAG + ":uscha-kit/skills/uscha-devloop/qa_ledger.py")
    if prev is None:
        res["AC-FW-08"] = None
        why["AC-FW-08"] = FW_PREV_TAG + " engine not reachable (no git, or a shallow clone)"
    else:
        # the same UNTOUCHED bench report and the same stale page, under the OLD engine: it
        # derives no Diamond fact at all and reads the 9/12 tile as prose, exit 0. That is the
        # nine releases of green this criterion exists to make impossible.
        prev_root, prev_eng = kit_tree(prev, body_doc)
        pf, prev_facts = facts_json(prev_eng, prev_root)
        stale2 = os.path.join(prev_root, "page-probe.html")
        write(stale2, stale_line + NL + keep)
        po = subprocess.run([sys.executable, prev_eng, "facts", "--check", stale2, "--out", pf],
                            cwd=prev_root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace",
                            env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        res["AC-FW-08"] = bool(prev_facts is not None and "diamond" not in prev_facts
                               and po.returncode == 0 and "diamond" not in po.stdout)
        why["AC-FW-08"] = "prev rc=%s keys=%s out=%r" % (
            po.returncode, sorted(prev_facts or {}), po.stdout[-140:])


try:
    measure()
finally:
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)

sidecar(kit, ".fw-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
