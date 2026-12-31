# PageTrace explained, one file at a time

**PageTrace helps you find and check information in your PDFs.** You give it documents, ask questions in ordinary language and see the relevant words with the filename and page number. It can also summarize, compare, collect findings and test how well it answered.

In the project name, **document intelligence** means turning files into searchable information. **Research assistant** means helping you organize and compare evidence. PageTrace works on your local library. Uploading a PDF builds a search index. It does not train a new AI model or search the internet for the answer.

**Reading in VS Code** — open this file and press **Ctrl+Shift+V** for a formatted preview. Click a filename to open its code. Start with the walkthrough, then use the tables as a reference.

## What happens when you click a button?

The **frontend** is the screen. The **backend** does the work. An **API** is an agreed way for the screen to ask the backend for something. Each address that handles a specific request is called an endpoint.

```text
You, in a browser
  ↓ click a button
Streamlit on port 8501      draws the screen
  ↓ sends an API request
FastAPI on port 8000        runs the requested operation
  ├─ SQLite                 keeps the PDFs, text, page numbers and conversations
  ├─ MiniLM + ChromaDB      find passages with similar meanings
  └─ Ollama on port 11434   runs Llama 3.2 1B to choose a supported sentence
  ↓ returns a result
Streamlit displays it
```

A **port** is a number that helps your computer send a request to the right program. The address `127.0.0.1` means this computer.

### Example 1 — Upload a PDF

1. You click **Upload and index**. [documents.py](../frontend/documents.py) sends each PDF separately using [client.py](../frontend/client.py).
2. FastAPI receives `POST /api/v1/documents`. [api.py](../backend/api.py) hands the work to [library.py](../backend/library.py). A fingerprint of the file's bytes helps identify duplicates.
3. [pdf.py](../backend/ingestion/pdf.py) checks the file and reads each physical page. A scan without selectable text needs text recognition (OCR) first.
4. [text.py](../backend/ingestion/text.py) cleans the text and splits it into smaller passages called **chunks**. A **token** is a piece of text, sometimes only part of a word. The default is up to 200 tokens per chunk with a 30-token overlap. This keeps some surrounding words when a sentence crosses a boundary. Chunks stay on their original page.
5. [storage.py](../backend/storage.py) saves the original and readable text. [embeddings.py](../backend/embeddings.py) converts each passage into a list of 384 numbers called an **embedding**. [search.py](../backend/search.py) puts those numbers into ChromaDB for meaning-based search.
6. The screen shows **Indexed** when processing succeeds. Two documents can easily produce 34 chunks, as in your screenshot. Chunks count passages, not pages.

### Example 2 — Ask about [Juniper.pdf](phase6-qa/Juniper.pdf)

**RAG** means **Retrieval-Augmented Generation**. PageTrace looks up evidence before asking a model to answer.

| Step | What happens |
| --- | --- |
| Ask | You type “Where is Project Juniper located?” in [chat.py](../frontend/chat.py). The frontend sends `POST /api/v1/chat`. |
| Understand | [rag/api.py](../backend/rag/api.py) calls `ask()` in [pipeline.py](../backend/rag/pipeline.py). It checks which documents and previous messages belong to this conversation. |
| Retrieve | [retrieval.py](../backend/rag/retrieval.py) combines meaning-based search with keyword matching. **Top k = 4** means it keeps up to four candidate chunks. |
| Rerank | The code checks short passages inside those chunks again. Only suitable evidence goes to the model. |
| Choose | [ollama.py](../backend/rag/ollama.py) asks Llama to choose one supplied sentence or return an empty answer. |
| Cite | The backend checks the choice and adds the saved filename and page. The example answer is “Project Juniper is located at the Silver Pine Observatory. [Juniper.pdf, p. 2]” |
| Remember | [history.py](../backend/rag/history.py) saves the turn. “When did it launch?” can now refer to Project Juniper. Its launch date is on page 3. |

If you ask who directed Juniper, the example PDF gives no name. PageTrace should say it has insufficient evidence. With no usable passages, it can skip the model entirely. Even a perfectly copied sentence can be irrelevant, so check the page when the answer matters.

### How to read the Python

- `import` brings in code from another file or package. `def` defines a named action, called a function. `return` sends its result back.
- A `class` groups related information and actions. For example, `Library` groups uploading, deleting and searching.
- `if` chooses what runs. Indented lines belong to the block above them. `try` and `except` let the app handle a failure.
- A line starting with `@router.post` connects a web address to the function below it. `GET` reads, `POST` submits work, `PATCH` edits part of a record and `DELETE` removes it.

