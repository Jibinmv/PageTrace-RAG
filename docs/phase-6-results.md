# Phase 6 testing and optimization

**AI-Powered Document Intelligence & Research Assistant**  
Windows 11 · 26 December 2026 · Python 3.12.8 · CPU inference

## Verification follow-up

The original run used genuine PDF files with synthetic contents and real
Ollama inference. It verified the backend against original pages and tested
Streamlit chat separately. A [subsequent combined workflow](phase6-qa/README.md)
connected the Streamlit test runner to a loopback FastAPI server, uploaded
two new PDFs, checked two conversations and verified every returned
citation directly against those files. It passed as a separate test.
The browser host remained unavailable. No visual browser result is claimed.

## Original suite result

**114 tests passed in 288.29 seconds. Zero failures, errors or skips.**
All 21 application operations on 17 paths were exercised. Both services
were restarted with the final code. Package dependency checks, Ruff lint
and formatting passed. The final run completed without the earlier cleanup
exception. Test counts were checked against JUnit XML.

| Test group | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: |
| Environment and models | 7 | 0 | 0 |
| Document processing and backend | 25 | 0 | 0 |
| Retrieval and chat | 23 | 0 | 0 |
| Advanced analysis and evaluation | 29 | 0 | 0 |
| Streamlit integration | 13 | 0 | 0 |
| API inventory, safeguards and regression cases | 17 | 0 | 0 |
| Total | 114 | 0 | 0 |

The longest single test was the live chat and original-page check at 36.09 s.
It makes multiple requests. The Streamlit chat and history test took 26.37 s.
The prompt-injection integration test took 19.14 s. The logs from the final
isolated safeguard runs and the final JUnit XML contained no synthetic private
marker. The files listed below are local test artifacts under `logs/`.

| Stage | Artifact |
| --- | --- |
| Original suite | `phase6-baseline-20261226-171024-953.log` |
| First new checks | `phase6-probes-20261226-171523-380.log` |
| Combined run with keyword regression | `phase6-20261226-171934-435.log` and matching XML |
| Final suite | `phase6-20261226-172408-037.log` and matching XML |
| Before optimization | `phase6-profile-20261226-171710-965821.json` |
| After optimization | `phase6-profile-20261226-171837-620301.json` |
| Final code repeat | `phase6-profile-20261226-173214-003724.json` |

## What was tested

The test libraries lived under the project cache and used generated, text-bearing PDFs.
The default library was reserved for read-only startup checks. FastAPI, SQLite with
FTS5, ChromaDB, MiniLM ONNX and Ollama ran locally. The application used
`llama3.2:1b`, four CPU threads, a 2,048-token context and zero GPU layers.
The tests used both in-process FastAPI clients and actual loopback Uvicorn servers.
Live inference and measured timings came from the installed models. Targeted fault
tests deliberately raised errors to verify rollback, privacy and error handling.

## Initial findings

The existing 96 tests passed in 291.36 seconds. After pytest returned success,
Windows denied cleanup of a Streamlit temporary directory inside the sandbox.
The final verification was launched outside that restriction with temporary
storage and Streamlit preferences directed to the project cache.

The first 16 additional checks passed two cases and failed 14. The API inventory
and invalid request checks passed immediately. Thirteen failures identified
implementation issues. One failure identified a problem in the test itself.

| Initial failures | Finding and change | Verification |
| ---: | --- | --- |
| 5 | Windows device names, a direction override and an empty stem were accepted as download names. Upload validation now checks reserved names, control and format characters, the stem and UTF-16 length. | All five filenames rejected. Existing extension, media type and path checks retained. |
| 2 | Raw tracebacks copied a synthetic private marker from a failure into application logs. The HTTP boundary now records exception type, function, line, status and error code. The standard Uvicorn launcher omits access logs. | Controlled runtime and SQLite failures returned 500 and 503. The marker was absent from responses, captured logs and the backend log. Diagnostic categories remained available. |
| 4 | Three explicit instruction patterns qualified as evidence. In the live test the correct chat answer was returned, but the research report also quoted the misleading instruction. | Normalized instruction checks now exclude direct override commands and role prefixes from evidence. The live answer cited the correct second page, the conflicting user request was declined and the instruction was absent from research notes. |
| 1 | A year alone could satisfy a request for an amount. | A budget approval in 2022 is insufficient. An explicit amount of 2022 dollars is supported. |
| 1 | Hybrid retrieval and evidence reranking embedded the same question twice. | One embedding call per tested question. A request also reuses the same page text for overlapping hits. No cross-request cache was added. |
| 1 | The long-page assertion compared line-wrapped PDF text with a single-line sentence. The last words were present. | Normalize whitespace for the sentence check while retaining exact offsets, terminal page position and overlap checks. The existing chunker was kept. |

