import json
import os
import pathlib
import subprocess
import sys
import tempfile

installer = pathlib.Path(sys.argv[1])


def run(*args):
    return subprocess.run(
        [sys.executable, str(installer), *map(str, args)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")


with tempfile.TemporaryDirectory(prefix="uscha-installer-p0-d-") as tmp:
    root = pathlib.Path(tmp)
    repo = root / "repo-symlink"
    outside = root / "outside-sentinel.json"
    repo.mkdir()
    outside.write_bytes(b"outside-sentinel\n")
    (repo / "uscha.config.json").symlink_to(outside)
    before = outside.read_bytes()

    result = run("init", "--repo", repo, "--force", "--json")

    assert result.returncode != 0, (result.returncode, result.stdout, result.stderr)
    assert "traceback" not in result.stderr.lower(), result.stderr
    assert outside.read_bytes() == before, "managed-target symlink modified outside sentinel"
    assert (repo / "uscha.config.json").is_symlink(), "managed-target symlink was replaced"
    for name in ("CLAUDE.md", "CONSTITUTION.md", ".gitattributes"):
        assert not (repo / name).exists(), (name, "init wrote after symlink hazard")
    broken_repo = root / "repo-broken-symlink"
    broken_repo.mkdir()
    missing_outside = root / "missing-outside-sentinel.json"
    broken_target = broken_repo / "uscha.config.json"
    broken_target.symlink_to(missing_outside)
    result = run("init", "--repo", broken_repo, "--force", "--json")
    assert result.returncode != 0, (result.returncode, result.stdout, result.stderr)
    assert broken_target.is_symlink(), "broken managed-target symlink was replaced"
    assert not missing_outside.exists(), "broken symlink target was created outside repo"
    for name in ("CLAUDE.md", "CONSTITUTION.md", ".gitattributes"):
        assert not (broken_repo / name).exists(), (name, "init wrote after broken symlink hazard")
    print("P0-D RED/GREEN 1: init rejects existing and broken managed-target symlinks without writes")

    repo = root / "repo-late-conflict"
    repo.mkdir()
    conflict = repo / ".gitattributes"
    conflict.write_bytes(b"late-conflict-sentinel\n")
    before = conflict.read_bytes()

    result = run("init", "--repo", repo, "--json")

    assert result.returncode != 0, (result.returncode, result.stdout, result.stderr)
    assert conflict.read_bytes() == before, "late conflict was modified"
    for name in ("uscha.config.json", "CLAUDE.md", "CONSTITUTION.md"):
        assert not (repo / name).exists(), (name, "written before late conflict discovery")
    dry_repo = root / "repo-init-dry-run"
    result = run("init", "--repo", dry_repo, "--dry-run", "--json")
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
    assert not dry_repo.exists(), "init dry-run wrote the repository"
    print("P0-D RED/GREEN 2: late init conflict prevents all earlier writes; dry-run stays write-free")

    fault = root / "codex-marker-fault"
    fault.mkdir()
    (fault / "sitecustomize.py").write_text(r"""
import os

_replace = os.replace
_failed = False


def fail_at_codex_marker(source, target):
    global _failed
    normalized = os.path.normcase(os.path.normpath(os.fspath(target)))
    suffix = os.path.normcase(os.path.normpath(os.path.join(".agents", "skills", "uscha-install.json")))
    if not _failed and normalized.endswith(suffix):
        _failed = True
        with open(os.environ["USCHA_FAULT_WITNESS"], "w", encoding="utf-8", newline="\n") as handle:
            handle.write("late\n")
        raise OSError("deterministic late Codex marker failure")
    return _replace(source, target)


os.replace = fail_at_codex_marker
""", encoding="utf-8", newline="\n")

    marketplace_bytes = (b'{\n  "name": "personal", "interface": {"displayName": "Mine"},\n'
                         b'  "plugins": [{"name":"other","source":{"source":"local","path":"./plugins/other"},'
                         b'"policy":{"installation":"AVAILABLE","authentication":"ON_INSTALL"},"category":"Productivity"}]\n}\n')

    for prior_marketplace in (marketplace_bytes, None):
        label = "existing" if prior_marketplace is not None else "absent"
        home = root / ("home-codex-rollback-" + label)
        plugin = home / "plugins" / "uscha"
        market = home / ".agents" / "plugins" / "marketplace.json"
        plugin.mkdir(parents=True)
        (plugin / "sentinel.bin").write_bytes(b"prior-plugin-tree\x00\xff")
        if prior_marketplace is not None:
            market.parent.mkdir(parents=True)
            market.write_bytes(prior_marketplace)
        before_plugin = sorted((p.relative_to(plugin).as_posix(), p.read_bytes())
                               for p in plugin.rglob("*") if p.is_file())
        witness = fault / ("witness-" + label + ".txt")
        env = os.environ.copy()
        env["PYTHONPATH"] = str(fault)
        env["USCHA_FAULT_WITNESS"] = str(witness)

        result = subprocess.run(
            [sys.executable, str(installer), "install", "--target", "codex",
             "--home", str(home), "--json"], stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)

        assert result.returncode != 0, (label, result.returncode, result.stdout, result.stderr)
        assert witness.read_text(encoding="utf-8") == "late\n", (label, "fault not reached")
        after_plugin = sorted((p.relative_to(plugin).as_posix(), p.read_bytes())
                              for p in plugin.rglob("*") if p.is_file())
        assert after_plugin == before_plugin, (label, "prior plugin tree not restored")
        if prior_marketplace is None:
            assert not market.exists(), "new marketplace remained after rollback"
            assert not (home / ".agents").exists(), "new marketplace directories remained after rollback"
        else:
            assert market.read_bytes() == prior_marketplace, "marketplace bytes not restored"
        assert not list((home / "plugins").glob(".uscha.*-*")), (label, "Codex transaction residue")
        assert not list(home.glob(".uscha-*")), (label, "Codex transaction residue in HOME")
    print("P0-D RED/GREEN 3: late Codex marker failure restores plugin and marketplace states")

    home = root / "home-claude-narrow-matcher"
    result = run("install", "--target", "claude", "--home", home, "--json")
    assert result.returncode == 0, (result.stdout, result.stderr)
    settings_path = home / ".claude" / "settings.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    canonical = settings["hooks"]["PreToolUse"][-1]
    canonical["matcher"] = "Write"
    settings["theme"] = "sentinel"
    settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8", newline="\n")

    result = run("doctor", "--target", "claude", "--home", home, "--json")
    assert result.returncode != 0, "doctor accepted exact command under a narrow matcher"

    result = run("install", "--target", "claude", "--home", home, "--json")
    assert result.returncode == 0, (result.stdout, result.stderr)
    result = run("install", "--target", "claude", "--home", home, "--json")
    assert result.returncode == 0, (result.stdout, result.stderr)
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    groups = settings["hooks"]["PreToolUse"]
    commands = [item.get("command") for group in groups if group.get("matcher") == "*"
                for item in group.get("hooks", []) if item.get("type") == "command"
                and "block-approved-writes.py" in item.get("command", "")]
    assert len(commands) == 1, (groups, "canonical matcher registration count")
    assert settings["theme"] == "sentinel", "unrelated Claude settings were not preserved"
    assert any(group.get("matcher") == "Write" for group in groups), "narrow registration was removed"
    result = run("doctor", "--target", "claude", "--home", home, "--json")
    assert result.returncode == 0, (result.stdout, result.stderr)
    print("P0-D RED/GREEN 4: narrow hook matcher requires one canonical registration")

    malformed_settings = [
        ("root-list", []),
        ("hooks-scalar", {"hooks": 7}),
        ("pretool-scalar", {"hooks": {"PreToolUse": 7}}),
        ("group-list", {"hooks": {"PreToolUse": [[]]}}),
        ("group-hooks-scalar", {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": 7}]}}),
        ("item-list", {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [[]]}]}}),
    ]
    for label, payload in malformed_settings:
        home = root / ("home-malformed-" + label)
        claude = home / ".claude"
        settings_path = claude / "settings.json"
        claude.mkdir(parents=True)
        original = (json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")
        settings_path.write_bytes(original)
        before_paths = sorted(p.relative_to(home).as_posix() for p in home.rglob("*"))

        result = run("install", "--target", "claude", "--home", home, "--json")

        assert result.returncode != 0, (label, result.stdout, result.stderr)
        assert "traceback" not in result.stderr.lower(), (label, result.stderr)
        assert settings_path.read_bytes() == original, (label, "settings bytes changed")
        after_paths = sorted(p.relative_to(home).as_posix() for p in home.rglob("*"))
        assert after_paths == before_paths, (label, before_paths, after_paths)
    print("P0-D RED/GREEN 5: malformed settings shapes fail cleanly without writes")
