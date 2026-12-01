import json
import pathlib
import subprocess
import sys
import tempfile

engine = pathlib.Path(sys.argv[1])


def run(*args):
    return subprocess.run(
        [sys.executable, str(engine), *map(str, args)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")


cases = [
    ("checkstyle", "maven", "--checkstyle", "checkstyle.xml",
     '<checkstyle><file name="src/A.java"><error line="1" severity="error" source="Rule"/></file></checkstyle>',
     '<checkstyle/>', '<pmd/>', '<checkstyle>',
     '<checkstyle><file name="src/A"><error line="oops" severity="error" source="Rule"/></file></checkstyle>'),
    ("golangci", "go", "--golangci", "golangci.xml",
     '<checkstyle><file name="pkg/a.go"><error line="1" severity="error" source="Rule"/></file></checkstyle>',
     '<checkstyle/>', '<pmd/>', '<checkstyle>',
     '<checkstyle><file name="src/A"><error line="oops" severity="error" source="Rule"/></file></checkstyle>'),
    ("detekt", "gradle", "--detekt", "detekt.xml",
     '<checkstyle><file name="src/A.kt"><error line="1" severity="error" source="Rule"/></file></checkstyle>',
     '<checkstyle/>', '<pmd/>', '<checkstyle>',
     '<checkstyle><file name="src/A"><error line="oops" severity="error" source="Rule"/></file></checkstyle>'),
    ("swiftlint", "swift", "--swiftlint", "swiftlint.xml",
     '<checkstyle><file name="Sources/A.swift"><error line="1" severity="error" source="Rule"/></file></checkstyle>',
     '<checkstyle/>', '<pmd/>', '<checkstyle>',
     '<checkstyle><file name="src/A"><error line="oops" severity="error" source="Rule"/></file></checkstyle>'),
    ("pmd", "maven", "--pmd", "pmd.xml",
     '<pmd><file name="src/A.java"><violation beginline="1" priority="1" rule="Rule"/></file></pmd>',
     '<pmd/>', '<checkstyle/>', '<pmd>',
     '<pmd><file name="src/A.java"><violation beginline="1" priority="oops" rule="Rule"/></file></pmd>'),
    ("spotbugs", "maven", "--spotbugs", "spotbugs.xml",
     '<BugCollection><BugInstance type="BUG" priority="1" category="CORRECTNESS"><SourceLine sourcepath="A.java" start="1"/></BugInstance></BugCollection>',
     '<BugCollection/>', '<checkstyle/>', '<BugCollection>',
     '<BugCollection><BugInstance type="BUG" priority="oops" category="CORRECTNESS"/></BugCollection>'),
    ("eslint", "node", "--eslint", "eslint.json",
     '[{"filePath":"src/a.js","messages":[{"ruleId":"rule","severity":2,"line":1}]}]',
     '[]', '{}', '{', '[{"filePath":"src/a.js","messages":{}}]'),
    ("sarif", "dotnet", "--sarif", "analysis.sarif",
     '{"version":"2.1.0","runs":[{"results":[{"ruleId":"CA1","level":"error"}]}]}',
     '{"version":"2.1.0","runs":[]}', '[]', '{',
     '{"version":"2.1.0","runs":[{"results":{}}]}'),
    ("clippy", "rust", "--clippy", "clippy.json",
     '{"reason":"compiler-message","message":{"message":"needless return","level":"warning","code":{"code":"clippy::needless_return"},"spans":[{"file_name":"src/lib.rs","line_start":1,"is_primary":true}]}}',
     '', '[]', '{',
     '{"reason":"compiler-message","message":{"message":"bad spans","level":"warning","code":null,"spans":"not-an-array"}}'),

]

with tempfile.TemporaryDirectory(prefix="uscha-p0-b-") as tmp:
    root = pathlib.Path(tmp)
    for family, repo_type, flag, report_name, finding, empty, wrong, malformed, nested in cases:
        repo = root / family
        repo.mkdir()
        report = repo / report_name
        config = root / f"{family}.config.json"
        ledger = root / f"{family}.ledger.json"
        config.write_text(json.dumps({
            "defaults": {"severity_gate": ["BLOCKER", "CRITICAL", "HIGH"]},
            "repos": [{"name": family, "path": str(repo), "type": repo_type}],
            "integration": {"enabled": False},
        }), encoding="utf-8")
        result = run("init", "--config", config, "--out", ledger)
        assert result.returncode == 0, (family, "init", result.stderr)
        report.write_text(finding, encoding="utf-8")
        result = run("ingest-gate", "--ledger", ledger, "--repo", family,
                     "--iteration", "1", flag, report)
        assert result.returncode == 0, (family, "seed red", result.stdout, result.stderr)
        before = ledger.read_bytes()
        invalid_cases = [("malformed", malformed), ("wrong shape", wrong),
                         ("invalid fields", nested)]
        if family == "clippy":
            invalid_cases.extend([
                ("missing diagnostic code", '{"reason":"compiler-message","message":{"message":"bad code","level":"warning","spans":[]}}'),
                ("invalid primary span", '{"reason":"compiler-message","message":{"message":"bad location","level":"warning","code":null,"spans":[{"file_name":"src/lib.rs","line_start":false,"is_primary":true}]}}'),
            ])
        for label, invalid in invalid_cases:
            report.write_text(invalid, encoding="utf-8")
            result = run("ingest-gate", "--ledger", ledger, "--repo", family,
                         "--iteration", "2", flag, report)
            assert result.returncode == 2, (family, label, result.returncode,
                                            result.stdout, result.stderr)
            assert "invalid" in result.stderr.lower(), (family, label, result.stderr)
            assert ledger.read_bytes() == before, (family, label, "ledger mutated")
        valid_clean = [("valid empty", empty)]
        if family == "clippy":
            valid_clean.extend([
                ("valid no-span summary", '{"reason":"compiler-message","message":{"message":"1 warning emitted","level":"warning","code":null,"spans":[]}}'),
                ("valid Cargo summary", '{"reason":"build-finished","success":true}'),
            ])
        for label, clean in valid_clean:
            report.write_text(clean, encoding="utf-8")
            result = run("ingest-gate", "--ledger", ledger, "--repo", family,
                         "--iteration", "2", flag, report)
            assert result.returncode == 0, (family, label, result.stdout, result.stderr)
        print(f"P0-B ok: {family} malformed/wrong-shape/invalid-field fail closed; valid empty/noise accepted")
