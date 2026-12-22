import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import User, Project, AdminGameAssignment, AdminEmailAllowlist


def register(client, email, username):
    r = client.post('/api/auth/register', json={'email': email, 'username': username, 'display_name': username, 'password': 'secure-test-password-123'})
    assert r.status_code == 201, r.text
    return r.json()['user']['id']


def test_owner_allowlist_promotes_only_after_verified_password_login():
    old = settings.email_verification_required
    settings.email_verification_required = False
    suffix = uuid.uuid4().hex[:8]
    email = f'future-admin-{suffix}@example.com'
    try:
        with TestClient(app) as owner_client, TestClient(app) as target_client:
            owner_id = register(owner_client, f'owner-{suffix}@example.com', f'owner_{suffix}')
            with SessionLocal() as db:
                db.get(User, owner_id).role = 'owner'; db.commit()
            added = owner_client.post('/api/admin/admin-email-allowlist', json={'email': email.upper()})
            assert added.status_code == 200, added.text
            assert added.json()['email'] == email
            target_id = register(target_client, email, f'future_{suffix}')
            assert target_client.get('/api/auth/me').json()['user']['role'] == 'creator'
            target_client.post('/api/auth/logout')
            logged = target_client.post('/api/auth/login', json={'email': email, 'password': 'secure-test-password-123'})
            assert logged.status_code == 200, logged.text
            assert logged.json()['user']['role'] == 'admin'
            with SessionLocal() as db:
                assert db.query(AdminEmailAllowlist).filter_by(email=email).first() is not None
                assert db.get(User, target_id).role == 'admin'
    finally:
        settings.email_verification_required = old


def test_admin_moderation_is_limited_to_assigned_game():
    old = settings.email_verification_required
    settings.email_verification_required = False
    suffix = uuid.uuid4().hex[:8]
    try:
        with TestClient(app) as owner_client, TestClient(app) as admin_client:
            owner_id = register(owner_client, f'owner-scope-{suffix}@example.com', f'owner_scope_{suffix}')
            admin_id = register(admin_client, f'admin-scope-{suffix}@example.com', f'admin_scope_{suffix}')
            with SessionLocal() as db:
                db.get(User, owner_id).role = 'owner'
                admin = db.get(User, admin_id); admin.role = 'admin'
                p1 = Project(slug=f'deadlock-test-{suffix}', title='Deadlock test project', summary='', description='', game='Deadlock', category='Localization', status='pending', owner_id=owner_id)
                p2 = Project(slug=f'dota-test-{suffix}', title='Dota test project', summary='', description='', game='Dota 2', category='Mod', status='pending', owner_id=owner_id)
                db.add_all([p1, p2]); db.flush()
                db.add(AdminGameAssignment(user_id=admin_id, game_slug='deadlock', created_by=owner_id))
                db.commit(); p1id, p2id = p1.id, p2.id
            projects = admin_client.get('/api/admin/projects?status=all')
            assert projects.status_code == 200, projects.text
            assert any(p['id'] == p1id for p in projects.json()['items'])
            assert all(p['game'].lower().replace('-', '').replace(' ', '') == 'deadlock' for p in projects.json()['items'])
            ok = admin_client.post(f'/api/admin/projects/{p1id}/moderate', json={'action':'approve','note':''})
            denied = admin_client.post(f'/api/admin/projects/{p2id}/moderate', json={'action':'approve','note':''})
            assert ok.status_code == 200, ok.text
            assert denied.status_code == 403, denied.text
            assert admin_client.get('/api/admin/users').status_code == 403
    finally:
        settings.email_verification_required = old
