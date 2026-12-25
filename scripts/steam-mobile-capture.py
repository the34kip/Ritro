#!/usr/bin/env python3
"""Capture Steam mobile reference screenshots into docs/steam-mobile-ref/.

1. store.steampowered.com / steamcommunity at a 390x844 phone viewport (Playwright, Chromium).
2. Official Steam Mobile app screenshots from the web (iTunes lookup JSON + Google Play listing).
"""
import asyncio
import datetime
import json
import pathlib
import re
import sys
import urllib.request

from playwright.async_api import async_playwright

OUT = pathlib.Path("docs/steam-mobile-ref")
VIEWPORT = {"width": 390, "height": 844}
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)

PAGES = [
    ("01-store-home.png", "https://store.steampowered.com/"),
    ("02-store-game-deadlock.png", "https://store.steampowered.com/app/1422450/Deadlock/"),
    ("03-store-search.png", "https://store.steampowered.com/search/?filter=popularnew"),
    ("04-community-home.png", "https://steamcommunity.com/"),
    ("05-community-profile.png", "https://steamcommunity.com/profiles/76561199435386370"),
    ("06-login.png", "https://store.steampowered.com/login/"),
]


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def download(url, path, timeout=40):
    try:
        data = fetch(url, timeout=timeout)
        path.write_bytes(data)
        return len(data)
    except Exception as exc:
        print(f"download fail {url}: {exc}")
        return 0


def capture_app_screenshots(log):
    # iTunes lookup gives the official App Store screenshot URLs directly.
    try:
        raw = fetch("https://itunes.apple.com/lookup?id=519321633&country=us")
        data = json.loads(raw.decode("utf-8", "replace"))
        result = (data.get("results") or [{}])[0]
        shots = list(result.get("screenshotUrls") or [])[:8]
        log.append(f"itunes: {result.get('trackName')} shots={len(shots)}")
        for i, url in enumerate(shots, 1):
            n = download(url, OUT / f"app-steam-{i:02d}.jpg")
            log.append(f"app shot {i}: {n} bytes {url[:90]}")
    except Exception as exc:
        log.append(f"itunes lookup failed: {exc}")
    # Google Play listing: pull the screenshot image URLs out of the page HTML.
    try:
        html = fetch("https://play.google.com/store/apps/details?id=com.valvesoftware.android.steam.community&hl=en_US&gl=US").decode("utf-8", "replace")
        urls = re.findall(r"https://play-lh\.googleusercontent\.com/[A-Za-z0-9_\-=]+", html)
        seen = []
        for u in urls:
            if u not in seen:
                seen.append(u)
        log.append(f"play: candidates={len(seen)}")
        # The first few images on a Play listing are the feature graphic/app icon; take a spread.
        picked = seen[:8]
        for i, url in enumerate(picked, 1):
            n = download(url, OUT / f"play-steam-{i:02d}.jpg")
            log.append(f"play shot {i}: {n} bytes")
    except Exception as exc:
        log.append(f"play listing failed: {exc}")


async def handle_age_gate(page):
    try:
        if await page.query_selector("#app_agegate"):
            year = await page.query_selector("#ageYear")
            if year:
                await year.select_option("1990")
            btn = await page.query_selector("#app_agegate .btn_green_steamui")
            if btn:
                await btn.click()
                await page.wait_for_timeout(2500)
    except Exception:
        pass


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    log_lines = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--disable-blink-features=AutomationControlled"])
        ctx = await browser.new_context(
            viewport=VIEWPORT,
            device_scale_factor=2,
            is_mobile=True,
            has_touch=True,
            locale="en-US",
            timezone_id="America/Los_Angeles",
            user_agent=UA,
        )
        page = await ctx.new_page()
        failures = 0
        for name, url in PAGES:
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                await handle_age_gate(page)
                try:
                    await page.wait_for_load_state("networkidle", timeout=12000)
                except Exception:
                    pass
                # lazy images: scroll a little and back
                await page.evaluate("window.scrollTo(0, 500)")
                await page.wait_for_timeout(1000)
                await page.evaluate("window.scrollTo(0, 0)")
                await page.wait_for_timeout(1200)
                await page.screenshot(path=str(OUT / name))
                title = await page.title()
                log_lines.append(f"ok\t{name}\t{title}\t{page.url}")
                print(f"ok {name} -> {title}")
                # a second viewport shot a bit further down (shelves, sections)
                scroll_name = name.replace(".png", "-scroll.png")
                await page.evaluate("window.scrollTo(0, 640)")
                await page.wait_for_timeout(800)
                await page.screenshot(path=str(OUT / scroll_name))
                await page.evaluate("window.scrollTo(0, 0)")
            except Exception as exc:
                failures += 1
                log_lines.append(f"fail\t{name}\t{url}\t{exc}")
                print(f"fail {name} {url}: {exc}")
        await browser.close()
    capture_app_screenshots(log_lines)
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with open(OUT / "capture.log", "w", encoding="utf-8") as f:
        f.write(f"captured {stamp} (390x844 @2x mobile)\n")
        f.write("\n".join(log_lines) + "\n")
    return 1 if failures == len(PAGES) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