All 16 checks passed together after correction in 33.66 seconds. An additional
Streamlit test checks invalid file notices and all four counters before and after
the library changes. The UI now quotes Markdown punctuation in notices, wraps
long labels, limits recent activity previews, allows horizontally scrolling tabs
and uses one metric per row at very narrow widths.

The first combined run then passed 112/113 in 227.58 seconds. The existing
keyword-only test replaced vector search with a positional callable. Passing
the new embedding by keyword caused a TypeError. The caller now passes the
optional vector positionally. Inspection also found that the new empty-index
check would have returned before SQLite keyword lookup. That check now skips
only dense search. The original backfill test was retained unchanged. A new
test empties the isolated Chroma collection and confirms that FTS5 can
still retrieve the correct stored passage. All four focused checks passed.

## Public API inventory

The live schema contained 21 operations on 17 paths. The test derives this
inventory from OpenAPI each run, records successful calls and compares the
sets. The table uses the prefix `/api/v1` except for `/health`.

| Method | Path | Checked behavior |
| --- | --- | --- |
| GET | /health | API, SQLite and Chroma availability |
| POST, GET | /documents | PDF processing and list count |
| GET, PATCH, DELETE | /documents/{id} | Read, rename and remove a PDF |
| GET | /documents/{id}/file | Original PDF bytes |
| GET | /documents/{id}/pages/{page} | Page text |
| GET | /documents/{id}/chunks | Passage text and ID |
| POST | /search | Semantic result matches the stored passage |
| POST | /chat | Unsupported question and saved turn |
| GET | /conversations | Thread list |
| GET, DELETE | /conversations/{id} | Read and remove a thread |
| POST | /documents/{id}/summary | Cited full summary |
| GET | /documents/{id}/information | Structured extraction |
| POST | /compare | Two-document comparison |
| POST | /research | Evidence gap |
| POST | /evaluations | Correct abstention and no extra chat history |
| GET | /workspace/overview | Live totals after inserts and deletes |
| GET | /workspace/chunks | Resolve saved IDs and omit removed chunks |

The two local launch scripts were restarted with the fixes. The live
Streamlit protocol check passed for light and dark sessions on port 8501.
It checked the theme configuration, seven navigation buttons, delivery of
responsive CSS, successful dashboard completion and equality of the four
displayed counts with FastAPI on port 8000. Browser and native desktop hosts
were unavailable. Visual layout at different widths, interactive theme
switching and the browser's save-file dialog remain unverified.

## Security and reliability limits

Tests use only synthetic documents and temporary stores. Application logs
record outcomes, document IDs and timings. The fault tests include a marker
in the synthetic filename, document, query and exception, then search both
the application file and captured logging output. The original failing
probe log contains the synthetic marker by design. No real private document
was used. Keep originals, chat history and generated reports private.
Those data intentionally include source content. There is no audit here of
Windows, Ollama, browser or other third-party diagnostic logging.

The local model can select a supplied quote or decline. Source IDs, page
numbers and offsets come from the application. The new filter handles the
tested English override commands and role prefixes. Indirect instructions,
false factual statements or unrecognized languages can still pass. Legitimate
documents discussing these instructions can lose passages from analysis.
Original PDFs and raw retrieval inspection remain unchanged. These local
services are intended for one user on loopback. PDF validation does not scan
for malware, and downloaded originals must still be treated as untrusted.

## Coverage

