"""Pure tests for release 106: only the main cover is mirrored onto this server.

No database, no network, no pytest required. Default (RIT_MIRROR_IMAGES unset/0):
* validate_and_mirror_images mirrors only the first image (the cover) and keeps the
  gallery's original remote URLs (still checking they are real images, not video);
* mirror_optional (logos, backgrounds, avatars, site content) keeps the remote URL;
* mirror_urls (GameBanana import) mirrors only the first image;
* mirror_external_images (bulk script) touches only each listing's images[0];
* RIT_MIRROR_IMAGES=1 restores the full mirroring behaviour.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import image_mirror  # noqa: E402


def _flag(value):
    if value is None:
        os.environ.pop(image_mirror.MIRROR_IMAGES_ENV, None)
    else:
        os.environ[image_mirror.MIRROR_IMAGES_ENV] = value


def test_mirror_flag_defaults_to_off():
    old = os.environ.get(image_mirror.MIRROR_IMAGES_ENV)
    try:
        _flag(None)
        assert image_mirror.mirror_all_enabled() is False
        _flag("0")
        assert image_mirror.mirror_all_enabled() is False
        _flag("1")
        assert image_mirror.mirror_all_enabled() is True
        _flag("true")
        assert image_mirror.mirror_all_enabled() is True
    finally:
        _flag(old)


def test_cover_only_default_keeps_gallery_remote_and_flag_restores_mirroring():
    old_flag = os.environ.get(image_mirror.MIRROR_IMAGES_ENV)
    old_mirror = image_mirror.mirror_url
    old_validate = image_mirror.validate_remote_image
    try:
        calls = []

        def fake_mirror(url, **kwargs):
            calls.append(url)
            return "/data/uploads/mirrored/abc.webp"

        image_mirror.mirror_url = fake_mirror
        image_mirror.validate_remote_image = lambda url, **kw: True

        _flag(None)
        gallery = [
            "https://cdn.example.org/cover.png",
            "https://cdn.example.org/shot1.png",
            "https://cdn.example.org/shot2.png",
        ]
        kept = image_mirror.validate_and_mirror_images(gallery)
        assert kept[0] == "/data/uploads/mirrored/abc.webp"
        assert kept[1:] == gallery[1:]
        assert calls == [gallery[0]]

        # A bad gallery link is still refused (checked without storing).
        image_mirror.validate_remote_image = lambda url, **kw: False
        try:
            image_mirror.validate_and_mirror_images(gallery)
        except ValueError as exc:
            assert "تصویر" in str(exc)
        else:
            raise AssertionError("bad gallery image accepted")

        # The flag turns full mirroring back on.
        image_mirror.validate_remote_image = lambda url, **kw: True
        _flag("1")
        calls.clear()
        kept_all = image_mirror.validate_and_mirror_images(gallery)
        assert calls == gallery
        assert all(value.startswith("/data/uploads/mirrored/") for value in kept_all)
    finally:
        image_mirror.mirror_url = old_mirror
        image_mirror.validate_remote_image = old_validate
        _flag(old_flag)


def test_optional_and_list_helpers_are_cover_only_by_default():
    old_flag = os.environ.get(image_mirror.MIRROR_IMAGES_ENV)
    old_mirror = image_mirror.mirror_url
    try:
        image_mirror.mirror_url = lambda url, **kw: "/data/uploads/mirrored/abc.webp"
        _flag(None)
        remote = "https://cdn.example.org/logo.png"
        assert image_mirror.mirror_optional(remote) == remote
        assert image_mirror.mirror_urls([remote, "https://cdn.example.org/2.png"]) == [
            "/data/uploads/mirrored/abc.webp", "https://cdn.example.org/2.png"]
        _flag("1")
        assert image_mirror.mirror_optional(remote) == "/data/uploads/mirrored/abc.webp"
        assert image_mirror.mirror_urls([remote, "https://cdn.example.org/2.png"]) == [
            "/data/uploads/mirrored/abc.webp", "/data/uploads/mirrored/abc.webp"]
    finally:
        image_mirror.mirror_url = old_mirror
        _flag(old_flag)


def test_source_wiring():
    root = Path(__file__).resolve().parents[1]
    mirror_src = (root / "app/services/image_mirror.py").read_text(encoding="utf-8")
    for needle in ('MIRROR_IMAGES_ENV = "RIT_MIRROR_IMAGES"', "def mirror_all_enabled",
                   "cover_only = not mirror_all_enabled()", "def validate_remote_image"):
        assert needle in mirror_src, needle
    for rel in ("app/api/link_import.py", "app/api/steam_crawler.py"):
        src = (root / rel).read_text(encoding="utf-8")
        assert "mirror_all_enabled()" in src, rel
