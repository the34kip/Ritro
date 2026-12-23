import io, os, sys

ROOT = os.getcwd()
FE = os.path.join(ROOT, "Ritrohub/ritrohub/RitroHUB.ir/frontend/src")
BE = os.path.join(ROOT, "Ritrohub/ritrohub/Ritro_backend/R.i.s.h")

def edit(path, pairs):
    with io.open(path, encoding="utf-8") as f:
        s = f.read()
    for old, new in pairs:
        if old not in s:
            print("ANCHOR MISSING in", path, ":", old[:80].replace("\n", "\\n"))
            sys.exit(1)
        s = s.replace(old, new, 1)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(s)
    print("patched", path)

# 1) StoreWideTile: wide 16:9 art = game's Steam hero (heroes/steam/<appid>.webp), fallback cover
edit(os.path.join(FE, "lib/components/StoreWideTile.svelte"), [
("""  let broken = $state(false);
  let href = $derived(listingPath(card));
  let art = $derived(cardArt(card, locale));
  let image = $derived(art.image || card.cover || '');
  let coverOk = $derived(Boolean(image) && !broken);""",
"""  const RITRO_IMG = 'https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main';
  let broken = $state(false);
  let href = $derived(listingPath(card));
  let art = $derived(cardArt(card, locale));
  let appid = $derived(String((card as any)?.steam_appid ?? (card as any)?.steam?.appid ?? '').replace(/\\D/g, ''));
  // Wide 16:9 tiles show the game's landscape Steam hero; portrait covers stay 2:3.
  let imageCandidates = $derived.by(() => {
    const out: string[] = [];
    if (appid) out.push(`${RITRO_IMG}/heroes/steam/${appid}.webp`);
    const own = art.image || card.cover || '';
    if (own && !out.includes(own)) out.push(own);
    return out;
  });
  let imageIdx = $state(0);
  let image = $derived(imageCandidates[imageIdx] || '');
  let coverOk = $derived(Boolean(image) && !broken);"""),
("""      <img class:adult-blur={adultHidden} src={image} alt="" loading={index < 2 ? 'eager' : 'lazy'}
           decoding="async" onerror={() => (broken = true)} />""",
"""      <img class:adult-blur={adultHidden} src={image} alt="" loading={index < 2 ? 'eager' : 'lazy'}
           decoding="async" onerror={() => { if (imageIdx < imageCandidates.length - 1) imageIdx += 1; else broken = true; }} />"""),
])

# 2) StoreTopChart preview art (16:9) uses hero for appids
edit(os.path.join(FE, "lib/components/StoreTopChart.svelte"), [
("""  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');""",
"""  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  // The 16:9 preview panel uses the game's Steam hero; the 2:3 thumb keeps the cover.
  function wideImage(card: any): string {
    const aid = String(card?.steam_appid ?? '').replace(/\\D/g, '');
    if (aid) return `https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/heroes/steam/${aid}.webp`;
    const a = cardArt(card, locale);
    return a.image || card.cover || '';
  }"""),
("""        {@const image = art.image || activeCard.cover || ''}""",
"""        {@const image = wideImage(activeCard)}"""),
])

