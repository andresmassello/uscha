#!/usr/bin/env python3
"""Universal Uscha machine installer (stdlib only, safe with --home/--dry-run)."""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import re
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

KIT_ROOT = Path(__file__).resolve().parent
PLUGIN_NAME = "uscha"
SKILLS = ["uscha-discovery", "uscha-adr-refine", "uscha-reverse-discovery", "uscha-characterize",
          "uscha-devloop", "uscha-sysdoc", "uscha-rubric", "uscha-mirador",
          "uscha-status", "uscha-exec-deck"]
# Agent-Skills targets: harness-neutral, SKILLS-ONLY installs. Each agent reads the 10 uscha-*
# skill directories from its own root -- no plugin manifest, no settings.json, no hook. They all
# share one transactional installer and one doctor branch, so a sixth costs a table row (kit
# 1.53.0). Roots are the directories each agent documents for the Agent Skills standard.
SKILL_ROOTS = {
    "pi":      (".agents", "skills"),    # Earendil pi
    "cursor":  (".cursor", "skills"),    # Cursor
    "copilot": (".copilot", "skills"),   # VS Code / GitHub Copilot
    "gemini":  (".gemini", "skills"),    # Gemini CLI
    "cline":   (".cline", "skills"),     # Cline
}
TARGETS = ("codex", "claude") + tuple(SKILL_ROOTS)
HOOK_NAME = "block-approved-writes.py"
# ADR-058 (2.12.0): the second PreToolUse guard -- a pull request stays a DRAFT while the uscha
# gate is red. Installed, registered, reported (`pr_guard`) and removed exactly like HOOK_NAME.
PR_HOOK_NAME = "guard-pr-gate.py"
# ADR-069 (2.23.0): the method guard's turn-close hook, registered under the `Stop` event (the other two are
# PreToolUse). The PreToolUse guard that keeps the agent from confirming its own exit lives in PR_HOOK_NAME.
STOP_HOOK_NAME = "stop-method-guard.py"
HOOK_NAMES = (HOOK_NAME, PR_HOOK_NAME, STOP_HOOK_NAME)
HOOK_EVENTS = {HOOK_NAME: "PreToolUse", PR_HOOK_NAME: "PreToolUse", STOP_HOOK_NAME: "Stop"}
# The July PowerShell form of the INV-GOLDEN-01 hook (removed from the kit in 1.50.2). A machine that
# installed it and then the .py registers BOTH, so every tool call runs two guards. Install retires the
# registration, doctor warns while one is left.
LEGACY_HOOK_NAME = "block-approved-writes" + chr(46) + "ps1"
# The kit's version, copied beside the installed skills so an INSTALLED engine can date them
# (ADR-045). The name is NAMESPACED (2.2.0, fresh review): until this release the copy was
# called `VERSION`, a bare shared name written into directories the kit does not own --
# `~/.claude/skills/`, `~/.cursor/skills/` -- where an install would overwrite whatever else
# lived under it and an uninstall would delete it. An installer owns the files it creates and
# nothing else, and the only way to guarantee that is to claim a name nobody else would pick.
KIT_VERSION_COPY = ".uscha-kit-VERSION"


class InstallError(Exception):
    pass


def source_version():
    return (KIT_ROOT / "VERSION").read_text(encoding="utf-8").strip().split()[-1]


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def abs_path(value):
    """An absolute, resolved Path for a user-supplied path that may not exist yet. On Windows with
    Python < 3.10 `Path.resolve()` returns a missing path RELATIVE (CPython bug), and a relative
    hook path written to settings.json is dead once the host runs it from another directory;
    `os.path.abspath` is absolute on every version."""
    return Path(os.path.abspath(os.path.expanduser(str(value)))).resolve()


def home_path(args):
    return abs_path(args.home) if args.home else Path.home().resolve()


def selected_targets(value):
    # `all` = every target in TARGETS, so a new Agent-Skills row is picked up automatically;
    # `both` stays a LEGACY alias for codex+claude so existing scripts/users keep their exact
    # prior behavior -- it deliberately does NOT grow as targets are added.
    return {"all": list(TARGETS), "both": ["codex", "claude"]}.get(value, [value])


def load_json(path, label):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InstallError("[install-uscha] invalid %s: %s" % (label, path)) from exc


def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".%s." % path.name, suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def atomic_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".%s." % path.name, suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def remove_path(path):
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def link_dir(src, dst):
    if os.name == "nt":
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(src)], text=True, capture_output=True)
        if result.returncode:
            raise InstallError("[install-uscha] cannot create junction %s -> %s" % (dst, src))
    else:
        os.symlink(src, dst, target_is_directory=True)


def copy_skill(src, dst, mode):
    if mode == "copy":
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    else:
        link_dir(src, dst)


def source_skills():
    root = KIT_ROOT / ".claude" / "skills"
    missing = [skill for skill in SKILLS if not (root / skill / "SKILL.md").is_file()]
    if missing:
        raise InstallError("[install-uscha] source skills missing: %s" % ", ".join(missing))
    for name in HOOK_NAMES:
        if not (KIT_ROOT / "hooks" / name).is_file():
            raise InstallError("[install-uscha] source hook missing: %s" % name)
    return root


