"""Request/response models for the downloads directory."""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.editions import MAX_EDITIONS


ListingKind = Literal["mod", "game", "localization", "featured", "tool"]


class CompanyIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)
    logo: str = Field(default="", max_length=1024)


class DownloadPartIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    label: str = Field(default="", max_length=60)
    # Release 118: per-part file size, shown next to the part label («پارت 1 · 2 GB»).
    size: str = Field(default="", max_length=24)
    url: str = Field(min_length=1, max_length=1024)


class EditionIn(BaseModel):
    """One edition or DLC of a listing, as the panel's repeater sends it.

    ``id`` is present only for a row that already exists, so the same save can create,
    edit and reorder in one request; ``platform`` is the token a client logo opens, and
    ``is_default`` marks the one entry a card highlights per (platform, kind).
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: int | None = None
    kind: str = Field(default="edition", max_length=16)
    platform: str = Field(default="pc", max_length=16)
    title: str = Field(default="", max_length=120)
    version: str = Field(default="", max_length=40)
    size_label: str = Field(default="", max_length=40)
    file_format: str = Field(default="", max_length=16)
    notes: str = Field(default="", max_length=4000)
    download_parts: list[DownloadPartIn] = Field(default_factory=list)
    archive_password: str = Field(default="", max_length=40)
    is_default: bool = False
    # Read-only fields the API itself returns inside every edition. They are accepted here
    # (and ignored by the service) so a panel can send a loaded edition straight back on
    # edit instead of being refused with «فیلد ناشناخته».
    listing_id: int | None = None
    sort_order: int | None = None
    parts_count: int | None = None
    kind_label: str | None = None
    platform_label: str | None = None
    platform_short: str | None = None


class ProAppearanceIn(BaseModel):
    """The Pro-only look of one listing page (release 78).

    Only Pro accounts may send this block; the route refuses it for everyone else. An
    empty object (or all defaults) clears the special look, so the page returns to its
    ordinary black/olive design.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    hide_logo: bool = False
    accent: str = Field(default="", max_length=16)
    background: str = Field(default="", max_length=16)
    background_image: str = Field(default="", max_length=1024)


