import hashlib, importlib.util, io, json, os, shutil, subprocess, sys, tempfile
kit, root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import bench_cached, sidecar, run_engine
ENG = os.path.join(kit, ".claude", "skills", "uscha-devloop", "qa_ledger.py")
BENCH = os.path.join(kit, "tests", "fixtures", "diamond-bench")
MANIFEST = os.path.join(BENCH, "CODEX-ARM-RUN.json")
ARM = os.path.join(root, "tools", "bench-compile-codex.py")
ENTRIES = ("crud-store", "guard", "ledger-lite", "parser", "protocol-adapter", "rate-limiter",
           "rest-handler", "scheduler", "state-machine", "transformer", "ui-render", "worker")
R2_ENTRIES = tuple(e for e in ENTRIES if e not in ("ledger-lite", "rate-limiter"))
res, why, TMPS = {}, {}, []


run = lambda *a: run_engine(ENG, None, *a)


def read_json(p):
    with io.open(p, encoding="utf-8-sig") as fh:
        return json.load(fh)


def comp(entry, sub="c-codex"):
    return read_json(os.path.join(BENCH, entry, sub, "COMPILATION.json"))


def arm_module():
    """The dispatcher, imported. It lives at the REPO root, not inside the kit, so an extracted
    kit tarball does not carry it -- absence is UNMEASURED (None), never a silent pass."""
    if not os.path.isfile(ARM):
        return None
    try:
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("bench_compile_codex_t157", ARM)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


