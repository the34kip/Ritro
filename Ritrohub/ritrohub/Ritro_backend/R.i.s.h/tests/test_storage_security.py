import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.db.session import SessionLocal
from app.models import User
from app.services.storage import _public_url, _remote_root, StorageError

def test_storage_admin_api_rejects_anonymous():
    with TestClient(app) as client:
        assert client.get('/api/admin/storage').status_code == 401
        assert client.post('/api/admin/storage/releases/1/queue').status_code == 401

def test_storage_api_rejects_non_admin(tmp_path):
    old = settings.email_verification_required
    settings.email_verification_required = False
    suffix = uuid.uuid4().hex[:8]
    try:
        with TestClient(app) as client:
            r = client.post('/api/auth/register', json={'email':f'user-{suffix}@example.com','username':f'u_{suffix}','display_name':'User','password':'safe-test-password-123'})
            assert r.status_code == 201
            assert client.get('/api/admin/storage').status_code == 403
    finally:
        settings.email_verification_required = old

def test_download_url_requires_https():
    old = settings.download_base_url
    try:
        settings.download_base_url = 'http://downloads.example.com'
        try:
            _public_url('releases/1/file.zip')
            assert False, 'expected HTTPS validation failure'
        except StorageError:
            pass
    finally:
        settings.download_base_url = old

def test_remote_root_rejects_path_traversal():
    old = settings.storage_remote_root
    try:
        settings.storage_remote_root = '/srv/ritro/../../etc'
        try:
            _remote_root()
            assert False, 'expected root validation failure'
        except StorageError:
            pass
    finally:
        settings.storage_remote_root = old


def test_public_url_rejects_untrusted_storage_keys():
    old = settings.download_base_url
    try:
        settings.download_base_url = "https://downloads.example.com/files"
        for key in ("../secret.zip", "/etc/passwd", "releases/1/../../secret.zip", "community-servers/1.webp", ""):
            try:
                _public_url(key)
                assert False, f"expected unsafe key rejection: {key!r}"
            except StorageError:
                pass
    finally:
        settings.download_base_url = old


def test_public_url_rejects_credentials_query_fragment_and_bad_port():
    old = settings.download_base_url
    try:
        for base in (
            "https://user:pass@downloads.example.com",
            "https://downloads.example.com?next=https://evil.example",
            "https://downloads.example.com#fragment",
            "https://downloads.example.com:bad",
            "http://downloads.example.com",
        ):
            settings.download_base_url = base
            try:
                _public_url("releases/12/mod.zip")
                assert False, f"expected unsafe base URL rejection: {base!r}"
            except StorageError:
                pass
    finally:
        settings.download_base_url = old


def test_public_url_allows_valid_key_and_https_cdn_prefix():
    old = settings.download_base_url
    try:
        settings.download_base_url = "https://cdn.example.com/ritro"
        assert _public_url("releases/12/mod-file.zip") == "https://cdn.example.com/ritro/releases/12/mod-file.zip"
    finally:
        settings.download_base_url = old
