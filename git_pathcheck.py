#!/usr/bin/env python3
"""Find potential cross-platform checkout problems in a Git index."""

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass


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


def comparison_key(path: str) -> str:
    """A conservative approximation for case- and normalization-insensitive volumes."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", path).casefold())


def find_issues(paths: Iterable[str]) -> list[Issue]:
    """Check Git-style relative paths, including each parent directory."""
    entries: dict[str, dict[str, set[str]]] = defaultdict(dict)
    issues = []
    for path in paths:
        prefix = ""
        for part in path.split("/"):
            prefix = f"{prefix}/{part}" if prefix else part
            group = entries[comparison_key(prefix)]
            kind = "file" if prefix == path else "dir"
            if prefix in group:
                group[prefix].add(kind)
                continue
            group[prefix] = {kind}
            if DEVICE.fullmatch(part.partition(".")[0].rstrip(" ")):
                issues.append(Issue("reserved", (prefix,)))
            if INVALID.search(part):
                issues.append(Issue("invalid", (prefix,)))
            if part.endswith((" ", ".")):
                issues.append(Issue("trailing", (prefix,)))

    for group in entries.values():
        kinds = set().union(*group.values())
        if len(group) < 2 and len(kinds) == 1:
            continue
        # Skip identical subdirectories when only their parents differ.
        if kinds == {"dir"} and len({p.rsplit("/", 1)[-1] for p in group}) == 1:
            continue
        code = "file-directory" if len(kinds) > 1 else "collision"
        issues.append(Issue(code, tuple(sorted(group))))
    return sorted(issues)


def tracked_paths(directory: str) -> list[str]:
    """Read the whole index even if invoked in a subdirectory."""
    result = subprocess.run(
        ["git", "-C", directory, "ls-files", "-z", "--cached", "--full-name", "--", ":/"],
        capture_output=True,
        check=True,
    )
    return [name.decode("utf-8") for name in result.stdout.split(b"\0") if name]


def describe(path: str) -> str:
    # Composed and decomposed Hangul can look identical in the terminal.
    if not unicodedata.is_normalized("NFC", path):
        return f"{path!r} (non-NFC: {ascii(path)})"
    return repr(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", default=".", help="Directory in a Git worktree")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable report")
    args = parser.parse_args()
    try:
        paths = tracked_paths(args.directory)
    except (OSError, subprocess.CalledProcessError, UnicodeDecodeError) as error:
        if isinstance(error, subprocess.CalledProcessError):
            reason = error.stderr.decode("utf-8", "replace").strip() or "git ls-files failed"
        elif isinstance(error, UnicodeDecodeError):
            reason = f"Expected a UTF-8 path, found {error.object!r}"
        else:
            reason = str(error)
        print(f"git-pathcheck: {reason}", file=sys.stderr)
        return 2

    issues = find_issues(paths)
    if args.json:
        print(json.dumps({"checked": len(paths), "issues": [asdict(i) for i in issues]}))
    else:
        for issue in issues:
            names = " | ".join(map(describe, issue.paths))
            print(f"[{issue.code}] {names}\n  {HINTS[issue.code]}")
        path_label = "path" if len(paths) == 1 else "paths"
        issue_label = "issue" if len(issues) == 1 else "issues"
        print(f"Checked {len(paths)} tracked {path_label}. Found {len(issues)} {issue_label}.")
    return 1 if issues else 0


if __name__ == "__main__":
    # Keep piped output usable with legacy console encodings on Windows.
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.exit(main())
