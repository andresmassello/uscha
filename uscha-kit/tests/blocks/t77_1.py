import os

_replace = os.replace
_failed = False


def fail_at_claude_marker(source, target):
    global _failed
    normalized = os.path.normcase(os.path.normpath(os.fspath(target)))
    marker_suffix = os.path.normcase(os.path.normpath(os.path.join(".claude", "uscha-install.json")))
    if not _failed and normalized.endswith(marker_suffix):
        _failed = True
        root = os.path.dirname(normalized)
        replaced = os.path.isfile(os.path.join(root, "skills", "uscha-discovery", "SKILL.md"))
        old_gone = not os.path.exists(os.path.join(root, "skills", "uscha-discovery", "sentinel.bin"))
        with open(os.environ["USCHA_FAULT_WITNESS"], "w", encoding="utf-8", newline="\n") as handle:
            handle.write("late\n" if replaced and old_gone else "too-early\n")
        raise OSError("deterministic late Claude marker failure")
    return _replace(source, target)


os.replace = fail_at_claude_marker
