# 6. 임베딩 모델 — 받는 법과 대안

> KURE-v3는 파일 하나가 **2.28GB**라 GitHub에 올릴 수 없다. 대신 ① 모델로 **미리 계산한 벡터**를 저장소에 넣었고, ② 원본은 명령 한 줄로 받으며, ③ 가벼운 대안 모델(0.47GB)도 준비했다.

## 6.1 왜 저장소에 못 넣나

| | 크기 · 한도 |
|---|---|
| KURE-v3 `model.safetensors` | **2,281,852,496바이트** (2.28GB = 2.13GiB), 파일 하나 |
| GitHub 일반 파일 | 파일당 100MB |
| GitHub LFS (Free · Pro) | 파일당 **2GB** — 넘는다. Team 4GB, Enterprise Cloud 5GB |
| GitHub Release 첨부 | 파일당 **2GiB 미만** — 넘는다 |

(GitHub 문서 "About Git Large File Storage", "About releases", 2026-11-03 확인.) 파일을 쪼개 올렸다가 합치는 방법도 있지만, 모델은 원래 Hugging Face에 공개돼 있으므로(Apache-2.0) 거기서 받는 것이 가장 간단하고 정확하다.

## 6.2 네 가지 길

| | 받는 양 | 아무 질문이나 검색 | 검색 정확도 | 할 일 |
|---|---|:---:|---|---|
| **A. 미리 계산한 벡터** (기본 포함) | 0 | ✗ 예시·평가 질문 119개만 | KURE-v3와 같음 | 없음 |
| **B. KURE-v3 원본** | 2.28GB + PyTorch 약 0.9GB | ✓ | Hit@1 82.9%, Hit@3 97.1% | `uv sync --extra embed` → `uv run scripts/download_model.py` |
| **C. e5-small-ko** (가벼운 대안) | 0.47GB + PyTorch 약 0.9GB | ✓ | Hit@1 77.1%, Hit@3 97.1% | 위 + `EMBED_MODEL=e5-small-ko` |
| **D. KURE API** (설치 없음) | 0 | ✓ | KURE-v3와 같음(2,048차원) | 키 발급 + 코드 한 곳 수정 (이 저장소에서는 시험 안 함) |

### A. 미리 계산한 벡터 — 아무것도 받지 않고 시작

저장소의 `index/kure-v3/`에는 카탈로그 문장 68개와, 화면의 예시 질문·평가 질문 51개의 벡터가 KURE-v3로 미리 계산돼 들어 있다. 질문이 이 119개 중 하나와 **글자까지 같으면** 모델 없이 그 벡터를 쓴다(`app/search.py` `Index.query_vector`). 그래서 clone 직후 API 키만 있으면 화면의 예시 질문으로 2단계까지 모두 해 볼 수 있다. 처음 보는 질문을 하면 "모델이 없다"는 안내가 나온다.

### B. KURE-v3 원본 — 권장

```bash
uv sync --extra embed              # PyTorch, sentence-transformers (약 0.9GB)
uv run scripts/download_model.py   # nlpai-lab/KURE-v3 → ~/.cache/huggingface (2.28GB, 한 번만)
```

