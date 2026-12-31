"""Real CPU inference checks for the two local models, with sampled memory figures."""

import time
import tomllib
from threading import Event, Thread

import httpx
import numpy as np
import onnxruntime as ort
import psutil
import pytest
from tokenizers import Tokenizer

from scripts.download_minilm import MODEL_DIR, ROOT, prepare

CONFIG = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
MIB = 1024**2


def memory_mib():
    # Current Ollama runs its weights in a separate llama-server.exe child.
    # The app and server can both be ancestors, so count each PID once.
    rss = {}
    for proc in psutil.process_iter(["name"]):
        if (proc.info["name"] or "").lower().startswith("ollama"):
            try:
                rss[proc.pid] = proc.memory_info().rss
                for child in proc.children():
                    if child.name().lower().startswith("llama"):
                        rss[child.pid] = child.memory_info().rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    return (
        round(psutil.virtual_memory().available / MIB),
        round(psutil.Process().memory_info().rss / MIB),
        round(sum(rss.values()) / MIB),
    )


@pytest.fixture(scope="module")
def cpu_session():
    cfg = CONFIG["minilm"]
    prepare(offline=True)
    assert (ROOT / cfg["directory"]).resolve() == MODEL_DIR
    options = ort.SessionOptions()
    options.intra_op_num_threads = cfg["threads"]
    options.inter_op_num_threads = 1
    before = memory_mib()
    session = ort.InferenceSession(
        str(MODEL_DIR / cfg["model"]), options, providers=["CPUExecutionProvider"]
    )
    print(f"Python working set before/after MiniLM load: {before[1]}/{memory_mib()[1]} MiB")
    return session


def test_minilm_cpu(cpu_session):
    cfg = CONFIG["minilm"]
    tokenizer = Tokenizer.from_file(str(MODEL_DIR / cfg["tokenizer"]))
    tokenizer.enable_truncation(max_length=cfg["max_length"])
    tokenizer.enable_padding()
    batch = tokenizer.encode_batch(["A short sentence.", "A different test of local inference."])
    inputs = {
        key: np.array([getattr(row, attr) for row in batch], dtype=np.int64)
        for key, attr in (
            ("input_ids", "ids"),
            ("attention_mask", "attention_mask"),
            ("token_type_ids", "type_ids"),
        )
    }
    start = time.perf_counter()
    hidden = cpu_session.run(None, inputs)[0]
    elapsed = time.perf_counter() - start
    mask = inputs["attention_mask"][:, :, None]
    vectors = (hidden * mask).sum(1) / mask.sum(1)
    assert cpu_session.get_providers() == ["CPUExecutionProvider"]
    assert vectors.shape == (2, cfg["dimensions"])
    assert np.isfinite(vectors).all() and np.all(np.linalg.norm(vectors, axis=1) > 0)
    assert not np.allclose(vectors[0], vectors[1])
    print(f"MiniLM CPU: output {vectors.shape}, forward pass {elapsed * 1000:.1f} ms")


@pytest.mark.ollama
def test_ollama_local_generation(cpu_session):
    # Keep the ONNX session resident while testing whether both models fit together.
    cfg = CONFIG["ollama"]
    assert cfg["base_url"] == "http://127.0.0.1:11434"
    model = cfg["model"]
    with httpx.Client(
        base_url=cfg["base_url"], timeout=cfg["timeout_seconds"], trust_env=False
    ) as client:
        version = client.get("/api/version").raise_for_status().json()["version"]
        installed = client.get("/api/tags").raise_for_status().json()["models"]
        assert any(entry["name"] == model for entry in installed), f"Install {model} in Ollama"

        def loaded():
            entries = client.get("/api/ps").raise_for_status().json()["models"]
            return any(entry["name"] == model for entry in entries)

        was_loaded = loaded()
        payload = {
            "model": model,
            "prompt": "What is the capital city of France? Respond with only the city name.",
            "stream": False,
            "options": {
                "num_ctx": cfg["num_ctx"],
                "num_thread": cfg["num_thread"],
                "num_gpu": cfg["num_gpu"],
                "num_batch": cfg["num_batch"],
                "num_predict": min(16, cfg["num_predict"]),
                "temperature": 0,
            },
        }
        if not was_loaded:
            payload["keep_alive"] = cfg["keep_alive"]

        samples = [memory_mib()]
        stop = Event()

        def sample():
            while not stop.wait(0.1):
                samples.append(memory_mib())

        print(f"Ollama {version}, {model}, initially loaded: {was_loaded}")
        worker = Thread(target=sample, daemon=True)
        worker.start()
        start = time.perf_counter()
        try:
            result = client.post("/api/generate", json=payload).raise_for_status().json()
        finally:
            elapsed = time.perf_counter() - start
            stop.set()
            worker.join()
        samples.append(memory_mib())
        available, python_rss, ollama_rss = zip(*samples, strict=True)
        print(
            f"Response: {result.get('response')!r}, elapsed {elapsed:.2f} s, "
            f"model load {result.get('load_duration', 0) / 1e9:.2f} s, "
            f"generated tokens {result.get('eval_count')}"
        )
        print(
            f"RAM in MiB ({len(samples)} samples, MiniLM resident): "
            f"available before {available[0]}, minimum {min(available)}, "
            f"peak Python RSS {max(python_rss)}, peak summed Ollama RSS {max(ollama_rss)}"
        )
        assert result["done"] and result["model"] == model and result["eval_count"] > 0
        assert result["response"].strip().casefold().rstrip(".!") == "paris"
        if not was_loaded and cfg["keep_alive"] == 0:
            deadline = time.monotonic() + 15
            while loaded() and time.monotonic() < deadline:
                time.sleep(0.25)
            assert not loaded(), "Ollama did not release the model"
            print(f"Ollama unloaded the model. Available RAM afterward: {memory_mib()[0]} MiB")