class ListingIn(BaseModel):
    """Every field of a listing that the panel may write.

    Unknown fields are refused, so a client cannot smuggle a status or an author id into a
    save. The source sites and client logos are lists of registry ids, in display order;
    ``editions`` is the complete list of versions and DLCs (empty means «none», and the
    listing's own version/parts/archive password stay the default edition).
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=3, max_length=120)
    kind: ListingKind = Field(default="mod")
    summary: str = Field(default="", max_length=240)
    description: str = Field(default="", max_length=600)
    body: str = Field(default="", max_length=20000)
    # Author credit, typed by the admin. It is plain text now: a listing is no longer tied
    # to the account that sent it in, because members no longer send anything in.
    contributor_name: str = Field(default="", max_length=80)
    # The legacy single-source text fields. They are still written for a listing saved
    # with them, and they are what an old listing shows when it has no registry sources.
    source_site_name: str = Field(default="", max_length=120)
    source_site_url: str = Field(default="", max_length=1024)
    source_site_logo: str = Field(default="", max_length=1024)
    source_ids: list[int] | None = Field(default=None, max_length=6)
    client_ids: list[int] | None = Field(default=None, max_length=6)
    editions: list[EditionIn] | None = Field(default=None, max_length=MAX_EDITIONS)
    images: list[str] = Field(default_factory=list, max_length=6)
    requirements_min: str = Field(default="", max_length=2000)
    requirements_recommended: str = Field(default="", max_length=2000)
    # The registry link («شرکت / ناشر»): an existing id or a typed name the server finds
    # or creates. ``companies`` stays for an old panel and as the legacy mirror.
    company_id: int | None = None
    company_name: str = Field(default="", max_length=80)
    companies: list[CompanyIn] = Field(default_factory=list, max_length=2)
    download_parts: list[DownloadPartIn] = Field(default_factory=list)
    archive_password: str = Field(default="", max_length=120)
    tags: list[str] = Field(default_factory=list, max_length=8)
    file_size_label: str = Field(default="", max_length=40)
    # The format token next to the size: RAR, ZIP, 7Z, EXE. Empty hides that half of the line.
    file_format: str = Field(default="", max_length=16)
    # The publisher's own version label under the title. Empty means the line is not drawn.
    version: str = Field(default="", max_length=40)
    # Video of this listing: آپارات یا یوتیوب only. A foreign link is refused with a
    # Persian message; the provider and embed address are derived on the server.
    video_url: str = Field(default="", max_length=500)
    # The game a mod / فارسی‌ساز / ابزار is for (an approved game listing id), or null.
    game_listing_id: int | None = None
    # Pro-only appearance (release 78): refused on the server for a non-Pro account.
    pro_appearance: ProAppearanceIn | None = None
    # Release 108: «تصاویر/UI این پروژه با هوش مصنوعی ساخته شده» — puts the
    # «ساخته شده با هوش مصنوعی» badge on the listing (ai_detected is set by the checker).
    ai_declared: bool = False
    # Release 117: price in Toman for a paid listing (NULL = free). A positive price draws
    # the «پولی — N تومان» badge and turns the download button into a link to the source.
    price_toman: int | None = Field(default=None, ge=0, le=1_000_000_000)


class DownloadPublishIn(ListingIn):
    """The publishing panel. Staff only: content_admin, admin or owner.

    ``status`` is honoured for staff; there is no other way in, because the member
    submission flow was removed in R1-lite13.
    """

    status: str | None = Field(default=None, pattern=r"^(pending|approved)$")
    # Kept so an older panel build still saves; a listing no longer points at a single
    # registry row through this field, it uses ``source_ids``.
    source_id: int | None = None


class DownloadAdminUpdateIn(ListingIn):
    """The admin edit form: every public field plus review state."""

    status: str | None = Field(default=None, pattern=r"^(pending|approved|rejected|unpublished)$")
    moderation_note: str = Field(default="", max_length=500)
    pinned_related: list[int] = Field(default_factory=list, max_length=6)
    source_id: int | None = None


class EditionCreateIn(EditionIn):
    """One new edition of a listing, added from the panel's edition endpoints."""


class EditionUpdateIn(BaseModel):
    """A partial edit of one edition; only the fields sent are changed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: str | None = Field(default=None, max_length=16)
    platform: str | None = Field(default=None, max_length=16)
    title: str | None = Field(default=None, max_length=120)
    version: str | None = Field(default=None, max_length=40)
    size_label: str | None = Field(default=None, max_length=40)
    file_format: str | None = Field(default=None, max_length=16)
    notes: str | None = Field(default=None, max_length=4000)
    download_parts: list[DownloadPartIn] | None = Field(default=None)
    archive_password: str | None = Field(default=None, max_length=40)
    is_default: bool | None = None
    listing_id: int | None = None
    sort_order: int | None = None
    parts_count: int | None = None
    kind_label: str | None = None
    platform_label: str | None = None
    platform_short: str | None = None


class EditionReorderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[int] = Field(min_length=1, max_length=MAX_EDITIONS)


class DownloadModerationIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    action: str = Field(pattern=r"^(approve|reject|unpublish)$")
    note: str = Field(default="", max_length=500)


class ListingPatchIn(BaseModel):
    """One entry of a listing's update feed: version, headline, body and its own date.

    ``released_at`` is a date (``YYYY-MM-DD``) or a full ISO timestamp; empty means the entry
    is dated by when it was written. The body is plain text with line breaks, never markdown.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    version: str = Field(default="", max_length=40)
    title: str = Field(min_length=2, max_length=120)
    body: str = Field(default="", max_length=20000)
    released_at: str | None = Field(default=None, max_length=40)


