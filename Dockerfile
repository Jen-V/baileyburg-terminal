FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app
COPY Baileyburg_terminal.py .

# Pre-cache dependencies during build so the app boots fast
RUN uv sync --script Baileyburg_terminal.py || true

EXPOSE 8000

# Serve the exact Textual terminal UI over the web
CMD ["uv", "run", "--with", "textual-dev", "--with", "textual-serve", "textual", "serve", "--host", "0.0.0.0", "--port", "8000", "uv run Baileyburg_terminal.py"]
