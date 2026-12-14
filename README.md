# git-pathcheck

[![Check paths](https://github.com/chul1090-create/git-pathcheck/actions/workflows/check.yml/badge.svg)](https://github.com/chul1090-create/git-pathcheck/actions/workflows/check.yml)
[한국어 사용법](README.ko.md) · [GitHub Actions](#github-actions) · [pre-commit](#pre-commit) · [MIT](LICENSE)

Catch filenames that collide on a teammate's computer before merging a change. Check the staging area, compare two commits, or inspect an entire Git tree without checking it out.

A pull request adds `docs/guide.md`. The repository already has `Docs/intro.md`. Looking only at the changed file misses the directory conflict. **git-pathcheck compares the full set of paths**, even when you ask it to report only new problems.

```text
[collision] 'Docs' | 'docs'
  Use one spelling for a directory or give distinct files different names.
Checked 2 tracked paths. Found 1 issue.
```

## Quick start

Use Python 3.10+ and Git 2.31+. Install in a virtual environment and run from the repository you want to check. There are no third-party runtime dependencies.

```sh
python -m pip install "git+https://github.com/chul1090-create/git-pathcheck.git@v0.1.0"
git-pathcheck
```

You can also download [git_pathcheck.py](git_pathcheck.py) and run `python git_pathcheck.py /path/to/repo`. On Windows you can use `py` in place of `python`.

| Goal | Command |
| --- | --- |
| Check the whole Git index, including staged files | `git-pathcheck` |
| Block only new issues before a commit | `git-pathcheck --baseline HEAD` |
| Compare two local revisions | `git-pathcheck --ref HEAD --baseline origin/main` |
| Inspect a repository that cannot be checked out | `git-pathcheck --ref HEAD /path/to/mirror.git` |
| Get a machine-readable report | `git-pathcheck --json` |

With `--baseline`, an existing problem stays hidden as long as its code stays the same and the set of conflicting spellings stays the same or shrinks. Adding a third spelling, replacing one or changing a file into a directory can trigger a new warning. The baseline must be available locally.

## GitHub Actions

Save this workflow as `.github/workflows/paths.yml` in the repository you want to check. It compares the pull request's merge commit with the base commit and posts findings as annotations. The action needs Python 3.10+, Git and Bash.

```yaml
name: Check new paths
on: pull_request
permissions:
  contents: read
jobs:
  paths:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
          persist-credentials: false
      - uses: actions/setup-python@v7
        with:
          python-version: '3.12'
      - uses: chul1090-create/git-pathcheck@v0.1.0
        with:
          ref: HEAD
          baseline: ${{ github.event.pull_request.base.sha }}
```

Omit `baseline` to check all findings. The action also accepts a `directory` input for a checkout in a subfolder. On systems where a conflicting path could prevent checkout, run the check on Linux.

## pre-commit

Add this entry to `.pre-commit-config.yaml` and run `pre-commit install`. Try the [pre-commit](https://pre-commit.com/) hook with `pre-commit run git-pathcheck --all-files`.

```yaml
repos:
  - repo: https://github.com/chul1090-create/git-pathcheck
    rev: v0.1.0
    hooks:
      - id: git-pathcheck
```

On a repository with existing commits and known conflicts, add `args: [--baseline, HEAD]` under the hook. The hook inspects the entire index once per run.

## Checks

| Code | Example | Suggested fix |
| --- | --- | --- |
| `collision` | `Readme` and `README`, or NFC and NFD spellings of `한글.txt` | Compare both files before renaming. Pick one directory spelling. |
| `file-directory` | `Setup` and `setup/main.py` | Give the file and directory distinct names. |
| `reserved` | `aux.txt`, `COM1` | Choose a name such as `auxiliary.txt`. |
| `invalid` | `notes:today.md` | Replace Windows-incompatible punctuation or control characters. |
| `trailing` | `report.` | Remove final spaces and periods. |

The scanner reads Git path metadata. It skips untracked files and submodule contents and never renames files. Comparisons use Unicode NFC, case folding and removal of trailing spaces and periods in each component. These rules approximate common filesystems. A warning may be harmless on your target volume. Path lengths and short-name aliases are outside the scope of these checks.

## Output

`--json` emits one object on standard output. Baseline comparisons include an extra `suppressed` count. Use `--github` for GitHub Actions annotations.

```json
{"checked": 2, "issues": [{"code": "collision", "paths": ["Docs", "docs"]}]}
```

Exit codes are **0** for no reportable findings, **1** for findings and **2** for invalid arguments, a Git failure or a non-UTF-8 path. Errors go to standard error.

## Contributing

Run `python -m unittest -v` to test with temporary Git repositories. See the [contributing guide](CONTRIBUTING.md) for instructions on reproducing path issues. Reports in Korean and English are welcome.
