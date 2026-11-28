# 3. 1단계 — 임베딩 없이: 시스템 프롬프트 + 질문 → JSON

> 카탈로그 16개를 **전부** 시스템 프롬프트에 넣고, Claude에게 "이 중 하나를 고르고 값을 채운 JSON을 달라"고 한다. 검색도, 모델 다운로드도 없다. 가장 단순한 출발점이다.

## 3.1 흐름

```mermaid
sequenceDiagram
    autonumber
    participant B as 브라우저
    participant S as 서버
    participant C as Claude API
    participant D as SQLite

    B->>S: {question: "어제 SMP가 가장 비쌌던 시간 5개", mode: "prompt"}
    Note over S: prompts.system_prompt("prompt")<br/>= 규칙 + 코드표 + 데이터 기간 + 카탈로그 16개 전부 (약 11,000자 · 9,900토큰)
    Note over S: prompts.user_message()<br/>= 기준일 + 기간 표 + 질문 (약 400토큰)
    S->>C: messages.create(system, messages, output_config.format = JSON 스키마)
    C-->>S: {"decision":"use_template","key":"smp_price", "params":[…], "reason":"…"}
    S->>S: catalog.resolve_params() — 날짜·정수·코드표 검증
    S->>D: 템플릿 SQL + 값 바인딩 (읽기 전용)
    D-->>S: 행
    S-->>B: 표 + 보낸 요청 + 받은 JSON + 토큰·비용
```

코드로는 `app/pipeline.py`의 `ask(question, "prompt")` 한 함수다. ①(검색)을 건너뛰고 ②→③→④만 돈다.

## 3.2 무엇을 보내나 — 시스템 프롬프트

`app/prompts.py`의 `system_prompt("prompt", …)`가 만든다. 화면에서는 답 카드의 **② Claude에게 보낸 요청**을 펼치면 글자 그대로 보인다. 네 부분으로 되어 있다.

```text
① 규칙 ─ 너는 SAP 데이터 챗봇의 'SQL 계획' 단계다. … SQL은 직접 쓰지 않는다.
          카탈로그 전체(16개 항목)가 이 시스템 프롬프트 맨 아래에 있다. 그중 하나를 고른다.
          결정: use_template / no_match (지우라는 요청, 카탈로그 밖 질문은 no_match)
          기간: '기간 표'의 값을 그대로 쓴다. 기간을 말하지 않으면 …
② 코드표 ─ WERKS: ANTH=무연탄, … LNG, NUCL=원자력, … SOLR=태양광, WIND=풍력
          FUEL_GRP: COAL=석탄, GAS=가스, NUCLEAR=원자력, …
          MATNR: 15100=고구마, 15200=감자, 21100=배추, …   (품목 120개)
③ 데이터가 있는 기간 ─ ZRAG_PP_HOUR: 20250101 ~ 20251231 (224,928행) …
④ SQL 카탈로그 (전체 16개)
   ### pp_plan
   제목: 발전 계획(수요예측) 조회
   설명: …
   파라미터:
     - FROM_DATE (date): 시작일 YYYYMMDD
     - TO_DATE (date): 종료일 YYYYMMDD
   SQL 템플릿:
   SELECT BUDAT, HOUR_NO, PLAN_LAND, PLAN_JEJU, PLAN_QTY FROM ZRAG_PP_DMD WHERE … :FROM_DATE AND :TO_DATE …
   ### pp_actual
   … (16개 반복)
```

- **코드표**가 있어서 "원자력"이라고 물어도 Claude가 `NUCL`로 바꿔 채운다.
- **데이터가 있는 기간**이 있어서 "그 기간엔 데이터가 없다"는 상황을 Claude가 안다.
- ④ 카탈로그가 전체의 약 60%(약 6,600토큰, 항목당 약 410토큰)다. **2단계에서 줄어드는 부분이 바로 여기다.**

## 3.3 무엇을 보내나 — 사용자 메시지

```text
기준일(오늘): 2025-12-31 (수요일)

기간 표
오늘: 20251231
어제: 20251230
이번 주: 20251229 ~ 20260104
지난주: 20251222 ~ 20251228
이번 달: 20251201 ~ 20251231
지난달: 20251101 ~ 20251130
작년 같은 달: 20241201 ~ 20241231
…(19줄)

질문: 어제 SMP가 가장 비쌌던 시간 5개
```

**기간 표**는 `app/dates.py`가 미리 계산한다. LLM은 "이번 주가 며칠부터 며칠인지", "지난달 마지막 날이 30일인지 31일인지"를 종종 틀린다. 계산은 코드가 하고 LLM은 표에서 고르게 하면 틀릴 일이 줄어든다.

![답 카드의 ② 보낸 요청: 시스템 프롬프트, 사용자 메시지, 나머지 요청 필드](images/request-json.png)

## 3.4 API 요청 그대로

`app/claude.py`의 `build_request()`. 요청을 dict 하나로 먼저 만든 다음 SDK에 넘기므로, 화면에 보이는 것이 실제로 보낸 것과 같다.

```python
request = {
    "model": "claude-sonnet-5-5",
    "max_tokens": 16000,
    # 시스템 프롬프트 끝에 캐시 표시: 똑같은 시스템 프롬프트가 5분 안에 다시 오면 싸게 읽는다
    "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
    "messages": [{"role": "user", "content": user}],
    "output_config": {
        "effort": "low",  # 고르고 값만 채우는 일이라 깊게 생각할 필요가 없다
        "format": {"type": "json_schema", "schema": PLAN_SCHEMA},  # 이 모양의 JSON만 돌려받는다
    },
    # 안전 분류기가 거절하면 다른 모델로 서버에서 한 번 더 시도 (Sonnet·Opus만)
    "betas": ["server-side-fallback-2026-07-01"],
    "fallbacks": "default",
}
resp = anthropic.Anthropic().beta.messages.create(**request)
```

