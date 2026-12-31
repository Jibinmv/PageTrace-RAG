# Phase 4 · Local document analysis

Use PowerShell from the project root. The existing environment, local MiniLM
model and Ollama service are sufficient. No new packages or keys are required.

```powershell
powershell.exe -NoProfile -File .\scripts\start-backend.ps1
```

Upload PDFs with the [document API](phase-2.md). Use their returned IDs in
the [interactive API documentation](http://127.0.0.1:8000/docs). Requests
are synchronous. Allow time for CPU inference. Each route below uses
`http://127.0.0.1:8000/api/v1` as its base.

| Route | Input | Output |
| --- | --- | --- |
| POST /documents/{id}/summary | JSON with `mode` and optional `max_points` from 1 to 15 | Cited summary, passages, optional model highlight, section and page counts |
| GET /documents/{id}/information | Optional `limit` from 1 to 250 per category | Dates, names, entities, statistics, definitions and distinct counts |
| POST /compare | Two to eight distinct `document_ids` and optional `max_results` from 1 to 12 | Pairwise similarities, differences, possible conflicts, citations and sample counts |
| POST /research | `question`, one to eight `document_ids`, optional `aspects` and `top_k` | Answer, evidence notes, relationships, missing sources, findings and Markdown report |
| POST /evaluations | Up to 50 labelled `cases` and optional `top_k` | Aggregate metrics, answers, retrieved IDs, selected passages, citations and per-question times |

## Example requests

After uploading at least two PDFs, the following commands use the two most
recent documents. Adjust the question to your documents.

```powershell
$api = 'http://127.0.0.1:8000/api/v1'
$docs = Invoke-RestMethod "$api/documents?limit=2"
$ids = @($docs[0].id, $docs[1].id)
$body = @{ mode = 'executive'; max_points = 3 } | ConvertTo-Json
$brief = Invoke-RestMethod -Method Post -Uri "$api/documents/$($ids[0])/summary" -ContentType 'application/json' -Body $body
$brief.summary
Invoke-RestMethod "$api/documents/$($ids[0])/information?limit=20"
$body = @{ document_ids = $ids } | ConvertTo-Json
$comparison = Invoke-RestMethod -Method Post -Uri "$api/compare" -ContentType 'application/json' -Body $body
$comparison.pairs[0].conflicts
$body = @{document_ids=$ids; question='How did energy use change? How did heating costs change?'} | ConvertTo-Json
$report = Invoke-RestMethod -Method Post -Uri "$api/research" -ContentType 'application/json' -Body $body
$report.report_markdown
```

Each cited source includes the document ID, original filename, physical
one-based PDF page, quote, and its character range in the cleaned page.
The end offset is exclusive. Read the page at
`GET /documents/{id}/pages/{number}` to check it. User research responses
are returned directly. The service does not write reports into your library
or create conversation history.

## How the modules work

**Summaries.** `backend/intelligence/evidence.py` reads the stored pages,
detects common headings, and identifies sentences. Files without recognized
headings use page groups. `summary.py` uses MiniLM to rank central sentences,
penalize repeated information and prioritize useful passages. Ollama can
select an exact lead sentence from the verified choices. If it declines,
the semantic selection still supplies the summary. All modes are extractive.

- `full` covers the document in reading order, selecting representative passages from different sections.
- `sections` returns each detected section with up to three passages, subject to the requested limit per section.
- `executive` prioritizes decisions, outcomes and risks, with at most three points.
- `key_points` gives extra weight to measurements and findings, and returns a bullet list.

**Comparison.** `comparison.py` compares every selected pair using cosine
similarity and greedy one-to-one sentence matching. It flags differences in
amounts with matching units, dates of the same event, negation and direction
of change. Statements with different periods or units need human review.
A lack of a matching passage is labelled separately. Flags are candidates.
Similar wording can refer to different populations, measures or baselines.
The response exposes the number of sentences selected per file, up to 128
from across the document. Very long documents may have omitted details.

**Research.** `research.py` breaks a question into up to four parts or accepts
up to four explicit `aspects` strings. Use explicit aspects for ambiguous
questions. For each part it runs the existing hybrid retrieval and evidence
checks independently in each selected PDF. It retains up to two findings per
document and aspect, checks cross-source relationships and identifies
missing evidence. A numerical gap is calculated only for compatible,
similarly phrased single-value statements without dates. Percent differences
are expressed in percentage points. The answer combines cited findings with
these relationships. A model-selected key finding may lead the Markdown
report. Complex calculations or independent fact checking are outside this
method.

**Extraction.** `extraction.py` uses English date, measurement, definition and
proper-name patterns. Results are deduplicated, with the first supporting
quote retained. `kind` distinguishes person, proper name, organization,
location, project and acronym candidates. Treat these as candidates for
review, especially in unusual layouts or languages. Scans still require a
text layer.

**Resource use.** `api.py` reuses the Phase 2 library lock, database and
MiniLM encoder. It serializes expensive work, embeds short batches, and
keeps prompts bounded. The normal application still unloads the configured
1B model after a generation request. There is no external inference service.

## Evaluation

For your own library, post an object like the following to `/evaluations`.
Replace the example UUID, evidence and page with exact values from your
uploaded document. A case with no references and no expected answer tests
whether the assistant abstains. Reference pages and evidence are validated
before any generation. All documents in the library participate in retrieval.

```json
{
  "top_k": 4,
  "cases": [
    {
      "question": "When did the trial begin?",
      "expected_answer": "12 March 2023",
      "references": [
        {
          "document_id": "00000000-0000-0000-0000-000000000001",
          "page_number": 1,
          "evidence": "The trial began on 12 March 2023."
        }
      ]
    },
    {"question": "Who designed the project logo?"}
  ]
}
```

`backend/evaluation/metrics.py` observes real retrieval results and final
context from the existing RAG pipeline. Labels are used only for scoring.
`benchmark.py` creates isolated libraries, generates PDFs from
[the fixture corpus](../evaluation/corpus.json), verifies their text using
pypdf and runs the labelled questions. It writes detailed JSON and Markdown
reports to `evaluation/reports`. The local CLI reuses the model for 15 seconds
between benchmark questions. This leaves application settings unchanged.

Run the regression suite, or include both benchmark datasets in the same run.

```powershell
powershell.exe -NoProfile -File .\scripts\verify-phase4.ps1
powershell.exe -NoProfile -File .\scripts\verify-phase4.ps1 -Benchmarks
```

To run just the datasets, use a dedicated PowerShell session.

```powershell
. .\scripts\activate.ps1
python -m backend.evaluation.benchmark
python -m backend.evaluation.benchmark --holdout
```

Read the [verification results and metric definitions](phase-4-results.md)
before interpreting scores. The additional questions have now been used in
development. Use fresh labels to estimate performance on unseen questions.