class ListingPatchUpdateIn(BaseModel):
    """A partial edit of one patch entry; only the fields sent are changed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    version: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, min_length=2, max_length=120)
    body: str | None = Field(default=None, max_length=20000)
    released_at: str | None = Field(default=None, max_length=40)


class RatingIn(BaseModel):
    """One star rating: an integer 1..5. Rating again replaces the account's own value."""

    model_config = ConfigDict(extra="forbid")

    value: int = Field(ge=1, le=5)


class DownloadCommentIn(BaseModel):
    """One comment. ``website`` is the hidden honeypot (must stay empty) and ``form_token``
    is the server-signed stamp of when the form was drawn, so a post faster than three
    second — or a bot that never loaded the form — is refused."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    body: str = Field(min_length=2, max_length=2000)
    parent_id: int | None = None
    website: str = Field(default="", max_length=200)
    form_token: str = Field(default="", max_length=1000)
    # R1-lite23, «فقط برای یک نفر»: the exact username of the one account that may read this
    # comment. Empty means an ordinary public comment. The server resolves the username to an
    # account itself (exact match only) and refuses an unknown one with a clear message, so a
    # client can never address a comment by a guessed numeric id.
    visible_to_username: str = Field(default="", max_length=32)


class AdultFlagIn(BaseModel):
    """The staff 18+ toggle of one listing (release 102)."""

    model_config = ConfigDict(extra="forbid")
    is_adult: bool


class AdultScanIn(BaseModel):
    """A batch pass of the local image heuristic over unchecked listings."""

    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=100, ge=1, le=500)
    force: bool = False


class AIDeclaredIn(BaseModel):
    """The staff toggle of the «ساخته شده با هوش مصنوعی» badge on one listing (release 108)."""

    model_config = ConfigDict(extra="forbid")
    ai_declared: bool


class AIScanIn(BaseModel):
    """A batch pass of the AI-signature check over unchecked listings (release 108)."""

    model_config = ConfigDict(extra="forbid")
    limit: int = Field(default=100, ge=1, le=500)
    force: bool = False


class DownloadListingOut(BaseModel):
    id: int
    slug: str
    title: str
    kind: str
    kind_label: str
    summary: str
    description: str
    body: str
    # The registry sources of this listing (1..6), each resolved to name/logo/url, and the
    # one legacy source a listing published before this shape still shows.
    sources: list[dict] = []
    source_site_name: str
    source_site_url: str
    source_site_logo: str
    # The client/platform logos under the cover (0..6), resolved the same way.
    clients: list[dict] = []
    editions: list[dict] = []
    platforms: list[str] = []
    editions_count: int = 0
    dlc_count: int = 0
    images: list[str]
    requirements_min: str
    requirements_recommended: str
    companies: list[dict]
    company: dict | None = None
    company_id: int | None = None
    download_parts: list[dict]
    archive_password: str
    tags: list[str]
    file_size_label: str
    file_format: str = ""
    contributor_name: str
    version: str = ""
    # The listing's video: the typed address, its provider (aparat | youtube) and the
    # embed address the server built. Empty strings mean there is no video.
    video_url: str = ""
    video_provider: str = ""
    video_provider_label: str = ""
    video_embed: str = ""
    latest_version: str = ""
    patch_count: int = 0
    last_update_at: str | None = None
    status: str
    download_count: int = 0
    view_count: int = 0
    rating_avg: float = 0
    rating_count: int = 0
    my_rating: int = 0
    is_adult: bool = False
    created_at: str | None = None
    published_at: str | None = None

    @field_validator("kind", mode="before")
    @classmethod
    def _persian_kind(cls, value: Any) -> Any:
        """Accept the Persian label the panel shows («ابزار») as its token."""
        if isinstance(value, str) and not value.strip().isascii():
            from app.services.downloads import normalize_kind
            return normalize_kind(value)
        return value
