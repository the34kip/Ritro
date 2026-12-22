<script lang="ts">
  /**
   * Release 106: the homepage keeps the Steam-store arrangement from release 105 but with
   * the owner's fixes: the duplicate search row is gone (the header search is enough), the
   * genre chips and rows merge case-insensitive duplicates and only show Persian names,
   * rows run games first (newest, most popular, games), then mods and Persian localizations
   * (mods, mods for you, localizations, localization groups, tools) and then the
   * recommendations and genre rows, with empty rows hidden and repeated cards skipped where
   * possible. Row cards are portrait 2:3 tiles again (the pre-90 tile look) on the black
   * ground with square corners and the site accent (mint from the logo).
   */
  import SteamHero from '$lib/components/SteamHero.svelte';
  import RecentViews from '$lib/components/RecentViews.svelte';
  import GlassHub from '$lib/components/GlassHub.svelte';
  import SteamRow from '$lib/components/SteamRow.svelte';
  import Seo from '$lib/components/Seo.svelte';
  import { api, defaultSiteContent, siteLinks, type Feed, type SiteContent } from '$lib/api';
  import { itemListLd, organizationLd, webSiteLd } from '$lib/seo';
  import { listingPath } from '$lib/urls';
  import { displayTitle, genreInfo, normalizeGenres } from '$lib/display';

  let { data } = $props();
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  let content: SiteContent = $derived(data.siteContent ?? defaultSiteContent);
  let links = $derived(siteLinks(content));
  let feed: Feed | null = $derived(data.feed ?? null);
  let sections: any = $derived((feed as any)?.sections ?? {});
  let user = $derived(data.currentUser ?? null);
  let signedIn = $derived(Boolean(user));
  let saved = $state<Record<string, boolean>>({});
  let toggleError = $state('');

  const asList = (value: any): any[] => (Array.isArray(value) ? value : []);
  const cardKey = (card: any) => String(card?.slug ?? card?.id ?? '');
  const kindOf = (card: any) => String(card?.kind ?? '');
  const isGame = (card: any) => ['game', 'featured'].includes(kindOf(card));
  const isKind = (kind: string) => (card: any) => (kind === 'game' ? isGame(card) : kindOf(card) === kind);
  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');

  function uniq(lists: any[][]): any[] {
    const out: any[] = [];
    const seen = new Set<string>();
    for (const list of lists) {
      for (const card of asList(list)) {
        const key = cardKey(card);
        if (!key || seen.has(key)) continue;
        seen.add(key);
        out.push(card);
      }
    }
    return out;
  }
  function firstList(lists: any[][]): any[] {
    for (const list of lists) {
      if (asList(list).length) return asList(list);
    }
    return [];
  }

  let feedRows: any[] = $derived(asList((feed as any)?.rows));
  let newestCards: any[] = $derived.by(() => {
    const direct = asList((feed as any)?.newest);
    if (direct.length) return direct;
    return asList(sections.new_items_row).length ? asList(sections.new_items_row) : asList(sections.new_items);
  });
  let popularCards: any[] = $derived.by(() => {
    const direct = asList((feed as any)?.popular);
    if (direct.length) return direct;
    const row = feedRows.find((row: any) => row?.key === 'steam_popular' || row?.key === 'top_games');
    if (row) return asList(row.items);
    return uniq([asList(sections.top_games), asList(sections.top_mods), asList(sections.localizations)]);
  });
  let rawGenreRows: any[] = $derived(asList((feed as any)?.genre_rows));
  let kinds: any[] = $derived(asList((feed as any)?.kinds));
  let rawGenres: any[] = $derived(asList((feed as any)?.genres));
  let tags: any[] = $derived(asList(feed?.tags));
  let collections: any[] = $derived(
    asList((feed as any)?.collections).length ? asList((feed as any)?.collections) : asList(sections.localization_groups)
  );
  // Chips: case-insensitive merge, Persian names only (untranslated English tags are hidden).
  let genreChips = $derived(normalizeGenres(rawGenres.length ? rawGenres : tags));
  // Only collections whose tag maps to a known Persian genre are drawn.
  let collectionGroups = $derived(collections.filter((group: any) => Boolean(genreInfo(group?.tag))));

  let txt = $derived(locale === 'en' ? {
    seoTitle: 'Ritrohub — games, mods and Persian localizations in one directory',
    seoDesc: 'Popular and new games, mods and Persian localizations with their source link, star rating, personal library and direct downloads from Ritro.',
    listName: 'Popular and newest games, mods and Persian localizations on Ritro',
    headEyebrow: 'RITROHUB',
    headTitle: 'Ritrohub',
    headLead: 'Games, mods and Persian localizations with a link to the source site; find, save and download them in one place.',
    categoriesLabel: 'Categories',
    genresLabel: 'Genres',
    allTags: 'All tags',
    newestTitle: 'Newest',
    popularTitle: 'Most popular',
    newestGames: 'Newest games',
    popularGames: 'Most popular games',
    gamesTitle: 'Games',
    modsTitle: 'Mods',
    modsForYou: 'Mods picked for you',
    locTitle: 'Persian localizations',
    locForYou: 'Persian localizations picked for you',
    toolsTitle: 'Tools',
    ownTitle: 'Ours',
    forYouGames: 'Games picked for you',
    genrePrefix: 'Games in',
    collectionsTitle: 'Collections',
    collectionsMore: 'All localizations',
    pagesMore: 'View all',
    pageEmpty: 'No listings have been published yet.',
    sendLink: 'Send the first link',
    allDownloads: 'All downloads',
    note: 'Persian localizations and mods live on Ritro\'s own server and download straight from here; games still open at their source site, and the maker and source stay on every listing.'
  } : {
    seoTitle: 'ریتروهاب | بازی، مود و فارسی‌ساز با لینک سایت منبع',
    seoDesc: 'بازی، مود و فارسی‌ساز محبوب و تازه با لینک سایت منبع، امتیاز ستاره، کتابخانه شخصی و دانلود مستقیم از سرور ریتروهاب.',
    listName: 'بازی‌ها، مود‌ها و فارسی‌سازهای محبوب و تازه‌ی ریتروهاب',
    headEyebrow: 'RITROHUB',
    headTitle: 'ریتروهاب',
    headLead: 'بازی، مود و فارسی‌ساز با لینک سایت منبع؛ یه جا پیدا کن، ذخیره کن و دانلود کن.',
    categoriesLabel: 'دسته‌بندی‌ها',
    genresLabel: 'ژانرها',
    allTags: 'همه‌ی برچسب‌ها',
    newestTitle: 'تازه‌ترین‌ها',
    popularTitle: 'محبوب‌ترین‌ها',
    newestGames: 'تازه‌ترین بازی‌ها',
    popularGames: 'محبوب‌ترین بازی‌ها',
    gamesTitle: 'بازی‌ها',
    modsTitle: 'مود‌ها',
    modsForYou: 'مودهای پیشنهادی برای تو',
    locTitle: 'فارسی‌سازها',
    locForYou: 'فارسی‌سازهای پیشنهادی برای تو',
    toolsTitle: 'ابزارها',
    ownTitle: 'خودمون',
    forYouGames: 'بازی‌های پیشنهادی برای تو',
    genrePrefix: 'بازی‌های',
    collectionsTitle: 'مجموعه‌ها',
    collectionsMore: 'همهٔ فارسی‌سازها',
    pagesMore: 'مشاهده همه',
    pageEmpty: 'هنوز مطلبی منتشر نشده؛ اولین لینک رو از فرم پشتیبانی بفرست.',
    sendLink: 'فرم پشتیبانی',
    allDownloads: 'همهٔ دانلود‌ها',
    note: 'فارسی‌سازها و مود‌ها روی سرور خود ریتروهاب هستن و مستقیم از همین‌جا دانلود می‌شن؛ بازی‌ها هنوز دانلودشون تو سایت منبع باز می‌شه و اسم سازنده و منبع هم رو‌ی هر مطلب می‌مونه.'
  });

  // The rows drawn on the page. Fixed owner order:
  //   1) three game rows: newest games, most popular games, games
  //   2) up to five rows for mods and Persian localizations: mods, mods for you,
  //      localizations, a localization group, tools (plus ours when present)
  //   3) recommendations and genre rows (at most six distinct Persian genres)
  // Empty rows drop out, so the order is fixed and rows appear once such listings exist.
  // Cards already shown in an earlier row are skipped where possible (genre rows only show
  // fresh cards and hide when fewer than three remain).
  // The Steam-style featured block: the first card with a cover gets the big tall poster,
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

  type BuiltRow = { key: string; title: string; eyebrow: string; more_href: string; items: any[] };
  let pageRows: BuiltRow[] = $derived.by(() => {
    const out: BuiltRow[] = [];
    const seenItems = new Set<string>([featuredCard, ...sideCards].map((card: any) => cardKey(card)).filter(Boolean));
    const seenOrders = new Set<string>();
    const rowByKey = new Map<string, any>();
    for (const row of feedRows) {
      const key = String(row?.key ?? '');
      if (key) rowByKey.set(key, row);
    }
    const rowItems = (key: string) => asList(rowByKey.get(key)?.items);
    const rowMore = (key: string, fallback: string) => String(rowByKey.get(key)?.more_href ?? fallback);
    const sec = (name: string) => asList(sections?.[name]);

    const makeRow = (opts: {
      key: string; title: string; eyebrow: string; source: any[]; more: string; strict?: boolean;
    }): BuiltRow | null => {
      const key = opts.key;
      const title = opts.title.trim();
      const titleFold = title.replace(/\s+/g, ' ').trim().toLowerCase();
      if (!key || !title || out.some((row) => row.key === key)) return null;
      if (out.some((row) => row.title.replace(/\s+/g, ' ').trim().toLowerCase() === titleFold)) return null;
      const list = asList(opts.source).slice(0, 12);
      if (!list.length) return null;
      const fresh = list.filter((card) => {
        const k = cardKey(card);
        return k && !seenItems.has(k);
      });
      // Release 120: never back-fill a row with cards already shown (hero or earlier row);
      // each game appears once on the page and a genre row needs three fresh cards.
      if (!fresh.length) return null;
      if (opts.strict && fresh.length < 3) return null;
      const picked: any[] = fresh.slice(0, 12);
      const signature = picked.map(cardKey).join('|');
      if (!signature || seenOrders.has(signature)) return null;
      seenOrders.add(signature);
      for (const card of picked) seenItems.add(cardKey(card));
      return { key, title, eyebrow: opts.eyebrow, more_href: opts.more, items: picked };
    };

    // --- 1) games -------------------------------------------------------------
    const gameRows = [
      makeRow({
        key: 'newest_games', title: txt.newestGames, eyebrow: 'NEW',
        source: firstList([
          asList((feed as any)?.newest).filter(isGame),
          rowItems('steam_new_releases'),
          rowItems('new_items_row').filter(isGame),
          sec('new_items_row').filter(isGame),
          sec('new_items').filter(isGame),
          newestCards.filter(isGame)
        ]),
        more: '/downloads?kind=game&sort=newest'
      }),
      makeRow({
        key: 'popular_games', title: txt.popularGames, eyebrow: 'POPULAR',
        source: firstList([
          asList((feed as any)?.popular).filter(isGame),
          rowItems('steam_popular'),
          rowItems('steam_top_sellers'),
          rowItems('top_games'),
          sec('top_games')
        ]),
        more: '/downloads?kind=game&sort=popular'
      }),
      makeRow({
        key: 'games', title: txt.gamesTitle, eyebrow: 'GAMES',
        source: firstList([rowItems('top_games'), sec('top_games')]),
        more: rowMore('top_games', '/downloads?kind=game&sort=rating')
      })
    ].filter((row): row is BuiltRow => Boolean(row));

    // --- 2) mods, Persian localizations and tools ------------------------------
    const secondRows: (BuiltRow | null)[] = [];
    secondRows.push(makeRow({
      key: 'mods', title: txt.modsTitle, eyebrow: 'MODS',
      source: firstList([rowItems('top_mods'), sec('top_mods')]).filter(isKind('mod')),
      more: rowMore('top_mods', '/downloads?kind=mod&sort=rating')
    }));
    secondRows.push(makeRow({
      key: 'mods_for_you', title: txt.modsForYou, eyebrow: 'FOR YOU',
      source: firstList([rowItems('for_you_mods'), sec('for_you_mods')]),
      more: '/downloads?kind=mod&sort=rating'
    }));
    secondRows.push(makeRow({
      key: 'localizations', title: txt.locTitle, eyebrow: 'LOCALIZATION',
      source: firstList([rowItems('localizations'), sec('localizations')]).filter(isKind('localization')),
      more: rowMore('localizations', '/downloads?kind=localization&sort=rating')
    }));
    const groupRow = feedRows.find((row: any) => String(row?.key ?? '').startsWith('loc_group_'));
    if (groupRow) {
      const rawTitle = String(groupRow.title ?? txt.locTitle).trim();
      const tagPart = rawTitle.replace(/^فارسی\s*[‌]?\s*ساز(?:های|ها)?\s*/u, '').trim();
      const info = tagPart ? genreInfo(tagPart) : null;
      secondRows.push(makeRow({
        key: String(groupRow.key), title: info ? `${txt.locTitle} ${info.label}` : rawTitle, eyebrow: 'LOCALIZATION',
        source: asList(groupRow.items),
        more: String(groupRow.more_href ?? '/downloads?kind=localization')
      }));
    }
    secondRows.push(makeRow({
      key: 'tools', title: txt.toolsTitle, eyebrow: 'TOOLS',
      source: firstList([rowItems('tools'), sec('tools')]).filter(isKind('tool')),
      more: rowMore('tools', '/downloads?kind=tool&sort=rating')
    }));
    secondRows.push(makeRow({
      key: 'own', title: txt.ownTitle, eyebrow: 'RITRO',
      source: rowItems('own'),
      more: rowMore('own', '/downloads')
    }));
    const modsRows = secondRows.filter((row): row is BuiltRow => Boolean(row)).slice(0, 5);

    // --- 3) recommendations and genre rows ------------------------------------
    const recRows: (BuiltRow | null)[] = [];
    recRows.push(makeRow({
      key: 'for_you_games', title: txt.forYouGames, eyebrow: 'FOR YOU',
      source: firstList([rowItems('for_you_games'), sec('for_you_games')]),
      more: '/downloads?kind=game&sort=rating'
    }));

    // Merge genre rows by canonical genre, keep Persian names only, one row per genre.
    type MergedGenre = { key: string; label: string; items: any[]; more: string };
    const mergedGenres = new Map<string, MergedGenre>();
    for (const row of rawGenreRows) {
      const rawTitle = String(row?.title ?? '').trim();
      const stripped = rawTitle.replace(/^بازی\s*[‌]?\s*های\s*/u, '').trim();
      const items = asList(row?.items);
      const firstTag = items.length ? asList(items[0]?.tags)[0] : '';
      const info = genreInfo(stripped || firstTag);
      if (!info) continue;
      const existing = mergedGenres.get(info.key);
      const more = String(row?.more_href ?? `/downloads?kind=game&tag=${encodeURIComponent(info.label)}`);
      if (existing) existing.items.push(...items);
      else mergedGenres.set(info.key, { key: info.key, label: info.label, items, more });
    }
    let genreCount = 0;
    for (const genre of mergedGenres.values()) {
      if (genreCount >= 6) break;
      const row = makeRow({
        key: `genre_${genre.key}`,
        title: `${txt.genrePrefix} ${genre.label}`,
        eyebrow: 'GENRE',
        source: genre.items,
        more: genre.more,
        strict: true
      });
      if (!row) continue;
      recRows.push(row);
      genreCount += 1;
    }

    out.push(...gameRows, ...modsRows, ...recRows.filter((row): row is BuiltRow => Boolean(row)));
    return out;
  });

  $effect(() => {
    const next: Record<string, boolean> = {};
    for (const row of pageRows) {
      for (const card of row.items) {
        if (card && typeof card.slug === 'string') next[card.slug] = Boolean(card.in_library ?? card.favourite);
      }
    }
    for (const card of [featuredCard, ...sideCards, ...newestCards, ...popularCards, ...tags]) {
      if (card && typeof card.slug === 'string' && !(card.slug in next)) next[card.slug] = Boolean(card.in_library ?? card.favourite);
    }
    saved = next;
  });

  async function toggleSaved(slug: string) {
    if (!signedIn || !slug) return;
    const before = saved[slug] ?? false;
    saved = { ...saved, [slug]: !before };
    toggleError = '';
    try {
      const result = await api<{ in_library: boolean }>(`/api/downloads/${slug}/library`, { method: 'POST' });
      saved = { ...saved, [slug]: result.in_library };
    } catch (cause) {
      saved = { ...saved, [slug]: before };
      toggleError = cause instanceof Error ? cause.message : 'ذخیره‌اش نکردم؛ یه بار دیگه بزن';
    }
  }

  let feedItems = $derived.by(() => {
    const out: { name: string; path: string; image?: string }[] = [];
    const seen = new Set<string>();
    for (const card of pageRows.flatMap((row) => row.items) as any[]) {
      const key = cardKey(card);
      if (!key || seen.has(key)) continue;
      seen.add(key);
      out.push({ name: displayTitle(card.title), path: listingPath(card), image: card.cover || '' });
      if (out.length >= 24) break;
    }
    return out;
  });

  let total = $derived(Number((feed as any)?.total ?? 0));
  let heroStats = $derived.by(() => {
    const list: { label: string; value: number }[] = [];
    if (total > 0) list.push({ label: locale === 'en' ? 'entries' : 'مورد', value: total });
    const gameRow = kinds.find((item: any) => item?.kind === 'game' || item?.kind === 'featured');
    if (gameRow && Number(gameRow.count || 0) > 0) list.push({ label: locale === 'en' ? 'games' : 'بازی', value: Number(gameRow.count) });
    const locRow = kinds.find((item: any) => item?.kind === 'localization');
    if (locRow && Number(locRow.count || 0) > 0) list.push({ label: locale === 'en' ? 'localizations' : 'فارسی‌ساز', value: Number(locRow.count) });
    const modRow = kinds.find((item: any) => item?.kind === 'mod');
    if (modRow && Number(modRow.count || 0) > 0) list.push({ label: locale === 'en' ? 'mods' : 'مود', value: Number(modRow.count) });
    return list.slice(0, 4);
  });
  let wallItems = $derived.by(() =>
    uniq([...newestCards, ...popularCards, ...pageRows.flatMap((row) => row.items)])
      .filter((card: any) => card && card.slug)
      .slice(0, 48)
      .map((card: any) => ({ ...card, href: listingPath(card) }))
  );
  let hasAnything = $derived(pageRows.length > 0 || collectionGroups.length > 0);
