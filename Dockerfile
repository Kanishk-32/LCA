# EcoLens engine API in a container.
#
# Two stages: a builder that installs the Python dependencies into a virtual
# environment, and a slim runtime that copies that environment and the source.
# The runtime image runs as an unprivileged user and keeps the data directory on
# a volume so databases survive a restart.
#
#   docker build -t ecolens .
#   docker run --rm -p 8000:8000 -v "$PWD/data/databases:/app/data/databases" ecolens
#
# Python 3.11 matches the interpreter the CI workflow pins.

FROM python:3.11-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Build tools are needed only for wheels without a manylinux build.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install . uvicorn

# Optional error tracking; absent unless the operator installs it.
ARG INSTALL_SENTRY=0
RUN if [ "$INSTALL_SENTRY" = "1" ]; then /opt/venv/bin/pip install sentry-sdk; fi


FROM python:3.11-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ECOLENS_ENV=production \
    ECOLENS_HOSTED_MODE=1 \
    ECOLENS_DATA_DIR=/app/data \
    ECOLENS_LOG_JSON=1 \
    PORT=8000

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 ecolens \
    && useradd --system --uid 10001 --gid ecolens --home-dir /app ecolens

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY api ./api
COPY data ./data
COPY public ./public

# Databases are mounted here; the bundled starter data stays read-only.
RUN mkdir -p /app/data/databases /app/data/packs \
    && chown -R ecolens:ecolens /app

USER ecolens

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT}/api/health" || exit 1

CMD ["sh", "-c", "uvicorn api.index:app --host 0.0.0.0 --port ${PORT} --workers 2 --proxy-headers --forwarded-allow-ips=\"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
