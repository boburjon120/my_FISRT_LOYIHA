# QORBOBO 2027 backend image (used by the `migrate`, `api` and `bot` services).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# DejaVu fonts are required by the Pillow card renderer (Latin + Cyrillic coverage).
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app

RUN useradd --create-home --uid 10001 qorbobo
USER qorbobo

EXPOSE 8000
# Default command runs the API; docker-compose / Railway override it for the bot and migrations.
# PORT is set by hosting platforms such as Railway; HOST=:: enables IPv6 private networking there.
CMD ["sh", "-c", "exec uvicorn app.main:app --host \"${HOST:-0.0.0.0}\" --port \"${PORT:-8000}\" --proxy-headers --forwarded-allow-ips '*'"]
