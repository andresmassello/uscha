import importlib.util, io, json, os, sys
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
# The Codex manifest that actually lands on disk is GENERATED, not copied -- checking only the
# repo file let the installed one keep pointing at GitHub for a whole release (kit 1.53.0).
# Assert the generator too, or this check measures the wrong artifact.
spec = importlib.util.spec_from_file_location("iu", os.path.join(kit, "install-uscha.py"))
iu = importlib.util.module_from_spec(spec); spec.loader.exec_module(iu)
if iu.plugin_manifest().get("homepage") != SITE:
    bad.append("plugin_manifest() GENERADO: homepage=%r" % iu.plugin_manifest().get("homepage"))
print("OK" if not bad else "BAD " + "; ".join(bad))