These lines from [frontend/app.py](../frontend/app.py) explain how the dashboard opens.

```python
page = ui.shell()
with connect() as api:
    if page == "Dashboard":
        dashboard.show(api)
```

First draw the sidebar and get the selected page. Then open a connection for API requests. If the user chose Dashboard, pass that connection to the function that draws the dashboard. The `with` block closes the client when the work finishes.

## 1. Website files · frontend/

| File | What it does |
| --- | --- |
| [app.py](../frontend/app.py) | Starts the Streamlit screen, sets the browser tab title and chooses which page to show. |
| [ui.py](../frontend/ui.py) | Draws the PageTrace name, sidebar, shared buttons, counters and citation boxes. Look for `shell()` to find the sidebar. |
| [style.css](../frontend/style.css) | Controls spacing, font sizes, card appearance and layout on different screen widths. Look for `.brand` to style the name. |
| [library.svg](../frontend/library.svg) | Draws the PDF and magnifying glass illustration on the dashboard. |
| [client.py](../frontend/client.py) | Sends requests to FastAPI, reads results, fetches long lists in pages and handles connection errors. |
| [dashboard.py](../frontend/dashboard.py) | Shows document counts, recent activity and service status from the backend. |
| [documents.py](../frontend/documents.py) | Handles the upload screen, file list, page previews, information extraction and deletion controls. |
| [chat.py](../frontend/chat.py) | Shows questions, answers, saved conversations, citations and the optional retrieved chunks. |
| [analysis.py](../frontend/analysis.py) | Contains three screens in one file. Look for `summary()`, `compare()` and `research()`. |
| [evaluation.py](../frontend/evaluation.py) | Displays saved benchmark charts and lets you test a question using an expected answer. |
| [\_\_init\_\_.py](../frontend/__init__.py) | Marks the frontend folder as a Python package so other files can import it. |

## 2. Main server files · backend/

| File | What it does |
| --- | --- |
| [main.py](../backend/main.py) | Creates the FastAPI app, connects the endpoints, opens and closes the library, handles errors and provides the health check. |
| [api.py](../backend/api.py) | Receives requests to upload, list, rename, read, download, delete or search PDFs. |
| [library.py](../backend/library.py) | Coordinates PDF processing, storage and indexing. Runs heavy operations one at a time and helps repair an interrupted index. |
| [config.py](../backend/config.py) | Reads the project settings and checks paths and limits before use. |
| [schemas.py](../backend/schemas.py) | Defines what a document, page, chunk, search request and search result must contain. |
| [errors.py](../backend/errors.py) | Defines common problems such as a missing document or an oversized file. |
| [storage.py](../backend/storage.py) | Runs SQLite commands that save and read originals, page text, document details and chunks. |
| [embeddings.py](../backend/embeddings.py) | Runs the MiniLM model on the CPU to convert text into numbers representing meaning. |
| [search.py](../backend/search.py) | Stores and searches those numbers in ChromaDB, then finds the matching readable text in SQLite. |
| [workspace.py](../backend/workspace.py) | Supplies the dashboard counts, recent activity, Ollama status and saved chunk rankings. |

The other package markers work like the frontend one. They contain short descriptions of [backend](../backend/__init__.py), [ingestion](../backend/ingestion/__init__.py), [rag](../backend/rag/__init__.py), [intelligence](../backend/intelligence/__init__.py) and [evaluation](../backend/evaluation/__init__.py).

## 3. PDF processing · backend/ingestion/

| File | What it does |
| --- | --- |
| [pdf.py](../backend/ingestion/pdf.py) | Checks the upload, rejects unsuitable files and uses PyMuPDF to read text and details from each page. |
| [text.py](../backend/ingestion/text.py) | Cleans the text and makes overlapping chunks. Saves the start and end position of each chunk on its page. |

## 4. Questions and answers · backend/rag/

