<script lang="ts">
  /**
   * The homepage is the store front: a Steam-store-style hero with featured game artwork,
   * the title and buttons sitting on a dark gradient; a store search bar; then Steam-like
   * category tiles for the four kinds (بازی، فارسی‌ساز، مود، ابزار) each with a background
   * image from that kind's own content; then the shelves (rows of games, mods and Persian
   * localizations) in the owner's fixed order, with empty rows hidden and repeated cards
   * skipped. Row cards are portrait 2:3 tiles on the black ground, square.
   */
  import RecentViews from '$lib/components/RecentViews.svelte';
  import SteamRow from '$lib/components/SteamRow.svelte';
  import Seo from '$lib/components/Seo.svelte';
  import { api, defaultSiteContent, siteLinks, type Feed, type SiteContent } from '$lib/api';
  import { itemListLd, organizationLd, webSiteLd } from '$lib/seo';
  import { listingPath } from '$lib/urls';
  import { displayTitle, genreInfo, normalizeGenres } from '$lib/display';
  import { cardArt, kindOverlayLabel } from '$lib/cardArt';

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
  // Chips: case-insensitive merge, Persian names only (untranslated English tags are hidden).
  let genreChips = $derived(normalizeGenres(rawGenres.length ? rawGenres : tags));

  let txt = $derived(locale === 'en' ? {
    seoTitle: 'Ritrohub — games, mods and Persian localizations in one directory',
    seoDesc: 'Popular and new games, mods and Persian localizations with their source link, star rating, personal library and direct downloads from Ritro.',
    listName: 'Popular and newest games, mods and Persian localizations on Ritro',
    headEyebrow: 'RITROHUB STORE',
    headTitle: 'Ritrohub store',
    headLead: 'Games, mods and Persian localizations with a link to the source site; browse the shelves, save what you like and download from one place.',
    storeSearch: 'Search games, mods and Persian localizations…',
    storeSearchBtn: 'Search',
    sceneAction: 'View & download',
    sceneAll: 'Browse the store',
    dealsTitle: 'Special offers',
    picksTitle: 'Featured picks',
    categoriesLabel: 'Categories',
    genresLabel: 'Genres',
    allTags: 'All tags',
    newestGames: 'Newest games',
    popularGames: 'Most popular games',
    gamesTitle: 'Games',
    modsTitle: 'Mods',
    modsForYou: 'Mods picked for you',
    locTitle: 'Persian localizations',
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
    headEyebrow: 'فروشگاه ریتروهاب',
    headTitle: 'فروشگاه ریتروهاب',
    headLead: 'بازی، مود و فارسی‌ساز با لینک سایت منبع؛ قفسه‌ها رو ببین، ذخیره کن و دانلود کن.',
    storeSearch: 'جست‌وجو در بازی‌ها، مود‌ها و فارسی‌سازها…',
    storeSearchBtn: 'جست‌وجو',
    sceneAction: 'مشاهده و دانلود',
    sceneAll: 'دیدن همهٔ دانلود‌ها',
    dealsTitle: 'پیشنهادهای ویژه',
    picksTitle: 'انتخاب‌های برجسته',
    categoriesLabel: 'دسته‌بندی‌ها',
    genresLabel: 'ژانرها',
    allTags: 'همه‌ی برچسب‌ها',
    newestGames: 'تازه‌ترین بازی‌ها',
    popularGames: 'محبوب‌ترین بازی‌ها',
    gamesTitle: 'بازی‌ها',
    modsTitle: 'مود‌ها',
    modsForYou: 'مودهای پیشنهادی برای تو',
    locTitle: 'فارسی‌سازها',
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

  // The featured hero: the first card with a cover gets the big Steam-style stage, and the
  // next few unique cards fill the side picks (kept for dedupe, no longer drawn as a list).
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
    return (heroPool as any[]).filter((card) => cardKey(card) !== key).slice(0, 4);
  });

  // Kind tiles under the hero (owner 20:51-20:52): Steam-like category cards for بازی،
  // فارسی‌ساز، مود and ابزار, each with a background image from that kind's own content
  // and the kind label over it, linking to its filtered listing.
  const KIND_TILES: { kind: string; fa: string; en: string }[] = [
    { kind: 'game', fa: 'بازی', en: 'Games' },
    { kind: 'localization', fa: 'فارسی‌ساز', en: 'Persian localizations' },
    { kind: 'mod', fa: 'مود', en: 'Mods' },
    { kind: 'tool', fa: 'ابزار', en: 'Tools' }
  ];
  let kindTiles = $derived.by(() => {
    const pool = uniq([heroPool as any[], feedRows.flatMap((row: any) => asList(row?.items))]);
    return KIND_TILES.map((entry) => {
      const matches = pool.filter((card: any) => isKind(entry.kind)(card));
      const art = matches.find((card: any) => Boolean(card?.cover)) ?? null;
      const rows = kinds.filter((item: any) => item?.kind === entry.kind || (entry.kind === 'game' && item?.kind === 'featured'));
      const count = Math.max(
        rows.reduce((sum: number, item: any) => sum + Number(item?.count || 0), 0),
        matches.length
      );
      const label = locale === 'en'
        ? entry.en
        : (String(rows[0]?.label ?? '').trim() || entry.fa);
      return {
        kind: entry.kind,
        label,
        count,
        image: art ? String(art.cover) : '',
        href: `/downloads?kind=${entry.kind}`
      };
    });
  });

  // Special offers: paid items and the feed's own top picks first, otherwise the best rated.
  let dealsRow = $derived.by(() => {
    const direct = asList((feed as any)?.deals);
    const picks = asList((feed as any)?.top_picks);
    const fromRows = feedRows.find((row: any) => ['deals', 'top_picks', 'special'].includes(String(row?.key ?? '')));
    const paid = (heroPool as any[]).filter((card: any) => Boolean(card?.is_paid || Number(card?.price_toman || 0) > 0));
    const rated = [...(heroPool as any[])].sort((a: any, b: any) => Number(b?.rating_avg || 0) - Number(a?.rating_avg || 0));
    return uniq([direct, picks, asList(fromRows?.items), paid, rated]).slice(0, 12);
  });

  type BuiltRow = { key: string; title: string; eyebrow: string; more_href: string; items: any[]; overlay?: string };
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
      key: string; title: string; eyebrow: string; source: any[]; more: string; strict?: boolean; overlay?: string;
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
      // Never back-fill a row with cards already shown (hero or earlier row); each game
      // appears once on the page and a genre row needs three fresh cards.
      if (!fresh.length) return null;
      if (opts.strict && fresh.length < 3) return null;
      const picked: any[] = fresh.slice(0, 12);
      const signature = picked.map(cardKey).join('|');
      if (!signature || seenOrders.has(signature)) return null;
      seenOrders.add(signature);
      for (const card of picked) seenItems.add(cardKey(card));
      return { key, title, eyebrow: opts.eyebrow, more_href: opts.more, items: picked, overlay: opts.overlay ?? '' };
    };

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

    const recRows: (BuiltRow | null)[] = [];
    recRows.push(makeRow({
      key: 'for_you_games', title: txt.forYouGames, eyebrow: 'FOR YOU',
      source: firstList([rowItems('for_you_games'), sec('for_you_games')]),
      more: '/downloads?kind=game&sort=rating'
    }));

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
        strict: true,
        overlay: genre.label
      });
      if (!row) continue;
      recRows.push(row);
      genreCount += 1;
    }

    out.push(...gameRows, ...modsRows, ...recRows.filter((row): row is BuiltRow => Boolean(row)));
    return out;
  });

  // Kind collections: one collection per kind (a فارسی‌ساز collection and a مود collection),
  // built from the kind counts, with the same dark cover + big white word as their cards.
  type KindCollection = { kind: string; label: string; count: number; href: string; image: string };
  let kindCollections = $derived.by<KindCollection[]>(() => {
    const pool = uniq([
      ...feedRows.map((row: any) => asList(row?.items)),
      asList((feed as any)?.popular),
      asList((feed as any)?.newest),
      asList(sections.top_mods),
      asList(sections.localizations),
      pageRows.flatMap((row) => row.items)
    ]);
    const out: KindCollection[] = [];
    for (const kind of ['localization', 'mod']) {
      const row = kinds.find((item: any) => item?.kind === kind);
      const count = Number(row?.count || 0);
      if (!count) continue;
      const card = pool.find((item: any) => String(item?.kind ?? '') === kind);
      const art = card ? cardArt(card, locale) : null;
      out.push({
        kind,
        label: kindOverlayLabel(kind, locale),
        count,
        href: `/downloads?kind=${kind}`,
        image: art?.image ?? ''
      });
    }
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
  let hasAnything = $derived(pageRows.length > 0 || kindCollections.length > 0 || Boolean(featuredCard));
  let featuredHi = $derived.by(() => {
    const card: any = featuredCard;
    if (!card) return '';
    return [String(card.kind_label ?? ''), Number(card.rating_avg || 0) > 0 ? `${Number(card.rating_avg).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR', { maximumFractionDigits: 1 })} ★` : '', card.version ? `${locale === 'en' ? 'v' : 'نسخه '}${card.version}` : '']
      .filter(Boolean)
      .join(' · ');
  });
  let featuredLead = $derived<String>((featuredCard as any)?.summary || (featuredCard as any)?.description || txt.headLead);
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

<div class="page-wrap home-page store-page">
  <!-- store front: Steam-style hero (featured art behind the title and buttons) + search -->
  <section class="store-scene gd-steam-scene" aria-labelledby="store-title">
    <div class="store-scene-art" aria-hidden="true">
      {#if (featuredCard as any)?.cover}
        <img src={(featuredCard as any).cover} alt="" loading="eager" decoding="async" fetchpriority="high" />
      {/if}
      <span class="store-scene-fade"></span>
    </div>
    <div class="store-scene-copy">
      <span class="store-scene-eyebrow"><span class="gd-eyebrow-line"></span>{txt.headEyebrow}</span>
      <h1 id="store-title"><bdi dir="auto">{featuredCard ? displayTitle((featuredCard as any).title) : txt.headTitle}</bdi></h1>
      <p class="store-scene-lead">{featuredLead}</p>
      {#if featuredHi}<p class="store-scene-meta">{featuredHi}</p>{/if}
      <div class="store-scene-actions">
        {#if featuredCard}
          <a class="gd-btn gd-btn-accent" href={listingPath(featuredCard)}>{txt.sceneAction}</a>
        {/if}
        <a class="gd-btn gd-btn-line" href="/downloads">{txt.sceneAll}</a>
      </div>
      {#if heroStats.length}
        <ul class="store-stats">
          {#each heroStats as stat (stat.label)}
            <li><b>{fa(stat.value)}</b><span>{stat.label}</span></li>
          {/each}
        </ul>
      {/if}
    </div>
    <form class="store-search" role="search" method="GET" action="/downloads">
      <select name="kind" aria-label={txt.categoriesLabel}>
        <option value="">{locale === 'en' ? 'Everything' : 'همه'}</option>
        {#each kinds as item (item.kind)}
          <option value={String(item.kind)}>{item.label}</option>
        {/each}
      </select>
      <input type="search" name="q" maxlength="80" autocomplete="off"
             placeholder={txt.storeSearch} aria-label={txt.storeSearch} />
      <button class="store-search-btn" type="submit">{txt.storeSearchBtn}</button>
    </form>
  </section>

  {#if kindTiles.length}
    <section class="store-kinds" aria-label={txt.categoriesLabel}>
      {#each kindTiles as tile (tile.kind)}
        <a class="store-kind-tile" href={tile.href}>
          <span class="store-kind-art" aria-hidden="true">
            {#if tile.image}<img src={tile.image} alt="" loading="lazy" decoding="async" />{/if}
          </span>
          <span class="store-kind-shade" aria-hidden="true"></span>
          <span class="store-kind-label">
            <b dir="auto">{tile.label}</b>
            {#if tile.count > 0}<small>{fa(tile.count)}</small>{/if}
          </span>
        </a>
      {/each}
    </section>
  {/if}

  {#if genreChips.length}
    <nav class="home-chips store-shelves" aria-label={txt.genresLabel}>
      <div class="chip-row">
        <span class="eyebrow">{txt.genresLabel}</span>
        {#each genreChips as genre (genre.key)}
          <a class="chip" href={`/downloads?tag=${encodeURIComponent(genre.value)}`}>
            <bdi dir="auto">{genre.tag}</bdi>{#if genre.count}<small>{fa(genre.count)}</small>{/if}
          </a>
        {/each}
        <a class="chip" href="/tags">{txt.allTags}</a>
      </div>
    </nav>
  {/if}

  {#if toggleError}<p class="error" role="alert">{toggleError}</p>{/if}

  {#if dealsRow.length}
    <SteamRow id="rh-deals" eyebrow="DEALS" title={txt.dealsTitle}
      items={dealsRow} {saved} {signedIn} onToggle={toggleSaved}
      moreHref="/downloads?sort=rating" moreLabel={txt.pagesMore} {locale} />
  {/if}

  <RecentViews {saved} {signedIn} onToggle={toggleSaved} {locale} />

  {#if hasAnything}
    {#each pageRows as row, index (row.key || index)}
      <SteamRow id={`rh-${row.key || index}`} eyebrow={row.eyebrow} title={row.title}
        items={row.items} {saved} {signedIn} onToggle={toggleSaved}
        moreHref={row.more_href} moreLabel={txt.pagesMore} {locale} overlay={row.overlay ?? ''} />
    {/each}

    {#if kindCollections.length}
      <section class="home-collections" id="collections" aria-labelledby="collections-title">
        <header class="section-head">
          <div class="titles">
            <span class="eyebrow">COLLECTIONS</span>
            <h2 id="collections-title">{txt.collectionsTitle}</h2>
          </div>
        </header>
        <div class="collection-grid">
          {#each kindCollections as col (col.kind)}
            <a class="collection-card kind-collection" href={col.href}>
              <span class="collection-art">
                {#if col.image}
                  <img class="darkened" src={col.image} alt="" loading="lazy" decoding="async" />
                {/if}
                <span class="collection-label" dir="auto">{col.label}</span>
              </span>
              <span class="collection-count">{fa(col.count)} {locale === 'en' ? 'items' : 'مورد'}</span>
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
  .store-page{gap:18px}
  .home-chips{display:grid;gap:var(--s2)}
  .chip-row{display:flex;align-items:center;gap:var(--s1);flex-wrap:wrap}
  .chip-row .eyebrow{flex:none;margin-inline-end:var(--s1)}
  .home-collections{display:grid;gap:0}
  .collection-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:var(--s2)}
  .collection-card{display:grid;gap:6px;background:var(--surface-2);padding:8px;min-width:0;transition:background .15s ease;transform-origin:center}
  .collection-card:hover{background:var(--surface-3)}
  .collection-art{position:relative;display:block;aspect-ratio:16/9;overflow:hidden;background:var(--paper)}
  .collection-art img{width:100%;height:100%;object-fit:cover;display:block}
  .collection-art img.darkened{filter:brightness(.5)}
  .collection-label{position:absolute;inset:0;z-index:1;display:grid;place-items:center;padding:12px;text-align:center;background:linear-gradient(180deg,rgba(0,0,0,.25),rgba(0,0,0,.45));color:#fff;font-family:'Ritro Sorena',var(--face-display);font-weight:800;font-size:clamp(22px,2.4vw,34px);line-height:1.2;letter-spacing:0;text-shadow:0 1px 2px rgba(0,0,0,.6)}
  .collection-count{font-size:var(--fs-cap);color:var(--accent);font-weight:700}
  .home-note a{color:var(--accent)}
  .home-note p{max-width:var(--measure);font-size:var(--fs-cap);line-height:var(--lh-body)}
  @media (max-width:700px){
    .collection-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
    .collection-label{font-size:clamp(18px,5vw,26px)}
  }
</style>
