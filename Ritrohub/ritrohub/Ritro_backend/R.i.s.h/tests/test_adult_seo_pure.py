"""Pure checks for release 102: the 18+ flag heuristic and the SEO surface.

No database, no network, no pytest needed: run ``python tests/test_adult_seo_pure.py``.
The heuristic is exercised on synthetic Pillow images; the API/frontend wiring is checked
as source text because the installed SQLAlchemy here is 1.4 while the app targets 2.x.
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT.parent.parent / "RitroHUB.ir" / "frontend"
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from app.services import adult  # noqa: E402


def _png(color, size=(64, 64)) -> bytes:
    image = Image.new("RGB", size, color)
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def _half_image(color, size=(64, 64)) -> bytes:
    image = Image.new("RGB", size, (20, 20, 20))
    for x in range(size[0] // 2):
        for y in range(size[1]):
            image.putpixel((x, y), color)
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def test_skin_pixel_rule_is_conservative():
    assert adult.is_skin_pixel(224, 172, 105) is True
    assert adult.is_skin_pixel(240, 190, 160) is True
    # White, black, grey, blue, green and pure red never read as skin.
    for r, g, b in [(255, 255, 255), (0, 0, 0), (128, 128, 128), (30, 80, 200), (40, 180, 60), (200, 20, 20)]:
        assert adult.is_skin_pixel(r, g, b) is False, (r, g, b)


def test_analyze_bytes_flags_skin_heavy_image_and_not_others():
    skin = adult.analyze_bytes(_png((224, 172, 105)))
    assert skin["ok"] is True and skin["is_adult"] is True
    assert skin["skin_ratio"] >= adult.SKIN_RATIO_THRESHOLD

    blue = adult.analyze_bytes(_png((30, 80, 200)))
    assert blue["ok"] is True and blue["is_adult"] is False and blue["skin_ratio"] == 0.0

    black = adult.analyze_bytes(_png((0, 0, 0)))
    assert black["ok"] is True and black["is_adult"] is False

    mixed = adult.analyze_bytes(_half_image((224, 172, 105)))
    # Half the frame is skin: below the 0.42 threshold, so not flagged.
    assert mixed["ok"] is True and 0.4 <= mixed["skin_ratio"] <= 0.6

    broken = adult.analyze_bytes(b"not an image")
    assert broken["ok"] is False and broken["is_adult"] is False
    assert adult.analyze_bytes(b"")["ok"] is False


def test_local_path_stays_inside_the_root(tmp_path):
    (tmp_path / "data" / "uploads").mkdir(parents=True)
    good = tmp_path / "data" / "uploads" / "cover.webp"
    good.write_bytes(_png((224, 172, 105)))
    assert adult.local_path("/data/uploads/cover.webp", roots=[tmp_path]) == good.resolve()
    assert adult.local_path("/data/uploads/missing.webp", roots=[tmp_path]) is None
    assert adult.local_path("https://example.org/x.png", roots=[tmp_path]) is None
    assert adult.local_path("/data/../../etc/passwd", roots=[tmp_path]) is None


def test_evaluate_and_apply_keep_a_manual_flag(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.png").write_bytes(_png((30, 80, 200)))

    class Row:
        images = ["/data/a.png"]
        is_adult = False
        adult_source = ""
        adult_score = 0.0
        adult_checked_at = None

    row = Row()
    result = adult.evaluate_listing(row, roots=[tmp_path])
    assert result["checked"] == 1 and result["is_adult"] is False
    assert adult.apply_auto_flag(row, roots=[tmp_path]) is False
    assert row.adult_checked_at is not None

    row.adult_source = "manual"
    row.is_adult = True
    # A later automatic pass never overrides the staff decision.
    assert adult.apply_auto_flag(row, roots=[tmp_path]) is True
    assert row.is_adult is True and row.adult_source == "manual"

    row.adult_source = "manual"
    row.is_adult = False
    assert adult.apply_auto_flag(row, roots=[tmp_path]) is False


def test_migration_and_wiring_are_present():
    migration = (ROOT / "alembic/versions/0074_listing_adult_flag.py").read_text(encoding="utf-8")
    assert 'revision = "0074_listing_adult_flag"' in migration
    assert 'down_revision = "0073_profiles_and_steam_crawler"' in migration
    for name in ("is_adult", "adult_source", "adult_score", "adult_checked_at"):
        assert name in migration

    models = (ROOT / "app/models/models.py").read_text(encoding="utf-8")
    assert "is_adult: Mapped[bool]" in models
    assert "adult_checked_at" in models

    downloads = (ROOT / "app/api/downloads.py").read_text(encoding="utf-8")
    assert '"is_adult": bool(getattr(row, "is_adult", False))' in downloads
    assert '@router.patch("/admin/downloads/{listing_id}/adult")' in downloads
    assert '@router.post("/admin/downloads/adult-scan")' in downloads
    assert "adult_service.apply_auto_flag(row)" in downloads

    feed = (ROOT / "app/services/feed.py").read_text(encoding="utf-8")
    assert '"is_adult": bool(getattr(row, "is_adult", False))' in feed
    account = (ROOT / "app/api/account.py").read_text(encoding="utf-8")
    assert '"is_adult": bool(getattr(listing, "is_adult", False))' in account


def test_frontend_adult_surface_and_seo_are_wired():
    seo = (SITE / "src/lib/seo.ts").read_text(encoding="utf-8")
    for needle in ("listingFaqLd", "listingHowToLd", "listingKeywords", "listingHeadTitle",
                   "listingHeadDescription", "absAlternate", "FAQPage", "HowTo", "VideoGame"):
        assert needle in seo, needle
    # AggregateRating still only emitted from real votes.
    assert "aggregateRating" in seo and "if (!count || !(average > 0)) return null;" in seo

    seo_svelte = (SITE / "src/lib/components/Seo.svelte").read_text(encoding="utf-8")
    assert 'name="keywords"' in seo_svelte
    assert 'hreflang="fa-IR"' in seo_svelte and 'hreflang="en"' in seo_svelte
    assert "og:locale:alternate" in seo_svelte

    listing_page = (SITE / "src/lib/components/ListingPage.svelte").read_text(encoding="utf-8")
    assert "listingFaqLd(listing)" in listing_page
    assert "listingHowToLd(listing)" in listing_page
    assert "keywords={headKeywords}" in listing_page
    assert "محتوای +۱۸" in listing_page

    # Release 104: the single portrait tile and the single list row carry the 18+ blur.
    for name in ("PortraitTile.svelte", "ListRow.svelte"):
        text = (SITE / "src/lib/components" / name).read_text(encoding="utf-8")
        assert "adultBlurred" in text and "محتوای +۱۸" in text, name

    adult_module = (SITE / "src/lib/adult.svelte.ts").read_text(encoding="utf-8")
    assert "showAdult: false" in adult_module and "ritro_show_adult" in adult_module
    account = (SITE / "src/routes/account/+page.svelte").read_text(encoding="utf-8")
    # Release 104: the always-show 18+ setting was removed from the account; the blur
    # and the per-cover click reveal stay.
    assert "setShowAdult" not in account and "نمایش تصاویر محتوای +۱۸" not in account

    sitemap = (SITE / "src/routes/sitemap.xml/+server.ts").read_text(encoding="utf-8")
    assert "MAX_LISTINGS = 30000" in sitemap and "/api/tags?limit=2000" in sitemap
    layout = (SITE / "src/routes/+layout.server.ts").read_text(encoding="utf-8")
    assert "searchParams.get('lang')" in layout


if __name__ == "__main__":
    import tempfile

    tests = [
        test_skin_pixel_rule_is_conservative,
        test_analyze_bytes_flags_skin_heavy_image_and_not_others,
        test_migration_and_wiring_are_present,
        test_frontend_adult_surface_and_seo_are_wired,
    ]
    for fn in tests:
        fn()
        print("ok", fn.__name__)
    with tempfile.TemporaryDirectory() as tmp:
        test_local_path_stays_inside_the_root(Path(tmp))
        print("ok test_local_path_stays_inside_the_root")
    with tempfile.TemporaryDirectory() as tmp:
        test_evaluate_and_apply_keep_a_manual_flag(Path(tmp))
        print("ok test_evaluate_and_apply_keep_a_manual_flag (tmp)")
    print("all pure checks passed")
