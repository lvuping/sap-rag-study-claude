# AGENTS.md — sap-rag-study (SAP x AI RAG 학습용)

학습용 최소 RAG: 한국어 질문 → (2단계만) 임베딩 검색 → Claude가 SQL 카탈로그 항목을 골라 값을 채운 JSON → 검증 → SQLite 실행.
원본은 SAP A4H에 붙는 TypeScript 판이다. 이 저장소는 학습자가 혼자 돌릴 수 있게 Python 하나로 줄인 판이다.

## 명령

| 명령 | 하는 일 |
|---|---|
| `uv sync` / `uv sync --extra embed` | 기본 패키지 / 임베딩(PyTorch, sentence-transformers)까지 |
| `pip install -r requirements.txt` / `-r requirements-embed.txt` | uv를 못 쓰는 곳(회사 프록시 등)의 같은 설치. 이때 `uv run X`는 가상환경에서 `python X` |
| `uv run scripts/load_data.py` | `data/tables/*.tsv` + `data/schema.sql` → `data/sap.db` |
| `uv run python -m app` | 서버 `http://127.0.0.1:1620` (`RAG_PORT`) |
| `uv run scripts/download_model.py [모델]` | 모델 받기. `.env`에 `MODEL_MIRROR`가 있으면 Hugging Face 대신 그 사본에서 |
| `uv run scripts/mirror_model.py 폴더` | 두 모델의 사본(파일 + `manifest.json`)을 폴더에 만든다 |
| `uv run scripts/build_index.py [모델]` | 카탈로그 → `index/<모델>/` (제목·설명·예시를 고치면 다시) |
| `uv run scripts/evaluate.py [--model m]` | 검색 평가, 무료 |
| `uv run scripts/evaluate.py --llm` | 1단계 vs 2단계 전체 비교, Claude 비용 약 $0.4 |

## 규칙

- 최소 구성이 목적이다. 기능을 더하기 전에 학습자가 읽을 코드가 늘어날 만한지 먼저 따진다. 더 할 일은 `docs/05-compare.md` 실습 과제로 남기는 편을 고른다.
- 1단계와 2단계의 차이는 `app/prompts.py`(카탈로그 전체 vs 후보 3개)와 `app/pipeline.py`의 검색 단계뿐이어야 한다. 비교가 공정하려면 나머지(규칙 문장, 스키마, 검증, 실행)는 같게 둔다.
- 요청은 `claude.build_request()`가 dict로 만들고 그 dict를 그대로 보낸다. 화면에 보이는 요청 = 실제 요청이 되게 유지한다.
- 모델은 저장소에 넣지 않는다(KURE-v3 2.28GB는 GitHub LFS·Release 한도 초과). `index/`의 미리 계산한 벡터는 넣는다. 카탈로그나 `data/starters.json`, `eval/questions.jsonl`을 바꾸면 `build_index.py`를 두 모델 모두 다시 돌려 커밋한다.
- 임베딩 모델을 바꾸면 `scripts/evaluate.py --model`로 기준선(`search.MODELS[...]["min_score"]`)을 다시 잰다. KURE-v3 0.36, e5-small-ko 0.58(2026-11-03).
- 평가 질문(`eval/questions.jsonl`)을 카탈로그 예시에 넣지 않는다.
- 문서의 숫자(토큰·비용·정답률)는 실측 결과(`eval/result-*.md`)에서 가져온다. 다시 재면 docs 5장, README의 표, `docs/eli5.html`을 같이 고친다.
- `docs/eli5.html`은 처음 보는 사람용 한 장 설명(외부 파일 없이 브라우저로 바로 연다). 예시 질문 "어제 SMP가 가장 비쌌던 시간 5개"의 검색 점수 · JSON · 토큰은 2026-11-03에 실제로 보낸 값이다. 카탈로그나 프롬프트를 바꾸면 이 값도 달라진다.
- 회사 PC(Windows · 프록시 · pip) 설치 순서는 README 「uv 없이 pip로」가 정본이다. Windows PC(PowerShell 5.1, Python 3.12)에서 그 순서를 그대로 실행해 확인했다(프록시 제외). 순서를 바꾸면 다시 시험한다.
- 프록시 값은 `app/config.py`의 `_full_proxy()`가 pip처럼 `http://IP:80`으로 채운다. 포트를 빼면 pip는 80, 파이썬 urllib(모델 다운로드)은 443, git·curl은 1080으로 붙기 때문이다. Claude SDK(httpx2)는 scheme만 채운다.
- `MODEL_MIRROR`가 있으면 `app/config.py`가 `HF_HUB_OFFLINE=1`을 켠다. huggingface_hub 2.x는 `local_files_only=True`로 모델을 읽어도 에이전트 감지 통계(`/api/agent-harnesses`, 3초 제한)를 받으러 huggingface.co에 붙는다(2026-11-06 시험 프록시 로그로 확인).
- `requirements.txt` · `requirements-embed.txt`는 `uv.lock`에서 뽑은 것이다(회사 프록시에서 `pip install --proxy`로 설치하려고). 손으로 고치지 않는다. `pyproject.toml`이나 `uv.lock`을 바꾸면 각 파일 첫 줄 주석의 `uv export …` 명령으로 둘 다 다시 만든다.
- 모델 사본: 회사망에서 huggingface.co가 막힌 경우를 위해 `https://task.10xflow.kr/rag-models/<hf_id>/`에 같은 파일을 올려 두었다. `MODELS`의 모델을 바꾸거나 더하면 `mirror_model.py`로 사본을 다시 만들어 웹 서버에 올리고, 빈 `HF_HOME`에서 `MODEL_MIRROR=… download_model.py`로 받아 본다.
- `.env`(API 키)는 커밋하지 않는다.
- 포트 기본값은 1620(`RAG_PORT`, 화면+API). Windows는 Hyper-V · WSL · Docker의 예약 범위에 걸려 1620을 못 열 수 있다(`netsh int ipv4 show excludedportrange protocol=tcp`로 확인하고 `RAG_PORT`를 바꾼다).
