# Phase 5 verification · 26 December 2026

## Functional tests

The initial backend preflight passed 77 tests in 107.78 s, including the
Phase 4 features with real Ollama calls. See
`logs/phase4-20261226-164938-175.log`.
After the read-only API additions and retrieval history change, the same
77 backend, RAG and advanced tests passed again in 95.39 s. See
`logs/phase4-20261226-170526-280.log`. Dependency, Ruff lint and formatting
checks also passed.

The final frontend run passed **12 tests in 129.93 s**. The Streamlit 1.69
AppTest runner exercised the same entry point used by the application.
Requests went over HTTP to a real single-worker Uvicorn server on a temporary
loopback port. It used project-local SQLite and ChromaDB stores, MiniLM ONNX
and local Ollama Llama 3.2 1B. No chat responses or statistics were mocked.
See `logs/phase5-20261226-170302-438.log` and
[the integration tests](../tests/frontend/test_pages.py).

| Area | Result |
| --- | --- |
| Dashboard | Confirmed the empty state, then the three uploaded PDFs, seven indexed chunks, model availability, recent activity and two chat questions. |
| Documents | A four-file batch indexed three PDFs and reported one duplicate. Checked metadata, preview text, key information and the PDF download endpoint. A separately generated temporary PDF was deleted with confirmation and returned HTTP 404 afterward. |
| AI Chat | Asked where Project Kestrel was located, left the page, returned and asked when it launched. The answer cited Notes.pdf page 2 for 14 April 2024. Reopened history in a fresh Streamlit session, checked retrieved chunks and their rank order, tested legacy payload parsing, and started a new chat. |
| Summaries | Generated full, section, key point and executive outputs from Baseline.pdf, with cited text and a download control. |
| Compare | Three selected PDFs produced three pairs. Verified smart meter agreement and different reported energy savings of 18% and 24%. |
| Research | Ran a two-part question over two PDFs, verified the six percentage point difference, source pages, notes and report download control. |
| Evaluation | Loaded real saved benchmark scores and charts. Submitted a labelled live question about the trial start, verified a correct cited response and extractive faithfulness of 1 for that single answer. |
| Error handling | A deliberately unavailable loopback port produced an actionable backend error. A duplicate upload did not fail the batch. |
| Appearance configuration | Verified different light and dark palettes, viewer toolbar and local binding. |

The four measured backend summary operations took 8.78, 8.24, 7.35 and
7.38 seconds respectively. The comparison took 116 ms and the research
request took 9.16 seconds. Live chat generation took 9.00 and 8.08 seconds.
These are individual local observations on short test PDFs. Larger PDFs
and other applications sharing the laptop's RAM can substantially increase
latency. One earlier chat generation took 32.1 seconds under memory pressure.

The first 11-test run passed but Windows denied cleanup of a Streamlit test
temporary directory in the project cache. The expanded 12-test run completed
without that cleanup exception. No existing documents were used for deletion.

## Live server checks

Both PowerShell launchers started successfully. FastAPI reported healthy
SQLite and ChromaDB connections on port 8000. The default library had zero
documents and zero questions. Streamlit returned HTTP 200 for the app and
health endpoints on port 8501. Two Streamlit WebSocket sessions requesting
light and dark appearance both completed the dashboard script successfully.
The server sent the viewer toolbar setting, both custom theme palettes,
all seven navigation buttons, dashboard content, CSS and local illustration.
Ollama reported no loaded model after the tests.

## Verification boundary

The browser access host was unavailable. AppTest checks the widget tree,
state and server responses. Visual rendering at desktop and mobile widths,
interactive theme switching and saving exported files through a browser
remain unverified. The [operating guide](phase-5.md) covers startup, data
scope and the test commands.
