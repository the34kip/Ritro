import uuid
from fastapi.testclient import TestClient
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import User
from app.main import app


def test_owner_can_manage_persistent_stickers():
    previous = settings.email_verification_required
    settings.email_verification_required = False
    suffix = uuid.uuid4().hex[:10]
    try:
        with TestClient(app) as client:
            register = client.post('/api/auth/register', json={
                'email': f'sticker-{suffix}@example.com', 'username': f'stick_{suffix}',
                'display_name': 'Sticker Owner', 'password': 'safe-sticker-password-123'
            })
            assert register.status_code == 201, register.text
            with SessionLocal() as db:
                user = db.query(User).filter(User.email == f'sticker-{suffix}@example.com').first()
                user.role = 'owner'
                db.commit()
            created = client.post('/api/admin/stickers', json={
                'code': f'test_{suffix}', 'label': 'تست', 'emoji': '🪐',
                'pack': 'test-pack', 'enabled': True, 'sort_order': 99
            })
            assert created.status_code == 201, created.text
            sticker_id = created.json()['id']
            public = client.get('/api/stickers')
            assert any(item['code'] == f'test_{suffix}' for item in public.json()['items'])
            updated = client.put(f'/api/admin/stickers/{sticker_id}', json={
                'code': f'test_{suffix}', 'label': 'ویرایش', 'emoji': '🌌',
                'pack': 'test-pack', 'enabled': False, 'sort_order': 100
            })
            assert updated.status_code == 200, updated.text
            public = client.get('/api/stickers')
            assert not any(item['code'] == f'test_{suffix}' for item in public.json()['items'])
            deleted = client.delete(f'/api/admin/stickers/{sticker_id}')
            assert deleted.status_code == 200, deleted.text
    finally:
        settings.email_verification_required = previous
