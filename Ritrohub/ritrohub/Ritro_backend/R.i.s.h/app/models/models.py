from datetime import date, datetime, timezone
import secrets
from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

def utcnow(): return datetime.now(timezone.utc)

def new_public_id(): return str(secrets.randbelow(90_000_000) + 10_000_000)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True, index=True, nullable=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    public_id: Mapped[str] = mapped_column(String(12), unique=True, index=True, default=new_public_id)
    display_name: Mapped[str] = mapped_column(String(20), default="")
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)   # NULL for Steam/phone-only accounts
    role: Mapped[str] = mapped_column(String(16), default="member")   # member | content_admin | admin | owner
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, index=True, nullable=True)   # E.164, verified by SMS code
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    steam_id: Mapped[str | None] = mapped_column(String(20), unique=True, index=True, nullable=True)   # SteamID64
    steam_persona: Mapped[str] = mapped_column(String(80), default="")
    steam_avatar_url: Mapped[str] = mapped_column(String(512), default="")
    steam_profile_url: Mapped[str] = mapped_column(String(512), default="")
    steam_linked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, index=True, nullable=True)   # Google account id ("sub" claim)
    google_email: Mapped[str] = mapped_column(String(320), default="")
    google_avatar_url: Mapped[str] = mapped_column(String(512), default="")
    google_linked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    github_id: Mapped[str | None] = mapped_column(String(32), unique=True, index=True, nullable=True)
    github_username: Mapped[str] = mapped_column(String(80), default="")
    github_avatar_url: Mapped[str] = mapped_column(String(512), default="")
    github_profile_url: Mapped[str] = mapped_column(String(512), default="")
    github_linked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_trusted: Mapped[bool] = mapped_column(Boolean, default=False)   # کاربر ویژه: may publish listings from the panel (pending review)
    # Pro account (release 78): granted only by the owner in the owner panel. An account
    # with the flag on and no expiry (or an expiry still in the future) gets the olive
    # star, the «پرو» marker and the «ظاهر خاص» section on its own listings.
    is_pro: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    pro_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set by a content admin: this account may read, rate and save, but its comments are
    # refused on the server. The users table shows it as «بی‌صدا».
    comment_muted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Player level synced from the Windows launcher (R1-final11): xp and the level computed
    # from it (50 * k^2 curve), launcher counts, and whether the public member page shows it.
    xp: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    level: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    achievements_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    games_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    level_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    show_level: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Release 81: the account's own profile look — avatar, short bio, pinned favourite
    # games for everyone; banner image and colours for Pro accounts. Checked on save by
    # app.services.profiles; NULL or empty renders the profile exactly as before.
    profile_appearance: Mapped[dict | None] = mapped_column(JSON, nullable=True)

class SessionToken(Base):
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Which device this session belongs to (R1-lite18). ``device_id`` is the random value of
    # the browser's device cookie, so two sessions of one account on one browser are one
    # device; ``device_label`` is a plain label derived from the User-Agent («کروم روی ویندوز»).
    # ``last_seen_at`` moves on use (at most once an hour) and is what the 90-day idle rule
    # reads; ``expires_at`` is the absolute 365-day cap.
    device_id: Mapped[str] = mapped_column(String(64), default="", server_default="")
    device_label: Mapped[str] = mapped_column(String(80), default="", server_default="")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class AuthFlow(Base):
    """One started OAuth/OpenID flow, so a callback's state is checked once and only once.

    The signed cookie binds the browser; this row is the server's own record. A callback
    must match an unused, unexpired row of the same provider (and mode, for a Steam link),
    and is marked used in the same transaction, so a replayed or foreign state fails even
    if someone copied the cookie. ``state_hash`` is a digest, never the state itself.
    """
    __tablename__ = "auth_flows"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    state_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    provider: Mapped[str] = mapped_column(String(16), index=True)
    mode: Mapped[str] = mapped_column(String(16), default="login")
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ip: Mapped[str] = mapped_column(String(64), default="")
    device_id: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class EmailActionToken(Base):
    __tablename__ = "email_action_tokens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(24), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SupportTicket(Base):
    __tablename__ = "support_tickets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), default="")
    email: Mapped[str] = mapped_column(String(320), default="")
    topic: Mapped[str] = mapped_column(String(40), default="general", index=True)
    subject: Mapped[str] = mapped_column(String(120))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_admin_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SupportTicketMessage(Base):
    __tablename__ = "support_ticket_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("support_tickets.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text)
    is_staff: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    author: Mapped["User"] = relationship()


class PhoneOtp(Base):
    __tablename__ = "phone_otps"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    phone: Mapped[str] = mapped_column(String(20), index=True)
    purpose: Mapped[str] = mapped_column(String(12))                      # login | link
    channel: Mapped[str] = mapped_column(String(12), default="sms", server_default="sms")   # sms | telegram
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(48), index=True)
    detail: Mapped[str] = mapped_column(String(300), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)