def plugin_manifest():
    """The manifest that lands on disk is the SHIPPED `.codex-plugin/plugin.json`, read, not a second copy
    that drifts (2.20.2: the copy's longDescription had lost the status skill). Declared override: `version`
    comes from VERSION, the file the six version surfaces are checked against; `skills` points at the staged
    layout (`./skills/`), because the shipped manifest points at the canonical tree (`./.claude/skills/`)."""
    data = json.loads((KIT_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
    data["version"] = source_version()
    data["skills"] = "./skills/"
    return data


def marker(target, install_root, mode):
    return {"name": PLUGIN_NAME, "target": target, "version": source_version(), "mode": mode,
            "installed_at": now_iso(), "source": str(KIT_ROOT), "install_root": str(install_root)}


def marketplace_entry():
    return {"name": PLUGIN_NAME, "source": {"source": "local", "path": "./plugins/uscha"},
            "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"}, "category": "Productivity"}


def valid_marketplace_source(source):
    if not isinstance(source, dict) or source.get("source") != "local":
        return False
    path = source.get("path")
    if not isinstance(path, str) or not path or not path.startswith("./"):
        return False
    return not any(part in ("", ".", "..") for part in path[2:].split("/"))


def valid_marketplace_plugin(plugin):
    if not isinstance(plugin, dict) or not isinstance(plugin.get("name"), str) or not plugin["name"].strip():
        return False
    policy = plugin.get("policy")
    if (not isinstance(policy, dict)
            or policy.get("installation") not in {"AVAILABLE", "INSTALLED_BY_DEFAULT", "NOT_AVAILABLE"}
            or policy.get("authentication") not in {"ON_INSTALL", "ON_USE"}):
        return False
    return (valid_marketplace_source(plugin.get("source"))
            and isinstance(plugin.get("category"), str) and bool(plugin["category"].strip()))


def valid_marketplace(data):
    interface = data.get("interface") if isinstance(data, dict) else None
    interface_ok = ("interface" not in data or isinstance(interface, dict)) if isinstance(data, dict) else False
    if interface_ok and isinstance(interface, dict) and "displayName" in interface:
        interface_ok = isinstance(interface["displayName"], str) and bool(interface["displayName"].strip())
    return (isinstance(data, dict) and isinstance(data.get("name"), str) and bool(data["name"].strip())
            and interface_ok and isinstance(data.get("plugins"), list)
            and all(valid_marketplace_plugin(plugin) for plugin in data["plugins"]))


def prepared_marketplace(path):
    data = {"name": "personal", "interface": {"displayName": "Personal"}, "plugins": []}
    if path.exists():
        data = load_json(path, "marketplace.json")
    if not valid_marketplace(data):
        raise InstallError("[install-uscha] marketplace.json has no supported required shape: %s" % path)
    entry = marketplace_entry()
    plugins = list(data["plugins"])
    index = next((i for i, plugin in enumerate(plugins) if plugin["name"] == PLUGIN_NAME), None)
    if index is None:
        plugins.append(entry)
    else:
        plugins[index] = entry
    result = dict(data)
    result["plugins"] = plugins
    return result


def format_hook_command(parts, windows):
    # Claude Code runs a command hook through bash on EVERY platform, Git Bash on Windows. The
    # old Windows form (subprocess.list2cmdline) kept backslashes, which bash strips:
    # `C:\Python\python.exe` became `C:Pythonpython.exe`, exit 127, and the guard never ran.
    # Forward slashes plus POSIX quoting survive bash, and a path with spaces stays one word.
    if windows:
        parts = [PureWindowsPath(part).as_posix() for part in parts]
    return " ".join(shlex.quote(part) for part in parts)


def hook_command(hook):
    return format_hook_command([sys.executable, str(hook)], os.name == "nt")


def find_git_bash():
    """Locate the bash that hosts run hooks through on Windows (Git Bash). Never the WSL launcher
    in System32, which would run the command in another filesystem."""
    candidates = [os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")]
    for var in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        if os.environ.get(var):
            candidates.append(str(Path(os.environ[var]) / "Git" / "bin" / "bash.exe"))
    if os.environ.get("LOCALAPPDATA"):
        candidates.append(str(Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Git" / "bin" / "bash.exe"))
    git = shutil.which("git")
    if git:
        candidates.append(str(Path(git).resolve().parent.parent / "bin" / "bash.exe"))
    found = shutil.which("bash")
    if found and not {"system32", "windowsapps"} & set(found.lower().replace("\\", "/").split("/")):
        candidates.append(found)
    return next((c for c in candidates if c and Path(c).is_file()), None)


def hook_shell_argv(command):
    """argv that runs `command` the way the host does, or None when no such shell is found."""
    if os.name == "nt":
        bash = find_git_bash()
        return [bash, "-c", command] if bash else None
    # absolute when present: the installer must not depend on PATH to find the host's shell
    return ["/bin/sh" if Path("/bin/sh").is_file() else "sh", "-c", command]


def _event_groups(settings, name):
    """The hook groups of the event `name` is registered under (PreToolUse for the two guards, Stop for the turn-close
    hook), and whether a group must carry the "*" matcher (a Stop group has none)."""
    event = HOOK_EVENTS.get(name, "PreToolUse")
    hooks = settings.get("hooks", {}) if isinstance(settings, dict) else {}
    groups = hooks.get(event, []) if isinstance(hooks, dict) else []
    return (groups if isinstance(groups, list) else []), event == "PreToolUse"


def _group_ok(group, need_star):
    return isinstance(group, dict) and (not need_star or group.get("matcher") == "*")


def registered_commands(settings, name=HOOK_NAME):
    groups, need_star = _event_groups(settings, name)
    found = []
    for group in groups:
        items = group.get("hooks", []) if _group_ok(group, need_star) else []
        for item in items if isinstance(items, list) else []:
            cmd = item.get("command") if isinstance(item, dict) and item.get("type") == "command" else None
            if isinstance(cmd, str) and ("/" + name in cmd or "\\" + name in cmd):
                found.append(cmd)
    return found


def legacy_hook_commands(settings):
    """Every PreToolUse command that still runs the retired PowerShell guard."""
    hooks = settings.get("hooks", {}) if isinstance(settings, dict) else {}
    groups = hooks.get("PreToolUse", []) if isinstance(hooks, dict) else []
    found = []
    for group in groups if isinstance(groups, list) else []:
        items = group.get("hooks", []) if isinstance(group, dict) else []
        for item in items if isinstance(items, list) else []:
            cmd = item.get("command") if isinstance(item, dict) else None
            if isinstance(cmd, str) and LEGACY_HOOK_NAME in cmd.replace("\\", "/"):
                found.append(cmd)
    return found


def hook_runs(settings, name, cwd):
    """Execute each registered command for `name` as the host would, with a PreToolUse payload the
    guards allow. Returns (True | False | "unmeasured", detail). Never True without a real run."""
    commands = registered_commands(settings, name)
    if not commands:
        return False, "not registered"
    if HOOK_EVENTS.get(name) == "Stop":
        # the Stop hook only proves it runs: the probe key makes it exit 0 before it looks for a ledger
        payload = json.dumps({"hook_event_name": "Stop", "stop_hook_active": False, "uscha_doctor_probe": True,
                              "cwd": str(cwd)})
    else:
        payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Read",
                              "tool_input": {"file_path": str(Path(cwd) / "uscha-doctor-probe.txt")}})
    for command in commands:
        argv = hook_shell_argv(command)
        if argv is None:
            return "unmeasured", "no Git Bash found to run the hook the way the host does"
        try:
            proc = subprocess.run(argv, input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8", errors="replace", timeout=20,
                                  cwd=str(cwd) if Path(cwd).is_dir() else None)
        except (OSError, subprocess.SubprocessError) as exc:
            return False, "%s did not run: %s" % (name, exc)
        if proc.returncode != 0:
            first = next((ln for ln in proc.stderr.splitlines() if ln.strip()), "")
            return False, "%s exited %d%s" % (name, proc.returncode, ": " + first.strip() if first else "")
    return True, ""


def hook_registered(settings, command, name=HOOK_NAME):
    # Match a registered PreToolUse "*" hook by the guard SCRIPT it references (PATH-ANCHORED),
    # not by exact command equality. `command` embeds sys.executable, an absolute interpreter
    # path: install-time and doctor-time can run under different interpreters (a `python` that
    # resolves to a different sys.executable between two invocations -- observed on Windows CI),
    # so an exact-match false-reports a healthy hook as unregistered. Anchoring on a path
    # separator before HOOK_NAME (the installer always writes it under a `hooks/` dir) keeps a
    # foreign command that merely MENTIONS the name -- `...not-block-approved-writes.py`, or the
    # literal inside a `-c` snippet -- from reading as our enforced guard, since this check feeds
    # the golden_guard trust signal. Exact `command` stays a fallback; a None command is skipped.
    anchored = ("/" + name, "\\" + name)
    def _is_ours(cmd):
        return isinstance(cmd, str) and (any(a in cmd for a in anchored) or cmd == command)
    groups, need_star = _event_groups(settings, name)
    return any(_group_ok(group, need_star)
               and any(isinstance(item, dict) and item.get("type") == "command" and _is_ours(item.get("command"))
                       for item in group.get("hooks", []) if isinstance(group.get("hooks", []), list))
               for group in groups)


def prepared_settings(path, commands):
    data = {} if not path.exists() else load_json(path, "Claude settings.json")
    if not isinstance(data, dict):
        raise InstallError("[install-uscha] Claude settings.json must be an object: %s" % path)
    hooks_data = data.get("hooks", {})
    if not isinstance(hooks_data, dict):
        raise InstallError("[install-uscha] Claude settings hooks must be an object: %s" % path)
    for event in ("PreToolUse", "Stop"):
        groups_data = hooks_data.get(event, [])
        if not isinstance(groups_data, list):
            raise InstallError("[install-uscha] Claude %s hooks must be an array: %s" % (event, path))
        for group in groups_data:
            if not isinstance(group, dict):
                raise InstallError("[install-uscha] Claude %s group must be an object: %s" % (event, path))
            items = group.get("hooks", [])
            if not isinstance(items, list):
                raise InstallError("[install-uscha] Claude %s group hooks must be an array: %s" % (event, path))
            if not all(isinstance(item, dict) for item in items):
                raise InstallError("[install-uscha] Claude %s hook item must be an object: %s" % (event, path))
    result = dict(data)
    hooks = dict(hooks_data)
    # N-1 (kit 1.50.2): prune ANY prior uscha hook entry -- matched by the hook script's
    # basename, NOT the exact command -- before adding the current one. The command carries
    # an ABSOLUTE sys.executable, so an interpreter move (homebrew 3.12->3.13, pyenv, the
    # Windows Store python) would otherwise leave a dead entry that fails on every tool call
    # while the fresh one is merely appended. Suffix-pruning makes a reinstall self-heal.
    def _ours(item):
        # substring, NOT suffix: list2cmdline (Windows) / shlex.quote (POSIX) wrap a path
        # with spaces in quotes, so the command can end in `...block-approved-writes.py"`.
        # The script basename is specific enough that a foreign hook won't contain it.
        c = str(item.get("command", "")).replace("\\", "/") if isinstance(item, dict) else ""
        return any(name in c for name in HOOK_NAMES) or LEGACY_HOOK_NAME in c
    wanted = [commands] if isinstance(commands, str) else list(commands)
    for event in ("PreToolUse", "Stop"):
        groups = []
        for group in hooks_data.get(event, []):
            kept = [it for it in group.get("hooks", []) if not _ours(it)]
            if kept:                      # keep foreign hooks; drop a group that was ONLY ours
                g = dict(group)
                g["hooks"] = kept
                groups.append(g)
        for command in wanted:
            norm = command.replace("\\", "/")
            owner = next((HOOK_EVENTS[n] for n in HOOK_NAMES if n in norm), "PreToolUse")
            if owner != event:
                continue
            group = {"hooks": [{"type": "command", "command": command}]}
            if event == "PreToolUse":
                group = {"matcher": "*", "hooks": group["hooks"]}
            groups.append(group)
        if groups or event == "PreToolUse":
            hooks[event] = groups
        else:
            hooks.pop(event, None)
    result["hooks"] = hooks
    return result


def stage_plugin(plugin_root, mode):
    source = source_skills()
    stage = plugin_root.parent / (".%s.staging-%s" % (PLUGIN_NAME, uuid.uuid4().hex))
    stage.mkdir(parents=True)
    try:
        (stage / ".codex-plugin").mkdir()
        atomic_json(stage / ".codex-plugin" / "plugin.json", plugin_manifest())
        (stage / "skills").mkdir()
        for skill in SKILLS:
            copy_skill(source / skill, stage / "skills" / skill, mode)
        shutil.copy2(KIT_ROOT / "VERSION", stage / KIT_VERSION_COPY)
        shutil.copy2(KIT_ROOT / "uscha.config.json", stage / "uscha.config.json")
        return stage
    except Exception:
        remove_path(stage)
        raise


def install_codex(home, mode, dry_run, operations):
    plugin_root = home / "plugins" / PLUGIN_NAME
    market = home / ".agents" / "plugins" / "marketplace.json"
    market_data = prepared_marketplace(market)  # preflight before any filesystem mutation, including dry-run
    operations.append({"action": "stage-plugin", "path": str(plugin_root)})
    operations.extend({"action": "copy-dir", "path": str(plugin_root / "skills" / skill)} for skill in SKILLS)
    operations.extend([{"action": "atomic-write-json", "path": str(market)}, {"action": "write-marker-last", "path": str(plugin_root / "uscha-install.json")}])
    if dry_run:
        return plugin_root
    stage = stage_plugin(plugin_root, mode)
    backup = plugin_root.parent / (".%s.backup-%s" % (PLUGIN_NAME, uuid.uuid4().hex))
    market_existed = market.exists()
    market_before = market.read_bytes() if market_existed else None
    missing_market_dirs = []
    directory = market.parent
    while directory != home and not directory.exists():
        missing_market_dirs.append(directory)
        directory = directory.parent
    swapped = False
    backed_up = False
    market_mutated = False
    try:
        plugin_root.parent.mkdir(parents=True, exist_ok=True)
        if plugin_root.exists() or plugin_root.is_symlink():
            os.replace(plugin_root, backup)
            backed_up = True
        os.replace(stage, plugin_root)
        swapped = True
        atomic_json(market, market_data)
        market_mutated = True
        atomic_json(plugin_root / "uscha-install.json", marker("codex", plugin_root, mode))
        # success: the pre-existing plugin (now in backup) is stale -- drop it HERE, not
        # in `finally`, so a failure can never delete the backup before it is restored
        # (kit 1.41.1 adversarial-review fix -- the Codex path used to gate the restore on
        # `swapped` and unconditionally delete the backup, destroying the user's install).
        if backed_up and (backup.exists() or backup.is_symlink()):
            remove_path(backup)
            backed_up = False
    except Exception as exc:
        rollback_errors = []
        # restore gated on the BACKUP existing (not on `swapped`): if the swap failed
        # AFTER the original was moved to backup, the original still lives in backup.
        try:
            if swapped and (plugin_root.exists() or plugin_root.is_symlink()):
                remove_path(plugin_root)
            if backed_up and (backup.exists() or backup.is_symlink()):
                os.replace(backup, plugin_root)
                backed_up = False
        except Exception as rollback_exc:
            rollback_errors.append("%s: %s" % (plugin_root, rollback_exc))
        if market_mutated:
            try:
                if market_existed:
                    atomic_bytes(market, market_before)
                elif market.exists() or market.is_symlink():
                    remove_path(market)
                for created in missing_market_dirs:
                    try:
                        created.rmdir()
                    except OSError:
                        pass
            except Exception as rollback_exc:
                rollback_errors.append("%s: %s" % (market, rollback_exc))
        if rollback_errors:
            raise InstallError("[install-uscha] Codex rollback incomplete: %s" % "; ".join(rollback_errors)) from exc
        raise
    finally:
        if stage.exists():
            remove_path(stage)
        # backup is intentionally NOT deleted here: on success it was dropped above; on
        # failure it was restored; on a hard interrupt (KeyboardInterrupt bypasses the
        # except) it is left in place so the user's original is never destroyed.
    return plugin_root


def install_claude(home, mode, dry_run, operations):
    source = source_skills()
    root = home / ".claude"
    hook = root / "hooks" / HOOK_NAME
    pr_hook = root / "hooks" / PR_HOOK_NAME
    stop_hook = root / "hooks" / STOP_HOOK_NAME
    settings = root / "settings.json"
    install_marker = root / "uscha-install.json"
    data = prepared_settings(settings, [hook_command(hook), hook_command(pr_hook), hook_command(stop_hook)])  # parse and merge before writes, including dry-run
    marker_data = marker("claude", root, mode)
    legacy = legacy_hook_commands(load_json(settings, "Claude settings.json")) if settings.exists() else []
    operations.extend({"action": "remove-legacy-hook", "path": str(settings), "command": cmd} for cmd in legacy)
    operations.extend({"action": "install-skill", "path": str(root / "skills" / skill)} for skill in SKILLS)
    operations.extend([{"action": "copy-version", "path": str(root / "skills" / KIT_VERSION_COPY)}, {"action": "copy-hook", "path": str(hook)}, {"action": "copy-hook", "path": str(pr_hook)}, {"action": "copy-hook", "path": str(stop_hook)}, {"action": "atomic-write-json", "path": str(settings)}, {"action": "write-marker-last", "path": str(install_marker)}])
    if dry_run:
        return root

    home_existed = home.exists()
    home.mkdir(parents=True, exist_ok=True)
    transaction = home / (".uscha-claude-transaction-%s" % uuid.uuid4().hex)
    staged = transaction / "staged"
    backups = transaction / "backups"
    cleanup_transaction = True
    try:
        (staged / "skills").mkdir(parents=True)
        backups.mkdir()
        for skill in SKILLS:
            copy_skill(source / skill, staged / "skills" / skill, mode)
        (staged / "hooks").mkdir()
        for name in HOOK_NAMES:
            shutil.copy2(KIT_ROOT / "hooks" / name, staged / "hooks" / name)
        shutil.copy2(KIT_ROOT / "VERSION", staged / "skills" / KIT_VERSION_COPY)
        atomic_json(staged / "settings.json", data)
        atomic_json(staged / "uscha-install.json", marker_data)

        skills_root = root / "skills"
        entries = [(skills_root / skill, staged / "skills" / skill, backups / "skills" / skill)
                   for skill in SKILLS]
        entries.extend([
            (skills_root / KIT_VERSION_COPY, staged / "skills" / KIT_VERSION_COPY,
             backups / "skills" / KIT_VERSION_COPY),
            (hook, staged / "hooks" / HOOK_NAME, backups / "hooks" / HOOK_NAME),
            (pr_hook, staged / "hooks" / PR_HOOK_NAME, backups / "hooks" / PR_HOOK_NAME),
            (stop_hook, staged / "hooks" / STOP_HOOK_NAME, backups / "hooks" / STOP_HOOK_NAME),
            (settings, staged / "settings.json", backups / "settings.json"),
            (install_marker, staged / "uscha-install.json", backups / "uscha-install.json"),
        ])
        preexisting = {target: target.exists() or target.is_symlink()
                       for target, _, _ in entries}
        created_dirs = []
        backed_up = set()
        installed = set()

        try:
            for directory in (root, skills_root, hook.parent):
                if not directory.exists():
                    directory.mkdir(parents=True)
                    created_dirs.append(directory)

            for target, replacement, backup in entries:
                if preexisting[target]:
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(target, backup)
                    backed_up.add(target)
                os.replace(replacement, target)
                installed.add(target)
        except Exception as exc:
            rollback_errors = []
            for target, _, backup in reversed(entries):
                try:
                    if target in installed and (target.exists() or target.is_symlink()):
                        remove_path(target)
                    if target in backed_up and (backup.exists() or backup.is_symlink()):
                        target.parent.mkdir(parents=True, exist_ok=True)
                        os.replace(backup, target)
                except Exception as rollback_exc:
                    rollback_errors.append("%s: %s" % (target, rollback_exc))
            for directory in reversed(created_dirs):
                try:
                    directory.rmdir()
                except OSError:
                    pass
            if rollback_errors:
                cleanup_transaction = False
                raise InstallError(
                    "[install-uscha] Claude rollback incomplete; recovery retained at %s (%s)"
                    % (transaction, "; ".join(rollback_errors))
                ) from exc
            raise
    finally:
        if cleanup_transaction and (transaction.exists() or transaction.is_symlink()):
            remove_path(transaction)
        if not home_existed:
            try:
                home.rmdir()
            except OSError:
                pass
    return root

def install_skills_only(target, home, mode, dry_run, operations):
    # One installer for every Agent-Skills target (SKILL_ROOTS): the 10 skills land flat under
    # that agent's own root. Skills only -- no manifest, no settings.json, no hook. Same
    # transactional shape as install_claude: stage -> back up -> atomic replace -> marker last,
    # so a late failure rolls the target back with nothing lost.
    source = source_skills()
    root = home.joinpath(*SKILL_ROOTS[target])
    install_marker = root / "uscha-install.json"
    marker_data = marker(target, root, mode)
    operations.extend({"action": "install-skill", "path": str(root / skill)} for skill in SKILLS)
    operations.append({"action": "copy-version", "path": str(root / KIT_VERSION_COPY)})
    operations.append({"action": "write-marker-last", "path": str(install_marker)})
    if dry_run:
        return root

    home_existed = home.exists()
    home.mkdir(parents=True, exist_ok=True)
    transaction = home / (".uscha-%s-transaction-%s" % (target, uuid.uuid4().hex))
    staged = transaction / "staged"
    backups = transaction / "backups"
    cleanup_transaction = True
    try:
        staged.mkdir(parents=True)
        backups.mkdir()
        for skill in SKILLS:
            copy_skill(source / skill, staged / skill, mode)
        shutil.copy2(KIT_ROOT / "VERSION", staged / KIT_VERSION_COPY)
        atomic_json(staged / "uscha-install.json", marker_data)

        entries = [(root / skill, staged / skill, backups / skill) for skill in SKILLS]
        entries.append((root / KIT_VERSION_COPY, staged / KIT_VERSION_COPY,
                        backups / KIT_VERSION_COPY))
        entries.append((install_marker, staged / "uscha-install.json", backups / "uscha-install.json"))
        # The loops below bind PATHS. They must NOT be named `target`: a Python for-loop has no
        # scope of its own, so that would permanently rebind this function's `target` argument
        # (the target NAME) to a Path, and the rollback error below would then report a file
        # path instead of naming which target failed -- exactly when that matters most.
        preexisting = {path: path.exists() or path.is_symlink()
                       for path, _, _ in entries}
        created_dirs = []
        backed_up = set()
        installed = set()
        try:
            for directory in (root.parent, root):   # e.g. ~/.cursor then ~/.cursor/skills
                if not directory.exists():
                    directory.mkdir(parents=True)
                    created_dirs.append(directory)
            for path, replacement, backup in entries:
                if preexisting[path]:
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(path, backup)
                    backed_up.add(path)
                os.replace(replacement, path)
                installed.add(path)
        except Exception as exc:
            rollback_errors = []
            for path, _, backup in reversed(entries):
                try:
                    if path in installed and (path.exists() or path.is_symlink()):
                        remove_path(path)
                    if path in backed_up and (backup.exists() or backup.is_symlink()):
                        path.parent.mkdir(parents=True, exist_ok=True)
                        os.replace(backup, path)
                except Exception as rollback_exc:
                    rollback_errors.append("%s: %s" % (path, rollback_exc))
            for directory in reversed(created_dirs):
                try:
                    directory.rmdir()
                except OSError:
                    pass
            if rollback_errors:
                cleanup_transaction = False
                raise InstallError(
                    "[install-uscha] %s rollback incomplete; recovery retained at %s (%s)"
                    % (target, transaction, "; ".join(rollback_errors))
                ) from exc
            raise
    finally:
        if cleanup_transaction and (transaction.exists() or transaction.is_symlink()):
            remove_path(transaction)
        if not home_existed:
            try:
                home.rmdir()
            except OSError:
                pass
    return root


def marker_ok(path, target):
    if not path.is_file():
        return False, None
    try:
        data = load_json(path, "install marker")
    except InstallError:
        return False, None
    return data.get("name") == PLUGIN_NAME and data.get("target") == target and data.get("version") == source_version(), data.get("version")


def target_status(home, target):
    run_details = {}
    legacy_registered = False
    if target == "codex":
        root = home / "plugins" / PLUGIN_NAME
        skills_root, marker_path = root / "skills", root / "uscha-install.json"
        manifest_path, market_path = root / ".codex-plugin" / "plugin.json", home / ".agents" / "plugins" / "marketplace.json"
        skills_present = [skill for skill in SKILLS if (skills_root / skill / "SKILL.md").is_file()]
        try:
            manifest = load_json(manifest_path, "plugin manifest")
            manifest_ok = manifest.get("name") == PLUGIN_NAME and manifest.get("version") == source_version()
        except InstallError:
            manifest_ok = False
        try:
            market = prepared_marketplace(market_path)
            marketplace_ok = market == load_json(market_path, "marketplace.json") and any(p == marketplace_entry() for p in market["plugins"])
        except InstallError:
            marketplace_ok = False
        checks = {"skills_present": skills_present, "manifest": manifest_ok, "marketplace_registered": marketplace_ok}
        guard = "advisory"   # Codex has no hooks mechanism (verified: .codex-plugin has no "hooks")
        pr_guard = "advisory"
        method_guard = "advisory"
    elif target in SKILL_ROOTS:
        # Agent-Skills targets: the skills live FLAT under that agent's root; no manifest, no
        # hook. INV-GOLDEN-01 is therefore ADVISORY on all of them -- none exposes a blocking
        # pre-tool hook the way Claude's PreToolUse does. pi is the one exception in waiting: a
        # `tool_call` extension ships (uscha-kit/pi/golden-guard.js), but it stays advisory until
        # a real pi run measures the block. The kit does not claim enforcement it has not seen.
        root = home.joinpath(*SKILL_ROOTS[target])
        skills_root, marker_path = root, root / "uscha-install.json"
        skills_present = [skill for skill in SKILLS if (skills_root / skill / "SKILL.md").is_file()]
        checks = {"skills_present": skills_present}
        guard = "advisory"
        pr_guard = "advisory"
        method_guard = "advisory"
    else:
        root = home / ".claude"
        skills_root, marker_path = root / "skills", root / "uscha-install.json"
        hook, settings_path = root / "hooks" / HOOK_NAME, root / "settings.json"
        pr_hook = root / "hooks" / PR_HOOK_NAME
        stop_hook = root / "hooks" / STOP_HOOK_NAME
        skills_present = [skill for skill in SKILLS if (skills_root / skill / "SKILL.md").is_file()]
        try:
            settings_data = load_json(settings_path, "Claude settings.json")
            legacy_registered = bool(legacy_hook_commands(settings_data))
            settings_ok = hook_registered(settings_data, hook_command(hook))
            pr_ok = hook_registered(settings_data, hook_command(pr_hook), PR_HOOK_NAME)
            stop_ok = hook_registered(settings_data, hook_command(stop_hook), STOP_HOOK_NAME)
            # 2.17.1: registered is not running. Execute each registered command as the host does.
            # Only a hook that is registered AND present on disk is run: a missing file or a missing
            # registration is already named by its own check, and is not reported twice.
            run_ok = hook_runs(settings_data, HOOK_NAME, home) if settings_ok and hook.is_file() else None
            pr_run_ok = hook_runs(settings_data, PR_HOOK_NAME, home) if pr_ok and pr_hook.is_file() else None
            stop_run_ok = hook_runs(settings_data, STOP_HOOK_NAME, home) if stop_ok and stop_hook.is_file() else None
        except InstallError:
            settings_ok = pr_ok = stop_ok = False
            run_ok = pr_run_ok = stop_run_ok = None
        checks = {"skills_present": skills_present, "hook_file": hook.is_file(), "hook_registered": settings_ok,
                  "pr_hook_file": pr_hook.is_file(), "pr_hook_registered": pr_ok,
                  "stop_hook_file": stop_hook.is_file(), "stop_hook_registered": stop_ok}
        for key, outcome in (("hook_runs", run_ok), ("pr_hook_runs", pr_run_ok), ("stop_hook_runs", stop_run_ok)):
            if outcome is not None:
                checks[key] = outcome[0]
                if outcome[1]:
                    run_details[key] = outcome[1]
        run_ok = run_ok[0] if run_ok else None
        pr_run_ok = pr_run_ok[0] if pr_run_ok else None
        stop_run_ok = stop_run_ok[0] if stop_run_ok else None
        checks["hook_run_detail"] = run_details
        # INV-GOLDEN-01 is MECHANICAL on Claude only when the PreToolUse hook is registered AND runs.
        guard = "enforced" if settings_ok and run_ok is True else "advisory"
        # ADR-058: the PR gate is mechanical only when its hook file, registration AND a real run are present.
        pr_guard = "enforced" if pr_ok and pr_hook.is_file() and pr_run_ok is True else "advisory"
        # ADR-069: the turn-close block is mechanical only when the Stop hook is on disk, registered AND runs.
        method_guard = "enforced" if stop_ok and stop_hook.is_file() and stop_run_ok is True else "advisory"
    marker_valid, installed_version = marker_ok(marker_path, target)
    checks["marker"] = marker_valid
    checks["source_version_match"] = installed_version == source_version()
    healthy = len(skills_present) == len(SKILLS) and all(
        value is True for key, value in checks.items() if key not in ("skills_present", "hook_run_detail"))
    status = {"healthy": healthy, "installed": healthy, "install_root": str(root), "installed_version": installed_version,
              "source_version": source_version(), "version_match": installed_version == source_version(), "checks": checks,
              "golden_guard": guard,   # per-target INV-GOLDEN-01: enforced (mechanical) | advisory
              "pr_guard": pr_guard,    # per-target ADR-058 PR gate: enforced (mechanical) | advisory
              "content_integrity": "not measured; checks verify presence, registration, marker, and version only"}
    if legacy_registered:
        # advisory: the retired .ps1 guard still runs; never part of `healthy`. Present only when true, so a healthy
        # target's JSON keeps its shape (AC-IX-14).
        status["legacy_hook_registered"] = True
    if method_guard == "advisory":
        # ADR-069: no blocking Stop hook on this target -- the drift is shown, never enforced. Present only when it
        # is advisory, so a healthy Claude target's JSON keeps its shape (AC-IX-14).
        status["method_guard"] = "advisory"
    return status


def cmd_version(args):
    emit({"name": PLUGIN_NAME, "source_version": source_version(), "targets": list(TARGETS)}, args.json)


def cmd_install(args):
    home, operations, installed = home_path(args), [], {}
    installers = {"codex": install_codex, "claude": install_claude}
    for target in selected_targets(args.target):
        if target in SKILL_ROOTS:
            root = install_skills_only(target, home, args.mode, args.dry_run, operations)
        else:
            root = installers[target](home, args.mode, args.dry_run, operations)
        installed[target] = str(root)
    # ADR-052: the extras report runs only AFTER every install transaction above has committed
    # (an install that raised never gets here, so its exit code is untouched), and it can only
    # ever ADD lines -- a detection error is reported, never raised.
    extras = extras_plan() if args.dry_run else detect_extras(home, explicit_home=bool(args.home))
    emit({"status": "planned" if args.dry_run else "installed", "dry_run": args.dry_run, "source_version": source_version(), "home": str(home), "installed": installed, "operations": operations, "next": next_steps(args.target), "extras": extras}, args.json)
    if not args.json:
        print_extras(extras)


def cmd_doctor(args):
    home = home_path(args)
    targets = {target: target_status(home, target) for target in selected_targets(args.target)}
    ok = all(status["healthy"] for status in targets.values())
    # Advisory, LIVE and stateless (ADR-052): re-detected on every run through the same functions
    # the install summary uses, never read from the marker, and never part of `ok`.
    extras = detect_extras(home, explicit_home=bool(args.home))
    emit({"ok": ok, "source_version": source_version(), "home": str(home), "python": sys.version.split()[0], "targets": targets, "extras": extras}, args.json)
    if not args.json:
        print_extras(extras, advisory=True)
    if not ok:
        raise SystemExit(1)


# --------------------------------------------------------------------------------------------- #
# Optional extras (ADR-052, kit 2.7.0) -- DETECT AND TELL, never install.
# The dev loop orchestrates QA tools the kit does not ship (code-review / judgment-day / improve)
# and works with an optional memory plugin (engram). The installer REPORTS whether they are
# present and prints the commands a human may choose to run. It installs nothing beyond the kit,
# asks nothing, copies no QA skill and runs none of the commands it prints: the default install
# stays dependency-free. Tool resolution is NOT reimplemented here -- the engine's own
# resolve_qa_tool (ADR-051) answers, so `qa-tools-check` and this report cannot disagree.
# --------------------------------------------------------------------------------------------- #
EXTRAS_ENGINE = KIT_ROOT / ".claude" / "skills" / "uscha-devloop" / "qa_ledger.py"
QA_ORDER_NOTE = "the kit default order; your project's risk profile may need fewer"
QA_SOURCE_NOTES = {"builtin-assumed": "assumed, harness-provided, not measured"}
ENGRAM_NOTE = "optional -- uscha does not require it"
ENGRAM_CHECKS = (("binary", "binary on PATH"),
                 ("plugin", "plugin installed and enabled"),
                 ("mcp", "MCP server in the Claude config"))
# Printed for a human to run; this installer never executes them (smoke T170 pins that).
ENGRAM_ADD_COMMANDS = ("claude plugin marketplace add Gentleman-Programming/engram",
                       "claude plugin install engram",
                       "engram setup claude-code")
ENGRAM_BINARY_NOTE = "The engram binary itself is a separate download."
ENGRAM_NOT_WIRED = "binary found, not wired into Claude"
# The MCP server name the engram plugin's own `.mcp.json` declares. Matched EXACTLY, never as a
# substring: a server called `not-an-engramatic-thing` is not engram.
ENGRAM_MCP_SERVER = "engram"
# A directory that is never created: the resolver's PROJECT probes (./.claude/skills, the project
# settings files) are pointed at it, so the report describes the MACHINE, not whatever directory
# `npx` happened to be run from.
MACHINE_SCOPE_DIR = ".uscha-machine-scope"


def _extras_engine():
    # the npm package's own engine, imported, never reimplemented; no bytecode is written into
    # the package (the bench arms import it the same way)
    sys.dont_write_bytecode = True
    import importlib.util
    spec = importlib.util.spec_from_file_location("uscha_extras_engine", str(EXTRAS_ENGINE.with_name("_qa_ledger_impl.py")))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def kit_default_qa_order():
    """The kit's default qa_tools_order, read from its reference config -- one list, not two."""
    cfg = load_json(KIT_ROOT / "uscha.config.json", "kit reference config")
    order = (cfg.get("defaults") or {}).get("qa_tools_order")
    if not isinstance(order, list) or not order or not all(isinstance(t, str) for t in order):
        raise InstallError("kit reference config has no qa_tools_order list")
    return order


def extras_plan():
    """--dry-run: list what would be checked; check nothing, write nothing."""
    try:
        order = kit_default_qa_order()
    except Exception as exc:
        return {"checked": False, "error": "%s: %s" % (type(exc).__name__, exc)}
    return {"checked": False, "planned": True,
            "qa_tools": {"order": order, "order_source": QA_ORDER_NOTE},
            "engram": {"note": ENGRAM_NOTE, "checks": [label for _, label in ENGRAM_CHECKS]}}


def _mcp_names(data):
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    return [str(k) for k in servers] if isinstance(servers, dict) else []


def _engram_mcp_wired(eng, home, installs):
    """Is an engram MCP server wired into Claude at MACHINE level? Two sources only: the user-level
    `mcpServers` of `.claude.json`, and the `.mcp.json` of an installed AND enabled engram plugin
    whose installPath exists (that is how the plugin wires its server; `installs` arrives already
    filtered). A `projects[<path>].mcpServers` entry serves one OTHER project, not this machine,
    so it never counts. The Claude config is the only one read, whatever the install --target.
    The name must equal ENGRAM_MCP_SERVER. A missing or malformed file reads as not wired."""
    claude_json = (os.path.join(eng._claude_config_dir(str(home)), ".claude.json")
                   if os.environ.get("CLAUDE_CONFIG_DIR")
                   else os.path.join(str(home), ".claude.json"))
    names = []
    try:
        with open(claude_json, encoding="utf-8") as fh:
            names.extend(_mcp_names(json.load(fh)))
    except (OSError, ValueError):
        pass
    for _key, ipath in installs:
        try:
            with open(os.path.join(ipath, ".mcp.json"), encoding="utf-8") as fh:
                names.extend(_mcp_names(json.load(fh)))
        except (OSError, ValueError):
            pass
    return ENGRAM_MCP_SERVER in names


def _on_path(name):
    """Is `name` an executable in a PATH entry? A manual walk, NOT shutil.which: on Windows
    shutil.which also searches the CURRENT directory (Python 3.8 always; later versions unless
    NoDefaultCurrentDirectoryInExePath is set), so an `engram.cmd` lying in the directory `npx`
    ran from read as installed. The cwd is searched only when PATH itself names it: a literal `.`,
    or (POSIX semantics) an empty entry -- an empty entry on Windows, a trailing `;`, is skipped.
    On Windows the PATHEXT extensions are tried."""
    if os.name == "nt":
        pathext = os.environ.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD"
        exts = [e for e in pathext.split(os.pathsep) if e]
        if os.path.splitext(name)[1].lower() in [e.lower() for e in exts]:
            names = [name]
        else:
            names = [name + e for e in exts]
    else:
        names = [name]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            if os.name == "nt":
                continue
            entry = os.curdir
        for n in names:
            cand = os.path.join(entry, n)
            if os.path.isfile(cand) and (os.name == "nt" or os.access(cand, os.X_OK)):
                return True
    return False


def detect_extras(home, explicit_home=False):
    """The one detection path for the install summary AND doctor. Reads external state only and
    never raises: any error becomes {"checked": False, "error": reason}."""
    saved = os.environ.get("CLAUDE_CONFIG_DIR")
    try:
        # An explicit --home names the machine to describe; a CLAUDE_CONFIG_DIR inherited from
        # the operator's own shell points at THEIR config, so it is set aside for the probe.
        # Without --home the target IS this machine, and the variable is honoured, exactly as
        # the harness and qa-tools-check honour it.
        if explicit_home and saved is not None:
            del os.environ["CLAUDE_CONFIG_DIR"]
        order = kit_default_qa_order()
        eng = _extras_engine()
        scope = os.path.join(str(home), MACHINE_SCOPE_DIR)
        tools = [eng.resolve_qa_tool(t, (), project_root=scope, home=str(home)) for t in order]
        # an enabled record whose installPath is gone is a stale registry entry, not a plugin
        # Claude can load (filtered here, not in the shared engine helper)
        installs = [(k, p) for k, p in
                    eng.enabled_plugin_installs(str(home), cwd=scope, plugin="engram")
                    if os.path.isdir(p)]
        signals = {"binary": _on_path("engram"),
                   "plugin": bool(installs),
                   "mcp": _engram_mcp_wired(eng, home, installs)}
        # present = USABLE from Claude: the plugin or the MCP server. The binary alone is
        # informational -- a binary nobody wired in gives Claude no engram.
        usable = bool(signals["plugin"] or signals["mcp"])
        return {"checked": True,
                "claude_config_dir": eng._claude_config_dir(str(home)),
                "qa_tools": {"order": order, "order_source": QA_ORDER_NOTE, "tools": tools},
                "engram": {"note": ENGRAM_NOTE, "present": usable,
                           "signals": signals,
                           "add_commands": list(ENGRAM_ADD_COMMANDS),
                           "binary_note": ENGRAM_BINARY_NOTE}}
    except (Exception, SystemExit) as exc:
        return {"checked": False, "error": "%s: %s" % (type(exc).__name__, exc)}
    finally:
        if explicit_home and saved is not None:
            os.environ["CLAUDE_CONFIG_DIR"] = saved


def extras_lines(extras, advisory=False):
    if not extras.get("checked") and not extras.get("planned"):
        return ["could not check extras: %s" % extras.get("error", "unknown error")]
    qa, engram = extras["qa_tools"], extras["engram"]
    if extras.get("planned"):
        return ["Extras -- would be checked after the install (--dry-run checks nothing):",
                "  QA tools for the dev loop (%s): %s" % (qa["order_source"], ", ".join(qa["order"])),
                "  engram (%s): %s" % (engram["note"], ", ".join(engram["checks"]))]
    lines = ["Extras -- reported only, never installed%s:"
             % (" (advisory: not part of doctor's verdict)" if advisory else ""),
             "  QA tools for the dev loop (%s):" % qa["order_source"]]
    for row in qa["tools"]:
        src = row.get("source")
        where = ("(%s) " % row["root"] if row.get("root") else "") + (row.get("path") or "")
        detail = QA_SOURCE_NOTES.get(src) or where.strip()
        lines.append("    %-14s %s%s" % (row.get("tool"), src, (" -- " + detail) if detail else ""))
    if any(row.get("source") == "MISSING" for row in qa["tools"]):
        lines.append("    A MISSING tool blocks the dev loop (qa-tools-check): install it as a skill or "
                     "plugin, or declare it in defaults.qa_tools_external.")
    sig = engram["signals"]
    lines.append("  engram (%s): %s" % (engram["note"], "present" if engram["present"] else "missing"))
    lines.append("    " + " | ".join("%s: %s" % (label, "yes" if sig.get(key) else "no")
                                     for key, label in ENGRAM_CHECKS))
    if not engram["present"]:
        if sig.get("binary"):
            lines.append("    " + ENGRAM_NOT_WIRED)
        lines.append("    To add it, run these yourself (this installer never runs them):")
        lines.extend("      " + c for c in engram["add_commands"])
    if not sig.get("binary"):
        lines.append("    " + engram["binary_note"])
    return lines


def print_extras(extras, advisory=False):
    try:
        lines = extras_lines(extras, advisory)
    except Exception as exc:   # a malformed report must not fail a finished install
        lines = ["could not check extras: %s: %s" % (type(exc).__name__, exc)]
    for line in lines:
        print(line)


# statusline wiring (kit 1.46.0): the progress statusline + its Stop-hook refresher, installed
# per-project. Commands are by NAME with forward slashes (Windows eats backslashes in the
# statusLine command; absolute paths are brittle across machines).
# The interpreter is OS-resolved (kit 1.50.2): `python3` on POSIX -- stock mac/Linux often
# ships only python3, so a bare `python` left the whole feature silently dead there -- and
# `python` on Windows, where `python3` may be a non-executing Store stub. Same rule as
# bin/uscha.js and workbench-doctor.sh; init runs on the target machine, so os.name is right.
STATUSLINE_SCRIPTS = ("uscha_statusline.py", "uscha_progress.py")
_STATUSLINE_PY = "python" if os.name == "nt" else "python3"
STATUSLINE_CMD = _STATUSLINE_PY + " .claude/scripts/uscha_statusline.py"
PROGRESS_CMD = _STATUSLINE_PY + " .claude/scripts/uscha_progress.py"


def _wire_statusline_settings(repo, force, dry_run):
    """Merge statusLine + a Stop hook into <repo>/.claude/settings.json WITHOUT clobbering:
    an existing DIFFERENT statusLine is reported as a conflict (never overwritten unless
    --force); the Stop hook is appended only if not already registered (idempotent).
    Returns (operations, wrote, conflicts)."""
    path = repo / ".claude" / "settings.json"
    ops, conflicts = [], []
    data = {}
    if path.exists():
        if path.is_symlink() or not path.is_file():
            raise InstallError("[install-uscha] settings.json must be a file: %s" % path)
        data = load_json(path, "Claude settings.json")
        if not isinstance(data, dict):
            raise InstallError("[install-uscha] settings.json must be an object: %s" % path)
    result = dict(data)
    changed = False
    want_sl = {"type": "command", "command": STATUSLINE_CMD}
    cur_sl = result.get("statusLine")
    # ours-by-suffix (kit 1.50.2): an existing statusLine that runs OUR script but with a
    # different interpreter (e.g. a pre-1.50.2 `python` entry on an upgraded mac) is refreshed,
    # not reported as a foreign conflict. A truly foreign statusLine still conflicts.
    cur_cmd = cur_sl.get("command", "") if isinstance(cur_sl, dict) else ""
    ours_sl = isinstance(cur_sl, dict) and cur_cmd.endswith("uscha_statusline.py")
    if cur_sl is None or ((ours_sl or force) and cur_sl != want_sl):
        result["statusLine"] = want_sl
        changed = True
        ops.append({"action": "wire-statusline", "path": str(path)})
    elif cur_sl == want_sl:
        ops.append({"action": "unchanged", "path": str(path) + " (statusLine)"})
    else:
        conflicts.append({"path": str(path), "source": "statusLine"})
        ops.append({"action": "conflict", "path": str(path), "source": "statusLine"})
    hooks = result.get("hooks") if isinstance(result.get("hooks"), dict) else {}
    stop = hooks.get("Stop") if isinstance(hooks.get("Stop"), list) else []
    # prune OUR Stop hook by script suffix (not exact command) before re-adding, so an
    # upgraded install whose entry runs the old `python` interpreter self-heals to `python3`
    # instead of accumulating a dead duplicate -- the same self-healing N-1 gives the golden
    # hook and the ours-by-suffix refresh gives the statusLine. Foreign Stop hooks are kept.
    def _ours_prog(h):
        return isinstance(h, dict) and "uscha_progress.py" in str(h.get("command", ""))
    pruned = []
    for g in stop:
        if isinstance(g, dict) and isinstance(g.get("hooks"), list):
            kept = [h for h in g["hooks"] if not _ours_prog(h)]
            if kept:
                gg = dict(g); gg["hooks"] = kept; pruned.append(gg)
        else:
            pruned.append(g)
    new_stop = pruned + [{"hooks": [{"type": "command", "command": PROGRESS_CMD}]}]
    if new_stop != stop:                 # differs -> a stale entry was pruned or none existed
        hooks = dict(hooks)
        hooks["Stop"] = new_stop
        result["hooks"] = hooks
        changed = True
        ops.append({"action": "wire-stop-hook", "path": str(path)})
    else:
        ops.append({"action": "unchanged", "path": str(path) + " (Stop hook)"})
    wrote = False
    if changed and not dry_run:
        atomic_json(path, result)
        wrote = True
    return ops, wrote, conflicts


# The one marker file that names a repo's toolchain, most specific first: a flutter repo also
# has a pubspec, a gradle repo has no pom, and a python repo can carry a package.json for its
# tooling. `.csproj`/`.sln` need a glob, so dotnet is probed separately.
REPO_TYPE_MARKERS = (
    ("pubspec.yaml", "flutter"), ("pom.xml", "maven"), ("build.gradle", "gradle"),
    ("build.gradle.kts", "gradle"), ("go.mod", "go"), ("Cargo.toml", "rust"),
    ("Package.swift", "swift"), ("pyproject.toml", "python"), ("setup.py", "python"),
    ("CMakeLists.txt", "cpp"), ("package.json", "node"),
)

GENERATED_CONFIG_NOTE = (
    "Minimal project config, generated by `uscha init`. Every knob NOT declared here resolves "
    "to the engine default -- the kit's own uscha.config.json is the comprehensive reference "
    "for what can be declared. Precedence is: a knob you write here > the preset named by "
    "defaults.risk_profile (A..E, ADR-001) > the engine default. That is why this file is "
    "minimal: a copied default is an explicit declaration, and an explicit declaration "
    "outranks the preset you selected. The blocks that ARE here are the ones the kit means to "
    "be on and the engine defaults to off (fast_path, integration) plus what the engine cannot "
    "derive -- never a knob a risk profile owns."
)

# ADR-068 (2.22.0): the security gate is PROPOSED, never switched on. The block sits under `_security` -- a key
# the engine ignores -- so a fresh project still reads "security: not declared" until its owner renames it to
# `security`. `init` installs nothing: the scanners are the owner's to install (ADR-052).
SECURITY_PROPOSAL = {
    "_comment": "A proposal, not active: rename this key to \"security\" to declare the gate (ADR-068). advisory: "
                "a secret blocks pr-gate, and so does a stale or absent scan; everything else advises; \"gate\" also blocks a critical or high "
                "CVE that has a fix, and an unmeasured gate. The kit installs nothing: put gitleaks "
                "(github.com/gitleaks/gitleaks) and osv-scanner (google.github.io/osv-scanner) on PATH. Replace "
                "main in --log-opts with your base branch.",
    "mode": "advisory",
    "scanners": {
        "secrets": "gitleaks git --log-opts=\"main..HEAD\" --ignore-gitleaks-allow --report-format sarif "
                   "--report-path {out} .",
        "secrets_tree": "gitleaks dir --ignore-gitleaks-allow --report-format sarif --report-path {out} .",
        "dependencies": "osv-scanner scan source --format json --output {out} ."},
    "timeout_s": 300,
    "exceptions": "SECURITY-EXCEPTIONS.json"}


def detect_repo_type(repo):
    """The repo's toolchain, read off the one marker file each build system leaves at its root.
    None when nothing is recognised -- the human declares `repos[]` by hand, and `init` says so
    instead of guessing. Never raises: a missing directory (`--dry-run` on a path that does not
    exist yet) simply has no markers."""
    if not repo.is_dir():
        return None
    for marker, repo_type in REPO_TYPE_MARKERS:
        if (repo / marker).is_file():
            return repo_type
    return "dotnet" if any(repo.glob("*.csproj")) or any(repo.glob("*.sln")) else None


def _kit_value(block, key, prefix=""):
    """One value the generated config copies from the kit reference. A missing key means the
    kit's own uscha.config.json has been edited into something `init` cannot generate from --
    a NAMED refusal, never a raw KeyError traceback out of the installer. `prefix` is only for
    that message, so it names the path the human has to go and look at."""
    if not isinstance(block, dict) or key not in block:
        raise InstallError("[install-uscha] kit uscha.config.json has no %s%s - cannot "
                           "generate a project config from it" % (prefix, key))
    return block[key]


def next_adr_number(repo):
    """The number the next ADR of this repo will take (ADR-061): one past the highest
    `docs/adr/ADR-NNN*.md`, or 1."""
    nums = []
    adr_dir = repo / "docs" / "adr"
    if adr_dir.is_dir():
        for f in adr_dir.iterdir():
            m = re.match(r"^ADR-(\d+)", f.name, re.I)
            if m and f.suffix.lower() == ".md":
                nums.append(int(m.group(1)))
    return (max(nums) + 1) if nums else 1


def _existing_model_check(repo):
    """The `model_check` block the project's config already declares, kept as is: the boundary
    is fixed once, so a re-run of `init` after the first ADR does not move it (and stays
    byte-identical instead of reporting a conflict -- 2.15.0 fresh review)."""
    try:
        with open(repo / "uscha.config.json", encoding="utf-8") as fh:
            mc = json.load(fh).get("model_check")
    except (OSError, ValueError, AttributeError):
        return None
    return mc if isinstance(mc, dict) and mc else None


def _existing_review_tiers(repo):
    """The `review_tiers` block the project's config already declares, kept as is: the owner's
    globs are the whole point of the block, so a re-run of `init` never replaces them (and stays
    byte-identical instead of reporting a conflict)."""
    try:
        with open(repo / "uscha.config.json", encoding="utf-8") as fh:
            rt = json.load(fh).get("review_tiers")
    except (OSError, ValueError, AttributeError):
        return None
    return rt if isinstance(rt, dict) else None


def _existing_method_guard(repo):
    """The `method_guard` block the project's config already declares, kept as is: the owner's `ignore` list and mode are
    theirs, so a re-run of `init` never replaces them (and stays byte-identical instead of reporting a conflict)."""
    try:
        with open(repo / "uscha.config.json", encoding="utf-8") as fh:
            mg = json.load(fh).get("method_guard")
    except (OSError, ValueError, AttributeError):
        return None
    return mg if isinstance(mg, dict) else None


def project_config_bytes(repo, language=None):
    """The project's uscha.config.json, GENERATED rather than copied (kit 2.0.0).

    Copying the kit's reference config turned every kit default into an explicit project
    declaration, and an explicit declaration outranks the selected `risk_profile` by design
    (ADR-001) -- so `risk_profile: "A"` still demanded judgment-day and improve, and `"E"`
    still measured coverage against 60. The presets had never taken effect in a repo
    initialised with `init`. What is written here is only what the engine cannot derive:
    identity, the repos, the knobs whose kit intent differs from the engine default, and the
    ones the SKILL reads (the engine has no fallback for those). Everything else is absent on
    purpose, so the preset -- once the human declares one -- has something left to decide.

    "Minimal" is not "empty", and the line is drawn at INTENT, never at size: a knob the kit
    means to be on and the engine defaults to off must be written, or generating instead of
    copying would silently turn features off. `fast_path` (engine: absent = fail-closed, so
    `fastpath-eval` would answer DENY `configured: false` on every fresh project) and
    `integration` (engine: disabled, so readiness would measure five dimensions instead of
    six) are exactly that. `fast_path` is copied as a WHOLE block from the reference;
    `integration` carries only its switch, because its contract command names a build system
    and guessing one is what this generator exists to refuse. No knob any risk
    profile owns is written here -- that is the defect this release exists to fix, and
    `AC-RP-06` measures it against the engine's own table."""
    kit_cfg = load_json(KIT_ROOT / "uscha.config.json", "kit uscha.config.json")
    kit_defaults = kit_cfg.get("defaults")
    defaults = {
        # engine default is None: without it readiness has no acceptance list to measure
        "acceptance_file": _kit_value(kit_defaults, "acceptance_file", "defaults."),
        # engine default is "line"; the kit's chosen value is "file" (stable under refactors)
        "id_granularity": _kit_value(kit_defaults, "id_granularity", "defaults."),
        # read by the uscha-devloop SKILL, never by the engine, so it has no fallback
        "max_iterations": _kit_value(kit_defaults, "max_iterations", "defaults."),
        # ADR-070 (2.25.0): the explicit order the completion floor expects. The floor itself is the engine's whether this
        # line is here or not; writing it makes the per-loop cycle name the same three tools (remove the line, or declare a
        # risk_profile and remove it, to give a project a lighter loop -- the floor still applies at completion)
        "qa_tools_order": kit_default_qa_order(),
    }
    repos = []
    repo_type = detect_repo_type(repo)
    if repo_type:
        key = "test_command_" + repo_type
        defaults[key] = _kit_value(kit_defaults, key, "defaults.")
        repos.append({"name": repo.name, "path": ".", "type": repo_type})
    # engine default: absent means NOT configured, and fastpath-eval fails closed on it
    defaults["fast_path"] = _kit_value(kit_defaults, "fast_path", "defaults.")
    config = {"_comment": GENERATED_CONFIG_NOTE, "version": source_version(),
              "project": repo.name, "defaults": defaults, "repos": repos,
              # top-level, not a default: engine default is disabled, which drops the
              # integration dimension out of readiness entirely. Only the switch: the
              # contract command is a build-system guess the kit refuses to make
              "integration": {"enabled": True},
              # ADR-061 (2.15.0): every ADR from this one on decides whether it needs a model --
              # ADR-001 on a repo with no ADRs, the next free number on one that has them, so
              # nothing already written is retrofitted. Advisory unless "mode": "gate".
              "model_check": _existing_model_check(repo) or
              {"from_adr": "ADR-%03d" % next_adr_number(repo)},
              # ADR-062 (2.16.0): the review effort follows the change -- docs are `quick`,
              # everything else `standard`, and the paths the owner lists under `deep` run the
              # full tool list. Declaring the block is what switches the review pace on.
              "review_tiers": _existing_review_tiers(repo) or
              {"default": "standard", "quick": ["docs/**", "**/*.md"], "deep": []},
              # ADR-070 (2.25.0): `docs/**` is not watched by the method guard's signal 1 (the ADR-069 turn block);
              # the completion floor's own code-commit definition ignores this list. The ignore is on screen through the
              # 2.23 `config_notice`, and a re-run of `init` keeps whatever block the project holds now.
              "method_guard": _existing_method_guard(repo) or {"ignore": ["docs/**"]},
              # ADR-068 (2.22.0): proposed, inactive until renamed to `security`
              "_security": SECURITY_PROPOSAL}
    if language:    # ADR-064: written only when a flag asked for it
        config["language"] = language
    # byte-identical across runs on the same repo + kit, so a second `init` reports `unchanged`
    # instead of a conflict; LF explicitly, like every other artifact the kit writes.
    return (json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


# Minimal, per repo type (kit 2.4.0). Deliberately tiny: build/cache artifacts a fresh
# clone regenerates, never source. `reports/` (JUnit, coverage, smoke) is EVIDENCE the
# ledger reads -- it must NEVER appear here, in this list or any other repo's.
GITIGNORE_PATTERNS = {
    "python": ("__pycache__/", "*.pyc", ".pytest_cache/", ".coverage"),
    "node": ("node_modules/",),
    "flutter": (".dart_tool/", "build/"),
    "maven": ("target/",),
    "gradle": ("build/", ".gradle/"),
    "rust": ("target/",),
    "swift": (".build/",),
    "cpp": ("build/",),
    "dotnet": ("bin/", "obj/"),
}


# The ledger's write protocol (ADR-065, 2.19.0) leaves three kinds of file beside QA-LEDGER.json: the
# lock, a unique tmp while a save is in flight, and a recovery file when a long command could not
# land. None is evidence; none belongs in a commit.
LEDGER_FOOTPRINT_PATTERNS = ("QA-LEDGER*.json.lock", "QA-LEDGER*.json.*.tmp", "QA-LEDGER*.json.recovery-*")


def gitignore_bytes(repo_type):
    """The project's .gitignore, generated for a RECOGNISED repo type only -- like
    `detect_repo_type`, this never guesses. `None` means `init` writes nothing (the
    human declares one by hand). LF explicitly, like every other artifact `init` writes,
    so the same bytes are produced on every run for the same repo type."""
    patterns = GITIGNORE_PATTERNS.get(repo_type)
    if not patterns:
        return None
    lines = ["# Minimal .gitignore, generated by `uscha init` for a %s repo." % repo_type,
              "# reports/ is evidence the ledger reads (JUnit, coverage, smoke) -- never "
              "ignored here."]
    lines.extend(patterns)
    lines.append("# the ledger's write lock, its tmp and its recovery files (ADR-065) are never committed.")
    lines.extend(LEDGER_FOOTPRINT_PATTERNS)
    lines.append("# the profiler's local log (ADR-067) is never committed.")
    lines.append(".uscha/")
    return ("\n".join(lines) + "\n").encode("utf-8")


LANGUAGE_TAG_RX = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8})*")


def init_language(args):
    """ADR-064: --language writes both settings, the specific flags write one each and override it
    for that one; no flag, no key. Shape-checked like the engine does."""
    both = getattr(args, "language", None)
    block = {}
    for key, flag in (("conversation", "conversation_language"), ("artifacts", "artifacts_language")):
        value = getattr(args, flag, None) or both
        if value is not None:
            if LANGUAGE_TAG_RX.fullmatch(value) is None:
                raise InstallError("[install-uscha] invalid language tag %r for language.%s "
                                   "(use en, es, pt-BR...)" % (value, key))
            block[key] = value
    return block


def cmd_init(args):
    repo, operations, conflicts = abs_path(args.repo), [], []
    language = init_language(args)
    # (source path or None, payload bytes or None, target): the config is generated, the rest
    # are copied from templates/. Exactly one of the first two is set per entry.
    sources = ([(None, project_config_bytes(repo, language), repo / "uscha.config.json")]
               + [(KIT_ROOT / "templates" / name, None, repo / name)
                  # AGENTS.md (kit 1.50.2): the context file Codex/pi read (they do not read
                  # CLAUDE.md); shipped as a thin pointer to CLAUDE.md so there is ONE source.
                  for name in ("CLAUDE.md", "AGENTS.md", "CONSTITUTION.md", ".gitattributes")]
               + [(KIT_ROOT / "templates" / "scripts" / s, None, repo / ".claude" / "scripts" / s)
                  for s in STATUSLINE_SCRIPTS])
    copies = []
    for source, payload, target in sources:
        if source is not None and not source.is_file():
            raise InstallError("[install-uscha] init source missing: %s" % source)
        if target.is_symlink():
            raise InstallError("[install-uscha] init target must not be a symlink: %s" % target)
        if target.exists() and not target.is_file():
            raise InstallError("[install-uscha] init target must be a file: %s" % target)
        want = payload if payload is not None else source.read_bytes()
        label = str(source) if source is not None else "<generated>"
        if target.exists() and target.read_bytes() != want and not args.force:
            conflicts.append({"path": str(target), "source": label})
            operations.append({"action": "conflict", "path": str(target), "source": label})
        elif target.exists() and target.read_bytes() == want:
            operations.append({"action": "unchanged", "path": str(target)})
        else:
            operations.append({"action": "copy-file", "path": str(target), "source": label, "note": "force" if target.exists() else None})
            copies.append((source, want, target))
    # per-file, not all-or-nothing (kit 1.44.1): a differing CLAUDE.md (which EVERY repo
    # already using Claude Code has) used to block ALL four copies. Now the non-conflicting
    # files are written regardless; each conflict is reported and left untouched (resolve by
    # hand, or re-run with --force). Exit stays nonzero while any conflict remains.
    if not args.dry_run:
        for source, want, target in copies:
            target.parent.mkdir(parents=True, exist_ok=True)
            if source is None:
                target.write_bytes(want)
            else:
                shutil.copy2(source, target)
    # .gitignore (kit 2.4.0): written ONLY when the repo has none yet, for a recognised
    # repo type. Unlike the templates above, an EXISTING .gitignore is never a conflict and
    # is never touched even with --force -- it is the human's file, `init` only fills the
    # gap on a repo that has none. That also makes a second `init` report "unchanged".
    gi_target = repo / ".gitignore"
    gi_bytes = gitignore_bytes(detect_repo_type(repo))
    gitignore_wrote = False
    if gi_bytes is not None:
        if gi_target.exists():
            operations.append({"action": "unchanged", "path": str(gi_target),
                                "note": "existing .gitignore left untouched"})
        elif args.dry_run:
            operations.append({"action": "copy-file", "path": str(gi_target),
                                "source": "<generated>"})
        else:
            gi_target.write_bytes(gi_bytes)
            operations.append({"action": "copy-file", "path": str(gi_target),
                                "source": "<generated>"})
            gitignore_wrote = True
    # wire the statusline (kit 1.46.0): merge statusLine + Stop hook into the project's
    # settings.json so the user never edits it by hand -- never clobbering existing keys.
    sl_ops, sl_wrote, sl_conflicts = _wire_statusline_settings(repo, args.force, args.dry_run)
    operations.extend(sl_ops)
    conflicts.extend(sl_conflicts)
    conflicted = bool(conflicts)
    if conflicted:
        status = "conflicts" if args.dry_run else "partial"
    else:
        status = "planned" if args.dry_run else "initialized"
    wrote = [str(t) for _, _, t in copies] if not args.dry_run else []
    if gitignore_wrote:
        wrote.append(str(gi_target))
    if sl_wrote:
        wrote.append(str(repo / ".claude" / "settings.json"))
    emit({"status": status, "dry_run": args.dry_run, "repo": str(repo),
          "wrote": wrote, "operations": operations, "conflicts": conflicts}, args.json)
    if conflicted:
        raise SystemExit(1)


def _open_best_effort(path):
    """Open the rendered file in the default browser; never fail (headless/CI)."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]  # Windows-only
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass  # the renderer already printed the absolute path


def _kit_script_path(skill_dir, filename):
    """A script inside this kit, in either skill-tree layout (`skills/<skill_dir>/` or
    `.claude/skills/<skill_dir>/`) -- the one resolution every sibling script lookup in this
    file shares, and the same both-layouts precedent `uscha_top.py::engine_path()` uses on
    its own side of the lookup."""
    for rel in (("skills", skill_dir, filename), (".claude", "skills", skill_dir, filename)):
        candidate = KIT_ROOT.joinpath(*rel)
        if candidate.is_file():
            return candidate
    return None


def cmd_mirador(args):
    """`uscha mirador` — one command to render + open the project's dashboard.
    No paths, no python: the renderer self-resolves its engine/template siblings, and the
    ledger defaults to the QA-LEDGER.json convention in the current directory."""
    render = _kit_script_path("uscha-mirador", "mirador-render.py")
    if render is None:
        print("[uscha mirador] mirador-render.py not found in the kit", file=sys.stderr)
        raise SystemExit(1)
    if not Path(args.ledger).is_file():
        print("[uscha mirador] ledger '%s' not found here -- run the dev loop first, or pass --ledger"
              % args.ledger, file=sys.stderr)
        raise SystemExit(1)
    base = [sys.executable, str(render), "--ledger", args.ledger, "--out", args.out]
    if not args.watch:
        # one-shot: the renderer writes the file and opens it only when FIRST materializing it
        # -- a re-render updates the already-open tab in place instead of spawning another
        # (kit 1.51.2). --no-open suppresses; --open forces a reopen when the tab was closed.
        extra = ["--no-open"] if args.no_open else (["--open"] if args.force_open else [])
        rc = subprocess.call(base + extra)
        if rc:
            raise SystemExit(rc)
        return
    # live view: the page carries its own meta-refresh and reloads itself in ONE tab, so we
    # open once here and re-render quietly forever -- never re-open (no browser-tab spam).
    rc = subprocess.call(base + ["--refresh", str(args.interval), "--no-open"])
    if rc:
        raise SystemExit(rc)
    out_abs = os.path.abspath(args.out)
    if not args.no_open:
        _open_best_effort(out_abs)
    print("[uscha mirador] live view every %ss at %s -- Ctrl-C to stop" % (args.interval, out_abs))
    try:
        while True:
            time.sleep(args.interval)
            subprocess.call(base + ["--refresh", str(args.interval), "--no-open"])
    except KeyboardInterrupt:
        print("\n[uscha mirador] stopped")


def cmd_top(args):
    """`uscha top` — the live terminal board of the project's ledger (ADR-031).
    Wired exactly like `mirador`: resolve the sibling script inside the kit and exec it with
    this interpreter. `--json` is a passthrough to the engine's own read-only subcommand, so
    a script can consume the contract without going through the renderer at all."""
    if not Path(args.ledger).is_file():
        print("[uscha top] ledger '%s' not found here -- run the dev loop first, or pass "
              "--ledger" % args.ledger, file=sys.stderr)
        raise SystemExit(1)
    if args.json:
        engine = _kit_script_path("uscha-devloop", "qa_ledger.py")
        if engine is None:
            print("[uscha top] qa_ledger.py not found in the kit", file=sys.stderr)
            raise SystemExit(1)
        rc = subprocess.call([sys.executable, str(engine), "top", "--json",
                              "--ledger", args.ledger])
        if rc:
            raise SystemExit(rc)
        return
    renderer = _kit_script_path("uscha-devloop", "uscha_top.py")
    if renderer is None:
        print("[uscha top] uscha_top.py not found in the kit", file=sys.stderr)
        raise SystemExit(1)
    cmd = [sys.executable, str(renderer), "--ledger", args.ledger,
           "--refresh", str(args.refresh)]
    if args.once:
        cmd.append("--once")
    # the verdict's author travels from the launcher too (1.89.0): the person at the keyboard
    # is who the record names, and an SSH or multi-user session cannot be resolved from the
    # environment of whichever process happens to run `curate` (ADR-033). Absent -> not passed,
    # and uscha_top.py falls back to $USERNAME/$USER, then to curate's own default.
    if getattr(args, "human", None):
        cmd += ["--human", args.human]
    # and so does the rerun command (1.91.0, ADR-037): `o` runs what the HUMAN passed at
    # launch and nothing else -- the launcher forwards the string, it never supplies one.
    if getattr(args, "rerun_cmd", None):
        cmd += ["--rerun-cmd", args.rerun_cmd]
    rc = subprocess.call(cmd)
    if rc:
        raise SystemExit(rc)


def settings_without_hook(path):
    """Return (new_settings, removed_count): the user's settings with OUR PreToolUse entries
    dropped and nothing else touched. A foreign hook -- including one in the same group -- is
    preserved; an emptied group disappears rather than being left as an empty shell."""
    if not path.exists():
        return None, 0
    data = load_json(path, "Claude settings.json")
    if not isinstance(data, dict):
        raise InstallError("[install-uscha] Claude settings.json must be an object: %s" % path)
    hooks_data = data.get("hooks")
    if not isinstance(hooks_data, dict):
        return None, 0
    removed = 0
    result = dict(data)
    hooks = dict(hooks_data)
    for event in ("PreToolUse", "Stop"):
        groups = hooks_data.get(event)
        if not isinstance(groups, list):
            continue
        new_groups, event_removed = [], 0
        for group in groups:
            if not isinstance(group, dict):
                new_groups.append(group); continue
            items = group.get("hooks")
            if not isinstance(items, list):
                new_groups.append(group); continue
            keep = []
            for item in items:
                c = item.get("command") if isinstance(item, dict) else None
                if isinstance(c, str) and any(name in c for name in HOOK_NAMES):
                    event_removed += 1
                else:
                    keep.append(item)
            if keep:
                g = dict(group); g["hooks"] = keep; new_groups.append(g)
            elif not items:
                new_groups.append(group)          # was already empty; not ours to prune
        if not event_removed:
            continue
        removed += event_removed
        if new_groups:
            hooks[event] = new_groups
        else:
            hooks.pop(event, None)
    if not removed:
        return None, 0
    if hooks:
        result["hooks"] = hooks
    else:
        result.pop("hooks", None)
    return result, removed


def uninstall_target(target, home, dry_run, operations, force):
    """Remove one target. Refuses on ambiguity instead of guessing: without OUR marker there is
    no proof the files at that root are ours, and deleting a stranger's skills would be a far
    worse bug than leaving ours behind. --force overrides, and says what it assumed."""
    removed, kept = [], []
    if target == "codex":
        root = home / "plugins" / PLUGIN_NAME
        marker_path = root / "uscha-install.json"
        market_path = home / ".agents" / "plugins" / "marketplace.json"
    elif target in SKILL_ROOTS:
        root = home.joinpath(*SKILL_ROOTS[target])
        marker_path = root / "uscha-install.json"
        market_path = None
    else:
        root = home / ".claude"
        marker_path = root / "uscha-install.json"
        market_path = None

    valid, _ = marker_ok(marker_path, target)
    if not valid and not force:
        raise InstallError(
            "[install-uscha] %s: no uscha install marker at %s -- refusing to delete files this "
            "kit cannot prove it wrote. Re-run with --force if you are sure." % (target, marker_path))

    def drop(p, why):
        operations.append({"action": "remove", "path": str(p), "reason": why})
        if p.exists() or p.is_symlink():
            if not dry_run:
                remove_path(p)
            removed.append(str(p))

    if target == "codex":
        drop(root, "codex plugin tree (ours: marker verified)")
        if market_path and market_path.is_file():
            try:
                data = load_json(market_path, "marketplace.json")
                plugins = [p for p in data.get("plugins", []) if p != marketplace_entry()]
                if len(plugins) != len(data.get("plugins", [])):
                    data = dict(data); data["plugins"] = plugins
                    operations.append({"action": "edit", "path": str(market_path),
                                       "reason": "drop the uscha marketplace entry, keep the rest"})
                    if not dry_run:
                        atomic_json(market_path, data)
                    removed.append(str(market_path) + " (entry)")
                else:
                    kept.append(str(market_path) + " (no uscha entry)")
            except InstallError:
                kept.append(str(market_path) + " (unreadable, left untouched)")
    elif target in SKILL_ROOTS:
        for skill in SKILLS:
            drop(root / skill, "uscha skill")
        drop(root / KIT_VERSION_COPY, "kit version beside the installed skills")
        drop(marker_path, "install marker")
    else:
        skills_root = root / "skills"
        for skill in SKILLS:
            drop(skills_root / skill, "uscha skill")
        drop(skills_root / KIT_VERSION_COPY, "kit version beside the installed skills")
        drop(root / "hooks" / HOOK_NAME, "INV-GOLDEN-01 hook")
        drop(root / "hooks" / PR_HOOK_NAME, "ADR-058 PR-gate hook")
        drop(root / "hooks" / STOP_HOOK_NAME, "ADR-069 method-guard Stop hook")
        drop(marker_path, "install marker")
        settings_path = root / "settings.json"
        try:
            new_settings, n = settings_without_hook(settings_path)
        except InstallError:
            new_settings, n = None, 0
            kept.append(str(settings_path) + " (unreadable, left untouched)")
        if n:
            operations.append({"action": "edit", "path": str(settings_path),
                               "reason": "drop %d uscha PreToolUse entry(ies), keep foreign hooks" % n})
            if not dry_run:
                atomic_json(settings_path, new_settings)
            removed.append(str(settings_path) + " (%d hook entry)" % n)
        else:
            kept.append(str(settings_path) + " (no uscha hook entry)")
    return {"removed": removed, "kept": kept}


def cmd_uninstall(args):
    home, operations, result = home_path(args), [], {}
    for target in selected_targets(args.target):
        result[target] = uninstall_target(target, home, args.dry_run, operations, args.force)
    emit({"status": "planned" if args.dry_run else "uninstalled", "dry_run": args.dry_run,
          "home": str(home), "targets": result, "operations": operations,
          "next": ["Run: python install-uscha.py doctor --target %s" % args.target,
                   "Your own files were left alone: only paths this kit wrote are removed."]},
         args.json)


def next_steps(target):
    picked = selected_targets(target)   # resolves both/all so each installed target speaks
    steps = []
    if "codex" in picked: steps.append("Codex: restart or open a new thread, then install/use uscha from the Personal marketplace if needed.")
    if "claude" in picked: steps.append("Claude: restart Claude Code so global skills/hooks are reloaded.")
    labels = {"pi": "pi (Earendil)", "cursor": "Cursor", "copilot": "VS Code / GitHub Copilot",
              "gemini": "Gemini CLI", "cline": "Cline"}
    for name in SKILL_ROOTS:
        if name in picked:
            steps.append("%s: restart it; the 9 uscha-* skills load from ~/%s. INV-GOLDEN-01 is "
                         "advisory there (no blocking pre-tool hook) -- doctor reports golden_guard."
                         % (labels.get(name, name), "/".join(SKILL_ROOTS[name])))
    return steps + ["Run: python install-uscha.py doctor --target %s" % target,
                    "Learn the method: https://uscha.dev"]


def warn_reason(status):
    """WHY a target is WARN, from what target_status already collected (text output only; the JSON
    carries the same data and is unchanged). "not installed" only when there is no readable marker
    AND no kit skill on disk; a marker that is unreadable or names another target reads as such; a
    marker naming another version gives the two versions; then the failing pieces, in check order."""
    installed, source = status.get("installed_version"), status.get("source_version")
    checks = status.get("checks", {})
    present = checks.get("skills_present", [])
    if installed is None and not present:
        return "not installed"
    parts = []
    if installed is None or (installed == source and not checks.get("marker")):
        parts.append("install marker unreadable or mismatched")
    elif installed != source:
        try:
            order = tuple(int(x) for x in installed.split(".")) < tuple(int(x) for x in str(source).split("."))
        except (ValueError, AttributeError):
            order = None
        parts.append("installed %s %s kit %s" % (installed, {True: "<", False: ">", None: "!="}[order], source))
    missing = ["skill " + skill for skill in SKILLS if skill not in present]
    missing += [key for key, value in checks.items()
                if key not in ("skills_present", "marker", "source_version_match", "hook_run_detail") and value is not True]
    if missing:
        parts.append("missing: " + ", ".join(missing))
    parts.extend(dict.fromkeys(checks.get("hook_run_detail", {}).values()))
    return "; ".join(parts) or "install marker unreadable or mismatched"


def emit(data, as_json):
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False)); return
    # uninstall also reports per-target, but with removed/kept instead of health -- match on
    # the SHAPE, not just the key name, or a payload that merely has "targets" crashes here.
    if data.get("status") in ("uninstalled", "planned") and isinstance(data.get("targets"), dict):
        print("Uscha uninstall%s" % ("  (dry-run: nothing was touched)" if data.get("dry_run") else ""))
        for name, res in data["targets"].items():
            print("  %-8s removed %d, left alone %d" % (name, len(res.get("removed", [])), len(res.get("kept", []))))
        for k in res.get("kept", []) if data["targets"] else []:
            print("     kept: %s" % k)
    elif ("targets" in data and isinstance(data["targets"], dict)
            and all(isinstance(v, dict) and "healthy" in v for v in data["targets"].values())):
        print("Uscha %s" % data.get("source_version"))
        for name, status in data["targets"].items():
            why = "" if status["healthy"] else warn_reason(status)
            print("  %s %s%s" % ("OK" if status["healthy"] else "WARN", name, " -- " + why if why else ""))
            if status.get("method_guard") == "advisory":
                print("       method_guard: advisory (no blocking Stop hook on this target; the drift is shown, not enforced)")
            if status.get("legacy_hook_registered"):
                print("       WARN: the retired %s is still registered in settings.json and runs next to the "
                      "kit guard; re-run install to remove it" % LEGACY_HOOK_NAME)
    elif "operations" in data:
        print("Uscha %s: %s (%s operations)" % (data.get("source_version", source_version()), data["status"], len(data["operations"])))
        for operation in data["operations"][:20]: print("  - {action}: {path}".format(**operation))
    else:
        print("Uscha %s" % data.get("source_version", source_version()))


def build_parser():
    parser = argparse.ArgumentParser(description="Install/update Uscha for Codex and Claude machines")
    sub = parser.add_subparsers(dest="cmd", required=True)
    version = sub.add_parser("version", help="show source version and supported targets"); version.add_argument("--json", action="store_true"); version.set_defaults(func=cmd_version)
    install = sub.add_parser("install", help="install Uscha globally for a machine")
    install.add_argument("--target", choices=list(TARGETS) + ["both", "all"], default="both"); install.add_argument("--mode", choices=["copy", "link"], default="copy"); install.add_argument("--home"); install.add_argument("--dry-run", action="store_true"); install.add_argument("--json", action="store_true"); install.set_defaults(func=cmd_install)
    doctor = sub.add_parser("doctor", help="check installed Uscha presence, registrations, and version drift")
    doctor.add_argument("--target", choices=list(TARGETS) + ["both", "all"], default="both"); doctor.add_argument("--home"); doctor.add_argument("--json", action="store_true"); doctor.set_defaults(func=cmd_doctor)
    init = sub.add_parser("init", help="prepare a repo with Uscha config/templates")
    init.add_argument("--repo", default="."); init.add_argument("--force", action="store_true", help="replace differing init files deliberately"); init.add_argument("--dry-run", action="store_true"); init.add_argument("--json", action="store_true")
    init.add_argument("--language", help="language tag written to both language.conversation and language.artifacts (ADR-064)")
    init.add_argument("--conversation-language", help="language.conversation only; overrides --language for that setting")
    init.add_argument("--artifacts-language", help="language.artifacts only; overrides --language for that setting")
    init.set_defaults(func=cmd_init)
    uninstall = sub.add_parser("uninstall", help="remove what this kit installed, and nothing else")
    uninstall.add_argument("--target", choices=list(TARGETS) + ["both", "all"], default="both")
    uninstall.add_argument("--home"); uninstall.add_argument("--dry-run", action="store_true")
    uninstall.add_argument("--json", action="store_true")
    uninstall.add_argument("--force", action="store_true",
                           help="remove even without an install marker (you assert the files are ours)")
    uninstall.set_defaults(func=cmd_uninstall)
    mirador = sub.add_parser("mirador", help="render + open the project's mirador dashboard from QA-LEDGER.json")
    mirador.add_argument("--ledger", default="QA-LEDGER.json", help="ledger to read (default: the QA-LEDGER.json convention)")
    mirador.add_argument("--out", default="mirador.html")
    mirador.add_argument("--watch", action="store_true", help="live second-screen view: re-render every --interval seconds")
    mirador.add_argument("--interval", type=int, default=30)
    mirador.add_argument("--no-open", action="store_true", help="write the file but do not open a browser")
    mirador.add_argument("--open", dest="force_open", action="store_true",
                         help="open the browser even if mirador.html already existed (you closed the tab)")
    mirador.set_defaults(func=cmd_mirador)
    top = sub.add_parser("top", help="live terminal board of the project's obligations, read from QA-LEDGER.json")
    top.add_argument("--ledger", default="QA-LEDGER.json", help="ledger to read (default: the QA-LEDGER.json convention)")
    top.add_argument("--once", action="store_true", help="print one plain frame and exit (implied without a TTY)")
    top.add_argument("--refresh", type=float, default=2.0, help="seconds between mtime polls of the ledger (default: 2, floor 0.5); `r` still forces a re-read")
    top.add_argument("--human", default=None, help="who is at the keyboard: the name recorded on every verdict this session writes (default: $USERNAME/$USER, then `curate`'s own default)")
    top.add_argument("--rerun-cmd", default=None, help="the shell command `o` reruns in the first configured repo (e.g. \"pytest -q\"); never guessed and never read from config -- without it `o` is inert. The engine's own `snapshot` ingests the report afterwards, red runs included")
    top.add_argument("--json", action="store_true", help="print the engine's read-only `top --json` contract instead of rendering it")
    top.set_defaults(func=cmd_top)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except InstallError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
