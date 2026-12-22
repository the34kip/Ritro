<script lang="ts">
  /**
   * /admin/auto-import — «کراول خودکار بازی‌ها» (release 109).
   *
   * Two steps in one panel section:
   *   1. مچ عنوان‌های صفحه‌های فشرده Par30Games با استیم (همان منطق scripts/match_par30_steam.py)
   *      و به‌روزرسانی نقشهٔ ذخیره‌شده؛
   *   2. ساختن پیش‌نویس بازی‌ها از روی همان نقشه با خط لولهٔ کراولر استیم (بدون تکرار App ID/عنوان).
   *
   * «شروع» هر دو مرحله را پشت سر هم اجرا می‌کند و «فقط مچ/به‌روزرسانی نقشه» مرحلهٔ اول را.
   * اجرا در پس‌زمینه است و این صفحه هر چند ثانیه وضعیت و شمارنده‌ها را می‌خواند.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount, onDestroy } from 'svelte';
  import { api } from '$lib/api';
  import { faDate } from '$lib/dates';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type Counts = { posts: number; matched: number; unmatched: number; total: number; processed: number; created: number; skipped: number; failed: number };
  type RunItem = { appid: number; listing_id: number; slug: string; title: string; url: string; site: string; score: number };
  type RunState = {
    id: string; mode: string; status: string; stage: string; running: boolean;
    started_at: string; finished_at: string; current: string;
    counts: Counts; items: RunItem[]; errors: string[]; error: string;
    options?: Record<string, any>;
    map?: { count?: number; generated_at?: string };
  };
  type MapInfo = {
    count: number; generated_at: string; threshold: number; unmatched: number;
    file_path?: string; file_exists?: boolean; updated_at?: string;
    sample: { title: string; url: string; appid: number; steam_name: string; score: number }[];
  };
  type SourceRow = { key: string; name: string; url: string };
  type Payload = {
    running: boolean; state: RunState | null; last: RunState | null; history: RunState[];
    map: MapInfo; sources: SourceRow[];
    options: { defaults: Record<string, any>; limits: Record<string, number>; source_url: string };
    last_options: Record<string, any>;
    message?: string;
  };

  const MODE_LABEL: Record<string, string> = {
    full: 'شروع کامل (مچ + پیش‌نویس)',
    match: 'فقط مچ / به‌روزرسانی نقشه'
  };
  const STAGE_LABEL: Record<string, string> = {
    match: 'مرحله ۱: مچ عنوان‌ها با استیم',
    draft: 'مرحله ۲: ساختن پیش‌نویس‌ها',
    '': '—'
  };
  const STATUS_LABEL: Record<string, string> = {
    running: 'در حال اجرا', done: 'تمام‌شده', stopped: 'متوقف‌شده', failed: 'خطا', idle: 'بی‌اجرا'
  };

  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let busy = $state<'' | 'start' | 'match' | 'stop'>('');
  let running = $state(false);
  let state = $state<RunState | null>(null);
  let history = $state<RunState[]>([]);
  let mapInfo = $state<MapInfo>({ count: 0, generated_at: '', threshold: 85, unmatched: 0, sample: [] });
  let sources = $state<SourceRow[]>([]);
  let limits = $state<Record<string, number>>({});
  let serverTime = $state('');
  let timer: ReturnType<typeof setInterval> | null = null;
  let loadedOptions = false;

  let source = $state('par30games_compact');
  let pageFrom = $state<number>(1);
  let pageTo = $state<number>(1);
  let limit = $state<number>(60);
  let maxGames = $state<number>(20);
  let threshold = $state<number>(85);
  let delay = $state<number>(1);
  let details = $state(true);
  let rematch = $state(false);
  let showMore = $state(false);

  onMount(() => {
    loadPanel();
    loadStatus();
  });

  onDestroy(() => {
    if (timer) { clearInterval(timer); timer = null; }
  });

  function applyPayload(result: Payload, keepNotice = true) {
    running = Boolean(result.running);
    state = result.state ?? null;
    history = Array.isArray(result.history) ? result.history : [];
    if (result.map) mapInfo = result.map;
    if (Array.isArray(result.sources) && result.sources.length) sources = result.sources;
    if (result.options) {
      limits = result.options.limits ?? {};
    }
    if (result.server_time) serverTime = result.server_time;
    if (!loadedOptions) {
      const opts = result.last_options ?? result.options?.defaults ?? {};
      source = String(opts.source ?? 'par30games_compact');
      pageFrom = Number(opts.page_from ?? 1);
      pageTo = Number(opts.page_to ?? 1);
      limit = Number(opts.limit ?? 60);
      maxGames = Number(opts.max_games ?? 20);
      threshold = Number(opts.threshold ?? 85);
      delay = Number(opts.delay ?? 1);
      details = opts.details !== false;
      rematch = opts.rematch === true;
      loadedOptions = true;
    }
    if (keepNotice && typeof result.message === 'string' && result.message) notice = result.message;
    if (running && !timer) timer = setInterval(refresh, 2500);
    if (!running && timer) { clearInterval(timer); timer = null; }
  }

  async function loadStatus() {
    loading = true;
    error = '';
    try {
      const result = await api<Payload>('/api/admin/auto-import/status');
      applyPayload(result, false);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'وضعیت کراول خودکار نیامد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  async function refresh() {
    try {
      const result = await api<Payload>('/api/admin/auto-import/status');
      applyPayload(result, false);
    } catch { /* keep the last known status */ }
  }

  function body() {
    return {
      source: source.trim() || 'par30games_compact',
      page_from: Number(pageFrom) || 1,
      page_to: Number(pageTo) || 1,
      limit: Number(limit) || 60,
      max_games: Number(maxGames) || 20,
      threshold: Number(threshold) || 85,
      delay: Number(delay) || 1,
      details,
      rematch
    };
  }

  async function run(mode: 'start' | 'match') {
    if (busy || running) return;
    busy = mode;
    error = '';
    notice = '';
    try {
      const endpoint = mode === 'start' ? '/api/admin/auto-import/start' : '/api/admin/auto-import/match';
      const result = await api<Payload>(endpoint, { method: 'POST', body: JSON.stringify(body()) });
      applyPayload(result);
      if (running && !timer) timer = setInterval(refresh, 2500);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'شروع کراول خودکار انجام نشد؛ یه بار دیگه بزن';
    } finally {
      busy = '';
    }
  }

  async function stopRun() {
    if (busy) return;
    busy = 'stop';
    error = '';
    try {
      const result = await api<Payload>('/api/admin/auto-import/stop', { method: 'POST' });
      applyPayload(result);
      await refresh();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'توقف کراول خودکار انجام نشد؛ یه بار دیگه بزن';
    } finally {
      busy = '';
    }
  }

  function when(value?: string): string {
    if (!value) return '—';
    try {
      return `${faDate(value)} ${new Date(value).toLocaleTimeString('fa-IR', { timeZone: 'Asia/Tehran', hour: '2-digit', minute: '2-digit' })}`;
    } catch {
      return value;
    }
  }

  const stageLabel = (value?: string) => STAGE_LABEL[value ?? ''] ?? value ?? '—';
  const statusLabel = (value?: string) => STATUS_LABEL[value ?? 'idle'] ?? value ?? '';
