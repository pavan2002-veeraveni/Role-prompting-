# syntax=docker/dockerfile:1.7

ARG PYTHON_VERSION=3.11

# -----------------------------------------------------------------------------
# Base stage: shared Python runtime defaults
# -----------------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH="/app" \
    PATH="/opt/venv/bin:${PATH}"

WORKDIR /app

# -----------------------------------------------------------------------------
# Builder stage: compile/install Python dependencies into an isolated venv
# -----------------------------------------------------------------------------
FROM base AS builder

RUN python -m venv /opt/venv
COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

# -----------------------------------------------------------------------------
# Test stage: run pytest / ruff inside the containerized environment
# Build with: docker build --target test ./backend
# -----------------------------------------------------------------------------
FROM base AS test

COPY --from=builder /opt/venv /opt/venv
RUN pip install pytest-cov
COPY alembic.ini pyproject.toml ./
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts
COPY tests ./tests

CMD ["pytest", "-v", "--cov=app", "--cov-report=term-missing"]

# -----------------------------------------------------------------------------
# Runtime stage: minimal, non-root production image
# -----------------------------------------------------------------------------
FROM base AS runtime

RUN groupadd --system --gid 10001 appgroup \
    && useradd --system --uid 10001 --gid appgroup --no-create-home --shell /usr/sbin/nologin appuser

COPY --from=builder /opt/venv /opt/venv
COPY --chown=appuser:appgroup alembic.ini ./
COPY --chown=appuser:appgroup alembic ./alembic
COPY --chown=appuser:appgroup app ./app
COPY --chown=appuser:appgroup entrypoint.sh ./entrypoint.sh

RUN sed -i 's/\r$//' /app/entrypoint.sh && chmod 755 /app/entrypoint.sh

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3).read()" || exit 1

ENTRYPOINT ["/app/entrypoint.sh"]
