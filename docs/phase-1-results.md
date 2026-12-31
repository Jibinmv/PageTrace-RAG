# Phase 1 verification · 25 December 2026

Python 3.12.8 ran from the project's isolated `.venv` on 64-bit Windows.
All seven environment checks passed in 8.55 seconds on the final run.
Pip reported no dependency conflicts. Ruff passed lint and format checks.
The [setup guide](phase-1.md) explains how to repeat these checks.

| Check | Observed result |
| --- | --- |
| Isolation | User site disabled, temporary and cache paths in the project |
| Packages | 105 versions matched the [Windows lock file](../requirements/windows-py312.lock) |
| Imports | FastAPI 0.168.5, Streamlit 1.69.0, ChromaDB 1.5.9, ONNX Runtime 1.32.0 and other direct dependencies loaded |
| SQLite | 3.45.3 executed an in-memory FTS5 query and BM25 ranking |
| ChromaDB | In-memory client heartbeat succeeded |
| MiniLM | Both SHA-256 hashes matched. CPU inference produced two distinct, finite 384-dimensional vectors in an 11.2 ms forward pass |
| Ollama | Version 0.40.26 ran `llama3.2:1b` locally and returned “Paris” in 3.81 s, including 3.10 s of model loading. Unloading was confirmed |

## Resource limits

The combined test used a 2,048-token context, four CPU threads and a prompt
batch size of 64. MiniLM remained resident during generation. Across 30 samples,
available RAM went from 1,555 MiB before the request to a low of 246 MiB.
The peak observed process working sets were 198 MiB for Python and 1,438 MiB
for Ollama including its separate model runner. After unloading, Windows
reported 1,675 MiB available.

An earlier standalone run during installation answered “New Delhi” correctly
in 5.03 s. Available RAM briefly fell to 38 MiB. These are different system
conditions. The figures do not isolate the effect of batch size. Use one
generation at a time and recheck memory under real application load.

## Model limitation

An additional local diagnostic showed sensitivity to phrasing at temperature
zero. Twice, “What is 2 plus 2? Answer with one digit only.” produced “3”.
“What is 2 + 2?” produced “2 + 2 = 4.” The environment checks verify inference
and a short known-answer example. They do not establish factual accuracy.
No document processing, retrieval or application services were implemented.

## Local evidence

These files are in the ignored `logs` directory on this laptop.

- `phase1-20261225-231315-181.log` contains the final test run. It supersedes
  the earlier log, whose memory sampler missed the model runner.
- `ollama-standalone-1798220106371767100.json` records the first generation.
- `ollama-diagnostic-1798220629296325500.json` records the prompt variants,
  zero VRAM allocation, and the empty list after model unloading.

Pip reported a temporary-directory cleanup warning during a repeat install
check in the sandbox. Residual temporary directories are inside the ignored
project cache. The final verification ran without warnings.
