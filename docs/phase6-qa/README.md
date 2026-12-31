# Phase 6 follow-up · PDF chat verification

**One additional workflow test passed in 53.27 seconds on 26 December 2026.**
The original suite passed 114 tests. The additional test ran separately.
The application code was unchanged.

## What the original report established

The saved JUnit record `logs/phase6-20261226-172408-037.xml` has 114 cases
with no errors, failures or skips. The [backend chat test](../../tests/rag/test_live.py)
uploaded generated PDF bytes, reopened the backend, resumed a conversation
and checked four supported answers against the original pages with pypdf.
It also checked three refusals. The [frontend tests](../../tests/frontend/test_pages.py)
used Streamlit AppTest with FastAPI over a real Uvicorn socket. The original
frontend test checked follow-up citations and history separately from the
original-page assertions.

I also checked the original [main](../../evaluation/reports/benchmark-20261226-173054-828942.json)
and [harder](../../evaluation/reports/benchmark-20261226-173123-623203.json)
benchmark traces against their respective CSV labels and saved PDF binaries.
I located originals by document ID in the project-local test databases,
checked each file's SHA-256, extracted its physical page with pypdf and
checked the recorded quote, document name, page number, expected evidence,
answer text, cleaned-page offsets, selected context and source chunk.

| Original benchmark | Correct | Cited answers matched to PDF | Abstentions | Incorrect abstentions |
| --- | ---: | ---: | ---: | ---: |
| Main | 50/50 | 40/40 | 10 | 0 |
| Harder | 12/15 | 7/7 | 8 | 3 |

[Per-citation audit records](benchmark-audit.json) include the original run,
question row, PDF digest, page and quote. The three missed answers were Mira
Patel, North Quay and 23 percent. The citation check covers answers the
system actually returned. It does not count refusals as successful citations.

## New continuous workflow

The [test](../../tests/frontend/test_pdf_workflow.py) started an isolated
FastAPI server with empty storage. Streamlit AppTest submitted [Juniper.pdf](Juniper.pdf)
and [Orchid.pdf](Orchid.pdf) through the application's multiple-file upload
control. These are synthetic, text-bearing PDFs with three pages each.
The two files report different facts on different pages. The test retrieved
the uploaded originals over HTTP and checked byte equality and SHA-256.
Processing yielded two indexed documents and six chunks.

Streamlit submitted six questions in two threads. The first used the whole
library. After its first answer a fresh AppTest session reopened that thread
before asking the follow-up. The second was restricted to Orchid.pdf.
The test checked both stored histories and matched the displayed answer text
to FastAPI's saved turns.

| Thread | User question | Actual response or outcome | Citation | Backend time |
| --- | --- | --- | --- | ---: |
| 1 | Where is Project Juniper located? | Project Juniper is located at the Silver Pine Observatory. | Juniper.pdf, p. 2 | 9.78 s |
| 1 | When did it launch? | Project Juniper launched on 17 September 2022. | Juniper.pdf, p. 3 | 6.96 s |
| 1 | Who is the director of Project Juniper? | Insufficient evidence | None | 49.10 ms |
| 2 | Where is Project Orchid located? | Project Orchid is located at the Amber Ridge Observatory. | Orchid.pdf, p. 3 | 6.67 s |
| 2 | When did it launch? | Project Orchid launched on 9 February 2025. | Orchid.pdf, p. 1 | 6.80 s |
| 2 | Who is the director of Project Orchid? | Insufficient evidence | None | 41.59 ms |

The [exact transcript](transcript.json) includes the questions and answers,
file hashes, conversation IDs, physical page text for each citation, retrieval
rank, page offsets and timings. Each supported answer had one observed HTTP 200
response from local Ollama's `/api/generate` endpoint. The application validated
the configured `llama3.2:1b` response and selected an extractive answer. Both
unsupported questions stopped before inference and returned no citations.
No model responses were stubbed.

For every supported answer the quoted passage and the expected fact each
occurred on exactly one of the six pages read independently with pypdf.
All four citations matched that page, the correct document ID, the saved
text range and the first retrieved chunk. The API reported six retained
questions. Testing used a separate library and left the default library alone.

## Limits and reproduction

This is a functional end-to-end test from Streamlit's test controls through
HTTP, indexing, retrieval, local inference and history. It does not establish
visual correctness, browser file-picker behavior, a browser save dialog,
OCR performance or accuracy on personal or unseen PDFs. No browser or
desktop automation host was available. The full suite was not rerun for
this follow-up.

Run from the project root with local Ollama available.

```powershell
. .\scripts\activate.ps1
$env:USERPROFILE = Join-Path $projectRoot '.cache\streamlit-home'
python -m pytest tests/frontend/test_pdf_workflow.py -v -s
```

Each successful repeat writes a fresh `logs/phase6-qa-*.json` with its own
IDs and measurements. The archived transcript here records the audited run.
