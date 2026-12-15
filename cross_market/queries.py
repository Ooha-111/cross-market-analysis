"""Predefined analytical SQL queries (SQLite dialect).

Date windows are computed dynamically from the data actually loaded (as the project
spec requires), so the queries stay meaningful whenever the ETL is re-run.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Query:
    category: str
    title: str
    sql: str
    params: tuple[str, ...] = field(default_factory=tuple)  # named parameters the UI must supply


# Latest calendar year present in crypto price history (used for "2025"-style questions).
REF_YEAR = "(SELECT strftime('%Y', MAX(date)) FROM crypto_prices)"

_CORR = """(COUNT(*) * SUM(x * y) - SUM(x) * SUM(y)) /
       (SQRT(COUNT(*) * SUM(x * x) - SUM(x) * SUM(x)) * SQRT(COUNT(*) * SUM(y * y) - SUM(y) * SUM(y)))"""

QUERIES: list[Query] = [
    # ------------------------------------------------------------------ cryptocurrencies
    Query("Cryptocurrencies", "Top 3 cryptocurrencies by market cap", """
SELECT name, symbol, market_cap, market_cap_rank, current_price
FROM cryptocurrencies
ORDER BY market_cap DESC
LIMIT 3;"""),
    Query("Cryptocurrencies", "Coins where circulating supply exceeds 90% of total supply", """
SELECT name, symbol, circulating_supply, total_supply,
       ROUND(100.0 * circulating_supply / total_supply, 2) AS pct_circulating
FROM cryptocurrencies
WHERE total_supply > 0 AND circulating_supply > 0.9 * total_supply
ORDER BY market_cap_rank;"""),
    Query("Cryptocurrencies", "Coins within 10% of their all-time high (ATH)", """
SELECT name, symbol, current_price, ath,
       ROUND(100.0 * (ath - current_price) / ath, 2) AS pct_below_ath
FROM cryptocurrencies
WHERE ath > 0 AND current_price >= 0.9 * ath
ORDER BY pct_below_ath;"""),
    Query("Cryptocurrencies", "Average market cap rank of coins with volume above $1B", """
SELECT COUNT(*) AS coins, ROUND(AVG(market_cap_rank), 2) AS avg_market_cap_rank
FROM cryptocurrencies
WHERE total_volume > 1000000000;"""),
    Query("Cryptocurrencies", "Most recently updated coin", """
SELECT name, symbol, date AS last_updated, market_cap_rank
FROM cryptocurrencies
ORDER BY date DESC, market_cap_rank ASC
LIMIT 1;"""),

    # ------------------------------------------------------------------ crypto_prices
    Query("Crypto Prices", "Highest daily price of Bitcoin in the last 365 days", """
SELECT date, price_usd AS highest_price
FROM crypto_prices
WHERE coin_id = 'bitcoin'
  AND date >= date((SELECT MAX(date) FROM crypto_prices WHERE coin_id = 'bitcoin'), '-365 day')
ORDER BY price_usd DESC
LIMIT 1;"""),
    Query("Crypto Prices", "Average daily price of Ethereum in the past 1 year", """
SELECT ROUND(AVG(price_usd), 2) AS avg_price, MIN(date) AS from_date, MAX(date) AS to_date, COUNT(*) AS days
FROM crypto_prices
WHERE coin_id = 'ethereum'
  AND date >= date((SELECT MAX(date) FROM crypto_prices WHERE coin_id = 'ethereum'), '-365 day');"""),
    Query("Crypto Prices", "Daily price trend of Bitcoin in the latest full month", """
SELECT date, price_usd
FROM crypto_prices
WHERE coin_id = 'bitcoin'
  AND strftime('%Y-%m', date) = (
      SELECT strftime('%Y-%m', date(MAX(date), 'start of month', '-1 month'))
      FROM crypto_prices WHERE coin_id = 'bitcoin')
ORDER BY date;"""),
    Query("Crypto Prices", "Coin with the highest average price over 1 year", """
