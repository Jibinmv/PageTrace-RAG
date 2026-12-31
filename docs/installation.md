# Windows installation and operation

Use 64-bit Windows PowerShell in the project root. The tested machine runs Windows 11 with a Core i5-1155G7, integrated graphics and 8 GB RAM. Use one backend process. Leave enough disk space for a Python environment, models, cache, database and index. Close memory-heavy apps before benchmarking.

The example path is the original development folder. If you cloned `PageTrace-RAG`, open PowerShell in your checkout and omit the example `Set-Location` line.

## 1. Prerequisites

Install 64-bit **CPython 3.12.8** with the Python launcher and **Ollama for Windows** if missing. Start Ollama. The bootstrap checks the exact Python patch version. Choose the matching interpreter even if a different 3.12 release is already installed.

```powershell
Set-Location C:\AI-Powered-Document-Intelligence
py -3.12 -c "import sys,struct; print(sys.version,struct.calcsize('P')*8)"
ollama list
```

If the server is unavailable, start the Ollama app or run `ollama serve` in a separate terminal. Only when `llama3.2:1b` is missing, run `ollama pull llama3.2:1b`. Native Ollama manages its own model store. The setup script leaves this shared service and its configuration alone.

## 2. First setup

Review the scripts before running them. The commands use a process-only execution policy and make no persistent policy change. Follow organizational restrictions on scripts.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

The script creates or uses `.venv`, installs binary distributions under the [Windows constraints](../requirements/windows-py312.lock), checks dependencies and verifies MiniLM files against the [pinned revision and checksums](../scripts/download_minilm.py). The first uncached installation requires access to package and model hosts. A checksum mismatch leaves the original file unchanged. Investigate the file before restoring a trusted copy.

## 3. Start each service in a separate window

In **PowerShell A**, from the project root, run

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-backend.ps1
```

After the startup message, open **PowerShell B** at the same root and run

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-frontend.ps1
```

Visit [PageTrace](http://127.0.0.1:8501) and check Dashboard → System status. The [API health endpoint](http://127.0.0.1:8000/health) checks storage. The [overview](http://127.0.0.1:8000/api/v1/workspace/overview) checks the model list. To test actual inference, upload [Juniper.pdf](phase6-qa/Juniper.pdf) in Documents, choose **Upload and index**, then ask **Where is Project Juniper located?** in AI Chat. Follow up with **When did it launch?** Check physical pages 2 and 3. The [API guide](api.md) gives a script for the same exercise. Perform the upload once.

To stop, press Ctrl+C in B and then A. Leave any pre-existing Ollama service running. Start again with step 3. Always start in this project directory so Streamlit reads the checked-in theme and server settings.

## 4. Verification

For a read-only runtime check, keep both services open and use a third PowerShell terminal at the same root.

```powershell
. .\scripts\activate.ps1
python -m scripts.check_interface
```

For regression testing stop the interactive app first and keep Ollama available. Run from the root in a fresh shell.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\verify-phase6.ps1
```

This writes timestamped console and JUnit records in `logs/`. Tests create separate libraries in `.cache/`. Optional flags `-Profile -Benchmarks` run sequential performance tests and the two labelled datasets. New benchmark files stay local by default. See [Phase 6 results](phase-6-results.md) for the measurement procedure.

## Defaults and troubleshooting

| Symptom | What to check |
| --- | --- |
| Port in use | Look for another local instance on 8000, 8501 or 11434. Stop only the instance you own. Do not run native and Compose on the same ports. |
| Model missing or unavailable | Check `ollama list` and compare the tag with [config.toml](../config.toml). Model loading can take several seconds. |
| High memory or slow chat | Use one worker, stay on CPU and avoid simultaneous jobs. Default generation uses 4 threads, a 2,048-token context and zero keep-alive. |
| Index or storage error | Check free space and permissions for `data/`, `.cache/` and `logs/`. Stop duplicate backends before retrying. Back up the entire data directory before recovery. |
| Upload refused | Supply a plain filename, unlocked text-bearing PDF and one file per API request. The UI submits a batch sequentially. Identical bytes count as a duplicate. OCR is external. |
| No answer | Check the selected scope, inspect the retrieved passages and try a question using words in the document. A refusal can occur even with relevant text. |

Default limits per PDF are 20 MiB, 300 pages, 100,000 characters per page, 2 million characters overall and 5,000 chunks. The Streamlit limit is independent of FastAPI. Restart after configuration changes. Changes to chunking do not reprocess old documents.

**Privacy and recovery.** The original PDF, extracted content and conversation records persist locally. Stop services and copy the whole native `data/database/` and `data/chroma/` together to a protected backup location before modifying storage. Treat backups, logs, cache, exports and the browser download folder as sensitive. Do not commit them. There is no built-in user authentication, application-level storage encryption, malware scanning or secure erase. Use trusted PDFs. Bind only to loopback.
