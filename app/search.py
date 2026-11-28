"""2단계: 임베딩 검색. 질문과 '뜻이 가까운' 카탈로그 항목을 숫자 계산으로 찾는다.

색인 (scripts/build_index.py, 한 번만)
  카탈로그 항목마다 문장 몇 개(제목: 설명 + 예시 질문들)를 만든다
  → 문장마다 벡터(숫자 1,024개) 하나 → index/<모델>/phrases.npy

검색 (질문마다)
  질문 → 벡터 q
  → 모든 문장 벡터와 내적 (길이 1로 맞춰 두었으므로 내적 = 코사인 유사도)
  → 항목마다 가장 높은 문장 점수를 그 항목 점수로 → 상위 3개 = 후보

벡터 DB 없이 numpy 행렬 곱 한 번이다. 문장이 68개뿐이라 이것으로 충분하다.
수십만 개가 되면 sqlite-vec, pgvector 같은 벡터 DB가 이 부분을 맡는다.
"""

import json
import threading
import time
from datetime import datetime

import numpy as np

from . import config

# 고를 수 있는 임베딩 모델. min_score는 그 모델로 잰 '카탈로그 밖 질문' 거부 기준이다
MODELS = {
    "kure-v3": {
        "hf_id": "nlpai-lab/KURE-v3",
        "dim": 1024,  # 원래 2,048차원. Matryoshka 학습 모델이라 앞 1,024개만 써도 성능이 거의 같다
        "size": "2.28GB",
        "min_score": 0.36,
    },
    "e5-small-ko": {
        "hf_id": "dragonkue/multilingual-e5-small-ko-v2",
        "dim": 384,
        "size": "0.47GB",
        "min_score": 0.58,  # 점수대가 겹쳐 기준선만으로는 다 거르지 못한다. 나머지는 Claude가 거부
    },
}

PROMPT = "query: "  # 두 모델 모두 질문 앞에 이 말을 붙여 학습했다. 카탈로그 문장도 같은 방식으로 만든다


def spec(name: str = config.EMBED_MODEL) -> dict:
    if name not in MODELS:
        raise ValueError(f"EMBED_MODEL은 {', '.join(MODELS)} 중 하나여야 합니다: {name}")
    return {"name": name, **MODELS[name]}


def phrases_of(entries: dict) -> list[dict]:
    """항목마다 '제목: 설명' 1개 + 예시 질문 여러 개. 이 문장들만 벡터가 된다 (SQL은 벡터로 만들지 않는다)."""
    out = []
    for key, e in entries.items():
        out.append({"key": key, "kind": "title", "text": f"{e['title']}: {e['description']}"})
        out += [{"key": key, "kind": "example", "text": q} for q in e["examples"]]
    return out


# ── 모델 ────────────────────────────────────────────────────────────


_model = None
_lock = threading.Lock()


def model_downloaded(name: str = config.EMBED_MODEL) -> bool:
    """모델 가중치 파일이 이 PC의 Hugging Face 캐시에 있는지 본다 (내려받지 않는다)."""
    try:
        from huggingface_hub import try_to_load_from_cache
    except ImportError:
        return False
    return isinstance(try_to_load_from_cache(spec(name)["hf_id"], "model.safetensors"), str)


def load_model(name: str = config.EMBED_MODEL):
    """처음 부를 때 한 번 읽는다 (KURE-v3는 약 3GB 메모리, 몇 초)."""
    global _model
    with _lock:
        if _model is None:
            try:
                import torch
                from sentence_transformers import SentenceTransformer
            except ImportError as e:
                raise EmbeddingUnavailable("임베딩 패키지가 없습니다. `uv sync --extra embed` (pip: `pip install -r requirements-embed.txt`) 를 실행하세요") from e
            if not model_downloaded(name):
                raise EmbeddingUnavailable(
                    f"{spec(name)['hf_id']} 모델이 없습니다. `uv run scripts/download_model.py` 로 받으세요 ({spec(name)['size']})"
                )
            device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
            _model = SentenceTransformer(spec(name)["hf_id"], device=device, local_files_only=True)
        return _model


