import io, json, os, sys
root, kit = sys.argv[1], sys.argv[2]
SITE = "https://uscha.dev"
manifests = {
    "package.json": ("homepage",),
    os.path.join("uscha-kit", ".claude-plugin", "plugin.json"): ("homepage",),
    os.path.join("uscha-kit", ".codex-plugin", "plugin.json"): ("homepage",),
}
bad = []
for rel, keys in manifests.items():
    d = json.load(io.open(os.path.join(root, rel), encoding="utf-8"))
    for k in keys:
        if d.get(k) != SITE:
            bad.append("%s:%s=%r" % (rel, k, d.get(k)))
mk = json.load(io.open(os.path.join(root, ".claude-plugin", "marketplace.json"), encoding="utf-8"))
if mk["plugins"][0].get("homepage") != SITE:
    bad.append("marketplace.json:homepage=%r" % mk["plugins"][0].get("homepage"))
# the READMEs a human actually lands on must name the site too
for rel in ("README.md", os.path.join("uscha-kit", "README.md")):
    if SITE not in io.open(os.path.join(root, rel), encoding="utf-8").read():
        bad.append("%s: no menciona %s" % (rel, SITE))
# Up to 2.30.0 the installer wrote a second Codex manifest, checked here too. Since 2.31.0 (ADR-088) it writes
# none (AC-SM-04, T194), so the shipped file above is the only one there is.
print("OK" if not bad else "BAD " + "; ".join(bad))