SELECT c.name, p.coin_id, ROUND(AVG(p.price_usd), 2) AS avg_price
FROM crypto_prices p
JOIN cryptocurrencies c ON c.id = p.coin_id
WHERE p.date >= date((SELECT MAX(date) FROM crypto_prices), '-365 day')
GROUP BY p.coin_id, c.name
ORDER BY avg_price DESC
LIMIT 1;"""),
    Query("Crypto Prices", "% change in Bitcoin's price over the last year", """
WITH btc AS (
    SELECT date, price_usd FROM crypto_prices WHERE coin_id = 'bitcoin'
),
bounds AS (
    SELECT (SELECT price_usd FROM btc ORDER BY date ASC  LIMIT 1) AS start_price,
           (SELECT date      FROM btc ORDER BY date ASC  LIMIT 1) AS start_date,
           (SELECT price_usd FROM btc ORDER BY date DESC LIMIT 1) AS end_price,
           (SELECT date      FROM btc ORDER BY date DESC LIMIT 1) AS end_date
)
SELECT start_date, ROUND(start_price, 2) AS start_price, end_date, ROUND(end_price, 2) AS end_price,
       ROUND(100.0 * (end_price - start_price) / start_price, 2) AS pct_change
FROM bounds;"""),

    # ------------------------------------------------------------------ oil_prices
    Query("Oil Prices", "Highest oil price in the last 5 years", """
SELECT date, price_usd AS highest_price
FROM oil_prices
WHERE date >= date((SELECT MAX(date) FROM oil_prices), '-5 year')
ORDER BY price_usd DESC
LIMIT 1;"""),
    Query("Oil Prices", "Average oil price per year", """
SELECT strftime('%Y', date) AS year, ROUND(AVG(price_usd), 2) AS avg_price, COUNT(*) AS trading_days
FROM oil_prices
GROUP BY year
ORDER BY year;"""),
    Query("Oil Prices", "Oil prices during the COVID crash (March–April 2020)", """
SELECT date, price_usd
FROM oil_prices
WHERE date BETWEEN '2020-03-01' AND '2020-04-30'
ORDER BY date;"""),
    Query("Oil Prices", "Lowest oil price in the last 10 years", """
SELECT date, price_usd AS lowest_price
FROM oil_prices
WHERE date >= date((SELECT MAX(date) FROM oil_prices), '-10 year')
ORDER BY price_usd ASC
LIMIT 1;"""),
    Query("Oil Prices", "Volatility of oil prices (max − min per year)", """
SELECT strftime('%Y', date) AS year,
       MAX(price_usd) AS max_price, MIN(price_usd) AS min_price,
       ROUND(MAX(price_usd) - MIN(price_usd), 2) AS price_range
FROM oil_prices
GROUP BY year
ORDER BY year;"""),

    # ------------------------------------------------------------------ stock_prices
    Query("Stock Prices", "All stock prices for a given ticker", """
SELECT date, open, high, low, close, volume
FROM stock_prices
WHERE ticker = :ticker
ORDER BY date DESC;""", ("ticker",)),
    Query("Stock Prices", "Highest closing price for NASDAQ (^IXIC)", """
SELECT date, close AS highest_close
FROM stock_prices
WHERE ticker = '^IXIC'
ORDER BY close DESC
LIMIT 1;"""),
    Query("Stock Prices", "Top 5 days with highest price difference (high − low) for S&P 500", """
SELECT date, high, low, ROUND(high - low, 2) AS price_diff
FROM stock_prices
WHERE ticker = '^GSPC'
ORDER BY price_diff DESC
LIMIT 5;"""),
    Query("Stock Prices", "Monthly average closing price for each ticker", """
SELECT ticker, strftime('%Y-%m', date) AS month, ROUND(AVG(close), 2) AS avg_close
FROM stock_prices
GROUP BY ticker, month
ORDER BY ticker, month;"""),
    Query("Stock Prices", "Average trading volume of NIFTY (^NSEI) in 2024", """
SELECT ticker, ROUND(AVG(volume), 0) AS avg_volume, COUNT(*) AS trading_days
FROM stock_prices
WHERE ticker = '^NSEI' AND strftime('%Y', date) = '2024'
GROUP BY ticker;"""),

    # ------------------------------------------------------------------ cross-market joins
    Query("Cross-Market Joins", "Bitcoin vs Oil average price (latest year)", f"""
