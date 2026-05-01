"""Seed a demo account with a rich portfolio, watchlist, and alerts.

Useful for screenshots, demos, and verifying the stack end-to-end.

Run while the backend is already up on http://127.0.0.1:8000 — this script
makes REST calls, it does NOT touch the DB directly. So it works against any
deployment (local SQLite dev or a production Postgres cluster) without extra
configuration.
"""

from __future__ import annotations

import http.cookiejar
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = "http://127.0.0.1:8000/api/v1"
EMAIL = "demo@cryptovault.ru"
PASSWORD = "super-secret-demo-12345"


def _opener():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def req(opener, method, path, *, token=None, body=None):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(request, timeout=30) as resp:
            raw = resp.read().decode() or "{}"
            return resp.status, json.loads(raw) if raw.strip().startswith(("{", "[")) else raw
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode())
        except Exception:
            err = {"detail": str(e)}
        return e.code, err


def ok(prefix: str, status: int, expected=(200, 201, 204, 409)) -> bool:
    if status in expected:
        return True
    print(f"  [FAIL] {prefix}: HTTP {status}")
    return False


def main() -> int:
    opener = _opener()
    print(f"Target: {BASE}")

    # 1. Register (409 is fine — the user already exists)
    s, _ = req(opener, "POST", "/auth/register", body={
        "email": EMAIL, "password": PASSWORD, "full_name": "Demo User",
    })
    ok(f"register {EMAIL}", s)

    # 2. Login
    s, tokens = req(opener, "POST", "/auth/login", body={"email": EMAIL, "password": PASSWORD})
    if not ok("login", s, expected=(200,)):
        return 1
    access = tokens["access_token"]

    # 3. Display currency = RUB
    req(opener, "PATCH", "/users/me", token=access, body={"display_currency": "RUB"})

    # 4. Portfolio
    s, pf = req(opener, "POST", "/portfolios", token=access, body={
        "name": "Основной", "description": "Демо-портфель",
    })
    if not ok("create portfolio", s, expected=(201,)):
        return 1
    pid = pf["id"]

    # 5. Transactions (spread across last 200 days at roughly realistic prices)
    now = datetime.now(timezone.utc)
    plan = [
        # coin_id, symbol, name, tx_type, qty, price_rub, days_ago
        ("bitcoin",  "BTC",  "Bitcoin",   "BUY", 0.15,      5_600_000,  -200),
        ("bitcoin",  "BTC",  "Bitcoin",   "BUY", 0.05,      6_800_000,   -30),
        ("ethereum", "ETH",  "Ethereum",  "BUY", 2.5,         180_000,  -150),
        ("ethereum", "ETH",  "Ethereum",  "BUY", 1.0,         220_000,   -15),
        ("solana",   "SOL",  "Solana",    "BUY", 30,           12_500,   -90),
        ("tether",   "USDT", "Tether",    "BUY", 50_000,           94,  -120),
        ("cardano",  "ADA",  "Cardano",   "BUY", 5_000,            42,   -60),
    ]
    for coin_id, symbol, name, tx_type, qty, price, days_ago in plan:
        s, _ = req(opener, "POST", f"/portfolios/{pid}/transactions", token=access, body={
            "coin_id": coin_id, "symbol": symbol, "name": name,
            "tx_type": tx_type, "quantity": qty, "price": price,
            "executed_at": (now + timedelta(days=days_ago)).isoformat(),
        })
        ok(f"tx {symbol} {tx_type} {qty}", s, expected=(201,))

    # 6. Watchlist
    for coin_id, symbol, name in [
        ("ripple",      "XRP",  "XRP"),
        ("binancecoin", "BNB",  "BNB"),
        ("dogecoin",    "DOGE", "Dogecoin"),
    ]:
        s, _ = req(opener, "POST", "/watchlist", token=access, body={
            "coin_id": coin_id, "symbol": symbol, "name": name,
        })
        ok(f"watch {symbol}", s, expected=(201, 409))

    # 7. Alerts in RUB
    for coin_id, symbol, name, cond, price in [
        ("bitcoin",  "BTC", "Bitcoin",  "ABOVE", 8_500_000),
        ("ethereum", "ETH", "Ethereum", "BELOW",   150_000),
        ("solana",   "SOL", "Solana",   "ABOVE",    20_000),
    ]:
        s, _ = req(opener, "POST", "/alerts", token=access, body={
            "coin_id": coin_id, "symbol": symbol, "name": name,
            "condition": cond, "threshold_price": price,
            "threshold_currency": "rub",
        })
        ok(f"alert {symbol} {cond}", s, expected=(201,))

    print()
    print("Done.")
    print(f"  Login: {BASE.replace('/api/v1', '')}/login")
    print(f"  Email: {EMAIL}")
    print(f"  Pass:  {PASSWORD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
