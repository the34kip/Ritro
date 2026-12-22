"""Who may do what in the admin panel: four roles, one capability system.

``member``
    An ordinary account. Browses, rates, saves to the library, comments, opens tickets.
    Nothing in the panel.
``content_admin``
    The catalogue and its queues: publishing and moderating listings, comments, tags,
    sources, reports and feedback. Its capabilities are defaults that the owner may switch
    off or on, and the owner may add or take away any single one for one account.
``admin``
    Everything a content admin may do, plus the user panel and the audit log, again as
    capabilities the owner controls (delete listings, manage users, manage staff, ...).
``owner``
    The one account the configured GitHub numeric identity proves. Always has every
    capability and can never be limited; only the owner switches capabilities for staff.

The effective set for a staff account is computed in one place, ``has_capability``:
the built-in role default, overridden by an ``admin_capabilities`` row for the role
(``user_id`` NULL), overridden by an ``admin_capabilities`` row for that exact account.
"""
from __future__ import annotations

ROLES = ("member", "content_admin", "admin", "owner")
CONTENT_ROLES = frozenset({"content_admin", "admin", "owner"})
ADMIN_ROLES = frozenset({"admin", "owner"})
OWNER_ROLES = frozenset({"owner"})

ROLE_LABELS_FA = {
    "member": "کاربر",
    "content_admin": "مدیر محتوا",
    "admin": "مدیر",
    "owner": "مالک",
}

# The named capabilities, in the order the owner table draws them. Each one is a row in
# the matrix and a gate on the matching routes in app/api/*.
CAPABILITY_DEFS = (
    {"key": "publish_listings", "label": "انتشار و ویرایش مطلب",
     "description": "ساختن مطلب تازه، ویرایش کامل مطلب، بارگذاری تصویر، نسخه‌ها، DLCها و اخبار تغییرات"},
    {"key": "delete_listings", "label": "حذف کامل مطلب",
     "description": "پاک کردن برای همیشه یک مطلب با همهٔ نسخه‌ها، پارت‌ها و نظر‌هایش (برگشت‌ناپذیر)"},
    {"key": "moderate_listings", "label": "بررسی و تأیید مطلب",
     "description": "دیدن صف بررسی و تأیید، رد کردن یا برداشتن مطلب از سایت"},
    {"key": "edit_comments", "label": "مدیریت نظر‌ها",
     "description": "دیدن نظر‌های خصوصی، نگه‌داشتن یا حذف نظر و بی‌صدا کردن حساب در بخش نظر"},
    {"key": "pin_comments", "label": "سنجاق کردن نظر",
     "description": "سنجاق کردن یک نظر به بالای گفت‌وگوی مطلب یا برداشتن سنجاقش"},
    {"key": "manage_tags", "label": "مدیریت برچسب‌ها",
     "description": "تأیید یا برداشتن تأیید برچسب، تغییر نام و ادغام برچسب‌ها"},
    {"key": "manage_sources", "label": "مدیریت منابع و کلاینت‌ها",
     "description": "افزودن، ویرایش، فعال/غیرفعال کردن، جابه‌جایی و حذف منابع و کلاینت‌ها"},
    {"key": "manage_ads", "label": "مدیریت متن‌ها و تبلیغ‌های سایت",
     "description": "تغییر متن‌ها و جایگاه‌های تبلیغ، بارگذاری بنر و انتشار نسخهٔ تازهٔ سایت"},
    {"key": "manage_feedback", "label": "مدیریت بازخورد",
     "description": "خواندن پیام‌های فرم بازخورد و علامت زدنشون به‌عنوان خوانده‌شده یا حل‌شده"},
    {"key": "manage_reports", "label": "مدیریت گزارش لینک خراب",
     "description": "دیدن گزارش‌های کاربرا و حل کردن یا نادیده گرفتنشون"},
    {"key": "view_users", "label": "دیدن فهرست کاربران",
     "description": "دیدن فهرست حساب‌ها و نقش و وضعیتشون بدون تغییر دادنشون"},
    {"key": "manage_users", "label": "مدیریت کاربران (بی‌صدا / مسدود)",
     "description": "بی‌صدا کردن حساب، غیرفعال کردن حساب و بستن نشست‌های ورود"},
    {"key": "manage_staff", "label": "مدیریت کارمند‌ها",
     "description": "عوض کردن نقش کارمند‌ها، فهرست ایمیل مدیران مجاز و کاربر ویژه"},
    {"key": "view_analytics", "label": "دیدن آمار بازدید",
     "description": "دیدن بازدید روزانهٔ سایت، صفحه‌های پربازدید و پربازدیدترین مطلب‌ها"},
)

CAPABILITY_KEYS = tuple(item["key"] for item in CAPABILITY_DEFS)
CAPABILITY_LABELS_FA = {item["key"]: item["label"] for item in CAPABILITY_DEFS}
CAPABILITY_DESCRIPTIONS_FA = {item["key"]: item["description"] for item in CAPABILITY_DEFS}

