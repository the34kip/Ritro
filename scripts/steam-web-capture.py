#!/usr/bin/env python3
"""Capture Steam website reference screenshots into docs/steam-web-ref/."""
import asyncio
import datetime
import pathlib
import sys

from playwright.async_api import async_playwright

OUT = pathlib.Path("docs/steam-web-ref")
VIEWPORT = {"width": 1440, "height": 900}

PAGES = [
    ("01-store-home.png", "https://store.steampowered.com/"),
    ("02-store-game-deadlock.png", "https://store.steampowered.com/app/1422450/Deadlock/"),
    ("03-store-search.png", "https://store.steampowered.com/search/?filter=popularnew"),
    ("04-community-home.png", "https://steamcommunity.com/"),
    ("05-community-profile.png", "https://steamcommunity.com/profiles/76561199435386370"),
    ("06-community-deadlock.png", "https://steamcommunity.com/app/1422450/"),
]


async def handle_age_gate(page):
    try:
        if await page.query_selector("#app_agegate"):
            year = await page.query_selector("#ageYear")
            if year:
                await year.select_option("1990")
            btn = await page.query_selector("#app_agegate .btn_green_steamui")
            if btn:
                await btn.click()
                await page.wait_for_timeout(3500)
    except Exception:
        pass


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    log_lines = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            args=["--disable-blink-features=AutomationControlled"]
        )
        ctx = await browser.new_context(
            viewport=VIEWPORT,
            locale="en-US",
            timezone_id="America/Los_Angeles",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        page = await ctx.new_page()
        failures = 0
        for name, url in PAGES:
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                await handle_age_gate(page)
                try:
                    await page.wait_for_load_state("networkidle", timeout=15000)
                except Exception:
                    pass
                await page.evaluate("window.scrollTo(0, 600)")
                await page.wait_for_timeout(1500)
                await page.evaluate("window.scrollTo(0, 0)")
                await page.wait_for_timeout(1000)
                await page.screenshot(path=str(OUT / name))
                title = await page.title()
                log_lines.append(f"ok\t{name}\t{title}\t{page.url}")
                print(f"ok {name} -> {title}")
            except Exception as exc:
                failures += 1
                log_lines.append(f"fail\t{name}\t{url}\t{exc}")
                print(f"fail {name} {url}: {exc}")
        await browser.close()
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with open(OUT / "capture.log", "w", encoding="utf-8") as f:
        f.write(f"captured {stamp} (1440x900)\n")
        f.write("\n".join(log_lines) + "\n")
    return 1 if failures == len(PAGES) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
