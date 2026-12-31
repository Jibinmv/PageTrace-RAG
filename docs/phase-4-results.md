# Phase 4 verification

Local Windows runs on 25–26 December 2026 used Python 3.12.8, MiniLM ONNX,
ChromaDB, SQLite and Ollama `llama3.2:1b`. The [API guide](phase-4.md)
includes commands for repeating these checks.

## Regression testing

Before implementation, all 48 backend and RAG tests passed in 61.82 s.
Live inference answered four supported questions with citations verified
against the original PDF pages. The history test resolved a follow-up
after restart. The assistant abstained on three unsupported questions.
All eight labelled retrieval queries ranked the relevant passage first.

After implementation, all 77 tests passed in 93.15 s, including 29 advanced
tests. Dependency, Ruff lint and formatting checks passed. The FastAPI
0.4.0 schema exposed all five new routes. SQLite integrity and the SQLite
and Chroma health checks passed. The default library had zero documents
and zero conversations after testing. Local logs are
`logs/phase3-20261225-234527-238.log` and `logs/phase4-20261225-235759-808.log`.

| Feature tested | Observed result |
| --- | --- |
| Full summary | Four cited points covering all three pages in 10.05 s |
| Section summaries | Overview, Methods and Results each had cited text in 7.59 s |
| Executive summary | Three points including an outcome or recommendation in 7.04 s |
| Key points | Four cited bullets in 6.57 s |
| Comparison | Two PDFs produced one pair and three PDFs produced three pairs. Tests verified similarities, differences, conflicts and their page quotes. |
| Research | Two questions across two PDFs yielded structured notes, a cited answer and a [Markdown report](example-research-report.md) in 6.65 s. A separate unsupported query returned no findings. |
| Extraction | Verified 12 March 2023, Mira Patel, Arbor Institute, the definition of load shifting and 18 percent. Checked source spans and category limits. |
| Evaluation | Scored the live API, checked reference validation, rejected unsupported answers in scoring and confirmed that no chat history was added. |

These are single local timings for small generated PDFs, with normal model
loading and unloading. All four summary modes and the research request
returned a verified model highlight. The research test identified a six
percentage point gap between reported energy savings of 18% on Baseline.pdf
page 3 and 24% on Review.pdf page 2. Both reported a 7% heating cost reduction.
Tests checked source text against the original pages using pypdf and against
the stored cleaned page at the returned offsets.

## RAG benchmark

The runner created five PDFs with 20 pages from the [fixture corpus](../evaluation/corpus.json),
verified the PDF text and uploaded them to isolated libraries. It ran real
hybrid retrieval and local generation when there was sufficient evidence.
The [main set](../evaluation/questions.csv) has 40 answerable questions and
10 unsupported questions. The [harder set](../evaluation/holdout.csv)
has 10 answerable and five unsupported questions on the same PDFs.

| Final metric | Main set | Harder set |
| --- | ---: | ---: |
| Correct overall | 50/50 | 12/15 |
| Correct supported answers | 40/40 | 7/10 |
| Correct abstentions on unsupported questions | 10/10 | 5/5 |
| Retrieval hit rate at 4 | 100% | 100% |
| Mean reciprocal rank | 1.00 | 0.95 |
| Context precision | 100% | 75% |
| Context recall | 100% | 80% |
| Extractive faithfulness | 40/40 | 7/7 |
| Median retrieval | 41.86 ms | 42.23 ms |
| Median pipeline latency | 2,076.77 ms | 1,578.59 ms |
| 95th percentile pipeline latency | 2,693.05 ms | 7,916.73 ms |

See the main [report](../evaluation/reports/benchmark-20261225-235750-928436.md)
and [JSON traces](../evaluation/reports/benchmark-20261225-235750-928436.json),
and the harder [report](../evaluation/reports/benchmark-20261225-235617-297017.md)
and [JSON traces](../evaluation/reports/benchmark-20261225-235617-297017.json).

### Changes during evaluation

The [first main run](../evaluation/reports/benchmark-20261225-235000-660273.md)
scored 45/50. One time-of-day answer was missed and four unsupported questions
received irrelevant quotes. Recognizing time words and tightening weak
matches brought the [second run](../evaluation/reports/benchmark-20261225-235218-041334.md)
to 50/50. The [first harder run](../evaluation/reports/benchmark-20261225-235324-573478.md)
scored 10/15. Requiring financial evidence for money questions eliminated two
irrelevant answers. Both sets were rerun and have informed development.
Use fresh documents and labels for an independent estimate of generalization.

Three valid paraphrases still led to abstentions. Context filtering excluded
the orchard leader and bus charging location despite retrieval ranks 1 and 2.
The coral bleaching passage reached the model at rank 1, but the model
declined to answer. The expected answers were Mira Patel, North Quay and
23 percent, respectively.

### How to interpret the metrics

- Retrieval hit rate counts answerable questions with at least one matching chunk in the top four. Reciprocal rank gives more credit to earlier hits. A match requires the labelled document, physical page and evidence text after whitespace and case normalization.
- Context precision measures the share of selected passages matching a reference. Recall measures the share of reference passages covered. Each is averaged over answerable questions, with an empty selection scoring zero.
- Extractive faithfulness checks each non-abstaining answer against its selected context, exact quote offsets and rendered file and page citation. This measures provenance. An irrelevant quote can pass, as the initial runs demonstrate.
- Correctness additionally requires the expected text and matching labelled evidence. For unsupported questions the system must decline without citations.
- Pipeline time includes retrieval and any generation, excludes indexing, scoring and HTTP transport, and includes fast abstentions. The CLI allows 15 seconds of model reuse between requests. Normal application requests unload after generation. In the final suite, four successful live chat requests took 6.17–7.75 seconds each over HTTP.

## Memory on the 8 GB laptop

A separate run of the 15 feature tests passed in 33.69 s. Across 163 samples,
the Python test process reached 217 MiB resident memory. Ollama reported
1,326 MiB of loaded model size and zero VRAM through `/api/ps`. Model size
and process resident memory are different measurements. System available
memory fell to 688 MiB. See `logs/phase4-memory-sampling.txt`. The sampling
harness imported AnyIO before pytest, producing an assertion-rewrite warning
specific to that run. The standard 77-test run had no warnings.

Memory headroom was limited even with short PDFs. Keep a single backend
worker and avoid running a benchmark alongside interactive requests.

## Practical limits

Summaries are extractive. The local model selects a supported highlight.
Comparison examines up to 128 representative statements per document and flags
possible conflicts for review. English patterns identify extraction candidates.
Long, scanned or unusually formatted documents may need additional processing.
The benchmark evaluates RAG answers. Feature tests check citations, expected
findings and output structure without assigning a subjective writing score.
