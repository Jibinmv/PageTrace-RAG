"""Use a real loopback socket and a PDF large enough to exercise upload spooling."""

import os
import socket
import tempfile
import time
from pathlib import Path
from threading import Thread

import httpx
import psutil
import pymupdf
import uvicorn

from backend.config import ROOT, settings
from backend.main import create_app


def test_uvicorn_upload_and_search(cfg):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((45, 60), "Bakers prepare bread from flour and water.")
        pdf.new_page().insert_text((45, 60), "Astronauts explore outer space in rockets.")
        pdf.embfile_add("padding.bin", os.urandom(1_100_000))
        payload = pdf.tobytes()
    assert len(payload) > 1024**2
    app = create_app(settings(data_dir=cfg.data_dir, log_dir=cfg.log_dir))
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, ws="none", access_log=False))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{sock.getsockname()[1]}"
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 20
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert server.started
            assert Path(tempfile.gettempdir()).resolve() == ROOT / ".cache/tmp"
            with httpx.Client(base_url=address, trust_env=False, timeout=30) as client:
                assert client.get("/health").status_code == 200
                assert client.get("/docs").status_code == 200
                start = time.perf_counter()
                response = client.post(
                    "/api/v1/documents", files={"file": ("large.pdf", payload, "application/pdf")}
                )
                assert response.status_code == 201, response.text
                uploaded = time.perf_counter()
                url = response.headers["location"]
                hits = (
                    client.post("/api/v1/search", json={"query": "space travel", "top_k": 1})
                    .raise_for_status()
                    .json()
                )
                searched = time.perf_counter()
                assert hits[0]["page_number"] == 2 and hits[0]["filename"] == "large.pdf"
                assert client.get(url + "/file").content == payload
                assert client.delete(url).status_code == 204
                print(
                    f"Local HTTP: {len(payload)} bytes, import {(uploaded - start) * 1000:.0f} ms, "
                    f"search {(searched - uploaded) * 1000:.0f} ms, page {hits[0]['page_number']}, "
                    f"test process RSS {psutil.Process().memory_info().rss / 2**20:.0f} MiB"
                )
        finally:
            server.should_exit = True
            thread.join(timeout=15)
    assert not thread.is_alive()
    records = (cfg.log_dir / "backend.log").read_text(encoding="utf-8")
    assert "Indexed document" in records and "Deleted document" in records
    assert "Astronauts" not in records and "large.pdf" not in records
