#!/usr/bin/env python3
"""Capture live https://ritrohub.ir/m screenshots at 390x844 into docs/ritro-mobile-shots/ (v4)."""
import asyncio
import datetime
import pathlib
import sys

from playwright.async_api import async_playwright

OUT = pathlib.Path("docs/ritro-mobile-shots")
VIEWPORT = {"width": 390, "height": 844}
BASE = "https://ritrohub.ir"

PAGES = [
    ("01-home.png", "/m"),
    ("02-shop.png", "/m/shop"),
    ("03-games.png", "/m/games"),
    ("04-friends.png", "/m/friends"),
    ("05-me.png", "/m/me"),
    ("06-minecraft.png", "/m/minecraft"),
    ("07-lan.png", "/m/lan"),
    ("08-search.png", "/m/search"),
    ("09-search-results.png", "/m/search?q=Terraria"),
    ("10-game.png", "/m/game/142"),
]


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    log = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--disable-blink-features=AutomationControlled"])
        ctx = await browser.new_context(
            viewport=VIEWPORT,
            device_scale_factor=2,
            is_mobile=True,
            has_touch=True,
            locale="fa-IR",
            user_agent=(
                "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
                "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
            ),
        )
        page = await ctx.new_page()
        for i, (name, path) in enumerate(PAGES):
            try:
                await page.goto(BASE + path, wait_until="domcontentloaded", timeout=60000)
                try:
                    await page.wait_for_load_state("networkidle", timeout=10000)
                except Exception:
                    pass
                await page.wait_for_timeout(1800)
                await page.screenshot(path=str(OUT / name))
                title = await page.title()
                log.append(f"ok\t{name}\t{title}\t{page.url}")
                if path == "/m":
                    try:
                        await page.click("button[aria-label='منو']")
                        await page.wait_for_timeout(700)
                        await page.screenshot(path=str(OUT / "01b-home-drawer.png"))
                        log.append("ok\t01b-home-drawer.png\tdrawer opened")
                    except Exception as exc:
                        log.append(f"fail\tdrawer\t{exc}")
            except Exception as exc:
                log.append(f"fail\t{name}\t{path}\t{exc}")
        await browser.close()
    with open(OUT / "shots.log", "w", encoding="utf-8") as f:
        f.write(datetime.datetime.now(datetime.timezone.utc).isoformat() + "\n")
        f.write("\n".join(log) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
