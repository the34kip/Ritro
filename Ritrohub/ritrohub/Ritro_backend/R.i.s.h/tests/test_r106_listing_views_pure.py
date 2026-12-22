"""Pure tests for the listing view counter fix (release 105 patch).

No database, no network, no pytest required: run
``python tests/test_r106_listing_views_pure.py``.

Covers:
* a signed-in visitor (staff/owner included) counts once per listing per Tehran day;
* a guest is keyed by a one-way hash of IP + browser, so a reload does not add a number;
* the next Tehran day counts again;
* bots and preview crawlers never count.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services import visit_rules  # noqa: E402


def _fresh():
    visit_rules.listing_view_tracker.reset()


def test_owner_counts_once_per_day_even_without_ip_or_ua():
    _fresh()
    listing = SimpleNamespace(id=7, view_count=0)
    morning = datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc)      # 11:30 Tehran
    evening = datetime(2026, 12, 21, 18, 0, tzinfo=timezone.utc)     # 21:30 Tehran
    assert visit_rules.record_listing_view(listing, user_id=1, now=morning) is True
    assert visit_rules.record_listing_view(listing, user_id=1, now=evening) is False
    assert listing.view_count == 1
    # A different game counts on its own.
    other = SimpleNamespace(id=8, view_count=0)
    assert visit_rules.record_listing_view(other, user_id=1, now=evening) is True
    assert other.view_count == 1


def test_next_tehran_day_counts_again():
    _fresh()
    listing = SimpleNamespace(id=7, view_count=1)
    day_one = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    day_two = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
    assert visit_rules.record_listing_view(listing, user_id=2, now=day_one) is True
    assert visit_rules.record_listing_view(listing, user_id=2, now=day_two) is True
    assert listing.view_count == 3


def test_guest_key_is_a_hash_of_ip_and_browser_and_dedupes_the_day():
    _fresh()
    ua = "Mozilla/5.0 (Linux; Android 14) Mobile Safari/537.36"
    key_a = visit_rules.listing_view_key(None, "5.238.10.20", ua)
    key_b = visit_rules.listing_view_key(None, "5.238.10.20", ua.upper())
    key_c = visit_rules.listing_view_key(None, "5.238.10.21", ua)
    assert key_a == key_b
    assert key_a != key_c
    assert "5.238.10.20" not in key_a
    listing = SimpleNamespace(id=3, view_count=0)
    now = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
    assert visit_rules.record_listing_view(listing, ip="5.238.10.20", user_agent=ua, now=now) is True
    assert visit_rules.record_listing_view(listing, ip="5.238.10.20", user_agent=ua, now=now) is False
    assert visit_rules.record_listing_view(listing, ip="5.238.10.21", user_agent=ua, now=now) is True
    assert listing.view_count == 2


def test_bots_and_crawlers_do_not_count():
    _fresh()
    listing = SimpleNamespace(id=9, view_count=0)
    now = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
    for agent in ("TelegramBot (like TwitterBot)", "Googlebot/2.1", "curl/8.4.0", "HeadlessChrome/120"):
        assert visit_rules.record_listing_view(listing, ip="1.2.3.4", user_agent=agent, now=now) is False
    assert listing.view_count == 0


def test_signed_in_visitor_key_ignores_ip_and_device():
    assert visit_rules.listing_view_key(42, "1.1.1.1", "Phone") == "user:42"
    assert visit_rules.listing_view_key(42, "2.2.2.2", "Laptop") == "user:42"


def test_record_listing_view_bumps_none_safely():
    _fresh()
    listing = SimpleNamespace(id=11, view_count=None)
    now = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
    assert visit_rules.record_listing_view(listing, user_id=5, now=now) is True
    assert listing.view_count == 1


def test_counting_lives_on_the_view_endpoint_not_the_listing_get():
    """The GET detail never counts (hover preloads would inflate it); the POST endpoint does."""
    api_text = (ROOT / "app" / "api" / "downloads.py").read_text(encoding="utf-8")
    detail_start = api_text.index("def _detail(")
    detail_end = api_text.index("\n@router.", detail_start)
    detail_body = api_text[detail_start:detail_end]
    assert "record_listing_view" not in detail_body
    assert '@router.post("/listings/{listing_id}/view")' in api_text
    view_start = api_text.index("def count_listing_view(")
    view_end = api_text.index("\n@router.", view_start)
    assert "record_listing_view" in api_text[view_start:view_end]


def test_listing_page_fires_the_view_request_and_shows_the_real_count():
    front = ROOT.parents[1] / "RitroHUB.ir" / "frontend"
    page = (front / "src" / "lib" / "components" / "ListingPage.svelte").read_text(encoding="utf-8")
    assert "/view`" in page
    assert "shownViews" in page
    assert "fa(shownViews)" in page and "fa(listing.view_count)" not in page


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all passed")
