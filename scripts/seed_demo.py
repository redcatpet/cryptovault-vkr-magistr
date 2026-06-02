"""Seed a demo account with a representative Russian-equities portfolio,
watchlist, and alerts.

Useful for screenshots, demos, and verifying the stack end-to-end.

Run while the backend is already up on http://127.0.0.1:8000 — this script
makes REST calls, it does NOT touch the DB directly. So it works against any
deployment (local SQLite dev or a production Postgres cluster) without
extra configuration.

Securities are MOEX TQBR shares (Sberbank, Gazprom, etc.) priced in roubles.
"""

from __future__ import annotations

import http.cookiejar
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = "http://127.0.0.1:8000/api/v1"
EMAIL = "demo@riskvault.ru"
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

    # 3. Display currency = RUB (TQBR is RUB-only)
    req(opener, "PATCH", "/users/me", token=access, body={"display_currency": "RUB"})

    # 4. Portfolio
    s, pf = req(opener, "POST", "/portfolios", token=access, body={
        "name": "Основной", "description": "Демо-портфель на российских акциях",
    })
    if not ok("create portfolio", s, expected=(201,)):
        return 1
    pid = pf["id"]

    # 5. Transactions — 7 blue-chip Russian shares with realistic purchase prices.
    # Prices below are ROUBLES per share at the dates indicated.
    now = datetime.now(timezone.utc)
    plan = [
        # ticker,  name,                       tx_type, qty,     price_rub, days_ago
        ("SBER",   "Сбербанк",                 "BUY",   200,         260.0,  -200),
        ("SBER",   "Сбербанк",                 "BUY",   100,         310.0,   -30),
        ("GAZP",   "Газпром",                  "BUY",   500,         138.0,  -180),
        ("LKOH",   "ЛУКОЙЛ",                   "BUY",     5,        7100.0,  -150),
        ("GMKN",   "ГМК Норильский никель",    "BUY",    20,        14500.0,  -90),
        ("ROSN",   "Роснефть",                 "BUY",    50,         540.0,   -60),
        ("YNDX",   "Яндекс",                   "BUY",    10,        4200.0,  -120),
    ]
    for ticker, name, tx_type, qty, price, days_ago in plan:
        s, _ = req(opener, "POST", f"/portfolios/{pid}/transactions", token=access, body={
            "ticker": ticker, "name": name,
            "tx_type": tx_type, "quantity": qty, "price": price,
            "executed_at": (now + timedelta(days=days_ago)).isoformat(),
        })
        ok(f"tx {ticker} {tx_type} {qty}", s, expected=(201,))

    # 6. Watchlist — другие интересные тикеры IMOEX
    for ticker, name in [
        ("MGNT",  "Магнит"),
        ("MTSS",  "МТС"),
        ("VTBR",  "ВТБ"),
        ("SBERP", "Сбербанк-преф"),
    ]:
        s, _ = req(opener, "POST", "/watchlist", token=access, body={
            "ticker": ticker, "name": name,
        })
        ok(f"watch {ticker}", s, expected=(201, 409))

    # 7. Alerts in RUB
    for ticker, name, cond, price in [
        ("SBER",  "Сбербанк",  "ABOVE",   350.0),
        ("GAZP",  "Газпром",   "BELOW",   120.0),
        ("LKOH",  "ЛУКОЙЛ",    "ABOVE",  8500.0),
    ]:
        s, _ = req(opener, "POST", "/alerts", token=access, body={
            "ticker": ticker, "name": name,
            "condition": cond, "threshold_price": price,
        })
        ok(f"alert {ticker} {cond}", s, expected=(201,))

    print()
    print("Done.")
    print(f"  Login: http://127.0.0.1:5173/login")
    print(f"  Email: {EMAIL}")
    print(f"  Pass:  {PASSWORD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
