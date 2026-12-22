"""Verify a Google Sign-In ID token (a signed JWT) without any Google SDK.

Checks: RS256 signature against Google's published keys, issuer, audience (= our client id), expiry,
the nonce we issued, and that the e-mail address is verified by Google. Only needs PyJWT[crypto].
No fastapi/sqlalchemy imports so it can be unit-tested on its own.
"""
import hmac
import json
import threading
import time
import urllib.request

import jwt
from jwt.algorithms import RSAAlgorithm

JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("accounts.google.com", "https://accounts.google.com")
_JWKS_TTL = 3600          # re-read Google's keys at most hourly ...
_JWKS_MIN_GAP = 30        # ... or once per 30 s when a token names an unknown key id
_lock = threading.Lock()
_cache = {"keys": {}, "at": 0.0}


class GoogleAuthError(Exception):
    """The token is not acceptable. The message is safe to log, never to show verbatim to the visitor."""


def _fetch_jwks() -> dict:
    req = urllib.request.Request(JWKS_URL, headers={"User-Agent": "ritro-google-login/1"})
    with urllib.request.urlopen(req, timeout=6) as resp:   # nosec - fixed https URL
        return json.loads(resp.read(200_000).decode("utf-8"))


def _load_keys(fetcher, now: float, force: bool = False) -> dict:
    with _lock:
        age = now - _cache["at"]
        if _cache["keys"] and not force and age < _JWKS_TTL:
            return _cache["keys"]
        if force and _cache["keys"] and age < _JWKS_MIN_GAP:
            return _cache["keys"]
        try:
            data = fetcher()
        except Exception as e:   # network down / blocked: fall back to older keys if we have them
            if _cache["keys"]:
                return _cache["keys"]
            raise GoogleAuthError(f"could not download Google keys: {e}")
        keys = {k["kid"]: k for k in data.get("keys", []) if k.get("kid") and k.get("kty") == "RSA"}
        if not keys:
            raise GoogleAuthError("Google returned no usable keys")
        _cache["keys"], _cache["at"] = keys, now
        return keys


def reset_cache() -> None:
    with _lock:
        _cache["keys"], _cache["at"] = {}, 0.0


def verify_id_token(token: str, client_id: str, nonce: str = "", *, fetcher=None, now: float | None = None) -> dict:
    """Return {"sub","email","email_verified","name","picture"}; raise GoogleAuthError otherwise."""
    if not client_id:
        raise GoogleAuthError("google client id is not configured")
    fetcher = fetcher or _fetch_jwks
    now = time.time() if now is None else now
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as e:
        raise GoogleAuthError(f"malformed token: {e}")
    if header.get("alg") != "RS256":
        raise GoogleAuthError("unexpected signing algorithm")
    kid = header.get("kid", "")
    keys = _load_keys(fetcher, now)
    if kid not in keys:
        keys = _load_keys(fetcher, now, force=True)
    if kid not in keys:
        raise GoogleAuthError("unknown signing key")
    try:
        key = RSAAlgorithm.from_jwk(json.dumps(keys[kid]))
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=client_id, leeway=60,
                            options={"require": ["exp", "iat", "iss", "aud", "sub"], "verify_exp": True, "verify_iat": False})
    except jwt.PyJWTError as e:
        raise GoogleAuthError(f"token rejected: {e}")
    # PyJWT checks `exp` against the real clock; re-check against the injected clock so tests are deterministic.
    if float(claims["exp"]) + 60 < now:
        raise GoogleAuthError("token expired")
    if claims.get("iss") not in ISSUERS:
        raise GoogleAuthError("wrong issuer")
    if nonce and not hmac.compare_digest(str(claims.get("nonce", "")).encode(), nonce.encode()):
        raise GoogleAuthError("nonce mismatch")
    sub = str(claims.get("sub", ""))
    if not sub or len(sub) > 255:
        raise GoogleAuthError("bad subject")
    email = str(claims.get("email", "") or "").strip().lower()
    verified = claims.get("email_verified") in (True, "true", "True")
    if email and not verified:
        raise GoogleAuthError("e-mail is not verified by Google")
    return {"sub": sub, "email": email, "email_verified": bool(email and verified),
            "name": " ".join(str(claims.get("name", "") or "").split())[:80], "picture": str(claims.get("picture", "") or "")}