class AdminEmailAllowlist(Base):
    __tablename__ = "admin_email_allowlist"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AdminCapability(Base):
    """Owner-controlled capability matrix (R1-final8).

    One row switches a named capability either for a role (``role`` set, ``user_id`` NULL —
    the role default/override) or for one staff account (``user_id`` set, ``role`` NULL —
    that account's own override). The effective set for an account is the role row when it
    exists, else the built-in role default, then the account's own row when it exists.
    The owner role always has every capability and is never stored here as limited.
    """
    __tablename__ = "admin_capabilities"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    role: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    capability: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    __table_args__ = (
        UniqueConstraint("user_id", "capability", name="uq_admin_capabilities_user_cap"),
        UniqueConstraint("role", "capability", name="uq_admin_capabilities_role_cap"),
        CheckConstraint("(user_id IS NOT NULL) <> (role IS NOT NULL)",
                        name="ck_admin_capabilities_one_scope"),
    )


class SiteContentVersion(Base):
    """Immutable snapshots for centrally managed public website identity/content."""
    __tablename__ = "site_content_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)  # draft | published | archived
    content: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    restored_from_id: Mapped[int | None] = mapped_column(ForeignKey("site_content_versions.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Company(Base):
    """A studio or publisher a listing belongs to («شرکت / ناشر»).

    Listings link through ``download_listings.company_id``; ``/<slug>`` is the public
    company page.  The name is the owner's spelling (Persian or Latin), ``name_en`` is
    optional for search and the logo/url are optional so text-only companies work.
    """
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    name_en: Mapped[str | None] = mapped_column(String(80), nullable=True)
    logo: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DownloadListing(Base):
    """A published or pending download entry of the Ritro downloads directory.

    A listing is a page of its own: source site with logo, kind, gallery, long body,
    minimum/recommended requirements, up to three companies, numbered download parts,
    an optional archive password and tags. Only status "approved" is public.
    """
    __tablename__ = "download_listings"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected', 'unpublished')",
                        name="ck_download_listings_status"),
        CheckConstraint("kind IN ('mod', 'game', 'localization', 'featured', 'tool')",
                        name="ck_download_listings_kind"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(120))
    # mod | game | localization | featured | tool («ابزار»: a program — a localization
    # maker, a mod manager, a patcher — as opposed to a game, a mod or a translation).
    kind: Mapped[str] = mapped_column(String(20), default="mod", index=True)
    summary: Mapped[str] = mapped_column(String(240), default="")
    description: Mapped[str] = mapped_column(Text, default="")                # short intro, kept for the list view
    body: Mapped[str] = mapped_column(Text, default="")                       # long page text

    source_id: Mapped[int | None] = mapped_column(ForeignKey("source_sites.id", ondelete="SET NULL"),
                                                 nullable=True, index=True)  # registry source when picked from the list
    source_site_name: Mapped[str] = mapped_column(String(120))
    source_site_url: Mapped[str] = mapped_column(String(1024), default="")
    source_site_logo: Mapped[str] = mapped_column(String(1024), default="")    # /assets path or https URL

    images: Mapped[list] = mapped_column(JSON, default=list)                   # gallery, first one is the cover
    # Release 108: tagged gallery media (images with orientation + external trailer
    # links from Steam). ``images`` stays the plain cover/gallery URL list the site
    # already reads; this carries the extra metadata and the external videos.
    gallery_media: Mapped[list] = mapped_column(JSON, default=list)
    requirements_min: Mapped[str] = mapped_column(Text, default="")
    requirements_recommended: Mapped[str] = mapped_column(Text, default="")
    companies: Mapped[list] = mapped_column(JSON, default=list)                # [{name, logo}] max 3
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"),
                                                   nullable=True, index=True)
    company: Mapped["Company | None"] = relationship("Company", lazy="select")
    download_parts: Mapped[list] = mapped_column(JSON, default=list)           # [{label, url}]
    archive_password: Mapped[str] = mapped_column(String(120), default="")
    tags: Mapped[list] = mapped_column(JSON, default=list)                     # ["Deadlock#", "Shader"]
    tags_pending: Mapped[list] = mapped_column(JSON, default=list)             # new tags awaiting approval
    pinned_related: Mapped[list] = mapped_column(JSON, default=list)           # listing ids an admin pinned
    # The game a mod / فارسی‌ساز / ابزار is for (R1-final11): explicit relation the panel
    # writes; the shared-tag fallback stays for rows saved before this column existed.
    game_listing_id: Mapped[int | None] = mapped_column(ForeignKey("download_listings.id", ondelete="SET NULL"), nullable=True, index=True)
    # The game's Steam App ID when the panel imported its details and cover from Steam
    # (release 68). Nullable: a listing with no Steam link keeps NULL, and a later refresh
    # of the cover reads this id back.
    steam_appid: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    # Release 78: Pro-only look of this listing page (hide logo, accent/background colour,
    # background image). NULL or empty means the page renders exactly as before.
    pro_appearance: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Release 79: Steam popularity sync. ``steam_rank`` is the position on Steam's public
    # most-played / top-sellers lists (lower is more popular) and ``steam_synced_at`` says
    # when the sync last checked this appid. A crawler-discovered match can carry its
    # confidence score and the proposed match JSON until an admin applies it.
    steam_rank: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    steam_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    steam_match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    steam_match: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # A video of this listing (آپارات یا یوتیوب only). The URL is stored exactly as typed;
    # provider/embed are resolved and validated on save by app/services/video.py, so the
    # frontend never has to guess a host or build an embed address itself.
    video_url: Mapped[str | None] = mapped_column(String(500), nullable=True, default="")
    video_provider: Mapped[str] = mapped_column(String(16), default="", server_default="")
    video_embed: Mapped[str] = mapped_column(String(500), default="", server_default="")

    file_size_label: Mapped[str] = mapped_column(String(40), default="")
    # The archive/format token the publisher typed («RAR», «ZIP», «7Z», «EXE»), drawn next to
    # the size as one metadata line: «RAR · ۲۶ مگابایت». Empty means only the size is shown.
    file_format: Mapped[str | None] = mapped_column(String(16), nullable=True, default="")
    # The version the publisher typed («v1.2.3», «نسخهٔ ۲٫۱», a build tag). Plain text, trimmed,
    # 40 characters at most, and never validated beyond that: it is the publisher's own label.
    version: Mapped[str | None] = mapped_column(String(40), default="", nullable=True)
    # Denormalised patch-notes summary (see app/services/patches.py). Recomputed on every
    # patch create/update/delete and whenever the listing's own version changes, so a card
    # can show «آخرین تغییر» / «+N تغییر» without a second query per listing.
    patch_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_update_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    latest_version: Mapped[str | None] = mapped_column(String(40), default="", nullable=True)
    contributor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    contributor_name: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    moderation_note: Mapped[str] = mapped_column(String(500), default="")
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    download_count: Mapped[int] = mapped_column(Integer, default=0)
    view_count: Mapped[int] = mapped_column(Integer, default=0)   # detail-page views (not the /go redirect)
    # Denormalised star rating (1–5) of this listing. Recomputed from listing_ratings on
    # every rate/change/delete, so sorting by them costs no join (see app/services/ratings.py).
    rating_avg: Mapped[float] = mapped_column(Float, default=0.0)
    rating_count: Mapped[int] = mapped_column(Integer, default=0)
    # Release 102: the 18+ content flag. Set by the local image heuristic
    # (app.services.adult) or by a staff toggle in the panel; a manual decision (source
    # "manual") is never overwritten by a later automatic pass. The public payload carries
    # is_adult so cards draw the blurred placeholder with the «محتوای +۱۸» badge until the
    # visitor opts in from the account settings.
    is_adult: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    adult_source: Mapped[str] = mapped_column(String(16), default="", server_default="")
    adult_score: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    adult_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Release 108: the «ساخته شده با هوش مصنوعی» badge. ai_declared is the uploader's own
    # checkbox (also editable in the panel), ai_detected is the automatic signature check
    # (app.services.ai_check), ai_reasons is the JSON list of what the check found.
    ai_declared: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ai_detected: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ai_reasons: Mapped[list] = mapped_column(JSON, default=list)
    ai_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Release 117: a paid listing (e.g. a paid فارسی‌ساز sold on its source site). NULL means
    # free; a positive number is the price in Toman shown on the «پولی — N تومان» badge, and
    # the page's buy button points at the source product page instead of a file link.
    price_toman: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


