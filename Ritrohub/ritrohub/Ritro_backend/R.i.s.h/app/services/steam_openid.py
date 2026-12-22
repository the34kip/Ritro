"""Steam OpenID 2.0 relying party. Standard library only, no framework imports.

Deliberately hard-coded for Steam (no OpenID discovery, no generic library): the only
endpoint ever contacted is https://steamcommunity.com/openid/login, and a response is accepted
only if (1) every security-relevant field was signed, (2) return_to is exactly the URL we built,
(3) the nonce is fresh and (4) Steam itself confirms the signature via check_authentication.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Callable, Iterable, Mapping, Optional

STEAM_OPENID_URL = "https://steamcommunity.com/openid/login"
OPENID_NS = "http://specs.openid.net/auth/2.0"
IDENTIFIER_SELECT = OPENID_NS + "/identifier_select"
_CLAIMED_RE = re.compile(r"^https://steamcommunity\.com/openid/id/(7656119\d{10})$")
_REQUIRED_SIGNED = {"op_endpoint", "claimed_id", "identity", "return_to", "response_nonce"}
_AVATAR_HOST_SUFFIXES = ("steamstatic.com", "akamaihd.net", "steamcommunity.com")
_CONTROL = re.compile(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]")


class SteamOpenIDError(Exception):
    """Raised for any failed verification. The message is a short machine code, safe to log."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # never follow redirects to another host
        return None


_opener = urllib.request.build_opener(_NoRedirect)


def _fetch(req: urllib.request.Request, timeout: float = 10, max_bytes: int = 65536) -> bytes:
    try:
        with _opener.open(req, timeout=timeout) as resp:
            data = resp.read(max_bytes + 1)
    except (urllib.error.URLError, OSError, ValueError):
        raise SteamOpenIDError("network")
    if len(data) > max_bytes:
        raise SteamOpenIDError("response_too_large")
    return data


def default_post(url: str, body: bytes, timeout: float = 10) -> str:
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/x-www-form-urlencoded", "Accept": "text/plain", "User-Agent": "Ritro/0.19"})
    return _fetch(req, timeout).decode("utf-8", "replace")


def default_get(url: str, timeout: float = 10) -> bytes:
    return _fetch(urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Ritro/0.19"}), timeout, 262144)


def build_login_url(realm: str, return_to: str) -> str:
    if not return_to.startswith(realm):
        raise ValueError("return_to must be inside realm")
    q = {"openid.ns": OPENID_NS, "openid.mode": "checkid_setup", "openid.return_to": return_to, "openid.realm": realm,
         "openid.identity": IDENTIFIER_SELECT, "openid.claimed_id": IDENTIFIER_SELECT}
    return STEAM_OPENID_URL + "?" + urllib.parse.urlencode(q)


def params_from_pairs(pairs: Iterable[tuple]) -> dict:
    """Build a dict from query pairs, refusing duplicated openid.* keys (ambiguity = attack surface)."""
    out: dict = {}
    for k, v in pairs:
        if k.startswith("openid.") and k in out:
            raise SteamOpenIDError("duplicate_param")
        out[k] = v
    return out


def _check_nonce(nonce: str, now: datetime, max_age: int) -> None:
    try:
        issued = datetime.strptime(nonce[:20], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise SteamOpenIDError("bad_nonce")
    if abs((now - issued).total_seconds()) > max_age:
        raise SteamOpenIDError("stale_nonce")


def verify_callback(params: Mapping[str, str], expected_return_to: str, *,
                    post: Optional[Callable[[str, bytes], str]] = None,
                    now: Optional[datetime] = None, max_nonce_age: int = 300) -> str:
    """Return the verified 64-bit SteamID or raise SteamOpenIDError."""
    g = lambda k: params.get("openid." + k, "")
    if g("ns") != OPENID_NS or g("mode") != "id_res":
        raise SteamOpenIDError("bad_mode")
    if g("op_endpoint") != STEAM_OPENID_URL:
        raise SteamOpenIDError("bad_endpoint")
    if g("return_to") != expected_return_to:
        raise SteamOpenIDError("return_to_mismatch")
    signed = set(g("signed").split(","))
    if not _REQUIRED_SIGNED <= signed:
        raise SteamOpenIDError("unsigned_fields")
    m = _CLAIMED_RE.match(g("claimed_id"))
    if not m or g("identity") != g("claimed_id"):
        raise SteamOpenIDError("bad_claimed_id")
    _check_nonce(g("response_nonce"), now or datetime.now(timezone.utc), max_nonce_age)
    body = {k: v for k, v in params.items() if k.startswith("openid.")}
    body["openid.mode"] = "check_authentication"
    do_post = post or (lambda url, data: default_post(url, data))
    reply = do_post(STEAM_OPENID_URL, urllib.parse.urlencode(body).encode("ascii"))
    fields = dict(line.split(":", 1) for line in reply.splitlines() if ":" in line)
    if fields.get("is_valid", "").strip() != "true":
        raise SteamOpenIDError("not_valid")
    return m.group(1)


def fetch_player_summary(steam_id: str, api_key: str, *, get: Optional[Callable[[str], bytes]] = None) -> dict:
    """Public profile via the Steam Web API. Returns {} when no API key is configured."""
    if not api_key:
        return {}
    if not re.fullmatch(r"7656119\d{10}", steam_id):
        raise SteamOpenIDError("bad_steam_id")
    url = "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v2/?" + urllib.parse.urlencode({"key": api_key, "steamids": steam_id})
    try:
        players = json.loads((get or default_get)(url).decode("utf-8", "replace"))["response"]["players"]
    except SteamOpenIDError:
        raise
    except (ValueError, KeyError, TypeError):
        raise SteamOpenIDError("bad_profile_response")
    if not players or str(players[0].get("steamid")) != steam_id:
        return {}
    p = players[0]
    persona = _CONTROL.sub("", str(p.get("personaname") or "")).strip()[:80]
    return {"persona": persona, "avatar_url": safe_https_url(p.get("avatarfull"), _AVATAR_HOST_SUFFIXES),
            "profile_url": safe_https_url(p.get("profileurl"), ("steamcommunity.com",))}


def safe_https_url(value, host_suffixes: tuple) -> str:
    try:
        u = urllib.parse.urlsplit(str(value or ""))
    except ValueError:
        return ""
    host = (u.hostname or "").lower()
    ok = u.scheme == "https" and not u.username and not u.password and any(host == s or host.endswith("." + s) for s in host_suffixes)
    return urllib.parse.urlunsplit(u)[:512] if ok else ""