- **Environment** — locked packages and isolation, SQLite FTS5, Chroma heartbeat, normalized CPU embeddings, Ollama generation and unloading.
- **Backend** — the [API contract test](../tests/phase6/test_contract.py) compares exercised method and route pairs with the running OpenAPI inventory. It also checks dashboard counts after deleting a thread and a document. Other tests cover duplicates under concurrency, invalid identifiers, missing files, content length, streamed size limits, damaged and encrypted PDFs, textless input, pagination, filtered search, index recovery, rollback and deletion.
- **Document integrity** — a three-page PDF includes a blank second sheet and a long third page. Independent pypdf extraction verifies the final sentence. Each chunk matches its exact cleaned page slice, uses at most 200 tokens, overlaps the next by 30 tokens and stays on page 3. The final chunk reaches the last character and ranks first for the reference identifier. SQLite integrity and foreign keys are checked alongside Chroma counts.
- **RAG** — real semantic and hybrid retrieval, ranking, quote and source checks against original pages, abstention, history after reopening, follow-ups, chat scope, pagination, deletion and error paths. The [new safeguards](../tests/phase6/test_safeguards.py) add defensive checks with synthetic content.
- **Advanced analysis** — all four summary modes, section detection, comparative evidence for two and three PDFs, differences in periods and units, conflict candidates, cited research notes, numerical differences, structured extraction and independent metric checks.
- **Frontend** — Streamlit AppTest drove the seven screens against an isolated FastAPI server. Tests cover batch upload and duplicates, metadata, preview, the original download endpoint, extraction, new and reopened conversations, saved retrieval order, all summary modes, comparison, research, live evaluation, saved charts, disabled deletion until confirmation and unreachable services.

## Answer quality

The two benchmark runs used the same isolated five PDFs and 20 pages as
Phase 4. These test sets have informed development. Use fresh questions
and documents before predicting accuracy on a different library.

| Metric | [Main report](../evaluation/reports/benchmark-20261226-173054-828942.md) | [Harder report](../evaluation/reports/benchmark-20261226-173123-623203.md) |
| --- | ---: | ---: |
| Correct overall | 50/50 | 12/15 |
| Correct answers on answerable questions | 40/40 | 7/10 |
| Correct refusals on unsupported questions | 10/10 | 5/5 |
| Hit rate at four on answerable questions | 100% | 100% |
| Mean reciprocal rank | 1.00 | 0.95 |
| Context precision | 100% | 75% |
| Context recall | 100% | 80% |
| Exact quote and citation faithfulness | 40/40 | 7/7 |
| Median retrieval including selection | 43.25 ms | 40.94 ms |
| Median response | 2.34 s | 1.87 s |
| 95th percentile response | 4.23 s | 3.15 s |

All 65 result rows were cross-checked against the two CSV question lists.
There were 47 correctly answered questions and 15 correct refusals. The
other three responses were missed answers. No incorrect positive answer
was observed in this sample. Scores matched the final Phase 4 results.
The remaining misses are visible in the [harder JSON traces](../evaluation/reports/benchmark-20261226-173123-623203.json).

| Miss | Expected | First relevant rank | Observed behavior |
| --- | --- | ---: | --- |
| Who led the orchard experiment? | Mira Patel | 1 | Evidence filter retained no passage |
| Where do the buses recharge? | North Quay | 2 | Evidence filter retained no passage |
| What fraction of coral colonies suffered bleaching? | 23 percent | 1 | A passage reached Ollama and the model declined |

These cases limit recall after retrieval. The conservative refusal behavior
was retained. A hit measures whether the right passage was found. Faithfulness
checks whether a returned answer reproduces cited evidence. Neither measure
alone establishes that the answer addresses the question or that a source is
correct. See [metric definitions](phase-4-results.md) and the
[main JSON traces](../evaluation/reports/benchmark-20261226-173054-828942.json).
The benchmark permits 15 seconds of model reuse and includes fast refusals,
so its median response time differs from normal chat.

## CPU and RAM measurements

