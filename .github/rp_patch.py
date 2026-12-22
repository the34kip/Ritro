"""One-shot patch script for branch ritropeak/r62 (chunks B2, C and the coordination note)."""
from __future__ import annotations

import re
import subprocess
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FE = ROOT / "Ritrohub/ritrohub/RitroHUB.ir/frontend"
BE = ROOT / "Ritrohub/ritrohub/Ritro_backend/R.i.s.h"


def run(*args: str) -> None:
    subprocess.run(["git", *args], cwd=ROOT, check=True)


def commit(message: str) -> None:
    run("add", "-A")
    status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if not status:
        print("nothing to commit:", message)
        return
    run("commit", "-m", message)
    run("push", "origin", "HEAD:ritropeak/r62")
    print("pushed:", message)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def must_replace(text: str, old: str, new: str, count: int = 1, name: str = "") -> str:
    found = text.count(old)
    if found != count:
        raise RuntimeError(f"{name}: expected {count} occurrence(s) of {old[:90]!r}, found {found}")
    return text.replace(old, new)


def patch_front() -> None:
    p = FE / "src/lib/display.ts"
    s = read(p)
    s2, n = re.subn(r"^  \['stealth'[^\n]*$", "  ['stealth', 'مخفی کاری', ['مخفی کاری', 'مخفی']],", s, count=1, flags=re.M)
    if n != 1:
        raise RuntimeError("display.ts: stealth row not found")
    write(p, s2)

    p = FE / "src/routes/+page.svelte"
    s = read(p)
    hero_block = """  // The Steam-style featured block: the first card with a cover gets the big tall poster,
  // and the next few unique cards fill the side list. Drawn from the raw feed lists first so
  // the rows below can skip anything the hero already shows (one game, one place).
  let heroPool = $derived.by(() => {
    const rowItems = feedRows.flatMap((row: any) => asList(row?.items));
    return uniq([popularCards, newestCards, rowItems, asList((feed as any)?.top_picks), asList(sections.top_games)]);
  });
  let featuredCard = $derived.by(() => {
    const pool = heroPool as any[];
    return pool.find((card) => Boolean(card?.cover)) ?? pool[0] ?? null;
  });
  let sideCards = $derived.by(() => {
    if (!featuredCard) return [];
    const key = cardKey(featuredCard);
    return (heroPool as any[]).filter((card) => cardKey(card) !== key).slice(0, 5);
  });

"""
    anchor = "  type BuiltRow = { key: string; title: string; eyebrow: string; more_href: string; items: any[] };"
    s = must_replace(s, anchor, hero_block + anchor, name="+page.svelte hero insert")
    start = s.index("  // The Steam-style featured block:")
    end = s.index("  $effect(() => {", start)
    s = s[:start] + s[end:]
    s = must_replace(
        s,
        "    const seenItems = new Set<string>();",
        "    const seenItems = new Set<string>([featuredCard, ...sideCards].map((card: any) => cardKey(card)).filter(Boolean));",
        name="+page.svelte seenItems",
    )
    s = must_replace(
        s,
        "      if (!key || !title || out.some((row) => row.key === key)) return null;",
        "      const titleFold = title.replace(/\\s+/g, ' ').trim().toLowerCase();\n"
        "      if (!key || !title || out.some((row) => row.key === key)) return null;\n"
        "      if (out.some((row) => row.title.replace(/\\s+/g, ' ').trim().toLowerCase() === titleFold)) return null;",
        name="+page.svelte title dedupe",
    )
    old_fresh = """      const fresh = list.filter((card) => {
        const k = cardKey(card);
        return k && !seenItems.has(k);
      });
      let picked: any[];
      if (opts.strict) {
        if (fresh.length < 3) return null;
        picked = fresh.slice(0, 12);
      } else {
        if (!fresh.length) return null;
        if (fresh.length >= 3) picked = fresh.slice(0, 12);
        else picked = [...fresh, ...list.filter((card) => seenItems.has(cardKey(card)))].slice(0, 12);
      }"""
    new_fresh = """      const fresh = list.filter((card) => {
        const k = cardKey(card);
        return k && !seenItems.has(k);
      });
      // Release 120: never back-fill a row with cards already shown (hero or earlier row);
      // each game appears once on the page and a genre row needs three fresh cards.
      if (!fresh.length) return null;
      if (opts.strict && fresh.length < 3) return null;
      const picked: any[] = fresh.slice(0, 12);"""
    s = must_replace(s, old_fresh, new_fresh, name="+page.svelte makeRow fresh")
    s = must_replace(
        s,
        "  let genreChips = $derived(normalizeGenres(rawGenres.length ? rawGenres : tags));",
        "  let genreChips = $derived(normalizeGenres(rawGenres.length ? rawGenres : tags));\n"
        "  // Only collections whose tag maps to a known Persian genre are drawn.\n"
        "  let collectionGroups = $derived(collections.filter((group: any) => Boolean(genreInfo(group?.tag))));",
        name="+page.svelte collectionGroups",
    )
    s = must_replace(s, "pageRows.length > 0 || collections.length > 0", "pageRows.length > 0 || collectionGroups.length > 0", name="+page.svelte hasAnything")
    s = must_replace(s, "{#if collections.length}", "{#if collectionGroups.length}", name="+page.svelte collections if")
    s = must_replace(s, "{#each collections as group (group.tag)}", "{#each collectionGroups as group (group.tag)}", name="+page.svelte collections each")
    s = must_replace(s, "<bdi dir=\"auto\">{genreInfo(group.tag)?.label ?? group.tag}</bdi>", "<bdi dir=\"auto\">{genreInfo(group.tag)?.label ?? ''}</bdi>", name="+page.svelte collection label")
    write(p, s)

    p = FE / "src/lib/components/SteamCard.svelte"
    s = read(p)
    s = must_replace(s, "import { displayTitle } from '$lib/display';", "import { displayTitle, normalizeSize } from '$lib/display';", name="SteamCard import")
    s = must_replace(s, "    if (card.file_size_label) return String(card.file_size_label);", "    if (card.file_size_label) return normalizeSize(card.file_size_label);", name="SteamCard size")
    s = must_replace(
        s,
        ".scard{min-width:0;display:flex;flex-direction:column;gap:6px;background:var(--surface-2);transition:background .16s ease}",
        ".scard{min-width:0;display:flex;flex-direction:column;gap:6px;background:var(--surface-2);transform-origin:center;transition:transform 200ms ease-out,background-color .16s ease}",
        name="SteamCard scard",
    )
    s = must_replace(
        s,
        ".scard-title{font-family:var(--face-display);font-weight:700;font-size:var(--fs-meta);line-height:1.45;color:var(--ink);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere;transition:color .16s ease}",
        ".scard-title{font-family:var(--face-display);font-weight:700;font-size:var(--fs-meta);line-height:1.45;color:var(--ink);display:block;max-height:2.9em;overflow:hidden;overflow-wrap:anywhere;transition:color .16s ease}",
        name="SteamCard title",
    )
    s = must_replace(s, "    .scard:hover{background:var(--surface-3)}", "    .scard:hover{background:var(--surface-3);transform:scale(1.05) rotate(1.5deg)}", name="SteamCard hover")
    s = must_replace(s, ".scard:hover .scard-capsule img{transform:scale(1.06);filter:brightness(1.1)}", ".scard:hover .scard-capsule img{transform:scale(1.03);filter:brightness(1.08)}", name="SteamCard img hover")
    s = must_replace(s, "    .scard:hover .scard-capsule img{transform:none}\n", "    .scard:hover .scard-capsule img{transform:none}\n    .scard:hover{transform:none}\n", name="SteamCard reduced")
    write(p, s)

    p = FE / "src/lib/components/SteamHero.svelte"
    s = read(p)
    s = must_replace(s, "import { displayTitle } from '$lib/display';", "import { displayTitle, normalizeSize } from '$lib/display';", name="SteamHero import")
    s = must_replace(s, "    if (card.file_size_label) return String(card.file_size_label);", "    if (card.file_size_label) return normalizeSize(card.file_size_label);", name="SteamHero size")
    s2, n = re.subn(
        r"\.shero-side-title\{[^}]*\}",
        ".shero-side-title{font-family:var(--face-display);font-weight:700;font-size:var(--fs-cap);line-height:1.4;color:var(--ink);display:block;max-height:2.8em;overflow:hidden;overflow-wrap:anywhere;transition:color .16s ease}",
        s,
        count=1,
    )
    if n != 1:
        raise RuntimeError("SteamHero side title style not found")
    write(p, s2)

    p = FE / "src/lib/components/ListRow.svelte"
    s = read(p)
    s = must_replace(s, "import { displayTitle } from '$lib/display';", "import { displayTitle, normalizeSize } from '$lib/display';", name="ListRow import")
    s = must_replace(
        s,
        "    if ((item.file_size_label ?? '').trim()) bits.push(String(item.file_size_label).trim());",
        "    if ((item.file_size_label ?? '').trim()) bits.push(normalizeSize(item.file_size_label));",
        name="ListRow size",
    )
    s = s.rstrip() + "\n\n<style>\n  .lrow-title{white-space:normal;overflow:visible;text-overflow:clip;overflow-wrap:anywhere;line-height:1.35}\n</style>\n"
    write(p, s)

    p = FE / "src/lib/components/PortraitTile.svelte"
    s = read(p)
    s = s.rstrip() + "\n\n<style>\n  .ptile-title{display:block;-webkit-line-clamp:unset;max-height:2.9em;overflow:hidden;overflow-wrap:anywhere}\n</style>\n"
    write(p, s)


