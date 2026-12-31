FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 ANONYMIZED_TELEMETRY=False \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false TOKENIZERS_PARALLELISM=false \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home folio \
    && mkdir -p .cache/tmp data logs && chown -R folio:folio .cache data logs
COPY requirements/base.txt requirements/frontend.txt requirements/runtime.constraints ./requirements/
RUN python -m pip install --no-cache-dir --only-binary=:all: \
    -r requirements/base.txt -r requirements/frontend.txt -c requirements/runtime.constraints \
    && python -m pip check
COPY scripts/download_minilm.py ./scripts/
RUN python scripts/download_minilm.py

COPY config.toml ./
COPY .streamlit/config.toml ./.streamlit/
COPY backend/ ./backend/
COPY frontend/ ./frontend/
COPY evaluation/reports/ ./evaluation/reports/
USER folio
ENV HOME=/home/folio TMPDIR=/app/.cache/tmp
RUN python -c "from backend.main import app; import streamlit, sqlite3; sqlite3.connect(':memory:').execute('CREATE VIRTUAL TABLE probe USING fts5(text)')"
CMD ["python","-m","uvicorn","backend.main:app","--host","0.0.0.0","--port","8000","--workers","1","--no-access-log"]
