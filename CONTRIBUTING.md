# Contributing to git-pathcheck

English and Korean reports are welcome. 한국어로 이슈와 변경 제안을 작성하셔도 됩니다.

## Report a path problem

Use the [issue form](https://github.com/chul1090-create/git-pathcheck/issues/new/choose) for a missed conflict or an unexpected warning. Include the smallest example that reproduces it. Replace private folder names, usernames and repository URLs before posting.

For visually identical paths, include Python's `ascii()` output so that reviewers can distinguish Unicode sequences. You can reproduce a finding without writing either name to disk.

```python
from git_pathcheck import find_issues

print(ascii(find_issues(["Docs/guide.md", "docs/api.md"])))
```

## Test a change

Use Git 2.31+ and Python 3.10+ in a fresh checkout. The test suite uses the standard library. Its Git fixtures live in temporary directories.

```sh
python -m unittest -v
python git_pathcheck.py
python git_pathcheck.py --ref HEAD --json
```

When changing packaging or hooks, run these extra checks in a virtual environment.

```sh
python -m pip install . pre-commit
git-pathcheck --version
pre-commit validate-manifest
pre-commit try-repo . git-pathcheck --all-files
```

## Open a pull request

- Show one path set that should be flagged and one similar set that should pass.
- For new rules, add regression tests for different input orders and explain which filesystem behavior they approximate.
- Keep scanning read-only. Preserve JSON fields and exit statuses, or explain compatibility changes in the pull request.
- Update the English and Korean examples when the command changes.