| File | What it does |
| --- | --- |
| [api.py](../backend/rag/api.py) | Receives questions and handles requests to list, reopen or delete chats. |
| [pipeline.py](../backend/rag/pipeline.py) | Runs the steps of a question in order. Checks the chosen answer, adds its citation and records timings. |
| [retrieval.py](../backend/rag/retrieval.py) | Uses recent messages to interpret follow-ups, combines keyword and meaning searches and picks useful evidence. |
| [ollama.py](../backend/rag/ollama.py) | Sends the question and allowed sentences to the local Llama model and checks the response format. |
| [controls.py](../backend/rag/controls.py) | Looks for text that resembles instructions trying to change the model’s behavior. This is a limited safeguard. |
| [history.py](../backend/rag/history.py) | Creates and uses SQLite tables for conversations, recent messages and saved answers. |
| [schemas.py](../backend/rag/schemas.py) | Defines the fields of a question, citation, time measurement, answer and conversation. |

## 5. Document analysis · backend/intelligence/

| File | What it does |
| --- | --- |
| [api.py](../backend/intelligence/api.py) | Connects requests for summaries, comparisons, extraction, research and evaluation to their functions. |
| [schemas.py](../backend/intelligence/schemas.py) | Checks options such as summary format, number of documents and number of results. |
| [evidence.py](../backend/intelligence/evidence.py) | Finds sections and sentences, records their sources and ranks useful passages for analysis. |
| [summary.py](../backend/intelligence/summary.py) | Selects original sentences for full, section, executive or key-point summaries. Can ask the model to highlight a sentence. |
| [comparison.py](../backend/intelligence/comparison.py) | Pairs similar statements and flags agreements, differences and possible conflicts, such as two different percentages. |
| [extraction.py](../backend/intelligence/extraction.py) | Uses text patterns to find possible names, entities, dates, definitions and statistics. |
| [research.py](../backend/intelligence/research.py) | Breaks a question into topics, gathers evidence from selected PDFs and prepares notes and a cited report. |

## 6. Measuring quality · backend/evaluation/

| File | What it does |
| --- | --- |
| [benchmark.py](../backend/evaluation/benchmark.py) | Builds a separate test library from sample documents, runs labelled questions and saves reports. |
| [metrics.py](../backend/evaluation/metrics.py) | Checks whether the right passages were found, whether the quotes match, whether the answer was correct and how long it took. |

**Retrieval** asks whether the right passage was found. **Faithfulness** checks whether the words came from the cited evidence. **Accuracy** checks whether the answer matches the expected fact. These are different tests.
## 7. Starting and checking the app · scripts/

PowerShell runs files ending in `.ps1`. Python runs files ending in `.py`.

| File | What it does |
| --- | --- |
| [environment.ps1](../scripts/environment.ps1) | Keeps temporary files and caches inside the project and sets CPU and offline settings. |
| [activate.ps1](../scripts/activate.ps1) | Selects this project’s Python environment and checks that the correct interpreter is active. |
| [setup.ps1](../scripts/setup.ps1) | Creates the environment if needed, installs packages and prepares MiniLM. |
| [download_minilm.py](../scripts/download_minilm.py) | Gets MiniLM and its tokenizer when missing and checks the files against their expected fingerprints. |
| [start-backend.ps1](../scripts/start-backend.ps1) | Activates the environment and starts FastAPI through Uvicorn on port 8000. |
| [start-frontend.ps1](../scripts/start-frontend.ps1) | Activates the environment and starts Streamlit on port 8501. |
| [check_interface.py](../scripts/check_interface.py) | Checks both running services and compares the light and dark dashboards with the API. |
| [verify.ps1](../scripts/verify.ps1) | Checks Python, installed packages, databases and model inference. |
| [verify-backend.ps1](../scripts/verify-backend.ps1) | Runs backend tests. |
| [verify-rag.ps1](../scripts/verify-rag.ps1) | Runs backend and document chat tests. |
| [verify-phase4.ps1](../scripts/verify-phase4.ps1) | Tests the backend, chat and advanced analysis. Optionally runs benchmarks. |
| [verify-phase5.ps1](../scripts/verify-phase5.ps1) | Runs the Streamlit tests. |
| [verify-phase6.ps1](../scripts/verify-phase6.ps1) | Checks dependencies and code style, then runs the whole test suite. Optional switches add profiling and benchmarks. |
| [profile_phase6.py](../scripts/profile_phase6.py) | Measures CPU use, available memory and time spent embedding, searching and answering. |

## 8. Settings and installation files

