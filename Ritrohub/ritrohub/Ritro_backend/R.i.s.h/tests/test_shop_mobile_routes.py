"""Pure checks for the RP shop + Ritro Mobile routers (no network / no DB).

Run: python tests/test_shop_mobile_routes.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _route_paths(router) -> set[str]:
    return {getattr(route, "path", "") for route in router.routes}


def test_shop_routes_exist():
    from app.api import rp_shop

    paths = _route_paths(rp_shop.router)
    for needed in ("/api/shop/items", "/api/shop/refund-policy", "/api/shop/wallet",
                   "/api/shop/buy", "/api/shop/inventory", "/api/shop/purchases"):
        assert needed in paths, f"missing route {needed}"
    admin = _route_paths(rp_shop.admin_router)
    assert "/api/admin/shop/refunds" in admin


def test_refund_policy_payload():
    from app.api import rp_shop

    policy = rp_shop.refund_policy()
    assert policy["currency"] == "RP"
    assert policy["admin_approval_required"] is True
    assert policy["refund_window_days"] >= 1
    assert policy["packs"], "RP packs must be present"
    assert policy["policy_fa"].strip()


def test_mobile_bootstrap():
    from app.api import mobile_app

    boot = mobile_app.mobile_bootstrap()
    assert boot["downloads_allowed"] is False
    assert boot["download_content_visible"] is False
    keys = {section["key"] for section in boot["sections"]}
    for needed in ("shop", "friends", "chat", "lan", "voice", "game_manager"):
        assert needed in keys
    for blocked in ("/api/downloads", "/api/listings", "/api/feed"):
        assert blocked in boot["blocked_routes"]


def test_main_includes_shop_and_mobile():
    source = (ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "app.include_router(rp_shop.router)" in source
    assert "app.include_router(mobile_app.router)" in source


if __name__ == "__main__":
    test_shop_routes_exist()
    test_refund_policy_payload()
    test_mobile_bootstrap()
    test_main_includes_shop_and_mobile()
    print("shop+mobile route tests: 4 passed")
