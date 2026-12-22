<script lang="ts">
  /**
   * The listing form, in two places: the publishing panel (/admin/publish) and the admin
   * editor (/admin/downloads). Publishing is staff work now — the member submission form
   * and its mode are gone with the review queue for contributors.
   *
   * Three lists, all ordered, all picked from the owner's registry instead of typed:
   *   • source sites (1..6) — «از P30Day، گیم‌بانانا»,
   *   • client/platform logos (0..6) — the row under the cover,
   *   • editions (0..10) — each with its title, platform, version, size, numbered parts and
   *     password; the versions list is the top level of the downloads (release 29).
   * Images can be pasted as URLs (stored as given, first is the cover) or uploaded.
   */
  import { onMount, tick } from 'svelte';
  import { ArrowUp, ArrowDown } from 'lucide-svelte';
  import { api, steamApply, steamLookup, type SourceSite, type SteamApply, type SteamLookup } from '$lib/api';
  import type { PatchDraft } from '$lib/patches';
  import { resolveVideo, REFUSED_MESSAGE, PROVIDER_LABELS } from '$lib/video';

  const MAX_EDITIONS = 6;
  type Part = { label: string; size: string; url: string };
  type Company = { name: string; logo: string };
  type EditionDraft = {
    id?: number;
    kind: 'edition' | 'dlc';
    platform: string;
    title: string;
    version: string;
    size_label: string;
    file_format: string;
    notes: string;
    archive_password: string;
    is_default: boolean;
    parts: Part[];
  };

  const PLATFORMS: { value: string; label: string }[] = [
    { value: 'pc', label: 'کامپیوتر (PC)' },
    { value: 'android', label: 'اندروید' },
    { value: 'ios', label: 'iOS' },
    { value: 'console', label: 'کنسول' },
    { value: 'mac', label: 'مک' },
    { value: 'linux', label: 'لینوکس' },
    { value: 'other', label: 'دیگر' }
  ];

  let {
    initial = null,
    mode = 'publish',
    busy = false,
    statusOptions = null,
    kinds = [],
    sources = [],
    canApprove = false,
    canApproveTags = false,
    isPro = false,
    patches = [],
    steps = false,
    showSubmit = true,
    formId = 'listing-form',
    onstate = (_state: Record<string, any>) => {},
    onsubmit = (_payload: any) => {},
    onapplied = (_listing: any) => {}
  }: {
    initial?: any;
    mode?: 'admin' | 'publish';
    busy?: boolean;
    statusOptions?: { value: string; label: string }[] | null;
    kinds?: { value: string; label: string }[];
    /** Every registry row: sources and clients. The form splits them by kind. */
    sources?: SourceSite[];
    canApprove?: boolean;
    /** Staff and کاربر ویژه: a brand-new tag is registered approved straight away. */
    canApproveTags?: boolean;
    /** Release 78: an active Pro account sees the «ظاهر خاص» section. */
    isPro?: boolean;
    /** The saved update entries, for the admin edit form; the page reads them before opening. */
    patches?: PatchDraft[];
    /** Draw the five numbered steps of the publishing flow above the fieldsets. */
    steps?: boolean;
    /** The publishing page keeps the one primary action in its summary; this hides the form's. */
    showSubmit?: boolean;
    /** The id of the <form>, so a button elsewhere can submit it with form={formId}. */
    formId?: string;
    /** The live draft, for the summary beside the form: no request, just what is typed. */
    onstate?: (state: Record<string, any>) => void;
    onsubmit?: (payload: any) => void | Promise<any>;
    /** Called after «ذخیرهٔ اطلاعات استیم» wrote the listing, so the page can refresh its row. */
    onapplied?: (listing: any) => void | Promise<void>;
  } = $props();

  let title = $state(initial?.title ?? '');
  let kind = $state(initial?.kind ?? 'mod');
  let summary = $state(initial?.summary ?? '');
  let description = $state(initial?.description ?? '');
  let body = $state(initial?.body ?? '');
  let sourceIds = $state<number[]>((initial?.sources ?? []).map((row: any) => Number(row.id)).filter(Boolean));
  let clientIds = $state<number[]>((initial?.clients ?? []).map((row: any) => Number(row.id)).filter(Boolean));
  let sourceSiteName = $state(initial?.source_site_name ?? '');
  let sourceSiteUrl = $state(initial?.source_site_url ?? '');
  let sourceSiteLogo = $state(initial?.source_site_logo ?? '');
  let images = $state<string[]>(initial?.images?.length ? [...initial.images] : ['']);
  let requirementsMin = $state(initial?.requirements_min ?? '');
  let requirementsRecommended = $state(initial?.requirements_recommended ?? '');
  let companyName = $state(String(initial?.company?.name ?? initial?.companies?.[0]?.name ?? ''));
  let companyOptions = $state<string[]>([]);
  onMount(async () => {
    try {
      const result = await api<{ items: { name: string; name_en?: string }[] }>('/api/companies?limit=500');
      companyOptions = (result.items ?? []).map((item) => item.name).filter(Boolean);
    } catch { companyOptions = []; }
  });
  let parts = $state<Part[]>(initial?.download_parts?.length ? initial.download_parts.map((p: any) => ({ label: p.label ?? '', size: p.size ?? '', url: p.url ?? '' })) : [{ label: 'پارت ۱', size: '', url: '' }]);
  let archivePassword = $state(initial?.archive_password ?? '');
  let tags = $state<string[]>(Array.isArray(initial?.tags) ? [...initial.tags] : []);
  let tagInput = $state('');
  let contributor = $state(initial?.contributor_name ?? '');
  let sizeLabel = $state(initial?.file_size_label ?? '');
  let fileFormat = $state(initial?.file_format ?? '');
  let version = $state(initial?.version ?? '');
  let videoUrl = $state(initial?.video_url ?? '');
  let aiDeclared = $state(Boolean(initial?.ai_declared));
  // Release 117: price in Toman; empty means the listing is free.
  let priceToman = $state<string>(initial?.price_toman ? String(initial.price_toman) : '');
  // Release 78: Pro-only appearance of this listing page. Only sent when isPro; the
  // server refuses the field for a non-Pro account anyway.
  let proInit = initial?.pro_appearance && typeof initial.pro_appearance === 'object' ? initial.pro_appearance : {};
  let hideProLogo = $state(Boolean(proInit.hide_logo));
  let proAccent = $state(String(proInit.accent ?? ''));
  let proBackground = $state(String(proInit.background ?? ''));
  let proBackgroundImage = $state(String(proInit.background_image ?? ''));
  let proUploading = $state(false);
  let proUploadNote = $state('');
  const PRO_ACCENTS = [
    { value: '', label: 'پیش‌فرض (اکسنت سایت)' },
    { value: '#ABAB7C', label: 'زیتونی #ABAB7C' },
    { value: '#C9A227', label: 'طلایی #C9A227' },
    { value: '#8FA3AD', label: 'فولادی #8FA3AD' },
    { value: '#A85D5D', label: 'آجری #A85D5D' },
    { value: '#8E7CC3', label: 'بنفش #8E7CC3' }
  ];
  const PRO_BACKGROUNDS = [
    { value: '', label: 'پیش‌فرض (مشکی #000)' },
    { value: '#000000', label: 'مشکی #000000' },
    { value: '#0b0b0b', label: 'ذغالی #0b0b0b' },
    { value: '#121212', label: 'گرافیتی #121212' },
    { value: '#151515', label: 'خاکستری تیره #151515' },
    { value: '#0b1014', label: 'سرمه‌ای تیره #0b1014' }
  ];
  async function uploadProBackground(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    proUploading = true;
    proUploadNote = '';
    try {
      const body = new FormData();
      body.append('file', file);
      body.append('kind', 'background');
      const result = await api<{ image_url: string }>('/api/admin/downloads/image', { method: 'POST', body });
      proBackgroundImage = result.image_url;
      proUploadNote = 'تصویر زمینه بارگذاری شد';
    } catch (cause) {
      proUploadNote = cause instanceof Error ? cause.message : 'تصویر زمینه بارگذاری نشد؛ یه بار دیگه بزن';
    } finally {
      proUploading = false;
      input.value = '';
    }
  }
  // The patch-notes repeater: version, headline, date and plain text per entry.
  let patchRows = $state<PatchDraft[]>(
    (patches ?? []).map((row) => ({ id: row.id, version: row.version ?? '', title: row.title ?? '',
                                   body: row.body ?? '', released_at: row.released_at ?? '' }))
  );
  // The editions repeater: platform builds and DLCs, each with its own parts. The order of
  // this list is the order the site shows; the up/down buttons are the whole reordering.
  let editionRows = $state<EditionDraft[]>((initial?.editions ?? []).map((row: any) => ({
    id: row.id,
    kind: row.kind === 'dlc' ? 'dlc' : 'edition',
    platform: row.platform ?? 'pc',
    title: row.title ?? '',
    version: row.version ?? '',
    size_label: row.size_label ?? '',
    file_format: row.file_format ?? '',
    notes: row.notes ?? '',
    archive_password: row.archive_password ?? '',
    is_default: Boolean(row.is_default),
    parts: (row.download_parts ?? []).length
      ? row.download_parts.map((p: any) => ({ label: p.label ?? '', size: p.size ?? '', url: p.url ?? '' }))
      : [{ label: 'پارت ۱', size: '', url: '' }]
  })));
  // One default per (platform, kind): the server refuses a second one, so say it while typing.
  const defaultClash = $derived.by(() => {
    const seen = new Set<string>();
    for (const row of editionRows) {
      if (!row.is_default) continue;
      const key = `${row.platform}:${row.kind}`;
      if (seen.has(key)) return 'برای هر پلتفرم فقط یک نسخه می‌تواند پیش‌فرض باشد؛ تیک پیش‌فرض یکی را بردار.';
      seen.add(key);
    }
    return '';
  });
  let status = $state(initial?.status ?? (mode === 'publish' && canApprove ? 'approved' : 'pending'));
  let moderationNote = $state(initial?.moderation_note ?? '');
  let pinned = $state<string>((initial?.pinned_related ?? []).join(', '));
  // «این ماد برای کدام بازی است؟»: the explicit mod -> game relation, picked from published
  // games by title search. Empty means no explicit link (shared-tag fallback still works).
  let gameId = $state<number | null>(initial?.game_listing_id ?? initial?.related_game?.id ?? null);
  let gameTitle = $state<string>(initial?.related_game?.title ?? '');
  let gameQuery = $state('');
  let gameResults = $state<{ id: number; title: string; slug: string }[]>([]);
  let gameSearchNote = $state('');
  let gameTimer: ReturnType<typeof setTimeout> | null = null;

  async function loadGames(text: string) {
    try {
      const result = await api<{ items: { id: number; title: string; slug: string }[] }>(
        `/api/downloads?kind=game&limit=20&q=${encodeURIComponent(text.trim())}`);
      gameResults = result.items ?? [];
      gameSearchNote = gameResults.length ? '' : 'بازی‌ای با این اسم پیدا نشد';
    } catch (cause) {
      gameSearchNote = cause instanceof Error ? cause.message : 'فهرست بازی‌ها نیومد';
    }
  }
  function onGameSearch(event: Event) {
    gameQuery = (event.currentTarget as HTMLInputElement).value;
    if (gameTimer) clearTimeout(gameTimer);
    gameTimer = setTimeout(() => loadGames(gameQuery), 220);
  }
  function pickGame(row: { id: number; title: string }) {
    gameId = Number(row.id);
    gameTitle = row.title;
    gameQuery = '';
    gameResults = [];
    gameSearchNote = '';
  }
  function clearGame() {
    gameId = null;
    gameTitle = '';
    gameQuery = '';
    gameResults = [];
    gameSearchNote = '';
  }
  // «دریافت از استیم» (release 68): an App ID or store link. The fetch fills the empty
  // fields from Steam; the save calls the server to store the Steam App ID and build the
  // square cover from the game's own Steam art and logo.
  let steamInput = $state(initial?.steam_appid ? String(initial.steam_appid) : '');
  let steamBusy = $state<'' | 'lookup' | 'apply'>('');
  let steamNote = $state('');
  let steamError = $state('');
  let steamForce = $state(false);
  const listingId = $derived(initial?.id ? Number(initial.id) : null);
  let uploadNote = $state('');
  let uploading = $state(false);
  // Release 50: per-field validation. Errors appear after the first submit attempt and
  // update live while typing; a server 422 is mapped back to its own field.
  let attempted = $state(false);
  let lastIntent = $state(mode === 'publish' ? 'publish' : 'save');
  let serverError = $state<{ key: string; message: string }>({ key: '', message: '' });
  let suggestions = $state<{ id: number; name: string; slug: string; usage_count: number; approved: boolean }[]>([]);
  let suggestNote = $state('');
  let suggestTimer: ReturnType<typeof setTimeout> | null = null;
  let pendingFromServer = $state<string[]>(Array.isArray(initial?.tags_pending) ? [...initial.tags_pending] : []);

  const kindList = $derived(kinds.length ? kinds : [
    { value: 'mod', label: 'مود' }, { value: 'game', label: 'بازی' },
    { value: 'localization', label: 'فارسی‌ساز' }, { value: 'featured', label: 'پیشنهادی' },
    { value: 'tool', label: 'ابزار' }
  ]);
  // One registry, two kinds: the source picker never offers a Steam logo, and the client
  // picker never offers a download site.
  const sourceOptions = $derived((sources ?? []).filter((row) => row.kind !== 'client' && row.is_active !== false));
  const clientOptions = $derived((sources ?? []).filter((row) => row.kind === 'client' && row.is_active !== false));
  const byId = $derived(new Map((sources ?? []).map((row) => [Number(row.id), row])));
  const pickedSources = $derived(sourceIds.map((id) => byId.get(id)).filter(Boolean) as SourceSite[]);
  const pickedClients = $derived(clientIds.map((id) => byId.get(id)).filter(Boolean) as SourceSite[]);
  const clientPlatform = (client: SourceSite) => client.platform ?? '';

  function addImage() { if (images.length < 6) images = [...images, '']; }
  function removeImage(index: number) { images = images.filter((_, i) => i !== index); }
  function moveImage(index: number, direction: -1 | 1) {
    const next = [...images];
    const target = index + direction;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target], next[index]];
    images = next;
  }
  function addPart() { parts = [...parts, { label: `پارت ${parts.length + 1}`, size: '', url: '' }]; }
  /** Default labels («پارت N») follow the row's position; a custom label is left alone. */
  function renumberDefaultLabels(rows: Part[]): Part[] {
    let changed = false;
    const next = rows.map((part, index) => {
      const trimmed = (part.label ?? '').trim();
      if (!trimmed || /^پارت\s*[0-9\u06F0-\u06F9]+$/.test(trimmed)) {
        const label = `پارت ${index + 1}`;
        if (part.label !== label) { changed = true; return { ...part, label }; }
      }
      return part;
    });
    return changed ? next : rows;
  }
  /** Inline URL check mirroring the server's own message, so a typo is caught before save.
   *  A bare host/path (example.com/file.zip) is accepted and read as https by the server. */
  function urlProblem(url: string): string {
    const value = (url ?? '').trim();
    if (!value) return '';
    if (/\s/.test(value)) return 'لینک نباید فاصله داشته باشد.';
    // A file hosted by the site itself (release 77): stored under /data/downloads/ and
    // served only through a short-lived signed link, never as a direct address on the page.
    if (value.startsWith('/data/downloads/')) {
      return value.includes('..') ? 'مسیر فایل درست نیست.' : '';
    }
    if (value.startsWith('/')) return 'لینک باید با http:// یا https:// شروع شود.';
    if (/^[a-z][a-z0-9+.-]*:/i.test(value)) {
      return /^https?:\/\//i.test(value) ? '' : 'فقط لینک‌های http یا https پذیرفته می‌شوند.';
    }
    const host = value.split('/')[0];
    if (!host.includes('.')) return 'لینک باید با http:// یا https:// شروع شود.';
    return '';
  }
  function removePart(index: number) {
    parts = renumberDefaultLabels(parts.filter((_, i) => i !== index));
  }

  /** Move one entry of an ordered id list up or down; the server stores this order. */
  function moveId(list: number[], index: number, direction: -1 | 1): number[] {
    const next = [...list];
    const target = index + direction;
    if (target < 0 || target >= next.length) return next;
    [next[index], next[target]] = [next[target], next[index]];
    return next;
  }
  function addSourceId(event: Event) {
    const value = Number((event.currentTarget as HTMLSelectElement).value);
    (event.currentTarget as HTMLSelectElement).value = '';
    if (!value || sourceIds.includes(value) || sourceIds.length >= 6) return;
    sourceIds = [...sourceIds, value];
  }
  function addClientId(event: Event) {
    const value = Number((event.currentTarget as HTMLSelectElement).value);
    (event.currentTarget as HTMLSelectElement).value = '';
    if (!value || clientIds.includes(value) || clientIds.length >= 6) return;
    clientIds = [...clientIds, value];
  }

  function addEdition(kindOf: 'edition' | 'dlc' = 'edition') {
    if (editionRows.length >= MAX_EDITIONS) return;
    editionRows = [...editionRows, {
      kind: kindOf, platform: 'pc', title: '', version: '', size_label: '', file_format: '',
      notes: '', archive_password: '', is_default: false,
      parts: [{ label: 'پارت ۱', size: '', url: '' }]
    }];
  }
  function removeEdition(index: number) { editionRows = editionRows.filter((_, i) => i !== index); }
  function moveEdition(index: number, direction: -1 | 1) {
    const target = index + direction;
    if (target < 0 || target >= editionRows.length) return;
    const next = [...editionRows];
    [next[index], next[target]] = [next[target], next[index]];
    editionRows = next;
  }
  function addEditionPart(row: EditionDraft) {
    // Release 50: no part-count cap (some games ship 60+ parts).
    row.parts = [...row.parts, { label: `پارت ${row.parts.length + 1}`, size: '', url: '' }];
  }
  function removeEditionPart(row: EditionDraft, index: number) {
    row.parts = renumberDefaultLabels(row.parts.filter((_, i) => i !== index));
  }
  /** The same default title the server derives when an edition title is left empty. */
  const PLATFORM_TITLES: Record<string, string> = {
    pc: 'کامپیوتر', android: 'اندروید', ios: 'آی‌او‌اس', console: 'کنسول',
    mac: 'مک', linux: 'لینوکس', other: 'دیگر'
  };
  function editionTitle(row: EditionDraft): string {
    const typed = row.title.trim();
    if (typed) return typed;
    const label = PLATFORM_TITLES[row.platform] ?? row.platform;
    return row.kind === 'dlc' ? `DLC · ${label}` : `نسخهٔ ${label}`;
  }
  /** An edition row left completely blank is a draft row, never sent to the server. */
  function editionIsBlank(row: EditionDraft): boolean {
    return !row.title.trim() && !row.version.trim() && !row.size_label.trim() && !row.file_format.trim()
      && !row.notes.trim() && !row.archive_password.trim()
      && !row.parts.some((part) => part.url.trim());
  }

  function addTag(raw: string) {
    const value = raw.trim().replace(/\s+/g, ' ').slice(0, 30);
    if (!value) return;
    if (tags.length >= 8) { uploadNote = 'بیشتر از ۸ برچسب نمی‌شه زد'; return; }
    if (tags.some((tag) => tag.toLowerCase() === value.toLowerCase())) { tagInput = ''; return; }
    tags = [...tags, value];
    tagInput = '';
  }
  function removeTag(index: number) { tags = tags.filter((_, i) => i !== index); }

  /** Merge new tag names into the chip list without duplicates, keeping the 12-tag cap. */
  function mergeTags(names: string[]): string[] {
    const next = [...tags];
    for (const raw of names ?? []) {
      const value = String(raw ?? '').trim().replace(/\s+/g, ' ').slice(0, 30);
      if (!value || next.length >= 8) continue;
      if (next.some((tag) => tag.toLowerCase() === value.toLowerCase())) continue;
      next.push(value);
    }
    return next;
  }

  /** Fill only what is still empty from a Steam lookup answer; typed text is never replaced. */
  function fillFromSteam(result: SteamLookup) {
    if (!title.trim()) title = result.name || '';
    if (!summary.trim()) summary = result.summary || '';
    if (!description.trim()) description = result.description || '';
    if (!body.trim()) body = result.body || '';
    if (!requirementsMin.trim()) requirementsMin = result.requirements_min || '';
    if (!requirementsRecommended.trim()) requirementsRecommended = result.requirements_recommended || '';
    if (result.genres?.length) tags = mergeTags(result.genres);
  }

  async function fetchSteam() {
    const raw = steamInput.trim();
    steamError = '';
    steamNote = '';
    if (!raw) { steamError = 'شناسه یا لینک استیم رو بنویس'; return; }
    steamBusy = 'lookup';
    try {
      const result = await steamLookup(raw);
      steamInput = String(result.appid ?? raw);
      fillFromSteam(result);
      const parts = [`«${result.name}» از استیم خونده شد`];
      if (result.genres?.length) parts.push(`ژانرها: ${result.genres.join('، ')}`);
      if (result.release_date) parts.push(`انتشار: ${result.release_date}`);
      steamNote = parts.join(' · ');
    } catch (cause) {
      steamError = cause instanceof Error ? cause.message : 'دریافت از استیم انجام نشد؛ یه بار دیگه بزن';
    } finally {
      steamBusy = '';
    }
  }

  async function applySteam() {
    if (!listingId) return;
    const raw = steamInput.trim();
    steamError = '';
    steamNote = '';
    if (!raw) { steamError = 'شناسه یا لینک استیم رو بنویس'; return; }
    steamBusy = 'apply';
    try {
      const result: SteamApply = await steamApply(listingId, raw, steamForce);
      const listing: any = result.listing ?? {};
      const changed = new Set<string>(result.changed ?? []);
      steamInput = String(result.appid ?? raw);
      if (changed.has('title') && listing.title) title = listing.title;
      if (changed.has('summary')) summary = listing.summary ?? summary;
      if (changed.has('description')) description = listing.description ?? description;
      if (changed.has('body')) body = listing.body ?? body;
      if (changed.has('requirements_min')) requirementsMin = listing.requirements_min ?? requirementsMin;
      if (changed.has('requirements_recommended')) requirementsRecommended = listing.requirements_recommended ?? requirementsRecommended;
      // Release 74: the server's listing is the saved truth. Always take its tags and images
      // back into the form (not only when `changed` names them), so the form's own Save a
      // moment later cannot overwrite the new cover and genre tags with the old local state.
      if (Array.isArray(listing.tags)) tags = [...(listing.tags as string[])];
      if (Array.isArray(listing.tags_pending)) pendingFromServer = [...(listing.tags_pending as string[])];
      if (Array.isArray(listing.images) && listing.images.length) images = [...(listing.images as string[])];
      steamNote = result.message || (result.cover_ok ? 'اطلاعات استیم ذخیره شد.' : 'اطلاعات استیم ذخیره شد ولی کاور عوض نشد.');
      await onapplied?.(listing);
    } catch (cause) {
      steamError = cause instanceof Error ? cause.message : 'ذخیرهٔ اطلاعات استیم انجام نشد؛ یه بار دیگه بزن';
    } finally {
      steamBusy = '';
    }
  }

  /** Suggest from the tag registry while typing; existing tags come first, by usage. */
  async function suggest(raw: string) {
    tagInput = raw;
    if (suggestTimer) clearTimeout(suggestTimer);
    const needle = raw.trim();
    if (!needle) {
      suggestions = [];
      suggestNote = '';
      return;
    }
    suggestTimer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q: needle, limit: '8' });
        if (canApproveTags) params.set('include_pending', '1');
        const payload = await api<{ items: typeof suggestions }>(`/api/tags?${params.toString()}`);
        suggestions = (payload.items ?? []).filter(
          (item) => !tags.some((tag) => tag.toLowerCase() === item.name.toLowerCase())
        );
        suggestNote = suggestions.length
          ? ''
          : canApproveTags
            ? 'برچسب تازه‌ست و همین حالا تأییدشده ثبت می‌شه'
            : 'برچسب تازه‌ست؛ روی مطلب می‌مونه و بعد از تأیید مدیر می‌آد تو فهرست عمومی';
      } catch {
        suggestions = [];
        suggestNote = '';
      }
    }, 220);
  }

  function pickSuggestion(name: string) {
    addTag(name);
    suggestions = [];
    suggestNote = '';
  }
  function onTagKey(event: KeyboardEvent) {
    if (event.key === 'Enter' || event.key === ',' || event.key === '،') {
      event.preventDefault();
      addTag(tagInput);
    } else if (event.key === 'Backspace' && !tagInput && tags.length) {
      removeTag(tags.length - 1);
    }
  }

  async function uploadImage(event: Event) {
    const input = event.currentTarget as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;
    uploading = true;
    uploadNote = '';
    try {
      const body = new FormData();
      body.append('file', file);
      body.append('kind', images.filter((v) => v.trim()).length === 0 ? 'cover' : 'gallery');
      const result = await api<{ image_url: string }>('/api/admin/downloads/image', { method: 'POST', body });
      const trimmed = images.map((value) => value.trim()).filter(Boolean);
      images = [...trimmed, result.image_url];
      uploadNote = 'تصویر بارگذاری شد';
    } catch (cause) {
      uploadNote = cause instanceof Error ? cause.message : 'تصویر بارگذاری نشد؛ یه بار دیگه بزن';
    } finally {
      uploading = false;
      input.value = '';
    }
  }

  const SERVER_KEY_MAP: Record<string, string> = {
    title: 'title', body: 'body', summary: 'summary', description: 'description',
    images: 'images', download_parts: 'parts', source_ids: 'source', source_site_name: 'source',
    source_site_url: 'source', editions: 'editions', platform: 'editions', kind: 'editions',
    pinned_related: 'pinned', company_name: 'company', video_url: 'video'
  };

  /** The same checks the server makes, field by field, before anything is sent. */
  function buildErrors(intent: string): Record<string, string> {
    const out: Record<string, string> = {};
    const t = title.trim();
    if (!t) out['title'] = 'این فیلد خالیه';
    else if (t.length < 3) out['title'] = 'عنوان باید حداقل ۳ حرف باشه';
    const textBody = body.trim() || description.trim();
    if (!textBody) out['body'] = 'این فیلد خالیه';
    else if (textBody.length < 20) out['body'] = 'متن کامل صفحه باید حداقل ۲۰ کاراکتر باشه';
    images.forEach((value, i) => {
      const v = value.trim();
      if (v && urlProblem(v)) out[`image-${i}`] = 'لینک درست نیست';
    });
    parts.forEach((part, i) => {
      const v = part.url.trim();
      if (v && urlProblem(v)) out[`part-${i}`] = 'لینک درست نیست';
    });
    const editionRowsFilled = editionRows.filter((row) => !editionIsBlank(row));
    editionRows.forEach((row, index) => {
      if (editionIsBlank(row)) return;
      if (!row.title.trim()) out[`ed-title-${index}`] = 'این فیلد خالیه';
      if (!PLATFORMS.some((item) => item.value === row.platform)) out[`ed-platform-${index}`] = 'پلتفرم درست نیست';
      row.parts.forEach((part, partIndex) => {
        const v = part.url.trim();
        if (v && urlProblem(v)) out[`ed-part-${index}-${partIndex}`] = 'لینک درست نیست';
      });
    });
    if (mode === 'publish' && intent === 'publish') {
      if (sourceIds.length < 1 && !sourceSiteName.trim()) out['source'] = 'این فیلد خالیه';
      const hasAnyPart = parts.some((p) => p.url.trim() && !urlProblem(p.url))
        || editionRowsFilled.some((row) => row.parts.some((p) => p.url.trim() && !urlProblem(p.url)));
      if (!hasAnyPart) out['parts'] = 'این فیلد خالیه';
    }
    if (mode === 'admin' && pinned.trim()) {
      const tokens = pinned.split(/[,\s]+/).filter(Boolean);
      if (tokens.some((token) => !/^\d+$/.test(token) || Number(token) <= 0)) out['pinned'] = 'شماره درست نیست';
    }
    if (videoUrl.trim() && !videoOk) out['video'] = 'لینک درست نیست';
    return out;
  }

  function payload(statusOverride: string | null = null) {
    const base: Record<string, any> = {
      title, kind, summary, description, body,
      // The legacy single-source text: filled from the first pick by the server, and kept
      // here for a listing that has no registry sources at all.
      source_site_name: sourceSiteName,
      source_site_url: sourceSiteUrl,
      source_site_logo: sourceSiteLogo,
      source_ids: sourceIds,
      client_ids: clientIds,
      images: images.map((value) => value.trim()).filter(Boolean),
      requirements_min: requirementsMin,
      requirements_recommended: requirementsRecommended,
      company_name: companyName.trim(),
      companies: companyName.trim() ? [{ name: companyName.trim(), logo: '' }] : [],
      download_parts: parts.filter((p) => p.url.trim()).map((part, i) => ({ label: part.label.trim() || `پارت ${i + 1}`, size: (part.size ?? '').trim(), url: part.url.trim() })),
      archive_password: archivePassword,
      tags,
      contributor_name: contributor,
      file_size_label: sizeLabel,
      file_format: fileFormat,
      version,
      // آپارات یا یوتیوب only; the server checks it again and builds the embed address.
      video_url: videoUrl.trim(),
      ai_declared: aiDeclared,
      price_toman: priceToman.trim() === '' ? null : Number(priceToman),
      game_listing_id: gameId ?? null,
      editions: editionRows.filter((row) => !editionIsBlank(row)).map((row) => ({
        ...(row.id ? { id: row.id } : {}),
        kind: row.kind,
        platform: row.platform,
        title: editionTitle(row),
        version: row.version.trim(),
        size_label: row.size_label.trim(),
        file_format: row.file_format.trim(),
        notes: row.notes,
        archive_password: row.archive_password.trim(),
        is_default: row.is_default,
        download_parts: row.parts.filter((part) => part.url.trim())
          .map((part, i) => ({ label: part.label.trim() || `پارت ${i + 1}`, size: (part.size ?? '').trim(), url: part.url.trim() }))
      }))
    };
    if (patchEditor) base.patches = patchRows;
    if (mode === 'admin') {
      base.status = statusOverride ?? status;
      base.moderation_note = moderationNote;
      base.pinned_related = pinned.split(/[,\s]+/).map((v) => Number(v)).filter((v) => Number.isInteger(v) && v > 0);
    }
    if (mode === 'publish') {
      base.status = statusOverride ?? (canApprove ? status : 'pending');
    }
    if (isPro) {
      base.pro_appearance = {
        hide_logo: hideProLogo,
        accent: proAccent,
        background: proBackground,
        background_image: proBackgroundImage.trim()
      };
    }
    return base;
  }

  const patchEditor = $derived(mode === 'admin' || (mode === 'publish' && canApprove));
  function addPatchRow() {
    if (patchRows.length >= 20) return;
    patchRows = [...patchRows, { version: '', title: '', body: '', released_at: '' }];
  }
  function removePatchRow(index: number) { patchRows = patchRows.filter((_, i) => i !== index); }

  /** The form's own submit. The summary beside it submits with form={formId}, and the
   *  submitter's value is the intent: «queue» saves the listing into the review queue even
   *  when the status select says published. */
  async function submit(event: SubmitEvent) {
    event.preventDefault();
    const intentValue = (event.submitter as HTMLButtonElement | null)?.value ?? '';
    lastIntent = intentValue === 'queue' ? 'queue' : (mode === 'publish' ? 'publish' : 'save');
    attempted = true;
    serverError = { key: '', message: '' };
    const errors = buildErrors(lastIntent);
    if (Object.keys(errors).length) {
      attempted = true;
      await focusFirstInvalid(errors);
      return;
    }
    const result = await onsubmit(payload(intentValue === 'queue' ? 'pending' : null));
    if (result && typeof result === 'object' && result.error) {
      const key = mapServerField(String(result.field || ''), String(result.error));
      serverError = { key, message: normalizeServerMessage(String(result.field || ''), String(result.error)) };
      await focusFirstInvalid({ [key]: serverError.message });
    }
  }

  function onTagInput(event: Event) {
    suggest((event.currentTarget as HTMLInputElement).value);
  }

  const submitLabel = $derived(busy ? 'داره ذخیره می‌شه…' : mode === 'admin' ? 'ذخیرهٔ تغییرات' : 'منتشرش کن');
  // Inline feedback while typing: the same whitelist the server applies on save.
  const videoNote = $derived.by(() => {
    const text = videoUrl.trim();
    if (!text) return '';
    const found = resolveVideo(text);
    if (found) return `ویدیوی ${PROVIDER_LABELS[found.provider]} شناخته شد؛ روی صفحه پخش می‌شه`;
    return REFUSED_MESSAGE;
  });
  const videoOk = $derived(!videoUrl.trim() || Boolean(resolveVideo(videoUrl.trim())));

  const formErrors = $derived.by<Record<string, string>>(() => buildErrors(lastIntent));
  const shownErrors = $derived.by<Record<string, string>>(() => {
    const out: Record<string, string> = {};
    if (attempted) Object.assign(out, formErrors);
    if (serverError.key) out[serverError.key] = serverError.message;
    return out;
  });

  function elementIdFor(key: string): string {
    let match = key.match(/^ed-part-(\d+)-(\d+)$/);
    if (match) return `ed-part-url-${match[1]}-${match[2]}`;
    match = key.match(/^part-(\d+)$/);
    if (match) return `dl-part-url-${match[1]}`;
    match = key.match(/^image-(\d+)$/);
    if (match) return `dl-image-${match[1]}`;
    if (key === 'source') return 'sources-fieldset';
    if (key === 'parts') return 'dl-part-url-0';
    if (key === 'editions') return 'editions-fieldset';
    if (key === 'company') return 'dl-company';
    if (key === 'images') return 'dl-image-0';
    if (key === 'summary') return 'dl-summary';
    if (key === 'description') return 'dl-description';
    return `dl-${key}`;
  }

  function firstErrorKey(map: Record<string, string>): string {
    const order: string[] = ['title', 'body', 'summary', 'description'];
    images.forEach((_, i) => order.push(`image-${i}`));
    order.push('images');
    editionRows.forEach((row, i) => {
      order.push(`ed-title-${i}`, `ed-platform-${i}`);
      row.parts.forEach((_, j) => order.push(`ed-part-${i}-${j}`));
    });
    order.push('editions', 'source');
    parts.forEach((_, i) => order.push(`part-${i}`));
    order.push('parts', 'company', 'pinned', 'video', 'general');
    return order.find((key) => map[key]) ?? Object.keys(map)[0] ?? '';
  }

  function clearServer(key: string) {
    if (serverError.key === key) serverError = { key: '', message: '' };
  }

  async function focusFirstInvalid(map: Record<string, string>) {
    const key = firstErrorKey(map);
    if (!key) return;
    await tick();
    const el = document.getElementById(elementIdFor(key));
    if (el) {
      if (!(el instanceof HTMLElement) || el.tabIndex >= 0 || el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT') {
        (el as HTMLElement).focus?.();
      }
      el.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }
  }

  function mapServerField(fieldName: string, message: string): string {
    if (['title', 'download_parts'].includes(fieldName) && /(نسخه|DLC|پلتفرم)/.test(message)) return 'editions';
    return SERVER_KEY_MAP[fieldName] ?? 'general';
  }

  function normalizeServerMessage(fieldName: string, message: string): string {
    if (['download_parts', 'images', 'video_url', 'source_site_url'].includes(fieldName)
        || message.includes('لینک') || message.includes('آدرس')) {
      if (message.includes('حداقل یک') || message.includes('لازم')) return 'این فیلد خالیه';
      return 'لینک درست نیست';
    }
    if (message.includes('خالی') || message.includes('را وارد کن')) return 'این فیلد خالیه';
    return message;
  }

  // The summary beside the form reads this and nothing else: the same state the fields bind
  // to, counted as it is typed, so the page can never promise a listing the form would refuse.
  $effect(() => {
    const filled = (rows: { url: string }[]) => rows.filter((row) => row.url.trim()).length;
    onstate({
      title: title.trim(),
      kindLabel: kindList.find((item) => item.value === kind)?.label ?? kind,
      sources: sourceIds.length + (sourceSiteName.trim() ? 1 : 0),
      editions: editionRows.length,
      parts: filled(parts) + editionRows.reduce((total, row) => total + filled(row.parts), 0),
      tags: tags.length
    });
  });
