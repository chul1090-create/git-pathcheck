# git-pathcheck

Find filenames that may clash when a teammate checks out your Git repository on a different filesystem. Runs locally with Python 3.10+ and Git. No extra packages.

**한글 파일명도 검사합니다.** 화면에 똑같이 보이는 `한글.txt`도 Git에는 완성형(NFC)과 분해형(NFD) 두 경로로 저장될 수 있습니다. 두 파일이 충돌하면 분해형 경로의 유니코드 이스케이프를 함께 표시합니다.

## Run it · 실행 방법

Clone once, then point the script at the repository you want to check. On Windows, you can replace `python` with `py`.

```sh
git clone https://github.com/chul1090-create/git-pathcheck.git
python git-pathcheck/git_pathcheck.py /path/to/your/repo
python git-pathcheck/git_pathcheck.py --json /path/to/your/repo
```

검사할 저장소 경로를 마지막 인수로 지정하세요. 경로를 생략하면 현재 폴더가 속한 저장소 전체를 검사합니다. 새 파일은 `git add`로 스테이징한 후 검사하세요. 파일 내용과 이름은 변경하지 않습니다.

For example, staging both `Docs/intro.md` and `docs/guide.md` produces one warning for the conflicting directory names.

```text
[collision] 'Docs' | 'docs'
  Use one spelling for a directory or give distinct files different names.
Checked 2 tracked paths. Found 1 issue.
```

## Checks

| Code | Example | Suggested fix |
| --- | --- | --- |
| `collision` | `Readme` and `README`, or NFC and NFD spellings of the same name | Compare both files before renaming. Pick one directory spelling. |
| `file-directory` | `Setup` and `setup/main.py` | Give the file and directory distinct names. |
| `reserved` | `aux.txt`, `COM1` | Choose a name such as `auxiliary.txt`. |
| `invalid` | `notes:today.md` | Replace Windows-incompatible punctuation or control characters. |
| `trailing` | `report.` | Remove final spaces and periods. |

The script reads the full Git index using NUL-delimited paths, including staged changes. It skips untracked files and does not descend into submodules. Unicode NFC normalization and case folding approximate common filesystem behavior. Some warnings depend on the target volume. Path length and filesystem-specific aliases are outside the scope of these checks.

## Automation

`--json` emits a single object on standard output. Exit codes are **0** for a clean index, **1** for findings, and **2** for a usage error, a Git failure or a non-UTF-8 path. Errors go to standard error.

```json
{"checked": 2, "issues": [{"code": "collision", "paths": ["Docs", "docs"]}]}
```

## Contributing · 기여하기

Run `python -m unittest -v` from this project's root. The tests create temporary Git indexes, so you can reproduce a filename collision even on a filesystem that cannot store both files.

Reports in Korean or English are welcome. Include your OS, Git version and a minimal pair of sample paths with private names removed.

한글 관련 오류는 운영체제와 Git 버전, 재현 가능한 예시 경로를 이슈에 남겨 주세요. 개인 정보나 회사 내부 경로는 가려 주세요.

[MIT license](LICENSE)