# 3) ListingPage: OG image on jsDelivr Steam cover, logo from appid first, grouped/download parts
edit(os.path.join(FE, "lib/components/ListingPage.svelte"), [
("""  let logoCandidates = $derived.by(() => {
    const out: string[] = [];
    const fromListing = allImages.find((src) => /(^|\\/)logo\\.(png|webp)(\\?|$)/i.test(String(src)) || /steamstatic.*\\/logo\\.png/i.test(String(src)));
    if (fromListing) out.push(String(fromListing));
    if (steamAppid) {
      out.push(`${RITRO_IMG}/logos/steam/${steamAppid}.png`);
      out.push(`${RITRO_IMG}/logos/steam/${steamAppid}.webp`);
    }
    return Array.from(new Set(out));
  });""",
"""  let logoCandidates = $derived.by(() => {
    const out: string[] = [];
    if (steamAppid) {
      out.push(`${RITRO_IMG}/logos/steam/${steamAppid}.png`);
      out.push(`${RITRO_IMG}/logos/steam/${steamAppid}.webp`);
    }
    const fromListing = allImages.find((src) => /(^|\\/)logo\\.(png|webp)(\\?|$)/i.test(String(src)) || /steamstatic.*\\/logo\\.png/i.test(String(src)));
    if (fromListing) out.push(String(fromListing));
    return Array.from(new Set(out));
  });"""),
("""  let shareCard = $derived(String(listing.share_image ?? '').trim() || shareImagePath(listing));""",
"""  let shareCard = $derived(String(listing.share_image ?? '').trim() || shareImagePath(listing));
  // Open Graph art: the game's 2:3 Steam cover on jsDelivr (absolute), never our own domain.
  let coverIsJsd = $derived(/^https:\\/\\/cdn\\.jsdelivr\\.net\\/gh\\/the34kip\\/ritro-images@/.test(String(listing?.cover ?? '')));
  let ogImage = $derived.by(() => {
    if (steamAppid) return `${RITRO_IMG}/covers/steam/${steamAppid}.webp`;
    if (coverIsJsd) return String(listing.cover);
    return shareCard;
  });
  let ogImageSize = $derived.by(() => (steamAppid || coverIsJsd) ? { width: 600, height: 900 } : { width: 1200, height: 630 });"""),
("""  image={shareCard}
  imageSize={{ width: 1200, height: 630 }}""",
"""  image={ogImage}
  imageSize={ogImageSize}"""),
("""  let copyParts = $derived<any[]>(editions.length ? editionParts(openEdition) : (listing.download_parts ?? []));""",
"""  let copyParts = $derived<any[]>(editions.length ? editionParts(openEdition) : (listing.download_parts ?? []));
  // Downloads grouped per crack/edition name (FitGirl, ElAmigos, DODI, RUNE ...): each crack
  // its own section with part count and total size, and the raw link hidden behind copy.
  const CRACK_RE = /(fitgirl|elamigos|dodi|rune|codex|plaza|skidrow|reloaded|flt|tenoke|razor1911|goldberg|online-fix|empress|hoodlum|steam\\s*backup|بکاپ\\s*استیم)/i;
  function crackGroupName(part: any): string {
    const explicit = String(part?.crack ?? part?.edition_name ?? part?.group ?? '').trim();
    if (explicit) return explicit;
    const label = String(part?.label ?? '');
    const m = label.match(CRACK_RE);
    return m ? m[0].replace(/\\s+/g, ' ').replace(/^./, (c) => c.toUpperCase()) : '';
  }
  function sizeMb(text: any): number {
    const m = String(text ?? '').match(/([0-9]+(?:[.,][0-9]+)?)\\s*(gb|gig|mb|mega|kb|k)/i);
    if (!m) return 0;
    const n = parseFloat(m[1].replace(',', '.'));
    const u = m[2].toLowerCase();
    if (u.startsWith('g')) return n * 1024;
    if (u.startsWith('m')) return n;
    return n / 1024;
  }
  function sizeText(mb: number): string {
    if (!mb) return '';
    if (mb >= 1024) return `${(mb / 1024).toFixed(mb >= 10240 ? 0 : 1)} GB`;
    return `${Math.round(mb)} MB`;
  }
  let flatGroups = $derived.by(() => {
    const list = (Array.isArray(parts) ? parts : []) as any[];
    const out: { name: string; items: { part: any; index: number }[]; sizeMb: number }[] = [];
    list.forEach((part, index) => {
      const name = crackGroupName(part);
      let g = out.find((x) => x.name.toLowerCase() === name.toLowerCase());
      if (!g) { g = { name, items: [], sizeMb: 0 }; out.push(g); }
      g.items.push({ part, index });
      g.sizeMb += sizeMb(part.size);
    });
    return out;
  });"""),
("""      {#if parts.length}
        <ol class="parts">
          {#each parts as part, index}
            <li>
              <div class="part-main">
                <span class="part-name"><span class="part-label">{part.label || `پارت ${index + 1}`}</span>{#if part.size}<span class="part-size">{part.size}</span>{/if}</span>
                {#if part.hosted || !part.url}
                  <button class="part-btn shine" class:primary={index === 0} type="button"
                          onclick={() => startDownload(part, index, null)}
                          disabled={downloadBusyKey === `0:${index}`}>دانلود</button>
                {:else}
                  <a class="part-btn shine" class:primary={index === 0} href={part.url} target="_blank" rel="noopener noreferrer nofollow"
                     onclick={() => countDownload(listing.slug, index + 1)}>دانلود</a>
                {/if}
              </div>
              {#if part.url}
                <a class="part-url shine" href={part.url} target="_blank" rel="noopener noreferrer nofollow"
                   onclick={() => countDownload(listing.slug, index + 1)} dir="ltr">{part.url}</a>
              {/if}
              <ReportBrokenLink slug={listing.slug} partIndex={index + 1} partLabel={part.label || `پارت ${index + 1}`} />
            </li>
          {/each}
        </ol>""",
"""      {#if parts.length}
        {#each flatGroups as group (group.name || 'all')}
          <section class="crack-group">
            <header class="crack-head">
              <span class="crack-title" dir="auto">{group.name || 'لینک‌های دانلود'}</span>
              <span class="crack-meta">{fa(group.items.length)} پارت{#if group.sizeMb} · {sizeText(group.sizeMb)}{/if}</span>
              {#if group.items.length > 1}
                <button class="part-copy crack-copy" type="button" onclick={() => copyText(group.items.map((x) => String(x.part?.url || '')).filter(Boolean).join('\\n'), 'لینک‌های این بخش کپی شد')}>
                  <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/copy.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" />کپی همه</button>
              {/if}
            </header>
            <ol class="parts">
              {#each group.items as row (row.index)}
                {@const part = row.part}
                {@const index = row.index}
                <li>
                  <div class="part-main">
                    <span class="part-name"><span class="part-label">{part.label || `پارت ${index + 1}`}</span>{#if part.size}<span class="part-size">{part.size}</span>{/if}</span>
                    {#if part.hosted || !part.url}
                      <button class="part-btn shine" class:primary={index === 0} type="button"
                              onclick={() => startDownload(part, index, null)}
                              disabled={downloadBusyKey === `0:${index}`}>دانلود</button>
                    {:else}
                      <a class="part-btn shine" class:primary={index === 0} href={part.url} target="_blank" rel="noopener noreferrer nofollow"
                         onclick={() => countDownload(listing.slug, index + 1)}>دانلود</a>
                    {/if}
                  </div>
                  {#if part.url}
                    <button class="part-copy shine" type="button" title={part.url} onclick={() => copyText(part.url, 'لینک کپی شد')}>
                      <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/copy.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" />کپی لینک</button>
                  {/if}
                  <ReportBrokenLink slug={listing.slug} partIndex={index + 1} partLabel={part.label || `پارت ${index + 1}`} />
                </li>
              {/each}
            </ol>
          </section>
        {/each}"""),
("""                        {#if part.url}
                          <a class="part-url shine" href={part.url} target="_blank" rel="noopener noreferrer nofollow"
                             onclick={() => countDownload(listing.slug, index + 1)} dir="ltr">{part.url}</a>
                        {/if}""",
"""                        {#if part.url}
                          <button class="part-copy shine" type="button" title={part.url} onclick={() => copyText(part.url, 'لینک کپی شد')}>
                            <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/copy.png" width="14" height="14" alt="" aria-hidden="true" style="image-rendering:pixelated" />کپی لینک</button>
                        {/if}"""),
(""".parts li :global(.report) {grid-column:2}""",
""".parts li :global(.report) {grid-column:2}
.part-copy{display:inline-flex;align-items:center;gap:5px;min-height:30px;padding:0 10px;background:var(--surface-3);color:var(--w-72);font-size:var(--fs-cap);white-space:nowrap;cursor:pointer}
.part-copy:hover{color:var(--ink)}
.crack-group{display:grid;gap:6px;margin:0 0 14px}
.crack-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:7px 10px;background:var(--surface-2);border:1px solid var(--gd-line,var(--line))}
.crack-title{font-family:var(--face-title);font-weight:800;font-size:var(--fs-h3);color:var(--ink)}
.crack-meta{font-size:var(--fs-cap);color:var(--w-56)}
.crack-copy{margin-inline-start:auto}"""),
])

