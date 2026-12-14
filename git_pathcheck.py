#!/usr/bin/env python3
"""Find cross-platform checkout problems in a Git index or tree."""

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass

__version__ = "0.1.0"

DEVICE = re.compile(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]", re.I | re.ASCII)
INVALID = re.compile(r'[<>:"\\|?*\x00-\x1f]')
HINTS = {
    "collision": "Use one spelling for a directory or give distinct files different names.",
    "file-directory": "Rename the file or the directory so their names stay distinct.",
    "reserved": "Replace the Windows device name, including when it has an extension.",
    "invalid": "Remove the Windows-incompatible character.",
    "trailing": "Remove trailing spaces and periods.",
}


@dataclass(frozen=True, order=True)
class Issue:
    code: str
    paths: tuple[str, ...]


def comparison_key(part: str) -> str:
    """Approximate case, normalization and Windows trailing-name aliases."""
    spelling = unicodedata.normalize("NFC", part.rstrip(" ."))
    return unicodedata.normalize("NFC", spelling.casefold())


def find_issues(paths: Iterable[str]) -> list[Issue]:
    """Check Git-style relative paths, including each parent directory."""
    entries: dict[str, set[tuple[str, bool]]] = defaultdict(set)
    issues = []
    for path in paths:
        prefix = key = ""
        for part in path.split("/"):
            separator = "/" if prefix else ""
            prefix += separator + part
            key += separator + comparison_key(part)
            group = entries[key]
            entry = (prefix, prefix == path)
            if entry in group:
                continue
            group.add(entry)
            if DEVICE.fullmatch(part.partition(".")[0].rstrip(" ")):
                issues.append(Issue("reserved", (prefix,)))
            if INVALID.search(part):
                issues.append(Issue("invalid", (prefix,)))
            if part.endswith((" ", ".")):
                issues.append(Issue("trailing", (prefix,)))

    for group in entries.values():
        if len(group) < 2:
            continue
        names = {name for name, _ in group}
        kinds = {is_file for _, is_file in group}
        # Skip identical subdirectories when only their parents differ.
        if kinds == {False} and len({p.rsplit("/", 1)[-1] for p in names}) == 1:
            continue
        code = "file-directory" if len(kinds) > 1 else "collision"
        issues.append(Issue(code, tuple(sorted(names))))
    return sorted(set(issues))


def new_issues(current: list[Issue], baseline: list[Issue]) -> list[Issue]:
    """Suppress a group only when every spelling already had that issue."""
    known = {(issue.code, path) for issue in baseline for path in issue.paths}
    return [
        issue for issue in current if any((issue.code, path) not in known for path in issue.paths)
    ]


class ScanError(Exception):
    """A repository or revision could not be read."""


def git(directory: str, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", directory, *args], capture_output=True)
    if result.returncode:
        reason = result.stderr.decode("utf-8", "replace").strip()
        raise ScanError(reason or f"git {args[0]} failed")
    return result.stdout


def tracked_paths(directory: str, ref: str | None = None) -> list[str]:
    """List an entire index or tree, including paths outside the caller's folder."""
    if ref is not None:
        if not ref or ref.startswith("-"):
            raise ScanError(f"Invalid revision {ref!r}")
        try:
            tree = git(directory, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{tree}}")
        except ScanError as error:
            raise ScanError(f"Cannot resolve {ref!r} to a tree. {error}") from error
        data = git(
            directory, "ls-tree", "-rz", "--name-only", "--full-tree", tree.strip().decode("ascii")
        )
    else:
        # Avoid a magic pathspec, which GIT_LITERAL_PATHSPECS can silently disable.
        try:
            root = git(directory, "rev-parse", "--show-toplevel").removesuffix(b"\n")
        except ScanError as error:
            raise ScanError(f"{error}. For a bare repository, use --ref HEAD.") from error
        data = git(root.decode("utf-8"), "ls-files", "-z", "--cached", "--deduplicate")
    try:
        return [name.decode("utf-8") for name in data.split(b"\0") if name]
    except UnicodeDecodeError as error:
        raise ScanError(f"Expected a UTF-8 path, found {error.object!r}") from error


def describe(path: str) -> str:
    # Composed and decomposed Hangul can look identical in the terminal.
    if not unicodedata.is_normalized("NFC", path):
        return f"{path!r} (non-NFC: {ascii(path)})"
    return repr(path)


def annotation(code: str, message: str) -> str:
    """Only the message carries path data. Keep it inside one workflow command."""
    escaped = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return f"::error title=git-pathcheck [{code}]::{escaped}"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="git-pathcheck", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("directory", nargs="?", default=".", help="Directory in a Git repository")
    parser.add_argument(
        "--ref", metavar="REV", help="Check a Git tree instead of the current index"
    )
    parser.add_argument("--baseline", metavar="REV", help="Hide findings already present in REV")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="Print a machine-readable report")
    output.add_argument("--github", action="store_true", help="Emit GitHub Actions annotations")
    args = parser.parse_args()
    try:
        paths = tracked_paths(args.directory, args.ref)
        issues = find_issues(paths)
        if args.baseline is not None:
            baseline = find_issues(tracked_paths(args.directory, args.baseline))
            total = len(issues)
            issues = new_issues(issues, baseline)
            suppressed = total - len(issues)
    except (OSError, ScanError, UnicodeDecodeError) as error:
        message = " ".join(str(error).splitlines())
        print(f"git-pathcheck: {message}", file=sys.stderr)
        return 2

    if args.json:
        report = {"checked": len(paths), "issues": [asdict(i) for i in issues]}
        if args.baseline is not None:
            report["suppressed"] = suppressed
        print(json.dumps(report))
    else:
        for issue in issues:
            names = " | ".join(map(describe, issue.paths))
            if args.github:
                print(annotation(issue.code, f"{names}. {HINTS[issue.code]}"))
            else:
                print(f"[{issue.code}] {names}\n  {HINTS[issue.code]}")
        path_label = "path" if len(paths) == 1 else "paths"
        issue_label = "issue" if len(issues) == 1 else "issues"
        print(f"Checked {len(paths)} tracked {path_label}. Found {len(issues)} {issue_label}.")
        if args.baseline is not None:
            print(f"Suppressed {suppressed} existing findings.")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
