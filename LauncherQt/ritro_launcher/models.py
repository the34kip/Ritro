"""API data models. Plain dataclasses; no Qt import so they are unit-testable."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import config as _config


def _s(v: Any) -> str:
    if v is None:
        return ""
    return str(v)


def _i(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _f(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _b(v: Any) -> bool:
    return bool(v)


def _str_list(v: Any) -> list[str]:
    if isinstance(v, list):
        return [_s(x) for x in v if x is not None]
    return []


def abs_url(base: str, path: str) -> str:
    p = (path or "").strip()
    if not p:
        return ""
    if p.startswith("data:"):
        return p
    if p.startswith("http://") or p.startswith("https://"):
        return p
    if p.startswith("//"):
        return "https:" + p
    b = (base or _config.DEFAULT_BASE_URL).strip().rstrip("/")
    if not b.startswith("http://") and not b.startswith("https://"):
        b = "https://" + b
    if p.startswith("/"):
        return b + p
    return b + "/" + p


@dataclass
class Card:
    id: int = 0
    slug: str = ""
    title: str = ""
    kind: str = ""
    kind_label: str = ""
    cover: str = ""
    summary: str = ""
    rating_avg: float = 0.0
    rating_count: int = 0
    version: str = ""
    size_label: str = ""
    format: str = ""
    tags: list[str] = field(default_factory=list)
    download_count: int = 0
    steam_appid: int = 0
    is_adult: bool = False

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "Card":
        v = v or {}
        cover = _s(v.get("cover"))
        if not cover:
            imgs = v.get("images")
            if isinstance(imgs, list) and imgs:
                cover = _s(imgs[0])
        version = _s(v.get("latest_version")) or _s(v.get("version"))
        return cls(
            id=_i(v.get("id")),
            slug=_s(v.get("slug")),
            title=_s(v.get("title")),
            kind=_s(v.get("kind")),
            kind_label=_s(v.get("kind_label")),
            cover=cover,
            summary=_s(v.get("summary")),
            rating_avg=_f(v.get("rating_avg")),
            rating_count=_i(v.get("rating_count")),
            version=version,
            size_label=_s(v.get("file_size_label")),
            format=_s(v.get("file_format")),
            tags=_str_list(v.get("tags")),
            download_count=_i(v.get("download_count")),
            steam_appid=_i(v.get("steam_appid")),
            is_adult=_b(v.get("is_adult")),
        )


@dataclass
class FeedRow:
    key: str = ""
    title: str = ""
    eyebrow: str = ""
    items: list[Card] = field(default_factory=list)

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "FeedRow":
        v = v or {}
        items = [Card.from_json(x) for x in (v.get("items") or []) if isinstance(x, dict)]
        return cls(key=_s(v.get("key")), title=_s(v.get("title")), eyebrow=_s(v.get("eyebrow")), items=items)


@dataclass
class FeedData:
    top_picks: list[Card] = field(default_factory=list)
    rows: list[FeedRow] = field(default_factory=list)

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "FeedData":
        v = v or {}
        picks = [Card.from_json(x) for x in (v.get("top_picks") or []) if isinstance(x, dict)]
        rows: list[FeedRow] = []
        for row in v.get("rows") or []:
            if not isinstance(row, dict):
                continue
            parsed = FeedRow.from_json(row)
            if parsed.items:
                rows.append(parsed)
        return cls(top_picks=picks, rows=rows)


@dataclass
class Part:
    label: str = ""
    url: str = ""
    hosted: bool = False

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "Part":
        v = v or {}
        return cls(label=_s(v.get("label")), url=_s(v.get("url")), hosted=_b(v.get("hosted")))


@dataclass
class Edition:
    id: int = 0
    kind: str = ""
    title: str = ""
    platform_label: str = ""
    version: str = ""
    size_label: str = ""
    file_format: str = ""
    notes: str = ""
    archive_password: str = ""
    parts: list[Part] = field(default_factory=list)

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "Edition":
        v = v or {}
        platform = _s(v.get("platform_label")) or _s(v.get("platform_short"))
        parts = [Part.from_json(x) for x in (v.get("download_parts") or []) if isinstance(x, dict)]
        return cls(
            id=_i(v.get("id")),
            kind=_s(v.get("kind")),
            title=_s(v.get("title")),
            platform_label=platform,
            version=_s(v.get("version")),
            size_label=_s(v.get("size_label")),
            file_format=_s(v.get("file_format")),
            notes=_s(v.get("notes")),
            archive_password=_s(v.get("archive_password")),
            parts=parts,
        )


@dataclass
class Detail:
    id: int = 0
    slug: str = ""
    url_path: str = ""
    title: str = ""
    kind: str = ""
    kind_label: str = ""
    summary: str = ""
    description: str = ""
    body: str = ""
    cover: str = ""
    images: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    version: str = ""
    size_label: str = ""
    format: str = ""
    publisher: str = ""
    steam_appid: int = 0
    requirements_min: str = ""
    requirements_recommended: str = ""
    archive_password: str = ""
    parts: list[Part] = field(default_factory=list)
    editions: list[Edition] = field(default_factory=list)
    rating_avg: float = 0.0
    rating_count: int = 0
    download_count: int = 0
    is_adult: bool = False

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "Detail":
        v = v or {}
        l = v.get("listing") if isinstance(v.get("listing"), dict) else v
        images = _str_list(l.get("images"))
        cover = _s(l.get("cover")) or (images[0] if images else "")
        parts = [Part.from_json(x) for x in (l.get("download_parts") or []) if isinstance(x, dict)]
        editions = [Edition.from_json(x) for x in (l.get("editions") or []) if isinstance(x, dict)]
        steam_block = v.get("steam") if isinstance(v.get("steam"), dict) else l.get("steam")
        appid = 0
        if isinstance(steam_block, dict):
            appid = _i(steam_block.get("appid"))
        if appid <= 0:
            appid = _i(l.get("steam_appid"))
        version = _s(l.get("latest_version")) or _s(l.get("version"))
        return cls(
            id=_i(l.get("id")),
            slug=_s(l.get("slug")),
            url_path=_s(l.get("url")),
            title=_s(l.get("title")),
            kind=_s(l.get("kind")),
            kind_label=_s(l.get("kind_label")),
            summary=_s(l.get("summary")),
            description=_s(l.get("description")),
            body=_s(l.get("body")),
            cover=cover,
            images=images,
            tags=_str_list(l.get("tags")),
            version=version,
            size_label=_s(l.get("file_size_label")),
            format=_s(l.get("file_format")),
            publisher=_s(l.get("publisher")),
            steam_appid=appid,
            requirements_min=_s(l.get("requirements_min")),
            requirements_recommended=_s(l.get("requirements_recommended")),
            archive_password=_s(l.get("archive_password")),
            parts=parts,
            editions=editions,
            rating_avg=_f(l.get("rating_avg")),
            rating_count=_i(l.get("rating_count")),
            download_count=_i(l.get("download_count")),
            is_adult=_b(l.get("is_adult")),
        )


@dataclass
class UserInfo:
    id: int = 0
    username: str = ""
    display_name: str = ""
    email: str = ""
    role: str = ""
    level: int = 1
    is_pro: bool = False
    pro_expires_at: str = ""
    public_id: str = ""
    avatar: str = ""
    github_linked: bool = False
    github_username: str = ""
    steam_linked: bool = False
    steam_persona: str = ""
    has_password: bool = False

    @property
    def name(self) -> str:
        return self.display_name or self.username or self.email or f"#{self.id}"

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "UserInfo":
        v = v or {}
        github = v.get("github") if isinstance(v.get("github"), dict) else {}
        steam = v.get("steam") if isinstance(v.get("steam"), dict) else {}
        avatar = _s(v.get("avatar"))
        if not avatar:
            for key in ("github_avatar_url", "steam_avatar_url", "google_avatar_url"):
                if _s(v.get(key)):
                    avatar = _s(v.get(key))
                    break
        return cls(
            id=_i(v.get("id")),
            username=_s(v.get("username")),
            display_name=_s(v.get("display_name")),
            email=_s(v.get("email")),
            role=_s(v.get("role")),
            level=_i(v.get("level")) or 1,
            is_pro=_b(v.get("is_pro")),
            pro_expires_at=_s(v.get("pro_expires_at")),
            public_id=_s(v.get("public_id")),
            avatar=avatar,
            github_linked=_b(github.get("linked")),
            github_username=_s(github.get("username")),
            steam_linked=_b(steam.get("linked")),
            steam_persona=_s(steam.get("persona")),
            has_password=_b(v.get("has_password")),
        )


@dataclass
class SocialUser:
    user_id: int = 0
    public_id: str = ""
    username: str = ""
    display_name: str = ""
    avatar: str = ""
    level: int = 1
    is_pro: bool = False
    status: str = "offline"
    game_title: str = ""
    appid: int = 0
    slug: str = ""
    zt_ip: str = ""
    lan_network: str = ""
    broadcast: str = ""

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "SocialUser":
        v = v or {}
        return cls(
            user_id=_i(v.get("user_id")),
            public_id=_s(v.get("public_id")),
            username=_s(v.get("username")),
            display_name=_s(v.get("display_name")),
            avatar=_s(v.get("avatar")),
            level=_i(v.get("level")) or 1,
            is_pro=_b(v.get("is_pro")),
            status=_s(v.get("status")) or "offline",
            game_title=_s(v.get("game_title")),
            appid=_i(v.get("appid")),
            slug=_s(v.get("slug")),
            zt_ip=_s(v.get("zt_ip")),
            lan_network=_s(v.get("lan_network")),
            broadcast=_s(v.get("broadcast")),
        )

    @property
    def name(self) -> str:
        return self.display_name or self.username or self.public_id or f"#{self.user_id}"

    def playing(self) -> bool:
        return self.status == "playing" and bool(self.game_title.strip())


@dataclass
class InviteItem:
    id: int = 0
    from_user: SocialUser = field(default_factory=SocialUser)
    title: str = ""
    appid: int = 0
    listing_id: int = 0
    room_code: str = ""
    network_id: str = ""
    host_zt_ip: str = ""
    broadcast: str = ""

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "InviteItem":
        v = v or {}
        return cls(
            id=_i(v.get("id")),
            from_user=SocialUser.from_json(v.get("from") or {}),
            title=_s(v.get("title")),
            appid=_i(v.get("appid")),
            listing_id=_i(v.get("listing_id")),
            room_code=_s(v.get("room_code")),
            network_id=_s(v.get("network_id")),
            host_zt_ip=_s(v.get("host_zt_ip")),
            broadcast=_s(v.get("broadcast")),
        )


@dataclass
class SocialState:
    me: SocialUser = field(default_factory=SocialUser)
    friend_code: str = ""
    friends: list[SocialUser] = field(default_factory=list)
    incoming: list[SocialUser] = field(default_factory=list)
    outgoing: list[SocialUser] = field(default_factory=list)
    invites: list[InviteItem] = field(default_factory=list)
    unread: dict[int, int] = field(default_factory=dict)
    playing: list[SocialUser] = field(default_factory=list)

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "SocialState":
        v = v or {}
        me = SocialUser.from_json(v.get("me") or {})
        unread: dict[int, int] = {}
        for k, n in (v.get("unread") or {}).items():
            try:
                unread[int(k)] = _i(n)
            except (TypeError, ValueError):
                continue
        return cls(
            me=me,
            friend_code=_s(v.get("friend_code")) or me.public_id,
            friends=[SocialUser.from_json(x) for x in (v.get("friends") or []) if isinstance(x, dict)],
            incoming=[SocialUser.from_json(x) for x in (v.get("incoming") or []) if isinstance(x, dict)],
            outgoing=[SocialUser.from_json(x) for x in (v.get("outgoing") or []) if isinstance(x, dict)],
            invites=[InviteItem.from_json(x) for x in (v.get("invites") or []) if isinstance(x, dict)],
            unread=unread,
            playing=[SocialUser.from_json(x) for x in (v.get("playing") or []) if isinstance(x, dict)],
        )

    def unread_total(self) -> int:
        return sum(self.unread.values())


@dataclass
class ChatMsg:
    id: int = 0
    from_me: bool = False
    body: str = ""
    created_at: int = 0

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "ChatMsg":
        v = v or {}
        return cls(id=_i(v.get("id")), from_me=_b(v.get("from_me")), body=_s(v.get("body")), created_at=_i(v.get("created_at")))


@dataclass
class ShopItem:
    id: int = 0
    key: str = ""
    name: str = ""
    description: str = ""
    kind: str = ""
    rarity: str = ""
    price_rp: int = 0
    game_appid: int = 0
    owned: bool = False

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "ShopItem":
        v = v or {}
        return cls(
            id=_i(v.get("id")),
            key=_s(v.get("key")),
            name=_s(v.get("name")),
            description=_s(v.get("description")),
            kind=_s(v.get("kind")),
            rarity=_s(v.get("rarity")),
            price_rp=_i(v.get("price_rp")),
            game_appid=_i(v.get("game_appid")),
            owned=_b(v.get("owned")),
        )


@dataclass
class Purchase:
    id: int = 0
    item_key: str = ""
    item_name: str = ""
    price_rp: int = 0
    status: str = ""
    created_at: str = ""
    can_request_refund: bool = False

    @classmethod
    def from_json(cls, v: dict[str, Any]) -> "Purchase":
        v = v or {}
        return cls(
            id=_i(v.get("id")),
            item_key=_s(v.get("item_key")),
            item_name=_s(v.get("item_name")),
            price_rp=_i(v.get("price_rp")),
            status=_s(v.get("status")),
            created_at=_s(v.get("created_at")),
            can_request_refund=_b(v.get("can_request_refund")),
        )


def parse_cards(v: dict[str, Any]) -> list[Card]:
    return [Card.from_json(x) for x in ((v or {}).get("items") or []) if isinstance(x, dict)]


def parse_total(v: dict[str, Any]) -> int:
    return _i((v or {}).get("total"))
