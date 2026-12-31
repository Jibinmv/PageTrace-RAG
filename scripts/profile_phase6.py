"""Measure the real local pipeline on isolated, reproducible PDF fixtures."""

import json
import math
import time
from contextlib import contextmanager
from datetime import datetime
from statistics import mean, median
from threading import Event, Thread
from uuid import uuid4

import psutil
from fastapi.testclient import TestClient

from backend.config import ROOT, settings
from backend.evaluation.benchmark import fixture
from backend.evaluation.metrics import norm
from backend.main import create_app
from backend.rag.retrieval import resolve, retrieve, select

MIB = 2**20


def stats(samples):
    return {
        "n": len(samples),
        "median_ms": round(median(samples), 2),
        "p95_ms": round(sorted(samples)[math.ceil(0.95 * len(samples)) - 1], 2),
        "mean_ms": round(mean(samples), 2),
    }


@contextmanager
def timed(samples):
    start = time.perf_counter()
    yield
    samples.append((time.perf_counter() - start) * 1000)


class Monitor:
    def __init__(self):
        self.proc = psutil.Process()
        self.stop = Event()
        self.samples = []
        self.worker = Thread(target=self.watch, daemon=True)

    def watch(self):
        psutil.cpu_percent()
        self.proc.cpu_percent()
        while not self.stop.wait(0.25):
            ollama = 0
            for proc in psutil.process_iter(["name"]):
                name = (proc.info["name"] or "").lower()
                if name.startswith(("ollama", "llama-server")):
                    try:
                        ollama += proc.memory_info().rss
                    except (psutil.AccessDenied, psutil.NoSuchProcess):
                        continue
            rss = self.proc.memory_info().rss
            self.samples.append(
                (
                    time.monotonic(),
                    psutil.cpu_percent(),
                    self.proc.cpu_percent() / psutil.cpu_count(),
                    psutil.virtual_memory().available / MIB,
                    rss / MIB,
                    ollama / MIB,
                    (rss + ollama) / MIB,
                )
            )

    def finish(self):
        self.stop.set()
        self.worker.join()
        if len(self.samples) < 2:
            raise RuntimeError("Insufficient resource samples")
        t, cpu, python, available, rss, ollama, combined = zip(*self.samples, strict=True)
        return {
            "samples": len(t),
            "duration_s": round(t[-1] - t[0], 2),
            "physical_mib": round(psutil.virtual_memory().total / MIB),
            "logical_cpus": psutil.cpu_count(),
            "mean_system_cpu_pct": round(mean(cpu), 1),
            "max_system_cpu_pct": max(cpu),
            "mean_test_cpu_pct": round(mean(python), 1),
            "min_available_mib": round(min(available)),
            "peak_test_rss_mib": round(max(rss)),
            "peak_ollama_rss_mib": round(max(ollama)),
            "peak_combined_rss_mib": round(max(combined)),
        }


def run(client):
    store = client.app.state.library
    ingestion = []
    with timed(ingestion):
        cases = fixture(client).cases
    cases = [c for c in cases if c.references]
    inputs = [c.references[0].evidence for c in cases]
    single, batch, dense, hybrid, rerank, combined = [], [], [], [], [], []
    dense_hits = hybrid_hits = 0
    for text in inputs:
        with timed(single):
            assert store.index.encode([text]).shape == (1, 384)
    for i in range(0, len(inputs), 8):
        with timed(batch):
            assert store.index.encode(inputs[i : i + 8]).shape == (8, 384)
    with store.db.connect() as db:
        for case in cases:
            q = resolve(case.question, None, [])
            ref = case.references[0]
            with timed(dense):
                hits = store.index.query(db, q.search, 4, None)
            dense_hits += int(
                any(
                    h["document_id"] == str(ref.document_id)
                    and h["page_number"] == ref.page_number
                    and norm(ref.evidence) in norm(h["text"])
                    for h in hits
                )
            )
            with timed(combined):
                with timed(hybrid):
                    hits = retrieve(store, db, q, 4)
                with timed(rerank):
                    select(store, db, q, hits)
            hybrid_hits += int(
                any(
                    h["document_id"] == str(ref.document_id)
                    and h["page_number"] == ref.page_number
                    and norm(ref.evidence) in norm(h["text"])
                    for h in hits
                )
            )
    generation, wall, parts = [], [], []
    for case in (cases[0], cases[14], cases[30]):
        with timed(wall):
            turn = (
                client.post("/api/v1/chat", json={"question": case.question})
                .raise_for_status()
                .json()
            )
        assert turn["grounded"] and case.expected_answer in turn["answer"]
        citation = turn["citations"][0]
        ref = case.references[0]
        assert (
            str(ref.document_id) == citation["document_id"]
            and ref.page_number == citation["page_number"]
        )
        parts.append(turn["metrics"])
        generation.append(turn["metrics"]["generation_ms"])
    return {
        "model": store.cfg.ollama.model,
        "keep_alive": store.cfg.ollama.keep_alive,
        "fixture_ingest_ms": round(ingestion[0], 2),
        "single_embedding": stats(single),
        "eight_embeddings": stats(batch),
        "dense": stats(dense),
        "dense_hits_at_4": dense_hits,
        "hybrid": stats(hybrid),
        "hybrid_hits_at_4": hybrid_hits,
        "evidence": stats(rerank),
        "retrieval_plus_evidence": stats(combined),
        "ollama": stats(generation),
        "chat_wall": stats(wall),
        "chat_breakdown": parts,
    }


def main():
    base = ROOT / ".cache" / "profile" / uuid4().hex
    cfg = settings(data_dir=base / "data", log_dir=base / "logs")
    monitor = Monitor()
    monitor.worker.start()
    try:
        with TestClient(create_app(cfg)) as client:
            profile = run(client)
    finally:
        resources = monitor.finish()
    profile["resources"] = resources
    target = ROOT / "logs" / f"phase6-profile-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    payload = json.dumps(profile, indent=2)
    target.write_text(payload, encoding="utf8")
    print(target.name, payload)


if __name__ == "__main__":
    main()
