# PageTrace – AI-Powered Document Intelligence & Research Assistant

![Python 3.12.8](docs/badges/python.svg) ![API FastAPI](docs/badges/api.svg) ![UI Streamlit](docs/badges/ui.svg) ![Search ChromaDB](docs/badges/search.svg) ![MiniLM ONNX](docs/badges/encoder.svg) ![Ollama Llama 3.2 1B](docs/badges/llm.svg)

**Ask a question across PDFs and trace the answer back to the page.** PageTrace runs locally on a CPU, with no paid API key. Search a library, reopen a conversation, or compare two reports side by side. Each supported chat answer includes a passage you can check in the original file.

[Getting started](#getting-started) · [Try it](#try-it) · [Features](#features) · [Architecture](#architecture) · [Verification](#verification) · [Documentation](#documentation)

![PageTrace dashboard with the indexed library, question count, recent activity and live service status](docs/screenshots/dashboard.png)

## Getting started

The verified native setup uses **Windows 11, 64-bit CPython 3.12.8, PowerShell and Ollama**. The development laptop had an Intel Core i5-1155G7, 8 GB RAM and integrated graphics. The MiniLM build targets AVX2. Allow internet access for initial package and model downloads.

### 1. Prepare the environment

Open PowerShell in the **PageTrace-RAG** checkout. On the original development machine, `Set-Location C:\AI-Powered-Document-Intelligence` opens the same project. Start the Ollama desktop application and check the interpreter and model list.

```powershell
py -3.12 --version
ollama list
```

If `llama3.2:1b` is missing, download it once with `ollama pull llama3.2:1b`. The project [setup script](scripts/setup.ps1) creates the virtual environment, installs dependencies using the [Windows version constraints](requirements/windows-py312.lock) and verifies the [MiniLM files](scripts/download_minilm.py). It checks the exact Python patch version.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

### 2. Launch the two services

In **terminal A**, start FastAPI and wait for startup to finish.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-backend.ps1
```

In **terminal B**, from the same directory, start Streamlit.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-frontend.ps1
```

Open [PageTrace](http://127.0.0.1:8501) and check **Dashboard → System status**. FastAPI also serves a [storage health check](http://127.0.0.1:8000/health) and [interactive API documentation](http://127.0.0.1:8000/docs). These links point to your own computer.

### 3. Verify the connection

With both services running, use a third PowerShell terminal in the project root. The checker compares dashboard counts with the API in light and dark sessions.

```powershell
. .\scripts\activate.ps1
python -m scripts.check_interface
```

Press **Ctrl+C** in the frontend and backend terminals to stop. For later sessions, start Ollama and repeat step 2. See the [installation guide](docs/installation.md) for ports, troubleshooting and backups.

## Try it

Upload the synthetic [Juniper.pdf](docs/phase6-qa/Juniper.pdf) through **Documents → Upload and index**. In **AI Chat**, select that PDF and ask the following questions in one conversation.

| Question | What to check |
| --- | --- |
| Where is Project Juniper located? | Silver Pine Observatory on physical page 2. |
| When did it launch? | The follow-up refers to Juniper. Look for 17 September 2022 on page 3. |
| Who is the director of Project Juniper? | The PDF names no director. Expect an insufficient-evidence response without a citation. |

[![PageTrace conversation with two questions and their supporting PDF pages](docs/screenshots/chat.png)](docs/screenshots/chat.png)

**Inspect a citation.** Toggle **Show retrieved chunks** below an answer to compare the quoted sentence with the ranked passages. Open the original PDF in Documents to check the surrounding text. PageTrace uses physical page numbers starting at one, which can differ from a report’s printed page labels.

[![Expanded retrieval results distinguish cited evidence from other candidates](docs/screenshots/citations.png)](docs/screenshots/citations.png)

For a second exercise, upload two editions of an annual report. Ask for a figure you can verify, then ask how it changed from the previous year. Use **Compare** to check both sources and **Research** to organize findings. Check the year, units and currency before treating different figures as a conflict.

## Features

| Workspace | What you can do |
| --- | --- |
| Dashboard | See live document, processing, chunk and question counts, recent activity and service status. |
| Documents | Upload PDFs in batches, inspect metadata and text, extract dates, names, entities, definitions and statistics, download originals and remove files. |
| AI Chat | Ask about one PDF or the library. Resume saved conversations and inspect ranked evidence and page citations. |
| Summaries | Export full, section, executive or key-point summaries with supporting passages. |
| Compare | Review similarities, differences and possible conflicts across two to eight PDFs. |
| Research | Organize findings and missing evidence across up to eight PDFs. Export a cited Markdown report. |
| Evaluation | Review saved benchmarks or test a labelled question against your own library. |

### Screenshots

The [full gallery](docs/screenshots/README.md) uses synthetic PDFs in a separate library. The evaluation view shows a saved 15-question benchmark. Select any image to view it at full size.

| Document management | Full document summary |
| --- | --- |
| [![Four indexed documents and file controls](docs/screenshots/documents.png)](docs/screenshots/documents.png) | [![Extractive summary with page references](docs/screenshots/summary.png)](docs/screenshots/summary.png) |
| **Comparison** | **Research notes** |
| [![Conflicting percentages with both source pages](docs/screenshots/comparison.png)](docs/screenshots/comparison.png) | [![Research findings from two studies](docs/screenshots/research.png)](docs/screenshots/research.png) |

[![Evaluation in dark mode with accuracy, retrieval, faithfulness and latency for the harder benchmark](docs/screenshots/evaluation.png)](docs/screenshots/evaluation.png)

## Architecture

Indexing happens once per upload. Later questions search the saved passages and their embeddings. SQLite holds the source text and page information. ChromaDB holds the vectors used for semantic search.

```mermaid
flowchart TD
    UI["Streamlit · 8501"] <-->|Local HTTP| API["FastAPI · 8000"]
    API -->|Upload PDF| PDF["PyMuPDF · extract and clean each page"]
    PDF --> CH["Create overlapping chunks with page offsets"]
    CH --> SQL[("SQLite · originals, text, FTS5 and history")]
    CH --> EMB["MiniLM ONNX · 384 dimensions"]
    EMB --> V[("ChromaDB · vectors and keys")]
    API -->|Question| RAG["Retrieve and rank evidence"]
    SQL -->|Keywords and history| RAG
    V -->|Semantic matches| RAG
    RAG -->|Selected sentences| LLM["Ollama · Llama 3.2 1B · 11434"]
    LLM --> CHECK["Check selection and attach source metadata"]
    CHECK --> API
    CHECK -->|Save turn| SQL
```

### RAG workflow

Retrieval-augmented generation (RAG) here is **extractive**. The model chooses a supplied sentence or declines. The server checks the choice and supplies the citation from stored metadata. A genuine quote can still be irrelevant.

```mermaid
flowchart TD
    Q["Question and recent turns"] --> S["Resolve follow-up and document scope"]
    S --> D["MiniLM query and Chroma cosine search"]
    S --> K["SQLite FTS5 keyword search"]
    D --> F["Fuse ranks and retain top k chunks"]
    K --> F
    F --> R["Rerank and filter candidate sentences"]
    R --> G{"Usable evidence?"}
    G -->|No| N["Insufficient evidence · no citation"]
    G -->|Yes| M["Ollama selects a sentence or declines"]
    M --> V{"Matches a supplied sentence?"}
    V -->|No| N
    V -->|Yes| A["Quote with PDF name and page"]
    N --> T["Save turn and timings"]
    A --> T
```

### Configuration

| Setting | Default |
| --- | --- |
| Ollama | `llama3.2:1b` on loopback, CPU only, 4 threads, 2,048-token context, zero keep-alive |
| Embeddings | MiniLM-L6-v2, quantized ONNX, 4 threads, batches of 8 |
| Chunking | 200 tokens with 30 tokens of overlap, within each page |
| Chat | Top 4 chunks, minimum similarity setting 0.36, 1,100-byte evidence budget, 3 recent turns |
| PDF limits | 20 MiB, 300 pages, 2 million characters total, 100,000 per page, 5,000 chunks |

See [model and retrieval settings](config.toml), [Streamlit settings](.streamlit/config.toml) and the [architecture guide](docs/architecture.md) for details.

## Verification

Run the regression suite with Ollama available and the interactive services stopped. It checks dependencies, code quality and tests using isolated libraries.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\verify-phase6.ps1
```

### Recorded Windows runs

| Evidence | Recorded outcome |
| --- | --- |
| [Phase 6 regression](docs/phase-6-results.md) | 114 passed in 288.29 s. |
| [Separate PDF workflow](docs/phase6-qa/README.md) | One additional pass in 53.27 s. Four answers matched their PDF pages and two unsupported questions were declined. |
| [Phase 7 combined suite](docs/phase-7-results.md) | 115 passed in 409.06 s, including real local inference. |
| [PageTrace publication check](docs/publishing.md#local-verification) · 31 December 2026 | 115 passed in 400.37 s with zero failures, errors or skips. |

These runs overlap. The combined suite includes the earlier workflow. Inspect the [conversation transcript](docs/phase6-qa/transcript.json) and [independent citation audit](docs/phase6-qa/benchmark-audit.json).

### Retrieval and answer quality

| Archived synthetic dataset | Correct outcomes | Hit rate at 4¹ | Context precision | Context recall | Median response |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Main](evaluation/reports/benchmark-20261226-173054-828942.md) | 50/50 | 100% | 100% | 100% | 2.34 s |
| [Harder](evaluation/reports/benchmark-20261226-173123-623203.md) | 12/15 | 100% | 75% | 80% | 1.87 s |

¹ Hit rate counts answerable questions with relevant evidence among the first four results. On the harder set, retrieval found evidence but three answerable questions were declined. All 47 returned quotations across the two runs matched their original pages. These questions informed development and cannot establish accuracy on unseen documents.

The benchmarks allowed 15 seconds of model reuse and included quick refusals. With normal model unloading, the [repeat CPU profile](docs/phase-6-results.md) measured median retrieval with evidence selection of **28.35 ms** and median in-process chat of **8.26 s** across three chat requests. System CPU reached 100% and available RAM dropped to 475 MiB. Keep one worker and run benchmarks separately from interactive sessions on 8 GB.

## Local data and limitations

- Use trusted PDFs with selectable text. Image-only scans require external OCR. English extraction patterns and conflict flags need human review.
- The app stores PDF bytes, text, embeddings and conversation history locally. Anyone with access to the local API or files may be able to read them. Keep services on loopback. There is no built-in authentication or malware scanner.
- Keep private PDFs, databases, credentials, caches, model weights and new evaluation reports out of Git. The only PDF fixtures intended for publication are Juniper and Orchid.
- Native Windows is the tested deployment. The optional [Docker Compose setup](docs/docker.md) passed static configuration checks. Its build and runtime remain unverified.

## Documentation

| Start here | Contents |
| --- | --- |
| [Code guide](docs/code-guide.md) | File-by-file walkthrough of [backend](backend/), [frontend](frontend/), [scripts](scripts/), [tests](tests/) and [dependencies](requirements/). |
| [HTTP API](docs/api.md) · [OpenAPI](docs/openapi.json) | Request formats, sample conversation and error handling. |
| [Example research report](docs/example-research-report.md) · [Evaluation data](evaluation/) | Cited notes, synthetic corpus, question sets and historical reports. |
| [Publication guide](docs/publishing.md) | Repository checks and the manual publishing procedure for `PageTrace-RAG`. |

## Author

**Jibin M V** · B.Tech Computer Science and Engineering, MES College of Engineering

No project license has been selected. Review dependency and model terms before redistribution.