The [profiling script](../scripts/profile_phase6.py) generated the same five PDFs
and 20 pages from the local test corpus for each run. It checked 40 labelled
answerable questions and made three independent grounded chat calls with normal
model unloading. Medians include tokenizer and inference time for embedding.
Dense and hybrid queries were timed separately. Evidence timing includes reranking.
The p95 column uses the nearest rank. With three chat requests it is the maximum.

| Operation | Samples per run | Before median | First optimized median | Final median | Final p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single short text embedding | 40 | 3.00 ms | 2.92 ms | 3.33 ms | 4.17 ms |
| Eight embeddings per batch | 5 | 15.06 ms | 17.33 ms | 17.49 ms | 18.14 ms |
| Dense Chroma query | 40 | 6.67 ms | 6.32 ms | 7.62 ms | 8.80 ms |
| Hybrid retrieval | 40 | 6.82 ms | 6.24 ms | 7.42 ms | 8.70 ms |
| Evidence selection | 40 | 22.00 ms | 17.57 ms | 20.39 ms | 23.89 ms |
| Hybrid retrieval with evidence selection | 40 | 28.84 ms | 23.57 ms | 28.35 ms | 32.04 ms |
| Ollama generation including model loading | 3 | 7.15 s | 6.33 s | 8.20 s | 8.52 s |
| In-process end-to-end chat | 3 | 7.21 s | 6.42 s | 8.26 s | 8.59 s |

The first optimized retrieval median decreased by 5.27 ms (18.3%). When
the profile was repeated after the keyword fallback correction, the decrease
was 0.49 ms (1.7%). The redundant embedding was removed in both runs. No
fixed wall-clock gain is established. Both dense and hybrid methods retrieved
the labelled passage within four results for 40/40 queries in each run. A preliminary
profile used literal whitespace and undercounted matches across PDF line wraps.
All three profiles above use the same normalization as the evaluation system.
Batch embedding took longer after optimization. Model loading and generation
dominated ordinary chat latency, with the slowest median in the final run.

| Resource | Before | First optimized | Final |
| --- | ---: | ---: | ---: |
| Physical memory reported to Python | 7,894 MiB | 7,894 MiB | 7,894 MiB |
| Logical CPUs | 8 | 8 | 8 |
| Average system CPU | 75.2% | 72.6% | 80.8% |
| Peak system CPU | 100% | 100% | 100% |
| Average test process share of full CPU capacity | 6.9% | 6.7% | 6.1% |
| Peak test process RSS | 208 MiB | 209 MiB | 209 MiB |
| Peak Ollama and runner RSS | 1,438 MiB | 1,447 MiB | 1,445 MiB |
| Peak simultaneous combined RSS | 1,642 MiB | 1,652 MiB | 1,642 MiB |
| Minimum available system memory | 839 MiB | 1,049 MiB | 475 MiB |
| Samples | 86 | 80 | 100 |

Sampling used psutil at roughly 250 ms intervals. System CPU includes other
applications. Combined RSS covers the profiling Python process and visible
Ollama and llama-server processes. It excludes a separate browser and Streamlit
process, may count shared pages more than once and may miss brief peaks. Keep
one backend worker and process small batches. The laptop completed this workload
with limited headroom. A separate sample during the complete regression run
showed 713 MiB available with 100% system CPU utilization. This was a spot
check, so the true full-suite minimum is unknown. The final profile reached
only 475 MiB available, so avoid simultaneous benchmarks and interactive
inference. Scanned PDFs still require a text layer. No maximum-size
library or multi-user capacity guarantee follows from these measurements.

## How to repeat the checks

Run from the project root in a dedicated PowerShell session with Ollama available.

```powershell
powershell.exe -NoProfile -File .\scripts\verify-phase6.ps1 -Profile -Benchmarks
```

Omit both switches for just the dependency, code quality and full test checks.
The runner writes a timestamped console log and JUnit XML to `logs`. Optional
profiling writes a JSON file there. Optional benchmarks write Markdown and JSON
under `evaluation/reports`. Each operation runs sequentially.

See the [local startup guide](phase-5.md) to start both services. The following
read-only protocol check expects ports 8000 and 8501.

```powershell
. .\scripts\activate.ps1
python -m scripts.check_interface
```
