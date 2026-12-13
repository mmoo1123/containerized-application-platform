
# ==========================================
# Stage 1: Builder
# ==========================================

FROM docker.arvancloud.ir/python:3.12-slim AS builder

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

FROM docker.arvancloud.ir/python:3.12-slim AS runtime

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Create non-root application user
RUN groupadd --gid 10001 app && \
    useradd --uid 10001 \
    --gid app \
    --create-home \
    --shell /usr/sbin/nologin \
    app

WORKDIR /app

# Copy dependencies from builder
COPY --from=builder /opt/venv /opt/venv

# Copy application source
COPY --chown=app:app app/ ./app/

# Copy database migrations
COPY --chown=app:app migrations/ ./migrations/

COPY --chown=app:app alembic.ini .

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s \
    --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
