import json
import os
import pathlib
import subprocess
import sys
import tempfile

engine = pathlib.Path(sys.argv[1])


def run(*args):
    return subprocess.run(
        [sys.executable, str(engine), *map(str, args)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")


# 2.10.0 (ADR-055): a report becomes evidence only when a recorded test-run wrote it. The kit's
# tests/_witness.py stashes the hand-placed report and declares a command that restores it, so the
# engine's own before/after hash sees it born of the run.
sys.path.insert(0, str(engine.parents[3] / "tests"))
from _witness import prepare as _witness_prepare
from _witness import rstep_argv as _rstep_argv
from _witness import floor_complete as _floor_complete


def floor(ledger, name):
    """2.25.0 (ADR-070): pr-ready also asks for the completion floor; this block measures staleness, so it gives the repo
    the judgment-day and improve passes the floor wants (code-review's was logged by the block)."""
    _floor_complete(str(engine), os.getcwd(), str(ledger), name, None)


def witnessed(ledger, name):
    _witness_prepare(str(engine), str(ledger), name)
    return run("test-run", "--ledger", ledger, "--repo", name)


def check_layout(root, name, repo_type, source_rel, report_rel):
    repo = root / name
    source = repo / source_rel
    report = repo / report_rel
    source.parent.mkdir(parents=True, exist_ok=True)
    report.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("source\n", encoding="utf-8")
    report.write_text(
        '<testsuite tests="1" failures="0" errors="0" skipped="0"/>\n',
        encoding="utf-8")
    base_ns = 1_700_000_000_000_000_000
    os.utime(source, ns=(base_ns, base_ns))
    os.utime(report, ns=(base_ns + 5_000_000_000,
                         base_ns + 5_000_000_000))

    config = root / f"{name}.config.json"
    ledger = root / f"{name}.ledger.json"
    config.write_text(json.dumps({
        "defaults": {"qa_tools_order": ["code-review"]},
        "repos": [{"name": name, "path": str(repo), "type": repo_type}],
        "integration": {"enabled": False},
    }), encoding="utf-8")

    result = run("init", "--config", config, "--out", ledger)
    assert result.returncode == 0, (name, "init", result.stdout, result.stderr)
    result = witnessed(ledger, name)
    assert result.returncode == 0, (name, "fresh snapshot", result.stdout, result.stderr)
    result = run(*_rstep_argv(str(engine), os.getcwd(), [
        "log-step", "--ledger", str(ledger), "--repo", name, "--tool", "code-review",
        "--iteration", "1", "--gated-reported", "0", "--files-changed", "0"]))
    assert result.returncode == 0, (name, "log-step", result.stdout, result.stderr)
    floor(ledger, name)
    result = run("phase", "--ledger", ledger, "--repo", name,
                 "--require", "pr-ready")
    assert result.returncode == 0, (name, "fresh pr-ready", result.stdout, result.stderr)

    os.utime(source, ns=(base_ns + 10_000_000_000,
                         base_ns + 10_000_000_000))
    result = run("snapshot", "--ledger", ledger, "--repo", name)
    assert result.returncode == 0, (name, "stale snapshot", result.stdout, result.stderr)
    assert "stale" in result.stdout.lower(), (name, "stale snapshot diagnostic", result.stdout)
    latest = json.loads(ledger.read_text(encoding="utf-8"))["repos"][name]["snapshots"][-1]["tests"]
    assert latest["report_found"] is True and latest["freshness"]["status"] == "stale", latest
    assert latest["reports"] and latest["reports"][0]["path"], latest
    result = run("phase", "--ledger", ledger, "--repo", name,
                 "--require", "pr-ready")
    assert result.returncode == 1, (name, "stale pr-ready veto", result.stdout, result.stderr)
    assert "stale" in (result.stdout + result.stderr).lower(), (name, "stale phase diagnostic", result.stdout, result.stderr)

    os.utime(report, ns=(base_ns + 15_000_000_000,
                         base_ns + 15_000_000_000))
    result = run("snapshot", "--ledger", ledger, "--repo", name)
    assert result.returncode == 0, (name, "recovered snapshot", result.stdout, result.stderr)
    result = run("phase", "--ledger", ledger, "--repo", name,
                 "--require", "pr-ready")
    assert result.returncode == 0, (name, "recovered pr-ready", result.stdout, result.stderr)
    print(f"P0-C ok: {repo_type} fresh -> stale veto -> regenerated recovery")


def check_report_only_compatibility(root):
    name = "report-only"
    repo = root / name
    report = repo / "reports" / "junit.xml"
    ignored = repo / "vendor" / "ignored.py"
    report.parent.mkdir(parents=True)
    ignored.parent.mkdir(parents=True)
    report.write_text(
        '<testsuite tests="1" failures="0" errors="0" skipped="0"/>\n',
        encoding="utf-8")
    ignored.write_text("generated dependency\n", encoding="utf-8")
    config = root / f"{name}.config.json"
    ledger = root / f"{name}.ledger.json"
    config.write_text(json.dumps({
        "defaults": {"qa_tools_order": ["code-review"]},
        "repos": [{"name": name, "path": str(repo), "type": "python"}],
        "integration": {"enabled": False},
    }), encoding="utf-8")
    result = run("init", "--config", config, "--out", ledger)
    assert result.returncode == 0, (name, "init", result.stdout, result.stderr)
    _witness_prepare(str(engine), str(ledger), name)
    for args in (
        ("test-run", "--ledger", ledger, "--repo", name),
        tuple(_rstep_argv(str(engine), os.getcwd(), [
            "log-step", "--ledger", str(ledger), "--repo", name, "--tool", "code-review",
            "--iteration", "1", "--gated-reported", "0", "--files-changed", "0"])),
    ):
        result = run(*args)
        assert result.returncode == 0, (name, args[0], result.stdout, result.stderr)
    floor(ledger, name)
    latest = json.loads(ledger.read_text(encoding="utf-8"))["repos"][name]["snapshots"][-1]["tests"]
    assert latest["freshness"]["status"] == "unknown-no-sources", latest
    result = run("phase", "--ledger", ledger, "--repo", name,
                 "--require", "pr-ready")
    assert result.returncode == 0, (name, "compatibility", result.stdout, result.stderr)
    print("P0-C ok: report-only repo stays usable with explicit unknown-no-sources provenance")


with tempfile.TemporaryDirectory(prefix="uscha-p0-c-") as tmp:
    root = pathlib.Path(tmp)
    check_layout(root, "python-layout", "python", "src/app.py", "reports/junit.xml")
    check_layout(root, "maven-layout", "maven", "src/test/java/AppTest.java",
                 "target/surefire-reports/TEST-AppTest.xml")
    check_report_only_compatibility(root)
