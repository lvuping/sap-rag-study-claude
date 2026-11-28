"""질문 하나를 처리하는 순서. 화면과 평가 스크립트가 모두 이 함수 하나를 부른다.

  1단계 (mode="prompt")                 2단계 (mode="embedding")
  ─────────────────────                 ─────────────────────────
                                        ① 임베딩 검색 → 후보 3개
                                           (1위 점수가 기준보다 낮으면 여기서 거부)
  ② 프롬프트 만들기 (카탈로그 전체)        ② 프롬프트 만들기 (후보 3개만)
  ③ Claude 호출 → JSON                  ③ Claude 호출 → JSON
  ④ 값 검증 → SQLite 실행                ④ 값 검증 → SQLite 실행
"""

import time
from functools import lru_cache

from . import catalog, claude, config, data, prompts, search


@lru_cache(maxsize=1)
def context() -> dict:
    """서버가 켜질 때 한 번 읽어 두는 것들"""
    return {"entries": catalog.load(), "codes": data.code_tables(), "coverage": data.coverage()}


def ask(question: str, mode: str, prev: dict | None = None) -> dict:
    if mode not in ("prompt", "embedding"):
        raise ValueError("mode는 prompt 또는 embedding")
    started = time.perf_counter()
    out: dict = {"mode": mode, "question": question, "search": None, "request": None, "response": None,
                 "plan": None, "sql": None, "result": None, "cost_usd": None, "error": None,
                 "timing": {"search_ms": 0, "llm_ms": 0, "sql_ms": 0, "total_ms": 0}}

    def finish(stage: str | None = None, message: str | None = None) -> dict:
        if stage:
            out["error"] = {"stage": stage, "message": message}
        out["timing"]["total_ms"] = round((time.perf_counter() - started) * 1000)
        return out

    try:
        ctx = context()
    except FileNotFoundError as e:
        return finish("data", str(e))

    # ① 2단계만: 임베딩 검색
    candidates = None
    if mode == "embedding":
        try:
            found = search.get_index().search(question, top=3)
        except search.EmbeddingUnavailable as e:
            return finish("search", str(e))
        for c in found["ranking"]:
            c["title"] = ctx["entries"][c["key"]]["title"]
        out["search"] = found
        out["timing"]["search_ms"] = found["embed_ms"]
        candidates = [dict(c, entry=ctx["entries"][c["key"]]) for c in found["candidates"]]
        # 이어서 묻는 질문은 이전 항목을 후보에 더한다 ("그럼 지난달은?"은 검색만으로는 못 찾는다)
        if prev and prev.get("key") in ctx["entries"] and all(c["key"] != prev["key"] for c in candidates):
            candidates.append({"key": prev["key"], "score": 0.0, "entry": ctx["entries"][prev["key"]]})
        if found["candidates"][0]["score"] < found["min_score"] and not prev:
            out["plan"] = {"decision": "no_match", "key": "", "params": [], "period_label": "",
                           "reason": f"카탈로그에서 비슷한 항목을 찾지 못했습니다 (1위 점수 {found['candidates'][0]['score']:.3f} < 기준 {found['min_score']}). Claude를 부르지 않았습니다."}
            return finish()

    # ② 프롬프트 → ③ Claude
    system = prompts.system_prompt(mode, ctx["entries"], ctx["codes"], ctx["coverage"])
    user = prompts.user_message(question, config.BASE_DATE, candidates, prev)
    out["request"] = claude.build_request(system, user)
    try:
        sent = claude.send(out["request"])
    except claude.ClaudeError as e:
        return finish("claude", str(e))
    out["response"], out["plan"], out["cost_usd"] = sent["response"], sent["plan"], sent["cost_usd"]
    out["timing"]["llm_ms"] = sent["ms"]

    plan = out["plan"]
    if plan["decision"] == "no_match":
        return finish()
    allowed = ctx["entries"] if mode == "prompt" else {c["key"] for c in candidates}
    if plan["key"] not in allowed:
        return finish("validate", f"Claude가 고른 key '{plan['key']}'는 고를 수 있는 항목이 아닙니다")

    # ④ 값 검증 → 실행
    entry = ctx["entries"][plan["key"]]
    try:
        values = catalog.resolve_params(entry, plan["params"], ctx["codes"])
    except catalog.ParamError as e:
        return finish("validate", str(e))
    out["sql"] = {"key": entry["key"], "title": entry["title"], "template": entry["sql"],
                  "params": values, "display": catalog.show_sql(entry["sql"], values)}
    t = time.perf_counter()
    try:
        out["result"] = data.run(entry["sql"], values)
    except Exception as e:  # noqa: BLE001 — 학습용: 어떤 오류든 화면에 그대로 보여 준다
        return finish("sql", f"{type(e).__name__}: {e}")
    out["timing"]["sql_ms"] = round((time.perf_counter() - t) * 1000)
    return finish()
