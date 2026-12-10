# elastocard hosted MCP server (Hugging Face Docker Space, or any container host).
# Build context: the folder made by deploy/hf-space/stage.py (package source + this file).
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    PORT=7860 ELASTOCARD_STATS_FILE=/data/elastocard-usage.json \
    ELASTOCARD_TRUSTED_PROXIES=1

# Spaces run the container as uid 1000
RUN useradd -m -u 1000 user && mkdir -p /data && chown user /data
WORKDIR /home/user/app
COPY --chown=user . .
RUN pip install --no-cache-dir ".[hosted]"
USER user

EXPOSE 7860
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7860/healthz', timeout=3)"
CMD ["elastocard-mcp", "--http", "--host", "0.0.0.0", "--port", "7860"]
