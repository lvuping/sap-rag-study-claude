# 2. 데이터셋

> 공개 공공데이터 30만 행을 **SAP Z 테이블 모양**으로 정리해 저장소에 넣어 두었다. 명령 한 줄로 SQLite에 올라간다.

## 2.1 한 줄로 올리기

```bash
uv run scripts/load_data.py
```

```text
ZRAG_WERKS           26행
ZRAG_PP_HOUR    224,928행
ZRAG_PP_DMD      24,792행
ZRAG_SMP         49,560행
ZRAG_PP_MONTH     2,072행
ZRAG_MATNR          120행
ZRAG_LIFNR          194행
ZRAG_MM_GR        2,139행
→ data/sap.db
```

1초 안에 끝난다. 매번 처음부터 다시 만들므로 몇 번을 돌려도 된다.

```mermaid
flowchart LR
    A["data/schema.sql<br/>테이블 정의 8개<br/>(SE11에 해당)"] --> L["scripts/load_data.py"]
    B["data/tables/*.tsv<br/>탭 구분, 첫 줄 = 열 이름<br/>(14MB)"] --> L
    L --> D[("data/sap.db<br/>SQLite 24MB")]
    D --> APP["앱은 읽기 전용으로만 연다<br/>mode=ro + query_only"]
```

## 2.2 테이블 8개 — SAP에 비유하면

전력거래소 데이터를 **PP(생산)**, 가락시장 데이터를 **MM(자재)** 으로 본다. 열 이름도 SAP 관례를 따랐다(`MANDT`, `WERKS`, `BUDAT`, `MATNR`, `LIFNR`, `MEINS` …).

| 테이블 | SAP 비유 | 내용 | 행 수 | 기간 |
|---|---|---|---:|---|
| `ZRAG_WERKS` | 플랜트 마스터 | 발전원 26종 (원자력, LNG, 태양광 …)과 묶음 | 26 | – |
| `ZRAG_PP_HOUR` | 생산 실적 | 발전원별 시간 실적(MWh)과 설비용량(MW) | 224,928 | 2025년 |
| `ZRAG_PP_DMD` | 생산 계획 vs 실적 | 전국 시간별 계획(수요예측)과 실적 | 24,792 | 2024-01 ~ 2026-10 |
| `ZRAG_SMP` | 단가 | 시간별 전력 도매가격(원/kWh), 육지·제주 | 49,560 | 2024-01 ~ 2026-10 |
| `ZRAG_PP_MONTH` | 월 집계 | 발전원 묶음별 월 입찰량·거래량(GWh) | 2,072 | 2002-01 ~ 2026-08 |
| `ZRAG_MATNR` | 자재 마스터 | 농산물 품목 120개 | 120 | – |
| `ZRAG_LIFNR` | 공급업체 마스터 | 출하지(산지) 194곳 | 194 | – |
| `ZRAG_MM_GR` | 입고(GR) | 품목·출하지·법인별 반입량과 단가 | 2,139 | **2026-09-02 하루** |

```mermaid
erDiagram
    ZRAG_WERKS ||--o{ ZRAG_PP_HOUR : "WERKS"
    ZRAG_WERKS }o--o{ ZRAG_PP_MONTH : "FUEL_GRP"
    ZRAG_MATNR ||--o{ ZRAG_MM_GR : "MATNR"
    ZRAG_LIFNR ||--o{ ZRAG_MM_GR : "LIFNR"
    ZRAG_PP_DMD {
        TEXT BUDAT "일자"
        TEXT HOUR_NO "시"
        REAL PLAN_QTY "계획 MW"
        REAL ACT_DEMAND "실적 MW"
    }
    ZRAG_SMP {
        TEXT BUDAT
        TEXT HOUR_NO
        TEXT AREA "LAND/JEJU"
        REAL SMP "원/kWh"
    }
```

