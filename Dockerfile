FROM python:3.13.9-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    SMARTED_DB=/app/data/smarted.sqlite3 \
    SMARTED_RETRIEVAL=bm25

WORKDIR /app

COPY requirements-demo.txt requirements-demo-linux.lock ./
RUN python -m pip install --no-cache-dir -r requirements-demo.txt -c requirements-demo-linux.lock \
    && useradd --create-home --uid 10001 smarted \
    && mkdir -p /app/data \
    && chown -R smarted:smarted /app

COPY --chown=smarted:smarted src/api ./src/api
COPY --chown=smarted:smarted src/rag ./src/rag
COPY --chown=smarted:smarted src/quiz ./src/quiz
COPY --chown=smarted:smarted src/extraction/pdf_source_guard.py ./src/extraction/pdf_source_guard.py

USER smarted

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).read()"

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--limit-concurrency", "32"]