SELECT b.year,
       ROUND(b.avg_btc, 2) AS bitcoin_avg_price,
       ROUND(o.avg_oil, 2) AS oil_avg_price
FROM (SELECT strftime('%Y', date) AS year, AVG(price_usd) AS avg_btc
      FROM crypto_prices WHERE coin_id = 'bitcoin' GROUP BY year) b
JOIN (SELECT strftime('%Y', date) AS year, AVG(price_usd) AS avg_oil
      FROM oil_prices GROUP BY year) o ON o.year = b.year
WHERE b.year = {REF_YEAR};"""),
    Query("Cross-Market Joins", "Does Bitcoin move with the S&P 500? (correlation)", f"""
WITH pairs AS (
    SELECT c.date, c.price_usd AS btc, s.close AS spx,
           c.price_usd / LAG(c.price_usd) OVER (ORDER BY c.date) - 1 AS btc_ret,
           s.close / LAG(s.close) OVER (ORDER BY c.date) - 1 AS spx_ret
    FROM crypto_prices c
    JOIN stock_prices s ON s.date = c.date AND s.ticker = '^GSPC'
    WHERE c.coin_id = 'bitcoin'
),
price_corr AS (SELECT {_CORR} AS r, COUNT(*) AS n FROM (SELECT 1.0 * btc AS x, 1.0 * spx AS y FROM pairs)),
ret_corr   AS (SELECT {_CORR} AS r FROM (SELECT btc_ret AS x, spx_ret AS y FROM pairs WHERE btc_ret IS NOT NULL))
SELECT price_corr.n AS overlapping_days,
       ROUND(price_corr.r, 4) AS price_correlation,
       ROUND(ret_corr.r, 4)   AS daily_return_correlation,
       CASE WHEN ret_corr.r > 0.3 THEN 'moves with S&P 500'
            WHEN ret_corr.r < -0.3 THEN 'moves against S&P 500'
            ELSE 'weak / no relationship' END AS interpretation
FROM price_corr, ret_corr;"""),
    Query("Cross-Market Joins", "Ethereum vs NASDAQ daily prices (latest year)", f"""
SELECT c.date, ROUND(c.price_usd, 2) AS ethereum_price, ROUND(s.close, 2) AS nasdaq_close
FROM crypto_prices c
JOIN stock_prices s ON s.date = c.date AND s.ticker = '^IXIC'
WHERE c.coin_id = 'ethereum' AND strftime('%Y', c.date) = {REF_YEAR}
ORDER BY c.date;"""),
    Query("Cross-Market Joins", "Days when oil spiked (>3%) vs Bitcoin price change", """
WITH oil AS (
    SELECT date, price_usd,
           100.0 * (price_usd / LAG(price_usd) OVER (ORDER BY date) - 1) AS oil_pct
    FROM oil_prices
),
btc AS (
    SELECT date, price_usd,
           100.0 * (price_usd / LAG(price_usd) OVER (ORDER BY date) - 1) AS btc_pct
    FROM crypto_prices WHERE coin_id = 'bitcoin'
)
SELECT o.date, ROUND(o.price_usd, 2) AS oil_price, ROUND(o.oil_pct, 2) AS oil_change_pct,
       ROUND(b.price_usd, 2) AS bitcoin_price, ROUND(b.btc_pct, 2) AS bitcoin_change_pct
FROM oil o
JOIN btc b ON b.date = o.date
WHERE o.oil_pct > 3 AND o.price_usd > 0
ORDER BY o.oil_pct DESC;"""),
    Query("Cross-Market Joins", "Top 3 coins daily price trend vs NIFTY (^NSEI)", """
