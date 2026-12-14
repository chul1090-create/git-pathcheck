import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest

from git_pathcheck import find_issues


class PathTests(unittest.TestCase):
    def assert_conflict(self, paths, code, expected):
        for order in (paths, reversed(paths)):
            issues = find_issues(iter(order))
            self.assertEqual([issue.code for issue in issues], [code])
            self.assertCountEqual(issues[0].paths, expected)

    def test_distinct_names_and_repeated_entries(self):
        self.assertEqual(find_issues([
            "src/한글.py", "src/한글.py", "tests/한글.py", "src/한글2.py",
            "my docs/guide.md", ".config", "com10.txt", "auxiliary", "conifer",
        ]), [])

    def test_case_and_unicode_equivalence(self):
        for left, right in [
            ("README.md", "readme.MD"),
            ("straße", "STRASSE"),
            ("한글.txt", unicodedata.normalize("NFD", "한글.txt")),
            ("docs/É.md", "docs/e\u0301.MD"),
        ]:
            with self.subTest(left=left, right=right):
                self.assert_conflict([left, right], "collision", [left, right])

    def test_shared_directories_report_once_at_conflicting_component(self):
        self.assert_conflict(
            ["Docs/a", "docs/b", "Docs/c", "docs/d"], "collision", ["Docs", "docs"]
        )

    def test_file_versus_directory(self):
        self.assert_conflict(
            ["src/Setup", "src/setup/main.py"], "file-directory", ["src/Setup", "src/setup"]
        )
        self.assert_conflict(["a", "a/b"], "file-directory", ["a"])

    def test_windows_names(self):
        cases = {
            "reserved": ["con", "PrN.md", "AUX", "Nul.tar.gz", "com1.ext", "LPT9", "COM¹.log"],
            "invalid": [f"bad{c}name" for c in '<>:"\\|?*\t\n\x01\x1f'],
            "trailing": ["name.", "name "],
        }
        for code, names in cases.items():
            for name in names:
                with self.subTest(name=name):
                    issues = find_issues([name])
                    self.assertEqual([(i.code, i.paths) for i in issues], [(code, (name,))])

    def test_invalid_ancestor(self):
        self.assertIn("reserved", [i.code for i in find_issues(["src/COM2/file.txt"])])

    def test_nested_conflicts(self):
        paths = ["Docs/ko/a", "docs/ko/b", "DOCS/ko/c"]
        self.assert_conflict(paths, "collision", ["DOCS", "Docs", "docs"])


@unittest.skipUnless(shutil.which("git"), "Git is required for CLI tests")
class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="path check ")
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "core.ignoreCase", "false")

    def git(self, *args, data=b""):
        return subprocess.run(
            ["git", *args], cwd=self.repo, input=data, capture_output=True, check=True
        ).stdout.strip()

    def run_cli(self, *args):
        script = Path(__file__).resolve().with_name("git_pathcheck.py")
        return subprocess.run(
            [sys.executable, str(script), *args], cwd=self.repo, capture_output=True
        )

    def test_index_only_and_json(self):
        # Stage names directly so even a case-insensitive filesystem can run this test.
        blob = self.git("hash-object", "-w", "--stdin")
        entry = b"100644 " + blob + b"\t"
        self.git("update-index", "--index-info", data=entry + b"README.md\n")
        (self.repo / "readme.md").touch()
        clean = self.run_cli("--json")
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.assertEqual(json.loads(clean.stdout)["issues"], [])

        self.git("update-index", "--index-info", data=entry + b"readme.md\n")
        result = self.run_cli("--json", str(self.repo))
        self.assertEqual(result.returncode, 1, result.stderr)
        issues = json.loads(result.stdout)["issues"]
        self.assertEqual([i["code"] for i in issues], ["collision"])
        self.assertCountEqual(issues[0]["paths"], ["README.md", "readme.md"])

    def test_missing_directory(self):
        result = self.run_cli(str(self.repo / "missing"))
        self.assertEqual(result.returncode, 2)
        self.assertTrue(result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_hangul_from_subdirectory(self):
        self.git("config", "core.precomposeUnicode", "false")
        entry = b"100644 " + self.git("hash-object", "-w", "--stdin") + b"\t"
        names = ["한글.txt", unicodedata.normalize("NFD", "한글.txt")]
        data = b"".join(entry + name.encode() + b"\0" for name in names)
        self.git("update-index", "-z", "--index-info", data=data)
        (self.repo / "sub").mkdir()
        result = self.run_cli("--json", "sub")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertCountEqual(json.loads(result.stdout)["issues"][0]["paths"], names)
        self.assertIn(b"non-NFC", self.run_cli("sub").stdout)


if __name__ == "__main__":
    unittest.main()
