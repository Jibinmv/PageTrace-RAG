# Optional Docker Compose deployment

**Status** — the Compose configuration passed schema validation. A Docker engine and CLI were unavailable on the development laptop. Image builds, Linux package availability, network sharing, volume permissions and runtime performance remain unverified. Prefer [native Windows](installation.md) on an 8 GB machine.

## Design

Use Docker Compose v2 with Linux x86-64 containers and an AVX2-capable CPU. The [Dockerfile](../Dockerfile) builds one Python 3.12 image for FastAPI and Streamlit. Direct application versions are [constrained](../requirements/runtime.constraints) to the native versions. Transitive Linux dependencies are resolved at build time. The build retrieves the pinned MiniLM artifacts, checks their hashes and checks SQLite FTS5. The build context excludes private data and the Windows environment.

The [Compose file](../compose.yaml) gives the API and UI the Ollama service's [network namespace](https://docs.docker.com/reference/compose-file/services/#network_mode). This preserves the existing loopback URLs inside all three containers. Only 8000 and 8501 are published on the host's 127.0.0.1. The container model store is separate from native Ollama. [Health dependencies](https://docs.docker.com/compose/how-tos/startup-order/) gate startup. A healthy Ollama endpoint does not mean the model has been pulled.

## Run from PowerShell

Stop the native API and UI first. Use a local Docker engine and the repository root. The first build and model pull need internet access. The image tags are mutable. Record image digests before distributing a tested build.

```powershell
docker version
docker compose version
docker compose config --quiet
docker compose build api
docker compose up -d --wait ollama
docker compose exec ollama ollama pull llama3.2:1b
docker compose exec ollama ollama list
docker compose up -d --no-build --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/api/v1/workspace/overview
```

Open [PageTrace](http://127.0.0.1:8501). Use the [two-turn API example](api.md) with the synthetic PDF as an inference check. Confirm pages 2 and 3, restart the stack and check the document and thread remain. Treat the deployment as experimental until that passes on your machine.

```powershell
docker compose logs --tail 60 api ui ollama
docker compose down
```

## Storage and recovery

| Host directory | Container path | Purpose |
| --- | --- | --- |
| `data/docker/library/` | `/app/data` | SQLite and Chroma for this stack |
| `logs/docker/` | `/app/logs` | Backend logs |
| `data/docker/ollama/` | `/root/.ollama` | Ollama files including private local keys and models |

Bind mounts remain after shutdown. Back up these folders only while stopped. Do not point a container at the running Windows library. Docker manages its own images, layers and temporary volumes. The container UI ships the two archived Phase 6 benchmarks only. Rebuild the app after runtime code or settings changes.

If startup fails, inspect service logs and available memory. The API process runs as UID 10001. Its library and log directories must be writable by this user. On Linux, provision ownership for these two directories before starting. Avoid broad permission changes. If a package lacks a compatible wheel, inspect the build failure before adjusting the Linux constraints. If the namespace owner changes, bring down and recreate the stack together.
