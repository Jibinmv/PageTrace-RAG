# Phase 1 · Local environment

This folder uses 64-bit Python 3.12.8 and its own `.venv`. The only shared
service is the existing Ollama installation on `127.0.0.1:11434`. Its global
settings and existing model files stay under Ollama's control.

## Use the environment

Open a dedicated PowerShell window in the project root. Run these commands
to activate the interpreter and confirm its location.

```powershell
. .\scripts\activate.ps1
python -c "import sys; print(sys.executable)"
```

The path should end with `.venv\Scripts\python.exe`. Activation also directs
temporary files, package caches, and model caches to `.cache\` in this folder.
Close the dedicated shell when finished to discard all session settings.

## Repeat the checks

Leave enough memory for local inference and ensure the existing Ollama service
is running. From the project root run the following command.

```powershell
powershell.exe -NoProfile -File .\scripts\verify.ps1
```

The verification script checks dependency consistency and code style, then runs
the environment tests. It records a timestamped report in `logs\`.

- `tests/environment/test_setup.py` checks interpreter isolation, locked versions,
  imports, SQLite full-text search, and an in-memory Chroma heartbeat.
- `tests/environment/test_models.py` validates the model files and runs two real
  inference checks. It keeps MiniLM loaded while sending a short question to
  the local Ollama API. No document, API key, or internet connection is needed.

The Ollama check limits generation to 16 tokens. With a cold start it requests
immediate unloading and verifies that the model leaves the running list.
The test avoids explicitly unloading a model already in use.

Memory figures are samples of Windows available RAM and process working sets.
The Ollama figure sums the visible Ollama processes. Shared pages can appear
in more than one working set. System availability also depends on other apps.
A short test cannot establish sustained throughput or full application memory use.

## Reproduce setup

The initial install needs access to PyPI and Hugging Face. On this laptop
`llama3.2:1b` is already installed. The setup script does not install Ollama,
pull models into global storage, or start a server.

```powershell
powershell.exe -NoProfile -File .\scripts\setup.ps1
powershell.exe -NoProfile -File .\scripts\verify.ps1
```

- `requirements.txt` combines runtime, frontend, and development requirements.
  `requirements/windows-py312.lock` pins the tested Windows versions.
- `scripts/environment.ps1` defines process-local settings and cache locations.
- `scripts/download_minilm.py` fetches the public tokenizer and the quantized
  AVX2 ONNX model from a pinned [MiniLM revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41).
  It checks both SHA-256 digests and refuses to overwrite an unexpected file.
- `config.toml` holds CPU limits, context size, and model locations. The
  Ollama settings are sent per request. Model downloads, local data, logs,
  caches, and the virtual environment are excluded from Git.

The empty backend, frontend, and data folders are reserved for later phases.
