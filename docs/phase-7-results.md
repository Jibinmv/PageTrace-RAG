# Phase 7 verification record

26 December 2026 · Windows 11 · Python 3.12.8 · CPU inference

**Native result — 115 passed in 409.06 seconds.** The local JUnit record `logs/phase6-20261226-221029-463.xml` contains 115 cases, zero failures, zero errors and zero skips. This is a functional regression run. Setup and documentation work occurred concurrently, so use the [Phase 6 measurements](phase-6-results.md) for performance comparisons.

## What ran

| Check | Evidence and outcome |
| --- | --- |
| Regression | The [verification script](../scripts/verify-phase6.ps1) passed dependency checks, Ruff lint and format checks and the complete pytest suite, including [real Ollama chat](../tests/rag/test_live.py), [API inventory](../tests/phase6/test_contract.py) and the [continuous PDF workflow](../tests/frontend/test_pdf_workflow.py). The latter took 59.24 seconds in this run. |
| Installation | Ran `setup.ps1` in a separate project-local copy with a new virtual environment. Reused the package cache and pre-positioned MiniLM files. Installation, `pip check` and the two pinned file hashes passed. This did not test a cold download or installing Python or Ollama. |
| Startup | Both launcher scripts started the fresh copy at 127.0.0.1 on ports 8000 and 8501. `python -m scripts.check_interface` passed in light and dark sessions with an empty library and again after the sample conversation. It compared all four dashboard counts with the API and checked seven navigation entries. |
| API | Ran the [PowerShell example](api.md) against the fresh copy. Juniper.pdf yielded Silver Pine Observatory on page 2 and 17 September 2022 on page 3. The [OpenAPI file](openapi.json) matched the running isolated preview and the source application. All 21 method/path combinations across 17 paths appear in the guide. |
| Browser | Used a fresh headless Edge profile on a separate preview with ports 8017 and 8517. Uploaded Juniper through HTTP and uploaded three additional synthetic PDFs through the browser file input. Observed four indexed files, eleven chunks and two retained questions. Opened the saved conversation and inspected both page citations. Captured [all seven pages](screenshots/README.md), including the dark evaluation view. |
| Analysis | Generated the Baseline summary, opened the comparison conflict and generated research notes. The two documents reported decreases of 18% (Baseline, page 3) and 24% (Review, page 2). Evaluation displayed the archived harder run. |
| Documentation | Rendered the Mermaid source locally with Mermaid 11.17.2. Checked screenshot decoding, internal file links, PowerShell syntax, JSON and TOML parsing and direct package pins. |
| Containers | Parsed YAML and validated against the [Compose specification schema](https://github.com/compose-spec/compose-spec/blob/main/schema/compose-spec.json). Checked service names, loopback port bindings, shared namespace declarations, Python health probe syntax, Dockerfile COPY sources and command JSON. These are static checks only. |
| Publication | Rehearsed initial staging with a disposable Git directory and index under `.cache/`. Checked the staged file list and ignore rules for data, logs, virtual environment, models, personal PDFs, secrets and future benchmarks. Only the two intended synthetic PDF fixtures were selected. No commit, remote or push was made. |

## Preserved Phase 6 evidence

The [original report](phase-6-results.md) records **114 tests in 288.29 seconds**, earlier failures, fixes and resource measurements. The [additional verification](phase6-qa/README.md) was a separate **one-test run in 53.27 seconds**. It included four verified page citations and two unsupported questions across two threads. The Phase 7 suite ran both groups together.

| Archived run | Correct | Verified quotations | Expected refusals handled | Incorrect refusals |
| --- | ---: | ---: | ---: | ---: |
| [Main](../evaluation/reports/benchmark-20261226-173054-828942.json) | 50/50 | 40/40 | 10/10 | 0 |
| [Harder](../evaluation/reports/benchmark-20261226-173123-623203.json) | 12/15 | 7/7 | 5/5 | 3 |

The [audit](phase6-qa/benchmark-audit.json) covered 47 returned quotations. The three missed facts were Mira Patel, North Quay and 23 percent. These datasets informed development. The counts were checked from archived results. The benchmarks and CPU profile were not rerun for Phase 7.

In the Phase 6 repeat profile, median retrieval with selection took 28.35 ms, generation including model loading took 8.20 s and chat took 8.26 s. The chat sample comprised three requests. Peak simultaneous test-process and Ollama RSS was 1,642 MiB, excluding a browser. System CPU reached 100% and available memory dropped to 475 MiB. Keep one worker and avoid competing workloads on 8 GB.

## Boundaries and observations

- The native workflow requires an existing local Ollama service and the configured model. An installed tag alone does not prove inference works. The integration tests and sample questions exercised generation.
- Chrome and an initial Edge launch rejected the automation profile. A fresh Edge session with the normal Windows home resolution and an isolated temporary browser profile worked. Some initial capture attempts timed out on selectors or pending form edits. Captures were repeated after correcting the automation. The temporary preview logged Windows connection resets on browser disconnect and required an explicit stop. The separate default-port launchers stopped with Ctrl+C.
- Browser input was automated. Native file chooser and save dialogs, manual theme switching, mobile browsers and other devices remain unverified. The tests cover specific injection cases and log redaction paths. They do not establish safety against arbitrary PDFs or attacks.
- No OCR, built-in malware scan, user authentication or large-library capacity guarantee. English heuristics can miss relevant context or report false conflicts. Verify important answers against the originals.
- Docker was unavailable. Image builds, Linux wheels, actual container networking, mounted storage, model pull and inference remain pending. GitHub rendering, remote authentication and publishing were not attempted.

See the [installation guide](installation.md), [optional Docker checks](docker.md) and [manual release procedure](publishing.md).
