# ==============================================================================
# RepoGPT Backend Dockerfile (Multi-stage, unprivileged user, slim runtime)
# ==============================================================================

# Stage 1: Build virtual environment with uv
FROM python:3.15-slim-bookworm AS builder

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir uv && \
    uv venv /opt/venv && \
    uv pip install --python /opt/venv/bin/python --no-cache -r pyproject.toml -c requirements.txt

# Stage 2: Minimal runtime image
FROM python:3.15-slim-bookworm AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app"

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root user with UID 10001
RUN groupadd -g 10001 app && \
    useradd -u 10001 -g app -s /bin/bash -m app

WORKDIR /app

# Copy virtualenv from builder
COPY --from=builder /opt/venv /opt/venv

# Grammars of the languages RepoGPT understands (PARSER_GRAMMARS in parsing/registry.py). They are
# downloaded here because a production container has a read-only disk.
ENV TREE_SITTER_CACHE_DIR=/opt/grammars
RUN python -c "import tree_sitter_language_pack as t; \
t.configure(t.PackConfig(cache_dir='/opt/grammars')); \
t.download(['python', 'javascript', 'typescript', 'tsx', 'java', 'go', 'c', 'cpp', 'csharp', 'php', 'ruby', 'rust'])" && \
    chmod -R a+rX /opt/grammars

# The word list for counting tokens. Without it here, every new container downloads it while
# starting, and does not start at all when it is offline.
ENV TIKTOKEN_CACHE_DIR=/opt/tiktoken
RUN python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')" && chmod -R a+rX /opt/tiktoken

# Copy application source
COPY --chown=app:app app /app/app

# Shared data and models directories
RUN mkdir -p /data /models && chown -R app:app /data /models /app

USER app:app

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request, sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/api/v1/health/live').getcode() == 200 else 1)" || exit 1

# Keep idle connections longer than Caddy does (2 minutes). Otherwise Caddy sometimes sends a request
# on a connection that is just being closed here, and the user sees an error.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${API_WORKERS:-1} --proxy-headers --forwarded-allow-ips='*' --timeout-keep-alive 130"]
