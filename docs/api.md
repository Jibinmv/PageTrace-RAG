# Document Intelligence API

FastAPI publishes **21 operations on 17 paths**. See the [OpenAPI snapshot](openapi.json) for request schemas, [local Swagger UI](http://127.0.0.1:8000/docs) for interactive calls and [live JSON](http://127.0.0.1:8000/openapi.json) for the running contract. Swagger assets may require network access. JSON and the application endpoints work over loopback.

Use the exact paths below at `http://127.0.0.1:8000`. IDs in braces are UUIDs except for chunk keys. Send JSON unless specified. Responses are JSON with status 200 unless noted. The service has no authentication. Only use it on a trusted machine.

## Try a cited conversation

Start the [native services](installation.md) and use PowerShell at the repository root. This example adds one synthetic PDF and two questions to the running library. Use a fresh library or reuse the existing document ID on a duplicate. Stop if the upload fails.

```powershell
$api = 'http://127.0.0.1:8000/api/v1'
$doc = curl.exe -fsS -F "file=@docs/phase6-qa/Juniper.pdf;type=application/pdf" "$api/documents" | ConvertFrom-Json
if (-not $doc.id) { throw "Upload failed" }
$id = $doc.id
Invoke-RestMethod "$api/documents/$id/pages/2"
$body = @{question='Where is Project Juniper located?';document_id=$id;top_k=4} | ConvertTo-Json
$turn = Invoke-RestMethod "$api/chat" -Method Post -ContentType 'application/json' -Body $body
$turn.citations
$body = @{question='When did it launch?';conversation_id=$turn.conversation_id} | ConvertTo-Json
$next = Invoke-RestMethod "$api/chat" -Method Post -ContentType 'application/json' -Body $body
$next.citations
```

Compare the returned quotes with [Juniper.pdf](phase6-qa/Juniper.pdf). The location is Silver Pine Observatory on physical page 2. The launch date is 17 September 2022 on page 3. See the [archived conversation](phase6-qa/transcript.json) for real response data. UUIDs and timings vary.

## Operations

For paged lists, `limit` defaults to 20 (1–100) and `offset` to 0 (nonnegative). Responses are arrays. Increase the offset until the next page is short.

| Method | Path | Input and outcome |
| --- | --- | --- |
| GET | `/health` | SQLite query and Chroma heartbeat. Successful response has `status`, `sqlite` and `chroma` equal to `ok`. No generation check. |
| POST | `/api/v1/documents` | Exactly one multipart field `file`, PDF. Returns 201 with metadata, UUID, SHA-256, page and chunk counts and a Location header after indexing. |
| GET | `/api/v1/documents` | Paged metadata. |
| GET | `/api/v1/documents/{document_id}` | One metadata record including original filename, title, timestamps and chunk settings. |
| PATCH | `/api/v1/documents/{document_id}` | `{"title":"Project notes"}`, 1–255 characters. Changes display title only. |
| DELETE | `/api/v1/documents/{document_id}` | Permanently removes this PDF, derived content and linked history via storage cascades. Returns 204. |
| GET | `/api/v1/documents/{document_id}/file` | Binary `application/pdf` attachment using original filename. |
| GET | `/api/v1/documents/{document_id}/pages/{page_number}` | Physical page starting at 1. Returns `raw_text` and cleaned `text`. |
| GET | `/api/v1/documents/{document_id}/chunks` | Paged passages with token counts and text offsets. Optional query `page` ≥ 1. |
| POST | `/api/v1/search` | `query` (1–2,000 characters), optional `document_id`, `top_k` 1–20 (5). Cosine hits with `score`, chunk text, PDF and page. |
| POST | `/api/v1/chat` | `question` (1–500 characters), optional `document_id`, `conversation_id` and `top_k` 1–10 (configured default 4). Returns one saved turn. |
| GET | `/api/v1/conversations` | Paged thread IDs with document scope, creation time and turn count. |
| GET | `/api/v1/conversations/{conversation_id}` | Paged turns. Offset counts backwards from latest, each window returned oldest first. |
| DELETE | `/api/v1/conversations/{conversation_id}` | Forgets the thread and turns, returns 204. |
| POST | `/api/v1/documents/{document_id}/summary` | `mode` is `full` (default), `sections`, `executive` or `key_points`. `max_points` 1–15 (6). Returns summary text, points, sections, coverage and optional highlight. |
| GET | `/api/v1/documents/{document_id}/information` | `limit` 1–250 (50). Dates, statistics, names, entities, definitions and counts. |
| POST | `/api/v1/compare` | `document_ids` (2–8 distinct), `max_results` 1–12 (5). Coverage and pairs with similarities, differences, possible conflicts and sources. |
| POST | `/api/v1/research` | `question` (2–500 characters), `document_ids` (1–8 distinct), optional `aspects` (up to 4 strings of 1–240 characters), `top_k` 1–10 (4). Returns grounded flag, answer, notes, highlight and `report_markdown`. |
| POST | `/api/v1/evaluations` | `cases` (1–50), `top_k` 1–10 (4). Returns metrics and per-case traces without saving chat turns. |
| GET | `/api/v1/workspace/overview` | Current counts, latest six activities, configured model and Ollama model-list status. |
| GET | `/api/v1/workspace/chunks` | Repeat query key `ids` 1–10 times, e.g. `?ids=a&ids=b`. Returns surviving passages in saved rank order. |

## Reading results

Continue a chat with its `conversation_id`. Start another thread to change document scope. Check `grounded` before using `answer`. A refusal is a normal 200 result with no citations. `retrieved_chunk_ids` and timing `metrics` describe retrieval and generation separately. An item retrieved as a candidate may never be cited.

For each citation, load the page using `document_id` and `page_number`. The cleaned page's Python slice `text[start_char:end_char]` must equal `quote`. The end is exclusive. Compare the displayed quote to the physical PDF page as a second check. Printed page labels can differ.

For evaluation send a question alone to label an expected refusal. For answerable cases include `expected_answer` and `references` together. Each reference needs `document_id`, `page_number` and verbatim `evidence`. Up to ten references and 500 characters per question, answer or evidence string. The entire JSON request must also fit the 64 KiB body limit. See [metric definitions](phase-4.md).

## Errors

Application errors use `{"error":{"code":"…","message":"…"}}`. The generated schema includes FastAPI's default 422 detail type, but the application handler uses this envelope. Some analysis responses are dynamically shaped and have no typed response model in the snapshot.

| Status | Action |
| --- | --- |
| 400, 413, 415, 422 | Check multipart fields, [PDF limits](installation.md), format, text layer, UUIDs and field ranges. |
| 404, 409 | Refresh IDs, handle a duplicate PDF or check the conversation scope. |
| 500, 502, 503, 504 | Check local storage, model tag, server availability and generation timeout. Review `logs/backend.log` locally. |

A client timeout does not prove the write failed. Inspect the library or thread before repeating a request.
