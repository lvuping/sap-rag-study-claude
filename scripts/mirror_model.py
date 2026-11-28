"""모델 사본 만들기 (Hugging Face에 붙는 PC에서, 사본 서버를 운영하는 사람만)

    uv run scripts/mirror_model.py 폴더 [모델 ...]     # 기본: 두 모델 모두

폴더/<hf_id>/ 에 모델 파일, 라이선스, manifest.json(파일마다 크기·sha256)을 만든다.
이 폴더를 웹 서버에 그대로 올리고, 받는 쪽 .env에 MODEL_MIRROR=그 폴더의 주소 를 넣는다.
"""

import fnmatch
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from download_model import FILES  # noqa: E402

from app import search  # noqa: E402

LICENSES = ["LICENSE*", "NOTICE*", "README.md"]  # Apache-2.0: 다시 배포할 때 함께 둔다


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    from huggingface_hub import snapshot_download

    out = Path(sys.argv[1])
    for name in sys.argv[2:] or list(search.MODELS):
        hf_id = search.spec(name)["hf_id"]
        snapshot = Path(snapshot_download(hf_id, allow_patterns=FILES + LICENSES))
        dest = out / hf_id
        files = []
        for p in sorted(snapshot.rglob("*")):
            rel = p.relative_to(snapshot).as_posix()
            if not p.is_file() or not any(fnmatch.fnmatch(rel, pat) for pat in FILES + LICENSES):
                continue
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dest / rel)  # HF 캐시의 링크가 아니라 실제 내용
            digest = hashlib.sha256()
            with open(p, "rb") as fp:
                while chunk := fp.read(1 << 20):
                    digest.update(chunk)
            files.append({"path": rel, "size": p.stat().st_size, "sha256": digest.hexdigest()})
        manifest = {"hf_id": hf_id, "commit": snapshot.name, "files": files}
        (dest / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{hf_id}: 파일 {len(files)}개, {sum(f['size'] for f in files) / 1e9:.2f}GB → {dest}")


if __name__ == "__main__":
    main()
