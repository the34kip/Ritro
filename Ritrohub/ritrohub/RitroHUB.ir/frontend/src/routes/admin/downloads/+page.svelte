<script lang="ts">
  /**
   * /admin/downloads — the review queue as one dense list.
   *
   * Same shape as every other list in the panel: a head with the count, filter chips and a
   * search; a table of one row per listing; a row that opens into its own details, where the
   * note and the three decisions live; and a selection for approving many at once. Nothing
   * destructive is a bare icon: every action is a word.
   *
   * The search filters the rows already read from the server (the queue endpoint pages by
   * status, not by word), which is honest about what it does: it says «تو همین فهرست».
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onDestroy, onMount } from 'svelte';
  import { api, ApiError } from '$lib/api';
  import { faDate } from '$lib/dates';
  import { page as appPage } from '$app/state';
  import DraftsPanel from '$lib/components/admin/DraftsPanel.svelte';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import Pager from '$lib/components/admin/Pager.svelte';
  import Switch from '$lib/components/Switch.svelte';
  import { loadPanel, panel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';
    import DownloadForm from '$lib/components/DownloadForm.svelte';
  import type { SourceSite } from '$lib/api';
  import { loadPatches, syncPatches, type PatchDraft } from '$lib/patches';

  type Row = {
    id: number; slug: string; title: string; kind: string; kind_label: string;
    source_site_name: string; source_site_logo: string; cover: string; tags: string[];
    tags_pending?: string[]; contributor_name: string; status: string; moderation_note: string;
    parts_count: number; created_at: string | null; version?: string; publisher?: string;
    patch_count?: number; editions_count?: number; dlc_count?: number; platforms?: string[];
    video_url?: string; video_provider?: string; video_provider_label?: string;
    is_adult?: boolean; adult_source?: string; adult_score?: number;
    ai_made?: boolean; ai_declared?: boolean; ai_detected?: boolean;
    ai_reasons?: { code: string; label: string; where?: string }[];
  };
  type Counts = Record<string, number>;

  const STATUS: { value: string; label: string }[] = [
    { value: 'pending', label: 'در انتظار' },
    { value: 'approved', label: 'منتشرشده' },
    { value: 'rejected', label: 'ردشده' },
    { value: 'unpublished', label: 'برداشته شده' },
    { value: 'all', label: 'همه' }
  ];

  let rows = $state<Row[]>([]);
  let page = $state(1);
  let pages = $state(1);
  let total = $state(0);
  let counts = $state<Counts>({});
  let kinds = $state<{ value: string; label: string }[]>([]);
  let sources = $state<SourceSite[]>([]);
  let filter = $state('pending');
  let query = $state('');
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let busyId = $state<number | null>(null);
  let bulkBusy = $state(false);
  let openId = $state<number | null>(null);
  let editing = $state<Row | null>(null);
  let adultBusy = $state<number | null>(null);
  let adultScanBusy = $state(false);
  let adultScanNote = $state('');
  let aiBusy = $state<number | null>(null);
  let aiScanBusy = $state(false);
  let aiScanNote = $state('');
  let editingPatches = $state<PatchDraft[]>([]);
  let notes = $state<Record<number, string>>({});
  let picked = $state<number[]>([]);
  let importUrl = $state('');
  let importBusy = $state(false);
  let importError = $state('');
  let importNote = $state('');
  let gameqMax = $state(100);
  let gameqBusy = $state(false);
  let gameqRun = $state<any>(null);
  let gameqError = $state('');
  let gameqTimer: ReturnType<typeof setInterval> | null = null;
  let steamBusy = $state(false);
  let steamRunning = $state(false);
  let steamLast = $state<any>(null);
  let steamError = $state('');
  let steamTimer: ReturnType<typeof setInterval> | null = null;
  // Release 81: Steam's most-popular crawler across Iranian sites (persisted off switch).
  let crawlerSettings = $state<any>({ enabled: false, window_start: '', window_end: '', max_per_run: 25, delay_seconds: 1.5 });
  let crawlerRunning = $state(false);
  let crawlerLast = $state<any>(null);
  let crawlerSites = $state<{ key: string; name: string }[]>([]);
  let crawlerOptions = $state<any>({});
  let crawlerError = $state('');
  let crawlerNotice = $state('');
  let crawlerBusy = $state(false);
  let crawlerTimer: ReturnType<typeof setInterval> | null = null;
  let crawlerMax = $state(25);
  let crawlerDelay = $state(1.5);
  let crawlerWindowStart = $state('');
  let crawlerWindowEnd = $state('');

  // The server already only lets content staff in here; the form asks these to know it may
  // approve a listing and register a brand-new tag as approved.
  const canApprove = $derived(Boolean(panel.data?.capabilities.content));
  const canApproveTags = $derived(Boolean(panel.data?.capabilities.content));
  const canDelete = $derived(Boolean(panel.data?.capabilities.delete_downloads));

  let deleting = $state<Row | null>(null);
  let deleteText = $state('');
  let deleteBusy = $state(false);

  const statusLabel = (status: string) =>
    STATUS.find((item) => item.value === status)?.label ?? status;

  const pickable = $derived(rows.filter((row) => row.status === 'pending'));

  onDestroy(() => {
    if (gameqTimer) clearInterval(gameqTimer);
    if (steamTimer) clearInterval(steamTimer);
    if (crawlerTimer) clearInterval(crawlerTimer);
  });

  onMount(() => {
    loadPanel();
    load('pending');
    refreshGameq();
    refreshSteamSync();
    refreshCrawler();
    // A deep link from the «پیش نویس ها» list: /admin/downloads?open=<id> opens that draft in
    // the editor right away (any content staff account, not only its author).
    if (typeof location !== 'undefined') {
      const want = Number(new URLSearchParams(location.search).get('open') || 0);
      if (want > 0) openDraftById(want);
    }
  });

  async function openDraftById(id: number) {
    try {
      const payload = await api<{ items: Row[] }>('/api/admin/downloads/drafts?limit=100');
      const row = (payload.items ?? []).find((item) => Number(item.id) === id);
      if (row) { await openEditor(row); return; }
      error = 'این پیش نویس پیدا نشد؛ شاید منتشر یا حذف شده';
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'پیش نویس نیامد؛ یه بار دیگه بزن';
    }
  }

  async function load(next = filter, nextPage = page) {
    if (draftTab) { loading = false; return; }
    loading = true; error = '';
    try {
      const params = new URLSearchParams({
        status: String(next), q: query.trim(), page: String(nextPage), per_page: '30'
      });
      const payload = await api<{ items: Row[]; counts: Counts; kinds: { value: string; label: string }[]; total: number; pages: number; page: number }>(
        `/api/admin/downloads?${params.toString()}`);
      rows = payload.items ?? [];
      counts = payload.counts ?? {};
      kinds = payload.kinds ?? [];
      page = payload.page ?? nextPage;
      pages = payload.pages ?? 1;
      total = payload.total ?? rows.length;
      filter = next;
      picked = [];
      notes = Object.fromEntries(rows.map((row) => [row.id, row.moderation_note ?? '']));
      if (!sources.length) {
        try {
          const list = await api<{ items: SourceSite[] }>('/api/admin/sources?per_page=100');
          sources = list.items ?? [];
        } catch { sources = []; }
      }
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'صف بررسی نیامد؛ یه بار دیگه بزن';
    } finally { loading = false; }
  }

  function changeFilter(next: string) {
    load(next, 1);
  }

  async function moderate(id: number, action: 'approve' | 'reject' | 'unpublish') {
    if (busyId) return;
    const note = (notes[id] ?? '').trim();
    if (action === 'reject' && !note) { error = 'برای رد کردن، دلیلش رو تو یادداشت بنویس'; return; }
    busyId = id; error = ''; notice = '';
    try {
      await api(`/api/admin/downloads/${id}/moderate`, { method: 'POST', body: JSON.stringify({ action, note }) });
      notice = action === 'approve' ? 'مطلب منتشر شد' : action === 'reject' ? 'مطلب رد شد' : 'مطلب از دسترس عمومی برداشته شد';
      await load(filter, page);
      loadPanel(true);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'انجام نشد؛ یه بار دیگه بزن';
    } finally { busyId = null; }
  }

  /** Approve every picked row, one ordinary request each, and say how many went through. */
  async function approvePicked() {
    if (bulkBusy || !picked.length) return;
    bulkBusy = true; error = ''; notice = '';
    let done = 0;
    let failed = '';
    for (const id of picked) {
      try {
        await api(`/api/admin/downloads/${id}/moderate`, { method: 'POST', body: JSON.stringify({ action: 'approve', note: '' }) });
        done += 1;
      } catch (cause) {
        if (!failed) failed = cause instanceof Error ? cause.message : 'یکی از مطلب ها تأیید نشد';
      }
    }
    await load(filter, page);
    loadPanel(true);
    bulkBusy = false;
    notice = done ? `${fa(done)} مطلب منتشر شد` : '';
    if (failed) error = `${failed}${done ? ' بقیه منتشر شدن' : ''}`;
  }

  function askDelete(row: Row) {
    deleting = row.id === deleting?.id ? null : row;
    deleteText = '';
    error = ''; notice = '';
  }

  function deleteConfirmed(row: Row) {
    const typed = deleteText.trim();
    return typed === row.title.trim() || typed === 'حذف';
  }

  async function deleteListing(row: Row) {
    if (deleteBusy || !deleteConfirmed(row)) return;
    deleteBusy = true; error = ''; notice = '';
    try {
      await api(`/api/admin/downloads/${row.id}`, { method: 'DELETE' });
      if (editing?.id === row.id) editing = null;
      deleting = null;
      deleteText = '';
      notice = `«${row.title}» برای همیشه حذف شد`;
      await load(filter, page);
      loadPanel(true);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'حذف نشد؛ یه بار دیگه بزن';
    } finally {
      deleteBusy = false;
    }
  }

  function togglePick(id: number) {
    picked = picked.includes(id) ? picked.filter((row) => row !== id) : [...picked, id];
  }
  function pickAll() {
    picked = pickable.map((row) => row.id);
  }

  /** Release 102: the staff 18+ toggle of one listing (manual always wins over the heuristic). */
  async function toggleAdult(row: any) {
    if (adultBusy) return;
    adultBusy = row.id; error = ''; notice = '';
    try {
      const result = await api<{ is_adult: boolean; message: string }>(`/api/admin/downloads/${row.id}/adult`, {
        method: 'PATCH', body: JSON.stringify({ is_adult: !row.is_adult })
      });
      notice = result.message || 'علامت ۱۸+ ثبت شد.';
      if (editing?.id === row.id) editing = { ...(editing as any), is_adult: result.is_adult, adult_source: 'manual' };
      await load(filter, page);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'علامت ۱۸+ ثبت نشد؛ یه بار دیگه بزن';
    } finally {
      adultBusy = null;
    }
  }

  /** Release 102: run the local image heuristic over unchecked listings. */
  async function scanAdult() {
    if (adultScanBusy) return;
    adultScanBusy = true; error = ''; adultScanNote = '';
    try {
      const result = await api<{ checked: number; flagged: number; images: number; remaining: number }>(
        '/api/admin/downloads/adult-scan', { method: 'POST', body: JSON.stringify({ limit: 100 }) }
      );
      adultScanNote = `${fa(result.checked)} مطلب و ${fa(result.images)} تصویر بررسی شد · ${fa(result.flagged)} مطلب ۱۸+ علامت خورد · باقی مانده: ${fa(result.remaining)}`;
      await load(filter, page);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'اسکن تصاویر انجام نشد؛ یه بار دیگه بزن';
    } finally {
      adultScanBusy = false;
    }
  }

  /** Release 108: staff toggle of the «ساخته شده با هوش مصنوعی» badge. */
  async function toggleAi(row: any) {
    if (aiBusy) return;
    aiBusy = row.id; error = ''; notice = '';
    try {
      const result = await api<{ ai_declared: boolean; ai_detected: boolean; ai_made: boolean; message: string }>(
        `/api/admin/downloads/${row.id}/ai`, {
          method: 'PATCH', body: JSON.stringify({ ai_declared: !row.ai_declared })
        }
      );
      notice = result.message || 'علامت هوش مصنوعی ثبت شد.';
      if (editing?.id === row.id) editing = { ...(editing as any), ai_declared: result.ai_declared, ai_made: result.ai_made };
      await load(filter, page);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'علامت هوش مصنوعی ثبت نشد؛ یه بار دیگه بزن';
    } finally {
      aiBusy = null;
    }
  }

  /** Release 108: the panel action «بررسی هوش مصنوعی» on one listing. */
  async function checkAi(row: any) {
    if (aiBusy) return;
    aiBusy = row.id; error = ''; notice = '';
    try {
      const result = await api<any>(`/api/admin/downloads/${row.id}/ai-check`, { method: 'POST' });
      notice = result.message || 'بررسی هوش مصنوعی انجام شد.';
      if (editing?.id === row.id) editing = {
        ...(editing as any),
        ai_declared: result.ai_declared, ai_detected: result.ai_detected,
        ai_made: result.ai_made, ai_reasons: result.ai_reasons ?? []
      };
      await load(filter, page);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'بررسی هوش مصنوعی انجام نشد؛ یه بار دیگه بزن';
    } finally {
      aiBusy = null;
    }
  }

  /** Release 108: batch AI check over listings that were never checked. */
  async function scanAi() {
    if (aiScanBusy) return;
    aiScanBusy = true; error = ''; aiScanNote = '';
    try {
      const result = await api<{ checked: number; flagged: number; remaining: number }>(
        '/api/admin/downloads/ai-scan', { method: 'POST', body: JSON.stringify({ limit: 100 }) }
      );
      aiScanNote = `${fa(result.checked)} مطلب بررسی شد · ${fa(result.flagged)} مطلب علامت هوش مصنوعی خورد · باقی مانده: ${fa(result.remaining)}`;
      await load(filter, page);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'بررسی هوش مصنوعی انجام نشد؛ یه بار دیگه بزن';
    } finally {
      aiScanBusy = false;
    }
  }

  async function openEditor(row: { id: number; slug: string; title?: string }) {
    error = ''; notice = '';
    editingPatches = [];
    // The queue row carries only the counts. Load the whole listing BEFORE mounting the
    // form: the form initializes its state once from `initial`, so opening it with the
    // partial queue row left body/parts/editions empty and saving failed validation (or
    // wiped those lists). If the full row does not arrive, say so instead of opening a
    // form that cannot save.
    try {
      const payload = await api<{ listing: any }>(`/api/downloads/${encodeURIComponent(row.slug)}`);
      if (!payload?.listing) throw new Error('اطلاعات کامل مطلب نیامد؛ یه بار دیگه بزن');
      editing = { ...(row as any), ...payload.listing };
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'اطلاعات کامل مطلب نیامد؛ یه بار دیگه بزن';
      return;
    }
    try { editingPatches = await loadPatches(row.id); } catch { editingPatches = []; }
  }

  /** After «ذخیرهٔ اطلاعات استیم» wrote the listing: refresh the queue list.
   *  The form itself already took the saved tags, cover and text from the apply answer
   *  (release 74); reassigning `editing` here only replaced the `initial` prop, which the
   *  mounted form ignores, so the old refetch is gone. */
  async function afterSteamApply() {
    await load(filter, page);
  }

  async function saveEdit(payload: any) {
    if (!editing || busyId) return;
    // The update endpoint refuses unknown fields, so the patch entries travel on their own
    // endpoints: the listing is saved first, then the diff of its news is written.
    const { patches = [], ...fields } = payload;
    busyId = editing.id; error = ''; notice = '';
    try {
      await api(`/api/admin/downloads/${editing.id}`, { method: 'PUT', body: JSON.stringify({ ...fields, status: fields.status ?? editing.status }) });
      let extra = '';
      try {
        const written = await syncPatches(editing.id, editingPatches, patches);
        if (written) extra = ` ${fa(written)} تغییر هم ثبت شد`;
      } catch {
        extra = ' ولی اخبار و تغییرات ثبت نشد؛ یه بار دیگه ذخیره کن';
      }
      notice = `تغییرات ذخیره شد.${extra}`;
      editing = null;
      await load(filter, page);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'تغییرات ذخیره نشد؛ یه بار دیگه بزن';
      const field = cause instanceof ApiError ? cause.field : '';
      if (!field) error = message;
      return { error: message, field };
    } finally { busyId = null; }
  }

  async function refreshGameq() {
    try {
      const result = await api<{ current: any; runs: any[] }>('/api/admin/games/gameq/crawl');
      gameqRun = result.current ?? null;
      if (gameqRun?.status !== 'running' && gameqTimer) {
        clearInterval(gameqTimer); gameqTimer = null;
      }
    } catch { /* keep the last known status */ }
  }

  async function startGameq() {
    if (gameqBusy) return;
    gameqBusy = true; gameqError = '';
    try {
      const result = await api<{ run: any; message: string }>('/api/admin/games/gameq/crawl', {
        method: 'POST', body: JSON.stringify({ max_per_run: Number(gameqMax) || 100 })
      });
      gameqRun = result.run;
      if (gameqTimer) clearInterval(gameqTimer);
      gameqTimer = setInterval(refreshGameq, 3000);
    } catch (cause) {
      gameqError = cause instanceof Error ? cause.message : 'شروع خزش GameQ انجام نشد؛ یه بار دیگه بزن';
    } finally {
      gameqBusy = false;
    }
  }

  async function refreshSteamSync() {
    try {
      const result = await api<{ running: boolean; last: any; current: any }>('/api/admin/steam/sync');
      steamRunning = Boolean(result.running);
      steamLast = result.last ?? result.current ?? null;
      if (!steamRunning && steamTimer) {
        clearInterval(steamTimer); steamTimer = null;
      }
    } catch { /* keep the last known status */ }
  }

  async function startSteamSync() {
    if (steamBusy || steamRunning) return;
    steamBusy = true; steamError = '';
    try {
      await api<{ run: any; message: string }>('/api/admin/steam/sync', { method: 'POST' });
      steamRunning = true;
      if (steamTimer) clearInterval(steamTimer);
      steamTimer = setInterval(refreshSteamSync, 3000);
    } catch (cause) {
      steamError = cause instanceof Error ? cause.message : 'شروع سینک استیم انجام نشد؛ یه بار دیگه بزن';
    } finally {
      steamBusy = false;
    }
  }

  function applyCrawler(result: any) {
    if (result?.settings) {
      crawlerSettings = result.settings;
      crawlerMax = Number(result.settings.max_per_run) || 25;
      crawlerDelay = Number(result.settings.delay_seconds) || 1.5;
      crawlerWindowStart = result.settings.window_start || '';
      crawlerWindowEnd = result.settings.window_end || '';
    }
    crawlerRunning = Boolean(result?.running);
    crawlerLast = result?.last ?? null;
    crawlerSites = Array.isArray(result?.sites) ? result.sites : [];
    crawlerOptions = result?.options ?? {};
    if (typeof result?.message === 'string' && result.message) crawlerNotice = result.message;
  }

  async function refreshCrawler() {
    try {
      const result = await api<any>('/api/admin/steam-crawler/status');
      applyCrawler(result);
      if (!crawlerRunning && crawlerTimer) {
        clearInterval(crawlerTimer); crawlerTimer = null;
      }
    } catch { /* keep the last known status */ }
  }

  async function saveCrawler(patch: Record<string, any>) {
    crawlerError = '';
    try {
      const result = await api<any>('/api/admin/steam-crawler/settings', {
        method: 'PATCH', body: JSON.stringify(patch)
      });
      applyCrawler(result);
      if (crawlerRunning && !crawlerTimer) crawlerTimer = setInterval(refreshCrawler, 3000);
      if (!crawlerRunning && crawlerTimer) { clearInterval(crawlerTimer); crawlerTimer = null; }
    } catch (cause) {
      crawlerError = cause instanceof Error ? cause.message : 'ذخیره تنظیمات کراولر انجام نشد؛ یه بار دیگه بزن';
    }
  }

  async function saveCrawlerSettings() {
    await saveCrawler({
      window_start: crawlerWindowStart.trim(),
      window_end: crawlerWindowEnd.trim(),
      max_per_run: Number(crawlerMax) || 25,
      delay_seconds: Number(crawlerDelay) || 1.5
    });
  }

  async function runCrawlerOnce() {
    if (crawlerBusy || crawlerRunning) return;
    crawlerBusy = true; crawlerError = ''; crawlerNotice = '';
    try {
      const result = await api<any>('/api/admin/steam-crawler/run', {
        method: 'POST', body: JSON.stringify({ max_per_run: Number(crawlerMax) || 25 })
      });
      applyCrawler(result);
      if (crawlerTimer) clearInterval(crawlerTimer);
      crawlerTimer = setInterval(refreshCrawler, 2500);
    } catch (cause) {
      crawlerError = cause instanceof Error ? cause.message : 'شروع کراولر انجام نشد؛ یه بار دیگه بزن';
    } finally {
      crawlerBusy = false;
    }
  }

  async function stopCrawler() {
    crawlerError = '';
    try {
      const result = await api<any>('/api/admin/steam-crawler/stop', { method: 'POST' });
      applyCrawler(result);
      if (crawlerTimer) { clearInterval(crawlerTimer); crawlerTimer = null; }
      await refreshCrawler();
    } catch (cause) {
      crawlerError = cause instanceof Error ? cause.message : 'توقف کراولر انجام نشد؛ یه بار دیگه بزن';
    }
  }

  async function importByLink(event: SubmitEvent) {
    event.preventDefault();
    const url = importUrl.trim();
    if (!url || importBusy) return;
    importBusy = true; importError = ''; importNote = '';
    try {
      const result = await api<{ listing: any; message: string; unread: string[] }>('/api/admin/games/import-link', {
        method: 'POST', body: JSON.stringify({ url })
      });
      importNote = result.message || 'پیش نویس بازی ساخته شد.';
      importUrl = '';
      await load('pending', 1);
      if (result.listing) {
        await openEditor({ id: result.listing.id, slug: result.listing.slug, title: result.listing.title });
      }
    } catch (cause) {
      importError = cause instanceof Error ? cause.message : 'افزودن با لینک انجام نشد؛ یه بار دیگه بزن';
    } finally {
      importBusy = false;
    }
  }
  let draftTab = $derived(appPage.url.searchParams.get('status') === 'draft');
