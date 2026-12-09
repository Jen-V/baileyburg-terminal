# Baileyburg Terminal

A lightweight, Bloomberg-inspired financial terminal built in Python using [Textual](https://textualize.io), [yfinance](https://github.com), and [plotext](https://github.com). Designed to run zero-setup via `uv` on your computer or deploy as your own private, browser-based terminal in the cloud.

## Features
* **Bloomberg-Inspired TUI:** High-contrast dark mode with amber and cyan accents, keyboard shortcuts, and mouse support.
* **Interactive Watchlist:** Track stocks, ETFs, crypto, and Treasury yields with live prices and daily percentage changes.
* **Terminal Price Charts:** 6-month historical price charts rendered directly inside the terminal using Braille Unicode graphics.
* **Company Snapshots & News:** Instant market cap, P/E ratio, sector info, and latest headlines for any selected ticker.
* **Zero API Keys Required:** Works immediately out of the box using public market feeds.

## Deploy Your Own Private Web App (Free)
Click the button below to spin up your own independent browser-based instance on Render. Each user runs on their own free cloud container and usage limits:

[![Deploy to Render](https://render.com)](https://render.com)

## Run Locally (macOS / Windows / Linux)
1. Install [uv](https://astral.sh).
2. Run the terminal directly from your command line (dependencies are installed automatically):
   ```bash
   uv run Baileyburg_terminal.py
   ```

## Keyboard Shortcuts & Commands
* **`/`** — Focus the top command bar
* **`TICKER`** (e.g., `NVDA`) — Load chart, stats, and headlines for any symbol
* **`ADD TICKER`** (e.g., `ADD TSLA`) — Add a symbol to your watchlist
* **`REM TICKER`** (e.g., `REM SPY`) — Remove a symbol from your watchlist
* **`r`** — Refresh all watchlist quotes
* **`q`** — Quit the terminal

## Disclaimer
For personal research and informational use only. Market data is provided by public sources and may be delayed. Not financial advice.
