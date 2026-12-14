import importlib.util, os, sys, shutil, tempfile, pathlib
# a block run alone makes its temp dirs in a root of its own, removed at exit (AC-TM-04); inside the suite this does nothing
_d = os.path.abspath(sys.argv[1])
while not os.path.isfile(os.path.join(_d, "tests", "_suite_tmp.py")) and _d != os.path.dirname(_d): _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, "tests")); import _suite_tmp; _suite_tmp.ensure_block_root()
spec = importlib.util.spec_from_file_location("iu", sys.argv[1])
iu = importlib.util.module_from_spec(spec); spec.loader.exec_module(iu)
home = pathlib.Path(tempfile.mkdtemp())
try:
    # since 2.31.0 (ADR-088) the skills land in ~/.agents/skills; what must survive a failed swap is the copy
    # that was there AND the plugin an earlier version staged
    skill, plugin = home / ".agents" / "skills" / "uscha-devloop", home / "plugins" / iu.PLUGIN_NAME
    for d in (skill, plugin):
        d.mkdir(parents=True)
        (d / "SENTINEL.txt").write_text("ORIGINAL")
    (plugin / "uscha-install.json").write_text('{"name": "uscha", "target": "codex", "version": "2.30.0"}')
    real = os.replace
    def failing(src, dst, *a, **k):
        # only the staged->installed swap fails (e.g. a Windows AV lock on the fresh stage
        # tree); the backup->installed restore must still succeed
        if pathlib.Path(dst) == skill and "staged" in str(src):
            raise PermissionError("simulated stage-swap failure")
        return real(src, dst, *a, **k)
    iu.os.replace = failing
    raised = False
    try:
        iu.install_skills_only("codex", home, "copy", False, [])
    except BaseException:
        raised = True
    finally:
        iu.os.replace = real
    ok = (raised and all((d / "SENTINEL.txt").exists() and (d / "SENTINEL.txt").read_text() == "ORIGINAL" for d in (skill, plugin))
          and not list(home.glob(".uscha-*")) and not list((home / "plugins").glob(".*")))
    sys.exit(0 if ok else 1)
finally:
    shutil.rmtree(home, ignore_errors=True)
