# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "textual",
#     "yfinance",
#     "plotext<6",
#     "pandas",
#     "textual-serve",
# ]
# ///


import io
import contextlib
import yfinance as yf
import plotext as plt
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Header, Footer, Input, DataTable, Static
from textual import work

DEFAULT_WATCHLIST = ["AAPL", "MSFT", "NVDA", "SPY", "QQQ", "BTC-USD", "^TNX"]


class BloombergTerminal(App):
    """A DIY Bloomberg-style investing terminal."""

    CSS = """
    Screen {
        background: #0b0e11;
        color: #ff9900;
    }
    Header {
        background: #1a1f26;
        color: #ff9900;
        text-style: bold;
    }
    #command-bar {
        dock: top;
        margin: 0 1;
        border: tall #ff9900;
        background: #12161c;
        color: #ffffff;
    }
    #main-grid {
        height: 1fr;
        margin: 0 1;
    }
    #watchlist-pane {
        width: 38%;
        border: solid #333c48;
        background: #0f1318;
        padding: 0 1;
    }
    #right-pane {
        width: 62%;
        margin-left: 1;
    }
    #chart-pane {
        height: 60%;
        border: solid #333c48;
        background: #0f1318;
        padding: 1;
    }
    #news-pane {
        height: 40%;
        border: solid #333c48;
        background: #0f1318;
        padding: 1;
        margin-top: 1;
        overflow-y: auto;
    }
    .pane-title {
        color: #00d4ff;
        text-style: bold;
        margin-bottom: 1;
    }
    """

    BINDINGS = [
        ("q", "quit", "Quit"),
        ("r", "refresh_all", "Refresh Watchlist"),
        ("/", "focus_command", "Command Bar"),
    ]

    def __init__(self):
        super().__init__()
        self.watchlist = list(DEFAULT_WATCHLIST)
        self.active_ticker = "AAPL"

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Input(
            placeholder="Command: e.g., NVDA (load), ADD TSLA (add to watchlist), REM SPY (remove)",
            id="command-bar",
        )
        with Horizontal(id="main-grid"):
            with Vertical(id="watchlist-pane"):
                yield Static("WATCHLIST (Click row or type ticker)", classes="pane-title")
                yield DataTable(id="watchlist-table", cursor_type="row")
            with Vertical(id="right-pane"):
                with Vertical(id="chart-pane"):
                    yield Static("PRICE CHART (6M)", id="chart-title", classes="pane-title")
                    yield Static("Loading chart...", id="chart-canvas")
                with Vertical(id="news-pane"):
                    yield Static("KEY STATS & HEADLINES", id="news-title", classes="pane-title")
                    yield Static("Loading data...", id="news-content")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#watchlist-table", DataTable)
        table.add_columns("Ticker", "Last", "Chg %")
        self.load_watchlist()
        self.load_ticker_details(self.active_ticker)

    def action_focus_command(self) -> None:
        self.query_one("#command-bar", Input).focus()

    def action_refresh_all(self) -> None:
        self.load_watchlist()
        self.load_ticker_details(self.active_ticker)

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
            self.load_ticker_details(symbol)
        elif cmd == "REM" and len(parts) > 1:
            symbol = parts[1]
            if symbol in self.watchlist:
                self.watchlist.remove(symbol)
                self.load_watchlist()
        else:
            # Treat bare symbol (or "AAPL GP") as loading that ticker
            self.active_ticker = cmd
            self.load_ticker_details(cmd)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        table = self.query_one("#watchlist-table", DataTable)
        row_data = table.get_row(event.row_key)
        if row_data:
            self.active_ticker = str(row_data[0])
            self.load_ticker_details(self.active_ticker)

    @work(thread=True)
    def load_watchlist(self) -> None:
        rows = []
        for symbol in self.watchlist:
            try:
                hist = yf.Ticker(symbol).history(period="5d")
                if len(hist) >= 2:
                    prev_close = hist["Close"].iloc[-2]
                    last_close = hist["Close"].iloc[-1]
                    pct = ((last_close - prev_close) / prev_close) * 100
                    color = "green" if pct >= 0 else "red"
                    rows.append((
                        symbol,
                        f"${last_close:,.2f}",
                        f"[{color}]{pct:+.2f}%[/{color}]",
                    ))
                elif len(hist) == 1:
                    last_close = hist["Close"].iloc[-1]
                    rows.append((symbol, f"${last_close:,.2f}", "0.00%"))
                else:
                    rows.append((symbol, "N/A", "N/A"))
            except Exception:
                rows.append((symbol, "ERR", "ERR"))

        self.call_from_thread(self._update_watchlist_ui, rows)

    def _update_watchlist_ui(self, rows: list) -> None:
        table = self.query_one("#watchlist-table", DataTable)
        table.clear()
        for row in rows:
            table.add_row(*row)

    @work(thread=True)
    def load_ticker_details(self, symbol: str) -> None:
        try:
            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="6mo")
            info = ticker.info or {}
            news = ticker.news or []

            # Render ASCII/Unicode chart with plotext
            chart_text = "No historical price data available."
            if not hist.empty:
                dates = [d.strftime("%m/%d") for d in hist.index]
                closes = hist["Close"].tolist()

                plt.clear_figure()
                plt.theme("dark")
                plt.plotsize(68, 16)
                plt.plot(closes, marker="braille", color="orange")
                step = max(1, len(dates) // 6)
                plt.xticks(list(range(0, len(dates), step)), dates[::step])
                plt.title(f"{symbol} - 6 Month Close")

                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    plt.show()
                chart_text = plt.uncolorize(buf.getvalue())

            # Format fundamentals & headlines
            name = info.get("shortName", symbol)
            sector = info.get("sector", "N/A")
            mkt_cap = info.get("marketCap")
            pe = info.get("trailingPE")
            cap_str = f"${mkt_cap / 1e9:,.1f}B" if mkt_cap else "N/A"
            pe_str = f"{pe:.2f}" if isinstance(pe, (int, float)) else "N/A"

            lines = [
                f"[bold #ff9900]{name} ({symbol})[/] | Sector: {sector} | Mkt Cap: {cap_str} | P/E: {pe_str}",
                "-" * 72,
            ]

            for item in news[:4]:
                content = item.get("content", item)
                title = content.get("title", "Headline unavailable")
                lines.append(f"• {title}")

            details_text = "\n".join(lines)
        except Exception as exc:
            chart_text = f"Error loading chart for {symbol}: {exc}"
            details_text = "Check ticker symbol and try again."

        self.call_from_thread(self._update_details_ui, symbol, chart_text, details_text)

    def _update_details_ui(self, symbol: str, chart_text: str, details_text: str) -> None:
        self.query_one("#chart-title", Static).update(f"PRICE CHART — {symbol} (6M)")
        self.query_one("#chart-canvas", Static).update(chart_text)
        self.query_one("#news-title", Static).update(f"SNAPSHOT & NEWS — {symbol}")
        self.query_one("#news-content", Static).update(details_text)


if __name__ == "__main__":
    BloombergTerminal().run()
