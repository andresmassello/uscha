import importlib.util, sys
spec = importlib.util.spec_from_file_location("iu", sys.argv[1])
iu = importlib.util.module_from_spec(spec); spec.loader.exec_module(iu)
# settings as INSTALL wrote them: command references the hook via interpreter A
settings = {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command",
    "command": "C:/py-A/python.exe C:/Users/u/.claude/hooks/block-approved-writes.py"}]}]}}
# doctor recomputes hook_command under interpreter B (different absolute path) -- same script
doctor_cmd = "C:/py-B/python.exe C:/Users/u/.claude/hooks/block-approved-writes.py"
mismatch_ok = iu.hook_registered(settings, doctor_cmd) is True
# a DIFFERENT script must NOT be treated as our hook (no false positive)
foreign = {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command",
    "command": "python /home/u/.claude/hooks/some-other-linter.py"}]}]}}
foreign_ok = iu.hook_registered(foreign, doctor_cmd) is False
# path-anchored: a SUFFIX-collision script and a bare mention in a -c snippet must NOT match --
# the match anchors on a path separator before HOOK_NAME, else golden_guard could read enforced
# off a foreign or spoofed entry.
suffix = {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command",
    "command": "python /home/u/.claude/hooks/not-block-approved-writes.py"}]}]}}
mention = {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command",
    "command": "python -c \"print('block-approved-writes.py')\""}]}]}}
anchor_ok = (iu.hook_registered(suffix, doctor_cmd) is False
             and iu.hook_registered(mention, doctor_cmd) is False)
# a None command in a group must be skipped, not crash
noneish = {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": None}]}]}}
none_ok = iu.hook_registered(noneish, doctor_cmd) is False
# empty settings -> not registered
empty_ok = iu.hook_registered({}, doctor_cmd) is False
print("OK" if mismatch_ok and foreign_ok and anchor_ok and none_ok and empty_ok else
      "BAD mismatch=%s foreign=%s anchor=%s none=%s empty=%s"
      % (mismatch_ok, foreign_ok, anchor_ok, none_ok, empty_ok))