URL_GUARD = '''"""SSRF guard for outbound server-side fetches (release 120).

Every remote URL the API fetches for import, crawling or image mirroring goes through this
module first: only http/https, a public hostname that resolves only to public addresses
(no private, loopback, link-local, metadata, multicast or reserved IPs), and redirects are
re-checked before they are followed. Stdlib only (socket, ipaddress, urllib).
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ALLOWED_SCHEMES = {"http", "https"}
_BLOCKED_NAMES = {"localhost", "localhost.localdomain", "metadata", "metadata.google.internal"}


class BlockedUrlError(ValueError):
    """The URL points at a scheme or host we refuse to fetch."""


def is_blocked_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(str(value).strip().strip("[]"))
    except ValueError:
        return True
    return bool(
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
        or ip.is_unspecified or ip.is_reserved or not ip.is_global
    )


def host_is_public(host: str) -> bool:
    """True only when the hostname is public and every resolved address is public."""
    name = (host or "").strip().strip("[]").lower().rstrip(".")
    if not name:
        return False
    if name in _BLOCKED_NAMES or name.endswith(".localhost") or name.endswith(".local") or name.endswith(".internal"):
        return False
    try:
        ipaddress.ip_address(name)
    except ValueError:
        pass
    else:
        return not is_blocked_ip(name)
    try:
        infos = socket.getaddrinfo(name, None, type=socket.SOCK_STREAM)
    except OSError:
        return False
    addresses = {str(item[4][0]) for item in infos if item and len(item) > 4 and item[4]}
    if not addresses:
        return False
    return all(not is_blocked_ip(address) for address in addresses)


def validate_public_url(url: str) -> str:
    """Return the url when it is http/https on a public host, else raise BlockedUrlError."""
    raw = str(url or "").strip()
    parts = urlsplit(raw)
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise BlockedUrlError("scheme")
    if not parts.hostname:
        raise BlockedUrlError("host")
    if parts.username or parts.password:
        raise BlockedUrlError("credentials")
    if not host_is_public(parts.hostname):
        raise BlockedUrlError("host")
    return raw


class _GuardedRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_public(request: Request | str, *, timeout: float = 10):
    """Open a URL through urllib with the public-host check on the target and every redirect."""
    target = request.full_url if isinstance(request, Request) else str(request)
    validate_public_url(target)
    opener = build_opener(_GuardedRedirectHandler())
    return opener.open(request, timeout=timeout)
'''