</script>

{#snippet deleteConfirm(row: Row)}
  <div class="delete-confirm" role="group" aria-label={`تأیید حذف کامل ${row.title}`}>
    <p class="hint">این کار برگشت پذیر نیست و مطلب با همهٔ نسخه ها، پارت ها و نظر هاش پاک می شه. اگه فقط می خوای از سایت برداشته بشه، «از سایت برش دار» کافیه.</p>
    <label for={`delete-${row.id}`}>برای تأیید، عنوان مطلب یا کلمهٔ «حذف» رو بنویس</label>
    <input id={`delete-${row.id}`} bind:value={deleteText} maxlength="120" autocomplete="off"
           placeholder={row.title} />
    <div class="row-actions">
      <button class="btn small" type="button" onclick={() => deleteListing(row)}
              disabled={deleteBusy || !deleteConfirmed(row)}>
        {deleteBusy ? 'داره حذف می کنه…' : 'حذف کامل و برگشت ناپذیر'}
      </button>
      <button class="btn secondary small" type="button" onclick={() => { deleting = null; deleteText = ''; }}
              disabled={deleteBusy}>بی خیال</button>
    </div>
  </div>
{/snippet}

<Seo
  title="مدیریت مطلب ها | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست وجو نمی آید."
  path="/admin/downloads"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="downloads" title="مطلب ها"
  description="هر مطلب تازه با وضعیت «در انتظار» می آد. روی هر ردیف بزن تا جزئیاتش باز شه؛ اون جا یادداشت می نویسی و تأیید یا رد می کنی.">
  <nav class="admin-tabs" aria-label="بخش های مطلب ها">
    <a class="chip" class:active={!draftTab} href="/admin/downloads">همهٔ مطلب ها</a>
    <a class="chip" class:active={draftTab} href="/admin/downloads?status=draft">پیش نویس های تیم</a>
  </nav>
{#if draftTab}
    <DraftsPanel />
  {:else}
  <details class="link-import">
    <summary>افزودن بازی با لینک</summary>
    <p class="hint">لینک صفحهٔ بازی (استیم یا سایت دانلود) را بچسبان؛ عنوان، توضیحات، کاور، ژانرها و منبع خوانده می شود و یک پیش نویس بازی ساخته می شود. هیچ فایلی آپلود نمی شود و هر بخشی که خوانده نشد جداگانه گفته می شود.</p>
    <form class="link-import-form" onsubmit={importByLink}>
      <input type="url" bind:value={importUrl} dir="ltr" maxlength="1024" required
             placeholder="https://store.steampowered.com/app/... یا لینک سایت دانلود" aria-label="لینک بازی" />
      <button class="btn small" type="submit" disabled={importBusy}>{importBusy ? 'داره می خواند…' : 'افزودن بازی با لینک'}</button>
    </form>
    {#if importError}<p class="error" role="alert">{importError}</p>{/if}
    {#if importNote}<p class="success" role="status">{importNote}</p>{/if}
    <div class="gameq-crawl">
      <h3>علامت گذاری محتوای +۱۸</h3>
      <p class="hint">تصاویر مطلب هایی که هنوز بررسی نشده اند با یک تشخیص محلی نسبت رنگ پوست بررسی می شوند و مطلب مشکوک علامت ۱۸+ می خورد (کاور تار و نشان «محتوای +۱۸» تا وقتی کاربر از تنظیمات حسابش روشنش کند). علامت دستی هر مطلب هم در جزئیات همان مطلب هست و همیشه بر تشخیص خودکار مقدم است.</p>
      <div class="link-import-form">
        <button class="btn secondary small" type="button" onclick={scanAdult} disabled={adultScanBusy}>
          {adultScanBusy ? 'داره تصویرها را می بیند…' : 'اسکن تصاویر +۱۸'}
        </button>
      </div>
      {#if adultScanNote}<p class="hint gameq-status">{adultScanNote}</p>{/if}
    </div>
    <div class="gameq-crawl">
      <h3>بررسی هوش مصنوعی</h3>
      <p class="hint">تصاویر مطلب های بررسی نشده برای نشانه های ساخت با هوش مصنوعی (پارامترهای Stable Diffusion و ComfyUI، Midjourney، DALL-E، C2PA، فیلد Software) و متن توضیح برای عبارت های صریح بررسی می شوند. مطلب علامت خورده نشان «ساخته شده با هوش مصنوعی» می گیرد و تصمیم انتشار با ادمین است.</p>
      <div class="link-import-form">
        <button class="btn secondary small" type="button" onclick={scanAi} disabled={aiScanBusy}>
          {aiScanBusy ? 'داره بررسی می کنه…' : 'بررسی همه مطلب های بررسی نشده'}
        </button>
      </div>
      {#if aiScanNote}<p class="hint gameq-status">{aiScanNote}</p>{/if}
    </div>
    <div class="gameq-crawl">
      <h3>خزش دسته جمعی GameQ</h3>
      <p class="hint">از دسته های دانلود بازی و فارسی ساز GameQ صفحه به صفحه می خواند و برای هر پست یک پیش نویس می سازد (بازی یا فارسی ساز)؛ پست های تکراری رد می شوند و هیچ فایلی دانلود نمی شود. کاور و بنر از Steam گرفته می شود و اگر بازی در Steam پیدا نشد از عکس خود سایت.</p>
      <div class="link-import-form">
        <label class="gameq-max">سقف این اجرا
          <input type="number" min="1" max="500" bind:value={gameqMax} />
        </label>
        <button class="btn secondary small" type="button" onclick={startGameq} disabled={gameqBusy || gameqRun?.status === 'running'}>
          {gameqBusy || gameqRun?.status === 'running' ? 'داره می گرده…' : 'شروع خزش GameQ'}
        </button>
        <button class="btn secondary small" type="button" onclick={refreshGameq}>به روز کردن وضعیت</button>
      </div>
      {#if gameqError}<p class="error" role="alert">{gameqError}</p>{/if}
      {#if gameqRun}
        <p class="hint gameq-status">
          وضعیت: {gameqRun.status === 'running' ? 'در حال اجرا' : gameqRun.status === 'done' ? 'تمام شده' : 'خطا'}
          · صفحه: {fa(gameqRun.pages_fetched || 0)} · دیده شده: {fa(gameqRun.posts_seen || 0)}
          · ساخته شد: {fa(gameqRun.created || 0)} · تکراری: {fa(gameqRun.skipped || 0)} · خطا: {fa(gameqRun.failed || 0)}
        </p>
        {#if gameqRun.current}<p class="hint" dir="ltr">{gameqRun.current}</p>{/if}
        {#if gameqRun.items?.length}
          <ul class="gameq-items">
            {#each gameqRun.items.slice(-20) as item (item.id)}
              <li><span>{item.title}</span> <small>{item.kind === 'localization' ? 'فارسی ساز' : 'بازی'} · #{fa(item.id)}</small></li>
            {/each}
          </ul>
        {/if}
        {#if gameqRun.errors?.length}
          <ul class="gameq-errors">{#each gameqRun.errors as line (line)}<li dir="ltr">{line}</li>{/each}</ul>
        {/if}
      {/if}
    </div>
    <div class="gameq-crawl steam-sync">
      <h3>سینک محبوب ها با استیم</h3>
      <p class="hint">فهرست پربازی شده ها و پرفروش ها و تازه های استیم خوانده می شود، رتبهٔ استیم روی بازی های ما ثبت می شود و بازی هایی که شناسهٔ استیم ندارند با جست وجوی نام پیدا و پیشنهاد می شوند. پیش نویس ها فقط پیشنهاد می گیرند.</p>
      <div class="link-import-form">
        <button class="btn secondary small" type="button" onclick={startSteamSync} disabled={steamBusy || steamRunning}>
          {steamBusy || steamRunning ? 'داره سینک می کنه…' : 'سینک محبوب ها با استیم'}
        </button>
        <button class="btn secondary small" type="button" onclick={refreshSteamSync}>به روز کردن وضعیت</button>
      </div>
      {#if steamError}<p class="error" role="alert">{steamError}</p>{/if}
      {#if steamRunning}
        <p class="hint gameq-status">وضعیت: در حال اجرا…</p>
      {:else if steamLast}
        <p class="hint gameq-status">
          آخرین سینک: {steamLast.finished_at || steamLast.started_at || '—'}
          · رتبه خورده: {fa(steamLast.counts?.ranked || 0)}
          · شناسه از لینک: {fa(steamLast.counts?.linked_from_links || 0)}
          · تطبیق خودکار: {fa(steamLast.counts?.matched || 0)}
          · پیشنهاد پیش نویس: {fa(steamLast.counts?.proposed || 0)}
          · منبع ناموفق: {fa(steamLast.counts?.sources_failed || 0)}
        </p>
        {#if steamLast.errors?.length}
          <ul class="gameq-errors">{#each steamLast.errors as line (line)}<li dir="auto">{line}</li>{/each}</ul>
        {/if}
        {#if steamLast.matched?.length || steamLast.proposals?.length}
          <ul class="gameq-items">
            {#each [...(steamLast.matched || []), ...(steamLast.proposals || [])].slice(0, 12) as item (String(item.id) + item.status)}
              <li><span>{item.title} → {item.name}</span> <small>{item.status === 'auto' ? 'تطبیق' : 'پیشنهاد'} · اطمینان {item.score} · #{fa(item.id)}</small></li>
            {/each}
          </ul>
        {/if}
      {:else}
        <p class="hint">هنوز سینکی اجرا نشده.</p>
      {/if}
    </div>
    <div class="gameq-crawl steam-crawler">
      <h3>کراولر محبوب های استیم در سایت های ایرانی</h3>
      <p class="hint">از فهرست محبوب استیم (پربازی شده ها و پرفروش ها) عنوان هر بازی را در سایت های ایرانی (اول GameQ) جست وجو می کند و برای تطبیق مطمئن یک پیش نویس با لینک منبع، ژانرهای استیم و کاور و بنر و لوگوی استیم می سازد؛ بازی هایی که از قبل در سایت هستند رد می شوند. پیش فرض خاموش است، فقط با روشن کردن یا اجرای یک بار شروع می شود و در پایان فهرست خودش می ایستد.</p>
      <div class="crawler-toggle">
        <Switch checked={Boolean(crawlerSettings.enabled)} label="روشن بودن کراولر (پیش فرض خاموش)"
                onchange={(value) => saveCrawler({ enabled: value })} />
        {#if crawlerRunning}<span class="crawler-pill">در حال اجرا</span>{/if}
      </div>
      <div class="link-import-form crawler-settings">
        <label class="gameq-max">سقف این اجرا
          <input type="number" min="1" max={Number(crawlerOptions.max_per_run_limit) || 200} bind:value={crawlerMax} />
        </label>
        <label class="gameq-max">فاصله (ثانیه)
          <input type="number" min={Number(crawlerOptions.delay_min) || 0.5} max={Number(crawlerOptions.delay_max) || 10} step="0.1" bind:value={crawlerDelay} />
        </label>
        <label class="gameq-max">از ساعت
          <input type="time" bind:value={crawlerWindowStart} />
        </label>
        <label class="gameq-max">تا ساعت
          <input type="time" bind:value={crawlerWindowEnd} />
        </label>
        <button class="btn secondary small" type="button" onclick={saveCrawlerSettings}>ذخیرهٔ تنظیمات</button>
      </div>
      <div class="link-import-form">
        <button class="btn secondary small" type="button" onclick={runCrawlerOnce} disabled={crawlerBusy || crawlerRunning}>
          {crawlerBusy || crawlerRunning ? 'داره می گرده…' : 'اجرای یک بار روی فهرست'}
        </button>
        <button class="btn secondary small" type="button" onclick={stopCrawler} disabled={!crawlerRunning}>توقف</button>
        <button class="btn secondary small" type="button" onclick={refreshCrawler}>به روز کردن وضعیت</button>
      </div>
      {#if crawlerError}<p class="error" role="alert">{crawlerError}</p>{/if}
      {#if crawlerNotice}<p class="success" role="status">{crawlerNotice}</p>{/if}
      {#if crawlerSites.length}
        <p class="hint crawler-sites">سایت های جست وجو: {crawlerSites.map((site) => site.name).join('، ')}{crawlerSettings.window_start ? ` · بازهٔ روزانه ${crawlerSettings.window_start} تا ${crawlerSettings.window_end} به وقت تهران` : ' · بدون بازهٔ زمانی؛ فقط وقتی روشن است'} · فاصلهٔ بین اجراها {Number(crawlerOptions.cooldown_minutes) || 60} دقیقه</p>
      {/if}
      {#if crawlerLast}
        <p class="hint gameq-status">
          وضعیت: {crawlerLast.status === 'running' ? 'در حال اجرا' : crawlerLast.status === 'stopped' ? 'متوقف شده' : crawlerLast.status === 'failed' ? 'خطا' : 'تمام شده'}
          · پردازش شده: {fa(crawlerLast.counts?.processed || 0)}
          · ساخته شده: {fa(crawlerLast.counts?.created || 0)}
          · رد شده: {fa(crawlerLast.counts?.skipped || 0)}
          · بدون تطبیق: {fa(crawlerLast.counts?.no_match || 0)}
          · ناموفق: {fa(crawlerLast.counts?.failed || 0)}
        </p>
        {#if crawlerLast.current}<p class="hint" dir="auto">{crawlerLast.current}</p>{/if}
        {#if crawlerLast.error}<p class="error" role="alert">{crawlerLast.error}</p>{/if}
        {#if crawlerLast.items?.length}
          <ul class="gameq-items">
            {#each [...crawlerLast.items].slice(-15).reverse() as item (item.listing_id)}
              <li><span>{item.title}</span> <small>{item.site} · اطمینان {item.score} · #{fa(item.listing_id)}</small></li>
            {/each}
          </ul>
        {/if}
        {#if crawlerLast.errors?.length}
          <ul class="gameq-errors">{#each crawlerLast.errors as line (line)}<li dir="auto">{line}</li>{/each}</ul>
        {/if}
      {:else}
        <p class="hint">هنوز اجرایی نداشته.</p>
      {/if}
    </div>
  </details>
  <div class="list-head">
    <span class="list-count">{fa(total)} مطلب</span>
    <div class="filters">
      {#each STATUS as tab (tab.value)}
        <button class="chip" class:active={filter === tab.value} type="button" onclick={() => changeFilter(tab.value)}>
          {tab.label}{#if tab.value !== 'all' && counts[tab.value] !== undefined}<small>{fa(counts[tab.value])}</small>{/if}
        </button>
      {/each}
    </div>
    <form class="list-tools" onsubmit={(event) => { event.preventDefault(); load(filter, 1); }}>
      <label class="list-search">
        <input type="search" bind:value={query} maxlength="80" placeholder="عنوان، نشانی یا سازنده…" aria-label="جست وجو در مطلب ها" />
      </label>
      <button class="btn secondary small" type="submit" disabled={loading}>
        {loading ? 'داره میاد…' : 'جست وجو'}
      </button>
    </form>
  </div>

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}

  {#if editing}
    <section class="editor">
      <header class="editor-head">
        <h2>ویرایش کامل: {editing.title}</h2>
        <div class="row-actions">
          <button class="btn secondary small" type="button" onclick={() => toggleAdult(editing)} disabled={adultBusy === editing.id}>
            {editing.is_adult ? 'برداشتن علامت ۱۸+' : 'علامت ۱۸+'}
          </button>
          <button class="btn secondary small" type="button" onclick={() => checkAi(editing)} disabled={aiBusy === editing.id}>
            {aiBusy === editing.id ? 'داره بررسی می کنه…' : 'بررسی هوش مصنوعی'}
          </button>
          <button class="btn secondary small" type="button" onclick={() => (editing = null)}>بستن ویرایش</button>
        </div>
      </header>
      {#key editing.id}
        <DownloadForm mode="admin" {kinds} {sources} canApprove canApproveTags isPro={Boolean(panel.data?.is_pro)}
                      busy={busyId === editing.id} initial={editing} patches={editingPatches}
                      onsubmit={saveEdit} onapplied={afterSteamApply} />
      {/key}
      {#if canDelete}
        <div class="delete-zone">
          <button class="btn secondary small" type="button" onclick={() => askDelete(editing)}
                  disabled={deleteBusy} aria-expanded={deleting?.id === editing.id}>حذف کامل</button>
          {#if deleting?.id === editing.id}
            {@render deleteConfirm(editing)}
          {/if}
        </div>
      {/if}
    </section>
  {/if}

  {#if picked.length}
    <div class="bulk-bar">
      <span>{fa(picked.length)} انتخاب شده</span>
      <span class="spacer"></span>
      <button class="btn small" type="button" onclick={approvePicked} disabled={bulkBusy}>
        {bulkBusy ? 'داره تأیید می کنه…' : 'تأیید و انتشار همه'}
      </button>
      <button class="link-btn" type="button" onclick={() => (picked = [])}>انتخاب رو بردار</button>
    </div>
  {/if}

  {#if loading && !rows.length}
    <div class="empty-state">صف داره میاد…</div>
  {:else if !rows.length}
    <div class="empty-state">
      {#if query.trim()}
        <p>با «{query.trim()}» چیزی تو این فهرست پیدا نشد.</p>
        <button class="btn secondary small" type="button" onclick={() => { query = ''; load(filter, 1); }}>جست وجو رو پاک کن</button>
      {:else}
        <p>هیچ مطلبی با وضعیت «{statusLabel(filter)}» نیست.</p>
        <a class="btn" href="/admin/publish">مطلب تازه بساز</a>
      {/if}
    </div>
  {:else}
    <div class="table-wrap">
      <table class="dense">
        <thead>
          <tr>
            <th class="pick">
              <input type="checkbox" aria-label="انتخاب همهٔ مطلب های در انتظار"
                     checked={picked.length > 0 && picked.length === pickable.length}
                     onchange={() => (picked.length === pickable.length ? (picked = []) : pickAll())}
                     disabled={!pickable.length} />
            </th>
            <th>مطلب</th>
            <th>وضعیت</th>
            <th>نسخه و پارت</th>
            <th>تاریخ</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {#each rows as row (row.id)}
            <tr class:is-selected={picked.includes(row.id)}>
              <td class="pick">
                <input type="checkbox" aria-label={`انتخاب ${row.title}`}
                       checked={picked.includes(row.id)} disabled={row.status !== 'pending'}
                       onchange={() => togglePick(row.id)} />
              </td>
              <td data-label="مطلب">
                <button class="row-title as-link" type="button" onclick={() => (openId = openId === row.id ? null : row.id)} aria-expanded={openId === row.id}>
                  {row.title}
                </button>
                <div class="row-sub">
                  {row.kind_label}{#if row.source_site_name} · <bdi dir="auto">{row.source_site_name}</bdi>{/if}
                  {#if row.contributor_name} · <bdi dir="auto">{row.contributor_name}</bdi>{/if}
                  {#if row.tags?.length} · {row.tags.slice(0, 3).join('، ')}{/if}
                </div>
                {#if row.is_adult}<span class="tag-video">محتوای +۱۸{row.adult_source === 'manual' ? ' · دستی' : ''}</span>{/if}
                {#if row.ai_made}<span class="tag-video">ساخته شده با هوش مصنوعی{row.ai_declared ? ' · اعلام شده' : ''}{row.ai_detected ? ' · تشخیص خودکار' : ''}</span>{/if}
                {#if row.video_url}
                  <span class="tag-video"><img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/video.png" width="11" height="11" alt="" aria-hidden="true" style="image-rendering:pixelated" /> ویدیو · {row.video_provider_label || row.video_provider}</span>
                {/if}
              </td>
              <td data-label="وضعیت"><span class="state-pill" class:on={row.status === 'approved'}>{statusLabel(row.status)}</span></td>
              <td class="num" data-label="نسخه و پارت">
                {#if row.platforms?.length}{row.platforms.length} پلتفرم{/if}
                {#if row.editions_count} · {fa(row.editions_count)} نسخه{/if}
                {#if row.parts_count} · {fa(row.parts_count)} پارت{/if}
                {#if !row.platforms?.length && !row.editions_count && !row.parts_count}<span class="muted">بی لینک</span>{/if}
              </td>
              <td class="row-sub" data-label="تاریخ">{row.created_at ? faDate(row.created_at) : '—'}</td>
              <td>
                <div class="row-actions">
                  {#if row.status === 'pending'}
                    <button class="link-btn strong" type="button" onclick={() => moderate(row.id, 'approve')} disabled={busyId === row.id}>تأیید</button>
                  {/if}
                  <button class="link-btn" type="button" onclick={() => (openId = openId === row.id ? null : row.id)}>
                    {openId === row.id ? 'بستن' : 'جزئیات'}
                  </button>
                  <a class="link-btn" href={row.url || `/downloads/${row.slug}`} target="_blank" rel="noopener">پیش نمایش</a>
                </div>
              </td>
            </tr>
            {#if openId === row.id}
              <tr class="detail">
                <td colspan="6">
                  <div class="detail-grid">
                    <div class="split">
                      <div>
                        {#if row.cover}<img decoding="async" class="thumb" src={row.cover} alt="" loading="lazy" />{/if}
                        <p class="row-sub">
                          نشانی: <span dir="ltr">/{row.slug}</span>
                          {#if row.patch_count} · {fa(row.patch_count)} تغییر{/if}
                          {#if row.dlc_count} · {fa(row.dlc_count)} DLC{/if}
                        </p>
                        {#if row.video_url}
                          <p class="row-sub">ویدیو ({row.video_provider_label || row.video_provider}): <span dir="ltr">{row.video_url}</span></p>
                        {/if}
                        {#if row.tags_pending?.length}
                          <p class="row-sub">برچسب منتظر تأیید: {row.tags_pending.join('، ')}</p>
                        {/if}
                        {#if row.moderation_note}
                          <p class="row-sub">یادداشت قبلی: {row.moderation_note}</p>
                        {/if}
                        {#if row.ai_made}
                          <p class="row-sub">
                            هوش مصنوعی: {row.ai_declared ? 'اعلام شده' : 'تشخیص خودکار'}{#if row.ai_reasons?.length} — {row.ai_reasons.map((item: any) => item.label || item.code).join('، ')}{/if}
                          </p>
                        {/if}
                      </div>
                      <div class="field">
                        <label for={`note-${row.id}`}>یادداشت بررسی</label>
                        <input id={`note-${row.id}`} bind:value={notes[row.id]} maxlength="500"
                               placeholder="چرا رد شد یا یه توضیح برای نفر بعدی" />
                        <p class="hint">برای رد کردن، نوشتن دلیل لازمه</p>
                      </div>
                    </div>
                    <div class="row-actions">
                      <button class="btn small" type="button" onclick={() => moderate(row.id, 'approve')} disabled={busyId === row.id}>تأیید و انتشار</button>
                      <button class="btn secondary small" type="button" onclick={() => moderate(row.id, 'reject')} disabled={busyId === row.id}>رد با یادداشت</button>
                      <button class="btn secondary small" type="button" onclick={() => moderate(row.id, 'unpublish')} disabled={busyId === row.id}>از سایت برش دار</button>
                      <button class="btn secondary small" type="button" onclick={() => toggleAdult(row)} disabled={adultBusy === row.id}>
                        {row.is_adult ? 'برداشتن علامت ۱۸+' : 'علامت ۱۸+'}
                      </button>
                      <button class="btn secondary small" type="button" onclick={() => checkAi(row)} disabled={aiBusy === row.id}>
                        {aiBusy === row.id ? 'داره بررسی می کنه…' : 'بررسی هوش مصنوعی'}
                      </button>
                      <button class="btn secondary small" type="button" onclick={() => toggleAi(row)} disabled={aiBusy === row.id}>
                        {row.ai_declared ? 'برداشتن نشان هوش مصنوعی' : 'علامت ساخته شده با هوش مصنوعی'}
                      </button>
                      <button class="btn secondary small" type="button" onclick={() => openEditor(row)}>ویرایش کامل</button>
                    </div>
                    {#if canDelete}
                      <div class="delete-zone">
                        <button class="btn secondary small" type="button" onclick={() => askDelete(row)}
                                disabled={deleteBusy} aria-expanded={deleting?.id === row.id}>حذف کامل</button>
                        {#if deleting?.id === row.id}
                          {@render deleteConfirm(row)}
                        {/if}
                      </div>
                    {/if}
                  </div>
                </td>
              </tr>
            {/if}
          {/each}
        </tbody>
      </table>
    </div>
    <Pager {page} {pages} {total} perPage={30} onpage={(next) => load(filter, next)} />
  {/if}

  {/if}
</AdminShell>

<style>
  .filters{display:flex;gap:var(--s1);flex-wrap:wrap}
  .as-link{background:none;border:0;padding:0;text-align:start;cursor:pointer}
  .as-link:hover{color:var(--accent,var(--ink));font-weight:700}
  .link-import{margin-bottom:var(--s4);border:0;padding:var(--s3)}
  .link-import summary{cursor:pointer;font-size:var(--fs-meta);color:var(--ink)}
  .link-import-form{display:flex;gap:var(--s2);flex-wrap:wrap;margin-top:var(--s3)}
  .link-import-form input{flex:1;min-width:240px}
  .gameq-crawl{margin-top:var(--s4);padding-top:var(--s3);border-top:0}
  .gameq-crawl h3{font-size:var(--fs-meta);margin:0 0 var(--s1)}
  .gameq-max{display:inline-flex;align-items:center;gap:6px;font-size:var(--fs-cap);color:var(--w-72)}
  .gameq-max input{width:90px;min-width:0;flex:none}
  .crawler-toggle{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-top:var(--s2)}
  .crawler-pill{font-size:var(--fs-cap);border:0;color:var(--accent,var(--ink));padding:1px 8px}
  .crawler-settings{align-items:center}
  .crawler-sites{line-height:1.9}
  .gameq-items,.gameq-errors{list-style:none;margin:var(--s2) 0 0;padding:0;display:grid;gap:4px;font-size:var(--fs-cap);color:var(--w-72)}
  .gameq-errors{color:var(--w-56)}
  .editor{border:0;border-radius:0;padding:var(--s4);margin:var(--s4) 0}
  .editor-head{display:flex;justify-content:space-between;align-items:center;gap:var(--s3);flex-wrap:wrap;margin-bottom:var(--s3)}
  .editor-head h2{font-size:var(--fs-h3);margin:0}
  .thumb{width:96px;height:56px;object-fit:cover;border-radius:0;border:0;background:var(--accent,var(--ink));margin-bottom:var(--s2)}
  .split{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:var(--s4)}
  .list-foot{margin:var(--s2) 0 0}
  .delete-zone{margin-top:var(--s3);padding-top:var(--s3);border-top:0;display:grid;gap:var(--s2);justify-items:start}
  .delete-confirm{display:grid;gap:var(--s2);width:100%;max-width:560px;padding:var(--s3);border:0;border-radius:0;background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper))}
  .delete-confirm label{font-size:var(--fs-meta);font-weight:600}
  .delete-confirm input{width:100%;padding:8px 10px;color:var(--ink);font:inherit}
  .tag-video{display:inline-flex;align-items:center;gap:4px;margin-top:3px;padding:1px 7px;border:0;border-radius:0;font-size:var(--fs-cap);color:var(--w-72)}
  @media(max-width:760px){.split{grid-template-columns:1fr}}
</style>
