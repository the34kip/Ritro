<script lang="ts">
  /**
   * The homepage is the store front (owner 19:57): a Steam-store-style hero with featured
   * game artwork behind the title and buttons; a store search bar; then Steam-like kind
   * tiles for the four kinds; then the Steam store sections (owner 21:10):
   *   (a) featured big 2:3 carousel with arrows, pager dots and hover panel,
   *   (b) boxed shelf with three wide 16:9 tiles, arrows and dots,
   *   (c) a grid of 16:9 tiles with a «مشاهده همه» button,
   *   (d) «پرفروش‌ترین‌ها» chart with tabs, ranked rows and a preview panel,
   *   (e) «مرور بر اساس دسته‌بندی» cover tiles with a dark pill label,
   *   (g) «تازه‌ترین‌ها» with a month chip,
   *   (i) genre rows with 2–3 big 16:9 cards,
   * then the portrait 2:3 shelves, collections and the footer note.
   * No prices anywhere: games are free downloads, so tiles and rows carry the file size
   * (حجم), the kind and the download count, and buttons say «دانلود». Only mod covers
   * keep the big white «مود» word (owner 21:19 + 21:22); no genre overlay labels.
   */
  import RecentViews from '$lib/components/RecentViews.svelte';
  import SteamRow from '$lib/components/SteamRow.svelte';
  import Seo from '$lib/components/Seo.svelte';
  import StoreCarousel from '$lib/components/StoreCarousel.svelte';
  import StoreWideGrid from '$lib/components/StoreWideGrid.svelte';
  import StoreTopChart from '$lib/components/StoreTopChart.svelte';
  import StoreCategoryRow from '$lib/components/StoreCategoryRow.svelte';
  import CoverCollage from '$lib/components/CoverCollage.svelte';
  import StoreBigRow from '$lib/components/StoreBigRow.svelte';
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
  const coverList = (cards: any[], extra: any = null): string[] => {
    const out: string[] = [];
    for (const value of [...asList(extra), ...asList(cards).map((card: any) => {
      const aid = String(card?.steam_appid ?? card?.steam?.appid ?? '').replace(/\D/g, '');
      return aid ? `https://shared.steamstatic.com/store_item_assets/steam/apps/${aid}/library_600x900_2x.jpg` : card?.cover;
    })]) {
      const src = String(value ?? '').trim();
      if (src && !out.includes(src) && out.length < 12) out.push(src);
    }
    return out;
  };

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
    featuredTitle: 'Featured on Ritrohub',
    forYouTitle: 'For you',
    topSellersTitle: 'Top sellers',
    catTitle: 'Browse by category',
    newReleasesTitle: 'Top new releases',
    note: 'Persian localizations and mods live on Ritro\'s own server and download straight from here; games still open at their source site, and the maker and source stay on every listing.'
  } : {
    seoTitle: 'ریتروهاب | بازی، مود و فارسی‌ساز با لینک سایت منبع',
    seoDesc: 'بازی، مود و فارسی‌ساز محبوب و تازه با لینک سایت منبع، امتیاز ستاره، کتابخانه شخصی و دانلود مستقیم از سرور ریتروهاب.',
    listName: 'بازی‌ها، مودها و فارسی‌سازهای محبوب و تازه‌ی ریتروهاب',
    headEyebrow: 'فروشگاه ریتروهاب',
    headTitle: 'فروشگاه ریتروهاب',
    headLead: 'بازی، مود و فارسی‌ساز با لینک سایت منبع؛ قفسه‌ها رو ببین، ذخیره کن و دانلود کن.',
    storeSearch: 'جست‌وجو در بازی‌ها، مودها و فارسی‌سازها…',
    storeSearchBtn: 'جست‌وجو',
    sceneAction: 'مشاهده و دانلود',
    sceneAll: 'دیدن همهٔ دانلودها',
    dealsTitle: 'پیشنهادهای ویژه',
    picksTitle: 'انتخاب‌های برجسته',
    categoriesLabel: 'دسته‌بندی‌ها',
    genresLabel: 'ژانرها',
    allTags: 'همه‌ی برچسب‌ها',
    newestGames: 'تازه‌ترین بازی‌ها',
    popularGames: 'محبوب‌ترین بازی‌ها',
    gamesTitle: 'بازی‌ها',
    modsTitle: 'مودها',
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
    allDownloads: 'همهٔ دانلودها',
    featuredTitle: 'ویژه‌های ریتروهاب',
    forYouTitle: 'برای تو',
    topSellersTitle: 'پرفروش‌ترین‌ها',
    catTitle: 'مرور بر اساس دسته‌بندی',
    newReleasesTitle: 'تازه‌ترین‌ها',
    note: 'فارسی‌سازها و مودها روی سرور خود ریتروهاب هستن و مستقیم از همین‌جا دانلود می‌شن؛ بازی‌ها هنوز دانلودشون تو سایت منبع باز می‌شه و اسم سازنده و منبع هم روی هر مطلب می‌مونه.'
  });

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
      const covers = coverList(matches, rows.flatMap((item: any) => asList(item?.covers)));
      const count = Math.max(
        rows.reduce((sum: number, item: any) => sum + Number(item?.count || 0), 0),
        matches.length
      );
      const KIND_FA: Record<string, string> = { game: 'بازی', featured: 'بازی', localization: 'فارسی‌ساز', mod: 'مود', tool: 'ابزار' };
      const label = locale === 'en'
        ? entry.en
        : (KIND_FA[entry.kind] ?? String(rows[0]?.label ?? '').trim() ?? entry.fa);
      return {
        kind: entry.kind,
        label,
        count,
        image: covers[0] ?? (art ? String(art.cover) : ''),
        covers,
        href: `/downloads?kind=${entry.kind}`
      };
    });
  });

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
      const reserved = new Set(
        [txt.featuredTitle, txt.shelfDealsTitle, txt.dealsTitle, txt.forYouTitle, txt.topSellersTitle,
         txt.catTitle, txt.newReleasesTitle, txt.collectionsTitle]
          .map((value) => String(value ?? '').replace(/\s+/g, ' ').trim().toLowerCase())
          .filter(Boolean)
      );
      if (reserved.has(titleFold)) return null;
      if (out.some((row) => row.title.replace(/\s+/g, ' ').trim().toLowerCase() === titleFold)) return null;
      const list = asList(opts.source).slice(0, 12);
      if (!list.length) return null;
      const fresh = list.filter((card) => {
        const k = cardKey(card);
        return k && !seenItems.has(k);
      });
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
        overlay: ''
      });
      if (!row) continue;
      recRows.push(row);
      genreCount += 1;
    }

    out.push(...gameRows, ...modsRows, ...recRows.filter((row): row is BuiltRow => Boolean(row)));
    return out;
  });

  // Regular portrait shelves (everything that is not a genre row)
  let regularRows = $derived(pageRows.filter((row) => !row.key.startsWith('genre_')).slice(0, 8));
  // Genre rows drawn as big 16:9 cards (2–3 per row)
  let genreBigRows = $derived(pageRows.filter((row) => row.key.startsWith('genre_')).slice(0, 4));

  // (a) Featured big 2:3 carousel: top picks, most popular, newest and row heads with art.
  let featuredCarousel = $derived(
    uniq([
      asList((feed as any)?.top_picks),
      popularCards,
      newestCards,
      feedRows.flatMap((row: any) => asList(row?.items))
    ]).filter((card: any) => Boolean(card?.cover)).slice(0, 9)
  );
  // (b) Boxed shelf: the picks (3 wide tiles a page)
  // (c) Wide tiles grid
  let forYouCards = $derived.by(() => {
    const rowByKey = new Map<string, any>();
    for (const row of feedRows) if (row?.key) rowByKey.set(String(row.key), row);
    const rowItems = (key: string) => asList(rowByKey.get(key)?.items);
    return uniq([
      rowItems('for_you_games'),
      rowItems('for_you_mods'),
      asList(sections.for_you_games),
      asList(sections.for_you_mods),
      popularCards.slice(2),
      newestCards
    ]).filter((card: any) => Boolean(card?.cover)).slice(0, 8);
  });
  // (d) Top-sellers chart pool: top sellers first, then popular, top games/mods/localizations/tools
  let chartPool = $derived.by(() => {
    const rowByKey = new Map<string, any>();
    for (const row of feedRows) if (row?.key) rowByKey.set(String(row.key), row);
    const rowItems = (key: string) => asList(rowByKey.get(key)?.items);
    const pool = uniq([
      rowItems('steam_top_sellers'),
      rowItems('steam_popular'),
      popularCards,
      rowItems('top_games'),
      rowItems('top_mods'),
      rowItems('localizations'),
      rowItems('tools')
    ]).filter((card: any) => Boolean(card?.slug));
    return pool.sort((a: any, b: any) => {
      const sa = Number(a.download_count || 0) * 2 + Number(a.view_count || 0);
      const sb = Number(b.download_count || 0) * 2 + Number(b.view_count || 0);
      return sb - sa;
    }).slice(0, 40);
  });
  // (g) Top new releases with the current month chip
  let newestBig = $derived(
    uniq([newestCards, asList(sections.new_items_row)]).filter((card: any) => Boolean(card?.cover)).slice(0, 6)
  );
  let monthChip = $derived.by(() => {
    try {
      return new Date().toLocaleDateString(locale === 'en' ? 'en-US' : 'fa-IR', { month: 'long', year: 'numeric' });
    } catch { return ''; }
  });
  // (e) Browse by category: genres with a cover from the first game of that genre
  let categories = $derived.by(() => {
    const out: { label: string; count: number; image: string; covers: string[]; href: string }[] = [];
    const seen = new Set<string>();
    const indexByKey = new Map<string, number>();
    for (const row of rawGenreRows) {
      const items = asList(row?.items);
      if (!items.length) continue;
      const rawLabel = String(row?.title ?? '').replace(/^بازی\s*[‌]?\s*های\s*/u, '').trim();
      const info = genreInfo(rawLabel || (items[0]?.tags ? asList(items[0]?.tags)[0] : ''));
      const label = info ? info.label : rawLabel;
      const key = (info?.key ?? label).toLowerCase();
      if (!label || seen.has(key)) continue;
      seen.add(key);
      indexByKey.set(key, out.length);
      const covers = coverList(items, row?.covers);
      out.push({
        label,
        count: items.length,
        image: covers[0] ?? '',
        covers,
        href: String(row?.more_href ?? `/downloads?kind=game&tag=${encodeURIComponent(label)}`)
      });
    }
    for (const g of genreChips) {
      // Canonical genre key + Persian label: Action/اکشن and Indie/ایندی never show twice.
      const info = genreInfo(g.tag) ?? genreInfo(g.value);
      if (!info) continue;
      const existing = indexByKey.get(info.key);
      const matched = (heroPool as any[]).filter((c: any) =>
        asList(c?.tags).some((t: any) => (genreInfo(t)?.key ?? String(t).toLowerCase()) === info.key)
      );
      const covers = coverList(matched);
      if (existing !== undefined) {
        out[existing].count = Math.max(out[existing].count, Number(g.count || 0));
        if (!out[existing].covers.length && covers.length) {
          out[existing].covers = covers;
          out[existing].image = covers[0] ?? '';
        }
        continue;
      }
      indexByKey.set(info.key, out.length);
      out.push({
        label: info.label,
        count: Number(g.count || 0),
        image: covers[0] ?? '',
        covers,
        href: `/downloads?tag=${encodeURIComponent(g.value ?? info.label)}`
      });
    }
    return out.slice(0, 12);
  });

  type KindCollection = { kind: string; label: string; count: number; href: string; image: string; covers: string[] };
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
      const kindCards = pool.filter((item: any) => String(item?.kind ?? '') === kind);
      const card = kindCards[0] ?? null;
      const art = card ? cardArt(card, locale) : null;
      const covers = coverList(kindCards, asList(row?.covers));
      out.push({
        kind,
        label: kind === 'mod' ? kindOverlayLabel('mod', locale) : (locale === 'en' ? 'Persian localizations' : 'فارسی‌ساز'),
        count,
        href: `/downloads?kind=${kind}`,
        image: covers[0] ?? art?.image ?? '',
        covers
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
  const STEAM_IMG = 'https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main';
  let featuredKey = $derived(featuredCard ? cardKey(featuredCard) : '');
  let featuredAppid = $derived(String((featuredCard as any)?.steam_appid ?? (featuredCard as any)?.steam?.appid ?? '').replace(/\D/g, ''));
  let heroArtCandidates = $derived.by(() => {
    const out: string[] = [];
    if (featuredAppid) out.push(`https://shared.steamstatic.com/store_item_assets/steam/apps/${featuredAppid}/library_hero_2x.jpg`);
    if (featuredAppid) out.push(`https://shared.steamstatic.com/store_item_assets/steam/apps/${featuredAppid}/library_capsule_2x.jpg`);
    if ((featuredCard as any)?.cover) out.push(String((featuredCard as any).cover));
    return out;
  });
  let heroArtIdx = $state(0);
  let heroArt = $derived(heroArtCandidates[heroArtIdx] || '');
  let heroLogoCandidates = $derived(featuredAppid ? [`https://shared.steamstatic.com/store_item_assets/steam/apps/${featuredAppid}/logo.png`, `https://shared.steamstatic.com/store_item_assets/steam/apps/${featuredAppid}/logo.png`] : []);
  let heroLogoIdx = $state(0);
  let heroLogo = $derived(heroLogoCandidates[heroLogoIdx] || '');
  // Share card art: the featured game's 2:3 Steam cover on jsDelivr (absolute).
  let homeOgImage = $derived.by(() => {
    const card: any = featuredCard;
    const aid = String(card?.steam_appid ?? '').replace(/\D/g, '');
    if (aid) return `https://shared.steamstatic.com/store_item_assets/steam/apps/${aid}/library_600x900_2x.jpg`;
    const cover = String(card?.cover || '');
    return /^https:\/\//.test(cover) ? cover : '';
  });
  let homeOgSize = $derived(homeOgImage ? { width: 600, height: 900 } : null);
  let lastHeroKey = '';
  $effect(() => {
    if (lastHeroKey === featuredKey) return;
    lastHeroKey = featuredKey;
    heroArtIdx = 0;
    heroLogoIdx = 0;
  });
</script>

<Seo
  title={txt.seoTitle}
  description={txt.seoDesc}
  path="/"
  image={homeOgImage}
  imageSize={homeOgSize}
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
  <section class="store-scene gd-steam-scene" aria-labelledby="store-title">
    <div class="store-scene-art" aria-hidden="true">
      {#if heroArt}
        <img src={heroArt} alt="" loading="eager" decoding="async" fetchpriority="high"
             onerror={() => { if (heroArtIdx < heroArtCandidates.length - 1) heroArtIdx += 1; }} />
      {/if}
      <span class="store-scene-fade"></span>
    </div>
    <div class="store-scene-copy">
      <span class="store-scene-eyebrow"><span class="gd-eyebrow-line"></span>{txt.headEyebrow}</span>
      <h1 id="store-title">
        {#if heroLogo}
          <img class="store-scene-logo" src={heroLogo} alt={featuredCard ? displayTitle((featuredCard as any).title) : txt.headTitle}
               onerror={() => (heroLogoIdx += 1)} />
        {:else}
          <bdi dir="auto">{featuredCard ? displayTitle((featuredCard as any).title) : txt.headTitle}</bdi>
        {/if}
      </h1>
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
            <CoverCollage covers={tile.covers} seed={`kind:${tile.kind}`} cols={6} rows={3} />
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

  {#if featuredCarousel.length}
    <StoreCarousel items={featuredCarousel} title={txt.featuredTitle} eyebrow="FEATURED"
      moreHref="/downloads?sort=popular" moreLabel={txt.pagesMore} {locale} />
  {/if}

  {#if forYouCards.length}
    <StoreWideGrid title={txt.forYouTitle} eyebrow="FOR YOU" items={forYouCards}
      moreHref="/downloads?sort=popular" moreLabel={txt.pagesMore} {locale} limit={8} />
  {/if}

  {#if chartPool.length}
    <StoreTopChart items={chartPool} title={txt.topSellersTitle} eyebrow="TOP SELLERS" {locale} />
  {/if}

  {#if categories.length}
    <StoreCategoryRow items={categories} title={txt.catTitle} eyebrow="CATEGORIES" {locale} />
  {/if}

  {#if newestBig.length}
    <StoreBigRow id="rh-new-releases" title={txt.newReleasesTitle} eyebrow="NEW RELEASES"
      chip={monthChip} items={newestBig} moreHref="/downloads?sort=newest"
      moreLabel={txt.pagesMore} {locale} limit={3} />
  {/if}

  <RecentViews {saved} {signedIn} onToggle={toggleSaved} {locale} />

  {#if hasAnything}
    {#each regularRows as row, index (row.key || index)}
      <SteamRow id={`rh-${row.key || index}`} eyebrow={row.eyebrow} title={row.title}
        items={row.items} {saved} {signedIn} onToggle={toggleSaved}
        moreHref={row.more_href} moreLabel={txt.pagesMore} {locale} overlay="" />
    {/each}

    {#each genreBigRows as row, index (row.key)}
      <StoreBigRow id={`rh-genre-${index}`} title={row.title} eyebrow={row.eyebrow}
        items={row.items} moreHref={row.more_href} moreLabel={txt.pagesMore} {locale} limit={3} />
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
                <CoverCollage covers={col.covers} seed={`collection:${col.kind}`} cols={6} rows={3} />
                {#if col.kind === 'mod'}
                  <span class="collection-label" dir="auto">{col.label}</span>
                {:else}
                  <span class="collection-tag" dir="auto">{col.label}</span>
                {/if}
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
  .store-scene-logo{display:block;max-height:92px;width:auto;max-width:min(440px,74vw);object-fit:contain;object-position:right center}
  .store-page{gap:18px}
  .home-chips{display:grid;gap:var(--s2)}
  .chip-row{display:flex;align-items:center;gap:var(--s1);flex-wrap:wrap}
  .chip-row .eyebrow{flex:none;margin-inline-end:var(--s1)}
  .home-collections{display:grid;gap:0}
  .collection-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:16px}
  .collection-card{display:grid;gap:6px;background:var(--surface-2);padding:8px;min-width:0;transition:background .15s ease;transform-origin:center}
  .collection-card:hover{background:var(--surface-3)}
  .collection-art{position:relative;display:block;aspect-ratio:16/9;overflow:hidden;background:var(--paper)}
  .collection-art img{width:100%;height:100%;object-fit:cover;display:block}
  .collection-art img.darkened{filter:brightness(.5)}
  .collection-label{position:absolute;inset:0;z-index:1;display:grid;place-items:center;padding:12px;text-align:center;background:linear-gradient(180deg,rgba(0,0,0,.25),rgba(0,0,0,.45));color:#fff;font-family:var(--face-title);font-weight:800;font-size:clamp(22px,2.4vw,34px);line-height:1.2;letter-spacing:0;text-shadow:0 1px 2px rgba(0,0,0,.6)}
  .collection-tag{position:absolute;z-index:1;inset-inline-start:8px;bottom:8px;padding:3px 8px;background:rgba(0,0,0,.82);border:1px solid var(--gd-line-2);color:#fff;font-size:12px;line-height:1.6}
  .collection-count{font-size:var(--fs-cap);color:var(--accent);font-weight:700}
  .home-note a{color:var(--accent)}
  .home-note p{max-width:var(--measure);font-size:var(--fs-cap);line-height:var(--lh-body)}
  @media (max-width:700px){
    .collection-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
    .collection-label{font-size:clamp(18px,5vw,26px)}
  }
</style>