# 4) Homepage: drop «پیشنهادهای ویژه» (duplicate of the top carousel) + OG image from jsDelivr cover
edit(os.path.join(FE, "routes/+page.svelte"), [
("""  import StoreBoxShelf from '$lib/components/StoreBoxShelf.svelte';
""", ""),
("""    shelfDealsTitle: 'Special picks',
    shelfDealsSub: 'Ritrohub picks, free to download',
""", ""),
("""    shelfDealsTitle: 'پیشنهادهای ویژه',
    shelfDealsSub: 'منتخب ریتروهاب، رایگان برای دانلود',
""", ""),
("""  let shelfDeals = $derived((dealsRow ?? []).filter((card: any) => Boolean(card?.cover)).slice(0, 9));
""", ""),
("""  {#if shelfDeals.length}
    <StoreBoxShelf id="rh-picks" title={txt.shelfDealsTitle} subtitle={txt.shelfDealsSub}
      items={shelfDeals} moreHref="/downloads?sort=rating" moreLabel={txt.pagesMore} {locale} />
  {/if}

""", ""),
("""  let heroLogo = $derived(heroLogoCandidates[heroLogoIdx] || '');""",
"""  let heroLogo = $derived(heroLogoCandidates[heroLogoIdx] || '');
  // Share card art: the featured game's 2:3 Steam cover on jsDelivr (absolute).
  let homeOgImage = $derived.by(() => {
    const card: any = featuredCard;
    const aid = String(card?.steam_appid ?? '').replace(/\\D/g, '');
    if (aid) return `${STEAM_IMG}/covers/steam/${aid}.webp`;
    const cover = String(card?.cover || '');
    return /^https:\\/\\//.test(cover) ? cover : '';
  });
  let homeOgSize = $derived(homeOgImage ? { width: 600, height: 900 } : null);"""),
("""  path="/"
  keywords="دانلود بازی, دانلود بازی کامپیوتر, دانلود فارسی‌ساز, دانلود ماد بازی, دانلود ابزار بازی, نسخه کامپیوتر, ریتروهاب""",
"""  path="/"
  image={homeOgImage}
  imageSize={homeOgSize}
  keywords="دانلود بازی, دانلود بازی کامپیوتر, دانلود فارسی‌ساز, دانلود ماد بازی, دانلود ابزار بازی, نسخه کامپیوتر, ریتروهاب"""),
])

