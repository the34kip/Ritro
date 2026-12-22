import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import User, SiteContentVersion


def _register(client, tag):
    suffix = uuid.uuid4().hex[:8]
    response = client.post('/api/auth/register', json={
        'email': f'{tag}-{suffix}@example.com', 'username': f'{tag}_{suffix}',
        'display_name': tag.title(), 'password': 'safe-test-password-123'
    })
    assert response.status_code == 201, response.text
    return response.json()['user']['id']


def test_public_site_content_has_safe_defaults_and_owner_can_publish_restore():
    old = settings.email_verification_required
    settings.email_verification_required = False
    try:
        with TestClient(app) as owner, TestClient(app) as admin:
            with SessionLocal() as db:
                db.query(SiteContentVersion).delete()
                db.commit()
            owner_id = _register(owner, 'siteowner')
            admin_id = _register(admin, 'siteadmin')
            with SessionLocal() as db:
                db.get(User, owner_id).role = 'owner'
                db.get(User, admin_id).role = 'admin'
                db.commit()

            public = owner.get('/api/site-content')
            assert public.status_code == 200
            assert public.json()['brand']['name'] == 'Ritro'
            assert public.json()['appearance']['background'] == 'plain'
            assert admin.get('/api/admin/site-content').status_code == 403

            from copy import deepcopy
            from app.api.site_content import DEFAULT_CONTENT
            content = deepcopy(DEFAULT_CONTENT)
            content['brand']['name'] = 'Ritro Test'
            content['appearance'] = {'background': 'plain', 'surface': 'black', 'textureOpacity': 0.2, 'radius': 20}
            draft = owner.post('/api/admin/site-content/drafts', json={'content': content, 'note': 'test publish'})
            assert draft.status_code == 201, draft.text
            draft_id = draft.json()['id']
            assert owner.get('/api/site-content').json()['brand']['name'] == 'Ritro'

            published = owner.post(f'/api/admin/site-content/{draft_id}/publish')
            assert published.status_code == 200, published.text
            assert owner.get('/api/site-content').json()['brand']['name'] == 'Ritro Test'
            assert owner.get('/api/site-content').json()['appearance']['background'] == 'plain'

            restored = owner.post(f'/api/admin/site-content/{draft_id}/restore')
            assert restored.status_code == 201, restored.text
            assert restored.json()['restored_from_id'] == draft_id
    finally:
        settings.email_verification_required = old


def test_site_content_rejects_unsafe_navigation_links():
    from app.api.site_content import DraftIn
    import pytest
    payload = {
        'brand': {'name': 'Ritro', 'tagline': '', 'description': '', 'logo': '/assets/brand/website/ritro-tile-512.png'},
        'navigation': [{'label': 'bad', 'href': 'javascript:alert(1)'}],
        'home': {'eyebrow': '', 'title': '', 'description': '', 'primaryCta': '', 'secondaryCta': ''},
        'footer': {'description': '', 'motto': ''}, 'labels': {}
    }
    with pytest.raises(ValueError):
        DraftIn(content=payload)


def test_site_content_rejects_unsafe_appearance_values():
    from app.api.site_content import DraftIn, DEFAULT_CONTENT
    from copy import deepcopy
    import pytest
    payload = deepcopy(DEFAULT_CONTENT)
    payload['appearance']['background'] = 'external-url'
    with pytest.raises(ValueError):
        DraftIn(content=payload)
    payload = deepcopy(DEFAULT_CONTENT)
    payload['appearance']['textureOpacity'] = 0.9
    with pytest.raises(ValueError):
        DraftIn(content=payload)


def test_site_content_background_appearance_defaults_and_validation():
    from copy import deepcopy
    import pytest
    from app.api.site_content import DraftIn, DEFAULT_CONTENT, BACKGROUND_PRESETS

    appearance = DEFAULT_CONTENT['appearance']
    assert appearance['background_preset'] == 'image'
    assert appearance['background_image'] == ''
    assert appearance['background_opacity'] == 40
    assert appearance['pixelated'] is True
    DraftIn(content=deepcopy(DEFAULT_CONTENT))

    for preset in BACKGROUND_PRESETS:
        candidate = deepcopy(DEFAULT_CONTENT)
        candidate['appearance']['background_preset'] = preset
        DraftIn(content=candidate)

    for key, value in (
        ('background_preset', 'video'),
        ('background_opacity', 61),
        ('background_opacity', -1),
        ('background_opacity', True),
        ('pixelated', 'yes'),
        ('background_image', 'javascript:alert(1)'),
        ('background_image', '//evil.example/bg.png'),
        ('background_image', '/data/uploads/bg/a.png" onload="x'),
    ):
        candidate = deepcopy(DEFAULT_CONTENT)
        candidate['appearance'][key] = value
        with pytest.raises(ValueError):
            DraftIn(content=candidate)

    for image in ('/data/uploads/bg/a.png', '/data/uploads/gallery/a.webp',
                  '/assets/brand/bg-pixel-124.png', 'https://cdn.example.com/bg.jpg'):
        candidate = deepcopy(DEFAULT_CONTENT)
        candidate['appearance']['background_image'] = image
        DraftIn(content=candidate)

    legacy = deepcopy(DEFAULT_CONTENT)
    legacy['appearance'] = {'background': 'plain', 'surface': 'black', 'textureOpacity': 0.2, 'radius': 20}
    DraftIn(content=legacy)
