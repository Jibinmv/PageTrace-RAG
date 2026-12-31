# Phase 3 verification · 25 December 2026

## Results

Before implementation, all 25 Phase 2 tests passed in 7.18 seconds. This
included a Uvicorn upload, PyMuPDF ingestion, real CPU MiniLM embeddings,
Chroma persistence, restart and standalone search. The HTTP check found
the expected page 2 in 16 ms.

The final combined run passed **48 tests in 52.76 seconds**. The 25 backend
checks passed again, along with 21 chat and failure-path checks, one live
multi-question test and one labelled retrieval test. Pip reported no broken
requirements. Ruff lint and formatting checks passed.

## Live answers and latency

The test generated and uploaded two original PDFs through FastAPI's in-process
HTTP client. It used the local MiniLM ONNX model, persistent Chroma and
SQLite, and real calls to Ollama with `llama3.2:1b`. No personal documents
were used. Tests of transport failures and malicious model output used
controlled fault injection separately.

| Question | Result | PDF page | Retrieval and reranking | Ollama | Client elapsed |
| --- | --- | --- | ---: | ---: | ---: |
| Where is Project Kestrel located? | Cedar Valley Observatory | Field Notes.pdf, 3 | 16.95 ms | 9,311 ms | 9,357 ms |
| When did it launch? | 14 April 2024 | Field Notes.pdf, 4 | 494.44 ms | 8,935 ms | 9,504 ms |
| When did Project Heron launch? | 5 June 2020 | Other Mission.pdf, 1 | 81.07 ms | 7,938 ms | 8,064 ms |
| How often should the inlet filter be changed? | Every six months | Field Notes.pdf, 1 | 45.39 ms | 8,518 ms | 8,605 ms |
| Who is the director of Project Kestrel? | Insufficient evidence | None | 62.30 ms | Skipped | 95 ms |
| What is the population of Argentina? | Insufficient evidence | None | 38.25 ms | Skipped | 66 ms |
| Who invented the inlet filter? | Insufficient evidence | None | 41.45 ms | Skipped | 70 ms |

The table abbreviates the answers. The local log contains each returned
sentence. Independent extraction with pypdf verified **4/4** cited quotations
against the original uploaded bytes, including the filename, physical page
and a blank intervening page. The API's cleaned-text offsets also reproduced
each quotation. All three unsupported questions returned no citations.

The application was restarted before the follow-up. It recovered conversation
state from SQLite. That request includes a cold MiniLM load. Median time
through context selection across all seven questions was 45.39 ms. Median
client time on the four answered requests was 8.981 s. Generation includes
model loading because the default configuration unloads Ollama after each
request to conserve memory.

## Retrieval check

A separate eight-page PDF contained science, health, billing, library and
maintenance passages. Eight labelled queries included paraphrases, exact
identifiers and two confusable invoice pages. Chroma and BM25 rank fusion
returned the correct page at rank 1 for **8/8** queries. Median time for this
retrieval step was **7.47 ms**, before sentence reranking and generation.
These small controlled checks do not establish general accuracy on a large
library or complex PDF layouts.

## Reliability checks and limits

Early runs found that raw previous questions could distract the model and
that a paraphrased maintenance query could cause an unnecessary refusal.
Resolving references before generation, normalizing line wraps and providing
an explicit empty answer option corrected those test cases. The model also
selected irrelevant text during calibration. The final pipeline filters
candidate evidence and rejects generated text outside the approved choices.
One exact sentence is returned per supported answer. The system can still
miss relevant passages or choose a quote that only partly answers a question.

Additional checks covered invalid input, empty libraries, changes of document
scope, conversation pagination and deletion, pre-existing document indexing,
fabricated text and page numbers, inconsistent source offsets, model errors
and timeouts. The default database reopened with no foreign key violations,
zero test documents and zero conversations. Ollama reported no model loaded
after verification.

## Local records

- Phase 2 preflight (local only) `logs/phase2-20261225-232956-620.log`
- Combined test output (local only) `logs/phase3-20261225-234015-845.log`
- [API guide and rerun command](phase-3.md)

Log files are local and excluded from Git.
