"""기준일에서 "이번 주", "지난달" 같은 기간을 미리 계산해 둔다.

LLM은 날짜 계산을 자주 틀린다(요일, 월말, 윤년). 그래서 계산은 코드가 하고
LLM에게는 이 표를 보여 주며 "표에 있는 값을 그대로 쓰라"고 한다.
"""

from datetime import date, timedelta

WEEKDAYS = "월화수목금토일"  # date.weekday(): 월요일 = 0


def parse(ymd: str) -> date:
    return date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))


def fmt(d: date) -> str:
    return d.strftime("%Y%m%d")


def dash(ymd: str) -> str:
    return f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"


def weekday(ymd: str) -> str:
    return WEEKDAYS[parse(ymd).weekday()]


def is_valid(ymd: str) -> bool:
    if len(ymd) != 8 or not ymd.isdigit():
        return False
    try:
        parse(ymd)
        return True
    except ValueError:
        return False


def _month(y: int, m: int, shift: int = 0) -> tuple[date, date]:
    """y년 m월에서 shift개월 옮긴 달의 첫날과 마지막 날"""
    index = y * 12 + (m - 1) + shift
    y, m = divmod(index, 12)
    first = date(y, m + 1, 1)
    nxt = date(y + (m + 1) // 12, (m + 1) % 12 + 1, 1)
    return first, nxt - timedelta(days=1)


def named_ranges(base: str) -> dict[str, tuple[str, str]]:
    """이름 → (시작일, 종료일). 주는 월요일에 시작한다."""
    d = parse(base)
    day = timedelta(days=1)
    monday = d - timedelta(days=d.weekday())
    this_month = _month(d.year, d.month)
    last_month = _month(d.year, d.month, -1)
    last_year_month = _month(d.year - 1, d.month)
    last_year_same_day = date(d.year - 1, d.month, min(d.day, last_year_month[1].day))

    r = {
        "오늘": (d, d),
        "어제": (d - day, d - day),
        "그제": (d - 2 * day, d - 2 * day),
        "내일": (d + day, d + day),
        "모레": (d + 2 * day, d + 2 * day),
        "이번 주": (monday, monday + 6 * day),
        "지난주": (monday - 7 * day, monday - day),
        "다음 주": (monday + 7 * day, monday + 13 * day),
        "최근 7일": (d - 6 * day, d),
        "최근 30일": (d - 29 * day, d),
        "이번 달": this_month,
        "지난달": last_month,
        "올해": (date(d.year, 1, 1), date(d.year, 12, 31)),
        "작년": (date(d.year - 1, 1, 1), date(d.year - 1, 12, 31)),
        "작년 같은 날": (last_year_same_day, last_year_same_day),
        "작년 이번 주(같은 요일 기준)": (monday - 364 * day, monday - 358 * day),
        "작년 같은 달": last_year_month,
        "올해 1월 1일부터 기준일까지": (date(d.year, 1, 1), d),
        "작년 같은 기간(1월 1일부터 작년 같은 날까지)": (date(d.year - 1, 1, 1), last_year_same_day),
    }
    return {name: (fmt(a), fmt(b)) for name, (a, b) in r.items()}