</script>

<form id={formId} class="form-card download-form" onsubmit={submit} data-mode={mode}>
  {#if steps}
    <div class="step-head" id="pub-step-1">
      <span class="step-n">۱</span>
      <div>
        <h2>مطلب و منبع</h2>
        <p>عنوان، متن، تصویر‌ها و اینکه فایل از کجا اومده</p>
      </div>
    </div>
  {/if}
  <div class="split three">
    <div class="field">
      <label for="dl-title">عنوان</label>
      <input id="dl-title" bind:value={title} required minlength="3" maxlength="120"
             class:invalid={Boolean(shownErrors['title'])}
             aria-invalid={Boolean(shownErrors['title'])}
             oninput={() => clearServer('title')} />
      {#if shownErrors['title']}<p class="hint field-error" role="alert">{shownErrors['title']}</p>{/if}
    </div>
    <div class="field">
      <label for="dl-kind">نوع</label>
      <select id="dl-kind" bind:value={kind}>
        {#each kindList as item (item.value)}<option value={item.value}>{item.label}</option>{/each}
      </select>
    </div>
    <div class="field">
      <label for="dl-version">نسخهٔ پیش‌فرض</label>
      <input id="dl-version" bind:value={version} maxlength="40" dir="ltr" placeholder="v1.2.3" />
    </div>
  </div>

  <fieldset class="group steam-import" id="dl-steam-fieldset">
    <legend>دریافت از استیم</legend>
    <div class="steam-row">
      <input id="dl-steam" type="text" dir="ltr" bind:value={steamInput} maxlength="300"
             placeholder="App ID یا لینک صفحهٔ بازی، مثل 570"
             aria-label="شناسه یا لینک استیم"
             oninput={() => { steamError = ''; steamNote = ''; }} />
      <button type="button" class="btn secondary small" onclick={fetchSteam} disabled={Boolean(steamBusy)}>
        {steamBusy === 'lookup' ? 'داره از استیم می‌گیره…' : 'دریافت از استیم'}
      </button>
      {#if listingId}
        <button type="button" class="btn secondary small" onclick={applySteam} disabled={Boolean(steamBusy)}>
          {steamBusy === 'apply' ? 'داره ذخیره می‌کنه…' : 'ذخیرهٔ اطلاعات استیم'}
        </button>
      {/if}
    </div>
    {#if listingId}
      <label class="steam-force">
        <input type="checkbox" bind:checked={steamForce} /> بازنویسی خلاصه و توضیح‌ها با متن استیم
      </label>
    {/if}
    {#if !listingId}
      <p class="hint">فیلدهای خالی از استیم پر می‌شن. برای اینکه کاور مربع و شناسهٔ استیم هم روی مطلب ذخیره بشه، اول مطلب رو ذخیره کن و بعد از «مطلب‌ها» بازش کن.</p>
    {/if}
    {#if steamError}<p class="hint field-error" role="alert">{steamError}</p>{/if}
    {#if steamNote}<p class="hint steam-note">{steamNote}</p>{/if}
  </fieldset>

  {#if ['mod', 'localization', 'tool'].includes(kind)}
    <div class="field game-pick">
      <label for="dl-game">این ماد برای کدام بازی است؟</label>
      {#if gameId}
        <div class="game-picked">
          <span>{gameTitle || `بازی #${gameId}`}</span>
          <button type="button" class="btn secondary small" onclick={clearGame}>برداشتن</button>
        </div>
      {/if}
      <input id="dl-game" type="search" value={gameQuery} oninput={onGameSearch}
             onfocus={() => { if (!gameResults.length) loadGames(gameQuery); }}
             placeholder="اسم بازی رو بنویس تا از بازی‌های منتشرشده پیدا بشه" autocomplete="off" />
      {#if gameResults.length}
        <ul class="game-results">
          {#each gameResults as game (game.id)}
            <li><button type="button" onclick={() => pickGame(game)}>{game.title}</button></li>
          {/each}
        </ul>
      {/if}
      {#if gameSearchNote}<p class="hint">{gameSearchNote}</p>{/if}
      <p class="hint">اسم و کاور همین بازی زیر عکس ماد توی فهرست‌ها میاد و ماد در بخش «ماد‌های این بازی» صفحهٔ بازی هم نشون داده می‌شه.</p>
    </div>
  {/if}

  <div class="field">
    <label for="dl-summary">یه خط خلاصه (تو فهرست)</label>
    <input id="dl-summary" bind:value={summary} maxlength="240"
           class:invalid={Boolean(shownErrors['summary'])}
           aria-invalid={Boolean(shownErrors['summary'])}
           oninput={() => clearServer('summary')} />
    {#if shownErrors['summary']}<p class="hint field-error" role="alert">{shownErrors['summary']}</p>{/if}
  </div>
  <div class="field">
    <label for="dl-description">توضیح کوتاه</label>
    <textarea id="dl-description" bind:value={description} maxlength="600" rows="2"
              class:invalid={Boolean(shownErrors['description'])}
              aria-invalid={Boolean(shownErrors['description'])}
              oninput={() => clearServer('description')}></textarea>
    {#if shownErrors['description']}<p class="hint field-error" role="alert">{shownErrors['description']}</p>{/if}
  </div>
  <div class="field">
    <label for="dl-body">متن کامل صفحه</label>
    <textarea id="dl-body" bind:value={body} maxlength="20000" rows="7" placeholder="توضیح کامل، تغییرات نسخه و هر چیزی که باید بدونه"
              class:invalid={Boolean(shownErrors['body'])}
              aria-invalid={Boolean(shownErrors['body'])}
              oninput={() => clearServer('body')}></textarea>
    {#if shownErrors['body']}<p class="hint field-error" role="alert">{shownErrors['body']}</p>{/if}
  </div>

  <!-- the source sites: several of them, in this order -->
  <fieldset class="group" id="sources-fieldset" tabindex="-1">
    <legend>سایت‌های منبع (۱ تا ۶)</legend>
    {#if shownErrors['source']}<p class="hint field-error" role="alert">{shownErrors['source']}</p>{/if}
    <p class="hint">
      منبع هر مطلب از فهرست منابع انتخاب می‌شه و کارت با یک خط کوچیک نشونش می‌ده: «از P30Day، گیم‌بانانا».
      اگه اسمی تو فهرست نیست، از <a href="/admin/sources">پنل منابع</a> بسازش.
    </p>
    {#if pickedSources.length}
      <ol class="pick-list">
        {#each pickedSources as source, index (source.id)}
          <li>
            <span class="pick-art">
              {#if source.logo}<img decoding="async" src={source.logo} alt="" loading="lazy" />{:else}<span class="pick-letter">{source.name.slice(0, 1)}</span>{/if}
            </span>
            <span class="pick-name"><bdi dir="auto">{source.name}</bdi></span>
            {#if source.url}<a class="pick-url" href={source.url} target="_blank" rel="noopener noreferrer">{source.url}</a>{/if}
            <span class="pick-tools">
              <button type="button" class="icon-btn" onclick={() => (sourceIds = moveId(sourceIds, index, -1))} disabled={index === 0} aria-label="برو بالا"><ArrowUp size={13} /></button>
              <button type="button" class="icon-btn" onclick={() => (sourceIds = moveId(sourceIds, index, 1))} disabled={index === pickedSources.length - 1} aria-label="برو پایین"><ArrowDown size={13} /></button>
              <button type="button" class="icon-btn remove-btn" onclick={() => (sourceIds = sourceIds.filter((id) => id !== Number(source.id)))} aria-label="بردار">حذف</button>
            </span>
          </li>
        {/each}
      </ol>
    {:else}
      <p class="hint">هنوز منبعی انتخاب نشده؛ برای انتشار حداقل یکی لازمه</p>
    {/if}
    {#if sourceOptions.length && sourceIds.length < 6}
      <label class="pick-add">
        <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/plus.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" /> افزودن منبع
        <select onchange={addSourceId} aria-label="افزودن سایت منبع">
          <option value="">— انتخاب کن —</option>
          {#each sourceOptions.filter((row) => !sourceIds.includes(Number(row.id))) as source (source.id)}
            <option value={source.id}>{source.name}</option>
          {/each}
        </select>
      </label>
    {/if}
    <details class="legacy-source">
      <summary>مقدار‌های ذخیره‌شده روی همین مطلب (برای مطالب قدیمی)</summary>
      <div class="split">
        <div class="field"><label for="dl-site">اسم سایت</label><input id="dl-site" bind:value={sourceSiteName} maxlength="120" placeholder="مثلاً GameBanana" /></div>
        <div class="field"><label for="dl-site-url">آدرس سایت</label><input id="dl-site-url" bind:value={sourceSiteUrl} maxlength="1024" dir="ltr" placeholder="https:// یا example.com" /></div>
      </div>
      <div class="field"><label for="dl-site-logo">لوگوی سایت (آدرس تصویر)</label><input id="dl-site-logo" bind:value={sourceSiteLogo} maxlength="1024" dir="ltr" placeholder="https://… یا /assets/…" /></div>
    </details>
  </fieldset>

  <fieldset class="group">
    <legend>گالری تصاویر (اولی کاوره)</legend>
    <p class="hint">آدرس تصویر رو از هر جایی بچسبون؛ همون لحظه پیش‌نمایشش رو می‌بینی و همون آدرس ذخیره می‌شه</p>
    {#each images as _image, index}
      <div class="img-row">
        <span class="img-thumb">
          {#if images[index]?.trim()}<img decoding="async" src={images[index]} alt="" loading="lazy" />{:else}<span class="img-blank">—</span>{/if}
        </span>
        <input id={`dl-image-${index}`} bind:value={images[index]} maxlength="1024" dir="ltr" placeholder="https://… یا example.com/…" aria-label={`تصویر ${index + 1}`}
               class:invalid={Boolean(shownErrors[`image-${index}`])}
               aria-invalid={Boolean(shownErrors[`image-${index}`])}
               oninput={() => clearServer(`image-${index}`)} />
        {#if index === 0}<span class="cover-tag">کاور</span>{/if}
        <span class="img-tools">
          <button type="button" class="icon-btn" onclick={() => moveImage(index, -1)} disabled={index === 0} aria-label="برو بالا">↑</button>
          <button type="button" class="icon-btn" onclick={() => moveImage(index, 1)} disabled={index === images.length - 1} aria-label="برو پایین">↓</button>
          <button type="button" class="icon-btn remove-btn" onclick={() => removeImage(index)} aria-label="تصویر رو بردار">حذف</button>
        </span>
      </div>
      {#if shownErrors[`image-${index}`]}<p class="hint field-error part-error" role="alert">{shownErrors[`image-${index}`]}</p>{/if}
    {/each}
    <div class="img-actions">
      <button type="button" class="btn secondary small" onclick={addImage} disabled={images.length >= 6}>آدرس تصویر تازه</button>
      <label class="upload-btn">
        <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/upload.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" />{uploading ? 'داره بارگذاری می‌شه…' : 'فایل تصویر رو بارگذاری کن'}
        <input type="file" accept="image/jpeg,image/png,image/webp" onchange={uploadImage} disabled={uploading} />
      </label>
    </div>
    {#if uploadNote}<p class="hint">{uploadNote}</p>{/if}
  </fieldset>

  <!-- the listing's video: آپارات or یوتیوب, shown in the gallery area of the page -->
  <fieldset class="group">
    <legend>ویدیو</legend>
    <div class="field">
      <label for="dl-video">لینک ویدیو (آپارات، یوتیوب)</label>
      <input id="dl-video" bind:value={videoUrl} maxlength="500" dir="ltr" placeholder="https://www.aparat.com/v/… یا https://youtu.be/…"
             aria-describedby="dl-video-note" class:invalid={!videoOk || Boolean(shownErrors['video'])}
             aria-invalid={!videoOk || Boolean(shownErrors['video'])}
             oninput={() => clearServer('video')} />
      <p id="dl-video-note" class="hint" class:field-error={!videoOk || Boolean(shownErrors['video'])}>
        {#if shownErrors['video']}{shownErrors['video']}{:else if videoNote}{videoNote}{:else}خالی بذاری، صفحه فقط تصویر‌ها رو نشون می‌ده. فقط آپارات و یوتیوب قبول می‌شه.{/if}
      </p>
    </div>
  </fieldset>

  {#if isPro}
    <fieldset class="group pro-look" id="dl-pro-look">
      <legend>ظاهر خاص</legend>
      <p class="hint">فقط برای حساب‌های پرو. خالی گذاشتن همه گزینه‌ها صفحه را به ظاهر معمولی برمی گرداند.</p>
      <label class="pro-check">
        <input type="checkbox" bind:checked={hideProLogo} /> نشان ریتروهاب در سربرگ، پابرگ و پایین این صفحه پنهان شود
      </label>
      <div class="split">
        <div class="field">
          <label for="dl-pro-accent">رنگ اکسنت صفحه</label>
          <select id="dl-pro-accent" bind:value={proAccent}>
            {#each PRO_ACCENTS as option (option.value)}<option value={option.value}>{option.label}</option>{/each}
          </select>
        </div>
        <div class="field">
          <label for="dl-pro-bg">رنگ زمینه صفحه</label>
          <select id="dl-pro-bg" bind:value={proBackground}>
            {#each PRO_BACKGROUNDS as option (option.value)}<option value={option.value}>{option.label}</option>{/each}
          </select>
        </div>
      </div>
      <div class="field">
        <label for="dl-pro-bg-image">تصویر زمینه صفحه</label>
        <div class="pro-bg-row">
          <input id="dl-pro-bg-image" bind:value={proBackgroundImage} maxlength="1024" dir="ltr"
                 placeholder="/data/uploads/listings/… یا آدرس تصویر" />
          <label class="upload-btn">
            <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/upload.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" />{proUploading ? 'داره بارگذاری می‌شه…' : 'بارگذاری تصویر'}
            <input type="file" accept="image/jpeg,image/png,image/webp" onchange={uploadProBackground} disabled={proUploading} />
          </label>
          {#if proBackgroundImage.trim()}
            <button type="button" class="btn secondary small" onclick={() => (proBackgroundImage = '')}>برداشتن تصویر</button>
          {/if}
        </div>
        {#if proBackgroundImage.trim()}<span class="pro-bg-thumb"><img src={proBackgroundImage} alt="" loading="lazy" decoding="async" /></span>{/if}
        {#if proUploadNote}<p class="hint">{proUploadNote}</p>{/if}
        <p class="hint">تصویر پشت محتوای صفحه با یک لایه تاریک نمایش داده می‌شود تا متن خوانا بماند.</p>
      </div>
    </fieldset>
  {/if}

  <div class="field">
    <label for="dl-contributor">نام معرفی‌کننده (اعتبار نویسنده)</label>
    <input id="dl-contributor" bind:value={contributor} maxlength="80" />
  </div>

  {#if steps}
    <div class="step-head" id="pub-step-2">
      <span class="step-n">۲</span>
      <div>
        <h2>نسخه‌ها و پلتفرم‌ها</h2>
        <p>نسخه‌ها (تا ۱۰): هر نسخه عنوان، پلتفرم، نسخه، حجم و پارت‌های شماره‌دار خودش رو داره</p>
      </div>
    </div>
  {/if}
  <!-- editions (versions): the top level of the downloads, up to 10, each with its own numbered parts -->
  <fieldset class="group" id="editions-fieldset">
    <legend>نسخه‌ها (تا ۱۰)</legend>
    <p class="hint">
      هر نسخه عنوان، پلتفرم، نسخه، حجم و پارت‌های شماره‌دار خودش رو داره؛ مثل GOG، FitGirl، ElAmigos یا اندروید.
      کاربر از کشوی «نسخه‌ها» روی صفحهٔ مطلب انتخابش می‌کنه و فقط پارت‌های همون نسخه رو می‌بینه.
      برای هر پلتفرم فقط یکی پیش‌فرض. اگه نسخه نداری، همون «لینک‌های دانلود» پایین صفحه پیش‌فرض می‌مونه.
      عنوان خالی خودکار «نسخهٔ (پلتفرم)» ثبت می‌شه.
    </p>
    {#if shownErrors['editions']}<p class="hint field-error" role="alert">{shownErrors['editions']}</p>{/if}
    {#each editionRows as row, index (`ed-${index}`)}
      <div class="edition-row">
        <header class="edition-head">
          <strong>نسخه #{index + 1}</strong>
          <select bind:value={row.kind} aria-label={`نوع نسخه ${index + 1}`}>
            <option value="edition">نسخه</option>
            <option value="dlc">DLC</option>
          </select>
          <select id={`ed-platform-${index}`} bind:value={row.platform} aria-label={`پلتفرم نسخه ${index + 1}`}
                  class:invalid={Boolean(shownErrors[`ed-platform-${index}`])}
                  aria-invalid={Boolean(shownErrors[`ed-platform-${index}`])}
                  onchange={() => clearServer(`ed-platform-${index}`)}>
            {#each PLATFORMS as platform (platform.value)}<option value={platform.value}>{platform.label}</option>{/each}
          </select>
          <label class="default-toggle">
            <input type="checkbox" bind:checked={row.is_default} /> پیش‌فرض
          </label>
          <span class="spacer"></span>
          <button type="button" class="icon-btn" onclick={() => moveEdition(index, -1)} disabled={index === 0} aria-label="برو بالا"><ArrowUp size={13} /></button>
          <button type="button" class="icon-btn" onclick={() => moveEdition(index, 1)} disabled={index === editionRows.length - 1} aria-label="برو پایین"><ArrowDown size={13} /></button>
          <button type="button" class="icon-btn danger remove-btn" onclick={() => removeEdition(index)} aria-label="نسخه رو بردار"><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/trash.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" />حذف</button>
        </header>
        <div class="split three">
          <div class="field">
            <label for={`ed-title-${index}`}>عنوان</label>
            <input id={`ed-title-${index}`} bind:value={row.title} maxlength="120" placeholder="GOG / FitGirl / ElAmigos / اندروید"
                   class:invalid={Boolean(shownErrors[`ed-title-${index}`])}
                   aria-invalid={Boolean(shownErrors[`ed-title-${index}`])}
                   oninput={() => clearServer(`ed-title-${index}`)} />
            {#if shownErrors[`ed-title-${index}`]}<p class="hint field-error" role="alert">{shownErrors[`ed-title-${index}`]}</p>{/if}
          </div>
          <div class="field"><label for={`ed-version-${index}`}>نسخه</label><input id={`ed-version-${index}`} bind:value={row.version} maxlength="40" dir="ltr" placeholder="v1.2.3" /></div>
          <div class="field"><label for={`ed-size-${index}`}>حجم</label><input id={`ed-size-${index}`} bind:value={row.size_label} maxlength="40" placeholder="۲۶ مگابایت" /></div>
        </div>
        {#if shownErrors[`ed-platform-${index}`]}<p class="hint field-error" role="alert">{shownErrors[`ed-platform-${index}`]}</p>{/if}
        <div class="split three">
          <div class="field"><label for={`ed-format-${index}`}>فرمت</label><input id={`ed-format-${index}`} bind:value={row.file_format} maxlength="16" dir="ltr" placeholder="ZIP / APK" /></div>
          <div class="field"><label for={`ed-pass-${index}`}>رمز فایل فشرده</label><input id={`ed-pass-${index}`} bind:value={row.archive_password} maxlength="40" dir="ltr" /></div>
          <div class="field"><label for={`ed-notes-${index}`}>یادداشت</label><input id={`ed-notes-${index}`} bind:value={row.notes} maxlength="4000" placeholder="مثلاً: فقط برای اندروید ۱۰ به بالا" /></div>
        </div>
        <div class="edition-parts-head">پارت‌های این نسخه</div>
        {#each row.parts as part, partIndex}
          <div class="row part-row">
            <input bind:value={row.parts[partIndex].label} maxlength="60" placeholder={`پارت ${partIndex + 1}`} aria-label={`اسم پارت ${partIndex + 1} نسخه ${index + 1}`} />
            <input bind:value={row.parts[partIndex].size} maxlength="24" dir="ltr" placeholder="2 GB" aria-label={`حجم پارت ${partIndex + 1} نسخه ${index + 1}`} />
            <input id={`ed-part-url-${index}-${partIndex}`} bind:value={row.parts[partIndex].url} maxlength="1024" dir="ltr" placeholder="https://… یا example.com/…"
                   class:invalid={Boolean(shownErrors[`ed-part-${index}-${partIndex}`])}
                   aria-label={`لینک پارت ${partIndex + 1} نسخه ${index + 1}`}
                   aria-invalid={Boolean(shownErrors[`ed-part-${index}-${partIndex}`])}
                   oninput={() => clearServer(`ed-part-${index}-${partIndex}`)} />
            <button type="button" class="icon-btn remove-btn" onclick={() => removeEditionPart(row, partIndex)} aria-label="پارت رو بردار">حذف</button>
          </div>
          {#if shownErrors[`ed-part-${index}-${partIndex}`]}<p class="hint field-error part-error" role="alert">{shownErrors[`ed-part-${index}-${partIndex}`]}</p>{/if}
        {/each}
        <button type="button" class="btn secondary small" onclick={() => addEditionPart(row)}>پارت تازه</button>
      </div>
    {/each}
    {#if defaultClash}<p class="hint field-error" role="alert">{defaultClash}</p>{/if}
    <div class="edition-add">
      <button type="button" class="btn secondary small" onclick={() => addEdition('edition')} disabled={editionRows.length >= MAX_EDITIONS}><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/plus.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" />افزودن نسخه</button>
      <button type="button" class="btn secondary small" onclick={() => addEdition('dlc')} disabled={editionRows.length >= MAX_EDITIONS}><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/plus.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" />افزودن DLC</button>
      <span class="hint">{editionRows.length.toLocaleString('fa-IR')} از ۱۰ نسخه</span>
    </div>
  </fieldset>

  <!-- the client/platform logos: the row under the cover on the site -->
  <fieldset class="group">
    <legend>کلاینت و پلتفرم (۰ تا ۶)</legend>
    <p class="hint">
      لوگو‌ها زیر کاور می‌نشینن. هر کلاینت یه پلتفرم داره و با زدنش، دانلود‌های همون پلتفرم باز می‌شه؛
      پس کلاینتی رو بذار که نسخه‌ای برای پلتفرمش ساخته‌ای.
    </p>
    {#if pickedClients.length}
      <ol class="pick-list">
        {#each pickedClients as client, index (client.id)}
          <li>
            <span class="pick-art">
              {#if client.logo}<img decoding="async" src={client.logo} alt="" loading="lazy" />{:else}<span class="pick-letter">{client.name.slice(0, 1)}</span>{/if}
            </span>
            <span class="pick-name"><bdi dir="auto">{client.name}</bdi></span>
            <span class="pick-url">{clientPlatform(client) || 'بدون پلتفرم'}</span>
            <span class="pick-tools">
              <button type="button" class="icon-btn" onclick={() => (clientIds = moveId(clientIds, index, -1))} disabled={index === 0} aria-label="برو بالا"><ArrowUp size={13} /></button>
              <button type="button" class="icon-btn" onclick={() => (clientIds = moveId(clientIds, index, 1))} disabled={index === pickedClients.length - 1} aria-label="برو پایین"><ArrowDown size={13} /></button>
              <button type="button" class="icon-btn remove-btn" onclick={() => (clientIds = clientIds.filter((id) => id !== Number(client.id)))} aria-label="بردار">حذف</button>
            </span>
          </li>
        {/each}
      </ol>
    {:else}
      <p class="hint">کلاینتی انتخاب نشده؛ پس ردیفی زیر کاور نمی‌آد</p>
    {/if}
    {#if clientOptions.length && clientIds.length < 6}
      <label class="pick-add">
        <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/plus.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" /> افزودن کلاینت
        <select onchange={addClientId} aria-label="افزودن کلاینت">
          <option value="">— انتخاب کن —</option>
          {#each clientOptions.filter((row) => !clientIds.includes(Number(row.id))) as client (client.id)}
            <option value={client.id}>{client.name}{client.platform ? ` · ${client.platform}` : ''}</option>
          {/each}
        </select>
      </label>
    {:else if !clientOptions.length}
      <p class="hint">هنوز کلاینتی تو فهرست نیست؛ از <a href="/admin/sources">پنل منابع</a> تب «کلاینت‌ها» اضافه کن</p>
    {/if}
  </fieldset>

  {#if steps}
    <div class="step-head" id="pub-step-3">
      <span class="step-n">۳</span>
      <div>
        <h2>لینک‌های دانلود</h2>
        <p>پارت‌ها و رمز فایل نسخهٔ پیش‌فرض. هر نسخه هم لینک‌های خودش رو داره</p>
      </div>
    </div>
  {/if}
  <fieldset class="group">
    <legend>لینک‌های دانلود پیش‌فرض (پارت‌بندی)</legend>
    <p class="hint">این‌ها لینک‌های نسخهٔ پیش‌فرضن. هر نسخه یا DLC لینک‌های خودش رو بالا دارد. فایل روی سرور خود سایت را به شکل /data/downloads/اسم-فایل بگذارید تا فقط با لینک امضاشده دانلود شود</p>
    {#each parts as part, index}
      <div class="row part-row">
        <input bind:value={parts[index].label} maxlength="60" placeholder={`پارت ${index + 1}`} aria-label={`اسم پارت ${index + 1}`} />
        <input bind:value={parts[index].size} maxlength="24" dir="ltr" placeholder="2 GB" aria-label={`حجم پارت ${index + 1}`} />
        <input id={`dl-part-url-${index}`} bind:value={parts[index].url} maxlength="1024" dir="ltr" placeholder="https://… یا example.com/…"
               class:invalid={Boolean(shownErrors[`part-${index}`])}
               aria-label={`لینک پارت ${index + 1}`}
               aria-invalid={Boolean(shownErrors[`part-${index}`])}
               oninput={() => clearServer(`part-${index}`)} />
        <button type="button" class="icon-btn remove-btn" onclick={() => removePart(index)} aria-label="پارت رو بردار">حذف</button>
      </div>
      {#if shownErrors[`part-${index}`]}<p class="hint field-error part-error" role="alert">{shownErrors[`part-${index}`]}</p>{/if}
    {/each}
    {#if shownErrors['parts']}<p class="hint field-error" role="alert">{shownErrors['parts']}</p>{/if}
    <button type="button" class="btn secondary small" onclick={addPart}>پارت تازه</button>
  </fieldset>

  <div class="split three">
    <div class="field">
      <label for="dl-pass">رمز فایل فشرده</label>
      <input id="dl-pass" bind:value={archivePassword} maxlength="120" dir="ltr" placeholder="خواستی" />
    </div>
    <div class="field">
      <label for="dl-size">حجم فایل</label>
      <input id="dl-size" bind:value={sizeLabel} maxlength="40" placeholder="مثلاً ۲۶ مگابایت" />
    </div>
    <div class="field">
      <label for="dl-format">فرمت فایل</label>
      <input id="dl-format" bind:value={fileFormat} maxlength="16" dir="ltr" placeholder="RAR / ZIP / 7Z" />
    </div>
  </div>

  {#if steps}
    <div class="step-head" id="pub-step-4">
      <span class="step-n">۴</span>
      <div>
        <h2>برچسب‌ها</h2>
        <p>هر برچسب با Enter یه چیپ می‌شه؛ نهایتش ۱۲ تا</p>
      </div>
    </div>
  {/if}
  <fieldset class="group">
    <legend>برچسب‌ها</legend>
    <p class="hint">برچسب رو بنویس و Enter بزن؛ هر کدوم یه چیپ می‌شه. نهایتش ۱۲ تا</p>
    <div class="chips">
      {#each tags as tag, index (index)}
        <span class="chip">
          {tag}
          <button type="button" onclick={() => removeTag(index)} aria-label={`برچسب ${tag} رو بردار`}>×</button>
        </span>
      {/each}
      <input class="chip-input" value={tagInput} oninput={onTagInput}
             onkeydown={onTagKey} onblur={() => { addTag(tagInput); suggestions = []; }}
             maxlength="30" placeholder={tags.length ? 'برچسب بعدی…' : 'مثلاً Deadlock# یا Shader'} aria-label="برچسب تازه"
             aria-autocomplete="list" aria-controls="tag-suggestions" />
    </div>
    {#if suggestions.length}
      <ul class="suggest" id="tag-suggestions">
        {#each suggestions as item (item.id)}
          <li>
            <button type="button" onclick={() => pickSuggestion(item.name)}>
              <span>{item.name}</span>
              <small>{item.usage_count.toLocaleString('fa-IR')} مطلب{#if !item.approved} · در انتظار تأیید{/if}</small>
            </button>
          </li>
        {/each}
      </ul>
    {:else if suggestNote}
      <p class="hint">{suggestNote}</p>
    {/if}
    {#if pendingFromServer.length}
      <p class="hint pending-tags">منتظر تأیید مدیر: {pendingFromServer.join('، ')}</p>
    {/if}
  </fieldset>

  {#if steps}
    <div class="step-head" id="pub-step-5">
      <span class="step-n">۵</span>
      <div>
        <h2>انتشار</h2>
        <p>سیستم مورد نیاز، سازنده‌ها، اخبار نسخه‌ها و وضعیت انتشار</p>
      </div>
    </div>
  {/if}
  {#if patchEditor}
    <fieldset class="group">
      <legend>اخبار و تغییرات (پچ‌نوت)</legend>
      <p class="hint">هر نسخه یه ردیف: نسخه، عنوان، تاریخ و متن. تازه‌ترین (بیشترین تاریخ) بالای صفحهٔ مطلب نشون داده می‌شه. متن ساده‌ست؛ خط جدید می‌مونه و Markdown خونده نمی‌شه</p>
      {#each patchRows as row, index (row.id ?? `new-${index}`)}
        <div class="patch-row">
          <div class="split three">
            <input bind:value={row.version} maxlength="40" dir="ltr" placeholder="نسخه، مثل v1.2.3" aria-label={`نسخهٔ تغییر ${index + 1}`} />
            <input bind:value={row.title} maxlength="120" placeholder="عنوان، مثل «آپدیت ۱٫۲، درست شدن باگ سیو»" aria-label={`عنوان تغییر ${index + 1}`} />
            <input type="date" bind:value={row.released_at} aria-label={`تاریخ تغییر ${index + 1}`} />
          </div>
          <textarea bind:value={row.body} rows="3" maxlength="20000" placeholder="چی عوض شد؟" aria-label={`متن تغییر ${index + 1}`}></textarea>
          <button type="button" class="icon-btn remove-btn" onclick={() => removePatchRow(index)} aria-label={`تغییر ${index + 1} رو بردار`}>حذف</button>
        </div>
      {/each}
      <button type="button" class="btn secondary small" onclick={addPatchRow} disabled={patchRows.length >= 20}><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/plus.png" width="13" height="13" alt="" aria-hidden="true" style="image-rendering:pixelated" />تغییر تازه</button>
    </fieldset>
  {/if}

  <div class="split">
    <div class="field">
      <label for="dl-min">سیستم مورد نیاز</label>
      <textarea id="dl-min" bind:value={requirementsMin} maxlength="2000" rows="4" placeholder="CPU: …&#10;RAM: …&#10;GPU: …"></textarea>
    </div>
    <div class="field">
      <label for="dl-rec">سیستم پیشنهادی</label>
      <textarea id="dl-rec" bind:value={requirementsRecommended} maxlength="2000" rows="4" placeholder="CPU: …&#10;RAM: …&#10;GPU: …"></textarea>
    </div>
  </div>

  <fieldset class="group">
    <legend>شرکت / ناشر</legend>
    <div class="field">
      <label for="dl-company">اسم شرکت یا ناشر</label>
      <input id="dl-company" list="dl-company-list" bind:value={companyName} maxlength="80"
             placeholder="مثلاً Valve یا یوبی‌سافت" autocomplete="off"
             class:invalid={Boolean(shownErrors['company'])}
             aria-invalid={Boolean(shownErrors['company'])}
             oninput={() => clearServer('company')} />
      {#if shownErrors['company']}<p class="hint field-error" role="alert">{shownErrors['company']}</p>{/if}
      <datalist id="dl-company-list">
        {#each companyOptions as option (option)}<option value={option}></option>{/each}
      </datalist>
      <p class="hint">از فهرست انتخاب کن یا اسم تازه بنویس؛ ذخیره که کنی شرکت خودش ساخته می‌شه و صفحهٔ «/company/…» هم می‌گیره.</p>
    </div>
  </fieldset>

  <fieldset class="group paid-fieldset" id="dl-paid-fieldset">
    <legend>فروش (پولی)</legend>
    <label class="pro-check">
      <span>قیمت به تومان</span>
      <input type="number" min="0" step="1000" placeholder="خالی یعنی رایگان" bind:value={priceToman} />
    </label>
    <p class="hint">اگر قیمت بگذاری، نشان «پولی — قیمت تومان» روی مطلب می‌آید و دکمه دانلود به صفحه محصول در سایت منبع می‌رود تا کاربر همان‌جا بخرد. برای فارسی‌سازهای رایگان خالی بگذار.</p>
  </fieldset>

  <fieldset class="group ai-fieldset" id="dl-ai-fieldset">
    <legend>هوش مصنوعی</legend>
    <label class="pro-check">
      <input type="checkbox" bind:checked={aiDeclared} />
      <span>تصاویر/UI این پروژه با هوش مصنوعی ساخته شده</span>
    </label>
    <p class="hint">با تیک زدن، نشان «ساخته شده با هوش مصنوعی» در گوشه صفحه این مطلب نمایش داده میشود. کد با کمک هوش مصنوعی مشکلی ندارد؛ مدل، رابط کاربری و تصاویر نباید با هوش مصنوعی ساخته شوند.</p>
    {#if initial?.ai_detected}
      <p class="ai-detected">بررسی خودکار: نشانه ساخت با هوش مصنوعی پیدا شد{#if initial?.ai_reasons?.length} — {initial.ai_reasons.map((item: any) => item.label || item.code).join('، ')}{/if}</p>
    {/if}
  </fieldset>

  {#if mode === 'publish'}
    <fieldset class="group admin-only">
      <legend>{canApprove ? 'انتشار' : 'صف بررسی'}</legend>
      {#if canApprove}
        <div class="field">
          <label for="dl-publish-status">بعد از ثبت چی بشه</label>
          <select id="dl-publish-status" bind:value={status}>
            <option value="approved">همین حالا منتشر شه (تأییدشده)</option>
            <option value="pending">بره تو صف بررسی</option>
          </select>
        </div>
      {:else}
        <p class="hint">مطلبت با وضعیت «در انتظار بررسی» ثبت می‌شه و بعد از تأیید تیم منتشر می‌شه</p>
      {/if}
    </fieldset>
  {/if}

  {#if mode === 'admin'}
    <fieldset class="group admin-only">
      <legend>وضعیت بررسی</legend>
      <div class="split">
        <div class="field">
          <label for="dl-status">وضعیت</label>
          <select id="dl-status" bind:value={status}>
            {#each (statusOptions ?? [{ value: 'pending', label: 'در انتظار بررسی' }, { value: 'approved', label: 'منتشرشده' }, { value: 'rejected', label: 'ردشده' }, { value: 'unpublished', label: 'برداشته‌شده' }]) as option (option.value)}
              <option value={option.value}>{option.label}</option>
            {/each}
          </select>
        </div>
        <div class="field">
          <label for="dl-pinned">آیتم‌های مرتبط پین‌شده (شناسه، با کاما)</label>
          <input id="dl-pinned" bind:value={pinned} dir="ltr" placeholder="12, 34"
                 class:invalid={Boolean(shownErrors['pinned'])}
                 aria-invalid={Boolean(shownErrors['pinned'])}
                 oninput={() => clearServer('pinned')} />
          {#if shownErrors['pinned']}<p class="hint field-error" role="alert">{shownErrors['pinned']}</p>{/if}
        </div>
      </div>
      <div class="field">
        <label for="dl-note">یادداشت بررسی</label>
        <input id="dl-note" bind:value={moderationNote} maxlength="500" />
      </div>
    </fieldset>
  {/if}

  {#if shownErrors['general']}<p class="error" role="alert">{shownErrors['general']}</p>{/if}

  {#if showSubmit}
    <div class="form-save-bar">
      <span class="hint save-hint">ذخیره که کنی، تغییرات همون لحظه روی سایت اعمال می‌شه.</span>
      <button class="btn submit" type="submit" disabled={busy}>{submitLabel}</button>
    </div>
  {/if}

</form>

<style>
.pro-check{display:flex;align-items:center;gap:8px;font-size:var(--fs-meta);color:var(--ink)}
.ai-detected{margin:4px 0 0;font-size:var(--fs-cap);color:var(--ink);line-height:1.8}
.pro-bg-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.pro-bg-row input{flex:1;min-width:200px}
.pro-bg-thumb{display:inline-block;margin-top:8px;width:160px;height:90px;overflow:hidden;background:var(--paper)}
.pro-bg-thumb img{width:100%;height:100%;object-fit:cover;display:block}
.download-form{margin: 0;max-width: 860px}
.download-form .split{display: grid;grid-template-columns: 1fr 1fr;gap: 14px}
.download-form .split.three{grid-template-columns: 1fr 1fr 1fr;margin-bottom: 8px}
.patch-row{border:0;border-radius:0;padding: 10px;margin-bottom: 10px;display: grid;gap: 8px;background: var(--surface-2)}
.patch-row input,.patch-row textarea{padding: 9px;color: var(--ink);min-width: 0;font-size:var(--fs-cap)}
.group{border:0;border-radius:0;padding: 12px 14px 16px;margin: 16px 0}
.group legend{padding: 0 8px;font-size:var(--fs-cap);color: var(--w-72)}
.hint{margin: 0 0 8px;font-size: var(--fs-cap);color: var(--w-56);line-height:var(--lh-body)}
.hint.field-error{color: var(--ink);font-weight:600}
.part-error{margin:-4px 0 8px;padding-inline-start:4px}
.download-form [tabindex="-1"]:focus{outline:none}
.download-form [tabindex="-1"]{scroll-margin-top:80px}
.hint a{color: var(--w-80);border-bottom:0}
.row{display: grid;grid-template-columns: 1fr auto;gap: 8px;align-items: center;margin-bottom: 8px}
.row.two{grid-template-columns: 1fr 1.4fr auto}
.row.part-row{grid-template-columns: 1fr 0.55fr 1.4fr auto}
.row input{padding: 10px;color: var(--ink);min-width: 0}
.icon-btn{width: 34px;height: 34px;border:0;border-radius:0;background: var(--surface-2);color: var(--w-80);display:inline-grid;place-items:center;padding:0}
.icon-btn:disabled{opacity: .35}
.icon-btn.danger{color: var(--ink)}
.steam-import{border-inline-start:0}
.steam-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.steam-row input{flex:1 1 220px;min-width:0;padding:10px;color:var(--ink);font-size:var(--fs-cap)}
.steam-row .btn{border-radius:0}
.steam-force{display:inline-flex;align-items:center;gap:6px;margin:8px 0 0;font-size:var(--fs-cap);color:var(--w-56)}
.steam-note{color:var(--w-72)}
@media (hover:none) and (pointer:coarse){
  .steam-row input{flex:1 1 100%}
  .steam-row .btn{flex:1 1 100%}
}
.game-picked{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 10px;border:0;border-radius:0;margin-bottom:8px;font-size:var(--fs-cap)}
.remove-btn{width:auto;min-width:30px;padding:0 8px;display:inline-flex;align-items:center;justify-content:center;gap:4px;font-size:var(--fs-cap);font-family:var(--face-body)}
.pick-tools .remove-btn{width:auto;height:26px;padding:0 6px}

/* ordered registry picks: one row each, the order buttons on the side */
.pick-list{list-style:none;margin:0 0 10px;padding:0;display:grid;gap:6px}
.pick-list li{display:grid;grid-template-columns:auto minmax(0,1fr) minmax(0,1.2fr) auto;gap:8px;align-items:center;border:0;border-radius:0;padding:6px 8px}
.pick-art{width:auto;height:26px;display:inline-flex;align-items:center;justify-content:center;overflow:visible;flex:none}
.pick-art img{height:auto;width:auto;max-height:26px;max-width:64px;object-fit:contain;aspect-ratio:auto;display:block;background:transparent}
.pick-letter{font-size:var(--fs-cap);font-weight:800;color:var(--w-56)}
.pick-name{font-size:var(--fs-cap);color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pick-url{font-size:var(--fs-cap);color:var(--w-38);direction:ltr;text-align:left;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pick-tools{display:flex;gap:4px}
.pick-tools .icon-btn{width:26px;height:26px;border-radius:0}
.pick-add{display:inline-flex;align-items:center;gap:6px;font-size:var(--fs-cap);color:var(--w-72)}
.pick-add select{color:var(--ink);padding:6px 8px;font-size:var(--fs-cap)}

/* the editions repeater: one block per build, its own parts under it */
.edition-row{border:0;border-radius:0;padding:10px 12px;margin-bottom:10px;display:grid;gap:8px}
.edition-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.edition-head strong{font-size:var(--fs-cap);color:var(--w-38);font-variant-numeric:tabular-nums}
.edition-head select{color:var(--ink);padding:5px 8px;font-size:var(--fs-cap)}
.edition-head .spacer{flex:1}
.edition-parts-head{margin-top:4px;font-size:var(--fs-cap);font-weight:700;color:var(--w-56)}
.default-toggle{display:inline-flex;align-items:center;gap:5px;font-size:var(--fs-cap);color:var(--w-72)}
.edition-add{display:flex;gap:8px;flex-wrap:wrap}
.btn.small{padding: 8px 12px;font-size:var(--fs-cap)}
.logo-preview{margin-top: 6px;background: var(--surface-2);border:0;border-radius:0;padding: 10px;display: inline-block}
.logo-preview img{height: 56px;width: auto;object-fit: contain;display: block}
.form-save-bar{position:sticky;bottom:calc(12px + env(safe-area-inset-bottom,0px));z-index:8;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:16px;padding:10px 12px;border:0;background:var(--surface-2)}
.form-save-bar .save-hint{margin:0;flex:1 1 200px}
.submit{width:auto;min-width:150px;min-height:40px;margin:0}
.admin-only legend{color: var(--ink)}
.chips{display: flex;flex-wrap: wrap;gap: 6px;align-items: center;border:1px solid var(--field-border);border-radius:0;padding: 8px;background: var(--surface-3);min-height: 44px}
.chips:focus-within{border-color:var(--accent)}
.chip{display: inline-flex;align-items: center;gap: 4px;font-size:var(--fs-cap);color: var(--ink);background: var(--surface-2);border:0;border-radius:0;padding: 4px 6px 4px 9px;line-height: 1.4}
.chip button{display: grid;place-items: center;width: 16px;height: 16px;border-radius:0;border:0;background: var(--w-12);color: var(--w-80);padding: 0}
.chip button:hover{background: var(--w-24);color: var(--ink)}
.chip-input{flex: 1;width:auto;min-width: 140px;min-height:0;border:0;border-radius:0;background: transparent;box-shadow:none;color: var(--ink);padding: 4px 2px;outline: none}
.suggest{list-style: none;margin: 8px 0 0;padding: 0;display: grid;gap: 4px;max-height: 220px;overflow: auto}
.suggest button{display: flex;align-items: center;justify-content: space-between;gap: 10px;width: 100%;text-align: start;border:0;border-radius:0;background: var(--surface-2);color: var(--w-80);padding: 7px 10px;font-size:var(--fs-cap)}
.suggest button:hover{color: var(--ink)}
.suggest small{color: var(--w-38);font-size:var(--fs-cap);white-space: nowrap}
.pending-tags{color: var(--ink)}
.legacy-source{margin-top: 10px;border-top:0;padding-top: 10px}
.legacy-source summary{font-size:var(--fs-cap);color: var(--w-56);cursor: pointer;margin-bottom: 8px}
.img-row{display: grid;grid-template-columns: auto 1fr auto auto;gap: 8px;align-items: center;margin-bottom: 8px}
.img-thumb{width: 64px;height: 44px;border:0;border-radius:0;overflow: hidden;background: var(--surface-2);display: grid;place-items: center;flex: none}
.img-thumb img{width: 100%;height: 100%;object-fit: cover;display: block}
.img-blank{font-size:var(--fs-cap);color: var(--w-24)}
.img-row input{padding: 10px;color: var(--ink);min-width: 0}
.cover-tag{font-size:var(--fs-cap);color:var(--accent-ink,var(--paper));background:var(--accent,var(--ink));border-radius:0;padding: 2px 7px;white-space: nowrap}
.img-tools{display: flex;gap: 4px}
.img-tools .icon-btn{width: 28px;height: 28px;font-size:var(--fs-cap)}
.img-actions{display: flex;gap: 8px;flex-wrap: wrap;align-items: center;margin-top: 4px}
.upload-btn{display: inline-flex;align-items: center;gap: 6px;font-size:var(--fs-cap);border:0;border-radius:0;padding: 7px 12px;color: var(--w-80);cursor: pointer}
.upload-btn:hover{color: var(--ink)}
.upload-btn input{display: none}
@media (hover:none) and (pointer:coarse){
  .download-form .split,.download-form .split.three{grid-template-columns: 1fr}
  .row.two{grid-template-columns: 1fr}
  .row.part-row{grid-template-columns: 1fr}
  .row.two .icon-btn{justify-self: end}
  .img-row{grid-template-columns: auto minmax(0,1fr);grid-template-areas: "thumb input" "tools tools"}
  .img-thumb{grid-area: thumb}
  .img-row input{grid-area: input}
  .img-tools{grid-area: tools;justify-self: end}
  .img-tools .icon-btn{width:36px;height:36px}
  .pick-list li{grid-template-columns:auto minmax(0,1fr) auto}
  .pick-url{display:none}
  .group{padding:10px 10px 14px}
  .icon-btn{width:40px;height:40px}
  .pick-tools .icon-btn{width:34px;height:34px}
  .chips{padding:8px}
  .edition-head select,.pick-add select{max-width:100%}
  .form-save-bar{bottom:calc(84px + env(safe-area-inset-bottom,0px));flex-direction:column;align-items:stretch;padding:10px}
  .form-save-bar .save-hint{flex:none}
  .submit{width:100%}
}

.game-picked{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 10px;border:0;border-radius:0;margin-bottom:8px;font-size:var(--fs-cap)}
.game-pick{position:relative}
.game-results{list-style:none;margin:6px 0 0;padding:0;border:0;border-radius:0;max-height:220px;overflow:auto}
.game-results li + li{border-top:0}
.game-results button{display:block;width:100%;text-align:start;background:none;border:0;padding:8px 10px;color:inherit;font:inherit;font-size:var(--fs-cap);cursor:pointer}
.game-results button:hover{background:var(--surface-2)}
</style>
