"""Fetch the pinned public MiniLM files once, without a global model cache."""

import hashlib
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models" / "all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
URL = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REVISION}"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}


def prepare(*, offline: bool = False) -> None:
    for name, expected in FILES.items():
        dest = MODEL_DIR / Path(name).name
        if dest.is_file():
            with dest.open("rb") as handle:
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            if digest != expected:
                raise ValueError(f"Unexpected model file at {dest}. File left unchanged.")
        elif offline:
            raise FileNotFoundError(f"Missing {dest}. Run scripts/download_minilm.py first.")
        else:
            print(f"Fetching {name} ...", flush=True)
            with urlopen(f"{URL}/{name}", timeout=120) as response:
                data = response.read(25_000_001)
            digest = hashlib.sha256(data).hexdigest()
            if len(data) > 25_000_000 or digest != expected:
                raise ValueError(f"Unexpected file size or digest for {name}: {digest}")
            MODEL_DIR.mkdir(parents=True, exist_ok=True)
            with dest.open("xb") as handle:
                handle.write(data)
        print(f"{dest.name}: {dest.stat().st_size:,} bytes, SHA-256 {digest}", flush=True)


if __name__ == "__main__":
    prepare()
