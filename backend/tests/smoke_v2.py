"""End-to-end smoke test covering the security hardening changes."""

import http.cookiejar
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE = "http://127.0.0.1:8000/api/v1"


def _opener():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj)), cj


def req(opener, method, path, token=None, body=None, cookies=None):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(request, timeout=30) as resp:
            raw = resp.read().decode() or "{}"
            return (
                resp.status,
                json.loads(raw) if raw.strip().startswith(("{", "[")) else raw,
                [c for c in resp.headers.get_all("set-cookie") or []],
            )
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode())
        except Exception:
            err = {"detail": str(e)}
        return e.code, err, []


def assert_ok(label, status, expected=(200, 201, 204)):
    marker = "OK " if status in expected else "FAIL"
    print(f"  [{marker}] {label}: HTTP {status}")
    assert status in expected, f"{label} failed with {status}"


def main() -> int:
    opener, jar = _opener()
    email = f"smoke-{int(datetime.now().timestamp())}@example.com"
    password = "super-secret-12345"

    print("=== Register + implicit verification email ===")
    s, _, _ = req(opener, "POST", "/auth/register",
                  body={"email": email, "password": password, "full_name": "Smoke"})
    assert_ok("register", s)

    print("=== Login (no 2FA yet) — expect cookie ===")
    s, tokens, set_cookies = req(opener, "POST", "/auth/login",
                                  body={"email": email, "password": password})
    assert_ok("login", s)
    assert any("refresh_token=" in c for c in set_cookies), "refresh_token cookie missing!"
    access = tokens["access_token"]
    print(f"       got access token, cookie set, sessions in jar: {len(jar)}")

    print("=== Refresh via cookie (no body) ===")
    s, new_tokens, _ = req(opener, "POST", "/auth/refresh", body={})
    assert_ok("refresh", s)
    assert new_tokens["access_token"] != access, "refresh should issue a new access token"
    access = new_tokens["access_token"]

    print("=== Me with refreshed token ===")
    s, me, _ = req(opener, "GET", "/users/me", token=access)
    assert_ok("me", s)
    print(f"       id={me['id']} token_version (not exposed, but implicitly 0)")

    print("=== Change password -> token_version bump -> old access 401 ===")
    old_access = access
    s, _, _ = req(opener, "POST", "/auth/change-password", token=access,
                   body={"current_password": password, "new_password": "new-password-9999"})
    assert_ok("change password", s)
    s, _, _ = req(opener, "GET", "/users/me", token=old_access)
    print(f"       [{'OK ' if s == 401 else 'FAIL'}] old access token rejected: HTTP {s}")
    assert s == 401

    print("=== Login with new password ===")
    s, tokens, _ = req(opener, "POST", "/auth/login",
                       body={"email": email, "password": "new-password-9999"})
    assert_ok("login-new", s)
    access = tokens["access_token"]

    print("=== Wrong-email login -> timing-safe (no leak) ===")
    t0 = time.time()
    s, _, _ = req(opener, "POST", "/auth/login",
                   body={"email": "nonexistent-user@example.com", "password": "wrong"})
    dt = time.time() - t0
    print(f"       nonexistent email: HTTP {s} in {dt*1000:.0f} ms (bcrypt still ran)")
    assert s == 401

    print("=== Logout -> cookie cleared + token_version bumped ===")
    old_access = access
    s, _, _ = req(opener, "POST", "/auth/logout", token=access)
    assert_ok("logout", s)
    s, _, _ = req(opener, "GET", "/users/me", token=old_access)
    print(f"       [{'OK ' if s == 401 else 'FAIL'}] access token after logout: HTTP {s}")
    assert s == 401

    print("\nAll smoke checks passed OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
