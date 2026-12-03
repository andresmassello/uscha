import importlib.util, os, pathlib, shutil, sys, tempfile
# a block run alone makes its temp dirs in a root of its own, removed at exit (AC-TM-04); inside the suite this does nothing
_d = os.path.abspath(sys.argv[1])
while not os.path.isfile(os.path.join(_d, "tests", "_suite_tmp.py")) and _d != os.path.dirname(_d): _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, "tests")); import _suite_tmp; _suite_tmp.ensure_block_root()
render_path, tpl = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location("mr", render_path)
mr = importlib.util.module_from_spec(spec); spec.loader.exec_module(mr)
tmp = pathlib.Path(tempfile.mkdtemp())
eng = tmp / "eng.py"
eng.write_text('import sys; sys.stdout.write(\'{"readiness":{"score":22,"band":"NOT READY","title":"x"}}\')\n', encoding="utf-8")
opens = {"n": 0}
mr._open_best_effort = lambda p: opens.__setitem__("n", opens["n"] + 1)
_real_stdout = sys.stdout           # silence the renderer's chatter so only the verdict is captured
sys.stdout = open(os.devnull, "w")
def run(out, extra):
    sys.argv = ["mirador-render.py", "--engine", str(eng), "--ledger", str(tmp / "L.json"),
                "--template", tpl, "--out", str(out), "--sidecar", str(tmp / "none.jsonl")] + extra
    return mr.main()
m1 = tmp / "m1.html"
b = opens["n"]; run(m1, []); first = opens["n"] - b               # fresh file -> materialize -> open once
b = opens["n"]; run(m1, []); again = opens["n"] - b               # exists -> re-render, NO reopen (anti-spam)
b = opens["n"]; run(m1, ["--open"]); forced = opens["n"] - b      # --open forces a reopen (tab was closed)
b = opens["n"]; run(m1, ["--no-open", "--open"]); wins = opens["n"] - b  # --no-open beats --open
# --no-open must suppress on a GENUINELY FRESH file too -- on an existing one `pre_existed`
# alone would suppress, so that assertion could pass with the no_open check deleted.
m4 = tmp / "m4.html"
b = opens["n"]; run(m4, ["--no-open"]); noopen_fresh = opens["n"] - b
m2 = tmp / "m2.html"
b = opens["n"]; run(m2, ["--refresh", "30"]); liverefresh = opens["n"] - b  # open gated by EXISTENCE, not --refresh
default_refresh = 'http-equiv="refresh" content="10"' in m1.read_text(encoding="utf-8")
m3 = tmp / "m3.html"; run(m3, ["--refresh", "0", "--no-open"]); frozen = 'http-equiv="refresh"' not in m3.read_text(encoding="utf-8")
shutil.rmtree(tmp, ignore_errors=True)
sys.stdout = _real_stdout
print("OK" if (first == 1 and again == 0 and forced == 1 and wins == 0 and noopen_fresh == 0
               and liverefresh == 1 and default_refresh and frozen) else
      "BAD first=%s again=%s forced=%s wins=%s noopen_fresh=%s liverefresh=%s default_refresh=%s frozen=%s"
      % (first, again, forced, wins, noopen_fresh, liverefresh, default_refresh, frozen))
