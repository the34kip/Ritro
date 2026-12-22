from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings


def test_mutating_request_rejects_untrusted_origin():
    old = settings.public_base_url
    settings.public_base_url = "https://ritrohub.ir"
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/register",
                json={"email": "bad"},
                headers={"Origin": "https://attacker.example"},
            )
        assert response.status_code == 403
        assert response.json()["detail"] == "Cross-origin request blocked"
    finally:
        settings.public_base_url = old


def test_mutating_request_accepts_site_origin():
    old = settings.public_base_url
    settings.public_base_url = "https://ritrohub.ir"
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/register",
                json={"email": "bad"},
                headers={"Origin": "https://ritrohub.ir"},
            )
        # The request reaches the endpoint; the deliberately invalid code is rejected there.
        assert response.status_code == 422
    finally:
        settings.public_base_url = old


def test_mutating_request_without_origin_remains_supported_for_native_clients():
    old = settings.public_base_url
    settings.public_base_url = "https://ritrohub.ir"
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/register",
                json={"email": "bad"},
            )
        assert response.status_code == 422
    finally:
        settings.public_base_url = old


def test_mutating_request_accepts_explicit_default_https_port():
    old = settings.public_base_url
    settings.public_base_url = "https://ritrohub.ir"
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/register",
                json={"email": "bad"},
                headers={"Origin": "https://ritrohub.ir:443"},
            )
        assert response.status_code == 422
    finally:
        settings.public_base_url = old


def test_malformed_origin_is_rejected_without_server_error():
    old = settings.public_base_url
    settings.public_base_url = "https://ritrohub.ir"
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/register",
                json={"email": "bad"},
                headers={"Origin": "https://ritrohub.ir:invalid"},
            )
        assert response.status_code == 403
    finally:
        settings.public_base_url = old



def test_mutating_request_without_origin_rejects_cross_site_fetch_metadata():
    old = settings.public_base_url
    settings.public_base_url = "https://ritrohub.ir"
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/register",
                json={"email": "bad"},
                headers={"Sec-Fetch-Site": "cross-site"},
            )
        assert response.status_code == 403
        assert response.json()["detail"] == "Cross-origin request blocked"
    finally:
        settings.public_base_url = old


def test_mutating_request_without_origin_rejects_same_site_sibling_context():
    old = settings.public_base_url
    settings.public_base_url = "https://ritrohub.ir"
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/register",
                json={"email": "bad"},
                headers={"Sec-Fetch-Site": "same-site"},
            )
        assert response.status_code == 403
    finally:
        settings.public_base_url = old


def test_mutating_request_without_origin_accepts_same_origin_fetch_metadata():
    old = settings.public_base_url
    settings.public_base_url = "https://ritrohub.ir"
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/auth/register",
                json={"email": "bad"},
                headers={"Sec-Fetch-Site": "same-origin"},
            )
        # The request reaches the endpoint; the deliberately invalid code is rejected there.
        assert response.status_code == 422
    finally:
        settings.public_base_url = old


def test_safe_get_is_not_rejected_by_cross_site_fetch_metadata():
    with TestClient(app) as client:
        response = client.get("/api", headers={"Sec-Fetch-Site": "cross-site"})
    assert response.status_code == 200
