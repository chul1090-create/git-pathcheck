"""Integration tests for tree scans and baseline comparisons."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("git"), "Git is required for revision tests")
class RevisionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="revision check ")
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "core.ignoreCase", "false")
        self.blob = self.git("hash-object", "-w", "--stdin")

    def git(self, *args, data=b""):
        return (
            subprocess.run(
                ["git", *args], cwd=self.repo, input=data, capture_output=True, check=True
            )
            .stdout.decode("ascii")
            .strip()
        )

    def stage(self, *paths):
        # Never check these names out, even on a case-sensitive volume.
        self.git("read-tree", "--empty")
        entries = "".join(f"100644 {self.blob}\t{p}\0" for p in paths)
        self.git("update-index", "-z", "--index-info", data=entries.encode())

    def commit(self, *paths):
        self.stage(*paths)
        return self.git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgSign=false",
            "commit-tree",
            self.git("write-tree"),
            "-m",
            "Test paths",
        )

    def scan(self, status, *args):
        script = Path(__file__).resolve().with_name("git_pathcheck.py")
        result = subprocess.run(
            [sys.executable, str(script), "--json", *args], cwd=self.repo, capture_output=True
        )
        self.assertEqual(result.returncode, status, result.stderr)
        if status == 2:
            self.assertTrue(result.stderr)
            self.assertNotIn(b"Traceback", result.stderr)
            return
        return json.loads(result.stdout)

    def test_ref_uses_whole_tree_from_subdirectory(self):
        self.git("update-ref", "HEAD", self.commit("README", "readme", "sub/file"))
        self.stage("sub/file")
        (self.repo / "sub").mkdir()
        report = self.scan(1, "--ref", "HEAD", "sub")
        self.assertEqual(report["checked"], 3)
        self.assertEqual(report["issues"], [{"code": "collision", "paths": ["README", "readme"]}])
        self.assertEqual(self.scan(0, "sub")["checked"], 1)

    def test_baseline_ignores_unchanged_and_shrinking_groups_in_index(self):
        base = self.commit("A", "a", "DOC", "Doc", "doc")
        self.stage("A", "a", "Doc", "doc")
        report = self.scan(0, "--baseline", base)
        self.assertEqual(report["suppressed"], 2)
        self.assertEqual(report["checked"], 4)
        self.assertEqual(report["issues"], [])

    def test_compare_two_commits_with_enlarged_replaced_and_new_groups(self):
        base = self.commit("A", "a", "DOC", "doc", "LOG", "log")
        target = self.commit("A", "a", "DOC", "Doc", "doc", "Log", "log", "B", "b")
        self.stage("unrelated")
        report = self.scan(1, "--baseline", base, "--ref", target)
        self.assertEqual(report["checked"], 9)
        self.assertEqual(report["suppressed"], 1)
        self.assertCountEqual(
            [i["paths"] for i in report["issues"]],
            [["DOC", "Doc", "doc"], ["Log", "log"], ["B", "b"]],
        )

    def test_changed_issue_kind_is_new(self):
        base = self.commit("App", "app")
        self.stage("App", "app/main")
        report = self.scan(1, "--baseline", base)
        self.assertEqual(report["suppressed"], 0)
        self.assertEqual([i["code"] for i in report["issues"]], ["file-directory"])

    def test_invalid_revisions(self):
        for flag in ("--ref", "--baseline"):
            for rev in ("missing-revision", "--help", self.blob):
                with self.subTest(flag=flag, rev=rev):
                    self.scan(2, f"{flag}={rev}")

    def test_bare_repository_requires_explicit_ref(self):
        self.git("update-ref", "HEAD", self.commit("D", "d"))
        self.git("clone", "-q", "--local", "--bare", ".", "mirror.git")
        self.scan(2, "mirror.git")
        report = self.scan(1, "--ref", "HEAD", "mirror.git")
        self.assertEqual(report["checked"], 2)
        self.assertEqual(report["issues"][0]["paths"], ["D", "d"])


if __name__ == "__main__":
    unittest.main()
