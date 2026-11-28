# SAP x AI RAG 학습 — 임베딩 없이 vs 임베딩

한국어로 SAP 데이터를 물으면, Claude가 **검증된 SQL 템플릿 중 하나를 골라 값을 채운 JSON**을 돌려주고, 서버가 그 SQL을 실행해 표로 보여 주는 최소한의 챗봇이다. 같은 일을 **① 임베딩 없이** 한 번, **② 임베딩 검색을 붙여** 한 번 해 보고, 둘의 차이와 장단점을 숫자로 잰다.

![비교 화면: 같은 질문을 1단계와 2단계로 동시에 돌린 결과](docs/images/compare.png)

> 그림의 비용 `$0.0047 vs $0.0140`은 같은 조건이 아니다. 1단계는 앞서 물은 질문들 덕에 할인(프롬프트 캐시)을 받는 상태였고, 2단계는 처음 보낸 질문이었다. 아래 [질문 1개에 2단계가 더 비싸게 나오는 이유](#질문-1개에-2단계가-더-비싸게-나오는-이유)를 본다.

- 서버는 파이썬 파일 10개(주석 포함 약 800줄), 화면은 HTML 한 장. 빌드 도구 없음.
- SAP 대신 SQLite. 데이터는 공개 공공데이터 30만 행(전력거래소 = PP, 가락시장 = MM)을 SAP Z 테이블 모양으로 정리해 넣어 두었다.
- 화면에서 **실제로 보낸 요청**(시스템 프롬프트 · 사용자 메시지 · JSON 스키마)과 **받은 JSON**, 토큰 · 시간 · 비용을 그대로 볼 수 있다.

## 구성도

```mermaid
flowchart LR
    U["브라우저<br/>채팅 화면"] -- 질문 --> S["FastAPI 서버"]
    S -- "2단계만" --> E["임베딩 검색<br/>KURE-v3<br/>→ 비슷한 SQL 3개"]
    E --> S
    S -- "시스템 프롬프트 + 질문<br/>(1단계: 카탈로그 16개 전부<br/>2단계: 후보 3개만)" --> C(["Claude API"])
    C -- "JSON<br/>{key, params, reason}" --> S
    S -- "검증 → 바인딩 실행" --> D[("SQLite<br/>= SAP 대신")]
    D --> S
    S -- "표 · 보낸 요청 · 받은 JSON<br/>토큰 · 비용" --> U
```

## 빠른 시작 (5분)

준비물: [uv](https://docs.astral.sh/uv/)(파이썬은 uv가 알아서 받는다)와 [Anthropic API 키](https://console.anthropic.com/). 회사 프록시 때문에 uv가 안 되면 아래 [uv 없이 pip로](#uv-없이-pip로-회사-프록시-등)를 따른다.

```bash
git clone https://github.com/lvuping/sap-rag-study-claude.git
cd sap-rag-study-claude

uv sync                           # 패키지 설치 (1단계에 필요한 것만, 약 50MB)
uv run scripts/load_data.py       # 데이터셋 → data/sap.db (1초)
cp .env.example .env              # .env를 열어 ANTHROPIC_API_KEY=sk-ant-... 입력 (Windows: copy)

uv run python -m app              # → http://127.0.0.1:1620
```

이것만으로 **1단계 전부**와, 화면의 **예시 질문으로 2단계**까지 된다(저장소에 KURE-v3로 미리 계산한 벡터가 들어 있다). 2단계에서 아무 질문이나 하려면 임베딩 모델을 받는다:

```bash
uv sync --extra embed             # PyTorch · sentence-transformers (약 0.9GB)
uv run scripts/download_model.py  # KURE-v3 2.28GB, 한 번만 (가벼운 대안: e5-small-ko 0.47GB)
```

uv 설치: macOS · Linux `curl -LsSf https://astral.sh/uv/install.sh | sh` / Windows `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`

### uv 없이 pip로 (회사 프록시 등)

uv를 쓸 수 없는 곳(회사 프록시 등)에서는 pip로 설치한다. 패키지 버전은 `uv.lock`과 같게 고정돼 있다. 아래는 회사 PC를 생각한 **Windows PowerShell** 순서다. 2026-11-06 Windows PC(Python 3.12)에서 회사 프록시만 빼고 그대로 실행해 확인했다.

준비물: **Python 3.12 또는 3.13**(`py -0`으로 확인), git, Anthropic API 키, 프록시 주소.

#### 1. 설치 (처음 한 번, 약 5분)

```powershell
# 프록시 주소를 한 번 적어 두고 아래에서 계속 쓴다.
# pip에 --proxy 10.10.1.1 처럼 포트 없이 넣어 왔다면 포트는 80이다 → "http://10.10.1.1:80"
$proxy = "http://프록시IP:80"

# 코드 받기 (이미 받아 둔 폴더면 cd sap-rag-study-claude 후 git pull)
git -c http.proxy=$proxy clone https://github.com/lvuping/sap-rag-study-claude.git
cd sap-rag-study-claude
git config http.proxy $proxy        # 이 폴더에서 하는 git pull도 프록시로

# 가상환경 + 패키지 전부 (1단계 + 임베딩, 약 1GB)
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip --proxy $proxy
.venv\Scripts\python -m pip install -r requirements-embed.txt --proxy $proxy

# 데이터셋 → data\sap.db
.venv\Scripts\python scripts\load_data.py

# 설정 파일
copy .env.example .env
notepad .env
```

`.env`에서 아래 세 줄의 `#`을 지우고 값을 채운 뒤 저장한다.

```ini
ANTHROPIC_API_KEY=sk-ant-...
HTTPS_PROXY=http://프록시IP:80
MODEL_MIRROR=https://task.10xflow.kr/rag-models
```

#### 2. 모델 받기와 실행

```powershell
.venv\Scripts\python scripts\download_model.py   # KURE-v3 2.28GB를 task.10xflow.kr에서. 끊기면 다시 실행해 이어 받는다
.venv\Scripts\python -m app                       # → http://127.0.0.1:1620
```

다음부터는 `cd sap-rag-study-claude` → `.venv\Scripts\python -m app`만 하면 된다. 저장소가 바뀌면 `git pull`을 하고, `requirements-embed.txt`가 바뀌었으면 pip 설치 줄을 다시 실행한다.

#### 알아 둘 것

- **가상환경을 켜지(activate) 않고** `.venv\Scripts\python`을 바로 부른다. 회사 PC는 PowerShell 실행 정책 때문에 `Activate.ps1`이 막히는 일이 많다. 이 문서의 `uv run X`는 `.venv\Scripts\python X`로 바꿔 읽는다. 예: `uv run scripts/evaluate.py` → `.venv\Scripts\python scripts\evaluate.py`.
- **프록시는 두 군데에 적는다.** pip는 `--proxy`를 붙여야 프록시를 쓴다. 서버의 Claude API 호출과 모델 다운로드는 `.env`의 `HTTPS_PROXY`를 쓴다. `.env`에는 pip처럼 `프록시IP`나 `프록시IP:포트`만 적어도 된다(`app/config.py`가 `http://프록시IP:80`으로 채운다). git은 포트를 빼면 1080으로 붙으므로 `$proxy`에는 포트까지 적는다.
- `--proxy`를 매번 붙이기 번거로우면 `.venv\Scripts\python -m pip config set global.proxy $proxy`로 한 번 저장해 둔다.
- **pip를 먼저 올리는 이유.** 새 가상환경의 pip가 24.0일 수 있다(시험한 PC가 그랬다). 24.2부터는 Windows 인증서 저장소를 써서, 회사 프록시가 HTTPS를 검사해도 인증서 오류가 덜 난다.
- **모델 사본.** 회사망에서 huggingface.co가 막혀 있어 같은 모델 파일을 `task.10xflow.kr`에도 올려 두었다. `MODEL_MIRROR`가 있으면 `download_model.py`가 그곳에서 받고, 크기와 sha256을 확인한 뒤 Hugging Face 캐시와 같은 자리에 둔다. 그래서 나머지 코드는 그대로 동작한다([6장](docs/06-embedding-model.md#b-kure-v3-원본--권장)). `MODEL_MIRROR`가 있으면 서버도 huggingface.co에 아예 붙지 않는다(`HF_HUB_OFFLINE=1`). 막힌 주소에 묻느라 첫 질문이 늦어지는 일이 없다.
- 1단계만 쓸 거라면 `requirements-embed.txt` 대신 `requirements.txt`(약 50MB)를 설치하고 모델 받기를 건너뛴다. `requirements-embed.txt`에는 `requirements.txt`의 패키지가 모두 들어 있다.
- macOS · Linux에서는 `python3 -m venv .venv`, `.venv/bin/python …`, `cp .env.example .env`로 바꾸고 나머지는 같다.

#### 막힐 때

| 증상 | 원인과 해결 |
|---|---|
| 서버가 `[Errno 13] error while attempting to bind on address ('127.0.0.1', 1620)`로 멈춘다 | Hyper-V · WSL · Docker가 그 포트를 예약해 두었다(`netsh int ipv4 show excludedportrange protocol=tcp`로 보인다). `.env`에 `RAG_PORT=1628`처럼 범위 밖 포트를 넣고 http://127.0.0.1:1628 로 연다 |
| `download_model.py`가 huggingface.co에 붙으려다 실패한다 | `.env`의 `MODEL_MIRROR` 줄 앞에 `#`이 남아 있는지 본다. 제대로면 첫 줄에 `(https://task.10xflow.kr/rag-models)`가 찍힌다 |
| 질문하면 연결 오류가 나거나 모델 받기가 멈춘다 | `.env`의 `HTTPS_PROXY`를 본다. 포트를 빼면 80으로 붙는다(pip와 같다) |
| pip에서 `CERTIFICATE_VERIFY_FAILED` | 회사 프록시가 HTTPS를 검사하는 경우다. 위 순서대로 pip를 먼저 올린다. 서버(Claude 호출)에서 같은 오류가 나면 회사 루트 인증서를 따로 알려 줘야 한다(이 저장소에서는 아직 시험하지 않았다) |

## 학습 순서

처음이라면 **[`docs/eli5.html`](docs/eli5.html)** 부터 본다. 질문 하나("어제 SMP가 가장 비쌌던 시간 5개")를 1단계와 2단계로 따라가며 구성 전체를 쉬운 말로 풀어 쓴 한 장짜리 페이지다. 저장소를 받은 뒤 브라우저로 연다(macOS `open docs/eli5.html`, Windows `start docs\eli5.html`). GitHub 화면에서는 HTML이 원문 코드로 보인다.

| | 문서 | 내용 |
|---|---|---|
| 1 | [전체 구성](docs/01-architecture.md) | 구성도, 파일 지도, 요청 하나의 흐름, 용어 |
| 2 | [데이터셋](docs/02-data.md) | 테이블 8개와 SAP 비유, 적재, SQL 카탈로그, 내 데이터 넣기 |
| 3 | [1단계 — 임베딩 없이](docs/03-step1-no-embedding.md) | 시스템 프롬프트 + 질문 → 구조화 출력 JSON → 검증 → 실행 |
| 4 | [2단계 — 임베딩 사용](docs/04-step2-embedding.md) | 임베딩 · 코사인 유사도, 색인, 검색, 거부 기준선 |
| 5 | [비교 — 차이와 장단점](docs/05-compare.md) | 실측 결과, 캐시와 비용, 규모가 커지면, 실습 과제 8개 |
| 6 | [임베딩 모델 — 받는 법과 대안](docs/06-embedding-model.md) | 왜 GitHub에 못 넣나, 네 가지 길, 모델 바꾸기 |

코드를 읽는다면 `app/pipeline.py` → `app/prompts.py` → `app/claude.py` → `app/search.py` 순서가 좋다.

## 실측 한눈에

질문 43개(정답이 정해진 평가 세트), `claude-sonnet-5-5`, 2026-11-03. 자세히는 [5장](docs/05-compare.md).

| | 1단계 (임베딩 없이) | 2단계 (임베딩) |
|---|---:|---:|
| 정답률 | 95.3% | 93.0% |
| 호출당 입력 토큰 | 10,294 | 5,085 |
| Claude 호출 수 | 43 | 35 (카탈로그 밖 8개는 검색 점수로 거부) |
| 43문항 비용 | $0.18 | $0.20 |

16개 카탈로그에서는 둘 다 잘 되고, 프롬프트 캐시 덕에 1단계가 오히려 싸다. 카탈로그가 1,000개가 되면 1단계는 호출당 약 42만 토큰, 2단계는 그대로 약 5천 토큰이다.

### 질문 1개에 2단계가 더 비싸게 나오는 이유

2단계는 임베딩으로 맞는 후보 3개만 보내고 1단계는 16개를 전부 보내는데, 왜 2단계가 더 비싸게 나올까? **같은 조건이면 2단계가 절반 값이다.** 거꾸로 나온 것은 1단계의 "16개 전부"가 두 번째 질문부터 90% 할인을 받기 때문이다.

| 질문 1개 | 1단계: 16개 전부 | 2단계: 정확한 3개 |
|---|---:|---:|
| 처음 한 질문 (서버를 켜고 처음, 또는 5분 넘게 쉬었다가) | $0.0270 | **$0.0134** ← 임베딩이 절반 |
| 5분 안에 이어서 한 질문 | **$0.0042** | $0.0058 ← 전부 보낸 쪽이 싸다 |

- Claude API는 5분 안에 보낸 적 있는 앞부분과 **글자 하나까지 같은 내용**을 입력 단가의 10%로 계산한다(프롬프트 캐시). 처음 저장할 때는 그 부분이 1.25배다.
- 1단계의 16개는 질문이 무엇이든 매번 같아서 두 번째 질문부터 할인을 받는다. 2단계의 3개는 질문마다 달라서 매번 정가를 낸다.
- 그래서 **16개를 90% 할인받아 보내면 1.6개 값, 3개를 정가로 보내면 3개 값**이다. 보내는 양은 2단계가 절반이어도 내는 돈은 1단계가 적다.
- 카탈로그가 약 35개를 넘으면 할인을 받아도 1단계가 더 비싸진다. 5분 넘게 질문이 없을 때, 카탈로그 밖 질문(2단계는 $0)에서도 2단계가 싸다.

토큰을 나눈 표와 계산식은 [5.2](docs/05-compare.md#52-질문-1개의-값--정확한-3개가-16개-전부보다-비싸게-나오는-이유)에 있다.

## 폴더

```text
app/                 서버 (FastAPI) — 이 폴더가 전부다
  pipeline.py        질문 하나의 처리 순서 (여기부터 읽기)
  prompts.py         시스템 프롬프트 · 사용자 메시지 · JSON 스키마 (두 단계의 차이)
  claude.py          Claude API 요청 · 토큰 · 비용
  search.py          임베딩 모델 · 색인 · 코사인 유사도 (2단계)
  catalog.py         카탈로그 읽기 · 값 검증
  data.py            SQLite 읽기 전용 실행 · 코드표
  dates.py           "이번 주", "지난달" 미리 계산
  server.py          API 세 개
  static/index.html  채팅 화면 한 장
data/
  tables/*.tsv       데이터셋 8개 (14MB)
  schema.sql         테이블 정의 (SAP Z 테이블 모양)
  catalog.json       검증된 SQL 템플릿 16개
  SOURCES.md         출처 · 라이선스
index/               미리 계산한 임베딩 (kure-v3, e5-small-ko)
scripts/             적재 · 모델 받기 · 색인 · 검색 시험 · 평가
eval/                평가 질문 43개와 결과
docs/                학습 문서 6장 + eli5.html(쉽게 보는 구성, 한 장)
```

## 명령

| 명령 | 하는 일 | 비용 |
|---|---|---|
| `uv run python -m app` | 서버 켜기 (http://127.0.0.1:1620, API 문서 `/docs`) | 질문마다 약 $0.004~0.03 ([왜 다른가](#질문-1개에-2단계가-더-비싸게-나오는-이유)) |
| `uv run scripts/load_data.py` | TSV → `data/sap.db` | – |
| `uv run scripts/download_model.py [e5-small-ko]` | 임베딩 모델 받기 | – |
| `uv run scripts/build_index.py [e5-small-ko]` | 카탈로그 → 벡터 색인 | – |
| `uv run scripts/search.py "질문"` | 검색 순위만 보기 | 무료 |
| `uv run scripts/evaluate.py` | 검색 평가 (Hit@1 · Hit@3 · 기준선) | 무료 |
| `uv run scripts/evaluate.py --llm` | 1단계 vs 2단계 전체 비교 (질문 43개) | 약 $0.4 |

pip로 설치했다면 가상환경을 켜고 `uv run` 대신 `python`으로 실행한다([uv 없이 pip로](#uv-없이-pip로-회사-프록시-등)).

설정은 `.env`에서 바꾼다: `CLAUDE_MODEL`(기본 `claude-sonnet-5-5`, 싸게는 `claude-haiku-5-5`), `EMBED_MODEL`(`kure-v3` / `e5-small-ko`), `MODEL_MIRROR`(Hugging Face 대신 모델을 받을 주소), `RAG_BASE_DATE`(기본 20251231), `RAG_PORT`(기본 1620).

## 출처

- 데이터: 한국전력거래소, 전력통계정보시스템(EPSIS), 서울특별시농수산식품공사(가락시장) 공공데이터. 공공데이터포털 "이용허락범위 제한 없음". 자세히는 [`data/SOURCES.md`](data/SOURCES.md).
- 임베딩 모델: [nlpai-lab/KURE-v3](https://huggingface.co/nlpai-lab/KURE-v3) (Apache-2.0), [dragonkue/multilingual-e5-small-ko-v2](https://huggingface.co/dragonkue/multilingual-e5-small-ko-v2) (Apache-2.0). 저장소에는 모델이 아니라 모델로 계산한 벡터만 들어 있다.
- 원래 프로젝트 `sap/rag`(비공개)는 같은 구조를 SAP A4H(HANA)에 RFC로 붙이고, SQL 다시 쓰기 · 안전 검사 · 차트 · 요약까지 한다. 이 저장소는 그중 학습에 필요한 뼈대만 남긴 것이다.
