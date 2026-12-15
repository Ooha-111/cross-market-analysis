"""ETL pipeline: extract -> transform -> load into SQL.

Usage:
    python -m cross_market.pipeline              # all sources
    python -m cross_market.pipeline --only oil stocks
"""
from __future__ import annotations

import argparse
import logging
import sys
import time

from . import config, db, extract, transform

log = logging.getLogger("cross_market.pipeline")


def load_crypto(conn) -> int:
    source = "coingecko"
    try:
        coins = extract.fetch_coin_markets()
    except Exception as exc:
        log.warning("CoinGecko unavailable (%s); using Yahoo Finance fallback for metadata", exc)
        coins, source = extract.fetch_coin_markets_yahoo(), "yahoo"
    coins_df = transform.transform_coins(coins)
    if coins_df.empty:
        raise RuntimeError("No cryptocurrency metadata could be fetched")
    n_meta = db.upsert_df(conn, "cryptocurrencies", coins_df)
    log.info("cryptocurrencies: %d rows (%s)", n_meta, source)
    db.log_run(conn, f"cryptocurrencies:{source}", n_meta, "ok")

    total = 0
    for i, coin_id in enumerate(transform.top_coin_ids(coins_df, config.TOP_N_COINS)):
        hist = None
        if source == "coingecko":
            try:
                if i:
                    time.sleep(3)  # free-tier friendly
                hist = transform.transform_coin_history(coin_id, extract.fetch_coin_history(coin_id))
            except Exception as exc:
                log.warning("CoinGecko history failed for %s (%s); trying Yahoo", coin_id, exc)
        if hist is None or hist.empty:
            symbol = coins_df.loc[coins_df["id"] == coin_id, "symbol"].iloc[0]
            hist = transform.transform_yahoo_coin_history(coin_id, extract.fetch_coin_history_yahoo(symbol))
        n = db.upsert_df(conn, "crypto_prices", hist)
        log.info("crypto_prices[%s]: %d rows", coin_id, n)
        total += n
    db.log_run(conn, "crypto_prices", total, "ok")
    return n_meta + total


def load_oil(conn) -> int:
    df = transform.transform_oil(extract.fetch_oil_prices(), config.OIL_START, config.OIL_END)
    n = db.upsert_df(conn, "oil_prices", df)
    log.info("oil_prices: %d rows", n)
    db.log_run(conn, "oil_prices", n, "ok")
    return n


def load_stocks(conn) -> int:
    df = transform.transform_stocks(extract.fetch_stock_prices())
    n = db.upsert_df(conn, "stock_prices", df)
    log.info("stock_prices: %d rows", n)
    db.log_run(conn, "stock_prices", n, "ok")
    return n


STEPS = {"crypto": load_crypto, "oil": load_oil, "stocks": load_stocks}


def run(only: list[str] | None = None, db_path=None) -> dict[str, str]:
    results: dict[str, str] = {}
    with db.session(db_path) as conn:
        db.create_tables(conn)
        for name in only or list(STEPS):
            try:
                rows = STEPS[name](conn)
                conn.commit()
                results[name] = f"ok ({rows} rows)"
            except Exception as exc:  # keep going; one failing source must not block others
                conn.rollback()
                log.exception("Step %s failed", name)
                db.log_run(conn, name, 0, "error", str(exc))
                conn.commit()
                results[name] = f"error: {exc}"
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-market ETL")
    parser.add_argument("--only", nargs="+", choices=list(STEPS), help="run only these steps")
    parser.add_argument("--db", help="SQLite database path (default: %(default)s)", default=str(config.DB_PATH))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    results = run(args.only, args.db)
    for step, status in results.items():
        print(f"{step:8s} {status}")
    return 0 if all(s.startswith("ok") for s in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
