# Container image for the Task Management API.
#
# Build:  docker build -t task-api .
# Run:    docker run -d -p 127.0.0.1:8000:8000 -e MAX_TASKS=100 -e LOG_LEVEL=INFO task-api
#
# Supported environment variables (defaults are defined in app/config.py):
#   APP_NAME, APP_VERSION, LOG_LEVEL, MAX_TASKS

# Exact Python and Debian versions are pinned, so every build starts from the
# same base image ("slim" = Debian with only the packages Python needs).
FROM python:3.13.18-slim-trixie

# PYTHONDONTWRITEBYTECODE: do not write .pyc files into the image.
# PYTHONUNBUFFERED: print logs immediately, so `docker logs` shows them at once.
# PIP_NO_CACHE_DIR: do not keep pip's download cache in the image (smaller image).
# PIP_ROOT_USER_ACTION=ignore: packages are installed as root only at build
# time, into the image's own Python under /usr/local (separate from Debian's
# packages), so pip's "running as root" warning does not apply here. The
# application itself runs as a non-root user (see USER below).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

# A dedicated unprivileged user. If an attacker ever took over the application,
# they would not be root inside the container.
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

# Install dependencies BEFORE copying the source code. Docker caches each step;
# as long as requirements.txt is unchanged, this slow step is reused even when
# the application code changes. Only runtime dependencies are installed here.
COPY requirements.txt .
RUN pip install -r requirements.txt

# The code is copied as root and is therefore read-only for the app user.
COPY app/ ./app/

USER app

# Documents the port the application listens on (publishing is done with -p).
EXPOSE 8000

# Docker calls /health regularly and marks the container healthy or unhealthy.
# The slim image has no curl, so Python's standard library is used instead.
# --start-interval: check every 2 s during the start period, so "healthy" is
# reported quickly after start; after that, every 30 s.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

# Exec form (JSON array): uvicorn runs as PID 1 and receives the SIGTERM sent by
# `docker stop` directly, so it can shut down gracefully.
# A single worker is used because tasks and metrics live in this one process.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
