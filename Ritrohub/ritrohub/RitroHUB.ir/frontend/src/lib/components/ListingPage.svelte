<script lang="ts">
  /**
   * /downloads/[slug] — one listing.
   *
   * The head of the page mirrors the card (`ListingTile.svelte`) so a visitor recognises the
   * same object: cover, the title in the display face, the publisher in caps under it, the
   * version the publisher typed, the star with its numeric average, the bookmark, one Persian
   * line and the small «From <source>» line. Nothing is copied from the mock literally; the
   * blocks are laid out for a Persian RTL read and the rest of the page (gallery, body,
   * requirements, companies, links, tags, related, comments) is as it was.
   *
   * Downloads are direct: every part links to the stored address itself, and the press is
   * counted on the side with a beacon. «اخبار و تغییرات» is the listing's patch feed,
   * Steam-style: dates on the side, version + headline, plain text with its line breaks.
   */
  import { onMount } from 'svelte';
  import { api, ApiError, type PatchEntry } from '$lib/api';
  import { ChevronDown } from 'lucide-svelte';
  import { abs } from '$lib/seo';
  import { listingPath as pathOf, memberPath, shareImagePath, telegramShareUrl, updatesPath } from '$lib/urls';
  import Seo from '$lib/components/Seo.svelte';
  import {
    ROBOTS_NOINDEX,
    breadcrumbLd,
    listingFaqLd,
    listingHeadDescription,
    listingHeadTitle,
    listingHowToLd,
    listingKeywords,
    listingLd,
    patchListLd,
    plainText
  } from '$lib/seo';
  import { faDate } from '$lib/dates';
  import { achIcon, achLabel, type AchItem } from '$lib/ach';
  import StarRating from '$lib/components/StarRating.svelte';
  import { ratingLabel } from '$lib/rating';
  import CommentStar from '$lib/components/CommentStar.svelte';
  import RoleStar from '$lib/components/RoleStar.svelte';
  import ProBadge from '$lib/components/ProBadge.svelte';
  import SaveButton from '$lib/components/SaveButton.svelte';
  import PortraitTile from '$lib/components/PortraitTile.svelte';
  import GameTag from '$lib/components/GameTag.svelte';
  import ReportBrokenLink from '$lib/components/ReportBrokenLink.svelte';
  import Switch from '$lib/components/Switch.svelte';
  import { countDownload, requestDownload, DownloadRequestError } from '$lib/tracking';
  import DownloadSoon from '$lib/components/DownloadSoon.svelte';
  import { initialFor, toneFor } from '$lib/placeholders';
  import { adultBlurred, adultClickReveal, revealAdult } from '$lib/adult.svelte';
  import { openVideoLabel, type ResolvedVideo } from '$lib/video';

  let { data } = $props();
  let listing = $derived(data.listing);
  // Release 105 fix: the real view count, refreshed by the POST the page fires on open.
  let viewCount = $state<number | null>(null);
  let shownViews = $derived(viewCount ?? Number(listing?.view_count ?? 0));
  // One count request per opened listing, also when moving between related listings on
  // the same route (onMount would only fire once); the API ignores hover preloads and
  // de-dupes per visitor per Tehran day.
  let viewPingedFor = 0;
  $effect(() => {
    const listingId = Number(listing?.id);
    if (!Number.isInteger(listingId) || listingId < 1) return;
    if (viewPingedFor === listingId) return;
    viewPingedFor = listingId;
    viewCount = Number(listing?.view_count ?? 0);
    api<{ counted?: boolean; view_count?: number }>(`/api/listings/${listingId}/view`, { method: 'POST' })
      .then((result) => {
        if (result && typeof result.view_count === 'number') viewCount = result.view_count;
      })
      .catch(() => { /* counting never disturbs the page */ });
  });
  // Release 79: the quiet Steam facts block (null when the listing has no Steam App ID).
  let steam = $derived<any>(listing?.steam ?? (data as any)?.steam ?? null);
  let steamStoreUrl = $derived<string>(String(steam?.store_url || (steam?.appid ? `https://store.steampowered.com/app/${steam.appid}/` : '')).trim());
  // Release 108: achievement definitions for the game (AWNext field shape), fetched
  // from our own API which proxies the icons - no Steam CDN link in the page.
  type GameAchDef = { name: string; displayName: string; description: string; hidden: boolean; icon: string; icongray: string };
  let gameAch = $state<GameAchDef[]>([]);
  let gameAchLoadedFor = '';
  let showAllAch = $state(false);
  let achIconFailed = $state<Record<string, boolean>>({});
  let shownAch = $derived(showAllAch ? gameAch : gameAch.slice(0, 8));
  $effect(() => {
    const appid = String((listing as any)?.steam_appid ?? (steam as any)?.appid ?? (steam as any)?.app_id ?? '').replace(/\D/g, '');
    if (!appid || gameAchLoadedFor === appid) return;
    gameAchLoadedFor = appid;
    fetch(`/api/achievements/game/${appid}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => { if (data && Array.isArray(data.achievements)) gameAch = data.achievements; })
      .catch(() => {});
  });
  const joinNames = (value: any): string => Array.isArray(value) ? value.filter((v) => String(v ?? '').trim()).join('، ') : '';
  let locale = $derived(data.locale === 'en' ? 'en' : 'fa');
  // Release 78: the Pro-only look of this listing (hide brand mark, accent/background
  // colour, background image). Empty means the page renders exactly as before.
  let proAppearance = $derived<any>(
    listing?.pro_appearance && typeof listing.pro_appearance === 'object' ? listing.pro_appearance : {}
  );
  let hideBrand = $derived(Boolean(proAppearance.hide_logo));
  // Release 104: the Pro look keeps only its background image with a dark cover; the
  // accent is always the site's own accent, never a per-page colour.
  let proAccent = '';
  let proBackground = '';
  let proBackgroundImage = $derived.by(() => {
    const text = String(proAppearance.background_image ?? '').trim();
    if (!text || /[\s"'()<>\\]/.test(text)) return '';
    if (text.startsWith('/data/') || text.startsWith('/assets/') || /^https?:\/\//i.test(text)) return text;
    return '';
  });
  let proHasLook = $derived(Boolean(proBackgroundImage));
  let proStyle = '';
  $effect(() => {
    if (typeof document === 'undefined') return;
    document.documentElement.classList.toggle('pro-hide-brand', hideBrand);
    return () => document.documentElement.classList.remove('pro-hide-brand');
  });
  // Editions and DLCs («نسخه ها و DLCها»): one listing may offer several builds, each with
  // its own parts and archive password. Choosing one changes what the download block draws;
  // the page itself never reloads, and ?platform=pc or #edition-<id> chooses one on arrival.
  let editions = $derived<any[]>(listing.editions ?? []);
  // Every client/platform logo of this listing, and which platforms actually have an edition.
  let clients = $derived<any[]>((listing.clients ?? []).filter((row: any) => (row.name ?? '').trim()));
  let platformsWithEditions = $derived<string[]>((listing.platforms ?? []).map((value: any) => String(value)));
  // The registry sources of this listing; a listing saved before the registry keeps its own
  // single stored source, so both shapes read here.
  let sources = $derived.by<any[]>(() => {
    const rows = (listing.sources ?? []).filter((row: any) => (row.name ?? '').trim());
    if (rows.length) return rows;
    return listing.source_site_name
      ? [{ id: 0, name: listing.source_site_name, url: listing.source_site_url, logo: listing.source_site_logo }]
      : [];
  });
  // Release 117: a paid listing (a فارسی ساز sold on its source site) keeps its page, shows
  // a «پولی — N تومان» badge and sends every buy button to the source product page.
  let isPaid = $derived(Boolean(listing?.is_paid || Number(listing?.price_toman || 0) > 0));
  let priceLabel = $derived(Number(listing?.price_toman || 0).toLocaleString('en-US'));
  let buyUrl = $derived(String(listing?.buy_url || listing?.source_site_url || (listing?.download_parts?.[0]?.url) || '').trim());
  let buySourceName = $derived(String((sources[0] as any)?.name || listing?.source_site_name || 'سایت منبع').trim());
  // release33: the editions list is an accordion — one row per build (a platform plus its
  // crack: PC · GOG, PC · FitGirl, Android, Linux …), and pressing a row opens that build's
  // numbered parts underneath it in place. Only the open build's parts are ever drawn.
  // activeEditionId: null = nobody has chosen yet (the default build opens), -1 = every row
  // is closed, any other number = that build is the open one.
  const EDITIONS_CLOSED = -1;
  let activeEditionId = $state<number | null>(null);
  let defaultEdition = $derived<any | null>(editions.find((row: any) => row.is_default && row.kind === 'edition')
    ?? editions.find((row: any) => row.kind === 'edition') ?? editions[0] ?? null);
  // The build whose parts are open right now (null when every row is closed).
  let openEdition = $derived.by<any | null>(() => {
    if (!editions.length || activeEditionId === EDITIONS_CLOSED) return null;
    const chosen = activeEditionId == null ? null : editions.find((row: any) => row.id === activeEditionId);
    return chosen ?? defaultEdition;
  });
  // The build the rest of the page talks about (the platform logos, the sticky phone bar):
  // the open one, or the default while every row is closed.
  let activeEdition = $derived<any | null>(openEdition ?? defaultEdition);
  /** One build's own parts. A listing whose links live only on the listing itself keeps them
   *  on its default build, so an old row never claims «لینک دانلود ثبت نشده». */
  function editionParts(edition: any): any[] {
    const own = edition?.download_parts ?? [];
    if (own.length) return own;
    if (edition && defaultEdition && edition.id === defaultEdition.id) return listing.download_parts ?? [];
    return [];
  }
  // What «کپی همهٔ لینک ها» copies: the open build's own parts, never another build's.
  let copyParts = $derived<any[]>(editions.length ? editionParts(openEdition) : (listing.download_parts ?? []));
  // Downloads grouped per crack/edition name (FitGirl, ElAmigos, DODI, RUNE ...): each crack
  // its own section with part count and total size, and the raw link hidden behind copy.
  const CRACK_RE = /(fitgirl|elamigos|dodi|rune|codex|plaza|skidrow|reloaded|flt|tenoke|razor1911|goldberg|online-fix|empress|hoodlum|steam\s*backup|بکاپ\s*استیم)/i;
  function crackGroupName(part: any): string {
    const explicit = String(part?.crack ?? part?.edition_name ?? part?.group ?? '').trim();
    if (explicit) return explicit;
    const label = String(part?.label ?? '');
    const m = label.match(CRACK_RE);
    return m ? m[0].replace(/\s+/g, ' ').replace(/^./, (c) => c.toUpperCase()) : '';
  }
  function sizeMb(text: any): number {
    const m = String(text ?? '').match(/([0-9]+(?:[.,][0-9]+)?)\s*(gb|gig|mb|mega|kb|k)/i);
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
  });
  // Every part of every build of this listing, for the accordion's own count line.
  let totalParts = $derived(editions.reduce((sum: number, row: any) => sum + ((row.download_parts ?? []).length), 0));
  // The parts the download block draws: the chosen edition's own, and only its own. When
  // the chosen edition has no parts yet, the listing's own default parts stand in; a
  // listing whose links live only inside its editions still falls back to the first
  // edition that has parts, so it never claims «لینک دانلود ثبت نشده».
  let parts = $derived<any[]>(
    activeEdition && (activeEdition.download_parts ?? []).length
      ? activeEdition.download_parts
      : (listing.download_parts ?? []).length
        ? listing.download_parts
        : (editions.find((row: any) => (row.download_parts ?? []).length)?.download_parts ?? [])
  );
  let archivePassword = $derived<String>(String(openEdition?.archive_password || activeEdition?.archive_password || listing.archive_password || ''));
  let tagLinks = $derived<{ name: string; slug: string }[]>(listing.tag_links ?? []);
  let pendingTags = $derived<string[]>(listing.tags_pending ?? []);
  let allImages = $derived<string[]>(listing.images ?? []);
  // Release 123: game page hero uses Steam's library_hero (ritro-images heroes/steam/<appid>.webp)
  // and the game logo when it exists; falls back to any library_hero in the listing images,
  // then to the cover. The title text shows whenever no logo loads.
  const RITRO_IMG = 'https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main';
  let steamAppid = $derived(String((listing as any)?.steam_appid ?? (steam as any)?.appid ?? (steam as any)?.app_id ?? '').replace(/\D/g, ''));
  let listingHero = $derived(allImages.find((src) => /library[_-]?hero/i.test(String(src))) || '');
  let heroCandidates = $derived.by(() => {
    const out: string[] = [];
    const add = (src: string) => { if (src && !out.includes(src)) out.push(src); };
    // The jsDelivr mirror (filled by the steamart sync) is first: Steam's own
    // shared.steamstatic hosts are blocked or missing from Iran. Listing images that
    // still point at steamstatic come only as a last resort.
    if (steamAppid) add(`${RITRO_IMG}/heroes/steam/${steamAppid}.webp`);
    if (listingHero) add(listingHero);
    for (const src of allImages) if (src && !/steamstatic\.com/i.test(String(src))) add(String(src));
    if (listing?.cover) add(String(listing.cover));
    return out;
  });
  let heroIdx = $state(0);
  let heroSrc = $derived(heroCandidates[heroIdx] || listing?.cover || '');
  let logoCandidates = $derived.by(() => {
    const out: string[] = [];
    if (steamAppid) {
      out.push(`${RITRO_IMG}/logos/steam/${steamAppid}.webp`);
      out.push(`${RITRO_IMG}/logos/steam/${steamAppid}.png`);
    }
    const fromListing = allImages.find((src) => /(^|\/)logo\.(png|webp)(\?|$)/i.test(String(src)) && !/steamstatic\.com/i.test(String(src)));
    if (fromListing) out.push(String(fromListing));
    return Array.from(new Set(out));
  });
  let logoIdx = $state(0);
  let logoShown = $state(false);
  // True once every logo candidate failed to load: the text title then stands in as before.
  let logoFailed = $state(false);
  let logoSrc = $derived(logoFailed ? '' : (logoCandidates[logoIdx] || ''));
  let heroListingId = $state(0);
  $effect(() => {
    const id = Number(listing?.id ?? 0);
    if (id === heroListingId) return;
    heroListingId = id;
    heroIdx = 0;
    logoIdx = 0;
    logoShown = false;
    logoFailed = false;
    deadGallery = {};
    activeImage = 0;
  });
  function nextHero() { if (heroIdx < heroCandidates.length - 1) heroIdx += 1; }
  function nextLogo() {
    logoShown = false;
    if (logoIdx < logoCandidates.length - 1) logoIdx += 1;
    else logoFailed = true;
  }
  let heroKindLabel = $derived.by(() => {
    const kind = String(listing?.kind ?? '');
    if (kind === 'mod') return locale === 'en' ? 'Mod' : 'مود';
    if (kind === 'localization') return locale === 'en' ? 'Persian localization' : 'فارسی ساز';
    return '';
  });
  // The cover is its own slot; the gallery shows the rest (no duplicate first image).
  // Gallery order: Steam screenshots (gallery/steam/<appid>-N.webp) first, sorted -1..-N so
  // the full-quality 1920x1080 first shot leads; artwork (hero, logo, cover crops) never
  // shows up as a gallery shot; other uploads follow in their stored order.
  // URLS that failed to load are dropped so a dead CDN file never leaves a black frame.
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
      if (steamAppid && /steamstatic\.com/i.test(src)) continue;
      if (/\/(?:heroes|logos|covers)\/steam\//i.test(src) || /library[_-]?hero/i.test(src) || /(^|\/)logo\.(png|webp)(\?|$)/i.test(src)) continue;
      add(src);
    }
    return out.slice(0, 8);
  });
  let video = $derived<ResolvedVideo | null>(listing.video_embed
    ? { url: listing.video_url ?? '', provider: listing.video_provider === 'aparat' ? 'aparat' : 'youtube',
        providerLabel: listing.video_provider_label ?? '', embed: listing.video_embed,
        videoId: '' } as ResolvedVideo
    : null);
  function openVideoTab() {
    galleryTab = 'video';
    videoMounted = true;
  }
  // The gallery shows one image large; the strip under it switches which one.
  let activeImage = $state(0);
  // The listing's video, as the server resolved it (provider + embed). It is shown in the
  // gallery area behind a «ویدیو» tab; images stay the default so the page paints light,
  // and the iframe is only mounted after the click (no cookie, no request before it).
  let galleryTab = $state<'images' | 'video'>('images');
  let galleryCurrent = $derived(gallery[Math.min(activeImage, gallery.length - 1)] ?? '');
  let videoMounted = $state(false);
  let companies = $derived<any[]>(listing.companies ?? []);
  let relatedMods = $derived(data.related_mods ?? []);
  let relatedGames = $derived(data.related_games ?? []);
  let similarListings = $derived<any[]>(data.similar ?? listing.similar ?? []);
  // The game this mod/فارسی ساز/ابزار is for (API: related_game), and on a game page the
  // mods attached to it (API: mods: name, version, one line, link).
  let relatedGame = $derived(data.related_game ?? listing.related_game ?? null);
  let gameMods = $derived<any[]>(data.mods ?? []);
  // Release 107: related mods and games as the homepage's vertical 2:3 tiles in one row.
  const KIND_FA: Record<string, string> = {
    game: 'بازی', mod: 'مود', localization: 'فارسی ساز', tool: 'ابزار', featured: 'پیشنهادی'
  };
  let relatedRows = $derived<any[]>([
    ...gameMods.map((mod: any) => ({
      id: mod.id, title: mod.title, url: mod.url, slug: mod.slug ?? '',
      version: mod.version ?? '', summary: mod.summary ?? '', kind: 'mod', kind_label: 'مود'
    })),
    ...relatedMods,
    ...relatedGames
  ].map((item: any) => ({
    ...item,
    kind_label: String(item.kind_label ?? '').trim() || KIND_FA[item.kind] || item.kind || ''
  })).slice(0, 6));
  let copyNote = $state('');
  // Release 77: hosted downloads (under /data/downloads) go through the backend request
  // endpoint; a signed-out click shows the sign-in prompt, a not-ready file shows the calm
  // placeholder panel instead of an error.
  let downloadBusyKey = $state('');
  let downloadPrompt = $state('');
  let downloadError = $state('');
  let downloadSoon = $state(false);
  let ownHosted = $derived(['mod', 'localization', 'tool'].includes(String(listing.kind ?? '')));
  let comments = $state<any[]>([]);
  let commentsLoading = $state(true);
  let commentsError = $state('');
  // The thread's own count, refreshed with the thread (a sweep can remove a comment).
  let commentCount = $state(Number(data.comments_count ?? 0));
  let openReplies = $state<Record<number, boolean>>({});
  let replyTo = $state<number | null>(null);
  let replyBody = $state('');
  let commentBody = $state('');
  // «فقط برای یک نفر» (R1-lite23): any signed-in account may write a comment that exactly
  // one other account can read. The username is checked on the server by exact match while
  // it is typed, so a misspelling is answered before the comment is ever sent.
  let privateMode = $state(false);
  let privateUsername = $state('');
  let targetState = $state<'idle' | 'checking' | 'found' | 'missing' | 'error'>('idle');
  let targetName = $state('');
  let lookupTimer: ReturnType<typeof setTimeout> | null = null;
  let signedIn = $derived(Boolean(data.currentUser));
  let commentMuted = $derived(Boolean(data.currentUser?.comment_muted));
  // Pinning is content-admin work; the API asks the same question again on the server.
  let staff = $derived(['content_admin', 'admin', 'owner'].includes(String(data.currentUser?.role ?? '')));
  // Pinned comments sit in their own quiet block above the thread, out of the normal flow.
  let pinnedComments = $derived(comments.filter((row: any) => row.pinned));
  let flowComments = $derived(comments.filter((row: any) => !row.pinned));
  // The server now accepts any non-empty text up to 300 words; there is no minimum.
  const WORD_MAX = 300;
  const WORD_PATTERN = /[0-9A-Za-z\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]/;
  function countWords(text: string): number {
    const plain = String(text || '').replace(/\u200c/g, '');
    return plain.split(/\s+/).filter((token) => token && WORD_PATTERN.test(token)).length;
  }
  let commentWords = $derived(countWords(commentBody));
  let replyWords = $derived(countWords(replyBody));
  const wordsOk = (value: number) => value <= WORD_MAX;
  const wordReason = (value: number) =>
    value > WORD_MAX ? 'نظرت طولانیه؛ حداکثر ۳۰۰ کلمه' : '';
  // The server-signed stamp of when the form was drawn, the honeypot and the 429 wait.
  let formToken = $state('');
  let honeypot = $state('');
  let retryLeft = $state(0);
  let retryTimer: ReturnType<typeof setInterval> | null = null;
  let openCommentVideo = $state<Record<string | number, boolean>>({});
  let failedCommentImages = $state<Record<string, boolean>>({});
  let busy = $state(false);
  // Saving (کتابخانه) and rating (امتیاز ستاره ای) are two separate controls:
  // the bookmark belongs to this account, the stars are a 1–5 vote.
  let savedState = $state(Boolean(listing.favourite ?? listing.in_library));
  let savedCount = $state(Number(data.favourites_count ?? 0));
  let saveError = $state('');
  let ratingAvg = $state(Number(listing.rating_avg ?? data.rating_avg ?? 0));
  let ratingCount = $state(Number(listing.rating_count ?? data.rating_count ?? 0));
  let myRating = $state(Number(listing.my_rating ?? data.my_rating ?? 0));
  let ratingBusy = $state(false);
  let ratingError = $state('');
  let expandedPatches = $state(false);
  const fa = (value: number) => Number(value || 0).toLocaleString('fa-IR');
  const markCommentImageFailed = (url: string) => {
    failedCommentImages = { ...failedCommentImages, [url]: true };
  };

  // The head of the page, from the payload only: nothing here is guessed.
  let publisher = $derived(String(listing.publisher ?? '').trim());
  let version = $derived(String(listing.version ?? '').trim());
  let patchEntries = $derived<PatchEntry[]>((data.patches ?? []) as PatchEntry[]);
  let patchTotal = $derived(Number(data.patchTotal ?? patchEntries.length ?? 0));
  let shownPatches = $derived(expandedPatches ? patchEntries : patchEntries.slice(0, 3));
  // One metadata line under the version: «RAR · ۲۶ مگابایت», each half hidden when empty.
  let metaFmt = $derived(String(listing.file_format ?? '').trim());
  let metaSize = $derived(String(listing.file_size_label ?? '').trim());
  let metaSource = $derived((sources[0]?.name ?? '').trim());
  // Kept only as a boolean for {$if}: the pieces are drawn one by one so the source name
  // can sit inside its own bidi isolate (a Latin name must not flip the Persian line).
  let metaLine = $derived(Boolean(metaFmt || metaSize || metaSource));
  let lastUpdate = $derived(faDate(listing.last_update_at, { day: 'numeric', month: 'long' }));
  const entryDate = (value: string | null) => faDate(value, { day: 'numeric', month: 'long', year: 'numeric' });

  async function toggleSaved() {
    const before = savedState;
    const beforeCount = savedCount;
    savedState = !before;
    savedCount = Math.max(0, beforeCount + (before ? -1 : 1));
    saveError = '';
    try {
      const result = await api<{ in_library: boolean; count: number }>(`/api/downloads/${listing.slug}/library`, { method: 'POST' });
      savedState = result.in_library;
      savedCount = Number(result.count ?? savedCount);
    } catch (cause) {
      savedState = before;
      savedCount = beforeCount;
      saveError = cause instanceof Error ? cause.message : 'ذخیره اش نکردم؛ یه بار دیگه بزن';
    }
  }

  /** Save this account's 1–5 star rating; the server answers with the fresh average. */
  async function rate(value: number) {
    if (!signedIn || ratingBusy) return;
    ratingBusy = true;
    ratingError = '';
    try {
      const result = await api<{ rating_avg: number; rating_count: number; my_rating: number }>(
        `/api/downloads/${listing.slug}/rate`,
        { method: 'POST', body: JSON.stringify({ value }) }
      );
      ratingAvg = Number(result.rating_avg ?? ratingAvg);
      ratingCount = Number(result.rating_count ?? ratingCount);
      myRating = Number(result.my_rating ?? value);
    } catch (cause) {
      ratingError = cause instanceof Error ? cause.message : 'امتیازت ثبت نشد؛ یه بار دیگه بزن';
    } finally {
      ratingBusy = false;
    }
  }

  const kindTone: Record<string, string> = {
    mod: 'مود', game: 'بازی', localization: 'فارسی ساز', tool: 'ابزار', featured: 'پیشنهادی'
  };

  // The page head and its markup: the title says what the thing is, the description is the
  // listing's own words, and the trail is the one the back-link follows.
  const kindCrumbs: Record<string, { name: string; path: string }> = {
    game: { name: 'بازی ها', path: '/downloads?kind=game' },
    mod: { name: 'مود ها', path: '/downloads?kind=mod' },
    localization: { name: 'فارسی سازها', path: '/downloads?kind=localization' },
    tool: { name: 'ابزار ها', path: '/downloads?kind=tool' }
  };
  // The address this listing really lives at: /<title-slug>/<Kind>/<id>, built by the API so
  // the site never has to re-implement the slug rule. The old /downloads/<slug> 301s here.
  let listingPath = $derived(pathOf(listing));
  let listingUrl = $derived(abs(listingPath));
  // The social card the API draws for exactly this listing (1200×630 PNG). Release 48:
  // the page always names that card, even when an older payload left share_image empty,
  // instead of falling back to the raw cover (which is not 1200×630 and may be a webp).
  let shareCard = $derived(String(listing.share_image ?? '').trim() || shareImagePath(listing));
  // Open Graph art: the game's 2:3 Steam cover on jsDelivr (absolute), never our own domain.
  let coverIsJsd = $derived(/^https:\/\/cdn\.jsdelivr\.net\/gh\/the34kip\/ritro-images@/.test(String(listing?.cover ?? '')));
  let ogImage = $derived.by(() => {
    if (steamAppid) return `https://shared.steamstatic.com/store_item_assets/steam/apps/${steamAppid}/library_600x900_2x.jpg`;
    if (coverIsJsd) return String(listing.cover);
    return shareCard;
  });
  let ogImageSize = $derived.by(() => (steamAppid || coverIsJsd) ? { width: 600, height: 900 } : { width: 1200, height: 630 });
  // Release 102: the head now carries the Persian search phrase («دانلود بازی … نسخه
  // کامپیوتر»، «دانلود ماد …»، «دانلود فارسی ساز …»), the real version/size/tags, and a
  // keywords line; all from the listing payload itself (see $lib/seo).
  let headTitle = $derived(listingHeadTitle(listing));
  let headDescription = $derived(listingHeadDescription(listing));
  let headKeywords = $derived(listingKeywords(listing));
  let headLead = $derived.by(() => {
    const phrases: Record<string, string> = {
      game: 'دانلود بازی', featured: 'دانلود بازی ویژه', mod: 'دانلود ماد',
      localization: 'دانلود فارسی ساز', tool: 'دانلود ابزار'
    };
    const phrase = phrases[String(listing.kind ?? '')] ?? 'دانلود';
    const tags = tagLinks.slice(0, 4).map((tag: any) => String(tag.name ?? '')).filter(Boolean);
    const bits = [`${phrase} ${listing.title}`];
    if (version) bits.push(`نسخه ${version}`);
    if (tags.length) bits.push(tags.join('، '));
    return bits.join(' · ');
  });
  let crumbs = $derived([
    { name: 'دانلود ها', path: '/downloads' },
    ...(kindCrumbs[listing.kind] ? [kindCrumbs[listing.kind]] : []),
    { name: listing.title, path: listingPath }
  ]);

  async function copyText(text: string, okMessage: string) {
    if (!text) { copyNote = 'چیزی برای کپی نیست'; return; }
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        // Fallback for browsers without the async clipboard API (or without HTTPS).
        const area = document.createElement('textarea');
        area.value = text;
        area.setAttribute('readonly', '');
        area.style.position = 'fixed';
        area.style.top = '-1000px';
        document.body.appendChild(area);
        area.select();
        const done = document.execCommand('copy');
        document.body.removeChild(area);
        if (!done) throw new Error('copy');
      }
      copyNote = okMessage;
    } catch {
      copyNote = 'کپی خودکار نشد؛ متن رو دستی انتخاب کن و کپی کن';
      window.prompt('این متن رو کپی کن:', text);
    }
  }

  /** The stored addresses, verbatim: what the visitor pastes is what the publisher typed.
   *  With editions this is the open build's parts, matching the list the visitor sees. */
  const copyAllLinks = () => {
    const links = copyParts.map((p: any) => String(p?.url ?? '').trim()).filter(Boolean);
    if (!links.length) {
      copyNote = 'لینک های این مطلب از دکمهٔ دانلود باز می شوند';
      return;
    }
    copyText(links.join('\n'), 'همهٔ لینک های دانلود کپی شد');
  };

  /** One download press: hosted files ask the backend for a short-lived signed link;
   *  external source-site links open directly, exactly as before. */
  async function startDownload(part: any, index: number, editionId: number | null = null) {
    downloadError = '';
    downloadPrompt = '';
    if (!signedIn) {
      downloadPrompt = 'برای دانلود یه ورود کوچیک لازمه.';
      return;
    }
    if (part?.url && !part?.hosted) {
      countDownload(listing.slug, index + 1);
      window.open(String(part.url), '_blank', 'noopener,noreferrer');
      return;
    }
    const busyKey = `${editionId ?? 0}:${index}`;
    if (downloadBusyKey) return;
    downloadBusyKey = busyKey;
    try {
      const result = await requestDownload(listing.slug, index + 1, editionId);
      if (result.ready && result.url) {
        if (result.external) window.open(result.url, '_blank', 'noopener,noreferrer');
        else window.location.assign(result.url);
      } else {
        downloadSoon = true;
      }
    } catch (cause) {
      if (cause instanceof DownloadRequestError && cause.status === 401) {
        downloadPrompt = 'برای دانلود یه ورود کوچیک لازمه.';
      } else {
        downloadError = cause instanceof Error ? cause.message : 'دانلود شروع نشد؛ یه بار دیگه بزن';
      }
    } finally {
      downloadBusyKey = '';
    }
  }

  /** The edition a platform logo opens: its default build, else the first one it has. */
  function editionForPlatform(platform: string): any | null {
    const rows = editions.filter((row: any) => String(row.platform) === platform);
    if (!rows.length) return null;
    return rows.find((row: any) => row.is_default && row.kind === 'edition')
      ?? rows.find((row: any) => row.kind === 'edition') ?? rows[0];
  }

  /** Choose an edition: its row opens, its parts come with it, and #edition-<id> records it. */
  function selectEdition(id: number, options: { scroll?: boolean; focus?: boolean } = {}) {
    activeEditionId = id;
    copyNote = '';
    if (typeof history !== 'undefined' && history.replaceState) {
      history.replaceState(null, '', `#edition-${id}`);
    }
    if (options.focus) {
      document.querySelector<HTMLElement>(`[data-edition="${id}"]`)?.focus();
    }
    if (options.scroll) {
      // the row is the destination: it opens in place and the page brings it to the top
      document.querySelector<HTMLElement>(`[data-edition="${id}"]`)
        ?.scrollIntoView({ behavior: (typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) ? 'auto' : 'smooth', block: 'start' });
    }
  }

  /** A row's own press: open it, or close it when it is the one already open. */
  function toggleEdition(id: number) {
    if (openEdition?.id === id) {
      activeEditionId = EDITIONS_CLOSED;
      copyNote = '';
      if (typeof history !== 'undefined' && history.replaceState) {
        history.replaceState(null, '', `${location.pathname}${location.search}`);
      }
      return;
    }
    selectEdition(id);
  }

  /** Pressing a platform logo chooses that platform's edition and jumps to the downloads. */
  function selectPlatform(platform: string) {
    const found = editionForPlatform(platform);
    if (!found) return;
    selectEdition(found.id, { scroll: true });
  }

  /** The platform a card was pressed on (?platform=pc) or an edition hash opens on arrival. */
  function chooseFromUrl() {
    if (typeof location === 'undefined' || !editions.length) return;
    const hash = /^#edition-(\d+)$/.exec(location.hash || '');
    if (hash) {
      const id = Number(hash[1]);
      if (editions.some((row: any) => row.id === id)) { activeEditionId = id; return; }
    }
    const platform = new URLSearchParams(location.search).get('platform') || '';
    if (platform) {
      const found = editionForPlatform(platform);
      if (found) activeEditionId = found.id;
    }
  }

  /** Arrow keys move through the editions like a radio group; Home/End go to the ends. */
  function editionKey(event: KeyboardEvent) {
    const keys = ['ArrowDown', 'ArrowRight', 'ArrowUp', 'ArrowLeft', 'Home', 'End'];
    if (!keys.includes(event.key) || !editions.length) return;
    event.preventDefault();
    const index = Math.max(0, editions.findIndex((row: any) => row.id === activeEdition?.id));
    let next = index;
    if (event.key === 'ArrowDown' || event.key === 'ArrowRight') next = Math.min(editions.length - 1, index + 1);
    else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') next = Math.max(0, index - 1);
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = editions.length - 1;
    selectEdition(editions[next].id, { focus: true });
  }

  /** The address of this page, copied through the same fallback the other copy buttons use. */
  const copyPageLink = () =>
    copyText(listingUrl, 'لینک این صفحه کپی شد');
  // Telegram's own share sheet: the canonical address and one line naming the item.
  let telegramShareHref = $derived(
    telegramShareUrl(listingUrl, `${listing.title}${listing.kind_label ? ` — ${listing.kind_label}` : ''} | ریتروهاب`)
  );

  async function loadComments() {
    try {
      const payload = await api<{ root: any[]; form_token?: string; count?: number }>(`/api/downloads/${listing.slug}/comments`);
      comments = payload.root ?? [];
      if (typeof payload.count === 'number') commentCount = payload.count;
      formToken = String(payload.form_token ?? formToken);
    } catch (cause) {
      commentsError = cause instanceof Error ? cause.message : 'نظر ها نیامد؛ صفحه رو یه بار دیگه باز کن';
    } finally {
      commentsLoading = false;
    }
  }
  onMount(() => {
    // A card's platform logo lands here as ?platform=pc; a shared link may carry the hash.
    chooseFromUrl();
    loadComments();
    // Legacy /go for a hosted file that is not uploaded yet returns here with this flag.
    if (typeof location !== 'undefined' && new URLSearchParams(location.search).get('download') === 'not-ready') {
      downloadSoon = true;
    }
  });

  /** Star a comment, or take the star off again. The count moves at once and rolls back
   *  exactly as it was if the server refuses — no half-starred state is ever left behind. */
  async function toggleStar(comment: any) {
    if (!signedIn) {
      commentsError = 'برای ستاره دادن و نظر نوشتن یه ورود کوچیک لازمه';
      return;
    }
    const before = { count: Number(comment.star_count ?? 0), active: Boolean(comment.starred_by_me) };
    comment.star_count = Math.max(0, before.count + (before.active ? -1 : 1));
    comment.starred_by_me = !before.active;
    try {
      const payload = await api<{ star_count: number; starred_by_me: boolean }>(
        `/api/downloads/${listing.slug}/comments/${comment.id}/star`, { method: 'POST' });
      comment.star_count = Number(payload.star_count ?? 0);
      comment.starred_by_me = Boolean(payload.starred_by_me);
    } catch (cause) {
      comment.star_count = before.count;
      comment.starred_by_me = before.active;
      if (cause instanceof ApiError) commentsError = cause.message;
      else commentsError = 'ستاره ثبت نشد؛ یه بار دیگه بزن';
    }
  }

  /** Staff only: pin this comment to the top of the thread, or take the pin off again. */
  async function togglePin(comment: any) {
    if (!staff) return;
    const wanted = !comment.pinned;
    try {
      await api(`/api/admin/comments/${comment.id}/pin`, {
        method: 'POST', body: JSON.stringify({ pinned: wanted })
      });
      await loadComments();
    } catch (cause) {
      commentsError = cause instanceof Error ? cause.message : 'سنجاق نشد؛ یه بار دیگه بزن';
    }
  }

  /** Start the visible countdown a 429 asks for, and disable the send buttons. */
  function startRetry(seconds: number) {
    if (retryTimer) clearInterval(retryTimer);
    retryLeft = Math.max(1, Math.round(seconds));
    retryTimer = setInterval(() => {
      retryLeft = Math.max(0, retryLeft - 1);
      if (retryLeft === 0 && retryTimer) { clearInterval(retryTimer); retryTimer = null; }
    }, 1000);
  }

  /** Ask the server whether this username is exactly one account (no prefix search). */
  async function checkTarget() {
    const wanted = privateUsername.trim().replace(/^@/, '');
    privateUsername = wanted;
    if (!wanted) { targetState = 'idle'; targetName = ''; return; }
    targetState = 'checking';
    try {
      const row = await api<{ display_name: string }>(`/api/users/lookup?username=${encodeURIComponent(wanted)}`);
      targetName = String(row.display_name ?? '');
      targetState = 'found';
    } catch (cause) {
      targetName = '';
      targetState = cause instanceof ApiError && cause.status === 404 ? 'missing' : 'error';
    }
  }

  /** Typing is debounced: one lookup per pause, never one per keystroke. */
  function onTargetInput() {
    if (lookupTimer) clearTimeout(lookupTimer);
    targetState = 'idle';
    targetName = '';
    lookupTimer = setTimeout(checkTarget, 450);
  }

  /** Back to a public comment: the toggle off clears the field and its verdict. */
  function resetPrivate() {
    privateMode = false;
    privateUsername = '';
    targetState = 'idle';
    targetName = '';
  }

  async function sendComment(parentId: number | null) {
    const body = (parentId ? replyBody : commentBody).trim();
    if (!body || busy || retryLeft > 0) return;
    const privateTarget = !parentId && privateMode ? privateUsername.trim().replace(/^@/, '') : '';
    if (!parentId && privateMode && !privateTarget) {
      commentsError = 'اسم کاربری رو بنویس، یا «فقط برای یک نفر» رو خاموش کن';
      return;
    }
    if (privateTarget && targetState !== 'found') {
      commentsError = 'اول اسم کاربری رو دقیق بنویس تا مطمئن شیم همون نفره';
      return;
    }
    const words = countWords(body);
    if (!wordsOk(words)) {
      commentsError = wordReason(words);
      return;
    }
    busy = true; commentsError = '';
    try {
      await api(`/api/downloads/${listing.slug}/comments`, {
        method: 'POST',
        body: JSON.stringify({ body, parent_id: parentId, website: honeypot,
                               form_token: formToken, visible_to_username: privateTarget })
      });
      if (parentId) { replyBody = ''; replyTo = null; } else { commentBody = ''; resetPrivate(); }
      honeypot = '';
      await loadComments();
    } catch (cause) {
      if (cause instanceof ApiError) {
        commentsError = cause.message;
        if (cause.status === 429 && cause.retryAfter > 0) startRetry(cause.retryAfter);
        if (cause.status === 401) {
          commentsError = 'برای ستاره دادن و نظر نوشتن یه ورود کوچیک لازمه';
        }
      } else {
        commentsError = cause instanceof Error ? cause.message : 'نظرت ثبت نشد؛ یه بار دیگه بزن';
      }
    } finally {
      busy = false;
    }
  }
