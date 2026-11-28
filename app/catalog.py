"""SQL 카탈로그: 사람이 미리 검증해 둔 SQL 템플릿 16개 (data/catalog.json).

항목 하나 = key, 제목, 설명, 예시 질문, SQL 템플릿, 파라미터 정의.
LLM은 SQL을 직접 쓰지 않는다. 항목 key를 고르고 :이름 자리에 들어갈 값만 정한다.
서버는 그 값을 형식 검증한 뒤 SQLite 바인딩으로 실행한다.
"""

import json
import re

from . import config, dates


def load() -> dict[str, dict]:
    entries = json.loads(config.CATALOG_PATH.read_text(encoding="utf-8"))
    return {e["key"]: e for e in entries}


def describe(entry: dict) -> str:
    """프롬프트에 넣는 항목 설명. 1단계(전체)와 2단계(후보 3개)가 똑같은 모양을 쓴다."""
    params = "\n".join(
        f"  - {p['name']} ({p['type']}{', 기본 ' + p['default'] if 'default' in p else ''}): {p['description']}"
        for p in entry["params"]
    ) or "  (없음)"
    return (
        f"제목: {entry['title']}\n"
        f"설명: {entry['description']}\n"
        f"파라미터:\n{params}\n"
        f"SQL 템플릿:\n{entry['sql']}"
    )


class ParamError(ValueError):
    pass


def resolve_params(entry: dict, given: list[dict], codes: dict) -> dict:
    """LLM이 준 값을 검증해 SQLite 바인딩용 dict로 만든다. 틀리면 ParamError.

    - date: YYYYMMDD 이고 실제로 있는 날짜
    - int : 1~1000
    - string: 코드표가 있으면 코드표 안의 값(이름으로 왔으면 코드로 바꿈) 또는 전체 '*'
    """
    by_name = {p["name"].upper(): str(p["value"]).strip() for p in given}
    values: dict = {}
    for d in entry["params"]:
        name = d["name"]
        value = by_name.get(name, "") or d.get("default", "")
        if value == "":
            raise ParamError(f"{name} 값이 없습니다 ({d['description']})")

        if d["type"] == "date":
            if not dates.is_valid(value):
                raise ParamError(f"{name}은 YYYYMMDD 날짜여야 합니다: {value}")
        elif d["type"] == "int":
            if not value.isdigit() or not 1 <= int(value) <= 1000:
                raise ParamError(f"{name}은 1~1000 정수여야 합니다: {value}")
            value = int(value)
        elif name in codes and not (value == "*" and d.get("default") == "*"):
            hit = next((c for c, t in codes[name] if value in (c, t)), None)
            if hit is None:
                raise ParamError(f"{name} 코드표에 없는 값입니다: {value}")
            value = hit
        values[name] = value
    return values


def show_sql(sql: str, values: dict) -> str:
    """사람이 읽는 SQL (값을 글자로 끼워 넣은 모양). 실행은 이 문자열이 아니라 바인딩으로 한다."""
    def literal(m: re.Match) -> str:
        v = values[m.group(1)]
        return str(v) if isinstance(v, int) else "'" + str(v).replace("'", "''") + "'"

    return re.sub(r":([A-Z_][A-Z0-9_]*)", literal, sql)
