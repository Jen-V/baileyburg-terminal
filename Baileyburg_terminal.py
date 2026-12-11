# /// script
# requires-python = ">=3.11"
# dependencies = ["textual", "yfinance", "plotext<6", "pandas"]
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
    CSS = """
    Screen { background: #000000; color: #ff9900; }
    Header { background: #141414; color: #ff9900; text-style: bold; }
    #command-bar { dock: top; margin: 0 1; border: tall #ff9900; background: #0a0a0a; color: #ffffff; }
    #main-grid { height: 1fr; margin: 0 1; }
    #watchlist-pane { width: 34%; border: solid #2a2a2a; background: #000000; padding: 0 1; }
    #right-pane { width: 66%; margin-left: 1; }
    #chart-pane { height: 62%; border: solid #2a2a2a; background: #000000; padding: 0 1; }
    #tf-bar { height: 1; margin-bottom: 1; }
    .tf-btn { min-width: 5; height: 1; margin-right: 1; border: none; background: #1a1a1a; color: #cccccc; }
    .tf-btn.-active { background: #ff9900; color: #000000; text-style: bold; }
    #gp-strip { height: 1; color: #ffffff; margin-bottom: 1; }
    #bottom-pane { height: 38%; border: solid #2a2a2a; background: #000000; padding: 0 1; margin-top: 1; overflow-y: auto; }
    #bottom-bar { height: 1; margin-bottom: 1; }
    .pane-title { color: #ff9900; text-style: bold; }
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
        ("t", "toggle_bottom_mode", "News/QR"),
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
        yield Input(placeholder="Command: NVDA | ADD TSLA | REM SPY | 1D 1W 1M 6M 1Y | QR | NEWS", id="command-bar")
        with Horizontal(id="main-grid"):
            with Vertical(id="watchlist-pane"):
                yield Static("WATCHLIST (Click or type ticker)", classes="pane-title")
                yield DataTable(id="watchlist-table", cursor_type="row")
            with Vertical(id="right-pane"):
                with Vertical(id="chart-pane"):
                    with Horizontal(id="tf-bar"):
                        yield Static("GP CHART  ", classes="pane-title")
                        for tf in TIMEFRAMES:
                            cls = "tf-btn -active" if tf == self.timeframe else "tf-btn"
                            yield Button(tf, id=f"btn-{tf}", classes=cls)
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
            for key in TIMEFRAMES:
                btn = self.query_one(f"#btn-{key}", Button)
                btn.add_class("-active") if key == tf else btn.remove_class("-active")
            self.load_ticker_view(self.active_ticker, self.timeframe)

    def action_toggle_bottom_mode(self) -> None:
        self.bottom_mode = "QR" if self.bottom_mode == "NEWS" else "NEWS"
        self._sync_mode_buttons()
        self.load_ticker_view(self.active_ticker, self.timeframe)

    def _sync_mode_buttons(self) -> None:
        nb = self.query_one("#btn-mode-news", Button)
        qb = self.query_one("#btn-mode-qr", Button)
        if self.bottom_mode == "NEWS":
            nb.add_class("-active")
            qb.remove_class("-active")
        else:
            qb.add_class("-active")
            nb.remove_class("-active")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid.startswith("btn-") and bid[4:] in TIMEFRAMES:
            self.action_set_tf(bid[4:])
        elif bid == "btn-mode-news":
            self.bottom_mode = "NEWS"
            self._sync_mode_buttons()
            self.load_ticker_view(self.active_ticker, self.timeframe)
        elif bid == "btn-mode-qr":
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
            sym = parts[1]
            if sym not in self.watchlist:
                self.watchlist.append(sym)
                self.load_watchlist()
            self.active_ticker = sym
            self.load_ticker_view(sym, self.timeframe)
        elif cmd == "REM" and len(parts) > 1:
            sym = parts[1]
            if sym in self.watchlist:
                self.watchlist.remove(sym)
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
                self.action_set_tf(parts[1])
            else:
                self.load_ticker_view(self.active_ticker, self.timeframe)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        row = self.query_one("#watchlist-table", DataTable).get_row(event.row_key)
        if row:
            self.active_ticker = str(row[0])
            self.load_ticker_view(self.active_ticker, self.timeframe)

    @work(thread=True)
    def load_watchlist(self) -> None:
        rows = []
        try:
            data = yf.download(tickers=self.watchlist, period="5d", group_by="ticker", threads=True, progress=False)
            for sym in self.watchlist:
                try:
                    hist = data if len(self.watchlist) == 1 else data[sym].dropna(subset=["Close"])
                    if len(hist) >= 2:
                        prev_c, last_c = float(hist["Close"].iloc[-2]), float(hist["Close"].iloc[-1])
                        pct = ((last_c - prev_c) / prev_c) * 100
                        col = "#00e676" if pct >= 0 else "#ff5252"
                        rows.append((sym, f"${last_c:,.2f}", f"[{col}]{pct:+.2f}%[/{col}]"))
                    elif len(hist) == 1:
                        rows.append((sym, f"${float(hist['Close'].iloc[-1]):,.2f}", "0.00%"))
                    else:
                        rows.append((sym, "N/A", "N/A"))
                except Exception:
                    rows.append((sym, "ERR", "ERR"))
        except Exception:
            rows = [(s, "ERR", "ERR") for s in self.watchlist]
        self.call_from_thread(self._update_watchlist_ui, rows)

    def _update_watchlist_ui(self, rows: list) -> None:
        table = self.query_one("#watchlist-table", DataTable)
        table.clear()
        for r in rows:
            table.add_row(*r)

        @work(thread=True, exclusive=True)
    def load_ticker_view(self, sym: str, tf: str, force: bool = False) -> None:
        key = f"{sym}:{tf}:{self.bottom_mode}"
        now = time.time()
        if not force and key in self.cache and now - self.cache[key][0] < CACHE_TTL_SECONDS:
            _, strip_m, chart_r, bottom_out = self.cache[key]
            self.call_from_thread(self._update_view_ui, sym, strip_m, chart_r, bottom_out)
            return

        self.call_from_thread(self._set_loading, sym, tf)
        try:
            period, interval, dfmt = TIMEFRAMES[tf]
            tkr = yf.Ticker(sym)

            # 1. Fetch & render the chart FIRST so the screen updates immediately
            hist = tkr.history(period=period, interval=interval)
            if hist.empty:
                strip_m = f"[bold #ff5252]{sym}[/] — No data for {tf}"
                chart_r = Text("No historical price data available.")
            else:
                closes = [float(x) for x in hist["Close"].tolist()]
                highs = [float(x) for x in hist["High"].tolist()]
                lows = [float(x) for x in hist["Low"].tolist()]
                dates = [d.strftime(dfmt) for d in hist.index]
                first_p, last_p = closes[0], closes[-1]
                chg = last_p - first_p
                pct = (chg / first_p * 100) if first_p else 0.0
                ccol = "#00e676" if chg >= 0 else "#ff5252"
                strip_m = (
                    f"[bold #00d4ff]{sym}[/]  [bold #ffffff]${last_p:,.2f}[/]  "
                    f"[bold {ccol}]{chg:+.2f} ({pct:+.2f}%)[/]  |  "
                    f"[#888888]{tf} Hi:[/] [#ffffff]${max(highs):,.2f}[/]  "
                    f"[#888888]Lo:[/] [#ffffff]${min(lows):,.2f}[/]"
                )
                # Dynamically match chart width/height to the pane & use 'braille' for a thin, sharp line
                pane = self.query_one("#chart-pane")
                w = max(50, pane.size.width - 4)
                h = max(12, pane.size.height - 4)

                plt.clf()
                plt.canvas_color((0, 0, 0))
                plt.axes_color((0, 0, 0))
                plt.ticks_color((170, 170, 170))
                plt.plotsize(w, h)
                plt.plot(closes, marker="braille", color=(255, 255, 255), yside="right")
                step = max(1, len(dates) // 6)
                plt.xticks(list(range(0, len(dates), step)), dates[::step])
                plt.grid(False, False)
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    plt.show()
                chart_r = Text.from_ansi(buf.getvalue())

            # Push the chart to the screen right away before fetching slow news/info!
            self.call_from_thread(self._update_chart_only, strip_m, chart_r)

            # 2. Fetch ONLY the active bottom tab (News OR QR Tape, never both at once)
            if self.bottom_mode == "NEWS":
                fast = getattr(tkr, "fast_info", {}) or {}
                mkt_cap = fast.get("market_cap")
                cap_s = f"${mkt_cap / 1e9:,.1f}B" if mkt_cap else "N/A"
                news = tkr.news or []
                n_lines = [
                    f"[bold #ff9900]{sym}[/] | Mkt Cap: {cap_s} | Currency: {fast.get('currency', 'USD')}",
                    "[#333333]" + ("─" * 76) + "[/]",
                ]
                for item in news[:5]:
                    c = item.get("content", item)
                    n_lines.append(f"[#ff9900]•[/] {c.get('title', 'Headline unavailable')}")
                bottom_out = "\n".join(n_lines)
            else:
                intra = tkr.history(period="1d", interval="1m")
                q_lines = [
                    f"[bold #ff9900]QR — 1-MINUTE INTRADAY TAPE ({sym})[/]   [#888888]Time       Last         Chg        Volume[/]",
                    "[#333333]" + ("─" * 76) + "[/]",
                ]
                if intra.empty:
                    q_lines.append("Intraday 1-minute tape unavailable for this symbol.")
                else:
                    prev_p = None
                    t_rows = []
                    for idx, row in intra.tail(14).iterrows():
                        px, vol = float(row["Close"]), int(row["Volume"])
                        diff = 0.0 if prev_p is None else px - prev_p
                        col = "#ffffff" if prev_p is None or diff == 0 else ("#00e676" if diff > 0 else "#ff5252")
                        prev_p = px
                        t_rows.append(f"[#aaaaaa]{idx.strftime('%H:%M:%S')}[/]   [{col}]${px:>9,.2f}   {diff:+6.2f}[/]   [#00d4ff]{vol:>10,}[/]")
                    q_lines.extend(reversed(t_rows))
                bottom_out = "\n".join(q_lines)

            self.cache[key] = (now, strip_m, chart_r, bottom_out)
            self.call_from_thread(self._update_view_ui, sym, strip_m, chart_r, bottom_out)
        except Exception as exc:
            self.call_from_thread(
                self._update_view_ui,
                sym,
                f"[bold #ff5252]{sym}[/] — Error",
                Text(f"Error loading {sym}: {exc}"),
                "Check ticker symbol and try again.",
            )

    def _update_chart_only(self, strip_m: str, chart_r) -> None:
        self.query_one("#gp-strip", Static).update(strip_m)
        self.query_one("#chart-canvas", Static).update(chart_r)

    def _set_loading(self, sym: str, tf: str) -> None:
        self.query_one("#gp-strip", Static).update(f"[bold #00d4ff]{sym}[/]  [#888888]Loading {tf} market data...[/]")

    def _update_view_ui(self, sym: str, strip_m: str, chart_r, bottom_out: str) -> None:
        self.query_one("#gp-strip", Static).update(strip_m)
        self.query_one("#chart-canvas", Static).update(chart_r)
        title = f"SNAPSHOT & NEWS — {sym}  " if self.bottom_mode == "NEWS" else f"QUOTE RECAP (QR) — {sym}  "
        self.query_one("#bottom-title", Static).update(title)
        self.query_one("#bottom-content", Static).update(bottom_out)


if __name__ == "__main__":
    BloombergTerminal().run()
