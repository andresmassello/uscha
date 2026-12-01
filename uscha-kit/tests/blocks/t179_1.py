import hashlib, io, os, re, shutil, subprocess, sys, tempfile
kit = sys.argv[1]
sys.path.insert(0, os.path.join(kit, "tests"))
from _harness import sidecar
INSTALLER = os.path.join(kit, "install-uscha.py")
res, why = {}, {}
home = tempfile.mkdtemp(prefix="uscha-tp-home-")
ENV = dict(os.environ, HOME=home, USERPROFILE=home, PYTHONIOENCODING="utf-8")
for k in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"):
    ENV.pop(k, None)
REF = re.compile(r"templates/[A-Za-z0-9_.][A-Za-z0-9_./-]*[A-Za-z0-9_]")
try:
    inst = subprocess.run([sys.executable, INSTALLER, "install", "--target", "claude",
                           "--home", home], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, env=ENV)
    sk_root = os.path.join(home, ".claude", "skills")
    # --- AC-TP-01: every templates/... path an installed SKILL.md names exists in that skill
    missing, seen = [], 0
    for tree in (sk_root,):
        for name in sorted(os.listdir(tree)) if os.path.isdir(tree) else []:
            sk = os.path.join(tree, name, "SKILL.md")
            if not os.path.isfile(sk):
                continue
            for ref in sorted(set(REF.findall(io.open(sk, encoding="utf-8").read()))):
                seen += 1
                if not os.path.isfile(os.path.join(tree, name, *ref.split("/"))):
                    missing.append("%s/%s: %s" % (os.path.basename(os.path.dirname(tree)), name, ref))
    res["AC-TP-01"] = bool(inst.returncode == 0 and seen and not missing)
    why["AC-TP-01"] = "install=%s refs=%d missing=%r" % (inst.returncode, seen, missing[:6])
    # --- AC-TP-02: each copy a skill carries is byte-identical to the kit's canonical template
    drift, copies = [], 0
    canon_root = os.path.join(kit, "templates")
    for tree in (os.path.join(kit, ".claude", "skills"),):
        for name in sorted(os.listdir(tree)):
            tdir = os.path.join(tree, name, "templates")
            for dp, _dn, fns in os.walk(tdir):
                for fn in fns:
                    p = os.path.join(dp, fn)
                    rel = os.path.relpath(p, tdir)
                    cands = [os.path.join(canon_root, rel), os.path.join(canon_root, "docs", "adr", fn),
                             os.path.join(canon_root, "scripts", fn)]
                    canon = next((c for c in cands if os.path.isfile(c)), None)
                    copies += 1
                    if canon is None or io.open(p, "rb").read() != io.open(canon, "rb").read():
                        drift.append("%s/%s" % (name, rel.replace(os.sep, "/")))
    res["AC-TP-02"] = bool(copies >= 4 and not drift)
    why["AC-TP-02"] = "copies=%d drift=%r" % (copies, drift[:6])
    # --- AC-TP-03: doctor's hint for a declared-but-absent rubric names a file that exists
    proj = tempfile.mkdtemp(prefix="uscha-tp-proj-")
    io.open(os.path.join(proj, "uscha.config.json"), "w", encoding="utf-8").write(
        '{"project": "p", "defaults": {"rubric": {"file": "RUBRIC.md"}}, "repos": []}\n')
    eng = os.path.join(sk_root, "uscha-devloop", "qa_ledger.py")
    doc = subprocess.run([sys.executable, eng, "doctor"], cwd=proj, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, env=ENV)
    shutil.rmtree(proj, ignore_errors=True)
    hint = [ln for ln in doc.stdout.splitlines() if "RUBRIC.md" in ln and "create it from" in ln]
    paths = re.findall(r"from (\S+RUBRIC\.md)", " ".join(hint))
    res["AC-TP-03"] = bool(paths and all(os.path.isfile(p) for p in paths))
    why["AC-TP-03"] = "hint=%r" % (hint[:2] or doc.stdout[-200:])
finally:
    shutil.rmtree(home, ignore_errors=True)

sidecar(kit, ".tp-cases.json", res)
bad = [k for k, v in res.items() if v is False]
print(("OK %d cases" % len(res)) if not bad
      else "BAD " + ",".join(sorted(bad)) + " | "
           + " ; ".join(k + ": " + why[k] for k in sorted(bad)))
