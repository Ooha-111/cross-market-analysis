"""Extract layer: CoinGecko (crypto), GitHub dataset (WTI oil) and Yahoo Finance (indices)."""
from __future__ import annotations

import io
import logging
import time
from typing import Any

import pandas as pd
import requests

from . import config

log = logging.getLogger(__name__)

_session = requests.Session()
_session.headers.update({"User-Agent": "cross-market-analysis/1.0", "Accept": "application/json"})


def _get(url: str, params: dict | None = None, headers: dict | None = None,
         attempts: int | None = None) -> requests.Response:
    """GET with exponential backoff on 429 / 5xx / network errors."""
    delay = 5.0
    last_exc: Exception | None = None
    attempts = attempts or config.HTTP_RETRIES
    for attempt in range(1, attempts + 1):
        try:
            resp = _session.get(url, params=params, headers=headers, timeout=config.HTTP_TIMEOUT)
            if resp.status_code == 429 or resp.status_code >= 500:
                retry_after = resp.headers.get("Retry-After")
                wait = float(retry_after) if retry_after and retry_after.isdigit() else delay
                log.warning("HTTP %s from %s (attempt %d) – sleeping %.0fs", resp.status_code, url, attempt, wait)
                time.sleep(min(wait, 90))
                delay *= 2
                continue
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:  # network error
            last_exc = exc
            log.warning("Request error %s (attempt %d): %s", url, attempt, exc)
            time.sleep(delay)
            delay *= 2
    raise RuntimeError(f"Failed to fetch {url} after {attempts} attempts") from last_exc


# --------------------------------------------------------------------------- crypto
def _cg_headers() -> dict:
    return {"x-cg-demo-api-key": config.COINGECKO_API_KEY} if config.COINGECKO_API_KEY else {}


def fetch_coin_markets(pages: int | None = None, vs_currency: str | None = None) -> list[dict[str, Any]]:
    """Paginate /coins/markets (250 coins per page)."""
    pages = pages or config.COIN_PAGES
    vs = vs_currency or config.VS_CURRENCY
    coins: list[dict[str, Any]] = []
    for page in range(1, pages + 1):
        resp = _get(
            f"{config.COINGECKO_BASE_URL}/coins/markets",
            params={
                "vs_currency": vs,
                "order": "market_cap_desc",
                "per_page": 250,
                "page": page,
                "sparkline": "false",
            },
            headers=_cg_headers(),
        )
        batch = resp.json()
        if not batch:
            break
        coins.extend(batch)
        log.info("CoinGecko markets page %d: %d coins", page, len(batch))
        if len(batch) < 250:
            break
        time.sleep(2.5)  # be polite to the free tier
    return coins


def fetch_coin_history(coin_id: str, days: int | None = None, vs_currency: str | None = None) -> list[list[float]]:
    """Return [[timestamp_ms, price], ...] from /coins/{id}/market_chart."""
    resp = _get(
        f"{config.COINGECKO_BASE_URL}/coins/{coin_id}/market_chart",
        params={"vs_currency": vs_currency or config.VS_CURRENCY, "days": days or config.HISTORY_DAYS, "interval": "daily"},
        headers=_cg_headers(),
        attempts=3,  # a Yahoo Finance fallback exists, so fail fast
    )
    return resp.json().get("prices", [])


def fetch_coin_history_yahoo(symbol: str, days: int | None = None) -> pd.DataFrame:
    """Fallback crypto history from Yahoo Finance ('BTC' -> 'BTC-USD'). Columns: date, price."""
    import yfinance as yf

    days = days or config.HISTORY_DAYS
    raw = yf.download(f"{symbol.upper()}-USD", period=f"{days + 1}d", interval="1d",
                      progress=False, auto_adjust=False, threads=False)
    if raw is None or raw.empty:
        return pd.DataFrame(columns=["date", "price"])
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    out = raw.reset_index()[["Date", "Close"]].rename(columns={"Date": "date", "Close": "price"})
    return out


# Well-known coins used when CoinGecko is unreachable (id, symbol, name)
FALLBACK_COINS = [
    ("bitcoin", "btc", "Bitcoin"),
    ("ethereum", "eth", "Ethereum"),
    ("tether", "usdt", "Tether"),
    ("ripple", "xrp", "XRP"),
    ("binancecoin", "bnb", "BNB"),
    ("solana", "sol", "Solana"),
    ("usd-coin", "usdc", "USDC"),
    ("dogecoin", "doge", "Dogecoin"),
    ("cardano", "ada", "Cardano"),
    ("tron", "trx", "TRON"),
]


def fetch_coin_markets_yahoo() -> list[dict[str, Any]]:
    """Best-effort CoinGecko-shaped metadata built from Yahoo Finance (USD only)."""
    import yfinance as yf

    coins: list[dict[str, Any]] = []
    for coin_id, symbol, name in FALLBACK_COINS:
        ticker = yf.Ticker(f"{symbol.upper()}-USD")
        try:
            info = ticker.info or {}
            hist = ticker.history(period="max", auto_adjust=False)
        except Exception as exc:  # pragma: no cover - network dependent
            log.warning("Yahoo fallback failed for %s: %s", symbol, exc)
            continue
        if hist is None or hist.empty:
            continue
        coins.append({
            "id": coin_id,
            "symbol": symbol,
            "name": name,
            "current_price": info.get("regularMarketPrice") or float(hist["Close"].iloc[-1]),
            "market_cap": info.get("marketCap"),
            "market_cap_rank": None,
            "total_volume": info.get("volume24Hr") or info.get("volume"),
            "circulating_supply": info.get("circulatingSupply"),
            "total_supply": info.get("totalSupply") or info.get("circulatingSupply"),
            "ath": float(hist["High"].max()),
            "atl": float(hist["Low"].min()),
            "last_updated": pd.Timestamp(hist.index[-1]).isoformat(),
        })
    coins.sort(key=lambda c: c.get("market_cap") or 0, reverse=True)
    for rank, c in enumerate(coins, start=1):
        c["market_cap_rank"] = rank
    return coins


# --------------------------------------------------------------------------- oil
def fetch_oil_prices(url: str | None = None) -> pd.DataFrame:
    resp = _get(url or config.OIL_CSV_URL)
    return pd.read_csv(io.StringIO(resp.text))


# --------------------------------------------------------------------------- stocks
def fetch_stock_prices(tickers: list[str] | None = None, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    """Daily OHLCV from Yahoo Finance via yfinance. Returns a long dataframe."""
    import yfinance as yf

    tickers = tickers or config.STOCK_TICKERS
    frames = []
    for ticker in tickers:
        raw = yf.download(ticker, start=start or config.STOCK_START, end=end or config.STOCK_END,
                          interval="1d", progress=False, auto_adjust=False, threads=False)
        if raw is None or raw.empty:
            log.warning("No Yahoo data for %s", ticker)
            continue
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        raw = raw.reset_index()
        raw["ticker"] = ticker
        frames.append(raw)
        log.info("Yahoo %s: %d rows", ticker, len(raw))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
