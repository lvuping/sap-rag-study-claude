"""임베딩 모델 받기 (Hugging Face → ~/.cache/huggingface)

    uv run scripts/download_model.py                 # .env의 EMBED_MODEL (기본 kure-v3, 2.28GB)
    uv run scripts/download_model.py e5-small-ko     # 가벼운 대안 (0.47GB)

모델은 GitHub에 올릴 수 없을 만큼 크다(KURE-v3 파일 하나가 2.28GB, GitHub 한도는 파일당 2GB).
그래서 저장소에는 '모델로 미리 계산한 벡터'만 넣고, 모델은 원본 저장소에서 받는다.

Hugging Face에 못 붙는 곳(회사망 등)에서는 .env에 MODEL_MIRROR=사본 주소 를 넣는다.
그러면 Hugging Face 대신 그 주소에서 받아 Hugging Face 캐시와 같은 자리에 둔다.
나머지 코드는 모델을 어디서 받았는지 모른다. 사본은 scripts/mirror_model.py 로 만든다.
"""

import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, search  # noqa: E402

# 받을 파일 (모델을 읽는 데 필요한 것만)
FILES = ["*.json", "*.safetensors", "*.txt", "*.model", "1_Pooling/*", "2_Normalize/*", "tokenizer*", "sentencepiece*"]


def from_huggingface(s: dict) -> str:
    from huggingface_hub import snapshot_download

    return snapshot_download(s["hf_id"], allow_patterns=FILES)


def from_mirror(s: dict, mirror: str) -> Path:
    """사본 서버의 manifest.json에 적힌 파일을 받고, 크기와 sha256이 맞으면 HF 캐시 자리에 둔다."""
    from huggingface_hub.constants import HF_HUB_CACHE

    base = f"{mirror.rstrip('/')}/{s['hf_id']}"
    with urllib.request.urlopen(f"{base}/manifest.json", timeout=30) as r:
        manifest = json.load(r)
    repo = Path(HF_HUB_CACHE) / ("models--" + s["hf_id"].replace("/", "--"))
    snapshot = repo / "snapshots" / manifest["commit"]

    for f in manifest["files"]:
        dest = snapshot / f["path"]
        if dest.exists() and dest.stat().st_size == f["size"]:
            continue  # 지난번에 다 받은 파일
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")  # 끊기면 다시 실행할 때 이어 받는다
        have = part.stat().st_size if part.exists() else 0
        if have < f["size"]:
            req = urllib.request.Request(f"{base}/{f['path']}", headers={"Range": f"bytes={have}-"} if have else {})
            with urllib.request.urlopen(req, timeout=60) as r:
                if getattr(r, "status", 200) != 206:  # 서버가 이어 받기를 못 하면 처음부터
                    have = 0
                with open(part, "ab" if have else "wb") as out:
                    while chunk := r.read(1 << 20):
                        out.write(chunk)
                        have += len(chunk)
                        print(f"\r  {f['path']} {have / f['size']:.0%}", end="", flush=True)
            print()
        digest = hashlib.sha256()
        with open(part, "rb") as fp:
            while chunk := fp.read(1 << 20):
                digest.update(chunk)
        if part.stat().st_size != f["size"] or digest.hexdigest() != f["sha256"]:
            part.unlink()
            sys.exit(f"{f['path']} 내용이 사본 목록과 다릅니다. 다시 실행하세요")
        part.replace(dest)

    (repo / "refs").mkdir(parents=True, exist_ok=True)
    (repo / "refs" / "main").write_text(manifest["commit"], encoding="utf-8")  # 마지막에 써야 '다 받았다'로 보인다
    return snapshot


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else config.EMBED_MODEL
    s = search.spec(name)
    try:
        import huggingface_hub  # noqa: F401
    except ImportError:
        sys.exit("임베딩 패키지가 없습니다. 먼저 `uv sync --extra embed` (pip: `pip install -r requirements-embed.txt`)")
    mirror = os.getenv("MODEL_MIRROR")
    print(f"{s['hf_id']} ({s['size']}) 받는 중{f' ({mirror})' if mirror else ''}… 처음 한 번만 받는다")
    path = from_mirror(s, mirror) if mirror else from_huggingface(s)
    print(f"→ {path}")
    if name != config.EMBED_MODEL:
        print(f"이 모델을 쓰려면 .env에 EMBED_MODEL={name} 을 넣고 `uv run scripts/build_index.py` 로 색인을 만드세요")


if __name__ == "__main__":
    main()