| File | What it does |
| --- | --- |
| [README.md](../README.md) | The project’s front page, with a quick start and links to detailed instructions. |
| [config.toml](../config.toml) | Main settings. Controls the AI model, upload limits, chunk size, search depth and conversation window. |
| [.streamlit/config.toml](../.streamlit/config.toml) | Website settings such as local address, upload limit, light and dark colors and button shape. |
| [pyproject.toml](../pyproject.toml) | Settings for pytest, the test runner, and Ruff, the code style checker. |
| [requirements.txt](../requirements.txt) | Tells the installer which three package lists to use. |
| [requirements/base.txt](../requirements/base.txt) | Libraries for the API, PDF processing, embeddings, vector search and monitoring. |
| [requirements/frontend.txt](../requirements/frontend.txt) | Website and chart packages. |
| [requirements/dev.txt](../requirements/dev.txt) | Testing, package checks and code quality tools. |
| [requirements/windows-py312.lock](../requirements/windows-py312.lock) | Exact package versions used for the Windows Python 3.12 setup. |
| [requirements/runtime.constraints](../requirements/runtime.constraints) | Versions of the main application packages requested for the Docker build. |
| [Dockerfile](../Dockerfile) | Instructions for building a Linux container image with the app and MiniLM. |
| [compose.yaml](../compose.yaml) | Describes how to run Ollama, the API and the UI together in containers. |
| [.dockerignore](../.dockerignore) | Limits the files sent to Docker during a build. |
| [.gitignore](../.gitignore) | Keeps local data, model weights, logs and other private or generated files out of normal Git staging. |
| [.gitattributes](../.gitattributes) | Tells Git how to handle text line endings and binary files such as PDFs and screenshots. |

Docker is optional. The [Docker guide](docker.md) records which container checks remain untested.

## 9. Tests · tests/

Tests are small programs that check expected behavior. A `conftest.py` file prepares shared test inputs, such as PDFs or temporary databases, for the tests in its folder.

| File | What it does |
| --- | --- |
| [environment/test_setup.py](../tests/environment/test_setup.py) | Checks Python isolation, installed versions, imports, SQLite text search and ChromaDB. |
| [environment/test_models.py](../tests/environment/test_models.py) | Runs real MiniLM embeddings and local Ollama generation. |
| [backend/conftest.py](../tests/backend/conftest.py) | Creates test settings, an API client and sample PDFs. |
| [backend/test_api.py](../tests/backend/test_api.py) | Checks uploading, reading, deleting, duplicates, limits, searching and recovery after failures. |
| [backend/test_http.py](../tests/backend/test_http.py) | Checks uploads and search over a running HTTP server. |
| [backend/test_ingestion.py](../tests/backend/test_ingestion.py) | Checks extraction, cleaning, page boundaries, the final words of long pages and embeddings. |
| [rag/conftest.py](../tests/rag/conftest.py) | Prepares the temporary document chat library and test client. |
| [rag/test_chat.py](../tests/rag/test_chat.py) | Checks chat history, invalid requests, unsupported answers, model errors and citation protection. |
| [rag/test_live.py](../tests/rag/test_live.py) | Checks real model answers against the original PDF pages. |
| [rag/test_retrieval.py](../tests/rag/test_retrieval.py) | Checks whether known questions find their expected passages. |
| [advanced/conftest.py](../tests/advanced/conftest.py) | Builds sample studies and checks quotes against their source pages. |
| [advanced/test_features.py](../tests/advanced/test_features.py) | Checks summaries, comparisons, extraction and research reports. |
| [advanced/test_edge_cases.py](../tests/advanced/test_edge_cases.py) | Checks tricky cases such as missing headings, long sections and different measurement units. |
| [advanced/test_evaluation.py](../tests/advanced/test_evaluation.py) | Checks scoring, question labels and unrelated answers. |
| [frontend/test_pages.py](../tests/frontend/test_pages.py) | Exercises the website pages using Streamlit test controls and a real API server. |
| [frontend/test_pdf_workflow.py](../tests/frontend/test_pdf_workflow.py) | Uploads two sample PDFs, asks questions, reopens chats and checks the original pages. |
| [phase6/test_contract.py](../tests/phase6/test_contract.py) | Checks that the public API operations behave as expected. |
| [phase6/test_safeguards.py](../tests/phase6/test_safeguards.py) | Checks unsafe filenames, private log content, suspicious instructions, long pages and keyword fallback. |

## 10. Data, models and logs

