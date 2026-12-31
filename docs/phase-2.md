# Phase 2 · Local document API

Run these commands in PowerShell from the project root. If rebuilding the
environment, run [setup](phase-1.md) first.

```powershell
powershell.exe -NoProfile -File .\scripts\start-backend.ps1
```

Open [interactive docs](http://127.0.0.1:8000/docs) or check
[service health](http://127.0.0.1:8000/health). Press Ctrl+C in the server
window to stop. The launcher binds to loopback with one worker. This
single-user API has no authentication. Keep it on the laptop. It uses local
model files and does not call Ollama. The optional Swagger UI assets may
require internet access. The HTTP API works without them.

## Use the API

All paths in the table are relative to `http://127.0.0.1:8000/api/v1`.
The health check uses `/health` at the server root.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | /documents | Send one multipart field named `file`. Returns 201 and a Location header once indexing completes. |
| GET | /documents | List newest first with `limit` and `offset`. |
| GET | /documents/{id} | Inspect the hash, original name, title, UTC time, page count, chunk settings and PDF metadata. |
| PATCH | /documents/{id} | Set a display title using `{"title":"Annual report"}`. The original metadata stays intact. |
| GET | /documents/{id}/file | Download the original bytes. |
| GET | /documents/{id}/pages/{number} | Read raw and cleaned text for one PDF page, starting at 1. |
| GET | /documents/{id}/chunks | List passages in reading order. Filter with `page` and paginate with `limit` and `offset`. |
| DELETE | /documents/{id} | Remove this library copy, its page and chunk records, and its vectors. Returns 204. |
| POST | /search | Send `query`, optional `top_k` (1–20, default 5) and optional `document_id` to rank passages. |

For example, after uploading a PDF in the interactive docs, run a search in a second PowerShell window.

```powershell
$api = 'http://127.0.0.1:8000/api/v1'
$body = @{query = 'What are the main findings?'; top_k = 3} | ConvertTo-Json
Invoke-RestMethod -Uri "$api/search" -Method Post -Body $body -ContentType 'application/json'
```

The results contain extracted passages, cosine similarity scores, document
IDs, titles, filenames and page numbers. Higher scores indicate closer
matches. Similarity does not establish factual support. No answers are generated.

## Modules and data flow

| Module in backend | Responsibility |
| --- | --- |
| main.py | FastAPI lifespan, upload wire limits, rotating logs, health check and exception handlers |
| api.py and schemas.py | HTTP routes, validated input and typed responses |
| config.py and errors.py | Read project settings and define expected client-facing failures |
| ingestion/pdf.py | Validate names, media type, signature, end marker and limits. Read metadata and text with PyMuPDF. |
| ingestion/text.py | Normalize whitespace and Unicode, then split using local MiniLM token offsets. |
| library.py | Serialize heavy work, reject duplicate bytes by SHA-256 and coordinate store updates. |
| storage.py | SQLite schema, per-operation connections, transactions, queries and cascading deletion |
| embeddings.py | Lazy quantized ONNX inference, attention-masked mean pooling and unit normalization |
| search.py | Persistent cosine index, document filtering, passage lookup and reconciliation |

SQLite at `data/database/documents.sqlite3` owns the original PDF as a BLOB,
document metadata, pages and chunks. This avoids separate filesystem writes
for user filenames. ChromaDB in `data/chroma` holds 384-dimensional vectors
and lookup keys. Updates commit SQLite last. After a failed write or restart,
the backend compares IDs to remove stale vectors and rebuild missing ones.
Keep a single backend process for this library. Logs rotate under `logs`.

## Limits and error handling

Edit [config.toml](../config.toml) and restart for new imports. Existing
documents keep their stored chunk settings. Defaults are 20 MiB, 300 pages,
100,000 extracted characters per page, two million characters per PDF and
5,000 chunks. Each page is split separately into 200-token windows with
30-token overlap. Chunk character offsets use cleaned page text and a
zero-based, exclusive end. PDF page numbers count physical pages, including
blank pages. They can differ from printed page labels.

Use unlocked PDFs with an extractable text layer. No OCR runs. Blank pages in
mixed documents keep their page numbers. A whole file without text returns
422. Reading order depends on the original PDF layout. Search is optimized
for English text.

Failures return an `error` object with `code` and `message`. Common statuses
include 400 for invalid upload fields, 404 for missing records, 409 for
duplicates, 413 for resource limits, 415 for unsupported types, and 422 for
invalid input or unreadable PDFs. A failed upload is not published.

## Verification on this laptop

Run the backend suite from PowerShell. It generates its own PDFs and uses
isolated storage under `.cache/backend-tests`. Its live HTTP test uses an
ephemeral loopback port. Reports are timestamped in `logs`.

```powershell
powershell.exe -NoProfile -File .\scripts\verify-backend.ps1
```

| Test group | Observed result |
| --- | --- |
| Phase 1 preflight | 7 passed in 10.73 s before implementation |
| Phase 1 after adding PyMuPDF 1.28.2 | 7 passed in 8.63 s with 106 locked packages |
| Ingestion, limits, settings, offsets and actual ONNX inference | 14 passed |
| API, duplicate race, ranking, restart and rollback | 10 passed |
| Live Uvicorn HTTP round trip | 1 passed |
| Final backend suite | 25 passed in 6.59 s. Pip, Ruff lint and formatting passed. |

The final live run imported a generated 1,101,629-byte PDF in 291 ms,
retrieved the expected page 2 in 16 ms, compared the download byte for byte
and deleted the test document. These are single-run measurements on a small
two-page fixture. Large research PDFs can take longer. A separate check
of the default library found zero documents, zero vectors and a valid
SQLite integrity result.

Local reports from 25 December 2026 are `logs/phase1-20261225-231714-497.log`,
`logs/phase1-20261225-232508-820.log` and `logs/phase2-20261225-232644-093.log`.
