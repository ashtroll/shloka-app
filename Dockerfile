# Shloka API + web client. Verses-only by default (SHLOKA_GENERATOR=none); point
# SHLOKA_GENERATOR=openai + SHLOKA_LLM_URL at OUR self-hosted model server for explanations.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.hf

WORKDIR /app
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install -e .

COPY scripts ./scripts
COPY web ./web
COPY data/expansions ./data/expansions
COPY data/supplements ./data/supplements

# Bake the verse data and the embedding index into the image so start-up is fast and offline.
RUN python scripts/build_dataset.py \
 && python -c "from shloka import config; from shloka.data.load import read_jsonl; \
from shloka.search.factory import build_scored_search; \
build_scored_search(read_jsonl(config.PROCESSED_DIR / config.OUTPUT_FILENAME))"

RUN useradd --create-home shloka && chown -R shloka /app
USER shloka

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "shloka.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