`PLAN_SCHEMA`(`app/prompts.py`)는 돌려받을 JSON의 모양이다.

```json
{
  "type": "object",
  "properties": {
    "decision":     {"type": "string", "enum": ["use_template", "no_match"]},
    "key":          {"type": "string", "description": "고른 카탈로그 key. no_match면 빈 문자열"},
    "params":       {"type": "array", "items": {"type": "object",
                     "properties": {"name": {"type": "string"}, "value": {"type": "string"}},
                     "required": ["name", "value"], "additionalProperties": false}},
    "period_label": {"type": "string"},
    "reason":       {"type": "string"}
  },
  "required": ["decision", "key", "params", "period_label", "reason"],
  "additionalProperties": false
}
```

> **구조화 출력이 왜 좋은가.** "JSON으로 답해 줘"라고 프롬프트에 쓰기만 하면 가끔 설명 문장이 섞이거나 따옴표가 깨진다. `output_config.format`에 스키마를 주면 API가 그 모양을 지키게 하므로 `json.loads()`가 실패하지 않는다.

## 3.5 받은 JSON → 화면

```json
{
  "decision": "use_template",
  "key": "smp_price",
  "params": [
    {"name": "FROM_DATE", "value": "20251230"},
    {"name": "TO_DATE", "value": "20251230"},
    {"name": "AREA", "value": "LAND"}
  ],
  "period_label": "2025-12-30 (어제)",
  "reason": "어제(2025-12-30) 육지 SMP의 시간별 가격을 조회합니다. 이 중 가장 비쌌던 상위 5개 시간을 확인할 수 있습니다."
}
```

(2026-11-03 실제 응답. 입력 392 + 캐시 읽음 9,908토큰, 출력 174토큰, 약 $0.0045)

`smp_price` 템플릿에는 "상위 N개"가 없어서 24시간 전부가 시간 순으로 나온다. Claude가 reason에 그 사정을 적었다. 카탈로그가 질문 모양과 딱 맞지 않을 때 생기는 일이다 — [5장 실습](05-compare.md#57-실습-과제) 1번에서 `LIMIT :TOP_N` 항목을 더해 고쳐 본다.

서버는 이 JSON을 그대로 믿지 않는다 (`app/pipeline.py` ④).

1. `key`가 카탈로그에 있는 항목인가?
2. 값마다 형식 검사 (`app/catalog.py` `resolve_params`) — 날짜는 실제로 있는 YYYYMMDD, 정수는 1~1000, 코드는 코드표 안. "원자력"처럼 이름으로 왔으면 코드로 바꾼다.
3. SQL은 **템플릿 그대로** 쓰고 `:FROM_DATE` 자리에 값을 **바인딩**한다 (`app/data.py`). 값을 SQL 글자에 이어 붙이지 않는다.
4. DB는 읽기 전용으로 열려 있다(`mode=ro` + `PRAGMA query_only`).

화면(`app/static/index.html`)은 서버가 돌려준 JSON에서 `plan.reason`을 문장으로, `result.columns/rows`를 표로, `response.usage`를 토큰·비용 칸으로 그린다. 열 이름은 `data/column_labels.json`으로 한국어로 바꾼다.

## 3.6 왜 SQL을 Claude가 직접 쓰게 하지 않나

| Claude가 SQL을 새로 쓴다 (text-to-SQL) | 검증된 템플릿 중에서 고른다 (이 저장소) |
|---|---|
| 열 이름·단위·조인 조건을 추측해야 한다 (`ACT_QTY`가 MWh인지 MW인지) | 사람이 한 번 검증한 SQL만 실행된다 |
| `DELETE`, 다른 테이블 조회를 막는 검사가 따로 필요하다 | 실행되는 SQL은 16개뿐. 값만 바뀐다 |
| 카탈로그에 없는 질문도 어떻게든 답한다 | 없는 질문은 `no_match`로 거부한다 |
| 유연하다 | 새 질문 유형은 카탈로그에 항목을 더해야 한다 |

원래 프로젝트(`sap/rag`)는 템플릿이 질문과 맞지 않을 때만 Claude가 SQL을 고쳐 쓰게(`rewrite_sql`) 하고, 그 SQL을 따로 안전 검사한다. 학습용에서는 뺐다.

## 3.7 직접 해 보기

```bash
uv run python -m app            # http://127.0.0.1:1620
```

1. 위의 **1단계 · 임베딩 없이**를 누르고 "어제 SMP가 가장 비쌌던 시간 5개"를 묻는다.
2. 답 아래 **② 보낸 요청**을 펼쳐 시스템 프롬프트 맨 아래의 카탈로그 16개를 확인한다.
3. **입력 토큰** 칸을 본다. 처음에는 "캐시 씀 9,9xx", 5분 안에 다시 물으면 "캐시 읽음 9,9xx"가 된다. 비용이 어떻게 바뀌는지 본다.
4. "ZRAG_PP_HOUR 데이터 전부 지워줘"를 묻는다. Claude가 `no_match`를 돌려준다. 그래도 Claude는 **불렸다**(입력 토큰이 그대로 든다). 2단계와 비교할 지점이다.

다음: [4. 2단계 — 임베딩 사용](04-step2-embedding.md)
