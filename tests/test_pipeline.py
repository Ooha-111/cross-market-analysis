"""Offline tests: transforms, schema/loading and every predefined SQL query."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from cross_market import db, queries as Q, transform


@pytest.fixture()
def conn(tmp_path):
    """A database filled with deterministic synthetic market data."""
    c = db.connect(tmp_path / "test.db")
    db.create_tables(c)
    coins = [
        {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin", "current_price": 60000, "market_cap": 1.2e12,
         "market_cap_rank": 1, "total_volume": 3e10, "circulating_supply": 19.8e6, "total_supply": 21e6,
         "ath": 65000, "atl": 67.8, "last_updated": "2025-09-30T10:00:00.000Z"},
        {"id": "ethereum", "symbol": "eth", "name": "Ethereum", "current_price": 3000, "market_cap": 3.6e11,
         "market_cap_rank": 2, "total_volume": 1.5e10, "circulating_supply": 120e6, "total_supply": 120e6,
         "ath": 4800, "atl": 0.43, "last_updated": "2025-09-29T10:00:00.000Z"},
        {"id": "tether", "symbol": "usdt", "name": "Tether", "current_price": 1, "market_cap": 1.1e11,
         "market_cap_rank": 3, "total_volume": 5e10, "circulating_supply": 1.1e11, "total_supply": 1.1e11,
         "ath": 1.32, "atl": 0.57, "last_updated": "2025-09-28T10:00:00.000Z"},
    ]
    db.upsert_df(c, "cryptocurrencies", transform.transform_coins(coins))

    days = pd.date_range("2024-09-30", "2025-09-30", freq="D")
    rng = np.random.default_rng(0)
    for cid, base in [("bitcoin", 60000), ("ethereum", 3000), ("tether", 1)]:
        prices = [[int(d.timestamp() * 1000), base * (1 + 0.01 * rng.standard_normal())] for d in days]
        db.upsert_df(c, "crypto_prices", transform.transform_coin_history(cid, prices))

    oil_raw = pd.DataFrame({"Date": pd.date_range("2020-01-01", "2025-09-30", freq="B")})
    oil_raw["Price"] = 60 + 10 * np.sin(np.arange(len(oil_raw)) / 50) + rng.standard_normal(len(oil_raw))
    oil_raw.loc[oil_raw["Date"] == "2020-04-20", "Price"] = -37.63
    db.upsert_df(c, "oil_prices", transform.transform_oil(oil_raw, "2020-01-01", "2026-01-31"))

    bdays = pd.date_range("2020-01-01", "2025-09-30", freq="B")
    frames = []
    for ticker, base in [("^GSPC", 4000), ("^IXIC", 13000), ("^NSEI", 20000)]:
        close = base + np.cumsum(rng.standard_normal(len(bdays)) * 10)
        frames.append(pd.DataFrame({"Date": bdays, "Open": close - 5, "High": close + 20, "Low": close - 20,
                                    "Close": close, "Adj Close": close, "Volume": 1_000_000, "ticker": ticker}))
    db.upsert_df(c, "stock_prices", transform.transform_stocks(pd.concat(frames)))
    c.commit()
    yield c
    c.close()


def test_transform_coins_extracts_date_and_dedupes():
    df = transform.transform_coins([
        {"id": "bitcoin", "symbol": "btc", "name": "Bitcoin", "market_cap": 10.6, "last_updated": "2025-01-02T23:59:00Z"},
        {"id": "bitcoin", "symbol": "btc", "name": "dup"},
    ])
    assert len(df) == 1
    assert df.loc[0, "date"] == "2025-01-02"
    assert df.loc[0, "symbol"] == "BTC"
    assert df.loc[0, "market_cap"] == 11


def test_coin_history_one_row_per_day():
    ms = lambda s: int(pd.Timestamp(s, tz="UTC").timestamp() * 1000)  # noqa: E731
    df = transform.transform_coin_history("bitcoin", [[ms("2025-01-01 00:00"), 1.0], [ms("2025-01-01 12:00"), 2.0],
                                                      [ms("2025-01-02 00:00"), 3.0]])
    assert df["date"].tolist() == ["2025-01-01", "2025-01-02"]
    assert df["price_usd"].tolist() == [2.0, 3.0]


def test_oil_filter_window():
    raw = pd.DataFrame({"Date": ["2019-12-31", "2020-01-02", "2026-02-01"], "Price": [61, 62, 70]})
    df = transform.transform_oil(raw, "2020-01-01", "2026-01-31")
    assert df["date"].tolist() == ["2020-01-02"]


def test_upsert_is_idempotent(conn):
    before = db.table_counts(conn)
    db.upsert_df(conn, "oil_prices", pd.DataFrame({"date": ["2020-01-02"], "price_usd": [1.0]}))
    assert db.table_counts(conn)["oil_prices"] == before["oil_prices"]


@pytest.mark.parametrize("query", Q.QUERIES, ids=lambda q: q.title[:50])
def test_predefined_queries_run(conn, query):
    params = {"ticker": "^GSPC"} if query.params else None
    df = db.read_sql(conn, query.sql, params)
    assert not df.empty, query.title


def test_correlation_query_in_range(conn):
    q = next(q for q in Q.QUERIES if q.title.startswith("Correlate Bitcoin"))
    r = db.read_sql(conn, q.sql).loc[0, "correlation"]
    assert -1 <= r <= 1 and not math.isnan(r)


def test_top3_and_covid_queries(conn):
    top3 = db.read_sql(conn, Q.QUERIES[0].sql)
    assert top3["name"].tolist() == ["Bitcoin", "Ethereum", "Tether"]
    low = next(q for q in Q.QUERIES if q.title.startswith("Lowest oil"))
    assert db.read_sql(conn, low.sql).loc[0, "lowest_price"] == pytest.approx(-37.63)


@pytest.mark.parametrize("sql", [Q.OVERVIEW_AVERAGES, Q.DAILY_SNAPSHOT, Q.NORMALIZED_COMPARISON])
def test_app_queries(conn, sql):
    df = db.read_sql(conn, sql, {"start": "2025-01-01", "end": "2025-09-30"})
    assert not df.empty
