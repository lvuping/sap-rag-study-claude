"""검색만 시험: 질문 하나 → 카탈로그 항목 순위 (Claude API를 부르지 않는다, 무료)

    uv run scripts/search.py "지난달 원자력 가동률"
    uv run scripts/search.py "지난달 원자력 가동률" --phrases    # 문장 68개 점수 전부

모델이 없어도 예시 질문(미리 계산한 벡터)은 검색된다.
"""

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import catalog, search  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--phrases", action="store_true", help="항목별 1위 문장 대신 문장 전부의 점수")
    args = ap.parse_args()

    index = search.get_index()
    entries = catalog.load()
    r = index.search(args.question)
    print(f"모델 {r['model']} · 질문 벡터: {r['source']} · {r['embed_ms']}ms · 기준선 {r['min_score']}")
    print()

    if args.phrases:
        q, _ = index.query_vector(args.question)
        scores = index.vectors @ q
        for i in np.argsort(-scores):
            p = index.phrases[i]
            print(f"{scores[i]:.3f}  {p['key']:<18} {p['kind']:<7} {p['text']}")
        return

    for rank, c in enumerate(r["ranking"], 1):
        mark = "→ Claude" if rank <= len(r["candidates"]) else ""
        bar = "█" * max(0, int(c["score"] * 40))
        print(f"{rank:>2}. {c['score']:.3f} {bar:<40} {c['key']:<18} {entries[c['key']]['title']} {mark}")
        print(f"    가장 가까운 문장: {c['matched']}")
    top = r["ranking"][0]["score"]
    print()
    print("1위 점수가 기준선보다 낮다 → Claude를 부르지 않고 거부" if top < r["min_score"] else "1위 점수가 기준선 이상 → 후보 3개를 Claude에게 보낸다")


if __name__ == "__main__":
    main()
