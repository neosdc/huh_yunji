# file-graph

저장소의 파일 관계도 `docs/file-graph.html`을 만드는 도구다. 규칙은 `CLAUDE.md`의 "파일 관계도 규칙"에 있다.

## 다시 만들기

```
python3 tools/file-graph/build.py
```

Python 3.9 이상의 표준 라이브러리만 쓴다. 설치할 것은 없다.

## 파일

| 파일 | 역할 | 저장소마다 다른가 |
|---|---|---|
| `build.py` | 진입점. `config.py`를 실행한다 | 같음 |
| `ana.py` | 분석기. import·이름 참조·저장소 키를 찾고 데이터를 만든다 | 같음 |
| `viewer.html` | 관계도 화면 템플릿. 분석 결과를 넣어 `docs/file-graph.html`로 쓴다 | 같음 |
| `config.py` | 이 저장소의 분석 대상, 실행 맥락, 손으로 정리한 연결, 발견한 문제 | 다름 |

`build.py`, `ana.py`, `viewer.html`은 템플릿 저장소 jujaso의 `tools/file-graph/`가 원본이다. 고칠 때는 jujaso에서 고치고 각 저장소로 복사한다.

## config.py 쓰는 법

`config.example.py`(jujaso에만 있음)를 참고한다. 흐름은 다음과 같다.

1. `Repo(include=[...], exclude=[...], ctx=...)`로 대상 파일과 실행 맥락(노드 색)을 정한다.
2. 자동으로 찾을 수 있는 연결은 도우미를 부른다.
   - `js_imports()`, `html_scripts()`, `py_imports()`, `sh_sources()`, `go_packages()`: 로드
   - `shared()`: 다른 파일이 정의한 이름을 쓰는 관계와 함수 단위 호출
   - `storage_tokens()`: 테이블·measurement·키를 쓰는 쪽에서 읽는 쪽으로
3. 설정 파일, 실행, 포트, 메시지처럼 코드로 찾기 어려운 연결은 `via_add(종류, 이름, 보내는 파일, 패턴, 받는 파일, 패턴, 설명)`로 적는다. 패턴은 그 연결이 있는 줄을 찾는 정규식이고, 그 줄을 감싼 함수가 호출 목록에 나온다.
4. `data(...)`에 요약, 발견한 문제(`findings`), 분석 방법을 적고 `render(data)`로 쓴다.

`findings`는 사람이 쓴 문장이다. 관계도를 다시 만들 때 아직 맞는지 확인하고 고친다.
