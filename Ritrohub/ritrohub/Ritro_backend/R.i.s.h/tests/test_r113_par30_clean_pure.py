"""Pure tests for release 113: whole-crawler Par30 cleaning, editions and versioning.

No database, no network, no pytest required. Run
``python tests/test_r113_par30_clean_pure.py`` or ``pytest tests/test_r113_par30_clean_pure.py``.
Covers: description cleaning on the real Primal Pursuit sample (boilerplate, related-games
promo, English blurb, mojibake), unique labelled requirement lines (inline colon-labelled
Steam text, repeated values deduped), download editions as version + crack + size with
same-edition parts merged, archive password / «راهنمای سریع» notes, version detection
(v1.x / Update N / Build N / نسخه), the JSON importer using all of it, the crawler draft
path, company-logo quality gating (tiny / near-black / blank skipped) and the frontend
letter tile for a missing company logo.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT.parents[1]
sys.path.insert(0, str(ROOT))

from app.services import companies, link_import, par30_json_import as svc  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "par30_primal_pursuit.json"


def _sample() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_primal_pursuit_description_cleaned_to_paragraphs():
    rec = _sample()
    clean = link_import.clean_description_paragraphs(rec["description"])
    paragraphs = clean.split("\n\n")
    assert len(paragraphs) == 3
    assert all(len(item) > 80 for item in paragraphs)
    # Real Persian description survives; mojibake and boilerplate are gone.
    assert "Primal Pursuit" in paragraphs[0] and "حیوانات" in paragraphs[0]
    for bad in ("Ø", "Ù", "IDM", "FlashGet", "Winrar", "CRC", "par30game.ir",
                "فرم شکایت", "گزارش مشکل", "حداقل سیستم", "تصاویری از محیط بازی",
                "در ادامه برای دانلود", "همراه باشید", "برای کامپیوتر",
                "پیشنهاد می‌کنیم بازی‌های", "A wild and wacky animal racer"):
        assert bad not in clean, bad
    # English blurb is dropped (it sat after the screens heading), not duplicated.
    assert clean.count("A wild and wacky") == 0


def test_fix_mojibake_and_dedupe_paragraphs():
    mojibake = "Ø¯Ø§Ù†Ù„ÙˆØ¯ Ø¨Ø§Ø²ÛŒ"
    assert link_import.fix_mojibake(mojibake) == "دانلود بازی"
    text = ("This is a long enough English paragraph that describes the game world and its races in detail.\n"
            "متن فارسی کافی برای اینکه به عنوان پاراگراف پذیرفته شود و تکراری نباشد اینجا نوشته شده است.\n"
            "This is a long enough English paragraph that describes the game world and its races in detail.\n"
            "متن فارسی کافی برای اینکه به عنوان پاراگراف پذیرفته شود و تکراری نباشد اینجا نوشته شده است.")
    cleaned = link_import.clean_description_paragraphs(text)
    assert cleaned.count("English paragraph") == 1
    assert cleaned.count("متن فارسی کافی") == 1
    # Description starts after an explicit «توضیحات» heading.
    headed = "مطلب تبلیغاتی کوتاه درباره چیزی که ربطی به توضیح بازی ندارد.\nتوضیحات:\n" + \
        "این یک پاراگراف واقعی درباره داستان و گیم‌پلی بازی است که باید بماند."
    assert "تبلیغاتی" not in link_import.clean_description_paragraphs(headed)
    assert "پاراگراف واقعی" in link_import.clean_description_paragraphs(headed)


def test_requirements_inline_parse_and_unique_lines():
    rec = _sample()
    min_text, rec_text = link_import.par30_requirement_sections(rec["description"])
    fields = link_import.parse_requirements(min_text)
    assert fields == {
        "os": "Windows 7",
        "processor": "64 bit",
        "memory": "2 GB RAM",
        "graphics": "Intel HD 4000 Series",
        "directx": "Version 11",
        "network": "Broadband Internet connection",
        "storage": "3 GB available space",
    }
    assert "and operating system" not in link_import.format_requirements(fields)
    lines = link_import.format_requirements(fields).split("\n")
    assert lines == [
        "OS: Windows 7", "Processor: 64 bit", "Memory: 2 GB RAM",
        "Graphics: Intel HD 4000 Series", "DirectX: Version 11",
        "Network: Broadband Internet connection", "Storage: 3 GB available space",
    ]
    # Repeated fragments across minimum and recommended are dropped.
    block = ("OS: Windows 10\nProcessor: i5\nMemory: 8 GB RAM\nGraphics: GTX 1060\n"
             "Storage: 20 GB\nMemory: 8 GB RAM")
    parsed = link_import.parse_requirements(block)
    assert parsed["memory"] == "8 GB RAM" and list(parsed).count("memory") == 1
    rec_parsed = link_import.dedupe_requirement_fields(
        {"os": "Windows 11", "memory": "8 GB RAM", "storage": "20 GB",
         "graphics": "GTX 1060", "processor": "i7"}, previous=parsed)
    assert "memory" not in rec_parsed and "storage" not in rec_parsed and "graphics" not in rec_parsed
    assert rec_parsed["os"] == "Windows 11" and rec_parsed["processor"] == "i7"


def test_version_crack_size_detection():
    assert link_import.detect_version("ElAmigos (v1.0)") == "v1.0"
    assert link_import.detect_version("Game Update 5 Repack") == "Update 5"
    assert link_import.detect_version("Build 1234567") == "Build 1234567"
    assert link_import.detect_version("نسخه ۱.۴ بازی") == "v1.4"
    assert link_import.detect_version("part1 of 3") == ""
    assert link_import.detect_crack("https://dl.example.org/game-DARKSiDERS.part1.rar") == "DARKSiDERS"
    assert link_import.detect_crack("https://dl.example.org/Game-RUNE.rar") == "RUNE"
    assert link_import.detect_crack("FitGirl repack") == "FitGirl"
    assert link_import.detect_crack("ElAmigos (v1.0)") == "ElAmigos"
    assert link_import.detect_crack("CODEX") == "CODEX"
    assert link_import.detect_crack("Goldberg") == "Goldberg"
    assert link_import.detect_crack("OnlineFix me") == "OnlineFix"
    assert link_import.detect_crack("plain file.rar") == ""
    assert link_import.detect_size("حجم: 1.55 گیگابایت") == "1.55 GB"
    assert link_import.detect_size("600 MB") == "600 MB"
    assert link_import.edition_label("v1.2", "RUNE", "3 GB") == "v1.2 - RUNE - 3 GB"
    assert link_import.edition_label("", "FitGirl", "") == "FitGirl"
    assert link_import.edition_label("", "", "", fallback="نسخه کامل") == "نسخه کامل"


def test_download_links_editions_merge_same_version_and_crack():
    rec = {
        "name": "Edition Game",
        "url": "https://par30games.net/1/edition-game/",
        "description": "توضیح بازی برای تست کافی است و اینجا قرار دارد.",
        "download_links": [
            {"version": "DARKSiDERS (v1.2)", "size": "3 GB",
             "urls": ["https://dl.example.org/eg-DARKSiDERS.part1.rar"]},
            {"version": "v1.2 DARKSiDERS", "urls": ["https://dl.example.org/eg-DARKSiDERS.part2.rar"]},
            {"version": "RUNE Update 3", "urls": ["https://dl.example.org/eg-RUNE.rar"]},
            {"version": "", "urls": ["https://dl.example.org/eg-OnlineFix.zip"]},
            {"version": "old", "urls": ["https://dl.example.org/trailer.mp4"]},
        ],
    }
    parts, source, skipped = svc.download_links_to_parts(rec)
    assert source == "download_links" and skipped == 1
    labels = [part["label"] for part in parts]
    assert labels == [
        "v1.2 - DARKSiDERS - 3 GB - پارت 1",
        "v1.2 - DARKSiDERS - 3 GB - پارت 2",
        "Update 3 - RUNE",
        "OnlineFix",
    ]
    version, _entries = svc._describe_download_groups(rec)
    assert version == "v1.2 - DARKSiDERS - 3 GB"


def test_password_and_quick_guide_notes():
    rec = _sample()
    notes = link_import.par30_notes(rec["description"])
    assert notes["password"] == "www.par30game.ir"
    assert notes["notes"] == ""
    text = ("توضیح کوتاه.\nراهنمای سریع:\nابتدا فایل‌ها را از حالت فشرده خارج کنید\n"
            "کلمه رمز جهت بازگشایی فایل فشرده عبارت www.par30game.ir می باشد.\n"
            "گزارش مشکل (الزامی)")
    got = link_import.par30_notes(text)
    assert got["password"] == "www.par30game.ir"
    assert got["notes"] == "ابتدا فایل‌ها را از حالت فشرده خارج کنید"
    footer = link_import.append_notes_footer("بدنه", got["notes"])
    assert footer.endswith("راهنمای سریع:\nابتدا فایل‌ها را از حالت فشرده خارج کنید")


def test_read_par30_post_html_groups_merge_and_notes():
    html = """
    <html><body><article><h1>دانلود بازی Sample Race برای کامپیوتر</h1>
      <div class="entry-content">
        <p>دانلود بازی Sample Race برای کامپیوتر</p>
        <p>این یک توضیح طولانی و واقعی از بازی Sample Race است که مسابقه‌ای در دنیای باستانی دارد.</p>
        <p>پاراگراف دوم درباره گیم‌پلی و حالت‌های چندنفره بازی با جزئیات کامل توضیح می‌دهد.</p>
        <p>حداقل سیستم مورد نیاز :</p>
        <p>OS: Windows 10 Processor: i5 Memory: 8 GB RAM Graphics: GTX 1060 Storage: 20 GB</p>
        <p>تصاویری از محیط بازی :</p>
        <p>English blurb about the game that should not be in the description.</p>
        <p>اگر نرم افزار مدیریت دانلود ندارید از IDM استفاده کنید.</p>
        <p>کلمه رمز جهت بازگشایی فایل فشرده عبارت www.par30game.ir می باشد.</p>
        <p>راهنمای سریع:</p>
        <p>فایل‌ها را در یک پوشه خارج کنید</p>
      </div>
      <div class="buttondl-tab"><div class="tab-content">
        <div><b data-title="نسخه v1.0 DARKSiDERS">DARKSiDERS</b>
          <a href="https://dl.par30game.ir/race-v1.0-DARKSiDERS.part1.rar">دانلود</a></div>
        <div><b data-title="DARKSiDERS v1.0">part 2</b>
          <a href="https://dl.par30game.ir/race-v1.0-DARKSiDERS.part2.rar">دانلود</a></div>
        <div><b data-title="FitGirl Repack">FitGirl</b>
          <a href="https://dl.par30game.ir/race-FitGirl.rar">دانلود</a></div>
      </div></div>
    </article></body></html>""".encode("utf-8")
    post = link_import.read_par30_post(html, "text/html; charset=utf-8",
                                       "https://par30games.net/9/sample-race/")
    assert post["title"] == "Sample Race"
    assert "توضیح طولانی و واقعی" in post["description"]
    assert "English blurb" not in post["description"]
    assert "IDM" not in post["description"]
    assert post["requirements_min"].split("\n") == [
        "OS: Windows 10", "Processor: i5", "Memory: 8 GB RAM",
        "Graphics: GTX 1060", "Storage: 20 GB",
    ]
    assert post["archive_password"] == "www.par30game.ir"
    assert "راهنمای سریع" in post["body"]
    assert "فایل‌ها را در یک پوشه خارج کنید" in post["body"]
    groups = post["download_groups"]
    assert len(groups) == 2
    assert groups[0]["label"] == "v1.0 - DARKSiDERS"
    assert len(groups[0]["urls"]) == 2
    assert groups[1]["label"] == "FitGirl"
    labels = [part["label"] for part in post["download_parts"]]
    assert labels == ["دانلود v1.0 - DARKSiDERS (1)", "دانلود v1.0 - DARKSiDERS (2)",
                      "دانلود FitGirl"]
    assert post["version"] == "v1.0 - DARKSiDERS"


def test_json_import_primal_pursuit_sample():
    rec = _sample()
    result = svc.normalize_record(rec)
    assert result["ok"] is True, result["error"]
    payload = result["payload"]
    body = payload["body"]
    paragraphs = [p for p in body.split("\n\n") if p.strip()]
    assert len(paragraphs) >= 3
    assert "Ø" not in body and "IDM" not in body and "حداقل سیستم" not in body
    assert "Form" not in body and "فرم شکایت" not in body
    assert payload["archive_password"] == "www.par30game.ir"
    req = payload["requirements_min"]
    lines = req.split("\n")
    assert lines == [
        "سیستم عامل: Windows 7", "پردازنده: 64 bit", "حافظه: 2 GB RAM",
        "کارت گرافیک: Intel HD 4000 Series", "DirectX: Version 11",
        "شبکه: Broadband Internet connection", "فضای ذخیره‌سازی: 3 GB available space",
    ]
    assert "and operating system" not in req
    assert len(lines) == len(set(line.lower() for line in lines))
    assert payload["requirements_recommended"] == ""
    assert payload["version"] == ""
    assert "Primal Pursuit" in payload["summary"]


def test_json_import_steam_enrichment_tags_and_company():
    rec = _sample()
    lookup = {
        "ok": True,
        "genres": ["Casual", "Indie", "Racing"],
        "developers": ["Example Studio"],
        "publishers": ["Example Studio"],
        "header_image": "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/773440/header.jpg",
    }
    result = svc.normalize_record(rec, steam_lookup=lookup)
    payload = result["payload"]
    assert payload["tags"][:3] == ["Casual", "Indie", "Racing"]
    assert payload["companies"][0]["name"] == "Example Studio"
    assert payload["companies"][0]["logo"].endswith("header.jpg")


def _image_bytes(width, height, color, *, noise=False, transparent=False):
    from PIL import Image
    mode = "RGBA" if transparent else "RGB"
    if transparent:
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    else:
        img = Image.new(mode, (width, height), color)
    if noise and not transparent:
        px = img.load()
        for x in range(width):
            for y in range(height):
                if ((x // 24) + (y // 24)) % 2 == 0:
                    px[x, y] = (255 - color[0], 255 - color[1], 255 - color[2])
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_company_logo_quality_and_verified_pick():
    good = _image_bytes(616, 353, (40, 80, 200), noise=True)
    assert companies.logo_quality_ok(good) is True
    assert companies.logo_quality_ok(_image_bytes(80, 40, (40, 80, 200))) is False  # tiny
    assert companies.logo_quality_ok(_image_bytes(616, 353, (4, 4, 4))) is False  # flat/near-black
    from PIL import Image
    dark_img = Image.new("RGB", (616, 353), (10, 10, 12))
    dpx = dark_img.load()
    for x in range(616):
        for y in range(353):
            if ((x // 24) + (y // 24)) % 2 == 0:
                dpx[x, y] = (18, 18, 20)
    dark_buf = io.BytesIO()
    dark_img.save(dark_buf, format="PNG")
    assert companies.logo_quality_ok(dark_buf.getvalue()) is False  # low contrast dark
    assert companies.logo_quality_ok(_image_bytes(616, 353, (0, 0, 0), transparent=True)) is False
    assert companies.logo_quality_ok(b"not-an-image") is False

    lookup = {
        "developers": ["Studio X"],
        "capsule_imagev5": "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/1/capsule_616x353.jpg",
        "header_image": "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/1/header.jpg",
        "logo_url": "https://cdn.cloudflare.steamstatic.com/steam/apps/1/logo.png",
    }
    tiny = _image_bytes(120, 60, (20, 20, 20))

    def fetch_skip_first(url):
        if "capsule_616x353" in url:
            return tiny  # too small -> skipped
        if url.endswith("header.jpg"):
            return good
        return None

    entries = companies.steam_company_entries(lookup, fetch=fetch_skip_first)
    assert entries[0]["logo"].endswith("header.jpg")
    # Nothing passes -> the logo stays empty so the frontend draws a letter tile.
    entries = companies.steam_company_entries(lookup, fetch=lambda url: tiny)
    assert entries[0]["logo"] == ""
    # A placeholder-looking URL is never picked.
    placeholder = dict(lookup, capsule_imagev5="https://shared.akamai.steamstatic.com/x/placeholder.png")
    entries = companies.steam_company_entries(placeholder)
    assert "placeholder" not in entries[0]["logo"]


def test_crawler_and_frontend_wiring():
    crawler = (ROOT / "app" / "api" / "steam_crawler.py").read_text(encoding="utf-8")
    for needle in ("post.get(\"body\")", "archive_password", "companies.fetch_logo_bytes",
                   "post.get(\"version\")"):
        assert needle in crawler, needle
    service = (ROOT / "app" / "services" / "par30_json_import.py").read_text(encoding="utf-8")
    for needle in ("clean_description_paragraphs", "par30_notes", "_merged_requirements",
                   "detect_version", "detect_crack", "steam_lookup_fn", "archive_password"):
        assert needle in service, needle
    listing = (BUILD / "RitroHUB.ir" / "frontend" / "src" / "lib" / "components" /
               "ListingPage.svelte").read_text(encoding="utf-8")
    directory = (BUILD / "RitroHUB.ir" / "frontend" / "src" / "lib" / "components" /
                 "DirectoryView.svelte").read_text(encoding="utf-8")
    assert "company-letter" in listing and "initialFor(company.name)" in listing
    assert "chip-letter" in directory and "initialFor(row.name)" in directory


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items())
             if name.startswith("test_") and callable(value)]
    for fn in tests:
        fn()
        print("ok", fn.__name__)
