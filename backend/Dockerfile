# Build context: the repo root (needs config/ and backend/).
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.lock backend/pyproject.toml backend/
RUN pip install -r backend/requirements.lock
COPY backend/ backend/
COPY config/ config/
RUN pip install --no-deps -e backend
RUN useradd -u 1000 -m roboforge && mkdir /models && chown roboforge /models   # embedding model cache (volume)
USER roboforge
ENV ROBOFORGE_CONFIG_DIR=/app/config

FROM base AS api
WORKDIR /app/backend
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn roboforge.main:app --host 0.0.0.0 --port 8000"]

FROM base AS test
USER root
COPY backend/requirements-dev.lock backend/
RUN pip install -r backend/requirements-dev.lock
USER roboforge
WORKDIR /repo