uv 없이 pip로 설치했다면 `.venv\Scripts\python -m pip install -r requirements-embed.txt --proxy http://프록시IP:80` → `.venv\Scripts\python scripts\download_model.py`. 모델 다운로드도 프록시를 거쳐야 하면 `.env`에 `HTTPS_PROXY=프록시IP`를 넣는다. 회사 PC 설치 순서 전체는 README [uv 없이 pip로](../README.md#uv-없이-pip로-회사-프록시-등)에 있다.

회사망에서 huggingface.co가 막혀 있으면 `.env`에 `MODEL_MIRROR=https://task.10xflow.kr/rag-models`를 넣는다. `download_model.py`가 Hugging Face 대신 그 주소의 `manifest.json`(파일 목록 · 크기 · sha256)을 읽고 파일을 받아, 확인이 끝나면 Hugging Face 캐시와 같은 자리(`~/.cache/huggingface/hub/models--…`)에 둔다. 그래서 `app/search.py`는 모델을 어디서 받았는지 모르고 그대로 읽는다. 사본은 Hugging Face에 붙는 PC에서 `scripts/mirror_model.py`로 만들어 웹 서버에 올린 것이다(같은 commit, 같은 파일).

- 1.1B 파라미터, 한국어·영어 검색 모델. 고려대 NLP&AI 연구실(nlpai-lab), Apache-2.0. MTEB 한국어 검색 평균 nDCG@10 0.80(모델 카드).
- Apple Silicon Mac(MPS)에서 읽기 + 첫 문장 계산 약 3초, 그 뒤 질문 하나 약 0.1초. 메모리는 약 3GB를 쓴다. NVIDIA GPU가 있으면 CUDA, 없으면 CPU로 돈다(CPU는 느리지만 질문 하나는 된다).
- 서버는 2단계에서 **처음 보는 질문이 왔을 때** 모델을 읽는다. 1단계만 쓰면 모델을 읽지 않는다.

### C. e5-small-ko — 노트북이 가벼울 때

`dragonkue/multilingual-e5-small-ko-v2`(118M 파라미터, 384차원, Apache-2.0). `intfloat/multilingual-e5-small`을 한국어 검색용으로 더 학습한 모델이다.

```bash
uv sync --extra embed
uv run scripts/download_model.py e5-small-ko
echo "EMBED_MODEL=e5-small-ko" >> .env
uv run scripts/build_index.py      # 저장소에 이미 index/e5-small-ko/ 가 있으니 생략해도 된다
```

같은 질문 43개로 잰 값(`uv run scripts/evaluate.py --model …`):

| | KURE-v3 | e5-small-ko | (참고) intfloat e5-small |
|---|---:|---:|---:|
| 크기 | 2.28GB | 0.47GB | 0.47GB |
| 차원 | 1,024 (2,048에서 자름) | 384 | 384 |
| Hit@1 | **82.9%** | 77.1% | 60.0% |
| Hit@3 | **97.1%** | **97.1%** | 91.4% |
| MRR | **0.902** | 0.869 | – |
| 맞힌 질문 1위 점수 최저 | 0.394 | 0.593 | – |
| 밖 질문 1위 점수 최고 | 0.321 | **0.651** | – |
| 두 점수대 | 떨어져 있음 → 기준선 0.36 하나로 8개 모두 거부 | **겹침** → 기준선 0.58로 5개 거부, 나머지 3개는 Claude가 거부 | – |

Claude가 상위 3개에서 고르므로 **Hit@3가 같으면 최종 정답률은 비슷하다.** 차이는 거부에서 난다: 작은 모델은 "날씨", "환율" 같은 질문도 점수가 0.6대로 높게 나와 기준선만으로 다 거르지 못하고, 그만큼 Claude를 더 부른다. **점수의 절댓값은 모델마다 다르다** — 0.6이 KURE-v3에서는 아주 높은 점수지만 e5-small-ko에서는 평범한 점수다. 모델을 바꾸면 기준선을 꼭 다시 잰다.

### D. KURE API — 설치 없이

KURE-v3는 [kure.kullm.ai](https://kure.kullm.ai/)에서 OpenAI 호환 API로도 제공된다(GitHub로 로그인해 키를 받는다고 모델 카드에 적혀 있다). 이 저장소에는 그 경로를 넣지 않았고 **직접 시험하지 않았다.** 바꾸려면 `app/search.py`의 `encode()` 하나만 바꾸면 된다. 모델 카드의 예시를 옮기면 대략 이렇다.

```python
# app/search.py 의 encode() 를 바꾼 예 (시험 안 함). 색인도 이 함수로 다시 만들어야 한다
import json, os, urllib.request

def encode(texts, name=None):
    body = json.dumps({"model": "kure-v3", "input": texts, "input_type": "query", "dimensions": 1024}).encode()
    req = urllib.request.Request("https://kure.kullm.ai/api/v1/embeddings", data=body, headers={
        "Authorization": f"Bearer {os.environ['KURE_API_KEY']}", "Content-Type": "application/json"})
    data = json.load(urllib.request.urlopen(req))["data"]
    v = np.array([d["embedding"] for d in data], dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)
```

질문과 카탈로그 문장이 외부 서비스로 나간다는 점은 알고 쓴다. 회사 SAP 데이터를 다룬다면 로컬 모델(B, C)이 낫다.

## 6.3 모델을 바꿀 때 지킬 것

1. **색인과 질문은 같은 모델로.** 다른 모델의 벡터끼리는 비교할 수 없다(차원부터 다르다). 그래서 색인은 `index/<모델>/`에 따로 두고, `meta.json`에 모델 이름을 적어 둔다.
2. **같은 앞말(prompt).** 두 모델 모두 `"query: "`를 앞에 붙여 학습됐다. 이 저장소는 질문과 카탈로그 문장 **모두** `"query: "`로 만든다. 원래 프로젝트에서 문서용 `"passage: "`와 비교해 보니, 1위 정확도는 passage가 조금 높았지만 안 질문과 밖 질문의 점수대가 겹쳐서 query를 골랐다.
3. **기준선을 다시 잰다.** `uv run scripts/evaluate.py --model <이름>`의 "맞힌 질문 최저"와 "밖 질문 최고" 사이에 둔다. `app/search.py`의 `MODELS`에 적는다.
4. **차원을 줄이고 싶으면.** KURE-v3는 Matryoshka 학습이라 2,048 → 1,024 → 512 → 256으로 앞부분만 잘라 써도 된다(`MODELS["kure-v3"]["dim"]`). 줄일수록 저장 공간과 계산이 줄고 정확도는 조금씩 떨어진다. 자른 뒤에는 길이를 다시 1로 맞춘다(`encode()`가 한다).

## 6.4 다른 모델을 더하려면

```python
# app/search.py
MODELS = {
    ...,
    "my-model": {"hf_id": "회사/모델이름", "dim": 768, "size": "1.1GB", "min_score": 0.0},  # 기준선은 재고 나서
}
```

```bash
uv run scripts/download_model.py my-model
uv run scripts/build_index.py my-model
uv run scripts/evaluate.py --model my-model     # Hit@1·Hit@3·점수대 → min_score 정하기
```

Sentence Transformers로 읽히는 모델이면 된다. 모델마다 질문 앞말이 다를 수 있으니(`"query: "`, `"검색 질의: "`, 없음 …) 모델 카드를 확인하고 `PROMPT`를 맞춘다.

처음으로: [README](../README.md)
