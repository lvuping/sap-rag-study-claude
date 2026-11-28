"""설정 한곳: 경로, .env, 기준일, 모델 이름."""

import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _full_proxy(value: str) -> str:
    """pip --proxy 처럼 'IP'나 'IP:포트'만 적어도 되게 http://IP:포트 로 채운다.
    포트를 빼면 pip는 80으로, 파이썬 urllib(모델 다운로드)은 443으로 붙기 때문에 pip에 맞춰 80을 적어 둔다."""
    url = urlsplit(value if "://" in value else f"http://{value}")
    if url.port is None:
        url = url._replace(netloc=f"{url.netloc}:{443 if url.scheme == 'https' else 80}")
    return url.geturl()


for _name in ("HTTPS_PROXY", "HTTP_PROXY"):  # 회사 프록시 (.env). Claude API 호출과 모델 다운로드가 쓴다
    if os.getenv(_name):
        os.environ[_name] = _full_proxy(os.environ[_name])

# 모델 사본(MODEL_MIRROR)을 쓰는 PC는 Hugging Face에 붙지 못하는 곳이다. 모델을 읽을 때
# huggingface_hub가 huggingface.co에 묻는 일(에이전트 통계 등, 최대 3초)을 끈다
if os.getenv("MODEL_MIRROR"):
    os.environ.setdefault("HF_HUB_OFFLINE", "1")

DB_PATH = ROOT / "data" / "sap.db"  # scripts/load_data.py 가 만든다
CATALOG_PATH = ROOT / "data" / "catalog.json"  # 검증해 둔 SQL 템플릿 16개
LABELS_PATH = ROOT / "data" / "column_labels.json"  # 화면에 보일 열 이름(한국어)
STARTERS_PATH = ROOT / "data" / "starters.json"  # 화면의 예시 질문
EVAL_PATH = ROOT / "eval" / "questions.jsonl"  # 정답이 붙은 평가 질문
INDEX_DIR = ROOT / "index"  # 임베딩 색인 (2단계)

# 데모 안의 "오늘". 발전원별 실적이 2025년까지만 있어서 2025-12-31로 둔다
BASE_DATE = os.getenv("RAG_BASE_DATE", "20251231")

# SQL 계획을 맡길 Claude 모델. 더 싸게 시험하려면 claude-haiku-5-5
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")

# 2단계 임베딩 모델: kure-v3(2.28GB, 기본) 또는 e5-small-ko(0.47GB, 가벼운 대안)
EMBED_MODEL = os.getenv("EMBED_MODEL", "kure-v3")

PORT = int(os.getenv("RAG_PORT", "1620"))
MAX_ROWS = 1000  # 화면으로 돌려줄 최대 행 수