# Wrapped in measure()/try/finally (the T151-T152 idiom): AC-XV-04 builds temp trees, and a
# case that raises before the cleanup would leave uscha-xv-* dirs behind on every red run.
def measure():
    # --- AC-XV-01: the fourth arm is a compilation like any other -----------------------------
    # Every c-codex validates against its entry's PINNED IR, its unresolved_intent is verbatim
    # (non-empty, bounded), the twelve are pairwise distinct, and every ir_region names a real IR
    # node. That last clause is new in ADR-042 and it is not cosmetic: compile-ingest
    # content-addresses a UINT on (ir_region + decision), so a compiler that invents its own region
    # slugs makes two arms reporting the SAME intent gap two different gaps forever.
    p1 = []
    fps = []
    for e in ENTRIES:
        cj = os.path.join(BENCH, e, "c-codex", "COMPILATION.json")
        if not os.path.isfile(cj):
            p1.append("%s: no c-codex" % e)
            continue
        if run("compile-validate", "--ir", os.path.join(BENCH, e, "IR.json"),
               "--compilation", cj).returncode != 0:
            p1.append("%s: compile-validate refused" % e)
        c = read_json(cj)
        ui = c.get("unresolved_intent") or []
        if not (2 <= len(ui) <= 6):
            p1.append("%s: unresolved_intent is %d entries" % (e, len(ui)))
        ids = set(n["id"] for n in read_json(os.path.join(BENCH, e, "IR.json")).get("nodes") or [])
        stray = sorted(set(u.get("ir_region") for u in ui) - ids)
        if stray:
            p1.append("%s: ir_region not an IR node: %s" % (e, stray[:3]))
        fps.append(json.dumps(ui, sort_keys=True))
    if len(set(fps)) != len(ENTRIES):
        p1.append("the 12 unresolved_intent sets are not pairwise distinct (%d distinct)"
                  % len(set(fps)))
    res["AC-XV-01"] = not p1
    why["AC-XV-01"] = "; ".join(p1[:4]) or "12 compilations valid, ir_region always an IR node"

    # --- AC-XV-02: no oracle reached the arm, on either side of the dispatch -------------------
    # The INPUT half is proven by re-derivation, not by trust: the committed manifest carries a
    # sha256 per prompt, and this re-renders all twelve from the same slot table and the same
    # canonical package and compares. A prompt that had ever carried an oracle value would have to
    # carry it again to match. The OUTPUT half re-runs the dispatcher's own leak audit over every
    # compiled source. Without the dispatcher this is UNMEASURED, never a pass.
    mod = arm_module()
    if mod is None or not os.path.isfile(MANIFEST):
        res["AC-XV-02"] = None
        why["AC-XV-02"] = "tools/bench-compile-codex.py or CODEX-ARM-RUN.json not present"
    else:
        man = read_json(MANIFEST)
        slots = json.loads(io.open(mod.SLOTS, encoding="utf-8-sig").read())["entries"]
        p2 = []
        for e in ENTRIES:
            want = (man.get("entries") or {}).get(e, {}).get("prompt_sha256")
            prompt, canon = mod.render_prompt(BENCH, e, slots[e], man.get("write_mode") or "return")
            got = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
            if want != got:
                p2.append("%s: prompt sha %s re-renders as %s" % (e, str(want)[:12], got[:12]))
            strings = mod.oracle_strings(BENCH, e)
            if not strings:
                p2.append("%s: the oracle yielded no distinctive strings -- the audit measures "
                          "nothing" % e)
            if mod.leaks(prompt, canon, strings):
                p2.append("%s: oracle strings in the PROMPT" % e)
            for sub in ("c-codex",) + (("r2/c-codex",) if e in R2_ENTRIES else ()):
                d = os.path.join(BENCH, e, sub.replace("/", os.sep))
                body = "".join(io.open(os.path.join(d, u["unit"].replace("/", os.sep)),
                                       encoding="utf-8-sig").read()
                               for u in comp(e, sub.replace("/", os.sep))["source"])
                if mod.leaks(body, canon, strings):
                    p2.append("%s/%s: oracle strings in the SOURCE" % (e, sub))
        res["AC-XV-02"] = not p2
        why["AC-XV-02"] = "; ".join(p2[:4]) or "12 prompt hashes re-derived, 22 sources leak-free"

    # --- AC-XV-03: the bench reports the fourth arm, and the verdicts are as MEASURED ----------
    # The model map is pinned here as well as in AC-DB-04 on purpose: this is the block that would
    # notice if the arm silently stopped being discovered, and a four-letter map is the cheapest
    # evidence that it is still there. transformer is the one verdict the arm moved.
    d0 = bench_cached("bench")
    byarch = {r["archetype"]: r for r in d0.get("raw", [])}
    WANT_VERDICT = {"crud-store": "PASS", "guard": "PARTIAL", "ledger-lite": "PASS",
                    "parser": "PASS", "protocol-adapter": "PASS", "rate-limiter": "PASS",
                    "rest-handler": "PARTIAL", "scheduler": "PARTIAL", "state-machine": "PASS",
                    "transformer": "PARTIAL", "ui-render": "PASS", "worker": "PASS"}
    # per-entry codex pass counts, read off the committed fixture. The two the arm WINS
    # (rest-handler 15/15, scheduler 30/30) and the one it loses (transformer 13/14) are the
    # result; pinning them is what makes a later drift a red instead of a shrug.
    WANT_CODEX = {"crud-store": (12, 12), "guard": (20, 23), "ledger-lite": (24, 24),
                  "parser": (21, 21), "protocol-adapter": (15, 15), "rate-limiter": (25, 25),
                  "rest-handler": (15, 15), "scheduler": (30, 30), "state-machine": (12, 12),
                  "transformer": (13, 14), "ui-render": (13, 13), "worker": (12, 12)}
    p3 = []
    if d0.get("model_map") != {"codex": "M1", "haiku": "M2", "opus": "M3", "sonnet": "M4"}:
        p3.append("model map is %s" % json.dumps(d0.get("model_map"), sort_keys=True))
    for e in ENTRIES:
        rec = byarch.get(e) or {}
        cx = next((c for c in rec.get("compilations") or [] if c.get("model") == "codex"), None)
        if cx is None:
            p3.append("%s: the bench does not report a codex compilation" % e)
            continue
        if (cx["oracle"]["passed"], cx["oracle"]["total"]) != WANT_CODEX[e]:
            p3.append("%s: codex %d/%d, pinned %d/%d"
                      % (e, cx["oracle"]["passed"], cx["oracle"]["total"], *WANT_CODEX[e]))
        if rec.get("verdict") != WANT_VERDICT[e]:
            p3.append("%s: verdict %s, pinned %s" % (e, rec.get("verdict"), WANT_VERDICT[e]))
        if (rec.get("variance") or {}).get("all_distinct") is not True:
            p3.append("%s: the four compilations are not all distinct" % e)
    res["AC-XV-03"] = not p3
    why["AC-XV-03"] = "; ".join(p3[:4]) or "12 entries carry a codex arm, verdicts as measured"

    # --- AC-XV-04: a compilation that does not validate is a NAMED refusal ---------------------
    # The behaviour that decides whether this whole arm is evidence or decoration. Measured on the
    # real function against a TEMP target root, with a real corrupted fixture -- one source sha256
    # rewritten, which is exactly what a tampered or mis-staged unit looks like to the engine --
    # and never by dispatching anything. Both directions are asserted: the intact copy promotes,
    # the corrupted one lands in x-codex-REFUSED, names the exit code, and leaves NO c-codex
    # behind for the bench to discover.
    if mod is None:
        res["AC-XV-04"] = None
        why["AC-XV-04"] = "tools/bench-compile-codex.py not present"
    else:
        p4 = []
        ir = os.path.join(BENCH, "guard", "IR.json")
        for corrupt in (False, True):
            w = tempfile.mkdtemp(prefix="uscha-xv-")
            TMPS.append(w)
            staged = os.path.join(w, "staged")
            shutil.copytree(os.path.join(BENCH, "guard", "c-codex"), staged)
            if corrupt:
                cp = os.path.join(staged, "COMPILATION.json")
                c = read_json(cp)
                c["source"][0]["sha256"] = "0" * 64
                io.open(cp, "w", encoding="utf-8", newline="\n").write(
                    json.dumps(c, indent=2, ensure_ascii=False) + "\n")
            troot = os.path.join(w, "target")
            os.makedirs(troot)
            status, dest, reason, vexit, _out = mod.validate_and_place(
                ir, staged, troot, "guard", False, [])
            promoted = os.path.isdir(os.path.join(troot, "guard", "c-codex"))
            refused = os.path.isdir(os.path.join(troot, "guard", "x-codex-REFUSED"))
            if corrupt:
                if not (status == "REFUSED" and refused and not promoted and vexit == 2
                        and reason and "compile-validate" in reason
                        and os.path.isfile(os.path.join(dest, "VALIDATE-STDERR.txt"))):
                    p4.append("corrupted: status=%s promoted=%s refused=%s exit=%s reason=%r"
                              % (status, promoted, refused, vexit, reason))
            else:
                if not (status == "PROMOTED" and promoted and not refused and vexit == 0
                        and reason is None):
                    p4.append("intact: status=%s promoted=%s refused=%s exit=%s"
                              % (status, promoted, refused, vexit))
        # and the committed run record agrees that nothing was refused for real
        if os.path.isfile(MANIFEST):
            t = (read_json(MANIFEST).get("totals") or {})
            if t.get("refused") != 0 or t.get("promoted_round1") != 12 \
                    or t.get("promoted_round2") != 10:
                p4.append("manifest totals %s" % json.dumps(t, sort_keys=True))
        res["AC-XV-04"] = not p4
        why["AC-XV-04"] = "; ".join(p4[:3]) or "refusal named, promotion clean, 0 refused on record"

    # --- AC-XV-05: the arm has its own noise floor --------------------------------------------
    # A second blind dispatch of the SAME model on the SAME package, for the ten entries that
    # already carried an r2/. Two entries left NOISE for NOISY, both because the fourth compiler
    # widened the inter-compiler spread more than it raised the intra floor -- pinned before and
    # after, because a class that moves back is a finding, not a flake. The arm's own reruns are
    # behaviour-stable everywhere, which is what makes the transformer failure a READING of the
    # canonical package rather than a sampling accident.
    r2d = bench_cached("r2")
    r2by = {r["archetype"]: r for r in r2d.get("raw", [])}
    WANT_CLASS = {"crud-store": "NOISY", "guard": "NOISY", "parser": "NOISY",
                  "protocol-adapter": "SIGNAL", "rest-handler": "NOISY", "scheduler": "NOISE",
                  "state-machine": "NOISY", "transformer": "NOISY", "ui-render": "NOISY",
                  "worker": "NOISE"}
    MOVED = {"parser": ("NOISE", "NOISY"), "state-machine": ("NOISE", "NOISY")}
    p5 = []
    for e in R2_ENTRIES:
        rec = r2by.get(e) or {}
        cx = next((m for m in rec.get("models") or [] if m.get("dir") == "c-codex"), None)
        if cx is None or cx.get("r2") == "absent":
            p5.append("%s: no codex intra measured" % e)
            continue
        if not isinstance(cx.get("intra_distance"), float):
            p5.append("%s: codex intra_distance is not a number" % e)
        if cx.get("behaviour_stable") is not True:
            p5.append("%s: the codex reruns disagree on an oracle case" % e)
        if cx.get("run2_compile_valid") is not True:
            p5.append("%s: the codex second run does not compile-validate" % e)
        if rec.get("class") != WANT_CLASS[e]:
            p5.append("%s: class %s, pinned %s" % (e, rec.get("class"), WANT_CLASS[e]))
    for e, (before, after) in MOVED.items():
        if WANT_CLASS[e] != after or before == after:
            p5.append("%s: the recorded move %s -> %s disagrees with the pin" % (e, before, after))
    for e in ("ledger-lite", "rate-limiter"):
        if (r2by.get(e) or {}).get("has_r2") is not False:
            p5.append("%s: has_r2 is not False -- these two carry no r2 for ANY compiler, and a "
                      "codex-only second run there would report one model's rerun against four "
                      "models' spread under the same column as the ten" % e)
    res["AC-XV-05"] = not p5
    why["AC-XV-05"] = "; ".join(p5[:4]) or "10 codex intras, classes pinned, 2 moved out of NOISE"

    # --- AC-XV-06: the backend is on the record, in the compilation itself ---------------------
    # A cross-vendor claim that does not say WHICH vendor, WHICH cli, WHICH model and under WHICH
    # sandbox is a narrated claim. shell_commands_executed == 0 is the load-bearing one: it is what
    # makes the write-mode deviation harmless to the comparison, because an arm that ran no command
    # is not exercising a capability the Claude arms never had.
    WANT_BACKEND = {"vendor": "openai", "cli": "codex-cli 0.142.5", "model_slug": "gpt-5.5",
                    "reasoning_effort": "high", "sandbox": "workspace-write",
                    "write_mode": "return"}
    p6 = []
    for e in ENTRIES:
        for sub in ("c-codex",) + (("r2/c-codex",) if e in R2_ENTRIES else ()):
            b = ((comp(e, sub.replace("/", os.sep)).get("compilation_report") or {})
                 .get("backend") or {})
            for k, v in WANT_BACKEND.items():
                if b.get(k) != v:
                    p6.append("%s/%s: backend.%s is %r" % (e, sub, k, b.get(k)))
            if b.get("shell_commands_executed") != 0:
                p6.append("%s/%s: ran %s shell command(s)" % (e, sub,
                                                              b.get("shell_commands_executed")))
            if b.get("files_read_outside_workspace"):
                p6.append("%s/%s: read outside the workspace" % (e, sub))
            if not b.get("approval"):
                p6.append("%s/%s: no approval posture recorded" % (e, sub))
    res["AC-XV-06"] = not p6
    why["AC-XV-06"] = "; ".join(p6[:4]) or "22 compilations carry the full backend record"

    # --- AC-XV-07: the published claim says what the fixture backs, and no more ----------------
    # The other half of this is tools/narrated-claims.txt, where the retired phrases are listed and
    # T154 asserts their ABSENCE. Here the replacement is asserted PRESENT, in both languages,
    # because a claim deleted from one page and rewritten on the other is the exact drift repo
    # rule 3 exists to catch. The paper is deliberately NOT in this list: it is revised in its own
    # round, and asserting a phrase into a document nobody has rewritten yet would be the same
    # narrated claim in the other direction.
    CLAIMS = (
        ("README.md", "four blind compilers across two vendors"),
        ("site/diamond/index.html", "four blind compilers across two vendors"),
        ("site/es/diamond/index.html", "cuatro compiladores ciegos de dos vendors"),
        ("site/llms.txt", "four blind compilers across two vendors"),
        ("site/how/index.html", "four blind compilers, two vendors"),
        ("site/es/how/index.html", "cuatro compiladores ciegos, dos vendors"),
    )
    p7 = []
    for rel, phrase in CLAIMS:
        p = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.isfile(p):
            p7.append("%s: missing" % rel)
            continue
        body = io.open(p, encoding="utf-8", errors="replace").read()
        if phrase not in body:
            p7.append("%s does not carry the measured claim %r" % (rel, phrase[:44]))
    # and the retirement is registered where the absence gate can see it
    ncl = os.path.join(root, "tools", "narrated-claims.txt")
    if os.path.isfile(ncl):
        reg = io.open(ncl, encoding="utf-8", errors="replace").read()
        for needle in ("cross-vendor is not yet measured", "cross-vendor not yet measured",
                       "cross-vendor no est"):
            if needle not in reg:
                p7.append("tools/narrated-claims.txt does not retire %r" % needle)
    else:
        p7.append("tools/narrated-claims.txt missing")
    res["AC-XV-07"] = not p7
    why["AC-XV-07"] = "; ".join(p7[:4]) or "6 pages carry the measured claim; 3 phrases retired"

try:
    measure()
finally:
    # every uscha-xv-* temp tree goes even if a case raised
    for _t in TMPS:
        shutil.rmtree(_t, ignore_errors=True)
sidecar(kit, ".xv-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
