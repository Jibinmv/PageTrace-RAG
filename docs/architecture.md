# How PageTrace answers a question

PageTrace is a single-user application with three local processes. Streamlit manages the screen, FastAPI owns the library and runs analysis, and Ollama performs constrained sentence selection. SQLite and Chroma run inside the API worker.

```mermaid
flowchart TB
    web["Browser · 127.0.0.1:8501"] <-->|Streamlit session| ui["PageTrace · seven views"]
    ui <-->|HTTP · JSON and PDF| api["FastAPI · 127.0.0.1:8000"]
    subgraph worker["One API worker · CPU"]
      api --> ingest["Validate PDF → PyMuPDF → clean pages"]
      ingest --> split["Page-local chunks"]
      split --> db[("SQLite · originals, pages, chunks, FTS5")]
      split --> enc["MiniLM ONNX · 384 dimensions"]
      enc --> idx[("Chroma · cosine index")]
      api --> ask["Question + recent thread"]
      ask --> retrieve["Dense + BM25 retrieval"]
      db --> retrieve
      idx --> retrieve
      retrieve --> rank["Fuse ranks → rerank passages → filter evidence"]
      rank --> gate{"Enough evidence?"}
      gate -->|No| decline["Decline without a citation"]
      gate -->|Yes| choose["Select from exact quotes"]
      choose --> verify{"Matches evidence?"}
      verify -->|No| decline
      verify -->|Yes| cite["Attach stored PDF, page and offsets"]
      cite --> turns[("SQLite · conversation history")]
      decline --> turns
      turns --> api
      api --> analysis["Summaries · comparison · research · extraction · evaluation"]
    end
    choose <-->|Local HTTP| model["Ollama · llama3.2:1b · 11434"]
    style api fill:#5547c8,stroke:#4536bd,color:#fff
    style ui fill:#5547c8,stroke:#4536bd,color:#fff
    style model fill:#145a60,stroke:#16474c,color:#fff
```

## From file to evidence

1. [Request handling](../backend/main.py) bounds request sizes and maps exceptions to safe responses. [PDF ingestion](../backend/ingestion/pdf.py) validates a single upload and extracts text. The library detects duplicate file bytes by SHA-256.
2. [Text processing](../backend/ingestion/text.py) keeps pages separate. Each chunk carries a physical page number, a token count and offsets in the cleaned page. The default budget is 200 tokens with 30 tokens of overlap. The final span reaches the end of the page.
3. [Library coordination](../backend/library.py) controls writes and serializes expensive work. [SQLite](../backend/storage.py) owns original bytes, metadata, pages and passages in `data/database/documents.sqlite3`. The [vector index](../backend/search.py) stores keys and vectors in `data/chroma/`. The library reconciles the derived index after failures. One worker avoids concurrent embedded-index writers.
4. [Semantic search](../backend/embeddings.py) uses a quantized AVX2 MiniLM encoder. Chat [fuses](../backend/rag/retrieval.py) dense and SQLite FTS5 ranks, scores selected spans with lexical and semantic signals and bounds the context. The default top-k is 4, the minimum similarity setting is 0.36, the context budget is 1,100 bytes and the history window is three turns.
5. The [chat pipeline](../backend/rag/pipeline.py) resolves scope and follow-ups. [Ollama](../backend/rag/ollama.py) receives a constrained choice of evidence sentences or an empty answer. The server owns all source identifiers. A quote can be genuine yet irrelevant. [Controls](../backend/rag/controls.py) reduce some injection risks but cannot classify every malicious instruction.
6. [History](../backend/rag/history.py) records turns and retrieval keys. Chat can reopen a thread and inspect surviving passages. Deleting a document cascades to its scoped conversations and referenced turns. Other saved questions can still contain text a user typed, so inspect threads separately when removing sensitive material.

## Analysis and evaluation

- [Summaries](../backend/intelligence/summary.py) select cited sentences and optionally mark an Ollama highlight. Section detection depends on extracted layout and headings.
- [Comparison](../backend/intelligence/comparison.py) aligns representative statements across document pairs. It considers up to 128 statements per document. A possible conflict needs review for differences in units, population or time.
- [Research](../backend/intelligence/research.py) retrieves evidence by topic and document, reports gaps and assembles notes and Markdown. [Information extraction](../backend/intelligence/extraction.py) uses English patterns. Review candidates against their pages.
- [Evaluation](../backend/evaluation/metrics.py) compares ranked passages and selected context against labelled references. Answer accuracy and extractive faithfulness measure different properties. An abstention can be correct on a negative question or a miss on a positive one.
- [Streamlit](../frontend/app.py) uses the [HTTP client](../frontend/client.py) for the live library. The Evaluation screen also reads saved synthetic reports from `evaluation/reports/`. Those files describe earlier runs, independent of dashboard counts.

## Operational boundaries

Use a trusted local computer. The API has no per-user authorization. Private PDFs and conversations can be read by other processes with local API or file access. Logging avoids raw request bodies in tested error paths, but logs and exports still need protection. The OCR, multilingual accuracy, high concurrency and capacity limits of a large library have not been established. See [measured constraints](phase-6-results.md) before increasing limits.
