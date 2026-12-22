"""Headless tests for the removed comment auto-delete rule (18 December 2026)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import comment_lifecycle  # noqa: E402


def test_should_purge_is_always_false():
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    ancient = now - timedelta(days=400)
    newer = now - timedelta(days=1)
    # Oldest possible zero-star comment with every exemption switched off.
    assert comment_lifecycle.should_purge(
        age_anchor_at=ancient, created_at=ancient, now=now, star_count=0,
        kept=False, pinned=False, author_is_staff=False, has_reply=False,
        listing_created_at=ancient,
    ) is False
    # A fresh comment, a kept one, a staff one: none may ever be purged either.
    for anchor in (ancient, newer, None):
        assert comment_lifecycle.should_purge(
            age_anchor_at=anchor, created_at=anchor, now=now,
        ) is False
    assert comment_lifecycle.should_purge(
        age_anchor_at=ancient, created_at=ancient, now=now, star_count=5,
        kept=True, pinned=True, author_is_staff=True, has_reply=True,
        listing_created_at=ancient,
    ) is False
    assert comment_lifecycle.AUTO_PURGE_ENABLED is False


def test_sweep_preview_and_purge_are_no_ops():
    assert comment_lifecycle.purge_preview(None) == []
    assert comment_lifecycle.maybe_sweep(None) is None
    assert comment_lifecycle.purge(None) == {"dry_run": False, "deleted": 0, "items": []}
    assert comment_lifecycle.purge(None, dry_run=True) == {
        "dry_run": True, "deleted": 0, "items": []}