</script>

<Seo
  title="کراول خودکار بازی‌ها | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست‌وجو نمی‌آید."
  path="/admin/auto-import"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="auto-import" title="کراول خودکار بازی‌ها"
  description="صفحه‌های فشرده Par30Games را می‌خواند، عنوان هر بازی را با استیم مچ می‌کند و از روی نقشه برای بازی‌های تازه پیش‌نویس می‌سازد؛ بازی‌هایی که از قبل روی سایت هستند تکرار نمی‌شوند.">
  <div class="list-head">
    <span class="list-count">
      نقشه: {fa(mapInfo.count)} مچ
      {#if mapInfo.generated_at}· آخرین به‌روزرسانی {when(mapInfo.generated_at)}{/if}
      {#if mapInfo.unmatched}· {fa(mapInfo.unmatched)} بدون مچ{/if}
    </span>
    <div class="filters">
      {#if running}<span class="state-pill on">در حال اجرا</span>{/if}
      {#if serverTime}<span class="row-sub">ساعت سرور: {serverTime}</span>{/if}
    </div>
  </div>

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}

  <section class="simple-card">
    <h2>تنظیمات اجرا</h2>
    <form class="run-form" onsubmit={(event) => { event.preventDefault(); run('start'); }}>
      <label class="field source-field">
        <span class="label">منبع</span>
        <select bind:value={source} disabled={running}>
          {#if !sources.length}
            <option value="par30games_compact">Par30Games - صفحه فشرده</option>
          {/if}
          {#each sources as item (item.key)}
            <option value={item.key}>{item.name}</option>
          {/each}
        </select>
      </label>
      <label class="field">
        <span class="label">از صفحه</span>
        <input type="number" min={limits.page_min || 1} max={limits.page_max || 200} bind:value={pageFrom} disabled={running} />
      </label>
      <label class="field">
        <span class="label">تا صفحه</span>
        <input type="number" min={limits.page_min || 1} max={limits.page_max || 200} bind:value={pageTo} disabled={running} />
      </label>
      <label class="field">
        <span class="label">سقف پست‌ها</span>
        <input type="number" min={limits.limit_min || 1} max={limits.limit_max || 300} bind:value={limit} disabled={running} />
      </label>
      <label class="field">
        <span class="label">سقف بازی‌های این اجرا</span>
        <input type="number" min={limits.max_games_min || 1} max={limits.max_games_max || 100} bind:value={maxGames} disabled={running} />
      </label>
      <div class="run-actions">
        <button class="btn" type="submit" disabled={Boolean(busy) || running}>
          {busy === 'start' ? 'داره شروع می‌شه…' : 'شروع'}
        </button>
        <button class="btn secondary" type="button" onclick={() => run('match')} disabled={Boolean(busy) || running}>
          {busy === 'match' ? 'داره شروع می‌شه…' : 'فقط مچ / به‌روزرسانی نقشه'}
        </button>
      </div>
    </form>
    <button class="link-btn more-toggle" type="button" onclick={() => (showMore = !showMore)}>
      {showMore ? 'بستن تنظیمات بیشتر' : 'تنظیمات بیشتر (حداقل امتیاز، فاصله، بررسی appdetails، مچ دوباره)'}
    </button>
    {#if showMore}
      <div class="run-form more-form">
        <label class="field">
          <span class="label">حداقل امتیاز مچ</span>
          <input type="number" min={limits.threshold_min || 50} max={limits.threshold_max || 100} bind:value={threshold} disabled={running} />
        </label>
        <label class="field">
          <span class="label">فاصله بین درخواست‌ها (ثانیه)</span>
          <input type="number" min={limits.delay_min ?? 0} max={limits.delay_max || 10} step="0.1" bind:value={delay} disabled={running} />
        </label>
        <label class="check-field">
          <input type="checkbox" bind:checked={details} disabled={running} />
          <span>بررسی appdetails برای تأیید App ID (کمی کندتر، مطمئن‌تر)</span>
        </label>
        <label class="check-field">
          <input type="checkbox" bind:checked={rematch} disabled={running} />
          <span>از نو مچ کن؛ مچ‌های قبلی نقشه برای همین پست‌ها نادیده گرفته شوند</span>
        </label>
      </div>
    {/if}
    <p class="hint">
      «شروع» اول مچ می‌کند و بعد برای مچ‌های نقشه پیش‌نویس می‌سازد؛ «فقط مچ» نقشه را به‌روز می‌کند و پیش‌نویسی نمی‌سازد.
      پیش‌نویس‌ها در «مطلب‌ها ← در انتظار بررسی» می‌نشینند. پست‌هایی که در نقشه مچ دارند دوباره از استیم پرسیده نمی‌شوند.
    </p>
    <div class="run-actions">
      <button class="btn secondary small" type="button" onclick={stopRun} disabled={!running || busy === 'stop'}>
        {busy === 'stop' ? 'داره متوقف می‌شه…' : 'توقف'}
      </button>
      <button class="btn secondary small" type="button" onclick={refresh} disabled={loading}>به‌روزرسانی وضعیت</button>
    </div>
  </section>

  {#if state}
    <section class="simple-card">
      <h2>وضعیت آخرین اجرا</h2>
      <p class="hint run-line">
        {MODE_LABEL[state.mode] ?? state.mode} · {statusLabel(state.status)}
        {#if state.stage}· {stageLabel(state.stage)}{/if}
        · شروع {when(state.started_at)}
        {#if state.finished_at}· پایان {when(state.finished_at)}{/if}
      </p>
      {#if state.status === 'running' && state.current}
        <p class="hint" dir="auto">{state.current}</p>
      {/if}
      {#if state.stage === 'match' || state.counts.posts || state.counts.matched || state.counts.unmatched}
        <p class="counts">
          <span>پست‌ها: <b>{fa(state.counts.posts)}</b></span>
          <span>مچ‌شده: <b>{fa(state.counts.matched)}</b></span>
          <span>بدون مچ: <b>{fa(state.counts.unmatched)}</b></span>
          {#if state.mode === 'full' && (state.counts.total || state.counts.processed || state.counts.created || state.counts.skipped || state.counts.failed)}
            <span>هدف پیش‌نویس: <b>{fa(state.counts.total)}</b></span>
            <span>پردازش‌شده: <b>{fa(state.counts.processed)}</b></span>
            <span>ساخته‌شده: <b>{fa(state.counts.created)}</b></span>
            <span>تکراری/ردشده: <b>{fa(state.counts.skipped)}</b></span>
            <span>ناموفق: <b>{fa(state.counts.failed)}</b></span>
          {/if}
        </p>
      {/if}
      {#if state.error}<p class="error" role="alert">{state.error}</p>{/if}
      {#if state.items?.length}
        <ul class="items-list">
          {#each [...state.items].slice(-15).reverse() as item (String(item.listing_id) + item.appid)}
            <li>
              <span>{item.title}</span>
              <small>Steam {fa(item.appid)} · {item.site} · اطمینان {fa(item.score)} · پیش‌نویس #{fa(item.listing_id)}</small>
            </li>
          {/each}
        </ul>
      {/if}
      {#if state.errors?.length}
        <ul class="errors-list">
          {#each state.errors.slice(-10) as line (line)}<li dir="auto">{line}</li>{/each}
        </ul>
      {/if}
    </section>
  {:else if loading}
    <p class="row-sub">وضعیت داره میاد…</p>
  {:else}
    <p class="hint">هنوز اجرایی ثبت نشده. اول بازهٔ صفحه‌ها را انتخاب کن و «شروع» را بزن.</p>
  {/if}

  <section class="simple-card">
    <h2>لاگ اجراهای اخیر</h2>
    {#if history.length}
      <div class="table-wrap">
        <table class="dense">
          <thead>
            <tr>
              <th>زمان</th>
              <th>نوع</th>
              <th>وضعیت</th>
              <th>مچ / بدون مچ</th>
              <th>ساخته / تکراری / ناموفق</th>
              <th>نقشه</th>
            </tr>
          </thead>
          <tbody>
            {#each history as row (row.id)}
              <tr>
                <td data-label="زمان">{when(row.started_at)}</td>
                <td data-label="نوع">{MODE_LABEL[row.mode] ?? row.mode}</td>
                <td data-label="وضعیت">
                  <span class="state-pill" class:on={row.status === 'running'} class:ok={row.status === 'done'} class:bad={row.status === 'failed'}>
                    {statusLabel(row.status)}
                  </span>
                </td>
                <td data-label="مچ">{fa(row.counts?.matched || 0)} / {fa(row.counts?.unmatched || 0)}</td>
                <td data-label="پیش‌نویس">
                  {fa(row.counts?.created || 0)} / {fa(row.counts?.skipped || 0)} / {fa(row.counts?.failed || 0)}
                </td>
                <td data-label="نقشه">{fa(row.map?.count ?? 0)}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {:else}
      <p class="hint">هنوز اجرایی در لاگ نیست.</p>
    {/if}
  </section>

  {#if mapInfo.sample?.length}
    <section class="simple-card">
      <h2>نمونهٔ نقشه ({fa(mapInfo.count)} مچ)</h2>
      <ul class="items-list">
        {#each mapInfo.sample as row (row.url)}
          <li>
            <span>{row.title} → <span dir="ltr">{row.steam_name}</span></span>
            <small>Steam {fa(row.appid)} · اطمینان {fa(row.score)}</small>
          </li>
        {/each}
      </ul>
    </section>
  {/if}
</AdminShell>

<style>
  .run-form{display:grid;grid-template-columns:1.4fr repeat(4,minmax(86px,1fr));gap:var(--s2);align-items:end;margin-bottom:var(--s2)}
  .run-form .field{margin:0}
  .run-form .label{display:block;margin-bottom:4px}
  .run-actions{display:flex;gap:var(--s1);flex-wrap:wrap;margin-top:var(--s2)}
  .more-toggle{margin-top:4px}
  .more-form{grid-template-columns:1fr 1fr 1.6fr 1.6fr;align-items:end;margin-top:var(--s2)}
  .check-field{display:flex;align-items:center;gap:8px;font-size:var(--fs-meta);color:var(--w-72);min-height:34px}
  .run-line{margin:0 0 var(--s2)}
  .counts{display:flex;flex-wrap:wrap;gap:10px 18px;margin:0 0 var(--s2);font-size:var(--fs-meta);color:var(--w-72)}
  .counts b{color:var(--ink);font-weight:700}
  .items-list,.errors-list{list-style:none;margin:var(--s2) 0 0;padding:0;display:grid;gap:4px}
  .items-list li{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;font-size:var(--fs-meta);padding:6px 8px;background:var(--surface-2)}
  .items-list small{color:var(--w-56)}
  .errors-list li{font-size:var(--fs-cap);color:var(--w-72);padding:4px 8px;background:var(--surface-2);overflow-wrap:anywhere}
  @media(max-width:900px){
    .run-form{grid-template-columns:1fr 1fr}
    .more-form{grid-template-columns:1fr}
    .source-field{grid-column:1/-1}
  }
</style>