def patch_backend() -> None:
    write(BE / "app/services/url_guard.py", URL_GUARD)

    p = BE / "app/services/image_mirror.py"
    s = read(p)
    s = must_replace(s, "from urllib.request import Request, urlopen\n", "from urllib.request import Request\n", name="image_mirror import")
    s = must_replace(
        s,
        "from app.services.webp_media import ImageConvertError, to_webp\n",
        "from app.services import url_guard\nfrom app.services.webp_media import ImageConvertError, to_webp\n",
        name="image_mirror url_guard import",
    )
    s = must_replace(
        s,
        "        with urlopen(request, timeout=timeout) as response:\n",
        "        url_guard.validate_public_url(url.strip())\n        with url_guard.open_public(request, timeout=timeout) as response:\n",
        name="image_mirror urlopen",
    )
    write(p, s)

    p = BE / "app/services/link_import.py"
    s = read(p)
    s = must_replace(
        s,
        "from app.services import steam_import as steam\n",
        "from app.services import steam_import as steam\nfrom app.services import url_guard\n",
        name="link_import import",
    )
    new_host_public = '''def _host_public(host: str, *, resolve: bool = True) -> bool:
    host = (host or "").strip().lower().rstrip(".")
    if not host or "." not in host:
        return False
    if host in BANNED_HOSTS or host.endswith(BANNED_HOST_SUFFIXES):
        return False
    if resolve:
        return url_guard.host_is_public(host)
    try:
        from ipaddress import ip_address
        if not ip_address(host).is_global:
            return False
    except ValueError:
        pass
    return True


'''
    s2, n = re.subn(r"def _host_public\(.*?\n\n\n(?=def validate_source_url)", new_host_public, s, count=1, flags=re.S)
    if n != 1:
        raise RuntimeError("link_import: _host_public block not found")
    s = s2
    s = must_replace(
        s,
        '    if not _host_public(parts.hostname or ""):\n        return ""',
        '    if not _host_public(parts.hostname or "", resolve=False):\n        return ""',
        name="link_import safe image host",
    )
    s = must_replace(
        s,
        "    request = urllib.request.Request(url, headers={\n",
        '    try:\n'
        '        url_guard.validate_public_url(url)\n'
        '    except url_guard.BlockedUrlError:\n'
        '        raise LinkImportError("لینک باید به یک سایت عمومی اشاره کند.", "bad_host") from None\n'
        "    request = urllib.request.Request(url, headers={\n",
        name="link_import fetch validate",
    )
    s = must_replace(
        s,
        "        with urllib.request.urlopen(request, timeout=timeout) as response:\n",
        "        with url_guard.open_public(request, timeout=timeout) as response:\n",
        name="link_import urlopen",
    )
    s = must_replace(
        s,
        "    except LinkImportError:\n        raise\n    except Exception:\n",
        "    except LinkImportError:\n        raise\n    except url_guard.BlockedUrlError:\n"
        '        raise LinkImportError("این لینک به یک آدرس داخلی هدایت شد و خوانده نشد.", "bad_host") from None\n'
        "    except Exception:\n",
        name="link_import blocked redirect",
    )
    write(p, s)

    p = BE / "app/main.py"
    s = read(p)
    s = must_replace(s, "    backup_admin,\n    bot_sync,\n", "    backup_admin,\n    bot_files,\n    bot_sync,\n", name="main import")
    s = must_replace(s, "app.include_router(bot_sync.router)\n", "app.include_router(bot_sync.router)\napp.include_router(bot_files.router)\n", name="main router")
    write(p, s)

    p = BE / "app/api/downloads.py"
    s = read(p)
    s = must_replace(
        s,
        "        scan = query.limit(TAG_SCAN_LIMIT).all()\n",
        "        # Release 120: filter the whole result window, not only the first 600 rows.\n        scan = query.all()\n",
        name="downloads scan limit",
    )
    s = must_replace(
        s,
        "        for row in query.filter(DownloadListing.companies.isnot(None)).limit(TAG_SCAN_LIMIT).all():\n",
        "        for row in query.filter(DownloadListing.companies.isnot(None)).all():\n",
        name="downloads company scan limit",
    )
    write(p, s)

    p = BE / "app/core/production.py"
    s = read(p)
    old_block = '''    try:
        session_days = int(getattr(config, "session_days", 0))
        if session_days != 30:
            errors.append("Production SESSION_DAYS must be 30 to match the persistent-session policy")
    except (TypeError, ValueError):
        errors.append("Production SESSION_DAYS must be 30")
'''
    new_block = '''    try:
        session_days = int(getattr(config, "session_days", 0))
        absolute_days = int(getattr(config, "session_absolute_days", session_days))
        if session_days != 365 or absolute_days != 365:
            errors.append("Production SESSION_DAYS and SESSION_ABSOLUTE_DAYS must be 365 (one-year session policy)")
    except (TypeError, ValueError):
        errors.append("Production SESSION_DAYS and SESSION_ABSOLUTE_DAYS must be 365")
'''
    s = must_replace(s, old_block, new_block, name="production session check")
    write(p, s)

    p = BE / ".env.example"
    s = read(p)
    s = must_replace(s, "SESSION_DAYS=30\n", "SESSION_DAYS=365\n", name="env session")
    write(p, s)

    p = BE / "app/api/deps.py"
    s = read(p)
    s = must_replace(
        s,
        "# Absolute (365 days) and idle (90 days) bounds both live in app/services/sessions.py.",
        "# Absolute (365 days) and idle (120 days) bounds both live in app/services/sessions.py.",
        name="deps comment",
    )
    write(p, s)

    p = BE / "app/api/auth.py"
    s = read(p)
    s = must_replace(s, "/auth.html?", "/auth?", count=3, name="auth email link")
    write(p, s)

    p = BE / "tests/test_production_config.py"
    s = read(p)
    s = must_replace(
        s,
        '        "session_days": 30,\n',
        '        "session_days": 365,\n        "session_absolute_days": 365,\n',
        name="test production valid_config",
    )
    s = must_replace(
        s,
        '    assert any("SESSION_DAYS must be 30" in error for error in errors)\n',
        '    assert any("SESSION_DAYS and SESSION_ABSOLUTE_DAYS must be 365" in error for error in errors)\n',
        name="test production assertion",
    )
    write(p, s)

    p = BE / "tests/test_persistent_sessions.py"
    s = read(p)
    s = must_replace(
        s,
        '    monkeypatch.setattr(settings, "session_days", 30)\n',
        '    monkeypatch.setattr(settings, "session_days", 30)\n    monkeypatch.setattr(settings, "session_absolute_days", 30)\n',
        name="test sessions monkeypatch",
    )
    write(p, s)

    p = FE / "src/lib/api.ts"
    s = read(p)
    old_line = "export const API_BASE = (typeof window === 'undefined' ? (process.env.API_BASE ? process.env.API_BASE : 'http://127.0.0.1:8010') : '');"
    new_line = (
        "// Release 120: no hard-coded API port. Server-side rendering reads API_BASE when the host sets it;\n"
        "// the browser always calls its own origin (nginx or the SvelteKit /api bridge).\n"
        "export const API_BASE = (typeof window === 'undefined' ? (process.env.API_BASE ?? '').trim().replace(/\\/+$/, '') : '');"
    )
    s = must_replace(s, old_line, new_line, name="api.ts base")
    write(p, s)


