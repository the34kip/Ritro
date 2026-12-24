"""RitroHub REST client (public reads + cookie/Bearer account routes)."""
from __future__ import annotations

import logging
from typing import Any, Optional
from urllib.parse import quote

import requests

from . import USER_AGENT, config as _config
from .models import (
    Card,
    Detail,
    FeedData,
    ShopItem,
    SocialState,
    UserInfo,
    abs_url,
    parse_cards,
    parse_total,
)

log = logging.getLogger(__name__)

OFFLINE_MSG = "به سرور وصل نشدیم؛ اتصال یا آدرس سایت را چک کن."
GENERIC_MSG = "یه مشکلی پیش اومد؛ دوباره امتحان کن."


class ApiError(Exception):
    """Server answered with an error; str(e) is a short user-readable message."""

    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.message = message
        self.status = status


def friendly_error(exc: BaseException) -> str:
    """Never show raw tracebacks / HTTPConnectionPool internals to the user."""
    if isinstance(exc, ApiError):
        msg = (exc.message or "").strip()
        low = msg.lower()
        if msg and "\n" not in msg and "connectionpool" not in low and "winerror" not in low and "traceback" not in low and len(msg) <= 160:
            return msg
        return OFFLINE_MSG if exc.status == 0 else GENERIC_MSG
    return GENERIC_MSG


def _error_from(status: int, val: Any, body: str) -> str:
    if isinstance(val, dict):
        d = val.get("detail")
        if isinstance(d, str) and d.strip():
            return d.strip()
        if isinstance(d, dict):
            m = d.get("message")
            if isinstance(m, str) and m.strip():
                return m.strip()
        m = val.get("message")
        if isinstance(m, str) and m.strip():
            return m.strip()
    b = (body or "").strip()
    if b and len(b) < 180 and not b.startswith("<") and "\n" not in b:
        return b
    return f"سرور پاسخ نداد ({status})"


class _VoiceUrl(str):
    """WebSocket address carrying the auth pair for the first auth message.

    The URL itself stays clean (no token/cookie query string); VoiceSession reads these
    attributes and sends ``{"type": "auth", ...}`` as its first WebSocket message.
    """

    auth_token: str
    auth_cookie: str


