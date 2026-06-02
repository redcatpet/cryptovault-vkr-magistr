"""Custom Prometheus metrics for RiskVault business logic.

The built-in `prometheus-fastapi-instrumentator` already gives us:
  * http_requests_total{method, handler, status}
  * http_request_duration_seconds (histogram)
  * http_request_size_bytes / http_response_size_bytes

These custom metrics complement that with domain-specific signals — the kind
you only get from instrumenting the code yourself.
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

# --------------------------------------------------------------- Market data (MOEX)

market_requests = Counter(
    "market_api_requests_total",
    "Calls made to the upstream market-data API (MOEX ISS)",
    labelnames=("endpoint", "status"),  # status: ok / 429 / 5xx / error
)

market_cache = Counter(
    "market_cache_total",
    "Market-data request cache outcomes",
    labelnames=("outcome",),  # outcome: hit / miss / stale
)

market_request_duration = Histogram(
    "market_api_request_duration_seconds",
    "Wall-clock duration of upstream market-data HTTP calls",
    labelnames=("endpoint",),
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)


# --------------------------------------------------------------- Auth / security

login_attempts = Counter(
    "login_attempts_total",
    "Password-login attempts",
    labelnames=("outcome",),  # outcome: success / wrong_credentials / disabled / rate_limited
)

twofa_verifications = Counter(
    "twofa_verifications_total",
    "2FA code verifications",
    labelnames=("outcome",),  # outcome: success / invalid / expired / too_many_attempts
)

registered_users = Counter(
    "users_registered_total",
    "New users registered",
)

emails_sent = Counter(
    "emails_sent_total",
    "Outbound emails sent",
    labelnames=("kind", "mode", "outcome"),
    # kind: verification / password_reset
    # mode: console / smtp
    # outcome: delivered / failed
)


# --------------------------------------------------------------- Portfolio / alerts

portfolio_operations = Counter(
    "portfolio_operations_total",
    "CRUD operations on portfolios",
    labelnames=("operation",),  # create / update / delete / summary
)

transactions_recorded = Counter(
    "transactions_recorded_total",
    "Transactions recorded",
    labelnames=("tx_type",),
)

alerts_triggered = Counter(
    "alerts_triggered_total",
    "Alerts that fired (price crossed threshold)",
)

alert_worker_run_duration = Histogram(
    "alert_worker_run_duration_seconds",
    "Time spent inside one alert-worker cycle",
    buckets=(0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)


# --------------------------------------------------------------- App state

active_users_gauge = Gauge(
    "active_users",
    "Count of unique users with an active access token (approximate, sampled)",
)

db_pool_in_use = Gauge(
    "db_pool_connections_in_use",
    "SQLAlchemy engine connections currently checked out",
)

app_info = Gauge(
    "app_info",
    "Static application info (value is always 1; use the labels)",
    labelnames=("version", "env"),
)
