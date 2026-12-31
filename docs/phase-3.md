# Phase 3 · Ask questions about local PDFs

Run the existing backend from the project root in PowerShell. The Ollama
service must have the local `llama3.2:1b` model installed for generation.
There are no new Python packages or API credentials.

```powershell
powershell.exe -NoProfile -File .\scripts\start-backend.ps1
```

The launcher listens on [localhost](http://127.0.0.1:8000/docs) with one worker.
Use **POST /api/v1/documents** in the interactive API docs to upload a
text-based PDF. Keep the returned document ID if you want to restrict chat to
that file. The [document API guide](phase-2.md) covers ingestion and source
downloads. The chat API also works without the optional browser documentation.

## Ask and continue

In a second PowerShell window, adapt the two example questions to your PDF.

```powershell
$api = 'http://127.0.0.1:8000/api/v1'
$question = @{question = 'Where is Project Kestrel located?'; top_k = 4}
$first = Invoke-RestMethod -Method Post -Uri "$api/chat" -ContentType 'application/json' -Body ($question | ConvertTo-Json)
$first.answer
$first.citations
$follow = @{question = 'When did it launch?'; conversation_id = $first.conversation_id}
$second = Invoke-RestMethod -Method Post -Uri "$api/chat" -ContentType 'application/json' -Body ($follow | ConvertTo-Json)
$second.answer
$second.metrics
Invoke-RestMethod -Uri "$api/conversations/$($first.conversation_id)"
```

| Route under /api/v1 | Behaviour |
| --- | --- |
| POST /chat | Required `question` up to 500 characters. Optional `document_id`, `conversation_id` and `top_k` from 1 to 10. |
| GET /conversations | Recent threads, document scope, creation time and turn counts. |
| GET /conversations/{id} | Latest turns in chronological order. Offset counts from the newest turn. |
| DELETE /conversations/{id} | Delete the thread and its messages, keeping the PDFs. |

Use `limit` and `offset` for both lists. A new conversation searches the library
unless you supply a document ID. Subsequent turns inherit that scope. Start a
new conversation to change scope. The server owns history and does not accept
caller-supplied messages as evidence. Questions and responses are stored as
plain text in the local SQLite database. Removing a PDF removes its scoped
threads and any turns citing it from library-wide conversations.

## How an answer is produced

1. `backend/rag/history.py` stores turns and adds a SQLite FTS5 index.
   Existing Phase 2 chunks are indexed on first startup. SQLite triggers
   synchronize inserts and deletions within document transactions.
2. `retrieval.py` uses recent grounded turns to resolve common references.
   A follow-up searches the last cited document. Explicit questions can
   search the full conversation scope. Recent text is never a source.
3. The Phase 2 MiniLM and ChromaDB search runs alongside BM25 keyword ranking.
   Reciprocal rank fusion combines both candidate lists. The configured
   top-k limits the chunk set used to build context.
4. Candidate sentences must match their stored page offsets. MiniLM cosine
   similarity and word overlap rerank up to 32 sentences. Checks for names,
   dates, quantities and subject terms reject weak matches. Up to four
   eligible excerpts fit into a bounded prompt.
5. `ollama.py` sends a structured generation request to loopback only.
   The answer choices are direct source sentences or an empty response.
   `pipeline.py` checks the output again, normalizing only line wrapping.
   The server attaches the original filename and physical one-based PDF
   page. Each citation carries the document ID, chunk ID, exact quote and
   zero-based, end-exclusive character offsets in cleaned page text.
6. `api.py` and `schemas.py` expose the endpoints and validated response
   types. The API returns the answer, citations, conversation ID, grounded
   flag and timing data. Invalid or insufficient evidence produces
   `grounded=false` and an empty citation list. Network or generation
   failures produce an error and no partial turn.

## Limits and diagnostics

The 1B model returns one extractive sentence per answer. This trades breadth
for verifiability. It can miss paraphrases, select a related but incomplete
sentence, or decline questions requiring several passages. An exact quote
verifies provenance, not the correctness of the PDF or the model's judgement.
Ask one focused question at a time. Follow-up resolution uses English
wording and recent subject names. Ambiguous references may need an explicit
name. The embedding input limit is 256 word pieces including special tokens.

The [configuration](../config.toml) defaults to four chunks, a 0.36 cosine
floor, 1,100 context bytes and three recent turns. The context is further
limited to reserve space for generation. The shared lock serializes model
work with document writes. Ollama uses four CPU threads, 2,048 context
tokens and zero GPU layers. It unloads after each answer to conserve RAM,
so repeated calls include model loading. The existing search API remains
available without generation.

Check `logs/backend.log` for result counts, timings and error codes. The
chat logger omits question text and PDF content. Response statuses include
404 for missing documents or conversations, 409 for a scope change, 422 for
invalid input, 502 for malformed model responses, 503 for an unavailable
service or inconsistent source, and 504 for a timeout.

## Reproduce verification

```powershell
powershell.exe -NoProfile -File .\scripts\verify-rag.ps1
```

This runs the backend and chat suites using isolated databases under
`.cache`. Live tests upload generated PDFs, invoke Ollama and independently
check citations with pypdf. Other tests inject controlled failures to
exercise rejected output, timeouts and rollback. No personal PDFs are needed.
See [the test report](phase-3-results.md) for the measured results.
