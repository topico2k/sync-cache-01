#!/usr/bin/env python3
"""Parse ProFinance's server-rendered quotes_iframe HTML into the legacy snapshot schema."""

from html.parser import HTMLParser
from html import unescape
import json
import re
import sys
import os
from decimal import Decimal, InvalidOperation
from pathlib import Path

TICKERS = {
    "brent": "a",
    "wti": "b",
    "Urals_med": "c",
    "TTFUSD1000": "d",
    "gold": "e",
    "MMVBi": "f",
    "RTSTr": "g",
    "DJIA": "h",
    "SPX": "i",
    "!NDX": "j",
    "UKXe": "k",
    "DAXif": "l",
    "PZ1p": "m",
}

class QuoteParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = {}
        self.row = None
        self.cell = None
        self.cell_classes = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "tr":
            ticker = attrs.get("data-ticker")
            self.row = {"ticker": ticker, "price": None, "time": None}
        elif self.row is not None and tag == "td":
            self.cell = []
            self.cell_classes = set(attrs.get("class", "").split())

    def handle_data(self, data):
        if self.row is not None and self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "td" and self.row is not None and self.cell is not None:
            value = unescape("".join(self.cell)).strip()
            if "last" in self.cell_classes:
                self.row["price"] = value
            if "stamp" in self.cell_classes:
                self.row["time"] = value
            self.cell = None
            self.cell_classes = set()
        elif tag == "tr" and self.row is not None:
            ticker = self.row.get("ticker")
            if ticker in TICKERS:
                self.rows[ticker] = self.row
            self.row = None
            self.cell = None

def parse_number(raw, ticker):
    normalized = unescape(raw).replace("\u00a0", "").replace("\u202f", "")
    normalized = re.sub(r"\\s+", "", normalized).replace(",", ".")
    if not re.fullmatch(r"[+-]?\\d+(?:\\.\\d+)?", normalized):
        raise ValueError(f"Invalid price for {ticker}: {raw!r} -> {normalized!r}")
    try:
        return float(Decimal(normalized))
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal for {ticker}: {raw!r}") from exc

def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: parse_quotes.py quotes_iframe.html")
    html = Path(sys.argv[1]).read_text(encoding="utf-8")
    parser = QuoteParser()
    parser.feed(html)
    missing = [ticker for ticker in TICKERS if ticker not in parser.rows]
    if missing:
        raise SystemExit("ERROR: missing tickers: " + ", ".join(missing))
    values = {}
    for ticker, key in TICKERS.items():
        row = parser.rows[ticker]
        if not row["price"]:
            raise SystemExit(f"ERROR: empty price for {ticker}")
        values[key] = parse_number(row["price"], ticker)
    print(json.dumps({"ts": os.environ.get("SNAPSHOT_TIME", "00:00:00"), "d": values}, ensure_ascii=False, separators=(",", ":")))

if __name__ == "__main__":
    main()
