import json, sys
# 2.28.0 (ADR-073): the stand-in analyzers of T14/T16/T18/T27 -- each rewrites its fixture report in place (same bytes, new mtime: born
# under ADR-066), so `static-run` can write the record that GATES. The live config wins over the frozen copy: added after init.
cfg = json.load(open("uscha.config.json"))
decl = {"repo-c": ["reports/ruff.json", "reports/mypy.txt"], "repo-d": ["reports/eslint.json", "reports/tsc.txt"],
        "repo-e": ["reports/golangci.xml"], "repo-i": ["build/reports/detekt/detekt.xml"]}
for r in cfg["repos"]:
    if r["name"] in decl:
        r["static_commands"] = [[sys.executable, "../restamp.py"] + decl[r["name"]]]
json.dump(cfg, open("uscha.config.json", "w"), indent=2)
