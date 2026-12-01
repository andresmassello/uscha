import importlib.util, subprocess, sys, os
kit = sys.argv[1]
targets = [os.path.join(kit, "install-uscha.py"),
           os.path.join(kit, ".claude", "skills", "uscha-mirador", "mirador-render.py")]
bad = []
for path in targets:
    name = os.path.relpath(path, kit).replace("\\", "/")
    spec = importlib.util.spec_from_file_location("m_" + str(abs(hash(path))), path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    if not hasattr(mod, "_open_best_effort"):
        bad.append(name + ": sin _open_best_effort"); continue
    real_platform, real_popen, real_startfile = sys.platform, subprocess.Popen, getattr(os, "startfile", None)
    calls = []
    try:
        mod.subprocess.Popen = lambda argv, *a, **k: calls.append(list(argv))
        # 1) darwin must shell out to `open` -- the kit's ONLY mac-specific instruction
        sys.platform = "darwin"
        calls[:] = []; mod._open_best_effort("/tmp/x.html")
        if calls != [["open", "/tmp/x.html"]]:
            bad.append("%s: darwin no llamo a open (%r)" % (name, calls))
        # 2) other POSIX must NOT get the mac command
        sys.platform = "linux"
        calls[:] = []; mod._open_best_effort("/tmp/x.html")
        if calls != [["xdg-open", "/tmp/x.html"]]:
            bad.append("%s: linux no llamo a xdg-open (%r)" % (name, calls))
        # 3) a mac WITHOUT `open` reachable must not take the process down (headless/CI)
        sys.platform = "darwin"
        def boom(*a, **k): raise OSError("no such file: open")
        mod.subprocess.Popen = boom
        try:
            mod._open_best_effort("/tmp/x.html")
        except Exception as exc:
            bad.append("%s: darwin propago la excepcion (%s)" % (name, exc))
    finally:
        sys.platform = real_platform
        mod.subprocess.Popen = real_popen
print("OK" if not bad else "BAD " + " | ".join(bad[:4]))
