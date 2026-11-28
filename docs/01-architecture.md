# 1. 전체 구성

> 한 줄 요약: 브라우저가 질문을 보내면, 서버가 **시스템 프롬프트 + 질문**을 Claude API로 보내고, Claude가 돌려준 **JSON**(어느 SQL을 어떤 값으로)을 검증해 SQLite에서 실행한 뒤 표로 돌려준다. 2단계는 그 앞에 **임베딩 검색**이 하나 더 붙는다.

## 1.1 구성도

```mermaid
flowchart LR
    U["브라우저<br/>app/static/index.html"] -- "POST /api/ask<br/>{question, mode}" --> S["FastAPI 서버<br/>app/server.py"]
    S --> P["처리 순서<br/>app/pipeline.py"]

    subgraph S2["2단계에만 있는 것"]
        E["임베딩 검색<br/>app/search.py"]
        IDX[("색인<br/>index/kure-v3/*.npy")]
        M["임베딩 모델<br/>KURE-v3 (2.28GB)"]
        E --- IDX
        E -. "처음 보는 질문만" .- M
    end

    P -- "① 후보 3개" --> E
    P -- "② 프롬프트 만들기" --> PR["app/prompts.py"]
    PR --> CAT[("SQL 카탈로그<br/>data/catalog.json")]
    P -- "③ 요청 보내기" --> C["app/claude.py"]
    C -- "system + messages<br/>+ JSON 스키마" --> API(["Claude API"])
    API -- "JSON<br/>{decision, key, params, reason}" --> C
    P -- "④ 값 검증 · 실행" --> D["app/data.py"]
    D --> DB[("SQLite<br/>data/sap.db<br/>= SAP 대신")]
    P -- "결과 JSON 전부" --> S
    S -- "표 · 토큰 · 비용<br/>보낸 요청 · 받은 JSON" --> U
```

| 구성 요소 | 실제 SAP 프로젝트라면 | 이 학습용에서는 |
|---|---|---|
| 데이터 | SAP HANA의 Z 테이블 | SQLite 파일 하나 (`data/sap.db`) |
| SQL 실행 | RFC → ADBC로 HANA 조회 | Python `sqlite3` 읽기 전용 |
| LLM | Claude API | Claude API (같음) |
| 임베딩 검색 | 벡터 DB(sqlite-vec 등) | numpy 행렬 곱 한 번 |
| 화면 | React | HTML 파일 한 장(빌드 없음) |

## 1.2 파일 지도

| 파일 | 하는 일 | 1단계 | 2단계 |
|---|---|:---:|:---:|
| `app/server.py` | 웹 서버. 화면 한 장과 API 세 개 | ✓ | ✓ |
| `app/pipeline.py` | 질문 하나의 처리 순서 (이 파일부터 읽기) | ✓ | ✓ |
| `app/prompts.py` | 시스템 프롬프트 · 사용자 메시지 · JSON 스키마. **두 단계의 차이가 여기 있다** | ✓ | ✓ |
| `app/claude.py` | Claude API 요청 만들기 · 보내기 · 토큰과 비용 | ✓ | ✓ |
| `app/catalog.py` | 카탈로그 읽기, Claude가 준 값 검증 | ✓ | ✓ |
| `app/data.py` | SQLite 읽기 전용 실행, 코드표, 데이터 기간 | ✓ | ✓ |
| `app/dates.py` | 기준일에서 "이번 주", "지난달" 미리 계산 | ✓ | ✓ |
| `app/search.py` | 임베딩 모델, 색인, 코사인 유사도 검색 | | ✓ |
| `app/static/index.html` | 채팅 화면 (HTML + CSS + JS 한 파일) | ✓ | ✓ |
| `scripts/load_data.py` | TSV → SQLite 적재 | ✓ | ✓ |
| `scripts/download_model.py` | 임베딩 모델 받기 (Hugging Face 또는 `MODEL_MIRROR` 사본) | | ✓ |
| `scripts/mirror_model.py` | 모델 사본 만들기 (사본 서버를 운영하는 사람만) | | |
| `scripts/build_index.py` | 카탈로그 → 벡터 색인 | | ✓ |
| `scripts/search.py` | 검색만 시험 (API 안 부름) | | ✓ |
| `scripts/evaluate.py` | 정답 붙은 질문 43개로 평가 · 비교 | ✓ | ✓ |

## 1.3 요청 하나의 흐름

