#!/usr/bin/env python3
"""Read-only post-deployment smoke checks for Ritro HUB's public API.

Checks only public GET endpoints. It never logs in, creates data, uploads files,
prints secrets, or disables TLS verification.
"""
from __future__ import annotations
import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

PATHS = ("/api/health", "/api/auth/options", "/api/downloads", "/api/sources", "/api/feed")


def normalize_base_url(value: str, allow_local_http: bool = False) -> str:
    value = (value or "").strip().rstrip("/")
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname:
        raise ValueError("Base URL must be an absolute HTTPS URL")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Base URL must not contain credentials, query, or fragment")
    if parsed.scheme == "http":
        if not allow_local_http or parsed.hostname.lower() not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("HTTP is allowed only for localhost when --allow-local-http is supplied")
    return value


def check_endpoint(base: str, path: str, timeout: float = 8.0) -> tuple[bool, str]:
    url = base + path
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "RitroHUB-Deploy-Smoke/1.0"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=max(1.0, min(timeout, 20.0))) as response:
            final = urllib.parse.urlsplit(response.geturl())
            origin = urllib.parse.urlsplit(base)
            if (final.scheme, final.hostname, final.port) != (origin.scheme, origin.hostname, origin.port):
                return False, "redirected to a different origin"
            if response.status != 200:
                return False, f"HTTP {response.status}"
            if response.headers.get_content_type() != "application/json":
                return False, "response is not JSON"
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                return False, "response exceeds 1 MiB safety limit"
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                return False, "JSON response is not an object"
            if path == "/api/health" and not data:
                return False, "health response is empty"
            if path == "/api/auth/options" and not all(k in data for k in ("password", "google", "steam", "phone")):
                return False, "auth options response is missing expected fields"
            if path in {"/api/downloads", "/api/sources"} and not any(isinstance(data.get(k), list) for k in ("items", "sources", "results", "data")):
                return False, "list response has no recognized list field"
            if path == "/api/feed" and not isinstance(data.get("sections", data), (dict, list)):
                return False, "feed response has no recognized sections field"
            return True, "HTTP 200; JSON structure valid"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", None)
        return False, f"connection/TLS error ({type(reason).__name__ if reason else type(exc).__name__})"
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False, "invalid JSON response"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="Deployed API origin, e.g. https://ritrohub.ir")
    parser.add_argument("--allow-local-http", action="store_true", help="permit plain HTTP only for localhost testing")
    parser.add_argument("--timeout", type=float, default=8.0)
    args = parser.parse_args(argv)
    try:
        base = normalize_base_url(args.base_url, args.allow_local_http)
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 2
    failed = 0
    print(f"Ritro HUB read-only smoke test: {base}")
    for path in PATHS:
        ok, message = check_endpoint(base, path, args.timeout)
        print(f"{'PASS' if ok else 'FAIL'} {path}: {message}")
        failed += not ok
    if failed:
        print(f"\nSMOKE TEST FAILED: {failed}/{len(PATHS)} endpoint checks failed.")
        return 1
    print("\nSMOKE TEST PASSED. This does not verify login, database writes, SMTP, admin permissions, or remote downloads.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
