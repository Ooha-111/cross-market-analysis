"""Cross-Market Analysis: Crypto, Oil & Stocks — Streamlit dashboard."""
from __future__ import annotations

import os
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

from cross_market import config, db, pipeline
from cross_market import queries as Q

st.set_page_config(page_title="Cross-Market Analysis", page_icon="📈", layout="wide")

ALLOW_REFRESH = os.getenv("ALLOW_REFRESH", "true").lower() in {"1", "true", "yes"}


# ----------------------------------------------------------------------------- data access
def _db_version() -> float:
    return config.DB_PATH.stat().st_mtime if config.DB_PATH.exists() else 0.0


@st.cache_data(show_spinner=False, ttl=3600)
def run_query(sql: str, params: tuple | None = None, _version: float = 0.0) -> pd.DataFrame:
    with db.session() as conn:
        return db.read_sql(conn, sql, dict(params) if params else None)


def query(sql: str, **params) -> pd.DataFrame:
    return run_query(sql, tuple(sorted(params.items())) or None, _db_version())


def ensure_database() -> dict[str, int]:
    with db.session() as conn:
        db.create_tables(conn)
        counts = db.table_counts(conn)
    if sum(counts.values()) == 0:
        with st.spinner("First run: loading market data (CoinGecko, WTI oil, Yahoo Finance)… this can take a few minutes."):
            pipeline.run()
        st.cache_data.clear()
        with db.session() as conn:
            counts = db.table_counts(conn)
    return counts


def date_bounds() -> tuple[date, date]:
    df = query(Q.DATE_BOUNDS)
    if df.empty or pd.isna(df.loc[0, "min_date"]):
        today = date.today()
        return today - timedelta(days=365), today
    return pd.to_datetime(df.loc[0, "min_date"]).date(), pd.to_datetime(df.loc[0, "max_date"]).date()


def date_filter(key: str, default_start: date, lo: date, hi: date) -> tuple[str, str]:
    c1, c2 = st.columns(2)
    start = c1.date_input("Start Date", value=max(default_start, lo), min_value=lo, max_value=hi, key=f"{key}_s")
    end = c2.date_input("End Date", value=hi, min_value=lo, max_value=hi, key=f"{key}_e")
    if start > end:
        st.warning("Start date is after end date — swapping them.")
        start, end = end, start
    return start.isoformat(), end.isoformat()


def fmt(value, prefix: str = "") -> str:
    return "—" if value is None or pd.isna(value) else f"{prefix}{value:,.2f}"


