"""Quick end-to-end smoke test against a running API on 127.0.0.1:8000."""

import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE = "http://127.0.0.1:8000/api/v1"


def req(method: str, path: str, token: str | None = None, body: dict | None = None):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read().decode() or "{}"
            return resp.status, json.loads(raw) if raw.strip().startswith(("{", "[")) else raw
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode())
        except Exception:
            err = {"detail": str(e)}
        return e.code, err


def ok(label, status, expected=(200, 201, 204)):
    marker = "OK " if status in expected else "FAIL"
    print(f"  [{marker}] {label}: HTTP {status}")
    return status in expected


def main() -> int:
    email = f"demo-{datetime.now().timestamp():.0f}@example.com"
    password = "super-secret-12345"

    print("=== Auth ===")
    s, _ = req("POST", "/auth/register", body={"email": email, "password": password, "full_name": "Demo User"})
    ok("register", s)

    s, tokens = req("POST", "/auth/login", body={"email": email, "password": password})
    ok("login", s)
    access = tokens["access_token"]

    s, me = req("GET", "/users/me", token=access)
    ok("me", s)
    print(f"       id={me['id']} email={me['email']} currency={me['display_currency']}")

    print("=== Market ===")
    s, coins = req("GET", "/market/coins?per_page=5&page=1", token=access)
    ok("top 5 coins", s)
    print(f"       top: {', '.join(c['symbol'].upper() for c in coins[:5])}")

    s, btc = req("GET", "/market/coins/bitcoin", token=access)
    ok("bitcoin detail", s)
    if s == 200:
        print(f"       BTC price: ${btc.get('current_price')}")

    s, hist = req("GET", "/market/coins/bitcoin/history?days=7", token=access)
    ok("bitcoin history", s)
    if s == 200:
        print(f"       BTC 7d points: {len(hist.get('points', []))}")

    print("=== Portfolio ===")
    s, pf = req("POST", "/portfolios", token=access, body={"name": "Demo", "description": "Smoke test"})
    ok("create portfolio", s)
    pid = pf["id"]

    s, _ = req("POST", f"/portfolios/{pid}/transactions", token=access, body={
        "coin_id": "bitcoin",
        "symbol": "BTC",
        "name": "Bitcoin",
        "tx_type": "BUY",
        "quantity": 0.05,
        "price": 65000,
        "executed_at": datetime.now(timezone.utc).isoformat(),
    })
    ok("BUY 0.05 BTC @ $65k", s)

    s, _ = req("POST", f"/portfolios/{pid}/transactions", token=access, body={
        "coin_id": "ethereum",
        "symbol": "ETH",
        "name": "Ethereum",
        "tx_type": "BUY",
        "quantity": 1.2,
        "price": 3200,
        "executed_at": datetime.now(timezone.utc).isoformat(),
    })
    ok("BUY 1.2 ETH @ $3200", s)

    s, summary = req("GET", f"/portfolios/{pid}/summary", token=access)
    ok("portfolio summary", s)
    print(f"       value=${summary['market_value']:.2f} cost=${summary['total_cost']:.2f} "
          f"pnl=${summary['unrealized_pnl']:.2f} ({summary['unrealized_pnl_percent']:.2f}%)")
    for h in summary["holdings"]:
        print(f"         - {h['symbol']}: qty={h['quantity']} px={h['current_price']} "
              f"value=${h['market_value']:.2f}")

    print("=== Analytics ===")
    s, analytics = req("GET", f"/analytics/portfolios/{pid}?window_days=30", token=access)
    ok("analytics", s)
    if s == 200:
        print(f"       allocations: {len(analytics['allocations'])}")
        print(f"       per_asset metrics: {len(analytics['per_asset'])}")
        print(f"       value_series points: {len(analytics['value_series'])}")
        for a in analytics["per_asset"]:
            print(f"         - {a['symbol']}: ret={a['return_percent']}% vol={a['volatility']}% "
                  f"sharpe={a['sharpe']}")

    print("=== Alerts ===")
    s, alert = req("POST", "/alerts", token=access, body={
        "coin_id": "bitcoin",
        "symbol": "BTC",
        "name": "Bitcoin",
        "condition": "ABOVE",
        "threshold_price": 1.0,  # will trigger immediately
    })
    ok("create alert (ABOVE $1)", s)

    print("=== Watchlist ===")
    s, _ = req("POST", "/watchlist", token=access, body={"coin_id": "solana", "symbol": "SOL", "name": "Solana"})
    ok("add SOL to watchlist", s)

    s, watch = req("GET", "/watchlist", token=access)
    ok("list watchlist", s)
    if s == 200:
        for w in watch:
            print(f"       - {w['symbol']}: ${w.get('current_price')}")

    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