</script>

<Seo
  title={headTitle}
  description={headDescription}
  path={listingPath}
  image={ogImage}
  imageSize={ogImageSize}
  type="article"
  robots={listing.status === 'approved' ? '' : ROBOTS_NOINDEX}
  keywords={headKeywords}
  {locale}
  jsonld={[
    listingLd(listing),
    patchListLd(patchEntries, { name: `تغییرات ${listing.title}`, listing_url: listingUrl }),
    listingFaqLd(listing),
    listingHowToLd(listing),
    breadcrumbLd(crumbs)
  ]}
/>

<section class="page-wrap dl-page dsk-dl" class:has-pro-look={proHasLook} class:pro-hide-logo={hideBrand} style={proStyle}>
  {#if proBackgroundImage || proBackground}
    <div class="pro-page-bg" aria-hidden="true">
      {#if proBackgroundImage}<img src={proBackgroundImage} alt="" loading="lazy" decoding="async" />{/if}
      <span class="pro-page-overlay"></span>
    </div>
  {/if}

  <!-- 1) breadcrumb: one line, the way back is its first link -->
  <nav class="crumb" aria-label="مسیر صفحه">
    <a class="crumb-back" href="/downloads"
       onclick={(event) => { if (typeof history !== 'undefined' && history.length > 1) { event.preventDefault(); history.back(); } }}>
      <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/arrow-right.png" width="13" height="13" alt="" aria-hidden="true" /> برگرد
    </a>
    <span class="crumb-sep" aria-hidden="true">/</span>
    <a href="/">خانه</a>
    <span class="crumb-sep" aria-hidden="true">/</span>
    <a href="/downloads">دانلود ها</a>
    {#if kindCrumbs[listing.kind]}
      <span class="crumb-sep" aria-hidden="true">/</span>
      <a href={kindCrumbs[listing.kind].path}>{kindCrumbs[listing.kind].name}</a>
    {/if}
    <span class="crumb-sep" aria-hidden="true">/</span>
    <span class="crumb-here" aria-current="page">{listing.title}</span>
  </nav>

  {#if listing.status !== 'approved'}
    <p class="notice" role="status">این مطلب هنوز منتشر نشده؛ فقط خودت و ادمین ها می بینیدش</p>
  {/if}

  <!-- 2) hero: cover, title, one-line intro, meta, kind chip, rating summary and save in one card -->
  <header class="dl-hero dsk-dl-hero" aria-label="مشخصات مطلب">
    <div class="dl-art">
      <span class="dl-cover" class:adult-host={adultBlurred(listing.is_adult, heroSrc)} style={`--tone:${toneFor(listing.title)}`}
            onclick={(event) => adultClickReveal(listing.is_adult, heroSrc, event)}>
        {#if heroSrc}
          <img class="dl-hero-art" class:adult-blur={adultBlurred(listing.is_adult, heroSrc)} src={heroSrc} alt={adultBlurred(listing.is_adult, heroSrc) ? 'محتوای +۱۸' : `کاور ${listing.title}`} width="1200" height="675" loading="eager" decoding="async" fetchpriority="high" onerror={nextHero} />
          {#if adultBlurred(listing.is_adult, heroSrc)}<span class="adult-badge">محتوای +۱۸</span>{/if}
          {#if listing.ai_made}<span class="ai-corner">ساخته شده با هوش مصنوعی</span>{/if}
        {:else}
          <span class="dl-cover-blank" aria-hidden="true">{initialFor(listing.title)}</span>
        {/if}
        {#if logoSrc && !logoFailed}
          <img class="dl-hero-logo" src={logoSrc} alt={listing.title} loading="eager" decoding="async" onload={() => (logoShown = true)} onerror={nextLogo} />
        {/if}
        {#if heroKindLabel}<span class="dl-hero-kind" dir="auto">{heroKindLabel}</span>{/if}
        {#if ratingAvg > 0}
          <span class="dl-cover-rating" title={`امتیاز ${ratingLabel(ratingAvg)} از ۵`}>{ratingLabel(ratingAvg)}</span>
        {/if}
      </span>
      {#if clients.length}
        <!-- the platform logos sit under the cover, never on it; pressing one opens its builds -->
        <div class="dl-plat" aria-label="کلاینت ها و پلتفرم های این مطلب">
          {#each clients as client (client.id)}
            {#if client.platform && platformsWithEditions.includes(client.platform)}
              <button type="button" class="plat" class:is-active={activeEdition?.platform === client.platform}
                      onclick={() => selectPlatform(client.platform)} title={client.name}
                      aria-label={`${client.name} — دانلود های این پلتفرم`}
                      aria-pressed={activeEdition?.platform === client.platform}>
                {#if client.logo}
                  <img src={client.logo} alt={client.name} width="22" height="22" loading="lazy" decoding="async" />
                {:else}
                  <span class="plat-letter" aria-hidden="true">{initialFor(client.name)}</span>
                {/if}
              </button>
            {:else}
              <span class="plat is-inert" aria-disabled="true"
                    title={`${client.name} — هنوز نسخه ای برای این پلتفرم ثبت نشده`}>
                {#if client.logo}
                  <img src={client.logo} alt={client.name} width="22" height="22" loading="lazy" decoding="async" />
                {:else}
                  <span class="plat-letter" aria-hidden="true">{initialFor(client.name)}</span>
                {/if}
              </span>
            {/if}
          {/each}
        </div>
      {/if}
    </div>

    <div class="dl-headings">
      <div class="dl-title-row">
        <h1 class="title" class:sr-only={logoShown && !logoFailed && Boolean(logoSrc)}>{listing.title}</h1>
        <span class="save-wrap">
          {#if signedIn}
            <SaveButton active={savedState} size={16} variant="pill"
                        text={`${savedState ? 'تو کتابخانه' : 'ذخیره کن'}${savedCount ? ` · ${fa(savedCount)}` : ''}`}
                        label={savedState ? 'این مطلب رو از کتابخانه بردار' : 'این مطلب رو ذخیره کن'}
                        onToggle={toggleSaved} />
          {:else}
            <SaveButton active={false} size={16} variant="pill" href="/auth"
                        text={`ذخیره کن${savedCount ? ` · ${fa(savedCount)}` : ''}`}
                        label="برای ذخیره کردن وارد شو" />
          {/if}
        </span>
      </div>
      <p class="dl-seo-lead">{headLead}</p>
      {#if relatedGame}
        <div class="dl-game"><GameTag game={relatedGame} size={44} prefix="این ماد برای بازیِ" suffix="است" /></div>
      {/if}
      {#if publisher}<p class="dl-publisher"><bdi dir="auto">{publisher}</bdi></p>{/if}
      {#if version}<p class="dl-version">نسخه <bdi dir="auto">{version}</bdi></p>{/if}
      {#if metaLine}
        <p class="dl-meta">
          {#if metaFmt}<bdi dir="auto">{metaFmt}</bdi>{/if}
          {#if metaFmt && (metaSize || metaSource)}<span class="dl-sep" aria-hidden="true">·</span>{/if}
          {#if metaSize}<bdi dir="auto">{metaSize}</bdi>{/if}
          {#if metaSize && metaSource}<span class="dl-sep" aria-hidden="true">·</span>{/if}
          {#if metaSource}<bdi dir="auto">{metaSource}</bdi>{/if}
        </p>
      {/if}
      <div class="dl-badges">
        <span class="dl-kind">{listing.kind_label || kindTone[listing.kind]}</span>
        {#if listing.ai_made}<span class="dl-ai-badge">ساخته شده با هوش مصنوعی</span>{/if}
        {#if isPaid}<span class="dl-paid-badge">پولی — {priceLabel} تومان</span>{/if}
        {#if patchTotal > 0}
          <a class="dl-updates-tab" href="#updates"><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/history.png" width="12" height="12" alt="" aria-hidden="true" />اخبار و تغییرات{#if lastUpdate}<span> · آخرین تغییر {lastUpdate}</span>{/if}</a>
        {/if}
      </div>
      <div class="dl-hero-rating" aria-label="امتیاز این مطلب">
        <StarRating avg={ratingAvg} count={ratingCount} my={myRating} {signedIn} variant="stars" size={19}
                    onRate={rate} busy={ratingBusy} />
        {#if ratingError}<p class="muted small" role="alert">{ratingError}</p>{/if}
        {#if !signedIn}
          <p class="signin-line">برای ستاره دادن و نظر نوشتن یه ورود کوچیک لازمه. <a class="link" href="/auth">وارد شو</a></p>
        {/if}
      </div>
    </div>
  </header>
  {#if saveError}<p class="muted small" role="alert">{saveError}</p>{/if}

  <!-- 3) action bar: the one primary download press, Telegram share and the page link -->
  <div class="dl-actions share-row dsk-share-row" aria-label="اقدام های این مطلب">
    {#if isPaid && buyUrl}
      <a class="btn dl-action-download" href={buyUrl} target="_blank" rel="noopener noreferrer nofollow">
        <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/download.png" width="15" height="15" alt="" aria-hidden="true" />خرید از {buySourceName}
      </a>
    {:else}
      <a class="btn dl-action-download" href="#downloads">
        <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/download.png" width="15" height="15" alt="" aria-hidden="true" />دانلود
      </a>
    {/if}
    <a class="btn secondary share-btn" href={telegramShareHref} target="_blank" rel="noopener noreferrer">
      <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/send.png" width="15" height="15" alt="" aria-hidden="true" />اشتراک گذاری
    </a>
    <button class="btn secondary" type="button" onclick={copyPageLink}><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/link.png" width="15" height="15" alt="" aria-hidden="true" />کپی لینک</button>
    {#if copyNote}<span class="muted small" role="status">{copyNote}</span>{/if}
  </div>

  <!-- phones: a sticky «دانلود» bar just above the dock; pressing it scrolls to the download links -->
  <div class="dl-pin" role="region" aria-label="دانلود سریع">
    <span class="dl-pin-label">{listing.title}{#if activeEdition?.size_label || listing.file_size_label}<span class="dl-pin-size"> · {activeEdition?.size_label || listing.file_size_label}</span>{/if}</span>
    {#if isPaid && buyUrl}
      <a class="btn dl-pin-btn" href={buyUrl} target="_blank" rel="noopener noreferrer nofollow">خرید · {priceLabel} تومان</a>
    {:else}
      <a class="btn dl-pin-btn" href="#downloads">دانلود</a>
    {/if}
  </div>

  <!-- 4) the source sites: one small logo + name pair each, every one a direct link -->
  {#if sources.length}
    <div class="dl-sources" aria-label="سایت های منبع">
      <span class="dl-sources-label">از</span>
      {#each sources as source, index (source.id ?? index)}
        {#if source.url}
          <a class="dl-source" href={source.url} target="_blank" rel="noopener noreferrer nofollow"
             title={source.name} aria-label={`رفتن به سایت منبع: ${source.name}`}>
            {#if source.logo}<img src={source.logo} alt="" width="16" height="16" loading="lazy" decoding="async" />{/if}
            <span><bdi dir="auto">{source.name}</bdi></span>
          </a>
        {:else}
          <span class="dl-source"><span><bdi dir="auto">{source.name}</bdi></span></span>
        {/if}
        {#if index < sources.length - 1}<span class="dl-sep" aria-hidden="true">،</span>{/if}
      {/each}
    </div>
  {/if}

  <!-- 5) short description and gallery -->
  {#if listing.summary || listing.description}
    <p class="muted lead">{listing.summary || listing.description}</p>
  {/if}
  {#if listing.body}
    <section class="body-text dsk-box">
      <header class="dsk-box-head"><span class="eyebrow dsk-eyebrow">DESCRIPTION</span><h2>توضیحات</h2></header>
      <p>{listing.body}</p>
    </section>
  {/if}
  {#if gallery.length || video}
    <div class="gallery dsk-box">
      <header class="dsk-box-head"><span class="eyebrow dsk-eyebrow">GALLERY</span><h2>گالری تصاویر</h2></header>
      {#if video}
        <div class="gallery-tabs" role="tablist" aria-label="تصاویر و ویدیوی این مطلب">
          <button type="button" role="tab" class="gallery-tab" class:is-active={galleryTab === 'images'}
                  aria-selected={galleryTab === 'images'} onclick={() => (galleryTab = 'images')}>
            تصاویر{#if gallery.length}<small>{gallery.length.toLocaleString('fa-IR')}</small>{/if}
          </button>
          <button type="button" role="tab" class="gallery-tab" class:is-active={galleryTab === 'video'}
                  aria-selected={galleryTab === 'video'} onclick={openVideoTab}>
            <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/video.png" width="14" height="14" alt="" aria-hidden="true" /> ویدیو
          </button>
        </div>
      {/if}
      {#if galleryTab === 'video' && video}
        <figure class="gallery-main video-main">
          <div class="video-frame">
            {#if videoMounted}
              <iframe src={video.embed} title={`ویدیوی ${listing.title} در ${video.providerLabel || 'منبع'}`}
                      loading="lazy" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"
                      allow="fullscreen; picture-in-picture; encrypted-media"></iframe>
            {:else}
              <button type="button" class="video-cover" onclick={() => (videoMounted = true)}>
                <span class="video-play"><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/play.png" width="22" height="22" alt="" aria-hidden="true" /></span>
                <span class="video-cover-text">پخش ویدیو · {video.providerLabel}</span>
              </button>
            {/if}
          </div>
          <figcaption class="video-caption">
            ویدیوی این مطلب در {video.providerLabel || 'آپارات یا یوتیوب'}.
            <a href={video.url} target="_blank" rel="noopener noreferrer nofollow">{openVideoLabel(video.provider)}</a>
          </figcaption>
        </figure>
      {:else if gallery.length}
        <figure class="gallery-main" class:adult-host={adultBlurred(listing.is_adult, galleryCurrent)}
                onclick={(event) => adultClickReveal(listing.is_adult, galleryCurrent, event)}>
          {#key galleryCurrent}
            <img class:adult-blur={adultBlurred(listing.is_adult, galleryCurrent)} src={galleryCurrent}
                 alt={adultBlurred(listing.is_adult, galleryCurrent) ? 'محتوای +۱۸' : `تصویر ${Math.min(activeImage, gallery.length - 1) + 1} از ${listing.title}`}
                 width="960" height="540" loading="eager" decoding="async"
                 onerror={() => { killGallery(galleryCurrent); activeImage = 0; }} />
            {#if adultBlurred(listing.is_adult, galleryCurrent)}<span class="adult-badge">محتوای +۱۸ — برای دیدن تصویر کلیک کن</span>{/if}
          {/key}
        </figure>
        {#if gallery.length > 1}
          <div class="gallery-thumbs" role="tablist" aria-label="تصاویر این مطلب">
            {#each gallery as image, index (image + index)}
              {@const thumbHidden = adultBlurred(listing.is_adult, image)}
              <button type="button" class="thumb" class:is-active={index === activeImage} role="tab"
                      aria-selected={index === activeImage}
                      onclick={() => { revealAdult(image); activeImage = index; }}
                      aria-label={thumbHidden ? `محتوای +۱۸ — تصویر ${index + 1} از ${listing.title}` : `تصویر ${index + 1} از ${listing.title}`}>
                <img class:adult-blur={thumbHidden} src={image} alt="" width="160" height="90" loading="lazy" decoding="async" onerror={() => killGallery(image)} />
              </button>
            {/each}
          </div>
        {/if}
      {/if}
    </div>
  {/if}

  <!-- 6) the one download block: the editions/DLC accordion when there are builds, otherwise the
       listing's own parts; one shared copy row and report row underneath for both shapes. -->
  <section class="downloads dsk-box dsk-downloads-box" id="downloads" aria-labelledby="downloads-title">
    <span class="anchor" id="editions" aria-hidden="true"></span>
    <header class="downloads-head editions-head">
      <span class="eyebrow dsk-eyebrow dsk-ed-eyebrow">DOWNLOADS</span>
      <h2 id="downloads-title">{isPaid ? 'خرید' : (editions.length ? 'نسخه ها و DLCها' : 'لینک های دانلود')}</h2>
      {#if isPaid}
        <span class="dl-paid-badge">پولی — {priceLabel} تومان</span>
      {:else if editions.length}
        <span class="muted small">{fa(editions.length)} مورد · {fa(totalParts)} پارت</span>
      {:else}
        <a class="downloads-guide" href="/guides/how-to-download">راهنمای سریع</a>
      {/if}
    </header>
    {#if !isPaid && !editions.length}<p class="box-note">اگه Box توی لینک دانلود بود، فایل روی سرورهای خودمونه.</p>{/if}
    {#if downloadPrompt}<p class="signin-line" role="alert">{downloadPrompt} <a class="link" href="/auth">وارد شو</a></p>{/if}
    {#if downloadError}<p class="muted small" role="alert">{downloadError}</p>{/if}

    {#if isPaid}
      <div class="paid-buy">
        <p class="paid-buy-line"><bdi dir="auto">{listing.title}</bdi> پولی است — برای خرید از {buySourceName} اقدام کن.</p>
        {#if buyUrl}
          <a class="part-btn shine primary paid-buy-btn" href={buyUrl} target="_blank" rel="noopener noreferrer nofollow">خرید از {buySourceName} · {priceLabel} تومان</a>
        {:else}
          <p class="muted">لینک خرید این مطلب ثبت نشده</p>
        {/if}
      </div>
    {:else if editions.length}
      <ol class="acc">
        {#each editions as edition (edition.id)}
          {@const isOpen = openEdition?.id === edition.id}
          {@const rows = editionParts(edition)}
          <li class="acc-item" class:is-open={isOpen}>
            <h3 class="acc-h">
              <button type="button" class="acc-head" id={`acc-head-${edition.id}`} data-edition={edition.id}
                      aria-expanded={isOpen} aria-controls={`acc-panel-${edition.id}`}
                      onclick={() => toggleEdition(edition.id)} onkeydown={editionKey}>
                <span class="acc-plat">{edition.platform_short ?? edition.platform}</span>
                <span class="acc-main">
                  <span class="acc-title"><bdi dir="auto">{edition.title}</bdi>{#if edition.kind === 'dlc'}<span class="acc-kind">DLC</span>{/if}</span>
                  <span class="acc-meta">
                    {#if edition.version}<span>نسخه {edition.version}</span>{/if}
                    {#if edition.size_label}<span>{edition.size_label}</span>{/if}
                    <span>{rows.length ? `${fa(rows.length)} پارت` : 'بدون پارت'}</span>
                  </span>
                </span>
                <span class="acc-chev" aria-hidden="true"><ChevronDown size={18} strokeWidth={2} /></span>
              </button>
            </h3>
            <div class="acc-panel" id={`acc-panel-${edition.id}`} role="region"
                 aria-labelledby={`acc-head-${edition.id}`} hidden={!isOpen}>
              {#if isOpen}
                <div class="acc-panel-in">
                {#if edition.notes}<p class="muted small pre acc-notes">{edition.notes}</p>{/if}
                {#if rows.length}
                  <ol class="parts acc-parts">
                    {#each rows as part, index}
                      <li>
                        <div class="part-main">
                          <span class="part-name"><span class="part-label">{part.label || `پارت ${index + 1}`}</span>{#if part.size}<span class="part-size">{part.size}</span>{/if}</span>
                          {#if part.hosted || !part.url}
                            <button class="part-btn shine" class:primary={index === 0} type="button"
                                    onclick={() => startDownload(part, index, edition.id)}
                                    disabled={downloadBusyKey === `${edition.id}:${index}`}>دانلود</button>
                          {:else}
                            <a class="part-btn shine" class:primary={index === 0} href={part.url} target="_blank" rel="noopener noreferrer nofollow"
                               onclick={() => countDownload(listing.slug, index + 1)}>دانلود</a>
                          {/if}
                        </div>
                        {#if part.url}
                          <button class="part-copy shine" type="button" title={part.url} onclick={() => copyText(part.url, 'لینک کپی شد')}>
                            <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/copy.png" width="14" height="14" alt="" aria-hidden="true" />کپی لینک</button>
                        {/if}
                        <ReportBrokenLink slug={listing.slug} partIndex={index + 1} partLabel={part.label || `پارت ${index + 1}`} />
                      </li>
                    {/each}
                  </ol>
                {:else}
                  <p class="muted small acc-empty">برای این نسخه پارتی ثبت نشده</p>
                  {#if ownHosted}
                    <button class="part-btn shine primary" type="button"
                            onclick={() => startDownload({ hosted: true }, 0, edition.id)}
                            disabled={downloadBusyKey === `${edition.id}:0`}>دانلود</button>
                  {/if}
                {/if}
                </div>
              {/if}
            </div>
          </li>
        {/each}
      </ol>
    {:else}
      {#if activeEdition}
        <p class="dl-active">
          نسخهٔ انتخاب شده: <strong><bdi dir="auto">{activeEdition.title}</bdi></strong>
          {#if activeEdition.version}<span class="dl-active-meta"> · {activeEdition.version}</span>{/if}
          {#if activeEdition.size_label}<span class="dl-active-meta"> · {activeEdition.size_label}</span>{/if}
        </p>
        {#if activeEdition.notes}<p class="muted small pre">{activeEdition.notes}</p>{/if}
      {/if}
      {#if parts.length}
        {#each flatGroups as group (group.name || 'all')}
          <section class="crack-group">
            <header class="crack-head">
              <span class="crack-title" dir="auto">{group.name || 'لینک های دانلود'}</span>
              <span class="crack-meta">{fa(group.items.length)} پارت{#if group.sizeMb} · {sizeText(group.sizeMb)}{/if}</span>
              {#if group.items.length > 1}
                <button class="part-copy crack-copy" type="button" onclick={() => copyText(group.items.map((x) => String(x.part?.url || '')).filter(Boolean).join('\n'), 'لینک های این بخش کپی شد')}>
                  <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/copy.png" width="13" height="13" alt="" aria-hidden="true" />کپی همه</button>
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
                      <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/copy.png" width="13" height="13" alt="" aria-hidden="true" />کپی لینک</button>
                  {/if}
                  <ReportBrokenLink slug={listing.slug} partIndex={index + 1} partLabel={part.label || `پارت ${index + 1}`} />
                </li>
              {/each}
            </ol>
          </section>
        {/each}
      {:else if ownHosted}
        <div class="part-main">
          <span class="part-label">فایلی برای این مطلب بارگذاری نشده</span>
          <button class="part-btn shine primary" type="button"
                  onclick={() => startDownload({ hosted: true }, 0, null)}
                  disabled={downloadBusyKey === '0:0'}>دانلود</button>
        </div>
      {:else}
        <p class="muted">برای این مطلب لینک دانلود ثبت نشده</p>
      {/if}
      {#if activeEdition?.size_label || listing.file_size_label}
        <p class="muted small">حجم: {activeEdition?.size_label || listing.file_size_label}</p>
      {/if}
    {/if}

    {#if !isPaid && (editions.length || parts.length || ownHosted || archivePassword)}
      <div class="copy-row">
        <button class="btn secondary" type="button" onclick={copyAllLinks}><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/copy.png" width="15" height="15" alt="" aria-hidden="true" />کپی همهٔ لینک ها</button>
        <button class="btn secondary" type="button" onclick={copyPageLink}><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/link.png" width="15" height="15" alt="" aria-hidden="true" />کپی لینک صفحه</button>
        {#if archivePassword}
          <button class="btn secondary" type="button" onclick={() => copyText(archivePassword, 'رمز فایل کپی شد')}><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/shield.png" width="15" height="15" alt="" aria-hidden="true" />کپی رمز</button>
        {/if}
      </div>
      {#if copyNote}<p class="muted copy-note" role="status">{copyNote}</p>{/if}
    {/if}
    <div class="item-report">
      <ReportBrokenLink slug={listing.slug} />
      <a class="full-form" href={`/support?listing=${encodeURIComponent(listing.slug)}&item=${encodeURIComponent(listing.title)}&kind=broken_link`}>فرم کامل بازخورد</a>
    </div>
  </section>

  <!-- 7) info: requirements, Steam facts, companies and tags in one plain card -->
  <section class="info dsk-box" aria-labelledby="info-title">
    <header class="dsk-box-head"><span class="eyebrow dsk-eyebrow">INFO</span><h2 id="info-title">اطلاعات</h2></header>
    <div class="req-grid dsk-req">
      <h3 class="info-sub">نیازمندی ها</h3>
      <div class="req-block">
        <strong class="req-label">سیستم مورد نیاز</strong>
        <p class="pre">{listing.requirements_min || 'ثبت نشده'}</p>
      </div>
      <div class="req-block">
        <strong class="req-label">سیستم پیشنهادی</strong>
        <p class="pre">{listing.requirements_recommended || 'ثبت نشده'}</p>
      </div>
    </div>

    {#if steam && steamStoreUrl}
      <div class="steam-facts" aria-labelledby="steam-facts-title">
        <header class="steam-facts-head">
          <span class="eyebrow dsk-eyebrow">STEAM</span>
          <h3 id="steam-facts-title">اطلاعات استیم</h3>
        </header>
        {#if steam.available}
          <dl class="steam-facts-grid">
            {#if steam.release_date}
              <div><dt>تاریخ انتشار</dt><dd><bdi dir="auto">{steam.release_date}</bdi></dd></div>
            {/if}
            {#if joinNames(steam.developers)}
              <div><dt>سازنده</dt><dd><bdi dir="auto">{joinNames(steam.developers)}</bdi></dd></div>
            {/if}
            {#if joinNames(steam.publishers)}
              <div><dt>ناشر</dt><dd><bdi dir="auto">{joinNames(steam.publishers)}</bdi></dd></div>
            {/if}
            {#if joinNames(steam.genres)}
              <div><dt>ژانرها</dt><dd><bdi dir="auto">{joinNames(steam.genres)}</bdi></dd></div>
            {/if}
            {#if joinNames(steam.categories)}
              <div><dt>دسته بندی ها</dt><dd><bdi dir="auto">{joinNames(steam.categories)}</bdi></dd></div>
            {/if}
            {#if steam.metacritic?.score}
              <div><dt>متاکریتیک</dt><dd class="steam-score">{fa(Number(steam.metacritic.score))} از ۱۰۰</dd></div>
            {/if}
            {#if steam.review && (steam.review.label || Number(steam.review.total || 0) > 0)}
              <div>
                <dt>نظرهای استیم</dt>
                <dd>
                  {#if steam.review.label}<bdi dir="auto">{steam.review.label}</bdi>{/if}
                  {#if Number(steam.review.total || 0) > 0}
                    <span class="steam-review-count"> · {fa(Number(steam.review.total))} نظر{#if steam.review.percent != null} · {fa(Number(steam.review.percent))}٪ مثبت{/if}</span>
                  {/if}
                </dd>
              </div>
            {/if}
          </dl>
        {/if}
        <a class="steam-store-link" href={steamStoreUrl} target="_blank" rel="noopener noreferrer">صفحه در استیم</a>
      </div>
    {/if}

    {#if gameAch.length}
      <div class="steam-facts game-achievements" aria-labelledby="game-ach-title">
        <header class="steam-facts-head">
          <h3 id="game-ach-title">اچیومنت های بازی <span class="game-ach-count">{fa(gameAch.length)} مورد</span></h3>
              <p class="muted game-ach-note">عنوان ها از استیم به انگلیسی است.</p>
        </header>
        <ul class="game-ach-list">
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
      </div>
    {/if}

    {#if companies.length}
      <div class="companies" aria-label="سازندگان">
        <h3 class="info-sub">سازندگان</h3>
        {#each companies as company (company.name)}
          {@const companySlug = listing.company?.name === company.name ? listing.company?.slug : ''}
          {#if companySlug}
            <a class="company" href={`/downloads?company=${encodeURIComponent(String(companySlug))}`} title={`همهٔ مطلب های ${company.name}`}>
              {#if company.logo}
                <img decoding="async" src={company.logo} alt="" loading="lazy" />
              {:else}
                <span class="company-letter" aria-hidden="true">{initialFor(company.name)}</span>
              {/if}
              <span><bdi dir="auto">{company.name}</bdi></span>
            </a>
          {:else}
            <div class="company">
              {#if company.logo}
                <img decoding="async" src={company.logo} alt={company.name} loading="lazy" />
              {:else}
                <span class="company-letter" aria-hidden="true">{initialFor(company.name)}</span>
              {/if}
              <span><bdi dir="auto">{company.name}</bdi></span>
            </div>
          {/if}
        {/each}
      </div>
    {/if}

    {#if tagLinks.length || pendingTags.length}
      <div class="tags">
        <h3 class="info-sub">برچسب ها</h3>
        {#each tagLinks as tag (tag.slug)}
          <a class="tag" href={`/tags/${encodeURIComponent(tag.slug)}`}><bdi dir="auto">{tag.name}</bdi></a>
        {/each}
        {#each pendingTags as tag (tag)}
          <span class="tag tag-pending" title="این برچسب تازه ست؛ بعد از تأیید مدیر می آد تو فهرست برچسب ها">
            <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/clock.png" width="11" height="11" alt="" aria-hidden="true" /><bdi dir="auto">{tag}</bdi>
          </span>
        {/each}
      </div>
    {/if}
  </section>

  <!-- 8) patch notes: a date on the side, version and headline, plain text with line breaks -->
  {#if patchEntries.length}
    <section class="updates dsk-box" id="updates">
      <header class="updates-head">
        <span class="eyebrow dsk-eyebrow dsk-ed-eyebrow">CHANGELOG</span>
        <h2><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/history.png" width="16" height="16" alt="" aria-hidden="true" />اخبار و تغییرات</h2>
        <span class="muted small">{fa(patchTotal)} تغییر · {version || listing.latest_version || '—'}</span>
      </header>
      <ol class="feed">
        {#each shownPatches as entry (entry.id)}
          <li>
            <span class="feed-date">{entryDate(entry.shown_at)}</span>
            <div class="feed-item">
              <h3>
                {#if entry.version}<span class="feed-version">{entry.version}</span>{/if}
                {entry.title}
              </h3>
              {#if entry.body}<p class="feed-text">{entry.body}</p>{/if}
            </div>
          </li>
        {/each}
      </ol>
      <div class="updates-more">
        {#if !expandedPatches && patchTotal > 3}
          <button class="btn secondary" type="button" onclick={() => (expandedPatches = true)}>بیشتر</button>
        {/if}
        {#if patchTotal > 5}
          <a class="btn secondary" href={updatesPath(listing)}>همهٔ تغییرات ({fa(patchTotal)})</a>
        {/if}
      </div>
    </section>
  {/if}

  <!-- 9) related mods and games, homepage-style 2:3 tiles in a row, max 6 -->
  {#if relatedRows.length}
    <section class="related dsk-box" aria-labelledby="related-title">
      <header class="dsk-box-head"><span class="eyebrow dsk-eyebrow">RELATED</span><h2 id="related-title">مرتبط ها</h2></header>
      <div class="tile-track related-track">
        {#each relatedRows as item, index (item.id ?? index)}
          <PortraitTile card={item} index={index} signedIn={false} {locale} />
        {/each}
      </div>
    </section>
  {/if}

  <!-- 9b) release 110: «اگه اینو دوست داشتی» -->
  {#if similarListings.length}
    <section class="similar dsk-box" aria-labelledby="similar-title">
      <header class="dsk-box-head"><span class="eyebrow dsk-eyebrow">FOR YOU</span><h2 id="similar-title">اگه اینو دوست داشتی</h2></header>
      <div class="tile-track related-track">
        {#each similarListings as item, index (item.id ?? index)}
          <PortraitTile card={item} index={index} signedIn={false} {locale} />
        {/each}
      </div>
    </section>
  {/if}

  <!-- 10) author -->
  <p class="muted author">معرفی کننده: {#if listing.contributor_username}<a class="link contributor-link" href={listing.contributor_url || `/creator/${encodeURIComponent(listing.contributor_username)}`}><strong><bdi dir="auto">{listing.contributor_name}</bdi></strong></a>{:else}<strong><bdi dir="auto">{listing.contributor_name}</bdi></strong>{/if}<RoleStar role={listing.contributor_role ?? ''} pro={Boolean(listing.contributor_pro)} size={14} />{#if listing.contributor_pro}<ProBadge />{/if} · {fa(shownViews)} بازدید · {fa(listing.download_count)} دانلود{#if listing.published_at} · منتشر شد: {faDate(listing.published_at)}{/if}</p>

  <!-- 13) comments -->
  <section class="comments dsk-box">
    <span class="eyebrow dsk-eyebrow">COMMENTS</span>
    <h2><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/comment.png" width="16" height="16" alt="" aria-hidden="true" />نظر ها <small class="muted">({commentCount.toLocaleString('fa-IR')})</small></h2>
    {#if commentsError}<p class="error">{commentsError}</p>{/if}
    <p class="comment-rule">نظرها دیگه خودکار پاک نمی شن. هر متنی قبوله (تا ۳۰۰ کلمه)؛ لینک عکس یا گیف (png/jpg/webp/gif) زیر نظر نمایش داده می شه</p>

    {#snippet authorName(comment: any)}
      <span class="comment-avatar" aria-hidden="true">
        {#if comment.author_avatar}
          <img src={comment.author_avatar} alt="" width="26" height="26" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror={(event) => { (event.currentTarget as HTMLImageElement).style.display = 'none'; }} />
        {:else}
          {String(comment.author || 'R').trim().slice(0, 1)}
        {/if}
      </span>
      {#if comment.author_public_id}
        <a class="comment-author" href={memberPath(comment.author_public_id)} title="صفحهٔ این کاربر"><bdi dir="auto">{comment.author}</bdi></a><RoleStar role={comment.author_role ?? ''} pro={Boolean(comment.author_pro)} size={13} />{#if comment.author_pro}<ProBadge />{/if}
      {:else}
        <strong><bdi dir="auto">{comment.author}</bdi></strong><RoleStar role={comment.author_role ?? ''} pro={Boolean(comment.author_pro)} size={13} />{#if comment.author_pro}<ProBadge />{/if}
      {/if}
    {/snippet}

    {#snippet commentImages(comment: any)}
      {#if comment.images?.length}
        <div class="community-images">
          {#each comment.images as image (image)}
            {#if failedCommentImages[image]}
              <p class="image-fallback">{comment.image_failed_text || 'تصویر باز نشد؛ دیدن مستقیم تصویر'} — <a href={image} target="_blank" rel="noopener noreferrer nofollow">باز کردن تصویر</a></p>
            {:else}
              <a class="community-image" href={image} target="_blank" rel="noopener noreferrer nofollow">
                <img src={image} alt="تصویر پیوست" loading="lazy" decoding="async"
                     referrerpolicy="no-referrer" onerror={() => markCommentImageFailed(image)} />
              </a>
            {/if}
          {/each}
        </div>
      {/if}
    {/snippet}

    {#snippet commentCard(comment: any)}
      <p class="comment-head">{@render authorName(comment)}
        {#if comment.rating}<span class="comment-rating" title="امتیاز این کاربر به همین مطلب">{fa(comment.rating)} از ۵</span>{/if}
        {#if comment.pinned}<span class="pin-state" title="سنجاق شده به بالای نظر ها">سنجاق شده</span>{/if}
        {#if comment.private}
          <span class="private-state"
                title={comment.visible_to ? `این نظر فقط برای ${comment.visible_to} دیده می شه` : 'این نظر خصوصیه'}>خصوصی</span>
        {/if}
        <small class="muted">{faDate(comment.created_at)}</small>
        <CommentStar count={comment.star_count ?? 0} active={Boolean(comment.starred_by_me)}
                     disabled={!signedIn} size={13} onToggle={() => toggleStar(comment)} />
      </p>
      <p class="comment-body">{comment.body}</p>
      {@render commentImages(comment)}
      {#if comment.video}
        <div class="comment-video">
          {#if openCommentVideo[comment.id]}
            <div class="video-frame">
              <iframe src={comment.video.embed} title={`ویدیوی این نظر در ${comment.video.provider_label}`}
                      loading="lazy" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"
                      allow="fullscreen; picture-in-picture; encrypted-media"></iframe>
            </div>
          {:else}
            <button type="button" class="video-cover small" onclick={() => (openCommentVideo[comment.id] = true)}>
              <span class="video-play"><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/play.png" width="16" height="16" alt="" aria-hidden="true" /></span>
              <span class="video-cover-text">ویدیوی این نظر · {comment.video.provider_label}</span>
            </button>
          {/if}
          <a class="video-fallback" href={comment.video.url} target="_blank" rel="noopener noreferrer nofollow">
            {openVideoLabel(comment.video.provider)}
          </a>
        </div>
      {/if}
      {#if comment.replies?.length}
        <button class="link-btn" type="button" onclick={() => (openReplies[comment.id] = !openReplies[comment.id])}>
          دیدن نظر ها ({comment.replies.length.toLocaleString('fa-IR')})
        </button>
        {#if openReplies[comment.id]}
          <ul class="replies">
            {#each comment.replies as reply (reply.id)}
              <li>
                <p class="reply-head">{@render authorName(reply)}{#if reply.rating}<span class="comment-rating" title="امتیاز این کاربر به همین مطلب">{fa(reply.rating)} از ۵</span>{/if}{#if reply.private}<span class="private-state">خصوصی</span>{/if}
                  <CommentStar count={reply.star_count ?? 0} active={Boolean(reply.starred_by_me)}
                               disabled={!signedIn} size={12} onToggle={() => toggleStar(reply)} />
                </p>
                <p>{reply.body}</p>
                {@render commentImages(reply)}
                {#if reply.video}
                  <div class="comment-video">
                    {#if openCommentVideo[`r${reply.id}`]}
                      <div class="video-frame">
                        <iframe src={reply.video.embed} title={`ویدیوی این پاسخ در ${reply.video.provider_label}`}
                                loading="lazy" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"
                                allow="fullscreen; picture-in-picture; encrypted-media"></iframe>
                      </div>
                    {:else}
                      <button type="button" class="video-cover small" onclick={() => (openCommentVideo[`r${reply.id}`] = true)}>
                        <span class="video-play"><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/play.png" width="16" height="16" alt="" aria-hidden="true" /></span>
                        <span class="video-cover-text">ویدیوی این پاسخ · {reply.video.provider_label}</span>
                      </button>
                    {/if}
                    <a class="video-fallback" href={reply.video.url} target="_blank" rel="noopener noreferrer nofollow">
                      {openVideoLabel(reply.video.provider)}
                    </a>
                  </div>
                {/if}
              </li>
            {/each}
          </ul>
        {/if}
      {/if}
      {#if (signedIn && !commentMuted) || staff}
        <div class="comment-actions">
          {#if signedIn && !commentMuted}
            <button class="link-btn" type="button" onclick={() => (replyTo = replyTo === comment.id ? null : comment.id)}>پاسخ</button>
          {/if}
          {#if staff}
            <button class="link-btn pin-btn" type="button" onclick={() => togglePin(comment)}>
              {comment.pinned ? 'برداشتن سنجاق' : 'سنجاق'}
            </button>
          {/if}
        </div>
        {#if replyTo === comment.id}
          <form class="reply-form" onsubmit={(event) => { event.preventDefault(); sendComment(comment.id); }}>
            <input bind:value={replyBody} maxlength="2000" placeholder="پاسخ تو…" aria-label="متن پاسخ" />
            <button class="btn small" type="submit" disabled={busy || retryLeft > 0 || !replyBody.trim() || !wordsOk(replyWords)}>
              {retryLeft > 0 ? `${retryLeft.toLocaleString('fa-IR')} ثانیه` : 'بفرست'}
            </button>
          </form>
          <p class="word-count" aria-live="polite">{fa(replyWords)} از ۱۲۰ کلمه{#if !wordsOk(replyWords)} · {wordReason(replyWords)}{/if}</p>
        {/if}
      {/if}
    {/snippet}

    {#if commentsLoading}
      <div class="comment-list" aria-busy="true">
        {#each [1, 2] as row (row)}
          <div class="comment-skeleton">
            <span class="skeleton line short"></span>
            <span class="skeleton line"></span>
            <span class="skeleton line"></span>
          </div>
        {/each}
      </div>
    {:else if comments.length}
      {#if pinnedComments.length}
        <div class="pinned-block" aria-label="نظر های سنجاق شده">
          <p class="pinned-title">نظر سنجاق شده</p>
          <ul class="comment-list pinned-list">
            {#each pinnedComments as comment (comment.id)}
              <li>{@render commentCard(comment)}</li>
            {/each}
          </ul>
        </div>
      {/if}
      {#if flowComments.length}
        <ul class="comment-list">
          {#each flowComments as comment (comment.id)}
            <li>{@render commentCard(comment)}</li>
          {/each}
        </ul>
      {/if}
    {:else}
      <div class="empty-state ic-comment"><p>هنوز نظری ثبت نشده</p></div>
    {/if}
    {#if signedIn && commentMuted}
      <p class="muted">نوشتن نظر برای این حساب موقتاً بسته شده؛ خوندن و امتیاز دادن آزاده</p>
    {:else if signedIn}
      <form class="comment-form" onsubmit={(event) => { event.preventDefault(); sendComment(null); }}>
        <!-- Honeypot: a real visitor never sees or fills this. -->
        <div class="hp" aria-hidden="true">
          <label for="dl-website">وب سایت</label>
          <input id="dl-website" bind:value={honeypot} tabindex="-1" autocomplete="off" maxlength="200" />
        </div>
        <input type="hidden" name="form_token" value={formToken} />
        <input bind:value={commentBody} maxlength="2000" placeholder="نظرت رو بنویس…" aria-label="متن نظر" />
        <button class="btn" type="submit" disabled={busy || retryLeft > 0 || !commentBody.trim() || !wordsOk(commentWords)}>
          {retryLeft > 0 ? `${retryLeft.toLocaleString('fa-IR')} ثانیه صبر کن` : 'بفرست'}
        </button>
      </form>
      <!-- «فقط برای یک نفر»: the same comment, readable by exactly one account -->
      <div class="private-row" class:is-on={privateMode}>
        <Switch bind:checked={privateMode} label="فقط برای یک نفر"
                onchange={() => { if (!privateMode) resetPrivate(); }} />
        {#if privateMode}
          <input class="private-input" bind:value={privateUsername} oninput={onTargetInput}
                 maxlength="32" placeholder="اسم کاربری، مثل the34kip" aria-label="اسم کاربریِ کسی که این نظر رو می بینه"
                 dir="ltr" autocomplete="off" spellcheck="false" />
          <span class="private-verdict" aria-live="polite">
            {#if targetState === 'checking'}داره می گرده…
            {:else if targetState === 'found'}✓ <bdi dir="auto">{targetName}</bdi>
            {:else if targetState === 'missing'}کاربری با این اسم پیدا نشد
            {:else if targetState === 'error'}اسم رو نشد چک کرد؛ یه بار دیگه بزن
            {:else}فقط همین یک نفر این نظر رو می بینه.{/if}
          </span>
        {/if}
      </div>
      <p class="word-count" aria-live="polite">{fa(commentWords)} از ۱۲۰ کلمه{#if !wordsOk(commentWords)} · {wordReason(commentWords)}{/if}</p>
      <p class="muted small comment-hint">لینک عکس یا گیف زیر نظر نمایش داده می شه؛ لینک آپارات یا یوتیوب پخش می شه و بقیهٔ لینک های ویدیویی برداشته می شن</p>
    {:else}
      <p class="muted">برای ستاره دادن و نظر نوشتن یه ورود کوچیک لازمه؛ <a class="link" href="/auth">وارد شو</a>.</p>
    {/if}
  </section>

  <DownloadSoon bind:open={downloadSoon} />

  <footer class="copyright">Copyright by Ritro™</footer>
</section>

<style>
  /* Release 78: Pro-only look. Square, no borders or shadows; the background sits behind
     all content with a plain dark overlay so text stays readable. */
  .dl-page{position:relative}
  .dl-page.has-pro-look{background-color:transparent}
  .game-ach-note{margin:0 0 var(--s2);font-size:var(--fs-cap)}
  .pro-page-bg{position:absolute;top:0;bottom:0;left:50%;width:100vw;transform:translateX(-50%);z-index:0;overflow:hidden;pointer-events:none;background:var(--paper)}
  .pro-page-bg img{width:100%;height:100%;object-fit:cover;display:block;opacity:.55}
  .pro-page-overlay{position:absolute;inset:0;background:var(--k-56)}
  .dl-page.has-pro-look > :not(.pro-page-bg):not(.dl-pin){position:relative;z-index:1}
  .dl-page.has-pro-look .dl-kind{background:var(--accent);color:var(--accent-ink)}
  .dl-page.has-pro-look .dl-cover-rating{background:var(--accent);color:var(--accent-ink)}
  .dl-page.has-pro-look .btn:not(.secondary){background:var(--accent);color:var(--accent-ink)}
  .dl-page.has-pro-look .dl-updates-tab:hover{color:var(--accent)}
  .dl-page.pro-hide-logo .copyright{display:none}
  .share-row{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin:var(--s3) 0}
.downloads-head{display:flex;align-items:baseline;justify-content:space-between;gap:var(--s3);flex-wrap:wrap}
.box-note{margin:0 0 var(--s3);font-size:var(--fs-cap);color:var(--w-56);line-height:1.8}
.downloads-guide{font-size:var(--fs-cap);color:var(--w-72);border-bottom:0;min-height:28px;display:inline-flex;align-items:center}
.downloads-guide:hover{color:var(--ink)}
  .share-row .share-btn{text-decoration:none}
  .comment-author{color:inherit;text-decoration:none;font-weight:700}
  .comment-author:hover{color:var(--accent)}
  .private-state{font-size:var(--fs-cap);border:0;border-radius:0;padding:1px 7px;color:var(--w-56)}
  .private-row{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin:var(--s2) 0 0;font-size:var(--fs-cap)}
  .comment-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
  .comment-avatar{
    width:26px;height:26px;flex:none;border-radius:0;overflow:hidden;background:var(--paper);
    color:var(--paper);display:grid;place-items:center;font-family:var(--face-display);
    font-weight:800;font-size:var(--fs-cap);line-height:1;
  }
  .comment-avatar img{width:100%;height:100%;object-fit:cover;display:block}
  .private-input{min-width:190px;padding:6px 10px;color:var(--ink);font:inherit}
  .private-verdict{color:var(--w-56)}
  .private-row.is-on .private-verdict{color:var(--w-72)}
  .crumb{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:var(--fs-cap);color:var(--w-56);margin:0 0 16px}
  .crumb a{color:var(--w-56);text-decoration:none}
  .crumb a:hover{color:var(--ink);text-decoration:underline;text-underline-offset:3px;font-weight:inherit}
  .crumb-sep{color:var(--w-56)}
  .crumb-here{color:var(--w-56);max-width:46ch;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .crumb-back{display:inline-flex;align-items:center;gap:4px;color:var(--ink)}

/* One listing: the page head repeats the card's own composition, then gallery, body,
   requirements as a two-column definition list, download parts as a numbered list with a
   single primary action, patch notes as a quiet timeline, and the comments as a thread. */
.dl-page{max-width:var(--content)}
.dl-actions{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin:0 0 var(--s3)}
.dl-action-download{background:var(--accent);color:var(--accent-ink);font-weight:700}
.dl-hero-rating{display:grid;gap:2px;margin-top:var(--s2)}
.dl-hero-rating .signin-line{margin-top:2px}

/* the head of the page: cover, the whole identity block, the bookmark */
.dl-hero{
  display:grid;grid-template-columns:auto minmax(0,1fr);gap:var(--s4);align-items:start;
  padding:var(--s4);border:0;border-radius:0;
  background:var(--surface-2);margin:0 0 var(--s3);
}
.dl-ai-badge{display:inline-flex;align-items:center;background:var(--accent);color:var(--accent-ink);font-family:var(--face-display);font-weight:800;font-size:var(--fs-cap);line-height:1.5;padding:2px 8px;border-radius:0}
.dl-paid-badge{display:inline-flex;align-items:center;background:var(--accent);color:var(--accent-ink);font-family:var(--face-display);font-weight:800;font-size:var(--fs-cap);line-height:1.5;padding:2px 8px;border-radius:0;white-space:nowrap}
.paid-buy{display:grid;gap:12px;justify-items:start}
.paid-buy-line{margin:0;color:var(--ink);font-size:var(--fs-meta);line-height:1.9}
.paid-buy-btn{display:inline-flex;align-items:center;justify-content:center}
.dl-cover{
  position:relative;width:128px;height:128px;flex:none;border-radius:0;overflow:hidden;
  background:var(--paper);border:0;display:block;
}
.dl-cover img{width:100%;height:100%;object-fit:contain;object-position:center;background:var(--paper);display:block}
/* the solid rating plate on the cover's corner, the same on every width (release41) */
.dl-cover-rating{
  display:inline-flex;align-items:center;position:absolute;inset-inline-start:0;bottom:0;z-index:2;
  background:var(--accent);color:var(--accent-ink);border-radius:0 ;
  font-family:var(--face-display);font-weight:800;font-size:var(--fs-cap);line-height:1;padding:5px 8px;
  white-space:nowrap;
}
.dl-cover-blank{
  display:grid;place-items:center;height:100%;
  font-family:var(--face-display);font-weight:800;font-size:var(--fs-h1);color:var(--k-56);
}
.dl-seo-lead{margin:2px 0 4px;font-size:var(--fs-cap);color:var(--w-56);line-height:1.8}
.dl-headings{display:grid;gap:3px;min-width:0;align-content:start}
.dl-title-row{display:flex;align-items:flex-start;justify-content:space-between;gap:var(--s3);min-width:0}
.dl-title-row .title{flex:1 1 auto;min-width:0}
.dl-title-row .save-wrap{flex:none;margin-top:2px}
.dl-game{margin:6px 0 4px}
.related-game{display:block;margin:4px 0 2px}
.title{
  font-family:var(--face-display);font-size:var(--fs-h1);margin:0;
  line-height:1.3;letter-spacing:0;overflow-wrap:anywhere;
}
.dl-publisher{
  margin:0;font-size:var(--fs-cap);font-weight:700;letter-spacing:.14em;text-transform:uppercase;
  color:var(--w-56);font-family:var(--face-display);
}
.dl-version{margin:0;font-size:var(--fs-cap);color:var(--w-56)}
.dl-meta{display:flex;align-items:center;flex-wrap:wrap;gap:2px 6px;margin:0;font-size:var(--fs-cap);color:var(--w-72);line-height:1.7}
.dl-badges{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s2)}
/* the kind badge: a solid soft-white plate, square, the same on every width (release41) */
.dl-kind{
  display:inline-flex;align-items:center;background:var(--accent);border:0;
  color:var(--accent-ink,var(--paper));border-radius:0 ;padding:4px 8px;line-height:1.2;
  font-size:var(--fs-cap);font-weight:800;min-height:22px;
}
.dl-updates-tab{
  display:inline-flex;align-items:center;gap:5px;font-size:var(--fs-cap);color:var(--w-72);
  border-bottom:0;padding-bottom:1px;
}
.dl-updates-tab:hover{color:var(--ink)}
.save-wrap{display:inline-flex;flex:none}

.rating-row{display:flex;flex-direction:column;gap:var(--s1);margin:0 0 var(--s3)}
.lead{font-size:var(--fs-body);line-height:var(--lh-body);margin:0 0 var(--s3);max-width:var(--measure);color:var(--w-80)}

/* the cover column: the artwork, then the platform logos in a row under it */
.dl-art{display:grid;gap:7px;justify-items:start;flex:none}
.dl-plat{display:flex;align-items:center;gap:5px;flex-wrap:wrap;max-width:128px}
.plat{
  width:22px;height:22px;display:grid;place-items:center;padding:0;cursor:pointer;
  border:0;border-radius:0;background:var(--surface-2);overflow:hidden;flex:none;
}
.plat img{width:100%;height:100%;object-fit:contain;display:block}
.plat-letter{font-size:var(--fs-cap);font-weight:800;color:var(--w-56);line-height:1;font-family:var(--face-display)}
.plat.is-inert{opacity:.45;cursor:default}
.plat:focus-visible{outline:2px solid var(--ink);outline-offset:1px}

/* the sources: small logo + name pairs, each its own link, wrapping on a phone */
.dl-sources{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap;margin:0 0 var(--s3);font-size:var(--fs-cap)}
.dl-sources-label{color:var(--w-38)}
.dl-source{display:inline-flex;align-items:center;gap:5px;color:var(--w-72);min-width:0}
.dl-source span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dl-source img{height:20px;width:auto;max-width:72px;object-fit:contain;aspect-ratio:auto;background:var(--paper);flex:none}
.dl-source:hover{color:var(--ink)}
.dl-sep{color:var(--w-38)}

/* editions and DLCs, as an accordion (release33): one row per build — the platform, its
   crack, the version, the size and the part count — and the open row's numbered parts sit
   under it in place. A closed row keeps no parts in the page at all. */
.editions{margin:0 0 var(--s4);padding-top:var(--s3);border-top:0}
.dsk-downloads-box{min-width:0}
.dsk-ed-eyebrow{flex:none}
.editions-head{display:flex;align-items:baseline;justify-content:space-between;gap:var(--s3);flex-wrap:wrap;margin-bottom:var(--s2)}
.editions-head h2{font-size:var(--fs-h3);margin:0}
.anchor{display:block;height:0}
.acc-section,.acc-head{scroll-margin-top:calc(var(--header-h) + var(--s4))}
.acc{list-style:none;margin:0;padding:0;display:grid;gap:var(--s1)}
.acc-item{border:0;border-radius:0;background:transparent;overflow:hidden}
.acc-item.is-open{background:var(--surface-3)}
.acc-h{margin:0;font:inherit;display:block}
.acc-head{
  display:grid;grid-template-columns:54px minmax(0,1fr) 20px;align-items:center;gap:var(--s2);
  width:100%;text-align:start;padding:10px 12px;min-height:54px;
  border:0;background:none;color:inherit;cursor:pointer;
}
.acc-head:hover{background:var(--surface-2)}
.acc-item.is-open .acc-head:hover{background:transparent}
.acc-head:focus-visible{outline:2px solid var(--ink);outline-offset:-2px}
.acc-plat{
  font-size:var(--fs-cap);line-height:1.7;color:var(--w-56);white-space:nowrap;text-align:center;
  border:0;border-radius:0;padding:1px 0;
}
.acc-main{display:grid;gap:2px;min-width:0}
.acc-title{
  display:flex;align-items:center;gap:8px;min-width:0;
  font-size:var(--fs-meta);font-weight:700;color:var(--ink);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
}
.acc-kind{flex:none;font-size:var(--fs-cap);line-height:1.7;color:var(--w-72);border:0;border-radius:0;padding:0 6px}
.acc-meta{
  display:flex;align-items:center;flex-wrap:wrap;gap:2px 6px;
  font-size:var(--fs-cap);color:var(--w-38);font-variant-numeric:tabular-nums;
}
.acc-meta span+span:before{content:"·";margin-inline-end:6px;color:var(--w-24)}
.acc-chev{display:grid;place-items:center;color:var(--w-56);transition:transform .16s ease}
.acc-item.is-open .acc-chev{transform:rotate(180deg)}
.acc-panel{padding:0 12px 12px;border-top:0}
.acc-panel[hidden]{display:none}
.acc-notes{margin:10px 0 0}
.acc-parts{margin-top:10px}
.acc-empty{margin:10px 0 0}
.dl-active{margin:0 0 var(--s2);font-size:var(--fs-cap);color:var(--w-56)}
.dl-active strong{color:var(--ink);font-weight:700}
.dl-active-meta{color:var(--w-38)}


/* gallery: one main frame, then the strip */
.gallery{display:grid;gap:var(--s2);margin-bottom:var(--s4)}
.gallery-tabs{display:flex;gap:var(--s1)}
.gallery-tab{display:inline-flex;align-items:center;gap:5px;padding:6px 12px;border:0;border-radius:0;background:var(--surface-2);color:var(--w-72);font:inherit;font-size:var(--fs-cap);cursor:pointer}
.gallery-tab small{color:var(--w-38);font-size:var(--fs-cap)}
.gallery-tab.is-active{background:var(--accent);color:var(--accent-ink);font-weight:800}
.video-main{margin:0;border:0;background:transparent;overflow:visible}
.video-frame{position:relative;width:100%;aspect-ratio:16/9;background:var(--paper);border:0;border-radius:0;overflow:hidden}
.video-frame iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.video-cover{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;width:100%;height:100%;border:0;background:var(--ink);color:var(--paper);font:inherit;cursor:pointer}
.video-cover.small{position:static;width:100%;height:auto;padding:14px;border:0;border-radius:0;background:var(--surface-2);color:var(--ink);flex-direction:row}
.video-cover.small:hover{background:var(--surface-3)}
.video-cover.small .video-play{background:var(--accent);color:var(--accent-ink)}
.video-play{display:grid;place-items:center;width:44px;height:44px;border:0;border-radius:0}
.video-cover.small .video-play{width:30px;height:30px;border-radius:0}
.video-cover-text{font-size:var(--fs-cap);letter-spacing:.02em}
.video-caption{margin:6px 0 0;font-size:var(--fs-cap);color:var(--w-56);display:flex;gap:6px;flex-wrap:wrap}
.video-caption a{color:var(--w-72)}
.comment-video{display:grid;gap:6px;margin:8px 0}
.video-fallback{font-size:var(--fs-cap);color:var(--w-56)}
.hp{position:absolute;inline-size:1px;block-size:1px;overflow:hidden;clip-path:inset(50%)}
.signin-line{margin:8px 0 0;font-size:var(--fs-cap);color:var(--w-56)}
.comment-hint{margin:6px 0 0}
.gallery-main{
  margin:0 auto;border:0;border-radius:0;overflow:hidden;
  width:82%;max-width:100%;
  aspect-ratio:16/9;background:var(--paper);
}
.gallery-main img{width:100%;height:100%;object-fit:contain;object-position:center top;background:var(--paper);display:block}
.gallery-thumbs{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:var(--s2);width:82%;margin-inline:auto}
.thumb{
  padding:0;border:0;border-radius:0;overflow:hidden;
  aspect-ratio:16/10;background:var(--paper);opacity:.55;transition:opacity .18s ease;
}
.thumb img{width:100%;height:100%;object-fit:cover;object-position:center top;background:var(--paper);display:block;transition:transform .22s var(--ease-out),filter .22s ease}
.thumb:hover{opacity:.85}
.thumb.is-active{opacity:1}
.thumb:active{transform:scale(.97)}
@media (hover:hover){
  .thumb:hover img:not(.adult-blur){transform:scale(1.07);filter:brightness(1.1)}
}
.thumb:focus-visible{outline:2px solid var(--accent);outline-offset:1px}

.body-text{border-top:0;padding-top:var(--s4);margin-bottom:var(--s4)}
.body-text p{white-space:pre-line;line-height:var(--lh-body);font-size:var(--fs-body);color:var(--w-80);margin:0;max-width:var(--measure)}

/* Release 80: the labelled promo block from the listing's source page — square, borderless. */

/* Release 79: quiet Steam facts block — square, no border, site accent (release 80). */
.steam-facts{margin:0;padding:0;background:transparent;border:0;border-radius:0}
.steam-facts-head{display:grid;gap:2px;margin-bottom:var(--s3)}
.steam-facts-head .eyebrow{color:var(--accent, var(--ink))}
.steam-facts-head h3{font-family:var(--face-display);font-size:var(--fs-h3);font-weight:800;margin:0;color:var(--ink)}
.steam-facts-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px var(--s4);margin:0 0 var(--s3);padding:0}
.steam-facts-grid > div{min-width:0;display:grid;gap:2px}
.steam-facts-grid dt{font-size:var(--fs-cap);font-weight:700;color:var(--accent, var(--ink));line-height:1.6}
.steam-facts-grid dd{margin:0;font-size:var(--fs-meta);line-height:1.8;color:var(--w-80);overflow-wrap:anywhere}
.steam-score{font-family:var(--face-display);font-weight:800;color:var(--ink)}
.steam-review-count{color:var(--w-56);font-size:var(--fs-cap)}
.steam-store-link{display:inline-flex;align-items:center;min-height:32px;padding:0 12px;background:var(--accent, var(--ink));color:var(--accent-ink);border-radius:0;font-size:var(--fs-cap);font-weight:700;line-height:1}
.steam-store-link:hover,.steam-store-link:focus-visible{filter:brightness(1.12)}

/* requirements: a definition list, label in its own column */
.req-grid{
  display:grid;grid-template-columns:1fr;gap:0;margin:0;
  border-top:0;
}
.info{display:grid;gap:var(--s3)}
.info-sub{font-size:var(--fs-h3);margin:0 0 var(--s1)}
.info .steam-facts,.info .companies,.info .tags{margin:0}
.dsk-req{min-width:0}
.dsk-span{grid-column:1/-1}
.req-block{
  display:grid;grid-template-columns:112px minmax(0,1fr);gap:var(--s3);
  align-items:start;padding:var(--s3) 0;border-bottom:0;
}
.req-block .req-label{
  font-size:var(--fs-meta);font-weight:700;margin:0;color:var(--w-72);line-height:var(--lh-body);
}
.pre{white-space:pre-line;font-size:var(--fs-meta);line-height:var(--lh-body);color:var(--w-80);margin:0}

.companies{display:flex;gap:var(--s2);flex-wrap:wrap;margin:0}
.companies .info-sub{flex:1 1 100%;margin:0}
.company{
  display:flex;align-items:center;gap:var(--s2);border:0;
  border-radius:0;padding:8px 12px;color:var(--ink);
}
.company img{max-height:30px;height:auto;width:auto;max-width:160px;object-fit:contain;aspect-ratio:auto;background:transparent}
.company-letter{display:inline-grid;place-items:center;width:26px;height:26px;background:var(--bone);color:var(--ink);font-family:var(--face-display);font-weight:800;font-size:var(--fs-cap);line-height:1}
.company span{font-size:var(--fs-cap)}

/* download parts: a numbered list, one primary action, the address itself under it */
.downloads{border:0;border-radius:0;padding:var(--s4);margin-bottom:var(--s4);background:var(--surface-step)}
.dl-pin{display:none}
.downloads h2{font-size:var(--fs-h3);margin:0 0 var(--s3)}
.parts{list-style:none;margin:0;padding:0;display:grid;gap:0;counter-reset:part}
.parts li{
  display:grid;grid-template-columns:24px minmax(0,1fr) auto;gap:4px var(--s3);
  align-items:center;padding:10px 0;border-top:0;
}
.parts li:first-child{border-top:0}
.parts li:before{
  counter-increment:part;content:counter(part);
  grid-row:1/span 3;align-self:start;
  width:20px;height:20px;display:grid;place-items:center;
  border:0;border-radius:0;
  font-size:var(--fs-cap);font-weight:700;color:var(--w-56);font-variant-numeric:tabular-nums;
}
.part-main{grid-column:2;display:flex;align-items:center;justify-content:space-between;gap:var(--s3);flex-wrap:wrap;min-width:0;width:100%}
.part-label{font-size:var(--fs-meta);color:var(--ink);min-width:0;overflow-wrap:anywhere}
.part-name{display:inline-flex;align-items:baseline;flex-wrap:wrap;gap:2px 8px;min-width:0}
.part-size{font-size:var(--fs-cap);color:var(--w-56);white-space:nowrap;font-variant-numeric:tabular-nums}
.part-btn{
  display:inline-flex;align-items:center;justify-content:center;gap:6px;
  min-height:34px;padding:0 14px;border-radius:0;font-size:var(--fs-cap);font-weight:700;
  border:0;color:var(--ink);background:transparent;white-space:nowrap;
  transition:background .14s ease,filter .14s ease,transform .12s ease;
}
.part-btn:active{transform:scale(.96)}
.part-btn:hover{background:var(--surface-2)}
button.part-btn{font-family:inherit;cursor:pointer;appearance:none}
button.part-btn:disabled{opacity:.5;cursor:default}
.part-btn.primary{background:var(--accent);color:var(--accent-ink);min-height:36px}
.part-btn.primary:hover{background:var(--accent);filter:brightness(1.12)}
.part-url{
  grid-column:2;font-size:var(--fs-cap);color:var(--w-38);overflow:hidden;text-overflow:ellipsis;
  white-space:nowrap;direction:ltr;text-align:left;justify-self:start;max-width:100%;
}
.part-url:hover{color:var(--accent)}
.parts li :global(.report) {grid-column:2 / -1;grid-row:2;justify-self:end}
.game-ach-more{margin-top:var(--s3);min-height:34px}
.part-copy{display:inline-flex;align-items:center;gap:5px;min-height:30px;padding:0 10px;background:var(--surface-3);color:var(--w-72);font-size:var(--fs-cap);white-space:nowrap;cursor:pointer}
.parts li > .part-copy{grid-column:3;grid-row:1;justify-self:end;min-height:32px}
.part-copy:hover{color:var(--ink)}
.crack-group{display:grid;gap:6px;margin:0 0 14px}
.crack-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:7px 10px;background:var(--surface-2);border:1px solid var(--gd-line,var(--line))}
.crack-title{font-family:var(--face-title);font-weight:800;font-size:var(--fs-h3);color:var(--ink)}
.crack-meta{font-size:var(--fs-cap);color:var(--w-56)}
.crack-copy{margin-inline-start:auto}
.item-report{display:flex;align-items:center;gap:var(--s3);flex-wrap:wrap;margin-top:var(--s3);padding-top:var(--s3);border-top:0}
.full-form{font-size:var(--fs-cap);color:var(--w-38);border-bottom:0}
.full-form:hover{color:var(--w-80)}
.copy-row{display:flex;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s3)}
.copy-note{font-size:var(--fs-cap);margin:var(--s2) 0 0;color:var(--w-56)}
.small{font-size:var(--fs-cap)}

.tags{display:flex;gap:var(--s1);flex-wrap:wrap;align-items:center;margin:0}
.tags .info-sub{flex:1 1 100%;margin:0}
.tag{
  border:0;border-radius:0;min-height:30px;
  display:inline-flex;align-items:center;padding:0 11px;font-size:var(--fs-cap);color:var(--w-80);
}
.tag:hover{color:var(--ink)}
.tag-pending{color:var(--w-56);cursor:help;gap:5px}

/* patch notes: a timeline, dates in their own column, one hairline per entry */
.updates{margin:var(--s5) 0;padding-top:var(--s4);border-top:0}
.updates-head{display:flex;align-items:baseline;justify-content:space-between;gap:var(--s3);flex-wrap:wrap;margin-bottom:var(--s3)}
.updates-head h2{display:flex;align-items:center;gap:var(--s2);font-size:var(--fs-h3);margin:0}
.feed{list-style:none;margin:0;padding:0;display:grid;gap:0;position:relative;padding-inline-start:var(--s4)}
.feed:before{
  content:"";position:absolute;inset-block:6px 14px;inset-inline-start:3px;width:1px;background:var(--w-12);
}
.feed li{position:relative;display:grid;grid-template-columns:96px minmax(0,1fr);gap:var(--s3);padding:var(--s2) 0}
.feed li:before{
  content:"";position:absolute;inset-inline-start:calc(var(--s4) * -1 + 1px);top:15px;
  width:5px;height:5px;border-radius:0;background:var(--w-38);
}
.feed-date{
  font-size:var(--fs-cap);color:var(--w-38);padding-top:3px;font-variant-numeric:tabular-nums;line-height:1.7;
}
.feed-item{min-width:0}
.feed-item h3{font-size:var(--fs-meta);margin:0 0 3px;line-height:1.8;display:flex;gap:var(--s2);flex-wrap:wrap;align-items:baseline;font-weight:700}
.feed-version{
  font-size:var(--fs-cap);color:var(--w-72);border:0;border-radius:0;
  padding:0 7px;white-space:nowrap;unicode-bidi:plaintext;line-height:1.8;
}
.feed-text{margin:0;font-size:var(--fs-meta);line-height:var(--lh-body);color:var(--w-72);white-space:pre-line}
.updates-more{display:flex;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s3)}

.related,.similar{margin:var(--s5) 0}
.related h2,.similar h2{font-size:var(--fs-h3);margin:0 0 var(--s3)}
.lrow-list{display:grid;gap:var(--s2)}

.author{font-size:var(--fs-cap);color:var(--w-56);margin:var(--s4) 0}

/* comments: a thread told by indentation alone */
.comments{border-top:0;padding-top:var(--s4);margin-top:var(--s4)}
.comments h2{display:flex;align-items:center;gap:var(--s2);font-size:var(--fs-h3);margin:0 0 var(--s3)}
.comment-list,.replies{list-style:none;margin:0;padding:0;display:grid;gap:var(--s3)}
.comment-list>li{border-bottom:0;padding-bottom:var(--s3)}
.comment-list>li:last-child{border-bottom:0;padding-bottom:0}
.comment-head{margin:0 0 3px;font-size:var(--fs-cap);display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap}
.comment-rating{
  display:inline-flex;align-items:center;gap:3px;font-size:var(--fs-cap);color:var(--w-72);
  border:0;border-radius:0;padding:0 7px;line-height:1.8;
}
.comment-body{margin:0;font-size:var(--fs-meta);line-height:var(--lh-body);color:var(--w-80);white-space:pre-line}
.community-images{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
.community-image{display:inline-block;max-width:100%;border:0;border-radius:0;overflow:hidden;background:var(--paper)}
.community-image img{display:block;max-width:100%;max-height:320px;width:auto;height:auto;object-fit:contain;background:var(--paper)}
.image-fallback{margin:0;font-size:var(--fs-cap);color:var(--w-56)}
.image-fallback a{color:var(--w-72)}
.comment-rule{margin:0 0 var(--s3);font-size:var(--fs-cap);color:var(--w-56);line-height:1.9}
.comment-head .comment-star{margin-inline-start:auto}
.pin-state{
  display:inline-flex;align-items:center;font-size:var(--fs-cap);color:var(--w-72);
  border:0;border-radius:0;padding:0 7px;line-height:1.8;
}
.pinned-block{border:0;border-radius:0;padding:var(--s3) var(--s4);margin-bottom:var(--s4);background:var(--surface-3)}
.pinned-title{margin:0 0 var(--s2);font-size:var(--fs-cap);color:var(--w-72)}
.pinned-list>li{border-bottom:0;padding-bottom:0}
.comment-actions{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap}
.pin-btn{opacity:.78}
.pin-btn:hover{opacity:1}
.word-count{margin:6px 0 0;font-size:var(--fs-cap);color:var(--w-56);font-variant-numeric:tabular-nums}
.replies{margin-top:var(--s3);padding-inline-start:var(--s4)}
.replies li{display:grid;gap:2px}
.replies p{margin:0;font-size:var(--fs-meta);color:var(--w-72);line-height:var(--lh-body)}
.reply-head{display:flex;align-items:center;gap:var(--s2);flex-wrap:wrap}
.link-btn{
  background:none;border:0;color:var(--w-72);font-size:var(--fs-cap);padding:8px 0;margin-inline-end:var(--s3);
  border-bottom:0;
}
.link-btn:hover{color:var(--ink)}
.comment-form,.reply-form{display:flex;gap:var(--s2);margin-top:var(--s3);flex-wrap:wrap}
.comment-form input,.reply-form input{flex:1;min-width:200px;min-height:var(--tap)}
.copyright{
  margin-top:var(--s6);padding-top:var(--s4);border-top:0;
  text-align:center;font-size:var(--fs-cap);color:var(--w-38);letter-spacing:.02em;
}

@media(max-width:700px){
  .dl-hero{grid-template-columns:auto minmax(0,1fr);gap:var(--s3);padding:var(--s3)}
  .dl-art{width:88px}
  .dl-plat{max-width:88px}
  .acc-head{grid-template-columns:46px minmax(0,1fr) 18px;gap:8px;padding:10px}
  .acc-title{white-space:normal}
  .acc-meta{white-space:normal}
  .dl-cover{width:88px;height:88px}
  .dl-cover-blank{font-size:var(--fs-h1)}
  .save-wrap{grid-column:1/-1;justify-self:start}
  .gallery-tabs{flex-wrap:wrap}
  .gallery-thumbs{grid-template-columns:repeat(4,minmax(0,1fr))}
  .req-block{grid-template-columns:1fr;gap:2px}
  .feed li{grid-template-columns:1fr;gap:2px}
  .feed-date{padding-top:0}
  .feed li:before{top:9px}
  .parts li{grid-template-columns:20px minmax(0,1fr)}
  .part-btn{width:100%}
  .crumb-here{max-width:100%}
  .downloads{padding:var(--s3)}
  .pinned-block{padding:var(--s3)}
  .replies{padding-inline-start:var(--s3)}
}
@media (hover:none) and (pointer:coarse){
  /* full-bleed cover hero: the cover runs edge to edge, the words sit under it */
  .dl-hero{display:block;margin-inline:-12px;padding:0 0 12px;border:0;border-radius:0;background:var(--surface-2)}
  .dl-art{display:block;width:100%}
  .dl-cover{width:100%;height:auto;aspect-ratio:16/9;border-radius:0;border:0;border-bottom:0}
  .dl-cover img{width:100%;height:100%;object-fit:cover;object-position:center top}
  .dl-cover-blank{font-size:var(--fs-h1)}
  .dl-plat{max-width:none;padding:8px 12px 0;flex-wrap:nowrap;overflow-x:auto;justify-content:flex-start}
  .dl-headings{padding:10px 12px 0}
  .dl-title-row{flex-wrap:wrap;gap:8px}
  .save-wrap{padding:0}
  /* sections read in order, one column; the downloads block keeps the soft white step */
  .downloads{background:var(--surface-step)}
  /* the download bar sticks just above the dock (dock = 50px tile + 10px bottom inset) */
  .dl-pin{
    display:flex;align-items:center;gap:10px;
    position:sticky;bottom:calc(82px + env(safe-area-inset-bottom,0px));z-index:30;
    margin:14px -12px 0;padding:8px 12px;
    background:var(--surface-3);border-top:0;border-bottom:0;
  }
  .dl-pin-label{flex:1;min-width:0;font-size:var(--fs-meta);color:var(--w-72);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .dl-pin-btn{flex:none;min-height:42px;padding:0 18px;background:var(--accent);color:var(--accent-ink);font-weight:700}
  .dl-headings{min-width:0}
  .title{font-size:var(--fs-h2)}
  .dl-badges{gap:6px}
  .dl-sources{gap:6px}
  .dl-sources-label{flex:none}
  .comment-form,.reply-form{gap:8px}
  .comment-form input,.reply-form input{flex:1 1 100%;min-width:0}
  .comment-form .btn,.reply-form .btn{flex:1 1 100%}
  .private-row{gap:8px}
  .private-input{min-width:0;flex:1 1 100%}
  .comment-head{gap:6px}
  .comment-head .comment-star{margin-inline-start:0}
  .company{max-width:100%;min-width:0}
  .company span{overflow-wrap:anywhere}
  .video-caption{font-size:var(--fs-cap)}
  .copy-row .btn{flex:1 1 auto}
  .item-report{gap:var(--s2)}
}
.comment-skeleton{display:grid;gap:var(--s2);padding:var(--s3) 0;border-bottom:0}
.comment-skeleton:last-child{border-bottom:0}

/* Phones (release26, from scratch): full-bleed square cover on top, big 24px title, rating,
   then the sticky «دانلود» bar above the dock; description, the gallery strip, the rest and
   comments after it. Desktop CSS above 640px is untouched. */
@media (hover:none) and (pointer:coarse){
  .dl-page{display:flex;flex-direction:column;width:100%}
  .dl-page > *{order:30}
  .dl-page > .crumb,.dl-page > .notice{order:0}
  .dl-page > .dl-hero{order:1}
  .dl-page > .dl-actions{order:2;margin:0 0 12px;padding:0 12px}
  .dl-page > .dl-pin{order:3}
  .dl-page > .dl-sources{order:4;padding:0 14px}
  .dl-page > .lead{order:5;margin:0 0 14px;padding:0 12px;font-size:var(--fs-body);line-height:1.9}
  .dl-page > .body-text{order:6;margin:0 12px 16px;padding-top:14px}
  .dl-page > .gallery{order:7;padding:0 12px}
  .dl-page > .downloads{order:8;margin:0 12px 16px;border-radius:0;padding:14px}
  .dl-page > .info{order:9;margin:0 12px 16px}
  .dl-page > .updates{order:10;margin:0 14px 16px}
  .dl-page > .related{order:11;margin:0 14px 16px}
  .dl-page > .author{order:12;margin:0 14px 16px}
  .dl-page > .comments{order:13;margin:0 14px 16px;padding-top:16px;border-top:0}
  .dl-page > .copyright{order:14}
  .dl-headings{gap:5px}
  .dl-badges{margin-top:6px}
  .dl-badges{margin-top:8px}
  .dl-pin{
    display:flex;align-items:center;gap:10px;position:sticky;
    bottom:calc(88px + env(safe-area-inset-bottom,0px));z-index:30;
    margin:0 -12px 12px;padding:8px 12px;
    background:var(--surface-3);border-top:0;border-bottom:0;
  }
  .dl-pin-label{flex:1;min-width:0;font-size:var(--fs-meta);color:var(--w-72);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .dl-pin-size{color:var(--w-56)}
  .dl-pin-btn{flex:none;min-height:44px;padding:0 20px;border-radius:0;background:var(--accent);color:var(--accent-ink);font-weight:700}
  .dl-pin-btn:hover{filter:brightness(1.12)}
  .gallery-main{border-radius:0}
  .gallery-thumbs{display:flex;gap:8px;width:100%;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch}
  .gallery-thumbs::-webkit-scrollbar{display:none}
  .thumb{flex:0 0 86px;aspect-ratio:16/10}
  .part-btn,.downloads .btn{min-height:44px;border-radius:0}
}
/* Phones (release33): the same reference card as the list carries the whole page — the head
   as one dark card with a square cover and a solid rating plate on its corner, each part as
   its own card with a full-width «دانلود», each edition row as a card, each comment as a
   card. Tokens only, the same 14px radius, the same faint noise as everywhere on a phone. */
@media (hover:none) and (pointer:coarse){
  /* the head card: a small 112px square cover on the start side (contain on black, solid
     rating plate on its corner), the words beside it — the same cover-as-row presentation
     the rest of the site uses (release41) */
  .dl-hero{
    display:grid;grid-template-columns:74px minmax(0,1fr);gap:12px;align-items:start;
    margin:0 0 12px ;padding:12px ;
    border:0 ;border-radius:0 ;
    background-color:var(--surface-2) ;
  }
  .dl-art{display:block;width:74px}
  .dl-cover{
    position:relative;width:74px;height:111px;aspect-ratio:2/3;border:0 ;
    border-radius:0 ;overflow:hidden;background:var(--paper);
  }
  .dl-cover img{width:100%;height:100%;object-fit:cover;object-position:center top;background:var(--paper)}
  .dl-cover-blank{font-size:var(--fs-h1)}
  .dl-cover-rating{font-size:var(--fs-cap);padding:4px 6px}
  .dl-plat{max-width:74px;padding:8px 0 0;flex-wrap:wrap;gap:5px;overflow:visible}
  .dl-headings{padding:0 ;gap:4px;min-width:0}
  .dl-title-row{display:grid;gap:8px;justify-items:start}
  .title{font-size:var(--fs-h2);line-height:1.35;font-weight:800}
  .dl-meta{font-size:var(--fs-meta);line-height:1.7}
  .dl-kind{
    background:var(--accent);color:var(--accent-ink);
    border-radius:0 ;font-size:var(--fs-cap);font-weight:800;padding:4px 8px;line-height:1;
  }
  .save-wrap{padding:0 }
  .dl-title-row{flex-wrap:wrap;gap:8px}
  .rating-row{padding:0 2px }

  /* the download block: a card per part, the number as a plate, the button full width */
  .downloads{background:transparent ;border:0 ;padding:0 ;margin:0 12px 16px }
  .downloads-head{margin-bottom:10px}
  .parts{display:grid;grid-template-columns:minmax(0,1fr);gap:10px;width:100%;min-width:0}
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
  .parts li :global(.report){grid-column:1;grid-row:auto;justify-self:start;width:100%}
  .part-url{grid-column:1;font-size:var(--fs-cap)}
  .copy-row .btn{flex:1 1 auto}

  /* editions: one dark card per build, the platform a solid plate, the title 18px bold */
  .acc{gap:10px}
  .acc-item{
    border:0 ;border-radius:0 ;
    background-color:var(--surface-2) }
  .acc-item.is-open{background-color:var(--surface-2) }
  .acc-head{grid-template-columns:58px minmax(0,1fr) 18px;gap:10px;padding:12px ;min-height:64px}
  .acc-plat{
    background:var(--accent);border:0;color:var(--accent-ink,var(--paper));border-radius:0 ;
    font-size:var(--fs-cap);font-weight:800;line-height:1;padding:5px 0;
  }
  .acc-title{font-size:var(--fs-h3);font-weight:800;white-space:normal;line-height:1.35;
    display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  .acc-kind{border:0;background:var(--accent);color:var(--accent-ink);border-radius:0 ;font-weight:800}
  .acc-meta{font-size:var(--fs-meta);color:var(--w-56)}
  .acc-panel{padding:0 12px 12px ;border-top:0}

  /* comments: each comment its own card with the avatar, the plates and the body */
  .comments{margin:0 14px 16px }
  .comment-list{gap:10px }
  .comment-list>li{
    border:0 ;border-radius:0 ;
    background-color:var(--surface-2);        padding:12px ;
  }
  .comment-avatar{border-radius:0 ;width:32px;height:32px;font-size:var(--fs-body)}
  .comment-head{font-size:var(--fs-body)}
  .comment-rating,.pin-state{
    border:0 ;background:var(--accent);color:var(--accent-ink);
    border-radius:0 ;font-size:var(--fs-cap);font-weight:800;padding:3px 7px;line-height:1;
  }
  .pinned-block{border-radius:0 ;background-color:var(--surface-3) ;background-image:none ;border:0 }
  .pinned-list>li{border:0 ;background-image:none ;background-color:transparent ;padding:0 }
  .comment-body{font-size:var(--fs-body)}
  .community-image{border-radius:0 }
}
/* release 107: the motion added above never moves for someone who asked it not to */
@media (prefers-reduced-motion:reduce){
  .thumb:active,.part-btn:active{transform:none}
  .thumb:hover img{transform:none}
}

  /* Release 123: hero art, logo and readable text on the game page */
  .dl-cover > img.dl-hero-art{object-fit:cover;object-position:center 28%;filter:saturate(.88) brightness(.72)}
  .dl-cover > img.dl-hero-logo{position:absolute;z-index:2;inset-inline-start:clamp(14px,3vw,32px);bottom:96px;width:auto;height:auto;max-width:min(46%,360px);max-height:118px;object-fit:contain;object-position:center;background:transparent;filter:drop-shadow(0 2px 10px rgba(0,0,0,.7))}
  .dl-hero-kind{position:absolute;z-index:2;top:12px;inset-inline-end:12px;padding:4px 9px;background:rgba(0,0,0,.78);border:1px solid var(--gd-line-2,#2c2c2c);color:#fff;font-family:var(--face-title);font-weight:800;font-size:clamp(16px,1.8vw,24px);line-height:1.2}
  .dl-page .body-text,.dl-page .body-text p,.dl-page .lead,.dl-page .dl-seo-lead,.dl-page .dl-meta,.dl-page .dl-version,.dl-page .dl-publisher,.dl-page .dl-badges *,.dl-page .downloads,.dl-page .downloads *,.dl-page .info,.dl-page .info *,.dl-page .updates,.dl-page .updates *,.dl-page .comments,.dl-page .comments *{font-family:'Ritro Estedad','Ritro Klavika',Tahoma,system-ui,sans-serif}
  .dl-page .body-text h2,.dl-page .downloads h2,.dl-page .info h2,.dl-page .updates h2{font-family:var(--face-title)}
  .game-ach-count{font-size:var(--fs-cap);color:var(--w-56);font-weight:400;margin-inline-start:8px}
  .game-ach-list{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px}
  .game-ach-item{display:flex;align-items:center;gap:10px;min-width:0;padding:8px;background:var(--surface-2)}
  .game-ach-ico{width:48px;height:48px;flex:none;display:grid;place-items:center;overflow:hidden;background:#0a0a0a;font-family:var(--face-display);font-weight:800;color:var(--w-56)}
  .game-ach-ico img{width:100%;height:100%;object-fit:contain}
  .game-ach-text{display:grid;gap:2px;min-width:0}
  .game-ach-text b{font-size:var(--fs-cap);color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .game-ach-text small{font-size:11px;color:var(--w-56);line-height:1.6;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  .game-ach-item.is-hidden .game-ach-ico img{filter:grayscale(1) brightness(.5)}
</style>