# ----------------------------------------------------------------------------- pages
def page_overview(lo: date, hi: date) -> None:
    st.title("📊 Cross-Market Overview")
    st.caption("Crypto • Oil • Stock Market | SQL-powered analytics")
    start, end = date_filter("ov", hi - timedelta(days=365), lo, hi)

    avg = query(Q.OVERVIEW_AVERAGES, start=start, end=end).iloc[0]
    cur = config.VS_CURRENCY.upper()
    k = st.columns(5)
    k[0].metric(f"₿ Bitcoin Avg ({cur})", fmt(avg["bitcoin_avg"]))
    k[1].metric("🛢️ Oil Avg ($)", fmt(avg["oil_avg"]))
    k[2].metric("📈 S&P 500 Avg", fmt(avg["sp500_avg"]))
    k[3].metric("💻 NASDAQ Avg", fmt(avg["nasdaq_avg"]))
    k[4].metric("🇮🇳 NIFTY Avg", fmt(avg["nifty_avg"]))

    st.divider()
    st.subheader("📈 Relative performance (indexed to 100 at start date)")
    norm = query(Q.NORMALIZED_COMPARISON, start=start, end=end)
    if norm.empty:
        st.info("No data in the selected range.")
    else:
        fig = px.line(norm, x="date", y="indexed_100", color="asset", labels={"indexed_100": "Index (start = 100)", "date": ""})
        fig.update_layout(height=420, legend_title_text="", margin=dict(t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("📋 Daily Market Snapshot")
    snap = query(Q.DAILY_SNAPSHOT, start=start, end=end)
    st.dataframe(snap, use_container_width=True, hide_index=True)
    if not snap.empty:
        corr = snap.drop(columns=["date"]).apply(pd.to_numeric, errors="coerce").pct_change(fill_method=None).corr()
        with st.expander("Correlation of daily % changes (selected range)"):
            st.dataframe(corr.round(3), use_container_width=True)


def page_query_runner() -> None:
    st.title("🔎 SQL Query Runner")
    st.caption("Predefined analytical SQL queries executed directly on the database")
    groups = Q.by_category()
    category = st.selectbox("📂 Category", list(groups))
    options = groups[category]
    choice = st.selectbox("📌 Select a Query", range(len(options)), format_func=lambda i: options[i].title)
    q = options[choice]

    params: dict[str, str] = {}
    if "ticker" in q.params:
        tickers = query("SELECT DISTINCT ticker FROM stock_prices ORDER BY ticker")["ticker"].tolist() or config.STOCK_TICKERS
        params["ticker"] = st.selectbox("Ticker", tickers, format_func=lambda t: f"{t} — {config.TICKER_NAMES.get(t, t)}")

    with st.expander("Show SQL"):
        st.code(q.sql.strip(), language="sql")

    if st.button("▶ Run Query", type="primary"):
        try:
            df = query(q.sql, **params)
            st.success(f"Query executed successfully — {len(df)} row(s)")
            st.dataframe(df, use_container_width=True, hide_index=True)
            if not df.empty:
                st.download_button("⬇ Download CSV", df.to_csv(index=False), file_name="query_result.csv", mime="text/csv")
        except Exception as exc:
            st.error(f"Query failed: {exc}")
    st.info("💡 These queries are executed directly on the SQL database.")


def page_crypto(lo: date, hi: date) -> None:
    coins = query(Q.TOP_COINS)
    st.title(f"🪙 Top {len(coins) or config.TOP_N_COINS} Crypto Analysis")
    st.caption("Daily price analysis for top cryptocurrencies (by market cap rank)")
    if coins.empty:
        st.warning("No crypto price history loaded yet.")
        return
    labels = {r.id: f"{r.name} ({r.symbol}) — rank #{int(r.market_cap_rank) if pd.notna(r.market_cap_rank) else '?'}" for r in coins.itertuples()}
    coin_id = st.selectbox("Select a Cryptocurrency", list(labels), format_func=labels.get)
    start, end = date_filter("cr", hi - timedelta(days=365), lo, hi)
    hist = query(Q.COIN_HISTORY, coin_id=coin_id, start=start, end=end)
    if hist.empty:
        st.info("No prices in the selected range.")
        return

    first, last = hist["price_usd"].iloc[0], hist["price_usd"].iloc[-1]
    rets = hist["price_usd"].pct_change()
    m = st.columns(4)
    m[0].metric("Latest price", fmt(last), f"{100 * (last / first - 1):.2f}% in range")
    m[1].metric("High", fmt(hist["price_usd"].max()))
    m[2].metric("Low", fmt(hist["price_usd"].min()))
    m[3].metric("Annualised volatility", f"{100 * rets.std() * (365 ** 0.5):.1f}%")

    st.subheader(f"📈 {labels[coin_id].split(' —')[0]} Price Trend")
    fig = px.line(hist, x="date", y="price_usd", labels={"price_usd": f"Price ({config.VS_CURRENCY.upper()})", "date": ""})
    fig.update_layout(height=400, margin=dict(t=10, b=10))
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(hist.sort_values("date", ascending=False), use_container_width=True, hide_index=True)


def page_oil_stocks(lo: date, hi: date) -> None:
    st.title("🛢️ Oil & Stock Index Explorer")
    start, end = date_filter("os", date(2020, 1, 1), lo, hi)
    oil_tab, stock_tab = st.tabs(["WTI Crude Oil", "Stock Indices"])
    with oil_tab:
        oil = query(Q.OIL_HISTORY, start=start, end=end)
        if oil.empty:
            st.info("No oil data in range.")
        else:
            fig = px.line(oil, x="date", y="price_usd", labels={"price_usd": "USD / barrel", "date": ""})
            fig.update_layout(height=380, margin=dict(t=10, b=10))
            st.plotly_chart(fig, use_container_width=True)
            st.dataframe(oil.sort_values("date", ascending=False), use_container_width=True, hide_index=True)
    with stock_tab:
        tickers = query("SELECT DISTINCT ticker FROM stock_prices ORDER BY ticker")["ticker"].tolist()
        if not tickers:
            st.info("No stock data loaded.")
            return
        ticker = st.selectbox("Index", tickers, format_func=lambda t: f"{t} — {config.TICKER_NAMES.get(t, t)}")
        sp = query(Q.STOCK_HISTORY, ticker=ticker, start=start, end=end)
        if sp.empty:
            st.info("No data in range.")
            return
        fig = px.line(sp, x="date", y="close", labels={"close": "Close", "date": ""})
        fig.update_layout(height=380, margin=dict(t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(sp.sort_values("date", ascending=False), use_container_width=True, hide_index=True)


# ----------------------------------------------------------------------------- layout
def sidebar(counts: dict[str, int]) -> str:
    st.sidebar.title("📌 Navigation")
    page = st.sidebar.radio(
        "Go to",
        ["📊 Market Overview", "🔎 SQL Query Runner", "🪙 Top Crypto Analysis", "🛢️ Oil & Stocks Explorer"],
    )
    st.sidebar.divider()
    st.sidebar.caption("Database rows")
    st.sidebar.dataframe(pd.Series(counts, name="rows"), use_container_width=True)
    if ALLOW_REFRESH and st.sidebar.button("🔄 Refresh data (run ETL)"):
        with st.spinner("Running ETL pipeline…"):
            results = pipeline.run()
        st.cache_data.clear()
        for step, status in results.items():
            (st.sidebar.success if status.startswith("ok") else st.sidebar.error)(f"{step}: {status}")
    return page


def main() -> None:
    counts = ensure_database()
    page = sidebar(counts)
    lo, hi = date_bounds()
    if page.endswith("Market Overview"):
        page_overview(lo, hi)
    elif page.endswith("SQL Query Runner"):
        page_query_runner()
    elif page.endswith("Top Crypto Analysis"):
        page_crypto(lo, hi)
    else:
        page_oil_stocks(lo, hi)


main()
