FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app
COPY Baileyburg_terminal.py serve.py ./

RUN uv sync --script Baileyburg_terminal.py || true

EXPOSE 8000

CMD ["uv", "run", "--with", "textual-serve", "serve.py"]