DOC_BLOCK = """
### 2026-12-22 15:30 (تهران) — Pally (ritropeak) — ادامه شاخه `ritropeak/r62`
- **هاور Grow-Rotate (چانک A):** کارت های بازی صفحه خانه (`SteamCard` / `.scard`) و کارت های شبکه (`ListRow` / `.lrow` و `PortraitTile` / `.ptile`) با transition فقط 200ms ease-out، مقیاس 1.05 و چرخش 1.5 درجه، transform-origin center، بدون keyframe و بدون سایه، فقط روی دستگاه های hover دار و با احترام به prefers-reduced-motion. فایل جدید `src/card-hover.css` و ایمپورت در `+layout.svelte`.
- **ایرادهای صفحه خانه 59–61 روی درخت فعلی (چانک B):** نام ها با `displayTitle` مرتب شد (Hollow Knight: Silksong، R.E.P.O، Fire Watch)، حجم ها با `normalizeSize` یکدست شد (1.54 تا 1.70 گیگابایت)، ژانرها فقط فارسی و یکتا، ستاره امتیاز با تصویر پیکسلی (نه ماسک یا گلیف)، عنوان ها بدون «…» (دو خط کامل)، بازی تکراری بین کارت ویژه و ردیف ها و رده ها حذف شد، بخش یا رده تکراری حذف شد، مجموعه ها فقط ژانر فارسی. کارت بازی در این درخت از قبل عمودی بود.
- **امنیت (چانک C):** گارد SSRF با resolve و رد IP خصوصی / لوپ بک / لینک لوکال / متادیتا و فقط http/https و سقف حجم در `app/services/url_guard.py` و استفاده در `image_mirror` و `link_import`؛ روتر `bot_files` در `main.py` ثبت شد؛ اسکن فیلتر تگ / پلتفرم / حجم از سقف 600 برداشته شد؛ پورت هاردکد 8010 از `lib/api.ts` حذف شد؛ `SESSION_DAYS` و `SESSION_ABSOLUTE_DAYS` روی 365 یکدست شد؛ لینک ایمیل تأیید و بازیابی از `/auth.html` به روت واقعی `/auth` رفت.
- تست build / svelte-check / pytest اینجا اجرا نشد (node_modules و اینترنت نیست)؛ ادغام، دیپلوی و تست زنده با the34kip.
"""


def patch_docs() -> None:
    p = ROOT / "docs/PALLY-COORDINATION.md"
    s = read(p)
    if "ادامه شاخه `ritropeak/r62`" in s:
        return
    write(p, s.rstrip() + "\n" + DOC_BLOCK)


def main() -> None:
    try:
        patch_front()
        commit("Home fixes: one game in one place on the home page, Persian-only collections, titles and sizes on cards")
        patch_backend()
        commit("Security and fixes: SSRF guard, bot_files router, filter scan limit, API_BASE port, SESSION_DAYS, auth links")
        patch_docs()
        commit("docs: note ritropeak/r62 home and security work in PALLY-COORDINATION")
    except Exception:
        err = traceback.format_exc()
        (ROOT / ".github/rp-error.txt").write_text(err, encoding="utf-8")
        print(err)
        subprocess.run(["git", "add", "-A"], cwd=ROOT)
        subprocess.run(["git", "commit", "-m", "record patch error"], cwd=ROOT)
        subprocess.run(["git", "push", "origin", "HEAD:ritropeak/r62"], cwd=ROOT)
        sys.exit(1)


if __name__ == "__main__":
    main()
