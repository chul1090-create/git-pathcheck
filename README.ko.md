# git-pathcheck

[English](README.md) · 한국어

Git에 기록된 파일명과 폴더명을 검사해 다른 운영체제에서 체크아웃할 때 충돌할 수 있는 경로를 찾습니다. 파일 내용은 읽거나 수정하지 않습니다.

## 설치하고 첫 검사 실행하기

Python 3.10 이상과 Git 2.31 이상이 필요합니다. 실행에 필요한 별도 Python 패키지는 없습니다. 가상 환경에서 설치한 뒤 검사할 저장소로 이동해 실행하세요.

```sh
python -m pip install "git+https://github.com/chul1090-create/git-pathcheck.git@v0.1.0"
git-pathcheck --version
git-pathcheck
```

기본 검사 대상은 **저장소 전체의 Git 인덱스**입니다. 하위 폴더에서 실행해도 범위는 같습니다. 새 파일은 `git add`로 스테이징해야 포함됩니다. 소스 코드를 내려받았다면 설치 없이 `python git_pathcheck.py /path/to/repo`로 실행할 수도 있습니다.

## 한글 파일명 충돌 재현하기

화면에 같은 `한글.txt`로 보이더라도 한쪽은 음절 단위(NFC), 다른 쪽은 자모 단위(NFD)로 저장될 수 있습니다. 설치 후 아래 명령으로 파일을 만들지 않고 두 경로를 비교해 보세요.

```sh
python -c "import git_pathcheck as g, unicodedata as u; print(ascii(g.find_issues(['한글.txt', u.normalize('NFD', '한글.txt')])))"
```

```text
[Issue(code='collision', paths=('\u1112\u1161\u11ab\u1100\u1173\u11af.txt', '\ud55c\uae00.txt'))]
```

첫 번째 경로에서 한글 자모 여섯 개가, 두 번째 경로에서 완성된 음절 두 개가 보입니다. 두 경로를 정규화하면 같은 이름이 되어 `collision`이 발생합니다.

## 기존 프로젝트에 적용하기

| 목적 | 명령 |
| --- | --- |
| 다음 커밋에 새로 생기는 문제 검사 | `git-pathcheck --baseline HEAD` |
| 현재 커밋의 전체 트리 검사 | `git-pathcheck --ref HEAD` |
| 로컬에 있는 기준 브랜치와 현재 커밋 비교 | `git-pathcheck --ref HEAD --baseline origin/main` |
| 작업 폴더가 없는 베어 저장소 검사 | `git-pathcheck --ref HEAD /path/to/mirror.git` |

`--ref REF`는 체크아웃 없이 지정한 커밋이나 태그의 전체 트리를 검사합니다. 베어 저장소에서는 이 옵션이 필수입니다.

`--baseline REV`는 기준 트리와 문제 코드가 같고 해당 경로 집합이 같거나 줄어든 경우에만 그 문제를 결과에서 제외합니다. 예를 들어 기준에 `Docs`와 `docs`가 이미 충돌하면 그대로 두어도 검사를 통과합니다. 여기에 `DOCS`가 추가되거나 충돌 유형이 바뀌면 다시 보고합니다. CI에서 비교하려면 두 리비전이 모두 로컬에 있어야 합니다.

## 결과 읽기와 해결 방법

| 코드 | 원인과 대응 |
| --- | --- |
| `collision` | 이름이 대소문자나 유니코드 정규화 차이로 겹칩니다. 같은 폴더라면 표기를 통일하고 서로 다른 파일이라면 구별되는 이름으로 바꾸세요. |
| `file-directory` | 파일과 폴더의 이름이 겹칩니다. 예를 들어 `Setup` 파일과 `setup/main.py`의 상위 폴더 중 하나를 바꾸세요. |
| `reserved` | `aux.txt`, `COM1` 같은 Windows 예약어를 다른 이름으로 바꾸세요. |
| `invalid` | Windows에서 쓸 수 없는 문자나 제어 문자를 제거하세요. |
| `trailing` | 이름 끝의 공백과 마침표를 제거하세요. Windows에서의 충돌을 찾기 위해 비교할 때도 이 문자를 제외합니다. |

서로 다른 두 파일이 같은 이름으로 보이면 **두 파일을 모두 보존할 수 있는 환경에서 내용을 먼저 비교하세요.** 한 파일의 대소문자만 바꿀 때는 사용하지 않는 임시 이름을 거쳐 `git mv`를 두 번 실행하세요. 마지막으로 `git diff --cached --name-status`로 변경 목록을 확인하고 검사를 다시 실행하세요.

## 자동화

`--json`은 표준 출력에 JSON 객체 하나를 씁니다. `checked`는 검사한 경로 수, `issues`는 보고할 문제 목록입니다. `--baseline`을 쓰면 기존 문제로 분류해 제외한 건수도 `suppressed`에 표시합니다.

GitHub Actions에서 오류 주석을 표시하려면 `--github`를 사용하세요. `--json`과 `--github` 중 하나만 선택할 수 있습니다. 검사 실패 원인은 표준 오류로 출력됩니다.

| 종료 코드 | 의미 |
| --- | --- |
| `0` | 보고할 문제 없음 |
| `1` | 보고할 문제 발견 |
| `2` | 잘못된 인수나 리비전, Git 실행 실패, UTF-8로 해석할 수 없는 경로 등으로 검사 실패 |

[GitHub Actions 설정](README.md#github-actions) · [pre-commit 훅 설정](README.md#pre-commit) · [기여 방법](CONTRIBUTING.md)
