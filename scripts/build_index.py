"""임베딩 색인 만들기: data/catalog.json → index/<모델>/

    uv run scripts/build_index.py                # .env의 EMBED_MODEL
    uv run scripts/build_index.py e5-small-ko

만드는 것
  meta.json      벡터가 된 문장 목록(항목 key, 종류, 글), 모델 이름, 차원
  phrases.npy    문장마다 벡터 하나 (문장 수 × 차원)
  questions.npy  예시·평가 질문의 벡터 (모델 없이도 이 질문들은 검색되게)

카탈로그의 제목·설명·예시 질문을 바꾸면 다시 만든다. SQL만 바꿨으면 다시 만들 필요 없다.
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import catalog, config, search  # noqa: E402


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else config.EMBED_MODEL
    entries = catalog.load()
    starters = [q for qs in json.loads(config.STARTERS_PATH.read_text(encoding="utf-8")).values() for q in qs]
    evals = [json.loads(line)["q"] for line in config.EVAL_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]

    t = time.perf_counter()
    meta = search.build_index(entries, starters + evals, name)
    print(f"모델 {meta['model']} · {meta['dim']}차원")
    print(f"카탈로그 {len(entries)}항목 → 문장 {len(meta['phrases'])}개, 미리 계산한 질문 {len(meta['questions'])}개")
    print(f"{time.perf_counter() - t:.1f}초 → {search.index_dir(name).relative_to(config.ROOT)}/")


if __name__ == "__main__":
    main()