열 하나하나의 뜻은 [`data/schema.sql`](../data/schema.sql)에 주석으로 달려 있다. 출처와 라이선스는 [`data/SOURCES.md`](../data/SOURCES.md).

> **기준일이 2025-12-31인 이유**: 발전원별 실적(`ZRAG_PP_HOUR`)이 2025년까지만 공개돼 있어서, 데모 안의 "오늘"을 그 마지막 날로 정했다. "이번 달"은 2025년 12월, "작년"은 2024년이다. `.env`의 `RAG_BASE_DATE`로 바꿀 수 있다.

## 2.3 SQL 카탈로그 (`data/catalog.json`)

데이터와 함께 꼭 봐야 할 파일이다. 사람이 미리 짜서 검증해 둔 SQL 템플릿 16개(PP 10, MM 6)가 들어 있다. 항목 하나는 이렇게 생겼다.

```json
{
  "key": "pp_peak",
  "domain": "PP",
  "title": "최대 수요 시간대(피크)",
  "description": "기간 안에서 전국 전력 수요(실적)가 가장 컸던 시간 순위",
  "examples": ["어제 전력 수요가 가장 많았던 시간은?", "이번 달 피크 부하 언제였어?", "하루 중 최대 수요 시간대 보여줘"],
  "sql": "SELECT BUDAT, HOUR_NO, ACT_DEMAND, PLAN_QTY\n  FROM ZRAG_PP_DMD\n WHERE MANDT = '001'\n   AND BUDAT BETWEEN :FROM_DATE AND :TO_DATE\n   AND ACT_DEMAND > 0\n ORDER BY ACT_DEMAND DESC\n LIMIT :TOP_N",
  "params": [
    {"name": "FROM_DATE", "type": "date", "description": "시작일 YYYYMMDD"},
    {"name": "TO_DATE",   "type": "date", "description": "종료일 YYYYMMDD"},
    {"name": "TOP_N",     "type": "int",  "description": "상위 몇 개", "default": "10"}
  ]
}
```

| 필드 | 누가 쓰나 |
|---|---|
| `title`, `description` | 1단계·2단계 모두 Claude에게 보낸다. 2단계에서는 **임베딩 문장**도 된다 |
| `examples` | **2단계 임베딩 검색에만** 쓴다 (Claude에게는 보내지 않는다) |
| `sql`, `params` | Claude에게 보내 "어느 값을 채울지" 알게 하고, 서버가 실행한다 |

## 2.4 내 데이터 넣기 (실습)

1. `data/schema.sql`에 `CREATE TABLE ZRAG_MY_TABLE (...)` 를 더한다.
2. 같은 이름의 TSV(`data/tables/ZRAG_MY_TABLE.tsv`, 첫 줄은 열 이름, 탭 구분)를 둔다.
3. `uv run scripts/load_data.py`
4. `data/catalog.json`에 그 테이블을 읽는 항목을 하나 더한다.
5. 1단계는 서버만 다시 켜면 바로 쓴다. 2단계는 `uv run scripts/build_index.py`로 색인을 다시 만든다.

엑셀 표는 "다른 이름으로 저장 → 텍스트(탭으로 분리)"로 TSV가 된다(UTF-8로 저장).

## 2.5 진짜 SAP에 올리려면

원래 프로젝트(`sap/rag`)는 같은 TSV를 SAP A4H(ABAP Platform 체험판, HANA)에 올려 쓴다. DDIC 테이블은 `etl/ddl/*.ddl`, 적재 RFC `Z_RAG_LOAD`와 조회 RFC `Z_RAG_QUERY`는 `etl/abap/*.abap`에 있다. 학습용에서는 SAP 없이도 돌 수 있게 SQLite로 바꿨고, 카탈로그 SQL은 HANA와 SQLite에서 똑같이 도는 문법만 쓴다(예: `LEFT` 대신 `SUBSTRING`).

다음: [3. 1단계 — 임베딩 없이](03-step1-no-embedding.md)
