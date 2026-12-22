"""Pure tests for release 101 (no database, no network, no pytest required).

Covers: staff automatic unlimited Pro, the lowered upload/image limits and WebP quality,
the download-link checker (mods over 20 MB by link, no video links), strict image-link
validation before saving, and the orphan-file cleanup sweep.
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import downloads as download_rules  # noqa: E402
from app.services import image_mirror, link_check, orphan_files, pro, webp_media  # noqa: E402
from app.services import profiles  # noqa: E402


def test_staff_accounts_are_pro_automatically_without_db_row():
    member = SimpleNamespace(is_pro=False, pro_expires_at=None, role="member")
    assert pro.is_pro(member) is False
    assert pro.is_staff_pro(member) is False
    for role in ("content_admin", "admin", "owner"):
        user = SimpleNamespace(is_pro=False, pro_expires_at=None, role=role)
        assert pro.is_pro(user) is True, role
        assert pro.is_staff_pro(user) is True
    # A staff account whose stored expiry is in the past is still Pro (no expiry).
    from datetime import datetime, timedelta, timezone
    expired = SimpleNamespace(is_pro=True, role="admin",
                              pro_expires_at=datetime.now(timezone.utc) - timedelta(days=5))
    assert pro.is_pro(expired) is True
    assert pro.is_pro(None) is False


def test_limits_and_webp_quality_are_lowered():
    assert webp_media.WEBP_QUALITY == 70
    assert webp_media.COVER_MAX_SIDE == 512
    assert webp_media.GALLERY_MAX_SIDE == 1280
    assert webp_media.AVATAR_MAX_SIDE == 256
    assert download_rules.MAX_IMAGES == 6
    assert download_rules.MAX_COMPANIES == 2
    assert download_rules.MAX_TAGS == 8
    assert download_rules.MAX_PINNED == 6
    editions_src = (Path(__file__).resolve().parents[1] / "app" / "services" / "editions.py").read_text(encoding="utf-8")
    assert "MAX_EDITIONS = 6" in editions_src
    assert profiles.PINNED_MAX == 4
    assert link_check.MAX_FILE_UPLOAD_BYTES == 20 * 1024 * 1024
    assert link_check.MAX_FILE_UPLOAD_MB == 20


def test_to_webp_resizes_and_encodes_at_quality_70():
    from PIL import Image
    source = io.BytesIO()
    Image.new("RGB", (2000, 1000), (120, 140, 60)).save(source, format="PNG")
    raw = source.getvalue()
    default = webp_media.to_webp(raw)
    assert default.extension == "webp" and default.width == 1280 and default.height == 640
    cover = webp_media.to_webp(raw, max_side=webp_media.COVER_MAX_SIDE)
    assert cover.width == 512 and cover.height == 256
    avatar = webp_media.to_webp(raw, max_side=webp_media.AVATAR_MAX_SIDE)
    assert avatar.width == 256 and avatar.height == 128
    assert webp_media.image_size(raw) == (2000, 1000)


def test_video_links_are_refused_and_file_size_rule():
    assert link_check.is_video_link("https://example.com/game.Trailer.MP4?x=1") is True
    assert link_check.is_video_link("https://www.youtube.com/watch?v=abc") is True
    assert link_check.is_video_link("https://aparat.com/v/xyz") is True
    assert link_check.is_video_link("https://example.com/mod.zip") is False
    assert link_check.is_video_link("/data/uploads/listings/a.webp") is False
    assert link_check.file_too_big_for_upload(20 * 1024 * 1024) is False
    assert link_check.file_too_big_for_upload(20 * 1024 * 1024 + 1) is True
    # Downloads rules refuse video links in image refs and download parts.
    for bad in ("https://cdn.example.com/clip.mp4", "https://youtu.be/xyz"):
        try:
            download_rules.validate_image_ref(bad, field="images")
        except download_rules.DownloadValidationError:
            pass
        else:
            raise AssertionError(f"video image link accepted: {bad}")
        try:
            download_rules.normalize_parts([{"url": bad}])
        except download_rules.DownloadValidationError:
            pass
        else:
            raise AssertionError(f"video download part accepted: {bad}")


def test_download_link_checker_head_get_rules():
    public = lambda host: True
    private = lambda host: False
    ok = link_check.check_download_link(
        "https://files.example.org/mod.zip", resolve_host=public,
        probe=lambda url: {"status": 200, "headers": {"content-type": "application/zip",
                                                      "content-length": "31457280"}})
    assert ok["ok"] is True and ok["size_bytes"] == 31457280
    # HEAD refused, a one-byte range GET answers: still accepted.
    ranged = link_check.check_download_link(
        "https://files.example.org/mod.rar", resolve_host=public,
        probe=lambda url: {"status": 206, "headers": {"content-type": "application/x-rar-compressed",
                                                      "content-range": "bytes 0-0/90000000"}})
    assert ranged["ok"] is True and ranged["size_bytes"] == 90000000
    refused = {
        "html page": {"status": 200, "headers": {"content-type": "text/html; charset=utf-8"}},
        "video type": {"status": 200, "headers": {"content-type": "video/mp4"}},
        "404": {"status": 404, "headers": {}},
        "too big link": {"status": 200, "headers": {"content-type": "application/zip",
                                                    "content-length": str(link_check.MAX_LINK_BYTES + 1)}},
    }
    for name, probe in refused.items():
        outcome = link_check.check_download_link("https://files.example.org/x", resolve_host=public,
                                                 probe=lambda url, p=probe: p)
        assert outcome["ok"] is False, name
        assert outcome["reason"], name
    blocked = link_check.check_download_link("https://files.example.org/mod.zip",
                                             resolve_host=private,
                                             probe=lambda url: {"status": 200, "headers": {}})
    assert blocked["ok"] is False
    video = link_check.check_download_link("https://youtu.be/abc", resolve_host=public,
                                           probe=lambda url: {"status": 200, "headers": {}})
    assert video["ok"] is False and "ویدیو" in video["reason"]


def test_user_image_links_are_validated_and_mirrored_before_saving():
    old = image_mirror.mirror_url
    try:
        def fake_mirror(url, **kwargs):
            if "good" in url:
                return "/data/uploads/mirrored/abc.webp"
            return url
        image_mirror.mirror_url = fake_mirror
        kept = image_mirror.validate_and_mirror_images([
            "https://cdn.example.org/good-cover.png",
            "/data/uploads/listings/local.webp",
        ])
        assert kept == ["/data/uploads/mirrored/abc.webp", "/data/uploads/listings/local.webp"]
        for bad in ("https://cdn.example.org/broken.png", "https://cdn.example.org/clip.mp4"):
            try:
                image_mirror.validate_and_mirror_images([bad])
            except ValueError as exc:
                assert "تصویر" in str(exc) or "ویدیو" in str(exc)
            else:
                raise AssertionError(f"bad image link accepted: {bad}")
    finally:
        image_mirror.mirror_url = old


def test_orphan_cleanup_keeps_referenced_and_recent_files():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        uploads = root / "data" / "uploads"
        (uploads / "listings").mkdir(parents=True)
        (uploads / "profiles").mkdir(parents=True)
        (root / "data" / "ads").mkdir(parents=True)
        (root / "data" / "tmp").mkdir(parents=True)
        old_ts = time.time() - 48 * 3600
        fresh_ts = time.time() - 3600

        def make(path: Path, ts: float):
            path.write_bytes(b"x" * 10)
            os.utime(path, (ts, ts))
            return path

        keep = make(uploads / "listings" / "keep.webp", old_ts)
        orphan = make(uploads / "listings" / "orphan.webp", old_ts)
        recent = make(uploads / "listings" / "just-uploaded.webp", fresh_ts)
        avatar = make(uploads / "profiles" / "a.webp", old_ts)
        ad = make(root / "data" / "ads" / "banner.webp", old_ts)
        temp_old = make(root / "data" / "tmp" / "leftover.bin", old_ts)
        temp_new = make(root / "data" / "tmp" / "working.bin", fresh_ts)

        old_env = os.environ.get("FRONTEND_DIR")
        os.environ["FRONTEND_DIR"] = str(root)
        try:
            class _NoDb:
                def query(self, *args, **kwargs):
                    raise RuntimeError("no database in this test")
            preview = orphan_files.scan_orphans(
                _NoDb(), dry_run=True, now=time.time(),
                extra_keep={"/data/uploads/listings/keep.webp"})
            assert preview["dry_run"] is True
            assert preview["orphan_count"] == 4, preview
            assert preview["kept_referenced"] == 1
            assert preview["kept_recent"] == 2
            for path in (keep, orphan, recent, avatar, ad, temp_old, temp_new):
                assert path.exists()
            paths = {row["path"] for row in preview["orphans"]}
            assert "/data/uploads/listings/orphan.webp" in paths
            assert "/data/ads/banner.webp" in paths
            assert "/data/tmp/leftover.bin" in paths
            assert "/data/uploads/listings/keep.webp" not in paths

            result = orphan_files.scan_orphans(
                _NoDb(), dry_run=False, now=time.time(),
                extra_keep={"/data/uploads/listings/keep.webp"})
            assert result["deleted_count"] == 4
            assert keep.exists() and recent.exists() and temp_new.exists()
            assert not orphan.exists() and not avatar.exists()
            assert not ad.exists() and not temp_old.exists()
            # A second sweep has nothing left to remove.
            again = orphan_files.scan_orphans(
                _NoDb(), dry_run=True, now=time.time(),
                extra_keep={"/data/uploads/listings/keep.webp"})
            assert again["orphan_count"] == 0
        finally:
            if old_env is None:
                os.environ.pop("FRONTEND_DIR", None)
            else:
                os.environ["FRONTEND_DIR"] = old_env
