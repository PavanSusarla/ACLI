FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app

RUN groupadd --system --gid 10001 acli \
    && useradd --uid 10001 --gid acli --home-dir /home/acli --create-home --shell /usr/sbin/nologin acli

COPY pyproject.toml uv.lock README.md ./
COPY --chown=acli:acli acli /app/acli
COPY --chown=acli:acli apps /app/apps
COPY alembic.ini /app/alembic.ini
COPY --chown=acli:acli migrations /app/migrations
RUN uv sync --locked --no-dev

USER 10001:10001
WORKDIR /app

CMD ["python", "-m", "apps.workers.main"]