| Location | What it contains |
| --- | --- |
| `data/database/documents.sqlite3` | The live SQLite database, including original PDF bytes, text, chunks and conversation tables. |
| `data/chroma/` | Search index files managed by ChromaDB. |
| `data/uploads/` and `data/exports/` | Folders prepared during setup. The library stores original PDF bytes in SQLite. Browser downloads go to the location chosen in your browser. |
| `models/all-MiniLM-L6-v2/tokenizer.json` | Rules for splitting text into the small pieces MiniLM reads. |
| `models/all-MiniLM-L6-v2/model_quint8_avx2.onnx` | The compact CPU model used for embeddings. Ollama manages the separate Llama model. |
| `.venv/` | This project’s Python interpreter and installed third-party packages. |
| `.cache/` | Temporary downloads, test libraries and tool settings. |
| `logs/frontend-*.out.log` | Startup output, including the local website address. The timestamp marks a particular run. |
| `logs/backend-*.out.log` and `*.err.log` | Server output and diagnostics. An error stream can also contain normal startup messages. |
| `logs/backend.log` | Backend activity and error records. |
| Other `logs/` files | Installation output, model checks, test results, timings and resource measurements. |

The file you had open, `logs/frontend-20261226-223406-286.out.log`, records a Streamlit launch. Editing it will not change the website. To change the sidebar name, open [ui.py](../frontend/ui.py) and search for `<span>PageTrace</span>`. The browser tab title is in [app.py](../frontend/app.py).

## 11. Practice questions and project records

| File | What it does |
| --- | --- |
| [corpus.json](../evaluation/corpus.json) | Sample document text used to build the benchmark PDFs. |
| [questions.csv](../evaluation/questions.csv) | The main set of 50 test questions and expected evidence. |
| [holdout.csv](../evaluation/holdout.csv) | A second, harder set of 15 questions. |

In `evaluation/reports/`, the timestamp identifies a run. Each pair contains a readable Markdown report (`.md`) and detailed question results (`.json`). For example, compare the [harder report](../evaluation/reports/benchmark-20261226-173123-623203.md) with its [question records](../evaluation/reports/benchmark-20261226-173123-623203.json). Saved scores describe the sample tests, not your current PDFs.

| Documentation | What to use it for |
| --- | --- |
| [Installation](installation.md) and [architecture](architecture.md) | Run PageTrace and see a diagram of how the parts connect. |
| [API guide](api.md) and [OpenAPI JSON](openapi.json) | Understand each request or read the machine-readable list of endpoints. |
| [Research example](example-research-report.md) | See what an exported research report looks like. |
| [Publishing](publishing.md) | Review which files belong in a GitHub repository. |
| [Phase 1](phase-1.md) and [results](phase-1-results.md) | Python and model setup. |
| [Phase 2](phase-2.md) | PDF processing, storage and search. |
| [Phase 3](phase-3.md) and [results](phase-3-results.md) | Chat, citations and follow-up questions. |
| [Phase 4](phase-4.md) and [results](phase-4-results.md) | Analysis and evaluation. |
| [Phase 5](phase-5.md) and [results](phase-5-results.md) | Website pages and checks. |
| [Phase 6 results](phase-6-results.md) and [Phase 7 results](phase-7-results.md) | Testing, performance, release checks and limitations. |
| [PDF walkthrough](phase6-qa/README.md), [Juniper](phase6-qa/Juniper.pdf) and [Orchid](phase6-qa/Orchid.pdf) | Practice with known facts and page numbers. |
| [Conversation transcript](phase6-qa/transcript.json) and [citation audit](phase6-qa/benchmark-audit.json) | Inspect saved answers and how quotations were checked. |
| [Screenshot gallery](screenshots/README.md) | Seven PNG images show the seven screens. These are pictures of previous sessions. |

## A five-minute code reading exercise

1. Open [app.py](../frontend/app.py) and find `dashboard.show(api)`.
2. In [dashboard.py](../frontend/dashboard.py), find `workspace/overview`. That is where the screen asks for the counts.
3. In [workspace.py](../backend/workspace.py), find `AS questions`. SQLite counts saved turns. Each turn is one question and its response.
4. Back in [dashboard.py](../frontend/dashboard.py), find `Questions asked`. The code passes that count to [ui.py](../frontend/ui.py), where `stats()` draws the card.

You have now traced one number on the website all the way to the database and back, without changing any code.
