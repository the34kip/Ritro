from app.core.security import hash_password, verify_password, new_session_token, digest_token

def test_password_hash_verifies_without_storing_plaintext():
    password = "correct horse battery staple 42"
    encoded = hash_password(password)
    assert encoded != password
    assert verify_password(password, encoded)
    assert not verify_password("wrong password", encoded)

def test_session_token_is_random_and_only_digest_is_stored():
    a, b = new_session_token(), new_session_token()
    assert a != b
    assert len(digest_token(a)) == 64
    assert digest_token(a) != a
