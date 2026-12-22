import hashlib, secrets
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError
password_hash = PasswordHasher()

def hash_password(password: str) -> str:
    return password_hash.hash(password)

def verify_password(password: str, encoded: str) -> bool:
    try: return password_hash.verify(encoded, password)
    except (VerificationError, VerifyMismatchError, ValueError): return False

def new_session_token() -> str:
    return secrets.token_urlsafe(48)

def digest_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
