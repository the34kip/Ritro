"""Release 124: listing page fixes for crawler-added game pages.

- hero, logo and gallery come from the jsDelivr ritro-images mirror (Steam's own
  shared.steamstatic hosts are missing or blocked from Iran); dead images are dropped
- broken achievement icons fall back to a letter, and the wall is capped at 8 with
  a «show all» button
- mobile download rows no longer collapse to a zero-width column (a 21-part page was
  52,000px tall); desktop rows put the copy button beside the part
- the missing key icon on «کپی رمز» is replaced with an icon that exists

Idempotent: run again on an already patched tree and it does nothing.
"""
from __future__ import annotations

import sys

PATH = "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/components/ListingPage.svelte"


def rep(text: str, old: str, new: str, label: str) -> str:
    if new in text:
        return text
    if old not in text:
        raise SystemExit(f"anchor missing: {label}")
    return text.replace(old, new, 1)


def main(path: str = PATH) -> None:
    with open(path, encoding="utf-8") as fh:
        t = fh.read()
    before = t

    t = rep(t, """  let heroCandidates = $derived.by(() => {
    const out: string[] = [];
    if (listingHero) out.push(listingHero);
    if (steamAppid) out.push(`https://shared.steamstatic.com/store_item_assets/steam/apps/${steamAppid}/library_hero_2x.jpg`);
    if (steamAppid) out.push(`https://shared.steamstatic.com/store_item_assets/steam/apps/${steamAppid}/capsule_616x353.jpg`);
    if (listing?.cover) out.push(String(listing.cover));
    for (const src of allImages) if (src && !out.includes(String(src))) out.push(String(src));
    return out;
  });""", """  let heroCandidates = $derived.by(() => {
    const out: string[] = [];
    const add = (src: string) => { if (src && !out.includes(src)) out.push(src); };
    // The jsDelivr mirror (filled by the steamart sync) is first: Steam's own
    // shared.steamstatic hosts are blocked or missing from Iran. Listing images that
    // still point at steamstatic come only as a last resort.
    if (steamAppid) add(`${RITRO_IMG}/heroes/steam/${steamAppid}.webp`);
    if (listingHero) add(listingHero);
    for (const src of allImages) if (src && !/steamstatic\\.com/i.test(String(src))) add(String(src));
    if (listing?.cover) add(String(listing.cover));
    return out;
  });""", "heroCandidates")

    t = rep(t, """  let logoCandidates = $derived.by(() => {
    const out: string[] = [];
    if (steamAppid) {
      out.push(`https://shared.steamstatic.com/store_item_assets/steam/apps/${steamAppid}/logo.png`);
      out.push(`https://shared.steamstatic.com/store_item_assets/steam/apps/${steamAppid}/logo.png`);
    }
    const fromListing = allImages.find((src) => /(^|\\/)logo\\.(png|webp)(\\?|$)/i.test(String(src)) || /steamstatic.*\\/logo\\.png/i.test(String(src)));
    if (fromListing) out.push(String(fromListing));
    return Array.from(new Set(out));
  });""", """  let logoCandidates = $derived.by(() => {
    const out: string[] = [];
    if (steamAppid) {
      out.push(`${RITRO_IMG}/logos/steam/${steamAppid}.webp`);
      out.push(`${RITRO_IMG}/logos/steam/${steamAppid}.png`);
    }
    const fromListing = allImages.find((src) => /(^|\\/)logo\\.(png|webp)(\\?|$)/i.test(String(src)) && !/steamstatic\\.com/i.test(String(src)));
    if (fromListing) out.push(String(fromListing));
    return Array.from(new Set(out));
  });""", "logoCandidates")

    t = rep(t, """    heroIdx = 0;
    logoIdx = 0;
    logoShown = false;
    logoFailed = false;
  });""", """    heroIdx = 0;
    logoIdx = 0;
    logoShown = false;
    logoFailed = false;
    deadGallery = {};
    activeImage = 0;
  });""", "reset effect")

    t = rep(t, """  let gallery: string[] = $derived.by(() => {
    const rest = listing.cover
      ? allImages.filter((src) => src !== listing.cover)
      : allImages.slice(1);
    const shots: { src: string; n: number }[] = [];
    const others: string[] = [];
    for (const raw of rest) {
      const src = String(raw || '');
      if (!src) continue;
      const m = src.match(/\\/gallery\\/steam\\/(\\d+)-(\\d+)\\.webp(?:\\?|$)/i);
      if (m) { shots.push({ src, n: Number(m[2]) }); continue; }
      if (/\\/(?:heroes|logos|covers)\\/steam\\//i.test(src) || /library[_-]?hero/i.test(src) || /(^|\\/)logo\\.(png|webp)(\\?|$)/i.test(src)) continue;
      others.push(src);
    }
    shots.sort((a, b) => a.n - b.n);
    const out: string[] = [];
    for (const s of shots) if (!out.includes(s.src)) out.push(s.src);
    for (const o of others) if (!out.includes(o)) out.push(o);
    return out;
  });""", """  // URLS that failed to load are dropped so a dead CDN file never leaves a black frame.
  let deadGallery = $state<Record<string, boolean>>({});
  function killGallery(src: string) {
    if (src) deadGallery = { ...deadGallery, [src]: true };
  }
  let gallery: string[] = $derived.by(() => {
    const out: string[] = [];
    const add = (src: string) => { if (src && !deadGallery[src] && !out.includes(src)) out.push(src); };
    // Steam screenshots come from the jsDelivr mirror (gallery/steam/<appid>-1..6.webp),
    // which loads where shared.akamai.steamstatic.com is blocked or missing.
    if (steamAppid) for (let n = 1; n <= 6; n += 1) add(`${RITRO_IMG}/gallery/steam/${steamAppid}-${n}.webp`);
    const rest = listing.cover
      ? allImages.filter((src) => src !== listing.cover)
      : allImages.slice(1);
    for (const raw of rest) {
      const src = String(raw || '');
      if (!src) continue;
      if (steamAppid && /steamstatic\\.com/i.test(src)) continue;
      if (/\\/(?:heroes|logos|covers)\\/steam\\//i.test(src) || /library[_-]?hero/i.test(src) || /(^|\\/)logo\\.(png|webp)(\\?|$)/i.test(src)) continue;
      add(src);
    }
    return out.slice(0, 8);
  });""", "gallery derived")

    t = rep(t, """            <img class:adult-blur={adultBlurred(listing.is_adult, galleryCurrent)} src={galleryCurrent}
                 alt={adultBlurred(listing.is_adult, galleryCurrent) ? 'محتوای +۱۸' : `تصویر ${Math.min(activeImage, gallery.length - 1) + 1} از ${listing.title}`}
                 width="960" height="540" loading="eager" decoding="async" />""", """            <img class:adult-blur={adultBlurred(listing.is_adult, galleryCurrent)} src={galleryCurrent}
                 alt={adultBlurred(listing.is_adult, galleryCurrent) ? 'محتوای +۱۸' : `تصویر ${Math.min(activeImage, gallery.length - 1) + 1} از ${listing.title}`}
                 width="960" height="540" loading="eager" decoding="async"
                 onerror={() => { killGallery(galleryCurrent); activeImage = 0; }} />""", "gallery main onerror")

    t = rep(t, """                <img class:adult-blur={thumbHidden} src={image} alt="" width="160" height="90" loading="lazy" decoding="async" />""",
            """                <img class:adult-blur={thumbHidden} src={image} alt="" width="160" height="90" loading="lazy" decoding="async" onerror={() => killGallery(image)} />""",
            "gallery thumb onerror")

    t = rep(t, """  let gameAch = $state<GameAchDef[]>([]);
  let gameAchLoadedFor = '';""", """  let gameAch = $state<GameAchDef[]>([]);
  let gameAchLoadedFor = '';
  let showAllAch = $state(false);
  let achIconFailed = $state<Record<string, boolean>>({});
  let shownAch = $derived(showAllAch ? gameAch : gameAch.slice(0, 8));""", "ach state")

    t = rep(t, """        <ul class="game-ach-list">
          {#each gameAch as ach (ach.name)}
            <li class="game-ach-item" class:is-hidden={ach.hidden}>
              <span class="game-ach-ico">
                {#if ach.icon}<img src={ach.icon} alt="" width="48" height="48" loading="lazy" decoding="async" />{:else}<span aria-hidden="true">{(ach.displayName || ach.name || '?').slice(0, 1)}</span>{/if}
              </span>
              <span class="game-ach-text">
                <b dir="auto">{ach.hidden ? 'اچیومنت پنهان' : (ach.displayName || ach.name)}</b>
                {#if ach.description && !ach.hidden}<small dir="auto">{ach.description}</small>{/if}
              </span>
            </li>
          {/each}
        </ul>
      </div>""", """        <ul class="game-ach-list">
          {#each shownAch as ach (ach.name)}
            <li class="game-ach-item" class:is-hidden={ach.hidden}>
              <span class="game-ach-ico">
                {#if ach.icon && !achIconFailed[ach.name]}<img src={ach.icon} alt="" width="48" height="48" loading="lazy" decoding="async" onerror={() => { achIconFailed = { ...achIconFailed, [ach.name]: true }; }} />{:else}<span aria-hidden="true">{(ach.displayName || ach.name || '?').slice(0, 1)}</span>{/if}
              </span>
              <span class="game-ach-text">
                <b dir="auto">{ach.hidden ? 'اچیومنت پنهان' : (ach.displayName || ach.name)}</b>
                {#if ach.description && !ach.hidden}<small dir="auto">{ach.description}</small>{/if}
              </span>
            </li>
          {/each}
        </ul>
        {#if gameAch.length > 8}
          <button type="button" class="btn secondary game-ach-more" onclick={() => (showAllAch = !showAllAch)}>
            {showAllAch ? 'کمتر نشان بده' : `نمایش همه ${fa(gameAch.length)} اچیومنت`}
          </button>
        {/if}
      </div>""", "ach markup")

    t = rep(t, """<img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/key.png" width="15" height="15" alt="" aria-hidden="true" />کپی رمز""",
            """<img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/shield.png" width="15" height="15" alt="" aria-hidden="true" />کپی رمز""",
            "copy-password icon")

    t = rep(t, """.parts li{
  display:grid;grid-template-columns:24px minmax(0,1fr);gap:var(--s2) var(--s3);
  padding:var(--s3) 0;border-top:0;
}
.parts li:first-child{border-top:0;padding-top:0}""", """.parts li{
  display:grid;grid-template-columns:24px minmax(0,1fr) auto;gap:4px var(--s3);
  align-items:center;padding:10px 0;border-top:0;
}
.parts li:first-child{border-top:0}""", "parts li grid")

    t = rep(t, """.part-main{display:flex;align-items:center;justify-content:space-between;gap:var(--s3);flex-wrap:wrap;min-width:0}""",
            """.part-main{grid-column:2;display:flex;align-items:center;justify-content:space-between;gap:var(--s3);flex-wrap:wrap;min-width:0;width:100%}""",
            "part-main")

    t = rep(t, """.part-copy{display:inline-flex;align-items:center;gap:5px;min-height:30px;padding:0 10px;background:var(--surface-3);color:var(--w-72);font-size:var(--fs-cap);white-space:nowrap;cursor:pointer}""",
            """.part-copy{display:inline-flex;align-items:center;gap:5px;min-height:30px;padding:0 10px;background:var(--surface-3);color:var(--w-72);font-size:var(--fs-cap);white-space:nowrap;cursor:pointer}
.parts li > .part-copy{grid-column:3;grid-row:1;justify-self:end;min-height:32px}""",
            "part-copy grid")

    t = rep(t, """.parts li :global(.report) {grid-column:2}""",
            """.parts li :global(.report) {grid-column:2 / -1;grid-row:2;justify-self:end}
.game-ach-more{margin-top:var(--s3);min-height:34px}""",
            "report grid + ach more css")

    t = rep(t, """  .parts{display:grid;gap:10px}
  .parts li,.acc-parts li{
    display:grid;grid-template-columns:minmax(0,1fr);gap:8px;padding:12px ;
    border:0 ;border-radius:0 ;
    background-color:var(--surface-2)}
  .parts li:before{display:none}
  .part-label{font-size:var(--fs-body);font-weight:700;color:var(--ink)}
  .part-btn{width:100% ;min-height:46px;border-radius:0 ;font-size:var(--fs-body)}""",
            """  .parts{display:grid;grid-template-columns:minmax(0,1fr);gap:10px;width:100%;min-width:0}
  .parts li,.acc-parts li{
    display:grid;grid-template-columns:minmax(0,1fr);gap:8px;padding:12px ;
    border:0 ;border-radius:0 ;width:100%;min-width:0;max-width:100%;
    background-color:var(--surface-2)}
  .parts li > *,.acc-parts li > *{min-width:0;max-width:100%;box-sizing:border-box}
  .parts li:before{display:none}
  .part-main{grid-column:1;grid-row:auto;display:flex;flex-wrap:wrap;align-items:center;gap:8px;width:100%;min-width:0}
  .part-name{display:block;width:100%;min-width:0}
  .part-label{display:block;width:100%;min-width:0;font-size:var(--fs-body);font-weight:700;color:var(--ink);white-space:normal;overflow-wrap:anywhere;line-height:1.7}
  .part-btn{width:100% ;flex:1 1 100%;min-height:46px;border-radius:0 ;font-size:var(--fs-body)}
  .parts li > .part-copy{grid-column:1;grid-row:auto;justify-self:stretch;width:100%;min-height:44px;justify-content:center}
  .parts li :global(.report){grid-column:1;grid-row:auto;justify-self:start;width:100%}""",
            "mobile parts css")

    if t == before:
        print("already patched")
        return
    if t.count("{") != t.count("}"):
        raise SystemExit(f"brace mismatch: {t.count('{')} vs {t.count('}')}")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(t)
    print("patched", path, len(before), "->", len(t))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else PATH)