# Built-in role defaults. The owner role is not listed: it always has everything.
ROLE_DEFAULT_CAPABILITIES = {
    "member": frozenset(),
    "content_admin": frozenset({
        "publish_listings", "moderate_listings", "edit_comments", "pin_comments",
        "manage_tags", "manage_sources", "manage_feedback", "manage_reports", "view_users",
    }),
    "admin": frozenset({
        "publish_listings", "delete_listings", "moderate_listings", "edit_comments",
        "pin_comments", "manage_tags", "manage_sources", "manage_feedback", "manage_reports",
        "view_users", "manage_users", "view_analytics",
    }),
    "owner": frozenset(CAPABILITY_KEYS),
}

# Which staff roles appear as columns in the owner's capability matrix.
MATRIX_ROLES = ("content_admin", "admin")

CAPABILITY_DENIED_FA = "این دسترسی برای حساب تو خاموشه؛ از مالک بخواه از «فضای مالک» روشنش کنه."


def is_content(user) -> bool:
    """May enter the panel at all (role check, before any single capability)."""
    return bool(user is not None and user.role in CONTENT_ROLES)


def is_admin(user) -> bool:
    """Legacy role check kept for read paths that are not a single capability."""
    return bool(user is not None and user.role in ADMIN_ROLES)


def is_owner(user) -> bool:
    """The one configured owner account."""
    return bool(user is not None and user.role in OWNER_ROLES)


def role_label(role: str) -> str:
    return ROLE_LABELS_FA.get(str(role or ""), str(role or ""))


def _override_value(overrides, capability):
    """Read one override from a plain mapping (tests) or an iterable of rows."""
    if not overrides:
        return None
    if isinstance(overrides, dict):
        for key in (capability,):
            if key in overrides:
                return bool(overrides[key])
        return None
    for row in overrides:
        if getattr(row, "capability", None) == capability:
            return bool(getattr(row, "enabled", True))
    return None


def effective_capabilities(user, db=None, overrides=None) -> frozenset[str]:
    """The exact set of capabilities this account has right now.

    ``db`` is the request's session; omitted it falls back to built-in role defaults plus
    ``overrides`` (a dict or rows), which is what lets the rule be tested without a DB.
    """
    if user is None:
        return frozenset()
    role = str(getattr(user, "role", "") or "")
    if role == "owner":
        return frozenset(CAPABILITY_KEYS)
    allowed = set(ROLE_DEFAULT_CAPABILITIES.get(role, frozenset()))
    if db is not None:
        try:
            from app.models import AdminCapability
            role_rows = (db.query(AdminCapability)
                         .filter(AdminCapability.user_id.is_(None),
                                 AdminCapability.role == role).all())
            for row in role_rows:
                if row.capability in CAPABILITY_KEYS:
                    if row.enabled:
                        allowed.add(row.capability)
                    else:
                        allowed.discard(row.capability)
            user_rows = (db.query(AdminCapability)
                         .filter(AdminCapability.user_id == getattr(user, "id", None)).all()) \
                if getattr(user, "id", None) is not None else []
            for row in user_rows:
                if row.capability in CAPABILITY_KEYS:
                    if row.enabled:
                        allowed.add(row.capability)
                    else:
                        allowed.discard(row.capability)
        except Exception:
            # A database built before this table exists still gets the role defaults.
            pass
    if overrides:
        for cap in CAPABILITY_KEYS:
            value = _override_value(overrides, cap)
            if value is None:
                continue
            if value:
                allowed.add(cap)
            else:
                allowed.discard(cap)
    return frozenset(allowed)


def has_capability(user, capability: str, db=None, overrides=None) -> bool:
    """The one check every guard asks: does this account have this named capability?"""
    if user is None or capability not in CAPABILITY_KEYS:
        return False
    if str(getattr(user, "role", "") or "") == "owner":
        return True
    return capability in effective_capabilities(user, db=db, overrides=overrides)


def capabilities(user, db=None, overrides=None) -> dict:
    """The panel's capability flags, each derived from the same capability set.

    The admin shell reads these to hide doors the server would refuse anyway; every flag is
    enforced again by the route it unlocks.
    """
    allowed = effective_capabilities(user, db=db, overrides=overrides)
    owner = is_owner(user)
    has = lambda cap: cap in allowed  # noqa: E731
    return {
        "content": has("publish_listings"),
        "queue": has("moderate_listings"),
        "delete_downloads": has("delete_listings"),
        "tags": has("manage_tags"),
        "sources": has("manage_sources"),
        "reports": has("manage_reports"),
        "feedback": has("manage_feedback"),
        "users": has("view_users"),
        "audit": has("manage_users"),
        "allowlist": has("manage_staff"),
        "site_content": owner,
        "ads": has("manage_ads"),
        "private_mode": owner,
        "community": has("edit_comments") or has("pin_comments"),
        # The named matrix itself, for pages that want to check one capability directly.
        "publish_listings": has("publish_listings"),
        "delete_listings": has("delete_listings"),
        "moderate_listings": has("moderate_listings"),
        "edit_comments": has("edit_comments"),
        "pin_comments": has("pin_comments"),
        "manage_tags": has("manage_tags"),
        "manage_sources": has("manage_sources"),
        "manage_ads": has("manage_ads"),
        "manage_feedback": has("manage_feedback"),
        "manage_reports": has("manage_reports"),
        "view_users": has("view_users"),
        "manage_users": has("manage_users"),
        "manage_staff": has("manage_staff"),
        "analytics": has("view_analytics"),
    }
