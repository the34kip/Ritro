"""Headless tests for user content submissions, the +25 XP rule and the 5-edition cap (release 29)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.base import Base  # noqa: E402
from app.models import User, XpEvent  # noqa: E402
from app.services import editions, xp  # noqa: E402
from app.services.downloads import DownloadValidationError  # noqa: E402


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


def make_user(db, name="subuser"):
    user = User(username=name, email=f"{name}@example.com", display_name=name,
                password_hash="x", email_verified=True)
    db.add(user)
    db.commit()
    return user


def sample_submission(**overrides):
    data = {
        "kind": "game",
        "title": "بازی نمونه برای آزمایش",
        "description": "این یک توضیح کافی برای تست ارسال محتواست.",
        "links": ["https://example.com/download/part-1"],
        "source_name": "P30Day",
        "source_url": "https://example.com",
        "images": ["https://cdn.example.com/pic.jpg"],
    }
    data.update(overrides)
    return data


def test_normalize_submission_accepts_the_form_and_ignores_any_price_choice():
    """Release 105: every submission is free; an old price choice is ignored."""
    from app.api.submissions import normalize_submission
    clean = normalize_submission(sample_submission(pricing="پرداختی", pricing_note="۲۰۰ هزار تومان"))
    assert clean["kind"] == "game"
    assert "pricing" not in clean and "pricing_note" not in clean
    assert clean["download_parts"][0]["url"] == "https://example.com/download/part-1"
    assert clean["images"] == ["https://cdn.example.com/pic.jpg"]
    assert normalize_submission(sample_submission(pricing="رایگان")).get("pricing") is None


def test_normalize_submission_uses_listing_url_rules():
    from app.api.submissions import normalize_submission
    with pytest.raises(DownloadValidationError):
        normalize_submission(sample_submission(links=["https://example.com/setup.exe"]))
    with pytest.raises(DownloadValidationError):
        normalize_submission(sample_submission(links=["https://example.com"]))
    with pytest.raises(DownloadValidationError):
        normalize_submission(sample_submission(links=[]))
    with pytest.raises(DownloadValidationError):
        normalize_submission(sample_submission(links=["ftp://example.com/file"]))
    with pytest.raises(DownloadValidationError):
        normalize_submission(sample_submission(kind="featured"))
    with pytest.raises(DownloadValidationError):
        normalize_submission(sample_submission(source_name=""))


def test_content_submission_xp_is_25_once_and_daily_cap_stays_100(db):
    assert xp.RULES["content_submission"] == 25
    assert "ارسال محتوا" in xp.KIND_LABELS_FA["content_submission"]
    user = make_user(db)
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    assert xp.award(db, user, "content_submission", "submission", 1, now=now) == 25
    assert xp.award(db, user, "content_submission", "submission", 1, now=now) == 0
    assert xp.award(db, user, "content_submission", "submission", 2, now=now) == 25
    assert xp.award(db, user, "content_submission", "submission", 3, now=now) == 25
    assert xp.award(db, user, "content_submission", "submission", 4, now=now) == 25
    assert xp.award(db, user, "content_submission", "submission", 5, now=now) == 0  # daily cap 100
    db.commit()
    assert user.xp == 100
    assert xp.today_xp(db, user, now=now) == 100
    # A new Tehran day gives room again.
    tomorrow = now + timedelta(days=1)
    assert xp.award(db, user, "content_submission", "submission", 5, now=tomorrow) == 25
    db.commit()
    assert user.xp == 125
    rows = db.query(XpEvent).filter(XpEvent.user_id == user.id,
                                    XpEvent.kind == "content_submission").all()
    assert len(rows) == 5


def test_five_editions_each_with_its_own_parts_and_sixth_refused():
    def edition(title, parts):
        return {
            "kind": "edition", "platform": "pc", "title": title, "version": "v1.0",
            "size_label": "۲۶ مگابایت", "file_format": "zip",
            "download_parts": [{"label": f"پارت {i + 1}", "url": url}
                               for i, url in enumerate(parts)],
        }
    five = [edition(f"نسخه {index}", [f"https://example.com/file/{index}/{part}" for part in range(1, 3)])
            for index in range(5)]
    clean = editions.normalize_editions(five)
    assert len(clean) == 5
    assert [[p["url"] for p in row["download_parts"]] for row in clean] == [
        ["https://example.com/file/0/1", "https://example.com/file/0/2"],
        ["https://example.com/file/1/1", "https://example.com/file/1/2"],
        ["https://example.com/file/2/1", "https://example.com/file/2/2"],
        ["https://example.com/file/3/1", "https://example.com/file/3/2"],
        ["https://example.com/file/4/1", "https://example.com/file/4/2"],
    ]
    with pytest.raises(DownloadValidationError) as info:
        editions.normalize_editions(five + [edition("نسخه ششم", ["https://example.com/file/5/1"])])
    assert "۵" in info.value.message


# --- API flow against the real app on its test database --------------------------------

def _signup(client, prefix):
    suffix = uuid.uuid4().hex[:8]
    response = client.post('/api/auth/register', json={
        'email': f'{prefix}-{suffix}@example.com',
        'username': f'{prefix}_{suffix}',
        'display_name': prefix,
        'password': 'secure-submission-test-password-123',
    })
    assert response.status_code == 201, response.text
    return response.json()['user']['id']


def test_submission_api_flow_approve_creates_draft_and_awards_xp():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.config import settings
    from app.db.session import SessionLocal
    from app.models import User

    old = settings.email_verification_required
    settings.email_verification_required = False
    try:
        with TestClient(app) as member, TestClient(app) as staff:
            uid = _signup(member, 'subuser')
            sid = _signup(staff, 'submod')
            with SessionLocal() as db:
                db.get(User, sid).role = 'content_admin'
                db.commit()

            payload = sample_submission()
            created = member.post('/api/submissions', json=payload)
            assert created.status_code == 201, created.text
            submission_id = created.json()['id']
            assert created.json()['status'] == 'pending'
            assert 'ثبت شد' in created.json()['message']

            mine = member.get('/api/submissions/mine').json()
            assert mine['items'][0]['id'] == submission_id
            assert 'pricing' not in mine['items'][0]
            assert 'payment_status' not in mine['items'][0]
            with SessionLocal() as db:
                from app.models import ContentSubmission
                row = db.get(ContentSubmission, submission_id)
                assert row.pricing == 'free' and row.payment_status == 'free'

            # A plain member cannot read or approve the panel queue.
            assert member.get('/api/admin/submissions').status_code == 403
            assert member.post(f'/api/admin/submissions/{submission_id}/approve', json={}).status_code == 403

            queue = staff.get('/api/admin/submissions?status=pending')
            assert queue.status_code == 200, queue.text
            assert queue.json()['items'][0]['id'] == submission_id
            assert queue.json()['items'][0]['submitter_name'] == 'subuser'

            # Release 105: there is no payment step any more.
            gone = staff.patch(f'/api/admin/submissions/{submission_id}/payment',
                               json={'price_amount': 200000, 'payment_status': 'paid'})
            assert gone.status_code in (404, 405)

            approved = staff.post(f'/api/admin/submissions/{submission_id}/approve', json={'note': 'خوب بود'})
            assert approved.status_code == 200, approved.text
            body = approved.json()
            assert body['status'] == 'approved'
            assert body['xp_awarded'] == 25
            assert body['listing_id']

            with SessionLocal() as db:
                from app.models import DownloadListing, ContentSubmission
                listing = db.get(DownloadListing, body['listing_id'])
                assert listing.status == 'pending'
                assert listing.title == payload['title']
                assert listing.kind == 'game'
                assert listing.download_parts[0]['url'] == 'https://example.com/download/part-1'
                sub = db.get(ContentSubmission, submission_id)
                assert sub.listing_id == listing.id
                member_row = db.get(User, uid)
                assert member_row.xp >= 25

            ledger = member.get('/api/account/xp').json()
            assert any(event['kind'] == 'content_submission' and event['points'] == 25
                       for event in ledger['events'])

            # Approving the same row twice adds nothing and is refused.
            again = staff.post(f'/api/admin/submissions/{submission_id}/approve', json={})
            assert again.status_code == 409
    finally:
        settings.email_verification_required = old


def test_submission_reject_needs_a_note_and_free_has_no_payment():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.config import settings
    from app.db.session import SessionLocal
    from app.models import User

    old = settings.email_verification_required
    settings.email_verification_required = False
    try:
        with TestClient(app) as member, TestClient(app) as staff:
            _signup(member, 'subreject')
            sid = _signup(staff, 'subrejmod')
            with SessionLocal() as db:
                db.get(User, sid).role = 'content_admin'
                db.commit()
            created = member.post('/api/submissions', json=sample_submission())
            assert created.status_code == 201, created.text
            submission_id = created.json()['id']
            no_note = staff.post(f'/api/admin/submissions/{submission_id}/reject', json={'note': ''})
            assert no_note.status_code == 422
            rejected = staff.post(f'/api/admin/submissions/{submission_id}/reject',
                                  json={'note': 'لینک دانلود کار نمی‌کند'})
            assert rejected.status_code == 200, rejected.text
            assert rejected.json()['status'] == 'rejected'
            mine = member.get('/api/submissions/mine').json()['items'][0]
            assert mine['status'] == 'rejected'
            assert mine['admin_note'] == 'لینک دانلود کار نمی‌کند'
            assert mine['xp_awarded'] is False
    finally:
        settings.email_verification_required = old


def test_submission_requires_login():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as guest:
        assert guest.post('/api/submissions', json=sample_submission()).status_code == 401
        assert guest.get('/api/submissions/mine').status_code == 401