class _Http:
    """Thin requests wrapper with timeouts and auth headers."""

    def __init__(self, base: str, cookie: str = "", token: str = ""):
        self.base = (base or _config.DEFAULT_BASE_URL).strip().rstrip("/")
        if not self.base.startswith("http://") and not self.base.startswith("https://"):
            self.base = "https://" + self.base
        self.cookie = cookie or ""
        self.token = token or ""
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.session.headers["Accept"] = "application/json"

    def auth_headers(self) -> dict[str, str]:
        if self.token:
            return {"Authorization": f"Bearer {self.token}"}
        if self.cookie:
            return {"Cookie": self.cookie}
        return {}

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        timeout: tuple[float, float] | float = (12, 30),
        allow_status: tuple[int, ...] = (),
    ) -> tuple[int, Any, str]:
        url = self.base + path
        headers = self.auth_headers()
        try:
            resp = self.session.request(
                method,
                url,
                params=params,
                json=json_body,
                headers=headers,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            log.warning("request failed %s %s: %s", method, path, exc)
            raise ApiError(OFFLINE_MSG, 0) from exc
        text = resp.text or ""
        try:
            val = resp.json()
        except ValueError:
            val = None
        if not resp.ok and resp.status_code not in allow_status:
            raise ApiError(_error_from(resp.status_code, val, text), resp.status_code)
        return resp.status_code, val if val is not None else {}, text


class ApiClient:
    def __init__(self, base: str, cookie: str = "", token: str = ""):
        self._http = _Http(base, cookie, token)

    @property
    def base(self) -> str:
        return self._http.base

    def with_auth(self, cookie: str = "", token: str = "") -> "ApiClient":
        return ApiClient(self.base, cookie, token)

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        return self._http.request("GET", path, params=params)[1]

    def post(self, path: str, body: Any = None) -> Any:
        return self._http.request("POST", path, json_body=body)[1]

    def ping(self) -> bool:
        try:
            status, _, _ = self._http.request("GET", "/api/health", timeout=(3, 5))
            return 200 <= status < 300
        except ApiError:
            return False

    def login(self, identifier: str, password: str) -> tuple[str, UserInfo]:
        url = f"{self.base}/api/auth/login"
        try:
            resp = self.session_post(url, {"email": identifier, "password": password})
        except requests.RequestException as exc:
            log.warning("login request failed: %s", exc)
            raise ApiError(OFFLINE_MSG, 0) from exc
        try:
            val = resp.json()
        except ValueError:
            val = {}
        if not resp.ok:
            raise ApiError(_error_from(resp.status_code, val, resp.text or ""), resp.status_code)
        pairs: list[str] = []
        try:
            raw_headers = resp.raw.headers.getlist("Set-Cookie")
        except Exception:
            raw_headers = []
        if not raw_headers:
            single = resp.headers.get("Set-Cookie", "")
            if single:
                raw_headers = [single]
        for raw in raw_headers:
            pair = raw.split(";", 1)[0].strip()
            if pair:
                pairs.append(pair)
        if not pairs and resp.cookies:
            pairs = [f"{k}={v}" for k, v in resp.cookies.items()]
        user = UserInfo.from_json(val.get("user") or {})
        return "; ".join(pairs), user

    def session_post(self, url: str, body: dict[str, Any]) -> requests.Response:
        session = requests.Session()
        session.headers["User-Agent"] = USER_AGENT
        return session.post(url, json=body, timeout=(12, 30))

    def me(self) -> Optional[UserInfo]:
        status, val, _ = self._http.request("GET", "/api/account/me", allow_status=(401,))
        if status == 401:
            return None
        return UserInfo.from_json((val or {}).get("user") or {})

    def feed(self) -> FeedData:
        return FeedData.from_json(self.get("/api/feed"))

    def downloads(
        self,
        q: str = "",
        kind: str = "",
        sort: str = "newest",
        limit: int = 24,
        offset: int = 0,
    ) -> tuple[list[Card], int]:
        params = {"q": q, "kind": kind, "sort": sort, "limit": limit, "offset": offset}
        v = self.get("/api/downloads", params)
        return parse_cards(v), parse_total(v)

    def listing(self, listing_id: int) -> Detail:
        return Detail.from_json(self.get(f"/api/listings/{int(listing_id)}"))

    def listing_updates(self, slug: str, limit: int = 5) -> list[dict[str, Any]]:
        v = self.get(f"/api/downloads/{quote(slug)}/updates", {"limit": limit})
        return [x for x in ((v or {}).get("items") or []) if isinstance(x, dict)]

    def listing_comments(self, slug: str) -> dict[str, Any]:
        v = self.get(f"/api/downloads/{quote(slug)}/comments")
        return v if isinstance(v, dict) else {}

    def toggle_favourite(self, slug: str) -> dict[str, Any]:
        return self.post(f"/api/downloads/{quote(slug)}/favourite", {})

    def rate(self, slug: str, rating: int) -> dict[str, Any]:
        return self.post(f"/api/downloads/{quote(slug)}/rate", {"rating": int(rating)})

    def account_library(self, limit: int = 100) -> list[Card]:
        v = self.get("/api/account/library", {"limit": limit})
        return parse_cards(v)

    def download_request(self, slug: str, part: int, edition_id: Optional[int] = None) -> dict[str, Any]:
        body: dict[str, Any] = {"part": int(part)}
        if edition_id is not None:
            body["edition_id"] = int(edition_id)
        v = self.post(f"/api/downloads/{quote(slug)}/request", body)
        return v if isinstance(v, dict) else {}

    def launcher_library(self) -> list[dict[str, Any]]:
        v = self.get("/api/launcher/library")
        return [x for x in ((v or {}).get("items") or []) if isinstance(x, dict)]

    def sync_launcher_library(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        return self.post("/api/launcher/library/sync", {"items": items[:500]})

    def sync_achievements(self, body: dict[str, Any]) -> dict[str, Any]:
        return self.post("/api/account/achievements/sync", body)

    def social_state(self) -> SocialState:
        return SocialState.from_json(self.get("/api/launcher/social/state"))

    def friend_add(self, code: str) -> dict[str, Any]:
        return self.post("/api/launcher/friends/add", {"code": code})

    def friend_respond(self, user_id: int, accept: bool) -> dict[str, Any]:
        return self.post("/api/launcher/friends/respond", {"user_id": int(user_id), "accept": bool(accept)})

    def friend_remove(self, user_id: int) -> dict[str, Any]:
        return self.post("/api/launcher/friends/remove", {"user_id": int(user_id)})

    def set_presence(self, status: str, game_title: str = "", appid: int = 0, slug: str = "") -> dict[str, Any]:
        return self.post(
            "/api/launcher/presence",
            {"status": status, "game_title": game_title, "appid": int(appid), "slug": slug},
        )

    def lan_report(self, network_id: str, cidr: str, broadcast: str) -> dict[str, Any]:
        ip = (cidr or "").split("/")[0].strip()
        return self.post(
            "/api/launcher/lan",
            {"network_id": (network_id or "").strip().lower(), "ip": ip, "cidr": cidr, "broadcast": broadcast},
        )

    def chat_history(self, user_id: int, after_id: int = 0) -> list[dict[str, Any]]:
        v = self.get(f"/api/launcher/chat/{int(user_id)}", {"after_id": int(after_id)})
        return [x for x in ((v or {}).get("messages") or []) if isinstance(x, dict)]

    def chat_send(self, user_id: int, body: str) -> dict[str, Any]:
        return self.post(f"/api/launcher/chat/{int(user_id)}", {"body": body})

    def send_invite(self, to_user_id: int, title: str = "", appid: int = 0, listing_id: int = 0) -> dict[str, Any]:
        return self.post(
            "/api/launcher/invites",
            {"to_user_id": int(to_user_id), "title": title, "appid": int(appid), "listing_id": int(listing_id)},
        )

    def respond_invite(self, invite_id: int, accept: bool) -> dict[str, Any]:
        return self.post(f"/api/launcher/invites/{int(invite_id)}/respond", {"accept": bool(accept)})

    def party_join(self, code: str, title: str = "", appid: int = 0, listing_id: int = 0) -> dict[str, Any]:
        return self.post(
            "/api/launcher/party/join",
            {"code": code, "title": title, "appid": int(appid), "listing_id": int(listing_id)},
        )

    def party_create(self, title: str = "", appid: int = 0, listing_id: int = 0) -> dict[str, Any]:
        return self.post(
            "/api/launcher/party/create",
            {"title": title, "appid": int(appid), "listing_id": int(listing_id)},
        )

    def party_leave(self, code: str) -> dict[str, Any]:
        return self.post("/api/launcher/party/leave", {"code": code})

    def party_state(self, code: str) -> dict[str, Any]:
        return self.get(f"/api/launcher/party/{quote(code)}")

    def voice_ws_url(self, room: str) -> str:
        base = self.base
        if base.startswith("https://"):
            ws_base = "wss://" + base[len("https://"):]
        elif base.startswith("http://"):
            ws_base = "ws://" + base[len("http://"):]
        else:
            ws_base = "wss://" + base
        url = _VoiceUrl(f"{ws_base}/api/launcher/voice/{quote(room.strip().upper(), safe='')}")
        url.auth_token = self._http.token
        url.auth_cookie = self._http.cookie
        return url

    def shop_items(self, game_appid: int = 0) -> list[ShopItem]:
        params = {"game_appid": game_appid} if game_appid else None
        v = self.get("/api/shop/items", params)
        return [ShopItem.from_json(x) for x in ((v or {}).get("items") or []) if isinstance(x, dict)]

    def shop_wallet(self) -> dict[str, Any]:
        return self.get("/api/shop/wallet")

    def shop_inventory(self) -> list[dict[str, Any]]:
        v = self.get("/api/shop/inventory")
        return [x for x in ((v or {}).get("items") or []) if isinstance(x, dict)]

    def shop_purchases(self) -> list[dict[str, Any]]:
        v = self.get("/api/shop/purchases")
        return [x for x in ((v or {}).get("items") or []) if isinstance(x, dict)]

    def shop_buy(self, item_key: str, idempotency_key: Optional[str] = None) -> dict[str, Any]:
        body: dict[str, Any] = {"item_key": item_key}
        if idempotency_key:
            body["idempotency_key"] = idempotency_key
        return self.post("/api/shop/buy", body)

    def shop_refund(self, purchase_id: int, reason: str) -> dict[str, Any]:
        return self.post(f"/api/shop/purchases/{int(purchase_id)}/refund", {"reason": reason})

    def shop_refund_policy(self) -> dict[str, Any]:
        return self.get("/api/shop/refund-policy")

    def minecraft(self) -> dict[str, Any]:
        return self.get("/api/mobile/minecraft")

    def mobile_bootstrap(self) -> dict[str, Any]:
        return self.get("/api/mobile/bootstrap")

    def abs(self, url: str) -> str:
        return abs_url(self.base, url)

    def download_bytes(self, url: str, timeout: float = 20.0) -> bytes:
        full = url if url.startswith("http") else abs_url(self.base, url)
        resp = requests.get(full, timeout=timeout, headers={"User-Agent": USER_AGENT})
        resp.raise_for_status()
        return resp.content
