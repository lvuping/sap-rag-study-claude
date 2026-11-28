"""Claude에게 보내는 글을 만든다. 1단계와 2단계의 차이는 거의 전부 이 파일에 있다.

            시스템 프롬프트                        사용자 메시지
  1단계   규칙 + 코드표 + 카탈로그 전체 16개    기준일 · 기간 표 · 질문
  2단계   규칙 + 코드표                       기준일 · 기간 표 · 검색 후보 3개 · 질문

1단계는 카탈로그 전체가 늘 같으므로 시스템 프롬프트에 두고 캐시한다.
2단계는 질문마다 후보가 바뀌므로 사용자 메시지에 넣는다.
"""

from . import catalog as cat
from . import dates

RULES = """너는 SAP 데이터 챗봇의 'SQL 계획' 단계다. 사용자의 한국어 질문을 보고 SQL 카탈로그에서 알맞은 항목 하나를 골라 파라미터 값을 채운다. SQL은 직접 쓰지 않는다. 서버가 고른 항목의 SQL 템플릿에 네 값을 넣어 실행한다.

{where}

결정
- use_template: 질문에 답할 수 있는 항목이 있으면 그 key를 고르고 params에 값을 채운다.
- no_match: 맞는 항목이 없을 때. 데이터를 바꾸거나 지우라는 요청, 카탈로그에 없는 데이터, 데이터와 상관없는 질문도 no_match다. 억지로 고르지 않는다. 이때 key는 빈 문자열, params는 빈 배열이다.

기간
- 사용자 메시지의 '기간 표'에 있는 표현은 표의 값을 그대로 쓴다. 표에 없는 기간(예: 3월, 2025년 상반기, 지난 3일)은 기준일로 직접 계산한다.
- 기간을 말하지 않으면: 시간별 조회(계획, SMP)는 기준일 하루, 일별 조회는 최근 7일, 월별 추이는 올해, 순위·비중은 이번 달.
- "작년 대비", "전년 동기"는 같은 길이의 1년 전 기간을 비교 기간(PREV_FROM, PREV_TO)으로 쓴다.
- 날짜 값은 YYYYMMDD 여덟 자리다.

코드 파라미터
- 아래 코드표의 코드만 쓴다. 사용자가 이름으로 말하면 코드로 바꾼다. 전체는 '*'.
- 이전 질문이 주어지면 "그럼 지난달은?" 같은 후속 질문은 이전 항목과 조건을 이어받고 바뀐 부분만 고친다.

reason은 화면에 보이는 한 문장이다. 무엇을 어떤 기간·조건으로 조회하는지 쉬운 말로 쓴다.

코드표
{codes}

데이터가 있는 기간
{coverage}"""

WHERE = {
    "prompt": "카탈로그 전체(16개 항목)가 이 시스템 프롬프트 맨 아래에 있다. 그중 하나를 고른다.",
    "embedding": "카탈로그 중 질문과 비슷한 후보를 벡터 검색이 골라 사용자 메시지에 넣어 준다. 후보 중 하나를 고르고, 후보에 없는 key는 쓰지 않는다.",
}

# Claude가 돌려줄 JSON의 모양. API의 구조화 출력(output_config.format)이 이 모양을 보장한다
PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["use_template", "no_match"]},
        "key": {"type": "string", "description": "고른 카탈로그 key. no_match면 빈 문자열"},
        "params": {
            "type": "array",
            "description": "템플릿 파라미터 이름과 값. 날짜는 YYYYMMDD",
            "items": {
                "type": "object",
                "properties": {"name": {"type": "string"}, "value": {"type": "string"}},
                "required": ["name", "value"],
                "additionalProperties": False,
            },
        },
        "period_label": {"type": "string", "description": "사람이 읽는 조회 기간. 예: 2025-12-22 ~ 2025-12-28 (이번 주)"},
        "reason": {"type": "string", "description": "무엇을 어떤 기간·조건으로 조회하는지 한국어 한 문장"},
    },
    "required": ["decision", "key", "params", "period_label", "reason"],
    "additionalProperties": False,
}


def system_prompt(mode: str, entries: dict, codes: dict, coverage: list) -> str:
    code_text = "\n".join(
        f"{name}: " + ", ".join(f"{c}={t}" if t and t != c else c for c, t in pairs) for name, pairs in codes.items()
    )
    cov_text = "\n".join(f"{t}: {lo} ~ {hi} ({n:,}행)" for t, lo, hi, n in coverage)
    text = RULES.format(where=WHERE[mode], codes=code_text, coverage=cov_text)
    if mode == "prompt":
        # 1단계: 카탈로그 전체를 그대로 붙인다
        blocks = [f"### {key}\n{cat.describe(e)}" for key, e in entries.items()]
        text += f"\n\nSQL 카탈로그 (전체 {len(entries)}개)\n\n" + "\n\n".join(blocks)
    return text


def user_message(question: str, base_date: str, candidates: list | None = None, prev: dict | None = None) -> str:
    ranges = "\n".join(f"{name}: {a}" + ("" if a == b else f" ~ {b}") for name, (a, b) in dates.named_ranges(base_date).items())
    parts = [f"기준일(오늘): {dates.dash(base_date)} ({dates.weekday(base_date)}요일)", f"기간 표\n{ranges}"]
    if prev:
        parts.append(f"이전 질문: {prev['question']}\n이전에 고른 항목: {prev['key']}, 값: {prev['params']}")
    if candidates is not None:
        # 2단계: 검색이 찾은 후보만 붙인다
        blocks = [
            f"### 후보 {i}: {c['key']} (유사도 {c['score']:.3f})\n{cat.describe(c['entry'])}"
            for i, c in enumerate(candidates, 1)
        ]
        parts.append("후보\n\n" + "\n\n".join(blocks))
    parts.append(f"질문: {question}")
    return "\n\n".join(parts)
