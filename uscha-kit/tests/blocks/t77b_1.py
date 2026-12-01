import importlib.util, os, sys, shutil, tempfile, pathlib
spec = importlib.util.spec_from_file_location("iu", sys.argv[1])
iu = importlib.util.module_from_spec(spec); spec.loader.exec_module(iu)
home = pathlib.Path(tempfile.mkdtemp())
try:
    plugin = home / "plugins" / iu.PLUGIN_NAME
    plugin.mkdir(parents=True)
    (plugin / "SENTINEL.txt").write_text("ORIGINAL")
    real = os.replace
    def failing(src, dst, *a, **k):
        # only the stage->plugin swap fails (e.g. a Windows AV lock on the fresh stage
        # tree); the backup->plugin restore must still succeed
        if pathlib.Path(dst) == plugin and "staging" in str(src):
            raise PermissionError("simulated stage-swap failure")
        return real(src, dst, *a, **k)
    iu.os.replace = failing
    raised = False
    try:
        iu.install_codex(home, "copy", False, [])
    except BaseException:
        raised = True
    finally:
        iu.os.replace = real
    s = plugin / "SENTINEL.txt"
    ok = (raised and s.exists() and s.read_text() == "ORIGINAL"
          and not list((home / "plugins").glob(".*backup*")))
    sys.exit(0 if ok else 1)
finally:
    shutil.rmtree(home, ignore_errors=True)
