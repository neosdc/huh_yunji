"""file-graph config for huh_yunji. Regenerate: python3 tools/file-graph/build.py"""
import sys
from ana import ROOT, Repo, render, stats, storage_tokens


def ctx(p):
    if p.startswith("tools/voice/") or p == "tools/voice/script.json": return "음성 제작 도구 (로컬 PC)"
    if p.startswith("phonics/"): return "파닉스 데이터·음원"
    if p.startswith("hangul/"): return "한글 그림"
    if p.startswith("supabase/"): return "Supabase 스키마"
    if p == "manifest.json": return "생성된 데이터"
    return "게임 페이지 (정적 파일)"

r = Repo(ROOT, include=["index.html", "*.js", "*.css", "manifest.json", "phonics/data/stages.json", "phonics/*.py",
                        "tools/voice/*.py", "supabase/schema.sql"], ctx=ctx)
# virtual nodes for folders / generated files that are not in the repo or are many
for p, n in [("phonics/data/stage1~9.json", 9), ("phonics/audio/", 0), ("hangul/img/", 0), ("tools/voice/script.json", 0),
             ("tools/voice/audio-raw/", 0), ("Supabase 버킷 protected-assets/", 0)]:
    r.files.append(p); r.src[p] = r.code[p] = ""; r.lang[p] = "other"
r.files.sort()
r.html_scripts()
r.lang["index.html"] = "js"  # its inline <script> holds most of the game
r._defs(); r._rng = {}
r.py_imports(roots=("tools/voice", "phonics"))
V = r.via_add
# phonics content and audio
V("storage", "stages.json", "phonics/data/stages.json", None, "phonics.js", r"'stages.json'", "단계 목록")
V("storage", "stageN.json", "phonics/data/stage1~9.json", None, "phonics.js", r"fetchJson\(CFG.dataBase", "단계별 단어·소리")
V("load", "stages 목록", "phonics/data/stages.json", None, "phonics/data/stage1~9.json", None)
V("storage", "stages.json → stageN.json", "phonics/data/stages.json", None, "phonics/synth_phonics.py", r'"stages.json"', "합성할 단어 목록")
V("storage", "audio/words·sight/*.mp3", "phonics/synth_phonics.py", r"^def write_mp3", "phonics/audio/", None, "단어·사이트 워드 음원 합성")
V("storage", "phonics/audio/*.mp3", "phonics/audio/", None, "phonics.js", r"base: 'phonics/'", "단어·음소 재생")
V("storage", "hangul/img/<낱말>.jpg", "hangul/img/", None, "hangul.js", r"IMG_DIR = ", "없으면 이모지로 대신함")
# voice pipeline: game dialogue -> script -> synth -> postprocess -> bucket -> voice.js; manifest -> index.html
V("storage", "var NY 대사 표", "index.html", r"var NY = ", "tools/voice/build_script.py", r"천만냥냥 대사 표\(NY", "대사의 단일 출처는 index.html")
V("storage", "var NY_PH 대사 표", "phonics.js", r"var NY_PH", "tools/voice/build_script.py", r"NY_PH", "파닉스 대사 중 음성으로 만들 종류만")
V("storage", "manifest.json", "tools/voice/build_script.py", r"manifest_path = ", "manifest.json", None, "클립 키 → 경로·문장")
V("storage", "script.json", "tools/voice/build_script.py", r'open\("script.json"', "tools/voice/script.json", None, "저장소에 올리지 않는 중간 파일")
V("storage", "script.json", "tools/voice/script.json", None, "tools/voice/synthesize.py", r"script.json", "")
V("storage", "audio-raw/*.wav", "tools/voice/synthesize.py", r"RAW_DIR = ", "tools/voice/audio-raw/", None, "보이스 클론 합성 결과")
V("storage", "audio-raw → audio-out", "tools/voice/audio-raw/", None, "tools/voice/postprocess.py", r"audio-raw", "무음 제거·라우드니스 정규화·mp3")
V("storage", "voice/v1/*.mp3 (손으로 업로드)", "tools/voice/postprocess.py", r"audio-out", "Supabase 버킷 protected-assets/", None, "저작권 때문에 저장소에는 올리지 않음")
V("storage", "storage.download", "Supabase 버킷 protected-assets/", None, "voice.js", r"storage.from\(bucket\).download", "로그인한 사용자 권한으로 내려받음")
V("storage", "manifest.json", "manifest.json", None, "index.html", r"fetch\('manifest.json'", "읽어서 voice.js의 createVoice에 넘김")
# Supabase tables / functions
res = storage_tokens(r,
    write_rxs=[r"create table if not exists public\.(\w+)", r"create or replace function public\.(\w+)"],
    read_rxs=[r"\.from\('(\w+)'\)", r"\.rpc\('(\w+)'", r"send\('(\w+)'"],
    label="public.{}", note="schema.sql이 만든 테이블·함수")
def visible(a, b):
    page = {"index.html", "voice.js", "phonics.js", "hangul.js", "dashboard.js"}
    return a in page and b in page
r.shared(visible=visible)

data = r.data(
    title="huh_yunji (구구단 놀이터)",
    summary="초등학생용 구구단·셈·파닉스·한글 놀이 웹 게임. 빌드 없이 `index.html`이 `voice.js`·`phonics.js`·`hangul.js`·`dashboard.js`를 불러오고, 로그인과 기록은 Supabase에 둔다. 음성은 로컬 PC의 `tools/voice/` 파이프라인으로 만들어 비공개 버킷에 올린다.",
    contexts={},
    findings=[
        "게임 대사가 `index.html`(`var NY`)과 `phonics.js`(`var NY_PH`)에 있고, `tools/voice/build_script.py`가 이 두 파일을 텍스트로 읽어 음성 대본과 `manifest.json`을 만든다. 대사를 고치고 이 스크립트를 다시 돌리지 않으면, 화면 글자와 음성 클립이 어긋난다.",
        "합성한 mp3는 저장소에 없고 Supabase 비공개 버킷에 손으로 올린다. 그래프의 `audio-raw/`와 버킷 노드는 저장소 밖에 있는 것을 흐름을 보이려고 넣은 것이다.",
        "스크립트들이 `index.html`의 전역 변수를 함께 쓰는 구조라(`<script>` 순서: voice → phonics → hangul → dashboard), 공유 선은 같은 페이지에 실린 파일끼리 이름을 참조하는 관계로 그렸다.",
        "`schema.sql`의 함수 중 `handle_new_user`(가입 트리거)와 `is_approved`·`owns_profile`·`my_profile_count`(RLS 정책 조건)는 화면 코드가 부르지 않고 DB 안에서만 쓰여 그래프에 선이 없다.",
    ],
    method="대상: 루트의 HTML·JS·CSS, `manifest.json`, `phonics/`, `tools/voice/`, `supabase/schema.sql`. 단계 파일 9개와 음원·그림 폴더, 저장소 밖의 중간 결과는 노드 하나씩으로 묶었다. 스크립트 로드와 Supabase 테이블 사용은 자동으로 찾고, 음성·파닉스 데이터 흐름은 소스와 docstring을 읽어 정리했다.",
)
render(data)
print(stats(data)); print(res)