def encode(texts: list[str], name: str = config.EMBED_MODEL) -> np.ndarray:
    """문장들 → 벡터들 (행 하나가 문장 하나). 길이를 1로 맞춘다."""
    with_model = load_model(name)
    with _lock:  # Apple GPU(MPS)는 동시 호출에 안전하지 않아 하나씩
        v = with_model.encode(texts, prompt=PROMPT, convert_to_numpy=True, batch_size=16)
    v = v[:, : spec(name)["dim"]].astype(np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True).clip(min=1e-12)
    return v


class EmbeddingUnavailable(RuntimeError):
    pass


# ── 색인 ────────────────────────────────────────────────────────────


def index_dir(name: str = config.EMBED_MODEL):
    return config.INDEX_DIR / name


def build_index(entries: dict, cache_questions: list[str], name: str = config.EMBED_MODEL) -> dict:
    """카탈로그 문장 벡터 + 자주 쓸 질문의 벡터를 미리 계산해 파일로 둔다."""
    phrases = phrases_of(entries)
    texts = [p["text"] for p in phrases]
    questions = sorted(set(cache_questions) - set(texts))
    phrase_vectors, question_vectors = encode(texts, name), encode(questions, name)
    out = index_dir(name)
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "phrases.npy", phrase_vectors)
    np.save(out / "questions.npy", question_vectors)
    meta = {
        "model": spec(name)["hf_id"],
        "dim": spec(name)["dim"],
        "prompt": PROMPT,
        "built_at": datetime.now().isoformat(timespec="seconds"),
        "phrases": phrases,
        "questions": questions,
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


class Index:
    def __init__(self, name: str = config.EMBED_MODEL):
        d = index_dir(name)
        if not (d / "meta.json").exists():
            raise EmbeddingUnavailable(f"{d.relative_to(config.ROOT)} 색인이 없습니다. `uv run scripts/build_index.py` 를 실행하세요")
        self.name = name
        self.meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        self.phrases = self.meta["phrases"]
        self.vectors = np.load(d / "phrases.npy")  # (문장 수, 차원)
        # 미리 계산한 질문 벡터. 모델이 없는 PC에서도 이 질문들은 검색할 수 있다
        cached = np.load(d / "questions.npy")
        self.cache = {t: cached[i] for i, t in enumerate(self.meta["questions"])}
        self.cache.update({p["text"]: self.vectors[i] for i, p in enumerate(self.phrases)})

    def query_vector(self, question: str) -> tuple[np.ndarray, str]:
        if question in self.cache:
            return self.cache[question], "미리 계산한 벡터"
        try:
            return encode([question], self.name)[0], f"모델({spec(self.name)['hf_id']})"
        except EmbeddingUnavailable as e:
            raise EmbeddingUnavailable(f"{e}. 모델 없이는 예시 질문(미리 계산한 {len(self.cache)}개)만 검색할 수 있습니다") from e

    def search(self, question: str, top: int = 3) -> dict:
        t = time.perf_counter()
        q, source = self.query_vector(question)
        embed_ms = (time.perf_counter() - t) * 1000

        scores = self.vectors @ q  # 문장마다 코사인 유사도 하나
        best: dict[str, dict] = {}
        for i in np.argsort(-scores):
            p = self.phrases[i]
            if p["key"] not in best:  # 항목마다 가장 높은 문장 하나만
                best[p["key"]] = {"key": p["key"], "score": round(float(scores[i]), 4), "matched": p["text"]}
        ranking = list(best.values())
        return {
            "candidates": ranking[:top],
            "ranking": ranking,
            "embed_ms": round(embed_ms),
            "source": source,
            "min_score": spec(self.name)["min_score"],
            "model": self.meta["model"],
        }


_index: Index | None = None


def get_index() -> Index:
    global _index
    if _index is None:
        _index = Index()
    return _index