WITH top3 AS (
    SELECT id FROM cryptocurrencies
    WHERE id IN (SELECT DISTINCT coin_id FROM crypto_prices)
    ORDER BY market_cap_rank LIMIT 3
)
SELECT s.date,
       MAX(CASE WHEN c.coin_id = (SELECT id FROM top3 LIMIT 1 OFFSET 0) THEN c.price_usd END) AS coin_1,
       MAX(CASE WHEN c.coin_id = (SELECT id FROM top3 LIMIT 1 OFFSET 1) THEN c.price_usd END) AS coin_2,
       MAX(CASE WHEN c.coin_id = (SELECT id FROM top3 LIMIT 1 OFFSET 2) THEN c.price_usd END) AS coin_3,
       s.close AS nifty_close,
       (SELECT group_concat(id, ', ') FROM top3) AS coins
FROM stock_prices s
JOIN crypto_prices c ON c.date = s.date AND c.coin_id IN (SELECT id FROM top3)
WHERE s.ticker = '^NSEI'
GROUP BY s.date, s.close
ORDER BY s.date DESC;"""),
    Query("Cross-Market Joins", "S&P 500 vs crude oil on the same dates", """
SELECT s.date, ROUND(s.close, 2) AS sp500_close, ROUND(o.price_usd, 2) AS oil_price
FROM stock_prices s
JOIN oil_prices o ON o.date = s.date
WHERE s.ticker = '^GSPC'
ORDER BY s.date DESC;"""),
    Query("Cross-Market Joins", "Correlate Bitcoin price with crude oil price (same date)", f"""
SELECT COUNT(*) AS overlapping_days, ROUND({_CORR}, 4) AS correlation
FROM (
    SELECT 1.0 * c.price_usd AS x, 1.0 * o.price_usd AS y
    FROM crypto_prices c
    JOIN oil_prices o ON o.date = c.date
    WHERE c.coin_id = 'bitcoin'
);"""),
    Query("Cross-Market Joins", "NASDAQ (^IXIC) vs Ethereum monthly price trends", """
SELECT strftime('%Y-%m', c.date) AS month,
       ROUND(AVG(c.price_usd), 2) AS ethereum_avg,
       ROUND(AVG(s.close), 2) AS nasdaq_avg,
       COUNT(*) AS days
FROM crypto_prices c
JOIN stock_prices s ON s.date = c.date AND s.ticker = '^IXIC'
WHERE c.coin_id = 'ethereum'
GROUP BY month
ORDER BY month;"""),
    Query("Cross-Market Joins", "Top 3 crypto coins joined with stock indices (latest year)", f"""
WITH top3 AS (
    SELECT id, name FROM cryptocurrencies
    WHERE id IN (SELECT DISTINCT coin_id FROM crypto_prices)
    ORDER BY market_cap_rank LIMIT 3
)
SELECT c.date, t.name AS coin, ROUND(c.price_usd, 4) AS coin_price,
       MAX(CASE WHEN s.ticker = '^GSPC' THEN s.close END) AS sp500,
       MAX(CASE WHEN s.ticker = '^IXIC' THEN s.close END) AS nasdaq,
       MAX(CASE WHEN s.ticker = '^NSEI' THEN s.close END) AS nifty
FROM crypto_prices c
JOIN top3 t ON t.id = c.coin_id
JOIN stock_prices s ON s.date = c.date
WHERE strftime('%Y', c.date) = {REF_YEAR}
GROUP BY c.date, t.name, c.price_usd
ORDER BY c.date DESC, t.name;"""),
    Query("Cross-Market Joins", "Multi-join: stocks, oil and Bitcoin daily comparison", """
SELECT d.date,
       ROUND(b.price_usd, 2) AS bitcoin,
       ROUND(o.price_usd, 2) AS oil,
       ROUND(MAX(CASE WHEN s.ticker = '^GSPC' THEN s.close END), 2) AS sp500,
       ROUND(MAX(CASE WHEN s.ticker = '^IXIC' THEN s.close END), 2) AS nasdaq,
       ROUND(MAX(CASE WHEN s.ticker = '^NSEI' THEN s.close END), 2) AS nifty