</script>

<Seo
  title={txt.seoTitle}
  description={txt.seoDesc}
  path="/"
  keywords="دانلود بازی, دانلود بازی کامپیوتر, دانلود فارسی‌ساز, دانلود ماد بازی, دانلود ابزار بازی, نسخه کامپیوتر, ریتروهاب"
  {locale}
  jsonld={[
    webSiteLd(),
    organizationLd({
      ...(content.brand ?? {}),
      ...(links.telegram ? { sameAs: [links.telegram] } : {}),
      ...(links.contactEmail ? { email: links.contactEmail } : {})
    }),
    itemListLd(feedItems, { name: txt.listName, url: '/' })
  ]}
/>

<div class="page-wrap home-page">
  <GlassHub
    mode="full"
    {locale}
    eyebrow={txt.headEyebrow}
    title={txt.headTitle}
    lead={txt.headLead}
    stats={heroStats}
    items={wallItems}
    kinds={kinds}
    wallEyebrow="RITRO / WALL"
    wallTitle={locale === 'en' ? 'Cover wall' : 'دیوار کاورها'}
  />

  {#if kinds.length || genreChips.length || tags.length}
    <nav class="home-chips" aria-label={txt.categoriesLabel}>
      {#if kinds.length}
        <div class="chip-row">
          <span class="eyebrow">{txt.categoriesLabel}</span>
          {#each kinds as item (item.kind)}
            <a class="chip" href={`/downloads?kind=${encodeURIComponent(String(item.kind))}`}>
              <bdi dir="auto">{item.label}</bdi><small>{fa(item.count)}</small>
            </a>
          {/each}
          {#if total > 0}<a class="chip" href="/downloads">{txt.allDownloads}<small>{fa(total)}</small></a>{/if}
          <a class="chip" href="/random">{locale === 'en' ? 'Random pick' : 'یه بازی شانسی'}</a>
        </div>
      {/if}
      {#if genreChips.length}
        <div class="chip-row">
          <span class="eyebrow">{txt.genresLabel}</span>
          {#each genreChips as genre (genre.key)}
            <a class="chip" href={`/downloads?tag=${encodeURIComponent(genre.value)}`}>
              <bdi dir="auto">{genre.tag}</bdi>{#if genre.count}<small>{fa(genre.count)}</small>{/if}
            </a>
          {/each}
          <a class="chip" href="/tags">{txt.allTags}</a>
        </div>
      {/if}
    </nav>
  {/if}

  {#if toggleError}<p class="error" role="alert">{toggleError}</p>{/if}

  {#if featuredCard}
    <SteamHero featured={featuredCard} side={sideCards} {saved} {signedIn} onToggle={toggleSaved} {locale} />
  {/if}

  <RecentViews {saved} {signedIn} onToggle={toggleSaved} {locale} />

  {#if hasAnything}
    {#each pageRows as row, index (row.key || index)}
      <SteamRow id={`rh-${row.key || index}`} eyebrow={row.eyebrow} title={row.title}
        items={row.items} {saved} {signedIn} onToggle={toggleSaved}
        moreHref={row.more_href} moreLabel={txt.pagesMore} {locale} />
    {/each}

    {#if collectionGroups.length}
      <section class="home-collections" id="collections" aria-labelledby="collections-title">
        <header class="section-head">
          <div class="titles">
            <span class="eyebrow">COLLECTIONS</span>
            <h2 id="collections-title">{txt.collectionsTitle}</h2>
          </div>
          <a class="more" href="/downloads?kind=localization">{txt.collectionsMore}</a>
        </header>
        <div class="collection-grid">
          {#each collectionGroups as group (group.tag)}
            <a class="collection-card" href={`/downloads?kind=localization&tag=${encodeURIComponent(String(group.tag))}`}>
              <span class="collection-covers">
                {#each asList(group.covers).slice(0, 3) as cover, cIndex (cover + cIndex)}
                  <img src={cover} alt="" loading="lazy" decoding="async" />
                {/each}
              </span>
              <span class="collection-tag"><bdi dir="auto">{genreInfo(group.tag)?.label ?? ''}</bdi></span>
              <span class="collection-count">{fa(Number(group.count || 0))} {locale === 'en' ? 'items' : 'مورد'}</span>
            </a>
          {/each}
        </div>
      </section>
    {/if}
  {:else}
    <div class="empty-state">
      <p>{txt.pageEmpty} <a href="/support">{txt.sendLink}</a></p>
    </div>
  {/if}

  <footer class="home-note">
    <p class="muted">{txt.note} <a href="/downloads">{txt.allDownloads}</a></p>
  </footer>
</div>

<style>
  .home-page{display:grid;gap:var(--s5)}
  .home-chips{display:grid;gap:var(--s2)}
  .chip-row{display:flex;align-items:center;gap:var(--s1);flex-wrap:wrap}
  .chip-row .eyebrow{flex:none;margin-inline-end:var(--s1)}
  .home-collections{display:grid;gap:0}
  .collection-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:var(--s2)}
  .collection-card{display:grid;gap:4px;background:var(--surface-2);padding:8px;min-width:0;transition:background .15s ease}
  .collection-card:hover{background:var(--surface-3)}
  .collection-covers{display:flex;gap:2px;aspect-ratio:460/150;overflow:hidden;background:var(--paper)}
  .collection-covers img{flex:1 1 0;min-width:0;height:100%;object-fit:cover;display:block}
  .collection-tag{font-family:var(--face-display);font-weight:700;font-size:var(--fs-meta);color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .collection-card:hover .collection-tag{color:var(--accent)}
  .collection-count{font-size:var(--fs-cap);color:var(--accent);font-weight:700}
  .home-note a{color:var(--accent)}
  .home-note p{max-width:var(--measure);font-size:var(--fs-cap);line-height:var(--lh-body)}
  @media (max-width:700px){
    .collection-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
  }
</style>
