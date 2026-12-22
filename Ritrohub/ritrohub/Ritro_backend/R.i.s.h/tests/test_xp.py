"""Headless tests for server-awarded XP (release 8): level curve, duplicates, daily cap."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.base import Base  # noqa: E402
from app.models import User, XpEvent  # noqa: E402
from app.services import levels, xp  # noqa: E402


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def make_user(db, name="xpuser"):
    user = User(username=name, email=f"{name}@example.com", display_name=name,
                password_hash="x", email_verified=True)
    db.add(user)
    db.commit()
    return user


def test_level_curve_stays_the_launcher_curve():
    assert levels.level_for_xp(0) == 1
    assert levels.level_for_xp(49) == 1
    assert levels.level_for_xp(50) == 2
    assert levels.level_for_xp(199) == 2
    assert levels.level_for_xp(200) == 3
    assert levels.level_for_xp(449) == 3
    assert levels.level_for_xp(450) == 4
    assert levels.next_level_xp(1) == 50
    assert levels.next_level_xp(2) == 200
    assert levels.level_start_xp(3) == 200


def test_award_updates_xp_and_level_together(db):
    user = make_user(db)
    assert xp.award(db, user, "rating", "listing", 10) == 5
    db.commit()
    assert user.xp == 5 and user.level == 1
    # Ten first-time ratings reach exactly the level-2 threshold (50 XP).
    for listing_id in range(11, 20):
        assert xp.award(db, user, "rating", "listing", listing_id) == 5
    assert user.xp == 45 and user.level == 1
    assert xp.award(db, user, "favourite", "listing", 99) == 2
    assert xp.award(db, user, "rating", "listing", 100) == 5
    db.commit()
    assert user.xp == 52
    assert user.level == levels.level_for_xp(52) == 2


def test_first_time_actions_are_not_awarded_twice(db):
    user = make_user(db)
    assert xp.award(db, user, "rating", "listing", 7) == 5
    assert xp.award(db, user, "rating", "listing", 7) == 0
    assert xp.award(db, user, "favourite", "listing", 7) == 2
    assert xp.award(db, user, "favourite", "listing", 7) == 0
    assert xp.award(db, user, "report_reviewed", "report", 3) == 5
    assert xp.award(db, user, "report_reviewed", "report", 3) == 0
    assert xp.award(db, user, "feedback_reviewed", "feedback", 4) == 5
    assert xp.award(db, user, "feedback_reviewed", "feedback", 4) == 0
    db.commit()
    assert user.xp == 17
    assert db.query(XpEvent).filter(XpEvent.user_id == user.id).count() == 4


def test_daily_cap_is_100_and_partial_last_award(db):
    user = make_user(db)
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)  # 15:30 Tehran
    # 6 topics = 90 XP, 7th gets only 10 to hit 100, 8th gets 0.
    for index in range(6):
        assert xp.award(db, user, "community_topic", "topic", index, now=now) == 15
    assert xp.award(db, user, "community_topic", "topic", 6, now=now) == 10
    assert xp.award(db, user, "community_topic", "topic", 7, now=now) == 0
    assert xp.award(db, user, "comment", "comment", 1, now=now) == 0
    db.commit()
    assert user.xp == 100
    assert xp.today_xp(db, user, now=now) == 100
    # A duplicate never costs cap space: it simply returns 0.
    assert xp.award(db, user, "community_topic", "topic", 0, now=now) == 0
    assert user.xp == 100
    # The next Tehran day starts fresh.
    tomorrow = now + timedelta(days=1)
    assert xp.award(db, user, "comment", "comment", 2, now=tomorrow) == 10
    db.commit()
    assert user.xp == 110
    assert user.level == levels.level_for_xp(110) == 2


def test_daily_visit_once_per_tehran_day(db):
    user = make_user(db)
    # 20:30 UTC on 18 Dec is 00:00 Tehran on 19 Dec (Tehran = UTC+3:30).
    evening = datetime(2026, 12, 18, 20, 30, tzinfo=timezone.utc)
    assert xp.award_daily_visit(db, user, now=evening) == 1
    db.commit()
    assert xp.award_daily_visit(db, user, now=evening + timedelta(hours=2)) == 0
    assert xp.award_daily_visit(db, user, now=evening + timedelta(days=1)) == 1
    db.commit()
    assert user.xp == 2


def test_summary_reports_level_next_threshold_and_last_ten(db):
    user = make_user(db)
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    for index in range(12):
        # Distinct days so the cap never blocks, and distinct refs.
        xp.award(db, user, "comment", "comment", index,
                 now=now - timedelta(days=index))
    db.commit()
    data = xp.summary(db, user, now=now)
    assert data["xp"] == 120
    assert data["level"] == levels.level_for_xp(120) == 2
    assert data["next_level_xp"] == 200
    assert data["daily_cap"] == 100
    assert len(data["events"]) == 10
    assert all(event["kind_label"] == "گذاشتن نظر" and event["points"] == 10
               for event in data["events"])
    # Newest first.
    assert data["events"][0]["ref_id"] == 0
    assert data["events"][-1]["ref_id"] == 9


def test_unknown_kind_is_refused(db):
    user = make_user(db)
    with pytest.raises(ValueError):
        xp.award(db, user, "free_money", "x", 1)
    assert user.xp == 0
