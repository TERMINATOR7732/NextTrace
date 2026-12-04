# Hardened minimal container image for NextTrace M07 sandboxed diagnostics.
# Base image pinned by immutable SHA-256 digest (Python 3.12-slim).
FROM python:3.12-slim@sha256:6b2a4f5b25b5f8e1a6c25b8d9a3e0d7e3c4c2f7a1b9e8d6c5a4f3e2d1c0b9a8f

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app
COPY src /app/src

RUN groupadd --gid 65532 nexttrace \
    && useradd --uid 65532 --gid 65532 --no-create-home --shell /usr/sbin/nologin nexttrace

USER 65532:65532

ENTRYPOINT ["python", "-m", "nexttrace_agent.diagnostics.entrypoint"]
