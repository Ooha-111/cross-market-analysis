-- Cross-Market Analysis schema (SQLite dialect; types follow the project spec)

CREATE TABLE IF NOT EXISTS cryptocurrencies (
    id                 VARCHAR(50) PRIMARY KEY,
    symbol             VARCHAR(10),
    name               VARCHAR(100),
    current_price      DECIMAL(18, 6),
    market_cap         BIGINT,
    market_cap_rank    INT,
    total_volume       BIGINT,
    circulating_supply DECIMAL(20, 6),
    total_supply       DECIMAL(20, 6),
    ath                DECIMAL(18, 6),
    atl                DECIMAL(18, 6),
    date               DATE
);

CREATE TABLE IF NOT EXISTS crypto_prices (
    coin_id   VARCHAR(50) NOT NULL REFERENCES cryptocurrencies(id),
    date      DATE        NOT NULL,
    price_usd DECIMAL(18, 6),
    PRIMARY KEY (coin_id, date)
);

CREATE TABLE IF NOT EXISTS oil_prices (
    date      DATE PRIMARY KEY,
    price_usd DECIMAL(18, 6)
);

CREATE TABLE IF NOT EXISTS stock_prices (
    date   DATE        NOT NULL,
    open   DECIMAL(18, 6),
    high   DECIMAL(18, 6),
    low    DECIMAL(18, 6),
    close  DECIMAL(18, 6),
    volume BIGINT,
    ticker VARCHAR(20) NOT NULL,
    PRIMARY KEY (ticker, date)
);

CREATE INDEX IF NOT EXISTS idx_crypto_prices_date ON crypto_prices(date);
CREATE INDEX IF NOT EXISTS idx_stock_prices_date  ON stock_prices(date);
CREATE INDEX IF NOT EXISTS idx_crypto_rank        ON cryptocurrencies(market_cap_rank);

CREATE TABLE IF NOT EXISTS etl_runs (
    run_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    source  VARCHAR(50),
    rows    INT,
    status  VARCHAR(20),
    message TEXT
);
