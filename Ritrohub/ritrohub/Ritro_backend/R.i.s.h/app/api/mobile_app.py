"""Mobile app bootstrap (Ritro mobile — no game download content).

Owner decision (2026-12-24): the mobile version must NOT show game download listings
or files. It only carries: Minecraft (server), the RP / cosmetics shop, friends, chat
and voice over the virtual LAN, play-together over the LAN, the Ritro social feed and
the game manager (installed/owned games from /api/launcher/library).

This module gives the mobile client one small, read-only bootstrap document that says
which sections exist, which endpoints they use, and which download routes the mobile
build is not allowed to call. It never returns listings, download parts or files.

See docs/MOBILE-APP-FA.md for the full screen-by-screen design and API plan.
"""
from __future__ import annotations

import os

from fastapi import APIRouter

router = APIRouter(prefix="/api/mobile", tags=["mobile"])

MOBILE_SECTIONS = [
    {
        "key": "minecraft",
        "title": "ماینکرفت",
        "title_en": "Minecraft",
        "description": "نسخه‌ها، سرور و ورود به سرور ماینکرفت (نسخهٔ موبایل).",
        "endpoints": ["/api/mobile/minecraft"],
    },
    {
        "key": "shop",
        "title": "فروشگاه RP و کازمتیک",
        "title_en": "RP & cosmetics shop",
        "description": "خرید RP، خرید آیتم با RP، کازمتیک‌ها و درخواست بازگشت.",
        "endpoints": ["/api/shop/items", "/api/shop/wallet", "/api/shop/buy",
                      "/api/shop/purchases", "/api/shop/refund-policy"],
    },
    {
        "key": "friends",
        "title": "دوستان",
        "title_en": "Friends",
        "description": "فهرست دوستان، درخواست دوستی با کد، حضور (آنلاین/در حال بازی) و لابی.",
        "endpoints": ["/api/launcher/social/state", "/api/launcher/friends/add",
                      "/api/launcher/friends/respond", "/api/launcher/friends/remove"],
    },
    {
        "key": "chat",
        "title": "چت",
        "title_en": "Chat",
        "description": "چت متنی با دوستان (سیگنال و پیام از سایت ریترو).",
        "endpoints": ["/api/launcher/chat/{user_id}"],
    },
    {
        "key": "lan",
        "title": "بازی با دوستان (شبکهٔ مجازی)",
        "title_en": "Play together over virtual LAN",
        "description": "عضویت در شبکهٔ مجازی، دعوت به بازی، هم‌گروه‌شدن و دیدن IP دوستان.",
        "endpoints": ["/api/launcher/lan", "/api/launcher/invites", "/api/launcher/party/{code}"],
    },
    {
        "key": "voice",
        "title": "صدای گروهی روی شبکهٔ مجازی",
        "title_en": "Voice over the virtual LAN",
        "description": "اتاق صوتی روی رلهٔ صدای ریترو در همان اتاق/لابی.",
        "endpoints": ["/api/launcher/voice/{room}"],
    },
    {
        "key": "feed",
        "title": "شبکهٔ اجتماعی ریترو",
        "title_en": "Ritro social feed",
        "description": "اطلاعیه‌ها و فید داخلی ریترو (بدون محتوای دانلود).",
        "endpoints": [],
    },
    {
        "key": "game_manager",
        "title": "مدیریت بازی‌ها",
        "title_en": "Game manager",
        "description": "بازی‌های نصب‌شده/متعلق به حساب (ثبت‌شده با لانچر) و باز کردن بازی روی کامپیوتر از راه لانچر.",
        "endpoints": ["/api/launcher/library", "/api/launcher/library/sync"],
    },
]

# Routes the mobile build must not call or display (game downloads are desktop/site only).
MOBILE_BLOCKED_ROUTES = ["/api/downloads", "/api/feed", "/api/listings", "/api/download", "/api/downloads/*/request"]


@router.get("/bootstrap")
def mobile_bootstrap():
    """Config document for the Ritro mobile app (read-only, no download content)."""
    return {
        "app": "ritro-mobile",
        "version": 1,
        "downloads_allowed": False,
        "download_content_visible": False,
        "note": "نسخهٔ موبایل محتوای دانلود بازی نشان نمی‌دهد؛ فقط ماینکرفت، فروشگاه RP/کازمتیک، دوستان، چت و صدا روی شبکهٔ مجازی، بازی با دوستان و شبکهٔ اجتماعی.",
        "sections": MOBILE_SECTIONS,
        "blocked_routes": MOBILE_BLOCKED_ROUTES,
        "social_base": "/api/launcher",
        "shop_base": "/api/shop",
        "auth": {
            "login": "/api/auth/login",
            "me": "/api/account/me",
            "token_header": "Authorization: Bearer <launcher token>",
        },
        "minecraft": {
            "server_host": (os.getenv("RITRO_MINECRAFT_HOST") or "").strip(),
            "server_port": int(os.getenv("RITRO_MINECRAFT_PORT") or "0") or 0,
            "server_version": (os.getenv("RITRO_MINECRAFT_VERSION") or "").strip(),
        },
    }


@router.get("/minecraft")
def mobile_minecraft():
    """Minecraft entry for the mobile app (server address from server env, empty if unset)."""
    host = (os.getenv("RITRO_MINECRAFT_HOST") or "").strip()
    port = int(os.getenv("RITRO_MINECRAFT_PORT") or "0") or 0
    return {
        "enabled": bool(host),
        "server_host": host,
        "server_port": port,
        "server_version": (os.getenv("RITRO_MINECRAFT_VERSION") or "").strip(),
        "note": "آدرس سرور توسط مدیر روی سرور تنظیم می‌شود (RITRO_MINECRAFT_HOST/PORT)." if not host else "",
    }
