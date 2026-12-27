FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    SMARTED_DB=/app/data/smarted.sqlite3

WORKDIR /app

COPY requirements-app.txt ./requirements-app.txt
RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r requirements-app.txt \
    && useradd --create-home --uid 10001 smarted \
    && mkdir -p /app/data \
    && chown -R smarted:smarted /app

COPY --chown=smarted:smarted src ./src

USER smarted

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).read()"

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
