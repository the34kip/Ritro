import json
from email.message import Message
from unittest.mock import patch
from deploy_smoke_test import normalize_base_url, check_endpoint


def test_base_url_requires_https_for_non_local_hosts():
    assert normalize_base_url("https://ritro.example.com/") == "https://ritro.example.com"
    try:
        normalize_base_url("http://ritro.example.com", allow_local_http=True)
    except ValueError as exc:
        assert "localhost" in str(exc)
    else:
        raise AssertionError("non-local HTTP must be rejected")


def test_local_http_requires_explicit_flag():
    try:
        normalize_base_url("http://127.0.0.1:8000")
    except ValueError:
        pass
    else:
        raise AssertionError("local HTTP must require explicit opt-in")
    assert normalize_base_url("http://127.0.0.1:8000", allow_local_http=True) == "http://127.0.0.1:8000"


def test_rejects_url_credentials_and_query():
    for url in ("https://user:pass@example.com", "https://example.com?x=1", "https://example.com/#frag"):
        try:
            normalize_base_url(url)
        except ValueError:
            pass
        else:
            raise AssertionError(f"unsafe URL accepted: {url}")


def test_health_endpoint_requires_json_object():
    headers = Message(); headers["Content-Type"] = "application/json"
    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def geturl(self): return "https://ritro.example.com/api/health"
        def read(self, size): return json.dumps({"ok": True}).encode()
        @property
        def headers(self): return headers
    with patch("urllib.request.urlopen", return_value=Response()):
        assert check_endpoint("https://ritro.example.com", "/api/health")[0]


def test_smoke_test_rejects_cross_origin_redirect():
    headers = Message(); headers["Content-Type"] = "application/json"
    class Response:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def geturl(self): return "https://evil.example/api/health"
        def read(self, size): return b'{"ok":true}'
        @property
        def headers(self): return headers
    with patch("urllib.request.urlopen", return_value=Response()):
        ok, msg = check_endpoint("https://ritro.example.com", "/api/health")
    assert not ok and "different origin" in msg
