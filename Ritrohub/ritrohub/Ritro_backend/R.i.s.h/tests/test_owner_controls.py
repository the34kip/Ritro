from fastapi.testclient import TestClient
import uuid
from app.main import app
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import User, SessionToken


def _register(client, email, username):
    response = client.post('/api/auth/register', json={
        'email': email, 'username': username, 'display_name': 'Test User',
        'password': 'secure-test-password-123'
    })
    assert response.status_code == 201, response.text
    return client.get('/api/auth/me').json()['user']['id']


def test_owner_can_manage_roles_and_admin_cannot_promote():
    old = settings.email_verification_required
    settings.email_verification_required = False
    try:
        suffix = uuid.uuid4().hex[:8]
        with TestClient(app) as owner_c, TestClient(app) as admin_c, TestClient(app) as creator_c:
            owner_id = _register(owner_c, f'owner-{suffix}@example.com', f'owner_{suffix}')
            admin_id = _register(admin_c, f'admin-{suffix}@example.com', f'admin_{suffix}')
            creator_id = _register(creator_c, f'creator-{suffix}@example.com', f'creator_{suffix}')
            with SessionLocal() as db:
                db.get(User, owner_id).role = 'owner'
                db.get(User, admin_id).role = 'admin'
                db.commit()
            assert admin_c.patch(f'/api/admin/users/{creator_id}', json={'role':'admin'}).status_code == 403
            assert owner_c.patch(f'/api/admin/users/{creator_id}', json={'role':'admin'}).status_code == 200
            assert owner_c.get('/api/admin/admins').status_code == 200
            assert creator_c.get('/api/admin/admins').status_code == 403
    finally:
        settings.email_verification_required = old


def test_game_admin_cannot_revoke_global_user_sessions():
    old = settings.email_verification_required
    settings.email_verification_required = False
    try:
        suffix = uuid.uuid4().hex[:8]
        with TestClient(app) as admin_c, TestClient(app) as target_c:
            admin_id = _register(admin_c, f'sessions-admin-{suffix}@example.com', f'sessions_admin_{suffix}')
            target_id = _register(target_c, f'sessions-target-{suffix}@example.com', f'sessions_target_{suffix}')
            with SessionLocal() as db:
                db.get(User, admin_id).role = 'admin'
                db.commit()
            listed = admin_c.get(f'/api/admin/users/{target_id}/sessions')
            assert listed.status_code == 403
            assert admin_c.delete(f'/api/admin/users/{target_id}/sessions').status_code == 403
            assert target_c.get('/api/auth/me').status_code == 200
    finally:
        settings.email_verification_required = old


def test_owner_can_list_and_revoke_user_sessions():
    old = settings.email_verification_required
    settings.email_verification_required = False
    try:
        suffix = uuid.uuid4().hex[:8]
        with TestClient(app) as owner_c, TestClient(app) as target_c, TestClient(app) as bulk_c:
            owner_id = _register(owner_c, f'sessions-owner-{suffix}@example.com', f'sessions_owner_{suffix}')
            target_id = _register(target_c, f'sessions-target-owner-{suffix}@example.com', f'sessions_target_owner_{suffix}')
            bulk_id = _register(bulk_c, f'sessions-bulk-{suffix}@example.com', f'sessions_bulk_{suffix}')
            with SessionLocal() as db:
                db.get(User, owner_id).role = 'owner'
                db.commit()

            listed = owner_c.get(f'/api/admin/users/{target_id}/sessions')
            assert listed.status_code == 200
            session_items = listed.json()['items']
            assert len(session_items) == 1
            session_id = session_items[0]['id']

            revoked = owner_c.delete(f'/api/admin/users/{target_id}/sessions/{session_id}')
            assert revoked.status_code == 200
            assert owner_c.get(f'/api/admin/users/{target_id}/sessions').json()['items'] == []
            assert target_c.get('/api/auth/me').status_code == 401

            bulk_before = owner_c.get(f'/api/admin/users/{bulk_id}/sessions')
            assert bulk_before.status_code == 200 and len(bulk_before.json()['items']) == 1
            bulk_revoked = owner_c.delete(f'/api/admin/users/{bulk_id}/sessions')
            assert bulk_revoked.status_code == 200
            assert bulk_revoked.json()['revoked_count'] == 1
            assert bulk_c.get('/api/auth/me').status_code == 401
    finally:
        settings.email_verification_required = old


def test_owner_cannot_revoke_own_sessions_from_admin_panel():
    old = settings.email_verification_required
    settings.email_verification_required = False
    try:
        suffix = uuid.uuid4().hex[:8]
        with TestClient(app) as owner_c:
            owner_id = _register(owner_c, f'self-session-owner-{suffix}@example.com', f'self_session_owner_{suffix}')
            with SessionLocal() as db:
                db.get(User, owner_id).role = 'owner'
                db.commit()
                own_session = db.query(SessionToken).filter(SessionToken.user_id == owner_id).first()
                assert own_session is not None
                own_session_id = own_session.id

            single = owner_c.delete(f'/api/admin/users/{owner_id}/sessions/{own_session_id}')
            bulk = owner_c.delete(f'/api/admin/users/{owner_id}/sessions')
            assert single.status_code == 400
            assert bulk.status_code == 400
            assert owner_c.get('/api/auth/me').status_code == 200
            with SessionLocal() as db:
                assert db.query(SessionToken).filter(SessionToken.user_id == owner_id).count() == 1
    finally:
        settings.email_verification_required = old