FROM (SELECT DISTINCT date FROM crypto_prices WHERE coin_id = 'bitcoin') d
JOIN crypto_prices b ON b.date = d.date AND b.coin_id = 'bitcoin'
JOIN oil_prices o    ON o.date = d.date
JOIN stock_prices s  ON s.date = d.date
GROUP BY d.date, b.price_usd, o.price_usd
ORDER BY d.date DESC;"""),
]


def by_category() -> dict[str, list[Query]]:
    out: dict[str, list[Query]] = {}
    for q in QUERIES:
        out.setdefault(q.category, []).append(q)
    return out


# ------------------------------------------------------------------ app page queries
OVERVIEW_AVERAGES = """
SELECT
    (SELECT AVG(price_usd) FROM crypto_prices WHERE coin_id = 'bitcoin' AND date BETWEEN :start AND :end) AS bitcoin_avg,
    (SELECT AVG(price_usd) FROM oil_prices   WHERE date BETWEEN :start AND :end)                        AS oil_avg,
    (SELECT AVG(close)     FROM stock_prices WHERE ticker = '^GSPC' AND date BETWEEN :start AND :end)   AS sp500_avg,
    (SELECT AVG(close)     FROM stock_prices WHERE ticker = '^IXIC' AND date BETWEEN :start AND :end)   AS nasdaq_avg,
    (SELECT AVG(close)     FROM stock_prices WHERE ticker = '^NSEI' AND date BETWEEN :start AND :end)   AS nifty_avg;
"""

DAILY_SNAPSHOT = """
SELECT b.date,
       ROUND(b.price_usd, 2) AS bitcoin_price,
       ROUND(o.price_usd, 2) AS oil_price,
       ROUND(sp.close, 2)    AS sp500,
       ROUND(nf.close, 2)    AS nifty
FROM crypto_prices b
LEFT JOIN oil_prices   o  ON o.date = b.date
LEFT JOIN stock_prices sp ON sp.date = b.date AND sp.ticker = '^GSPC'
LEFT JOIN stock_prices nf ON nf.date = b.date AND nf.ticker = '^NSEI'
WHERE b.coin_id = 'bitcoin' AND b.date BETWEEN :start AND :end
  AND (o.price_usd IS NOT NULL OR sp.close IS NOT NULL OR nf.close IS NOT NULL)
ORDER BY b.date DESC;
"""

TOP_COINS = """
SELECT c.id, c.name, c.symbol, c.market_cap_rank
FROM cryptocurrencies c
WHERE c.id IN (SELECT DISTINCT coin_id FROM crypto_prices)
ORDER BY c.market_cap_rank;
"""

COIN_HISTORY = """
SELECT date, price_usd
FROM crypto_prices
WHERE coin_id = :coin_id AND date BETWEEN :start AND :end
ORDER BY date;
"""

DATE_BOUNDS = """
SELECT MIN(d) AS min_date, MAX(d) AS max_date FROM (
    SELECT date AS d FROM crypto_prices
    UNION ALL SELECT date FROM oil_prices
    UNION ALL SELECT date FROM stock_prices
);
"""

OIL_HISTORY = "SELECT date, price_usd FROM oil_prices WHERE date BETWEEN :start AND :end ORDER BY date;"

STOCK_HISTORY = """
SELECT date, ticker, open, high, low, close, volume
FROM stock_prices
WHERE ticker = :ticker AND date BETWEEN :start AND :end
ORDER BY date;
"""

NORMALIZED_COMPARISON = """
WITH base AS (
    SELECT 'Bitcoin' AS asset, date, price_usd AS value FROM crypto_prices WHERE coin_id = 'bitcoin'
    UNION ALL SELECT 'WTI Oil', date, price_usd FROM oil_prices WHERE price_usd > 0
    UNION ALL SELECT CASE ticker WHEN '^GSPC' THEN 'S&P 500' WHEN '^IXIC' THEN 'NASDAQ' ELSE 'NIFTY 50' END,
                     date, close FROM stock_prices
),
win AS (SELECT * FROM base WHERE date BETWEEN :start AND :end),
first AS (
    SELECT asset, value AS first_value FROM (
        SELECT asset, value, ROW_NUMBER() OVER (PARTITION BY asset ORDER BY date) AS rn FROM win
    ) WHERE rn = 1
)
SELECT w.date, w.asset, ROUND(100.0 * w.value / f.first_value, 3) AS indexed_100
FROM win w JOIN first f ON f.asset = w.asset
ORDER BY w.date;
"""
