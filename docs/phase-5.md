# PageTrace · AI-Powered Document Intelligence & Research Assistant

PageTrace is the local Streamlit interface to the FastAPI application. It uses
the existing project environment, PDF library and Ollama model. No additional
packages, extensions, accounts or API keys are required.

## Start the application on Windows

Ensure Ollama is running with the model configured in `config.toml`. From
the project root, open two PowerShell terminals. Run the backend in the first.

```powershell
powershell.exe -NoProfile -File .\scripts\start-backend.ps1
```

Wait until Uvicorn is ready. Start Streamlit in the second terminal.

```powershell
powershell.exe -NoProfile -File .\scripts\start-frontend.ps1
```

Open [PageTrace](http://127.0.0.1:8501) in a browser on this computer.
The top-right Streamlit menu offers light and dark appearance options.
Use the sidebar to switch pages. On small screens, expand the sidebar
with the control near the top left. Stop each process with Ctrl+C.
These are local single-user services. Both bind to loopback.

## Using the seven pages

| Page | How to use it |
| --- | --- |
| Dashboard | Review current totals, recent uploads and chat questions. Refresh to see changes made in other tabs. The status panel checks FastAPI, SQLite, ChromaDB and Ollama model availability. |
| Documents | Choose one or more PDFs and select **Upload and index**. After processing, search the list, select a PDF, view metadata, preview cleaned page text, download the original or extract key information. Confirm deletion only after checking the selected filename. |
| AI Chat | Select all documents or a single PDF, choose retrieval depth and ask a question. Continue typing for follow-ups. Use **Show retrieved chunks** to inspect passages in rank order. **New chat** starts a fresh thread. Use **Chat history** after refreshing the browser. |
| Summaries | Choose one document and one of four formats. Set a point limit, generate and download the result as plain text. A model highlight marks a chosen passage. |
| Compare | Select two to eight PDFs. Select a pair to review similarities, differences and possible conflicts alongside the cited passages. Check the reported coverage before drawing conclusions. |
| Research | Select one to eight PDFs. Ask a question, optionally specify up to four subquestions in research settings and generate a report. Review findings and notes, then download the cited Markdown from **Cited report**. |
| Evaluation | Select an actual saved benchmark or run a live labelled question. For live checks, supply a reference page, exact passage and expected text, or mark the question unanswerable. Inspect response time, relevance, provenance and per-question traces. Export the results as JSON. |

Only completed uploads appear in the library. FastAPI commits the PDF and
index together. In-progress files have a batch indicator, and duplicates
or invalid files are reported separately. Counts describe retained documents
and turns. Deletion also removes conversations scoped to that PDF and turns
citing it. Dashboard activity is the latest six retained uploads or questions.

Chat is persistent in SQLite. A browser refresh starts on the dashboard.
The last ten questions of a selected thread are shown initially. Load older
turns on demand. Older chats created before this phase retain their original
citations. The system cannot reconstruct retrieval ranks that were never
recorded. A retrieved chunk can be relevant without supporting an answer.
Check the cited quote and its one-based physical PDF page.

The interface retains the latest analysis for matching inputs in the
current session. Download important results before closing or refreshing.
Saved benchmarks use the isolated Phase 4 test corpus. A live evaluation
runs against the current library without adding to chat history.
See [Phase 4](phase-4-results.md) for metric definitions and limits.

## Module map

- `frontend/app.py` sets up navigation and handles API failures.
- `frontend/ui.py`, `style.css` and `library.svg` supply shared controls, responsive styling and the local illustration. The project theme is in `.streamlit/config.toml`.
- `frontend/client.py` uses a loopback HTTP client with timeouts and pagination. Tests set `FOLIO_API_PORT` to an isolated server port.
- `frontend/dashboard.py`, `documents.py`, `chat.py` and `analysis.py` render API data. Extraction is available within Documents.
- `frontend/evaluation.py` reads existing JSON reports from `evaluation/reports` and posts live cases to `/api/v1/evaluations`.
- `backend/workspace.py` provides two read-only API views at `/api/v1/workspace/overview` and `/api/v1/workspace/chunks`. Chat now records ranked chunk IDs in each saved turn, using the existing JSON payload and an empty default for legacy history. No database migration is needed.

Run one backend worker. Upload small batches on an 8 GB machine.
Streamlit keeps selected uploads in memory until processed or cleared.
The backend serializes model work. The frontend loads no additional
model weights. Avoid running benchmarks alongside interactive inference.

## Verify the interface

From the project root, run the following for the isolated frontend tests.
Use the optional switch to run the earlier backend and RAG suites first.

```powershell
powershell.exe -NoProfile -File .\scripts\verify-phase5.ps1
powershell.exe -NoProfile -File .\scripts\verify-phase5.ps1 -IncludeBackend
```

The tests need local Ollama. Generated PDFs and test databases are confined
to the project cache. See the [verification results](phase-5-results.md).