```mermaid
sequenceDiagram
    autonumber
    participant B as 브라우저
    participant S as 서버(pipeline)
    participant V as 임베딩 검색
    participant C as Claude API
    participant D as SQLite

    B->>S: POST /api/ask {question, mode}
    alt mode = embedding (2단계)
        S->>V: 질문
        V-->>S: 후보 3개 + 점수
        Note over S: 1위 점수 < 기준이면<br/>여기서 거부 (Claude 안 부름)
    end
    S->>C: system(규칙·코드표·[카탈로그 전체]) + user(기준일·기간표·[후보 3개]·질문)
    C-->>S: JSON {decision, key, params, period_label, reason}
    S->>S: key가 고를 수 있는 항목인가? 값 형식은 맞나?
    S->>D: 템플릿 SQL + 값 바인딩
    D-->>S: 열 · 행
    S-->>B: 결과 + 보낸 요청 + 받은 JSON + 토큰 · 시간 · 비용
```

## 1.4 `/api/ask`의 입력과 출력

입력 (브라우저 → 서버):

```json
{ "question": "이번 주 LNG 발전 실적은?", "mode": "embedding", "prev": null }
```

출력 (서버 → 브라우저, 줄임):

```json
{
  "mode": "embedding",
  "search":   { "candidates": [{"key": "pp_actual", "score": 1.0, "matched": "이번 주 LNG 발전 실적은?"}, "…"], "min_score": 0.36 },
  "request":  { "model": "claude-sonnet-5-5", "system": ["…"], "messages": ["…"], "output_config": {"format": {"type": "json_schema", "schema": "…"}} },
  "response": { "stop_reason": "end_turn", "usage": {"input_tokens": 2122, "cache_read_input_tokens": 3293, "output_tokens": 197} },
  "plan":     { "decision": "use_template", "key": "pp_actual",
                "params": [{"name": "FROM_DATE", "value": "20251229"}, {"name": "TO_DATE", "value": "20260104"}, {"name": "WERKS", "value": "LNG"}, {"name": "FUEL_GRP", "value": "*"}],
                "period_label": "2025-12-29 ~ 2026-01-04 (이번 주)", "reason": "이번 주 LNG 발전원의 일자별 실제 전력거래량(MWh)을 조회합니다." },
  "sql":      { "key": "pp_actual", "display": "SELECT … WHERE p.BUDAT BETWEEN '20251229' AND '20260104' …", "params": {"FROM_DATE": "20251229", "…": "…"} },
  "result":   { "columns": ["BUDAT", "PLANT", "GRP_TXT", "ACT_MWH"], "rows": [["20251229", "LNG", "가스", 425265.415], "…"] },
  "timing":   { "search_ms": 0, "llm_ms": 2410, "sql_ms": 1, "total_ms": 2420 },
  "cost_usd": 0.0065,
  "error": null
}
```

서버를 켠 뒤 `http://127.0.0.1:1620/docs`를 열면 FastAPI가 만든 화면에서 이 API를 직접 불러 볼 수 있다. 터미널에서는:

```bash
curl -s http://127.0.0.1:1620/api/ask -H 'Content-Type: application/json' \
  -d '{"question": "어제 SMP가 가장 비쌌던 시간 5개", "mode": "prompt"}' | python3 -m json.tool | head -40
```

## 1.5 용어

| 용어 | 뜻 |
|---|---|
| **RAG** (Retrieval-Augmented Generation) | LLM에게 묻기 전에 관련 자료를 **찾아서(Retrieval)** 프롬프트에 넣어 주는 방식. 여기서 찾는 자료는 "SQL 템플릿" |
| **SQL 카탈로그** | 사람이 미리 검증해 둔 SQL 템플릿 16개 (`data/catalog.json`). LLM은 SQL을 새로 짓지 않고 이 중 하나를 고른다 |
| **시스템 프롬프트** | 요청의 `system`. 역할 · 규칙 · 참고 자료. 질문마다 바뀌지 않는 부분 |
| **사용자 메시지** | 요청의 `messages[0]`. 이번 질문과 질문마다 바뀌는 자료 |
| **구조화 출력** | 요청의 `output_config.format`에 JSON 스키마를 주면, Claude가 그 모양의 JSON만 돌려준다 |
| **프롬프트 캐시** | 똑같은 앞부분(시스템 프롬프트)을 5분 안에 다시 보내면 입력 단가의 10%로 읽는다 |
| **임베딩** | 문장을 숫자 목록(벡터)으로 바꾼 것. 뜻이 비슷한 문장은 벡터 방향이 비슷하다 |
| **코사인 유사도** | 두 벡터의 방향이 얼마나 같은지(−1 ~ 1). 길이를 1로 맞춘 벡터라면 내적과 같다 |
| **기준선(min_score)** | 검색 1위 점수가 이보다 낮으면 "카탈로그 밖 질문"으로 보고 Claude를 부르지 않는다 |
| **바인딩** | SQL의 `:FROM_DATE` 자리에 값을 DB 드라이버가 넣게 하는 것. 값을 SQL 글자에 이어 붙이지 않으므로 SQL 주입이 안 된다 |

다음: [2. 데이터셋](02-data.md)
