from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings

def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get('/api/health')
        assert response.status_code == 200
        assert response.json()['status'] == 'ok'

def test_register_and_create_project():
    import uuid
    old_verification = settings.email_verification_required
    settings.email_verification_required = False
    with TestClient(app) as client:
        suffix = uuid.uuid4().hex[:10]
        response = client.post('/api/auth/register', json={
            'email': f'test-{suffix}@example.com', 'username': f'test_{suffix}',
            'display_name': 'Test Creator', 'password': 'safe-test-password-123'
        })
        assert response.status_code == 201, response.text
        assert 'ritro_session' in response.cookies
        project = client.post('/api/creator/projects', json={
            'title': 'Test Project', 'slug': f'test-project-{suffix}', 'summary': 'Testing API',
            'description': 'Test project description', 'game': 'Deadlock', 'category': 'Mod'
        })
        assert project.status_code == 201, project.text
        assert project.json()['status'] == 'pending'
        assert project.json()['slug'] == f'test-project-{suffix}'
    settings.email_verification_required = old_verification

def test_homepage_and_seeded_catalog_are_available():
    with TestClient(app) as client:
        home = client.get('/')
        assert home.status_code == 200
        assert 'Ritro' in home.text
        public = client.get('/api/projects')
        assert public.status_code == 200
        assert not any(item['slug'] == 'deadlock-persian-localization' for item in public.json()['items'])
