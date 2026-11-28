"""데이터셋 적재: data/tables/*.tsv → data/sap.db (SQLite)

    uv run scripts/load_data.py

1. data/schema.sql 로 테이블 8개를 만든다 (SAP의 SE11 테이블 정의에 해당).
2. 같은 이름의 TSV 파일(탭 구분, 첫 줄은 열 이름)을 읽어 넣는다.
3. 숫자 열(REAL·INTEGER)의 빈 칸은 NULL로 넣는다.

매번 처음부터 다시 만든다. 내 데이터를 넣고 싶으면 schema.sql에 테이블을 더하고
같은 이름의 TSV를 data/tables/ 에 두면 된다.
"""

import csv
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "sap.db"
SCHEMA = ROOT / "data" / "schema.sql"
TABLE_DIR = ROOT / "data" / "tables"



def main() -> None:
    DB_PATH.unlink(missing_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.executescript(SCHEMA.read_text(encoding="utf-8"))

    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY rowid")]
    for table in tables:
        path = TABLE_DIR / f"{table}.tsv"
        if not path.exists():
            sys.exit(f"{path} 가 없습니다")

        # 열 이름과 타입을 테이블 정의에서 읽는다
        info = db.execute(f"PRAGMA table_info({table})").fetchall()
        names = [c[1] for c in info]
        numeric = [c[2] in ("REAL", "INTEGER") for c in info]

        with path.open(encoding="utf-8", newline="") as f:
            reader = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            header = next(reader)
            if header != names:
                sys.exit(f"{path.name} 머리글이 schema.sql과 다릅니다\n  파일: {header}\n  정의: {names}")
            rows = [
                [None if (num and cell == "") else cell for cell, num in zip(row, numeric)]
                for row in reader
                if row
            ]

        marks = ", ".join("?" * len(names))
        db.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
        print(f"{table:<14} {len(rows):>8,}행")

    db.commit()
    db.execute("ANALYZE")
    db.close()
    print(f"→ {DB_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
