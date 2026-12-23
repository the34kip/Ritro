#!/usr/bin/env python3
"""Fetch public Telegram channel previews for the crawl-telegram workflow."""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request

SITE = "https://ritrohub.ir"
FALLBACK_CHANNELS = [
    "NexusGamesIR", "Archatech_farsisaz", "ParsiZero", "NekoYamiVN",
    "SubQuestFarsi", "Farsibaz", "farsisazgap", "FarsiSazWorld", "RitroPeakArchive",
    "bazi_pars",
]
# Extra server-side search queries per channel (the main page + "فارسی ساز" already run).
# Far Cry titles (3/4/5/6/Primal/New Dawn) are spread across older channel posts that
# the plain فارسی‌ساز search misses, so search them explicitly.
SEARCH_QUERIES = ["فارسی ساز", "Far Cry", "FarCry", "Farcry"]
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36 RitroTelegramCrawler/1.0")
CHANNEL_RE = re.compile(r"^https?://t\.me/([A-Za-z][A-Za-z0-9_]{2,64})/?$")


def http_get(url: str, timeout: int = 25) -> str:
    request = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "fa,en;q=0.8",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(3 * 1024 * 1024).decode("utf-8", errors="replace")


def source_channels() -> list[str]:
    names: list[str] = []
    try:
        raw = http_get(f"{SITE}/api/sources", timeout=20)
        data = json.loads(raw)
        items = data.get("items") if isinstance(data, dict) else data
        for item in items or []:
            if not isinstance(item, dict):
                continue
            match = CHANNEL_RE.match(str(item.get("url") or "").strip())
            if match:
                names.append(match.group(1))
    except Exception as exc:
        print(f"sources fetch failed: {exc}", file=sys.stderr)
    for name in FALLBACK_CHANNELS:
        names.append(name)
    seen: set[str] = set()
    out: list[str] = []
    for name in names:
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(name)
    return out


def fetch_channel(channel: str) -> list[str]:
    pages: list[str] = []
    urls = [(f"https://t.me/s/{channel}", "main")]
    for query in SEARCH_QUERIES:
        urls.append((f"https://t.me/s/{channel}?q=" + urllib.parse.quote(query), query))
    for url, label in urls:
        try:
            html = http_get(url)
            if html and "tgme_widget_message" in html:
                pages.append(html)
                print(f"{channel}: {label} ok ({len(html)} bytes)", flush=True)
            else:
                print(f"{channel}: {label} empty/preview unavailable", flush=True)
        except Exception as exc:
            print(f"{channel}: {label} failed: {exc}", flush=True)
        time.sleep(1.0)
    return pages


def main() -> int:
    out_path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/tg_pages.json"
    channels = source_channels()
    payload = {"fetched_at": int(time.time()), "channels": {}}
    for channel in channels:
        pages = fetch_channel(channel)
        if pages:
            payload["channels"][channel] = pages
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False)
    print(f"fetched {len(payload['channels'])}/{len(channels)} channels -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
