"""uv run python -m app  →  http://127.0.0.1:1620"""

import uvicorn

from . import config

if __name__ == "__main__":
    print(f"SAP x AI RAG 학습 → http://127.0.0.1:{config.PORT}")
    uvicorn.run("app.server:app", host="127.0.0.1", port=config.PORT, log_level="warning")
