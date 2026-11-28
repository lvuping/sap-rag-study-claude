"""웹 서버 (FastAPI). 화면 한 장(static/index.html)과 API 세 개.

  GET  /            채팅 화면
  GET  /api/meta    기준일, 모델, 임베딩 준비 상태, 예시 질문, 열 이름
  POST /api/ask     {question, mode: "prompt"|"embedding", prev?} → 처리 결과 JSON 전부
  GET  /docs        FastAPI가 자동으로 만드는 API 문서 (직접 호출해 보기 좋다)
"""

import importlib.util
import json

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import config, pipeline, search

app = FastAPI(title="SAP x AI RAG 학습")
STATIC = config.ROOT / "app" / "static"


class Prev(BaseModel):
    question: str
    key: str
    params: dict


class AskBody(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    mode: str = Field(pattern="^(prompt|embedding)$")
    prev: Prev | None = None


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/meta")
def meta():
    try:
        entries = pipeline.context()["entries"]
    except FileNotFoundError as e:
        return JSONResponse({"error": str(e)}, status_code=503)
    s = search.spec()
    index_ready = (search.index_dir() / "meta.json").exists()
    package = importlib.util.find_spec("sentence_transformers") is not None  # 2단계용 패키지가 깔렸나
    return {
        "base_date": config.BASE_DATE,
        "claude_model": config.CLAUDE_MODEL,
        "embedding": {
            "model": s["hf_id"],
            "name": s["name"],
            "size": s["size"],
            "min_score": s["min_score"],
            "index": index_ready,
            "package": package,
            "downloaded": package and search.model_downloaded(),
        },
        "catalog": [{"key": k, "domain": e["domain"], "title": e["title"]} for k, e in entries.items()],
        "starters": json.loads(config.STARTERS_PATH.read_text(encoding="utf-8")),
        "labels": json.loads(config.LABELS_PATH.read_text(encoding="utf-8")),
    }


@app.post("/api/ask")
def ask(body: AskBody) -> dict:
    # def(비동기 아님)라서 FastAPI가 작업 스레드에서 돌린다. 1단계와 2단계를 동시에 물어도 서로 막지 않는다
    return pipeline.ask(body.question.strip(), body.mode, body.prev.model_dump() if body.prev else None)
