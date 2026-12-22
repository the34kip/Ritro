
from types import SimpleNamespace
from app.core.config import settings
from app.services.accounts import configured_owner_github_id, is_configured_owner_github_id, is_verified_owner_candidate


def test_primary_owner_is_explicitly_allowlisted_by_github_numeric_id():
    old = settings.owner_github_id
    try:
        settings.owner_github_id = "220894699"
        assert configured_owner_github_id() == "220894699"
        assert is_configured_owner_github_id("220894699")
        assert is_configured_owner_github_id(220894699)
        assert not is_configured_owner_github_id("220894698")
    finally:
        settings.owner_github_id = old


def test_github_id_is_owner_proof_independent_of_username_or_email():
    old = settings.owner_github_id
    try:
        settings.owner_github_id = "220894699"
        matching = SimpleNamespace(github_id="220894699", email="attacker@example.test", email_verified=False)
        wrong = SimpleNamespace(github_id="220894698", email="owner@example.test", email_verified=True)
        assert is_verified_owner_candidate(matching)
        assert not is_verified_owner_candidate(wrong)
    finally:
        settings.owner_github_id = old
