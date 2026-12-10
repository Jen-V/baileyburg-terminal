# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "textual",
#     "yfinance",
#     "plotext<6",
#     "pandas",
# ]
# ///

import io
import time
import contextlib
import yfinance as yf
import plotext as plt
from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Header, Footer, Input, DataTable, Static, Button
from textual import work

DEFAULT_WATCHLIST = ["AAPL", "MSFT", "NVDA", "SPY", "QQQ", "BTC-USD", "^TNX"]
CACHE_TTL_SECONDS = 180

TIMEFRAMES = {
    "1D": ("1d", "5m", "%H:%M"),
    "1W": ("5d", "30m", "%m/%d %H:%M"),
    "1M": ("1mo", "1d", "%m/%d"),
    "6M": ("6mo", "1d", "%m/%d"),
    "1Y": ("1y", "1d", "%m/%y"),
}


class BloombergTerminal(App):
    """Baileyburg Terminal — DIY Bloomberg-style investing terminal."""

    CSS = """
    Screen {
        background: #000000;
        color: #ff9900;
    }
    Header {
        background: #141414;
        color: #ff9900;
        text-style: bold;
    }
    #command-bar {
        dock: top;
        margin: 0 1;
        border: tall #ff9900;
        background: #0a0a0a;
        color: #ffffff;
    }
    #main-grid {
        height: 1fr;
        margin: 0 1;
    }
    #watchlist-pane {
        width: 34%;
        border: solid #2a2a2a;
        background: #000000;
        padding: 0 1;
    }
    #right-pane {
        width: 66%;
        margin-left: 1;
    }
    #chart-pane {
        height: 62%;
        border: solid #2a2a2a;
        background: #000000;
        padding: 0 1;
    }
    #tf-bar {
        height: 1;
        margin-bottom: 1;
    }
    .tf-btn {
        min-width: 5;
        height: 1;
        margin-right: 1;
        border: none;
        background: #1a1a1a;
        color: #cccccc;
    }
    .tf-btn.-active {
        background: #ff9900;
        color: #000000;
        text-style: bold;
    }
    #gp-strip {
        height: 1;
        color: #ffffff;
        margin-bottom: 1;
    }
    #bottom-pane {
        height: 38%;
        border: solid #2a2a2a;
        background: #000000;
        padding: 0 1;
        margin-top: 1;
        overflow-y: auto;
    }
    #bottom-bar {
        height: 1;
        margin-bottom: 1;
    }
    .pane-title {
        color: #ff9900;
        text-style: bold;
    }
    """

    BINDINGS = [
        ("q", "quit", "Quit"),
        ("r", "refresh_all", "Refresh"),
        ("/", "focus_command", "Command"),
        ("1", "set_tf('1D')", "1D"),
        ("2", "set_tf('1W')", "1W"),
        ("3", "set_tf('1M')", "1M"),
        ("4", "set_tf('6M')", "6M"),
        ("5", "set_tf('1Y')", "1Y"),
        ("t", "toggle_bottom_mode", "News/QR Tape"),
    ]

    def __init__(self):
        super().__init__()
        self.watchlist = list(DEFAULT_WATCHLIST)
        self.active_ticker = "AAPL"
        self.timeframe = "6M"
        self.bottom_mode = "NEWS"
        self.cache = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Input(
            placeholder="Command: NVDA (load) | ADD TSLA | REM SPY | 1D / 1W / 1M / 6M / 1Y | QR (tape)",
            id="command-bar",
        )
        with Horizontal(id="main-grid"):
            with Vertical(id="watchlist-pane"):
                yield Static("WATCHLIST (Click or type ticker)", classes="pane-title")
                yield DataTable(id="watchlist-table", cursor_type="row")
            with Vertical(id="right-pane"):
                with Vertical(id="chart-pane"):
                    with Horizontal(id="tf-bar"):
                        yield Static("GP CHART  ", classes="pane-title")
                        for tf in TIMEFRAMES:
                            classes = "tf-btn -active" if tf == self.timeframe else "tf-btn"
                            yield Button(tf, id=f"btn-{tf}", classes=classes)
                    yield Static("Loading quote...", id="gp-strip")
                    yield Static("Loading chart...", id="chart-canvas")
                with Vertical(id="bottom-pane"):
                    with Horizontal(id="bottom-bar"):
                        yield Static("SNAPSHOT & NEWS  ", id="bottom-title", classes="pane-title")
                        yield Button("News [T]", id="btn-mode-news", classes="tf-btn -active")
                        yield Button("QR Tape [T]", id="btn-mode-qr", classes="tf-btn")
                    yield Static("Loading data...", id="bottom-content")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#watchlist-table", DataTable)
        table.add_columns("Ticker", "Last", "Chg %")
        self.load_watchlist()
        self.load_ticker_view(self.active_ticker, self.timeframe)

    def action_focus_command(self) -> None:
        self.query_one("#command-bar", Input).focus()

    def action_refresh_all(self) -> None:
        self.cache.clear()
        self.load_watchlist()
        self.load_ticker_view(self.active_ticker, self.timeframe, force=True)

    def action_set_tf(self, tf: str) -> None:
        if tf in TIMEFRAMES and tf != self.timeframe:
            self.timeframe = tf
            self._sync_tf_buttons()
            self.load_ticker_view(self.active_ticker, self.timeframe)

    def action_toggle_bottom_mode(self) -> None:
        self.bottom_mode = "QR" if self.bottom_mode == "NEWS" else "NEWS"
        self._sync_mode_buttons()
        self.load_ticker_view(self.active_ticker, self.timeframe)

    def _sync_tf_buttons(self) -> None:
        for tf in TIMEFRAMES:
            btn = self.query_one(f"#btn-{tf}", Button)
            if tf == self.timeframe:
                btn.add_class("-active")
            else:
                btn.remove_class("-active")

    def _sync_mode_buttons(self) -> None:
        news_btn = self.query_one("#btn-mode-news", Button)
        qr_btn = self.query_one("#btn-mode-qr", Button)
        if self.bottom_mode == "NEWS":
            news_btn.add_class("-active")
            qr_btn.remove_class("-active")
        else:
            qr_btn.add_class("-active")
            news_btn.remove_class("-active")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id.startswith("btn-") and btn_id[4:] in TIMEFRAMES:
            self.action_set_tf(btn_id[4:])
        elif btn_id == "btn-mode-news":
            self.bottom_mode = "NEWS"
            self._sync_mode_buttons()
            self.load_ticker_view(self.active_ticker, self.timeframe)
        elif btn_id == "btn-mode-qr":
            self.bottom_mode = "QR"
            self._sync_mode_buttons()
            self.load_ticker_view(self.active_ticker, self.timeframe)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        raw = event.value.strip().upper()
        event.input.value = ""
        if not raw:
            return

        parts = raw.split()
        cmd = parts[0]

        if cmd == "ADD" and len(parts) > 1:
            symbol = parts[1]
            if symbol not in self.watchlist:
                self.watchlist.append(symbol)
                self.load_watchlist()
            self.active_ticker = symbol
            self.load_ticker_view(symbol, self.timeframe)
        elif cmd == "REM" and len(parts) > 1:
            symbol = parts[1]
            if symbol in self.watchlist:
                self.watchlist.remove(symbol)
                self.load_watchlist()
        elif cmd in TIMEFRAMES:
            self.action_set_tf(cmd)
        elif cmd in ("QR", "TAPE"):
            self.bottom_mode = "QR"
            self._sync_mode_buttons()
            self.load_ticker_view(self.active_ticker, self.timeframe)
        elif cmd == "NEWS":
            self.bottom_mode = "NEWS"
            self._sync_mode_buttons()
            self.load_ticker_view(self.active_ticker, self.timeframe)
        else:
            self.active_ticker = cmd
            if len(parts) > 1 and parts[1] in TIMEFRAMES:
                self.timeframe = parts[1]
                self._sync_tf_buttons()
            self.load_ticker_view(self.active_ticker, self.timeframe)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        table = self.query_one("#watchlist-table", DataTable)
        row_data = table.get_row(event.row_key)
        if row_data:
            self.active_ticker = str(row_data[0])
            self.load_ticker_view(self.active_ticker, self.timeframe)

    @work(thread=True)
    def load_watchlist(self) -> None:
        rows = []
        try:
            data = yf.download(
                tickers=self.watchlist,
                period="5d",
                group_by="ticker",
                threads=True,
                progress=False,
            )
            for symbol in self.watchlist:
                try:
                    hist = data if len(self.watchlist) == 1 else data[symbol].dropna(subset=["Close"])
                    if len(hist) >= 2:
                        prev_close = float(hist["Close"].iloc[-2])
                        last_close = float(hist["Close"].iloc[-1])
                        pct = ((last_close - prev_close) / prev_close) * 100
                        color = "#00e676" if pct >= 0 else "#ff5252"
                        rows.append((
                            symbol,
                            f"${last_close:,.2f}",
                            f"[{color}]{pct:+.2f}%[/{color}]",
                        ))
                    elif len(hist) == 1:
                        last_close = float(hist["Close"].iloc[-1])
                        rows.append((symbol, f"${last_close:,.2f}", "0.00%"))
                    else:
                        rows.append((symbol, "N/A", "N/A"))
                except Exception:
                    rows.append((symbol, "ERR", "ERR"))
        except Exception:
            rows = [(s, "ERR", "ERR") for s in self.watchlist]

        self.call_from_thread(self._update_watchlist_ui, rows)