class ListingPatch(Base):
    """One entry of a listing's update feed («اخبار و تغییرات»), Steam-style.

    Many per listing, newest first. ``released_at`` is the date the publisher gives (it may
    be in the past and it may be empty, in which case ``created_at`` stands in for ordering);
    the body is plain text, drawn with ``white-space: pre-line`` and never parsed as markdown.
    Staff and the listing's own author may write these.
    """
    __tablename__ = "listing_patches"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"), index=True)
    version: Mapped[str] = mapped_column(String(40), default="")
    title: Mapped[str] = mapped_column(String(120), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ListingEdition(Base):
    """One downloadable edition (platform build) or DLC of a listing.

    The owner's ask: next to a game's logo the page says which versions exist — a PC build
    and a mobile build, plus the DLCs, each downloadable, in a dropdown. A listing keeps
    many of these rows; its own ``version``, ``download_parts`` and ``archive_password``
    stay the default edition, so a listing with no rows here renders as it always did.

    ``kind`` is ``edition`` (another build of the same thing) or ``dlc`` (extra content).
    ``platform`` is the same short vocabulary the client registry uses, so a client logo
    can open exactly the editions of its platform. ``is_default`` marks the entry a card
    highlights: at most one row per (platform, kind) pair, enforced by the API.
    Rows read by ``sort_order`` and then by id, never by insertion order alone.
    """

    __tablename__ = "listing_editions"
    __table_args__ = (
        CheckConstraint("kind IN ('edition', 'dlc')", name="ck_listing_editions_kind"),
        CheckConstraint("platform IN ('pc', 'android', 'ios', 'console', 'mac', 'linux', 'other')",
                        name="ck_listing_editions_platform"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"),
                                            index=True)
    kind: Mapped[str] = mapped_column(String(16), default="edition", index=True)
    platform: Mapped[str] = mapped_column(String(16), default="pc", index=True)
    # The label the publisher typed: «نسخهٔ کامپیوتر», «نسخهٔ موبایل», «DLC: Grimm Troupe».
    title: Mapped[str] = mapped_column(String(120), default="")
    version: Mapped[str] = mapped_column(String(40), default="")
    size_label: Mapped[str] = mapped_column(String(40), default="")
    file_format: Mapped[str] = mapped_column(String(16), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    download_parts: Mapped[list] = mapped_column(JSON, default=list)     # [{label, url}]
    archive_password: Mapped[str] = mapped_column(String(40), default="")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ListingSource(Base):
    """One source site of a listing: several sites may be picked together, in order.

    The owner's ask: a listing can carry more than one registry source, shown small and
    tidy («از P30Day، گیم‌بانانا»). The row is the link between a listing and a
    ``source_sites`` row of kind ``source``; name, logo and url are always resolved from
    the registry, never copied, so a renamed source renames everywhere. The listing's own
    legacy text fields stay readable for a listing nobody has re-saved since.
    """

    __tablename__ = "listing_sources"
    __table_args__ = (UniqueConstraint("listing_id", "source_id", name="uq_listing_source_pair"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"),
                                            index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("source_sites.id", ondelete="CASCADE"),
                                           index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)


class ListingClient(Base):
    """One client/platform logo of a listing: 0..6, in order, under the cover.

    The row points at a ``source_sites`` row of kind ``client`` (Steam, Epic, Windows,
    Android, …). Pressing the logo on the site opens that platform's editions, so the
    registry row carries the platform itself; nothing about the logo is copied here.
    """

    __tablename__ = "listing_clients"
    __table_args__ = (UniqueConstraint("listing_id", "source_id", name="uq_listing_client_pair"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"),
                                            index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("source_sites.id", ondelete="CASCADE"),
                                           index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)


class DownloadComment(Base):
    """A comment on a download listing; a reply points at its parent comment.

    The owner's rule (R1-lite21): a comment that collects no star at all for two weeks is
    removed by the lifecycle sweep (app/services/comment_lifecycle.py). Two flags lift a
    comment out of that rule for good — ``kept`` («نگه‌دار» from the panel) and ``pinned``
    (a comment an admin put at the top of the thread). ``star_count`` is the denormalised
    sum of ``comment_stars`` rows, so the list and the sweep read one integer instead of
    counting a join, and it can never drift from the rows behind it.
    """
    __tablename__ = "download_comments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("download_comments.id", ondelete="CASCADE"), nullable=True, index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    # Denormalised: how many accounts starred this comment (see app/services/comment_lifecycle.py).
    star_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # The panel's «نگه‌دار»: keeps this comment out of the age sweep forever.
    kept: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # An admin pinned it to the top of the thread; at most three per listing.
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    pinned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the two-week clock started for this comment. NULL means created_at. Unpinning a
    # comment sets it to the moment it came down, so it gets the full two weeks again.
    age_anchor_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # R1-lite23, the owner's private comment: NULL means an ordinary public comment; a value
    # means only that account (and staff) may read it. A reply inherits its parent's target,
    # so a private thread can never be half-public. Excluded from the public count and from
    # the two-week sweep, which is about the public conversation.
    visible_to_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)


class CommentStar(Base):
    """One star from one account on one comment. A pair is unique; a second press takes it off."""
    __tablename__ = "comment_stars"
    __table_args__ = (
        UniqueConstraint("comment_id", "user_id", name="uq_comment_stars_pair"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    comment_id: Mapped[int] = mapped_column(ForeignKey("download_comments.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class SourceSite(Base):
    """A source site of the downloads directory (گیم‌بانانا, پارسی گیم, ...).

    The owner keeps this list in the admin panel; the site footer lists the active
    ones and the publishing form picks a listing's source from it. A row is never
    deleted silently: deactivating keeps old listings readable.
    """
    __tablename__ = "source_sites"
    __table_args__ = (
        CheckConstraint("kind IN ('source', 'client')", name="ck_source_sites_kind"),
        CheckConstraint("platform IN ('', 'pc', 'android', 'ios', 'console', 'mac', 'linux', 'other')",
                        name="ck_source_sites_platform"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 'source' is a site a download comes from («از …»); 'client' is a launcher, store or
    # platform (Steam, Epic, Windows, Android, PlayStation) whose logo sits under the cover.
    # One registry, two kinds: the owner adds both in the same panel, and a listing picks
    # several of either by id.
    kind: Mapped[str] = mapped_column(String(16), default="source", index=True)
    # Only meaningful for kind='client': which edition platform this logo stands for, so
    # pressing the logo opens that platform's downloads. Empty on a source row.
    platform: Mapped[str] = mapped_column(String(16), default="", index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    url: Mapped[str] = mapped_column(String(1024), default="")
    logo: Mapped[str] = mapped_column(String(1024), default="")     # /assets or /data path, or an https URL
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ListingFavourite(Base):
    """A listing saved to an account's library (کتابخانه / محبوب‌ها).

    One row per (user, listing); saving again removes it. The bookmark artwork and the
    «افزودن به محبوب‌ها» wording belong to this table, not to the star rating.
    """
    __tablename__ = "download_favourites"
    __table_args__ = (UniqueConstraint("user_id", "listing_id", name="uq_download_favourite_pair"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ListingView(Base):
    """The last time a signed-in account opened a listing page.

    One row per (user, listing) so the table stays small; the total per listing lives
    in DownloadListing.view_count. The "for you" rows are scored from these tags.
    """
    __tablename__ = "download_views"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, index=True)


class BotLocalization(Base):
    """A فارسی‌ساز file the ریت bot hands out in Telegram (release 74).

    The file itself stays on Telegram; this row keeps its ``file_id`` and the game
    name/aliases so a group question can be matched and the file forwarded.
    """
    __tablename__ = "bot_localizations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game: Mapped[str] = mapped_column(String(120), default="", index=True)
    title: Mapped[str] = mapped_column(String(160), default="")
    aliases: Mapped[list] = mapped_column(JSON, default=list)
    file_id: Mapped[str] = mapped_column(String(512), default="")
    caption: Mapped[str] = mapped_column(String(1000), default="")
    source_url: Mapped[str] = mapped_column(String(1024), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"),
                                                   nullable=True)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Tag(Base):
    """A tag of the downloads directory: one registry row per tag, its URL slug and counts.

    The registry is the authority for what a tag is called and how it is spelled in a URL.
    ``slug`` is derived from the name with the same helper everywhere (``tag_slug``), so
    names like ``Deadlock#`` or ``فارسی‌ساز`` give a stable, lookup-safe address.
    ``approved`` is False while a tag a regular contributor invented waits for staff; the
    public tag index, the homepage chips and the tag pages only read approved rows.
    ``usage_count`` counts approved listings carrying the tag and is recounted whenever a
    listing is created, edited or moderated (see app/services/tags.py).
    """
    __tablename__ = "tags"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(60), index=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    aliases: Mapped[list] = mapped_column(JSON, default=list)     # other spellings that resolve to this tag
    usage_count: Mapped[int] = mapped_column(Integer, default=0, index=True)
    approved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"),
                                                   nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ListingReport(Base):
    """A broken-download report from a visitor or a signed-in account.

    One row per report: which listing, which numbered part (NULL means the whole item),
    why, an optional note and who sent it. Staff resolve or ignore it in the admin panel;
    only staff ever read this table.
    """
    __tablename__ = "listing_reports"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'resolved', 'ignored')", name="ck_listing_reports_status"),
        CheckConstraint("reason IN ('link_dead', 'file_corrupt', 'password_wrong', 'wrong_content', 'other')",
                        name="ck_listing_reports_reason"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"), index=True)
    part_index: Mapped[int | None] = mapped_column(Integer, nullable=True)   # 1-based, NULL = the whole item
    reason: Mapped[str] = mapped_column(String(24), default="link_dead")
    note: Mapped[str] = mapped_column(String(500), default="")
    reporter_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"),
                                                    nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(12), default="open", index=True)
    resolved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Feedback(Base):
    """One message from the general feedback form (/feedback).

    The owner's ask: «یه قسمت Feedback بده که کاربر ها توش کار نکردن لینک دانلود یا هرچیزی
    رو گزارش کنن» — a place for a visitor to say a download did not work or that anything
    else is wrong, signed in or not. The row is the source of truth: no mail is sent and no
    outside widget is involved, staff read the queue in the panel.

    ``kind`` is what the visitor is telling us, ``status`` is where the staff got to.
    ``listing_id`` is set when the form was opened from a listing (prefilled) or when the
    typed item matched a listing; ``item_label`` keeps what the visitor actually typed, so
    a name nobody matched is never lost. ``page_url`` holds a link they gave. ``source_key``
    is a short hash of the address and the browser, used only to drop the same visitor's
    identical repeat within a few hours; it is never shown and never a person's address.
    """
    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint("kind IN ('broken_link', 'wrong_file', 'wrong_info', 'request', 'other')",
                        name="ck_feedback_kind"),
        CheckConstraint("status IN ('open', 'read', 'resolved')", name="ck_feedback_status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # NULL for a guest: the form needs no account, and signing in is only a convenience.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"),
                                               nullable=True, index=True)
    contact: Mapped[str] = mapped_column(String(320), default="")     # email or phone, optional
    kind: Mapped[str] = mapped_column(String(24), default="other", index=True)
    listing_id: Mapped[int | None] = mapped_column(ForeignKey("download_listings.id", ondelete="SET NULL"),
                                                  nullable=True, index=True)
    item_label: Mapped[str] = mapped_column(String(160), default="")  # what they typed, verbatim
    page_url: Mapped[str] = mapped_column(String(1024), default="")
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="open", index=True)
    note: Mapped[str] = mapped_column(String(1000), default="")       # the staff note on handling it
    handled_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"),
                                                     nullable=True)
    source_key: Mapped[str] = mapped_column(String(40), default="", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ListingRating(Base):
    """One account's 1–5 star rating of a listing (امتیاز ستاره‌ای).

    A user holds at most one rating per listing: rating again replaces the value and moves
    ``updated_at`` (``created_at`` keeps the first time). ``DownloadListing.rating_avg`` and
    ``rating_count`` are recomputed from this table on every write, and a comment's author
    rating of the item is read from here, so the number shown next to a comment is the same
    number the average is built from.
    """
    __tablename__ = "listing_ratings"
    __table_args__ = (
        UniqueConstraint("user_id", "listing_id", name="uq_listing_rating_pair"),
        CheckConstraint("value >= 1 AND value <= 5", name="ck_listing_ratings_value"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"), index=True)
    value: Mapped[int] = mapped_column(Integer)   # 1..5
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AppSetting(Base):
    """One server-side key/value setting that must never live in the repository.

    The Telegram bot token is stored here through the owner panel, read by the backend
    only, and never returned by any API (the panel is told only ``has_token``). The same
    table holds the rest of the Telegram channel settings so one small table serves them.
    """
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"),
                                                   nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TelegramOutbox(Base):
    """The queue of channel posts (R1-final3).

    One row per listing post or patch entry; the worker sends each due row through the
    Telegram Bot API and retries with backoff (1m, 5m, 30m, 2h; five attempts in all)
    before marking it ``failed``. ``content_hash`` makes enqueueing idempotent per
    listing and content revision, so approving the same unchanged listing twice posts it
    once.
    """
    __tablename__ = "telegram_outbox"
    __table_args__ = (
        CheckConstraint("kind IN ('listing', 'patch')", name="ck_telegram_outbox_kind"),
        CheckConstraint("status IN ('pending', 'sent', 'failed')", name="ck_telegram_outbox_status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"),
                                            index=True)
    kind: Mapped[str] = mapped_column(String(16), default="listing", index=True)
    ref_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload: Mapped[str] = mapped_column(Text, default="")
    content_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(Text, default="")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ApiToken(Base):
    """A long-lived token that lets the Windows launcher act as its owner's account.

    The plain token (``secrets.token_urlsafe(32)``) is shown once when it is created and
    never stored: the row keeps only its sha256 hex digest. ``prefix`` is the first eight
    characters, so the account page can tell two tokens apart. ``scopes`` is a short list
    of capability words the token may use; admin routes never accept a token at all.
    ``expires_at`` defaults to 180 days after creation and ``revoked_at`` is set when the
    owner presses «لغو» on the account page.
    """
    __tablename__ = "api_tokens"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(40), default="")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    prefix: Mapped[str] = mapped_column(String(8), default="", index=True)
    scopes: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)

class CommunityCategory(Base):
    """A board of the small in-site community (/community); seeded in migration 0061."""
    __tablename__ = "community_categories"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    sort: Mapped[int] = mapped_column(Integer, default=0, server_default="0", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CommunityTopic(Base):
    """One topic in a community category. Text only; deleted_at hides it from the public."""
    __tablename__ = "community_topics"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("community_categories.id", ondelete="CASCADE"), index=True)
    author_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    slug: Mapped[str] = mapped_column(String(120), index=True)
    body: Mapped[str] = mapped_column(Text)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    reply_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


class CommunityPost(Base):
    """One reply inside a community topic; edited_at stays null until an edit exists."""
    __tablename__ = "community_posts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("community_topics.id", ondelete="CASCADE"), index=True)
    author_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


class XpEvent(Base):
    """One server-awarded experience entry (release 8: امتیاز از کارهای سایت).

    The ledger is the source of truth for what the site gave an account: the sum of rows
    for a Tehran day is checked against the daily cap (100 XP), and the unique guard on
    (user_id, kind, ref_type, ref_id) makes first-time actions idempotent. Nothing here is
    ever computed from a client number; only server-verified actions call app.services.xp.
    """
    __tablename__ = "xp_events"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", "ref_type", "ref_id", name="uq_xp_events_award"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    ref_type: Mapped[str] = mapped_column(String(24), default="", server_default="")
    ref_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    points: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ContentSubmission(Base):
    """One «ارسال مطلب» from a signed-in visitor, waiting for the panel (release 29).

    The owner's ask: «اینارو تو پنل اضافه کن و هرکی که محتوا بذاره امتیاز برای لول میگیره».
    A row is kept exactly as submitted: kind, title, description, download links (the same
    URL rules as a listing), source name/url, optional image links, and the pricing choice
    («رایگان» or «پرداختی» with a note). Staff approve or reject it in /admin/submissions;
    approving creates a draft listing and awards «content_submission» XP once (ref_type
    "submission", ref_id = this id). A paid submission also carries the amount the owner
    sets and its own payment state (awaiting_payment / paid / free).
    """
    __tablename__ = "content_submissions"
    __table_args__ = (
        CheckConstraint("kind IN ('game', 'mod', 'localization', 'tool')",
                        name="ck_content_submissions_kind"),
        CheckConstraint("pricing IN ('free', 'paid')",
                        name="ck_content_submissions_pricing"),
        CheckConstraint("status IN ('pending', 'approved', 'rejected')",
                        name="ck_content_submissions_status"),
        CheckConstraint("payment_status IN ('free', 'awaiting_payment', 'paid')",
                        name="ck_content_submissions_payment_status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="mod", index=True)
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    download_parts: Mapped[list] = mapped_column(JSON, default=list)       # [{label, url}]
    source_name: Mapped[str] = mapped_column(String(120), default="")
    source_url: Mapped[str] = mapped_column(String(1024), default="")
    images: Mapped[list] = mapped_column(JSON, default=list)               # optional image links
    pricing: Mapped[str] = mapped_column(String(12), default="free", index=True)
    pricing_note: Mapped[str] = mapped_column(String(500), default="")
    price_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)   # Toman, set by the owner
    payment_status: Mapped[str] = mapped_column(String(20), default="free", index=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)
    admin_note: Mapped[str] = mapped_column(String(500), default="")
    listing_id: Mapped[int | None] = mapped_column(
        ForeignKey("download_listings.id", ondelete="SET NULL"), nullable=True, index=True)
    reviewed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    # Release 108: AI-made content rule. The submitter ticks «تصاویر/UI این پروژه با هوش
    # مصنوعی ساخته شده» (ai_declared) and optionally «کد با AI» (ai_code_declared); the
    # automatic checker stores ai_detected / ai_reasons / ai_checked_at (see
    # app.services.ai_check). The admin still decides whether to publish.
    ai_declared: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ai_code_declared: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ai_detected: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ai_reasons: Mapped[list] = mapped_column(JSON, default=list)
    ai_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)



class SiteVisit(Base):
    """One Tehran day's aggregated public page visits (release 50).

    The table stays small: one row per (day, path) and every public page navigation is a
    single upsert-increment, never a row per hit. ``hits`` counts every accepted ping;
    ``unique_guess`` is a light estimate — a first-seen IP+path in this process on that
    day adds one. ``day`` is the Tehran calendar date the panel reports in.
    """
    __tablename__ = "site_visits"
    __table_args__ = (
        Index("uq_site_visits_day_path", "day", "path", unique=True),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    path: Mapped[str] = mapped_column(String(255), nullable=False)
    hits: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    unique_guess: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ImportRun(Base):
    """One finished GameBanana import batch (release 54).

    Written by ``POST /api/admin/import/run`` when the Windows client's tick (or the
    command-line runner) finishes a pass. The admin dashboard's «وضعیت آخرین اجرای
    گیم‌بانانا» line reads the newest row's time and count.
    """
    __tablename__ = "import_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32), default="gamebanana", index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"),
                                                 nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    total: Mapped[int] = mapped_column(Integer, default=0)
    created: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    published: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str] = mapped_column(String(500), default="")


class ModImport(Base):
    """One imported source record, keyed by the hash of its source URL (release 54).

    Deduplication lives here: a second post for the same ``source_url`` finds this row,
    updates the listing it points at and reports ``updated`` instead of creating a copy.
    The unique index is on the 64-char sha256, never on the 1024-char URL, so it fits every
    database's index limit.
    """
    __tablename__ = "mod_imports"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32), default="gamebanana", index=True)
    source_id: Mapped[str] = mapped_column(String(64), default="")
    source_url: Mapped[str] = mapped_column(String(1024), default="")
    source_url_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    listing_id: Mapped[int | None] = mapped_column(
        ForeignKey("download_listings.id", ondelete="SET NULL"), nullable=True, index=True)
    game_listing_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(String(120), default="")
    author: Mapped[str] = mapped_column(String(120), default="")
    likes: Mapped[int] = mapped_column(Integer, default=0)
    downloads_count: Mapped[int] = mapped_column(Integer, default=0)
    action: Mapped[str] = mapped_column(String(16), default="created")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

class SteamProfile(Base):
    """One cached Steam profile (release 79), refreshed at most once a day.

    ``payload`` holds the facts the listing page's Steam block draws: release date,
    developers, publishers, genres, categories, Metacritic score and a review summary.
    The row is keyed by Steam App ID and the day cache keeps the page from hammering
    Steam on every visit.
    """
    __tablename__ = "steam_profiles"
    appid: Mapped[int] = mapped_column(Integer, primary_key=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    error: Mapped[str] = mapped_column(String(240), default="")
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class SteamSyncRun(Base):
    """One run of the Steam popularity sync (release 79).

    ``payload`` carries the source lists (most played, top sellers, new releases), the
    counts, source errors and the crawler matches/proposals, so both the admin panel and
    the homepage rows read the same last successful run.
    """
    __tablename__ = "steam_sync_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class UploadGroup(Base):
    """A team/group that asks to upload content to the site (release 79).

    A signed-in account registers its group with a name and an optional link/description;
    an admin/owner approves or rejects it. Only members of an approved group (or staff)
    may use the upload/publish endpoints. ``status`` is pending | approved | rejected.
    """
    __tablename__ = "upload_groups"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected')",
                        name="ck_upload_groups_status"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    description: Mapped[str] = mapped_column(String(500), default="")
    link: Mapped[str] = mapped_column(String(500), default="")
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    moderation_note: Mapped[str] = mapped_column(String(500), default="")
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    # Release 81: the group page's own look — logo, banner and colours set by the leader
    # (shape checked by app.services.profiles); NULL renders the plain page.
    profile_appearance: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class UploadGroupMember(Base):
    """Membership of one upload group (release 79)."""
    __tablename__ = "upload_group_members"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_upload_group_members_group_user"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("upload_groups.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="member")   # leader | member
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SteamCrawlerSettings(Base):
    """The persisted on/off switch of the Steam most-popular crawler (release 81).

    Single row (id=1). Off by default: the crawler never runs until the owner turns it
    on or presses the one-off run button. ``window_start`` / ``window_end`` are optional
    HH:MM (Asia/Tehran) bounds; both empty means no daily window.
    """
    __tablename__ = "steam_crawler_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    window_start: Mapped[str] = mapped_column(String(5), default="", server_default="")
    window_end: Mapped[str] = mapped_column(String(5), default="", server_default="")
    max_per_run: Mapped[int] = mapped_column(Integer, default=25, server_default="25")
    delay_seconds: Mapped[float] = mapped_column(Float, default=1.5, server_default="1.5")
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SteamCrawlerRun(Base):
    """One pass of the Steam most-popular crawler (release 81).

    ``payload`` carries counts (processed, created, skipped, failed, no_match), the
    current title/site, the created drafts and the last error lines, so the panel polls
    one endpoint for progress and the history survives a server restart.
    """
    __tablename__ = "steam_crawler_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(16), default="running", index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class UserAchievement(Base):
    """One unlocked/locked achievement of a user's local game library (release 105).

    The launcher reads the local emulator/Achievement Watcher files (Goldberg, RUNE/CODEX,
    online-fix) and pushes only identifiers here: ``appid``, ``api_name``, the unlock state
    and time, the game title and Steam's own icon hash. The icon image itself is never
    stored on this server — the frontend builds the Steam CDN address from appid + hash.
    """
    __tablename__ = "user_achievements"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    appid: Mapped[int] = mapped_column(Integer, index=True)
    api_name: Mapped[str] = mapped_column(String(191))
    unlocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    unlocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    game_title: Mapped[str] = mapped_column(String(200), default="", server_default="")
    icon_hash: Mapped[str] = mapped_column(String(80), default="", server_default="")
    last_synced: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (
        UniqueConstraint("user_id", "appid", "api_name", name="uq_user_achievement"),
    )


class GithubProject(Base):
    """A GitHub repository a signed-in user submitted for the /github directory (release 108).

    The row keeps the repo's public facts only: owner login, repo name, canonical URL, the
    description and stars/language the GitHub API answered (or the user's own text when the
    API is unavailable), the newest release tag/url and topics. Nothing from the repository
    is ever mirrored onto this server; the card links straight to the repo and its Releases
    page. ``full_name_key`` is the lowercase ``owner/repo`` that keeps one row per repo.
    """
    __tablename__ = "github_projects"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected')",
                        name="ck_github_projects_status"),
        UniqueConstraint("full_name_key", name="uq_github_projects_full_name"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_login: Mapped[str] = mapped_column(String(100), index=True)
    repo_name: Mapped[str] = mapped_column(String(100))
    full_name_key: Mapped[str] = mapped_column(String(200), index=True)
    url: Mapped[str] = mapped_column(String(512), default="")
    description: Mapped[str] = mapped_column(String(500), default="", server_default="")
    stars: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    language: Mapped[str] = mapped_column(String(40), default="", server_default="")
    last_release_tag: Mapped[str] = mapped_column(String(120), default="", server_default="")
    last_release_url: Mapped[str] = mapped_column(String(512), default="", server_default="")
    topics: Mapped[list] = mapped_column(JSON, default=list)
    submitted_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(12), default="pending", index=True)
    admin_note: Mapped[str] = mapped_column(String(500), default="", server_default="")
    reviewed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SubmissionUpload(Base):
    """One uploaded file waiting in quarantine for a submission (release 108).

    Every upload is written to the quarantine folder first and scanned by
    app.services.upload_scan before anything else happens to it. The verdict (clean /
    suspicious / infected) and the scan reasons live here. Only a clean upload can be
    attached to a submission and copied to FRONTEND_DIR/data/downloads when the submission
    is approved; a suspicious or infected one stays in quarantine forever and never reaches
    the public downloads folder or the remote download server.
    """
    __tablename__ = "submission_uploads"
    __table_args__ = (
        CheckConstraint("verdict IN ('clean', 'suspicious', 'infected')",
                        name="ck_submission_uploads_verdict"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    submission_id: Mapped[int | None] = mapped_column(
        ForeignKey("content_submissions.id", ondelete="SET NULL"), nullable=True, index=True)
    original_name: Mapped[str] = mapped_column(String(255), default="")
    stored_name: Mapped[str] = mapped_column(String(120), default="")
    sha256: Mapped[str] = mapped_column(String(64), default="", index=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    extension: Mapped[str] = mapped_column(String(16), default="")
    verdict: Mapped[str] = mapped_column(String(12), default="suspicious", index=True)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    released_path: Mapped[str] = mapped_column(String(255), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Collection(Base):
    """A public collection of approved listings made by a signed-in account (release 110).

    Any active account may create one; no admin approval is needed. ``slug`` is unique and
    addressed at /collections/<slug>. Items live in ``collection_listings`` in order, capped
    at 50 in the API. A listing that is unpublished later simply drops out of the public
    collection view; the join row stays so it returns if the listing comes back.
    """
    __tablename__ = "collections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    description: Mapped[str] = mapped_column(String(300), default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class CollectionListing(Base):
    """One approved listing inside a user collection, in display order."""
    __tablename__ = "collection_listings"
    __table_args__ = (
        UniqueConstraint("collection_id", "listing_id", name="uq_collection_listing_pair"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id", ondelete="CASCADE"), index=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("download_listings.id", ondelete="CASCADE"), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
