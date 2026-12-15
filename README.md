# 💰🛢️📈 Cross-Market Analysis: Crypto, Oil & Stocks with SQL and Streamlit

Is crypto behaving like "digital gold", or is it a completely different asset class? This project builds a
**SQL-powered cross-market analytics platform** that compares top cryptocurrencies, WTI crude oil and global stock
indices (S&P 500, NASDAQ, NIFTY 50) to look for patterns, correlations and differences in performance.

**Skills:** API integration · database design (SQL) · SQL analytics · ETL · Pandas · Streamlit dashboards  
**Domain:** Financial Analytics / Business Intelligence

![Market overview](docs/overview.png)

## Features

| Area | What's included |
|------|-----------------|
| **Extract** | CoinGecko `/coins/markets` (paginated, 250 coins per page), CoinGecko 1-year `market_chart` history for the top N coins, WTI daily oil prices (GitHub `datasets/oil-prices`), Yahoo Finance daily OHLCV for `^GSPC`, `^IXIC` and `^NSEI` |
| **Resilience** | Retries with exponential backoff on HTTP 429 and 5xx errors, optional CoinGecko demo API key, automatic Yahoo Finance fallback for crypto when CoinGecko rate-limits, one failing source doesn't block the others, ETL run log table |
| **Transform** | Spec columns only, `last_updated` reduced to a date, one price per day, oil limited to Jan 2020 onwards, type cleaning |
| **Load** | SQLite with the 4 spec tables, primary keys, a foreign key and indexes. Idempotent `INSERT OR REPLACE` through `cursor.executemany()` |
| **SQL analytics** | 30 predefined queries: 5 each on cryptocurrencies, crypto_prices, oil_prices and stock_prices, plus 10 cross-market joins (including Pearson correlation in pure SQL). Time windows adapt to the data that's loaded |
| **Dashboard** | 1) Market Overview: date filter, average prices, an indexed performance chart, the daily snapshot JOIN table and a correlation matrix. 2) SQL Query Runner: choose a query, see the SQL, run it, download a CSV. 3) Top Crypto Analysis: price trend chart, KPIs and a daily price table. 4) Oil & Stocks Explorer |
| **Ops** | Dockerfile with a health check, docker-compose, Render blueprint, Streamlit Cloud support, GitHub Actions CI (tests, app smoke test, Docker build) and a weekly data-refresh workflow |

## Project structure

```
├── app.py                     # Streamlit app (4 pages)
├── cross_market/
│   ├── config.py              # settings (all overridable via environment variables)
│   ├── schema.sql             # table definitions
│   ├── db.py                  # SQLite connection, schema, upserts, query helpers
│   ├── extract.py             # CoinGecko / oil CSV / Yahoo Finance clients
│   ├── transform.py           # raw data -> rows matching the schema
│   ├── pipeline.py            # ETL CLI: python -m cross_market.pipeline
│   └── queries.py             # the 30 analytical queries and the app's SQL
├── sql/queries.sql            # every query as a plain SQL file
├── data/market.db             # pre-built database (the app works immediately)
├── tests/                     # offline unit and SQL tests (pytest)
├── Dockerfile, docker-compose.yml, render.yaml, Procfile
└── .github/workflows/         # CI and scheduled data refresh
```

## Database schema

| Table | Columns |
|-------|---------|
| `cryptocurrencies` | `id` PK, symbol, name, current_price, market_cap, market_cap_rank, total_volume, circulating_supply, total_supply, ath, atl, date |
| `crypto_prices` | `coin_id` FK → cryptocurrencies.id, `date`, price_usd. PK (coin_id, date) |
| `oil_prices` | `date` PK, price_usd |
| `stock_prices` | date, open, high, low, close, volume, `ticker`. PK (ticker, date) |

## Quick start (local)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

python -m cross_market.pipeline      # optional: refresh data (the repo ships a pre-built data/market.db)
streamlit run app.py                 # http://localhost:8501
pytest                               # offline tests
```

Run a single source: `python -m cross_market.pipeline --only oil stocks`.

## Configuration

Every setting is an environment variable. See `.env.example` for the full list.

| Variable | Default | Purpose |
|----------|---------|---------|
| `COINGECKO_API_KEY` | — | Free CoinGecko demo key, which avoids 429 rate limits |
| `VS_CURRENCY` | `usd` | Crypto quote currency (the spec URL uses `inr`, the schema uses USD) |
| `COIN_PAGES` | `2` | Pages of 250 coins to fetch for metadata |
| `TOP_N_COINS` | `5` | Coins that get 1-year daily history |
| `STOCK_TICKERS` | `^GSPC,^IXIC,^NSEI` | Yahoo Finance tickers |
| `OIL_START` / `STOCK_START` | `2020-01-01` | Start of the historical window (end defaults to today) |
| `DB_PATH` | `data/market.db` | SQLite file location |
| `ALLOW_REFRESH` | `true` | Show the "Refresh data (run ETL)" sidebar button |

## Deployment

### Streamlit Community Cloud (free)
1. Push this repository to GitHub (a private repo works).
2. On [share.streamlit.io](https://share.streamlit.io) choose **New app**, select the repo, set branch `main` and main file `app.py`.
3. Optional: under **Advanced settings → Secrets**, add `COINGECKO_API_KEY = "..."`.

### Docker
```bash
docker compose up --build            # http://localhost:8501, database persisted in ./data
# or
docker build -t cross-market . && docker run -p 8501:8501 cross-market
```

### Render
Create a new **Blueprint** from the repo. `render.yaml` builds the Dockerfile and uses `/_stcore/health` as the health check.

### Heroku / Railway style platforms
The `Procfile` runs `streamlit run app.py --server.port=$PORT --server.address=0.0.0.0`.

> **Data freshness:** the app reads the committed `data/market.db`. The `Refresh market data` GitHub Action runs the
> ETL every week and commits the updated database. On a deployment with persistent disk you can also use the
> sidebar refresh button. If the database is empty on first launch, the app runs the ETL automatically.

## Screenshots

| SQL Query Runner | Top Crypto Analysis |
|---|---|
| ![](docs/query-runner.png) | ![](docs/crypto.png) |

![Oil & stocks](docs/oil-stocks.png)

## Sample findings (data loaded Dec 2025 – Dec 2026)
- Bitcoin vs S&P 500 daily-return correlation is about 0.04, so there is little to no linear relationship.
- Bitcoin vs WTI oil price correlation is about −0.09, which also does not support Bitcoin behaving like a commodity hedge.
- Oil reached its 5-year high of $123.64 on 2022-03-08 and went negative (−$36.98) during the April 2020 COVID crash.

## Data sources
- [CoinGecko API](https://www.coingecko.com/en/api)
- [datasets/oil-prices](https://github.com/datasets/oil-prices) (EIA WTI daily)
- Yahoo Finance via [yfinance](https://github.com/ranaroussi/yfinance)

For educational and analytical use only. This is not investment advice.
