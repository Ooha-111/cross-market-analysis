"""Central configuration. Every value can be overridden with an environment variable."""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value not in (None, "") else default


# --- Database -----------------------------------------------------------------
DB_PATH = Path(_env("DB_PATH", str(ROOT_DIR / "data" / "market.db")))

# --- CoinGecko ----------------------------------------------------------------
COINGECKO_BASE_URL = _env("COINGECKO_BASE_URL", "https://api.coingecko.com/api/v3")
# Optional free "demo" key (https://www.coingecko.com/en/api) – avoids rate limits.
COINGECKO_API_KEY = _env("COINGECKO_API_KEY", "")
VS_CURRENCY = _env("VS_CURRENCY", "usd")
COIN_PAGES = int(_env("COIN_PAGES", "2"))          # 250 coins per page
TOP_N_COINS = int(_env("TOP_N_COINS", "5"))        # coins with 1-year history
HISTORY_DAYS = int(_env("HISTORY_DAYS", "365"))    # free API allows up to 365

# --- Oil ----------------------------------------------------------------------
OIL_CSV_URL = _env(
    "OIL_CSV_URL",
    "https://raw.githubusercontent.com/datasets/oil-prices/main/data/wti-daily.csv",
)
OIL_START = _env("OIL_START", "2020-01-01")
OIL_END = _env("OIL_END", date.today().isoformat())

# --- Stocks -------------------------------------------------------------------
STOCK_TICKERS = [t.strip() for t in _env("STOCK_TICKERS", "^GSPC,^IXIC,^NSEI").split(",") if t.strip()]
STOCK_START = _env("STOCK_START", "2020-01-01")
STOCK_END = _env("STOCK_END", date.today().isoformat())

TICKER_NAMES = {
    "^GSPC": "S&P 500",
    "^IXIC": "NASDAQ Composite",
    "^NSEI": "NIFTY 50",
}

HTTP_TIMEOUT = int(_env("HTTP_TIMEOUT", "30"))
HTTP_RETRIES = int(_env("HTTP_RETRIES", "6"))
