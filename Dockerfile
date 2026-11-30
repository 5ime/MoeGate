# syntax=docker/dockerfile:1

ARG NODE_IMAGE=node:22-alpine
ARG PYTHON_IMAGE=python:3.11-slim

FROM ${NODE_IMAGE} AS frontend
WORKDIR /build/frontend
RUN sed -i 's/dl-cdn.alpinelinux.org/mirrors.aliyun.com/g' /etc/apk/repositories
COPY frontend/package.json frontend/package-lock.json ./
RUN npm config set registry https://registry.npmmirror.com \
    && npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM ${PYTHON_IMAGE} AS runtime
WORKDIR /app

LABEL org.opencontainers.image.title="MoeGate" \
      org.opencontainers.image.description="Lightweight Docker container gateway for CTF labs" \
      org.opencontainers.image.source="https://github.com/5ime/MoeGate" \
      org.opencontainers.image.licenses="GPL-3.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN sed -i 's|deb.debian.org|mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources \
    && sed -i 's|security.debian.org|mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl gosu \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir \
    -i https://mirrors.aliyun.com/pypi/simple/ \
    --trusted-host mirrors.aliyun.com \
    -r requirements.txt

COPY . .
COPY --from=frontend /build/static ./static
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

# Windows 上 core.autocrlf=true 检出会把脚本变成 CRLF，`#!/bin/sh\r` 直接导致容器起不来。
RUN chmod +x /usr/local/bin/docker-entrypoint.sh \
    && sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh \
    && useradd --create-home --shell /usr/sbin/nologin moegate \
    && mkdir -p /data/containers \
    && chown -R moegate:moegate /app /data/containers

EXPOSE 8080

STOPSIGNAL SIGTERM

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8080/healthz || exit 1

ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["gunicorn", "-w", "1", "-k", "gthread", "--threads", "32", "-b", "0.0.0.0:8080", "--timeout", "120", "app:app"]
