"""SAP 대신 SQLite. 읽기 전용으로 열어 조회만 한다.

원본 프로젝트(sap/rag)는 같은 SQL을 SAP A4H(HANA)에서 RFC로 실행한다.
학습용에서는 누구나 돌릴 수 있게 같은 테이블을 SQLite에 넣었다.
"""

import sqlite3
from contextlib import closing

from . import config


def connect() -> sqlite3.Connection:
    if not config.DB_PATH.exists():
        raise FileNotFoundError("data/sap.db 가 없습니다. 먼저 `uv run scripts/load_data.py` 를 실행하세요")
    # mode=ro: 파일을 읽기 전용으로 연다. query_only: 쓰기 문장을 거부한다 (방어선 두 겹)
    conn = sqlite3.connect(config.DB_PATH.as_uri() + "?mode=ro", uri=True)
    conn.execute("PRAGMA query_only = ON")
    return conn


def run(sql: str, params: dict | None = None, max_rows: int = config.MAX_ROWS) -> dict:
    """SQL 실행. :이름 자리는 params로 '바인딩'한다 (값을 SQL 글자에 붙이지 않는다)."""
    with closing(connect()) as conn:
        cur = conn.execute(sql, params or {})
        columns = [c[0] for c in cur.description]
        rows = cur.fetchmany(max_rows + 1)
    return {
        "columns": columns,
        "rows": [list(r) for r in rows[:max_rows]],
        "truncated": len(rows) > max_rows,
    }


def code_tables() -> dict[str, list[tuple[str, str]]]:
    """코드표: LLM이 '원자력' → 'NUCL' 처럼 이름을 코드로 바꿀 때 보고, 서버가 값을 검증할 때도 쓴다."""
    pairs = lambda sql: [(str(c), str(t or "")) for c, t in run(sql)["rows"]]
    return {
        "WERKS": pairs("SELECT WERKS, NAME1 FROM ZRAG_WERKS WHERE MANDT = '001' ORDER BY WERKS"),
        "FUEL_GRP": pairs(
            "SELECT FUEL_GRP, MAX(GRP_TXT) FROM ZRAG_WERKS WHERE MANDT = '001' GROUP BY FUEL_GRP ORDER BY FUEL_GRP"
        ),
        "AREA": [("LAND", "육지"), ("JEJU", "제주")],
        "MATNR": pairs("SELECT MATNR, MAKTX FROM ZRAG_MATNR WHERE MANDT = '001' ORDER BY MATNR"),
        "REGIO": pairs("SELECT DISTINCT REGIO, REGIO FROM ZRAG_LIFNR WHERE MANDT = '001' AND REGIO <> '' ORDER BY REGIO"),
    }


def coverage() -> list[tuple[str, str, str, int]]:
    """테이블마다 데이터가 있는 기간. LLM이 '그 기간엔 데이터가 없다'를 알게 한다."""
    out = []
    for table, col in [
        ("ZRAG_PP_HOUR", "BUDAT"),
        ("ZRAG_PP_DMD", "BUDAT"),
        ("ZRAG_SMP", "BUDAT"),
        ("ZRAG_PP_MONTH", "SPMON"),
        ("ZRAG_MM_GR", "BUDAT"),
    ]:
        lo, hi, n = run(f"SELECT MIN({col}), MAX({col}), COUNT(*) FROM {table} WHERE MANDT = '001'")["rows"][0]
        out.append((table, lo, hi, n))
    return out
