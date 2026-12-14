import json
import os
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest.mock import patch

from git_pathcheck import ScanError, annotation, find_issues, tracked_paths


class PathTests(unittest.TestCase):
    def assert_conflict(self, paths, code, expected):
        for order in (paths, reversed(paths)):
            issues = find_issues(iter(order))
            self.assertEqual([issue.code for issue in issues], [code])
            self.assertCountEqual(issues[0].paths, expected)

    def test_distinct_names_and_repeated_entries(self):
        self.assertEqual(
            find_issues(
                [
                    "src/한글.py",
                    "src/한글.py",
                    "tests/한글.py",
                    "src/한글2.py",
                    "my docs/guide.md",
                    ".config",
                    "com10.txt",
                    "auxiliary",
                    "conifer",
                ]
            ),
            [],
        )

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

    def test_windows_alias_in_parent_directory(self):
        issues = find_issues(["Docs. /readme", "docs/README"])
        self.assertEqual(
            [(i.code, i.paths) for i in issues],
            [
                ("collision", ("Docs. ", "docs")),
                ("collision", ("Docs. /readme", "docs/README")),
                ("trailing", ("Docs. ",)),
            ],
        )

    def test_annotation_escapes_command_data(self):
        self.assertEqual(
            annotation("invalid", "50%\r\nnotes"),
            "::error title=git-pathcheck [invalid]::50%25%0D%0Anotes",
        )

    def test_non_utf8_path_reports_offending_name(self):
        with patch("git_pathcheck.git", side_effect=[b"abc123\n", b"good\0bad\xff\0"]):
            with self.assertRaises(ScanError) as error:
                tracked_paths(".", "HEAD")
        self.assertIn(r"bad\xff", str(error.exception))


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

    def run_cli(self, *args, env=None):
        script = Path(__file__).resolve().with_name("git_pathcheck.py")
        return subprocess.run(
            [sys.executable, str(script), *args], cwd=self.repo, capture_output=True, env=env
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

    def test_literal_pathspec_mode_still_checks_entire_index(self):
        (self.repo / "from-root.md").touch()
        self.git("add", "from-root.md")
        (self.repo / "nested").mkdir()
        env = dict(os.environ, GIT_LITERAL_PATHSPECS="1")
        result = self.run_cli("--json", "nested", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["checked"], 1)

    def test_unmerged_index_counts_each_path_once(self):
        blob = self.git("hash-object", "-w", "--stdin")
        records = [b"100644 " + blob + b" %d\tconflict.txt\n" % i for i in (1, 2, 3)]
        self.git("update-index", "--index-info", data=b"".join(records))
        result = self.run_cli("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"checked": 1, "issues": []})

    def test_github_output_and_exclusive_formats(self):
        blob = self.git("hash-object", "-w", "--stdin")
        entry = b"100644 " + blob + b"\t"
        self.git("update-index", "--index-info", data=entry + b"X%\n" + entry + b"x%\n")
        result = self.run_cli("--github")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"::error title=git-pathcheck [collision]::'X%25' | 'x%25'", result.stdout)
        self.assertEqual(self.run_cli("--json", "--github").returncode, 2)


if __name__ == "__main__":
    unittest.main()
