FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    EPSILON_DB=/data/app.db

WORKDIR /srv/app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home --uid 1000 appuser \
    && mkdir /data \
    && chown appuser:appuser /data

COPY --chown=appuser:appuser . .

USER appuser

EXPOSE 8000

# seed.py wipes the DB on every run, so seed only when the DB file is absent
CMD ["sh", "-c", "[ -f \"$EPSILON_DB\" ] || python seed.py --db \"$EPSILON_DB\"; exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
