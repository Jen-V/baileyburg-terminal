import os
from textual_serve.server import Server

public_url = os.environ.get("RENDER_EXTERNAL_URL", "").strip()
if public_url.startswith("http://"):
    public_url = "https://" + public_url[len("http://"):]

server = Server(
    command="uv run Baileyburg_terminal.py",
    host="0.0.0.0",
    port=int(os.environ.get("PORT", 8000)),
    title="Baileyburg Terminal",
    public_url=public_url or None,
)
server.serve()
