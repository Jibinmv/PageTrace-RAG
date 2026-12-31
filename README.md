# PageTrace RAG

**Ask questions across PDFs and trace each answer back to the page.**

PageTrace is a local document research assistant built with Python, FastAPI, Streamlit, ChromaDB, and Ollama. It uses retrieval-augmented generation (RAG) to find relevant passages before drafting an answer. Readers can inspect the source text, check page numbers, and compare what different documents say.

[Features](#features) · [Architecture](#architecture) · [Getting started](#getting-started) · [Try it](#try-it) · [Verification](#verification)

## Features

| Task | What you can do |
| --- | --- |
| Manage documents | Upload multiple PDFs, check processing status, and remove files from the library. |
| Ask follow-up questions | Continue a conversation and inspect the passages behind an answer. |
| Summarize a report | Request an executive summary, section overview, or list of key points. |
| Compare sources | Look for agreements, differences, and conflicting claims across selected PDFs. |
| Prepare research notes | Organize findings, dates, definitions, and figures with source references. |
| Evaluate retrieval | Review retrieval quality, answer grounding, and response time. |

## Architecture

The application separates document indexing from question answering. Once a PDF is indexed, subsequent questions can search its stored embeddings without processing the whole file again.

```mermaid
flowchart TD
    UI["Streamlit interface"] --> API["FastAPI backend"]
    API -->|Upload| PDF["PyMuPDF extraction and page-aware chunking"]
    PDF --> EMB["MiniLM embeddings via ONNX"]
    EMB --> DB[("ChromaDB")]
    API -->|Question| Q["Embed query with MiniLM"]
    Q --> DB
    DB -->|Relevant passages| CTX["Build context with source and page metadata"]
    CTX --> LLM["Local language model via Ollama"]
    LLM --> ANS["Answer with source references"]
    ANS --> UI
    API <--> SQL[("SQLite metadata and chat history")]
```

### How citations work

1. **Extract** text from each PDF while retaining the document identity and page number.
2. **Index** smaller passages as vectors in ChromaDB alongside their source metadata.
3. **Retrieve** passages related to the question and pass them to the local language model.
4. **Review** the answer alongside the cited passages. A page reference helps locate the evidence. Check that the passage supports the specific claim.

## Getting started

The original development environment used Windows 11, Python 3.12, and a CPU with 8 GB of system RAM. The lightweight model choice reflects that hardware. No paid inference API is required for the local workflow.

### 1. Prepare the environment

Open PowerShell in the repository root. For a fresh checkout with a root-level `requirements.txt`, run the following commands.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Check local inference

Start Ollama and inspect the installed models.

```powershell
ollama list
```

For the Llama 3.2 1B configuration, download the model if it is missing and run a quick check.

```powershell
ollama pull llama3.2:1b
ollama run llama3.2:1b "Reply with the word ready."
```

Use the model tag configured in your checkout if it differs. Initial model downloads require an internet connection.

### 3. Start the application

Start FastAPI first, then launch Streamlit in a second terminal. Keep both services running while using the application. Open the local URL printed by Streamlit and check that the dashboard can reach the backend.

<!-- Preserve the project's verified launch commands and configuration notes below this line when merging. -->

## Try it

Use two text-based PDFs covering the same topic, such as two editions of an annual report. Pick a figure you can verify manually before asking a question.

| Check | Example prompt | What to inspect |
| --- | --- | --- |
| Direct lookup | “What was the reported revenue for 2024? Cite the source page.” | Match the value, currency, and units to the original table. |
| Follow-up | “How did that compare with the previous year?” | Check that the answer keeps the same metric and reporting period. |
| Comparison | “Do both reports give the same figure for 2024? Cite each report separately.” | Check that each citation points to the correct file and page. |
| Missing evidence | Ask for a figure from a year absent from both reports. | The assistant should explain that the documents provide insufficient evidence. |

## Verification

The project verification report records a **114-test suite** and a **separate passing end-to-end workflow** using synthetic PDFs. The additional workflow produced a conversation transcript, response timings, and an independent citation audit. It was run separately from the suite.

### What to measure

- **Retrieval quality** — Does the expected passage appear among the top results?
- **Answer grounding** — Does the cited text support every factual claim, including numbers and units?
- **Latency** — How much time does retrieval take compared with local generation?

### Known limitations

- Browser rendering and manual file selection were outside the recorded verification run.
- Scanned PDFs and personal documents were untested. Use PDFs with selectable text for the initial walkthrough.
- A small local model can miss details in long documents or combine facts from different sources. Verify important claims against the cited pages.

## Local data

Keep uploaded PDFs, generated vector indexes, SQLite databases, conversation logs, and local environment files out of version control. Use synthetic or openly shareable documents for public demos.

## Author

**Jibin M V** · B.Tech Computer Science and Engineering, MES College of Engineering