# 5) hooks: preview bots may read pages during maintenance; /share/ open
edit(os.path.join(FE, "hooks.server.ts"), [
("""const OPEN_PREFIXES = ['/_app/', '/app/', '/assets/', '/favicon', '/manifest.webmanifest', '/sw.js', '/offline.html', '/robots.txt', '/auth'];""",
"""const OPEN_PREFIXES = ['/_app/', '/app/', '/assets/', '/favicon', '/manifest.webmanifest', '/sw.js', '/offline.html', '/robots.txt', '/auth', '/share/'];"""),
("""    const status = await fetchMaintenanceStatus(event.url, event.request);
    if (status && status.maintenance) {""",
"""    const status = await fetchMaintenanceStatus(event.url, event.request);
    if (status && status.maintenance) {
      // Link-preview crawlers (Telegram, X/Twitter, Facebook, Discord, Slack, WhatsApp,
      // LinkedIn) read the page HTML so shared listing links show their Open Graph card,
      // even while maintenance hides the site from people.
      const ua = event.request.headers.get('user-agent') || '';
      if (/(TelegramBot|Twitterbot|facebookexternalhit|Discordbot|Slackbot|LinkedInBot|WhatsApp|Embedly|SkypePreview|Pinterest|redditbot|Bluesky)/i.test(ua)) {
        return resolve(event);
      }"""),
])

# 6) Backend: steam_appid in the public listing payload
edit(os.path.join(BE, "app/api/downloads.py"), [
("""        out.update({
            "body": row.body,""",
"""        # Public Steam App ID: the listing page keys its Steam hero, logotype and
        # Open Graph cover off it for every visitor, not only staff.
        out["steam_appid"] = int(row.steam_appid) if getattr(row, "steam_appid", None) else None
        out.update({
            "body": row.body,"""),
])

print("PATCH_OK r124")
