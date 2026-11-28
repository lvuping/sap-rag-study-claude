"""평가: 정답이 붙은 질문 43개(eval/questions.jsonl)로 잰다.

    uv run scripts/evaluate.py                  # 검색만 (무료, API 안 부름)
    uv run scripts/evaluate.py --llm            # 1단계 vs 2단계 전체 비교 (Claude API 비용 발생, 약 $1)
    uv run scripts/evaluate.py --llm --limit 5  # 앞 5개만

질문 35개는 카탈로그 안(정답 key 있음), 8개는 카탈로그 밖(정답 null = 거부해야 맞음).
"""

import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, search  # noqa: E402


def load_questions() -> list[dict]:
    return [json.loads(line) for line in config.EVAL_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def eval_search(name: str) -> None:
    index = search.Index(name)
    qs = load_questions()
    inside, outside = [q for q in qs if q["expect"]], [q for q in qs if not q["expect"]]
    hit1 = hit3 = 0
    rr = []
    correct_scores, outside_scores = [], []
    misses = []
    for q in inside:
        r = index.search(q["q"])
        keys = [c["key"] for c in r["ranking"]]
        rank = keys.index(q["expect"]) + 1
        hit1 += rank == 1
        hit3 += rank <= 3
        rr.append(1 / rank)
        if rank == 1:
            correct_scores.append(r["ranking"][0]["score"])
        else:
            misses.append(f"  {q['q']}  정답 {q['expect']}({rank}위)  1위 {keys[0]} {r['ranking'][0]['score']:.3f}")
    for q in outside:
        outside_scores.append(index.search(q["q"])["ranking"][0]["score"])

    n = len(inside)
    print(f"[{name}] {index.meta['model']} · {index.meta['dim']}차원")
    print(f"카탈로그 안 {n}개: Hit@1 {hit1 / n:.1%} · Hit@3 {hit3 / n:.1%} · MRR {statistics.mean(rr):.3f}")
    print(f"맞힌 질문의 1위 점수: 최저 {min(correct_scores):.3f} · 평균 {statistics.mean(correct_scores):.3f}")
    print(f"카탈로그 밖 {len(outside)}개의 1위 점수: 최고 {max(outside_scores):.3f} · 평균 {statistics.mean(outside_scores):.3f}")
    gap = min(correct_scores) - max(outside_scores)
    print(f"→ 두 점수대 사이 간격 {gap:+.3f} (양수면 기준선 하나로 깔끔히 가를 수 있다). 지금 기준선 {search.spec(name)['min_score']}")
    if misses:
        print("1위를 놓친 질문:")
        print("\n".join(misses))


def eval_llm(limit: int | None) -> None:
    from app import pipeline

    qs = load_questions()[:limit]
    rows = []
    for i, q in enumerate(qs, 1):
        row = {"q": q["q"], "expect": q["expect"]}
        for mode in ("prompt", "embedding"):
            r = pipeline.ask(q["q"], mode)
            chosen = r["plan"]["key"] if r.get("plan") and r["plan"]["decision"] == "use_template" else None
            usage = (r.get("response") or {}).get("usage") or {}
            row[mode] = {
                "chosen": chosen,
                "ok": chosen == q["expect"],
                "input": sum(usage.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
                "cache_read": usage.get("cache_read_input_tokens", 0),
                "output": usage.get("output_tokens", 0),
                "cost": r.get("cost_usd") or 0,
                "ms": r["timing"]["total_ms"],
                "llm_called": r.get("response") is not None,
                "error": (r.get("error") or {}).get("message"),
            }
        rows.append(row)
        p, e = row["prompt"], row["embedding"]
        print(f"{i:>2}. {'O' if p['ok'] else 'X'} {'O' if e['ok'] else 'X'}  {q['q']}  (정답 {q['expect']}, 1단계 {p['chosen']}, 2단계 {e['chosen']})", flush=True)
        time.sleep(0.2)

    def summary(mode: str) -> dict:
        xs = [r[mode] for r in rows]
        called = [x for x in xs if x["llm_called"]]
        return {
            "acc": sum(x["ok"] for x in xs) / len(xs),
            "input": statistics.mean(x["input"] for x in called) if called else 0,
            "cache_read": statistics.mean(x["cache_read"] for x in called) if called else 0,
            "output": statistics.mean(x["output"] for x in called) if called else 0,
            "cost": sum(x["cost"] for x in xs),
            "ms": statistics.median(x["ms"] for x in xs),
            "calls": len(called),
        }

    s1, s2 = summary("prompt"), summary("embedding")
    lines = [
        f"# 1단계 vs 2단계 비교 ({datetime.now():%Y-%m-%d %H:%M}, {config.CLAUDE_MODEL}, 임베딩 {config.EMBED_MODEL}, 질문 {len(rows)}개)",
        "",
        "| | 1단계 (임베딩 없이) | 2단계 (임베딩) |",
        "|---|---:|---:|",
        f"| 정답률 (안 35 + 밖 8) | {s1['acc']:.1%} | {s2['acc']:.1%} |",
        f"| Claude 호출 수 | {s1['calls']} | {s2['calls']} |",
        f"| 호출당 입력 토큰 (평균) | {s1['input']:,.0f} | {s2['input']:,.0f} |",
        f"| 그중 캐시에서 읽은 토큰 (평균) | {s1['cache_read']:,.0f} | {s2['cache_read']:,.0f} |",
        f"| 호출당 출력 토큰 (평균) | {s1['output']:,.0f} | {s2['output']:,.0f} |",
        f"| 전체 비용 (USD, 추정) | ${s1['cost']:.4f} | ${s2['cost']:.4f} |",
        f"| 질문당 시간 (중앙값) | {s1['ms'] / 1000:.1f}초 | {s2['ms'] / 1000:.1f}초 |",
        "",
        "| 질문 | 정답 | 1단계 | 2단계 |",
        "|---|---|---|---|",
    ]
    for r in rows:
        mark = lambda x: f"{'✅' if x['ok'] else '❌'} {x['chosen'] or '거부'}"
        lines.append(f"| {r['q']} | {r['expect'] or '거부'} | {mark(r['prompt'])} | {mark(r['embedding'])} |")
    out = config.ROOT / "eval" / f"result-{datetime.now():%Y%m%d-%H%M}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:12]))
    print(f"→ {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="Claude까지 불러 1단계와 2단계를 비교 (비용 발생)")
    ap.add_argument("--limit", type=int, help="앞 N개 질문만")
    ap.add_argument("--model", default=config.EMBED_MODEL, help="검색 평가에 쓸 임베딩 모델")
    args = ap.parse_args()
    if args.llm:
        eval_llm(args.limit)
    else:
        eval_search(args.model)
