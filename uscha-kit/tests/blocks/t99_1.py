import importlib.util, json, os, sys, tempfile, pathlib
# a block run alone makes its temp dirs in a root of its own, removed at exit (AC-TM-04); inside the suite this does nothing
_d = os.path.abspath(sys.argv[1])
while not os.path.isfile(os.path.join(_d, "tests", "_suite_tmp.py")) and _d != os.path.dirname(_d): _d = os.path.dirname(_d)
sys.path.insert(0, os.path.join(_d, "tests")); import _suite_tmp; _suite_tmp.ensure_block_root()
spec = importlib.util.spec_from_file_location("iu", sys.argv[1])
iu = importlib.util.module_from_spec(spec); spec.loader.exec_module(iu)
d = tempfile.mkdtemp(); p = pathlib.Path(d) / "settings.json"
p.write_text(json.dumps({"hooks": {"PreToolUse": [
    {"matcher": "*", "hooks": [{"type": "command",
     "command": "/old/py3.11 /home/u/.claude/hooks/block-approved-writes.py"}]},
    # a QUOTED path (list2cmdline/shlex wrap a profile dir with a space) -- the prune must
    # still catch it despite the trailing quote (the substring, not suffix, match)
    {"matcher": "*", "hooks": [{"type": "command",
     "command": "\"C:/Users/John Doe/.claude/hooks/block-approved-writes.py\""}]},
    {"matcher": "*", "hooks": [{"type": "command", "command": "my-own-linter"}]},
]}}))
cur = "/new/py3 /home/u/.claude/hooks/block-approved-writes.py"
g = iu.prepared_settings(p, cur)["hooks"]["PreToolUse"]
ours = [h["command"] for grp in g for h in grp["hooks"] if "block-approved-writes.py" in h["command"]]
foreign = [h["command"] for grp in g for h in grp["hooks"] if "block-approved-writes.py" not in h["command"]]
# reinstall must be idempotent too: run it again on its own output
p.write_text(json.dumps({"hooks": {"PreToolUse": g}}))
g2 = iu.prepared_settings(p, cur)["hooks"]["PreToolUse"]
ours2 = [h["command"] for grp in g2 for h in grp["hooks"] if "block-approved-writes.py" in h["command"]]
import shutil; shutil.rmtree(d)
print("OK" if ours == [cur] and "my-own-linter" in foreign and ours2 == [cur] else
      "BAD ours=%s foreign=%s ours2=%s" % (ours, foreign, ours2))
