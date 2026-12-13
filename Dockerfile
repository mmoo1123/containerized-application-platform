# ==========================================
# Stage 1: Builder
# ==========================================

FROM python:3.12-slim AS builder

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

RUN python -m venv $VIRTUAL_ENV

WORKDIR /build

COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt


# ==========================================
# Stage 2: Runtime
# ==========================================

FROM python:3.12-slim AS runtime

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Upgrade Debian security packages
RUN set -eux; \
    apt-get update; \
    apt-get upgrade -y --no-install-recommends; \
    rm -rf /var/lib/apt/lists/*; \
    rm -rf /var/cache/apt/archives/*

# Create non-root application user
RUN groupadd --gid 10001 app && \
    useradd --uid 10001 \
    --gid app \
    --create-home \
    --shell /usr/sbin/nologin \
    app

WORKDIR /app

# Copy dependencies
COPY --from=builder /opt/venv /opt/venv

# Upgrade setuptools in both Python environments
RUN set -eux; \
    /usr/local/bin/python -m pip install \
        --no-cache-dir --upgrade "setuptools>=78.1.1"; \
    /opt/venv/bin/python -m pip install \
        --no-cache-dir --upgrade "setuptools>=78.1.1"

# Copy application
COPY --chown=app:app app/ ./app/
COPY --chown=app:app migrations/ ./migrations/
COPY --chown=app:app alembic.ini .

# Run as non-root
USER 10001:10001

EXPOSE 8000

# Healthcheck
HEALTHCHECK --interval=30s --timeout=5s \
    --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3)"]

# Application startup
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
