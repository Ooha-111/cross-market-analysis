"""Transform layer: turn raw API payloads into rows matching the SQL schema."""
from __future__ import annotations

from typing import Any

import pandas as pd

CRYPTO_COLUMNS = [
    "id", "symbol", "name", "current_price", "market_cap", "market_cap_rank",
    "total_volume", "circulating_supply", "total_supply", "ath", "atl", "date",
]
STOCK_COLUMNS = ["date", "open", "high", "low", "close", "volume", "ticker"]


def _to_int(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _to_float(value):
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(f) else f


def transform_coins(coins: list[dict[str, Any]]) -> pd.DataFrame:
    """Keep spec columns; last_updated -> date (date part only)."""
    rows = []
    seen = set()
    for c in coins:
        cid = c.get("id")
        if not cid or cid in seen:
            continue
        seen.add(cid)
        last = c.get("last_updated")
        rows.append({
            "id": cid,
            "symbol": (c.get("symbol") or "").upper()[:10],
            "name": (c.get("name") or "")[:100],
            "current_price": _to_float(c.get("current_price")),
            "market_cap": _to_int(c.get("market_cap")),
            "market_cap_rank": _to_int(c.get("market_cap_rank")),
            "total_volume": _to_int(c.get("total_volume")),
            "circulating_supply": _to_float(c.get("circulating_supply")),
            "total_supply": _to_float(c.get("total_supply")),
            "ath": _to_float(c.get("ath")),
            "atl": _to_float(c.get("atl")),
            "date": pd.to_datetime(last, utc=True).date().isoformat() if last else None,
        })
    return pd.DataFrame(rows, columns=CRYPTO_COLUMNS)


def top_coin_ids(coins_df: pd.DataFrame, n: int) -> list[str]:
    ranked = coins_df.dropna(subset=["market_cap_rank"]).sort_values("market_cap_rank")
    return ranked["id"].head(n).tolist()


def transform_coin_history(coin_id: str, prices: list[list[float]]) -> pd.DataFrame:
    """[[ts_ms, price]] -> one row per calendar day (last observation of the day)."""
    if not prices:
        return pd.DataFrame(columns=["coin_id", "date", "price_usd"])
    df = pd.DataFrame(prices, columns=["ts", "price_usd"])
    df["date"] = pd.to_datetime(df["ts"], unit="ms", utc=True).dt.date.astype(str)
    df = df.dropna(subset=["price_usd"]).groupby("date", as_index=False)["price_usd"].last()
    df["coin_id"] = coin_id
    return df[["coin_id", "date", "price_usd"]]


def transform_yahoo_coin_history(coin_id: str, df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["coin_id", "date", "price_usd"])
    out = pd.DataFrame({
        "coin_id": coin_id,
        "date": pd.to_datetime(df["date"]).dt.date.astype(str),
        "price_usd": pd.to_numeric(df["price"], errors="coerce"),
    }).dropna(subset=["price_usd"])
    return out.drop_duplicates(subset=["coin_id", "date"], keep="last")


def transform_oil(raw: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    df = raw.rename(columns={c: c.strip().lower() for c in raw.columns})
    df = df.rename(columns={"price": "price_usd"})
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["price_usd"] = pd.to_numeric(df["price_usd"], errors="coerce")
    df = df.dropna(subset=["date", "price_usd"])
    df = df[(df["date"] >= pd.Timestamp(start)) & (df["date"] <= pd.Timestamp(end))]
    df["date"] = df["date"].dt.date.astype(str)
    return df.drop_duplicates(subset=["date"], keep="last")[["date", "price_usd"]].reset_index(drop=True)


def transform_stocks(raw: pd.DataFrame) -> pd.DataFrame:
    if raw.empty:
        return pd.DataFrame(columns=STOCK_COLUMNS)
    df = raw.rename(columns={c: str(c).strip().lower() for c in raw.columns})
    df["date"] = pd.to_datetime(df["date"]).dt.date.astype(str)
    for col in ["open", "high", "low", "close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0).round().astype("int64")
    df = df.dropna(subset=["close"])
    return df[STOCK_COLUMNS].drop_duplicates(subset=["ticker", "date"], keep="last").reset_index(drop=True)
