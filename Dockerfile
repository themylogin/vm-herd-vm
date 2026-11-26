FROM python:3.13-slim AS check
COPY --from=ghcr.io/astral-sh/uv:0.9.30 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/venv \
    PATH=/venv/bin:$PATH
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY vm_herd_vm vm_herd_vm
COPY tests tests
CMD ["sh", "-c", "ruff check && ruff format --check && mypy && pytest"]
