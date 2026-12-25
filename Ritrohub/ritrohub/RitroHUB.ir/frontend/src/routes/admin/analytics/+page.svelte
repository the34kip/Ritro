<script lang="ts">
  /**
   * /admin/analytics — «آمار بازدید» (release 50).
   *
   * Reads the aggregated site_visits table through /api/admin/analytics/visits:
   * totals for today, yesterday, 7 days and 30 days, a square pixel bar per day, the 15
   * most visited paths and the most visited listing pages (path mapped to its title).
   * The «۵ دقیقهٔ اخیر» number is the live window from /api/admin/analytics/live and is
   * refreshed every 30 seconds while the tab is visible. No visitor id, no cookie: the
   * only stored thing is one counter per (Tehran day, public path).
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { faDate } from '$lib/dates';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type DailyPoint = { day: string; hits: number; unique_guess: number };
  type TopPath = { path: string; hits: number; unique_guess: number; title?: string | null; label?: string };
  type TopListing = { path: string; slug: string; title: string; hits: number; unique_guess: number };
  type VisitReport = {
    days: number;
    today: string;
    timezone: string;
    totals: { today: number; yesterday: number; week: number; month: number };
    daily: DailyPoint[];
    top_paths: TopPath[];
    top_listings: TopListing[];
    live: number;
    live_window_seconds: number;
  };

  const SPANS = [7, 30, 90];

  let report = $state<VisitReport | null>(null);
  let live = $state(0);
  let days = $state(30);
  let loading = $state(true);
  let error = $state('');
  let timer: ReturnType<typeof setInterval> | undefined;

  const maxHits = $derived(Math.max(1, ...(report?.daily ?? []).map((point) => point.hits)));
  const labelStep = $derived(Math.max(1, Math.ceil((report?.daily.length ?? 1) / 6)));

  onMount(() => {
    loadPanel();
    load(30);
    timer = setInterval(refreshLive, 30_000);
    return () => {
      if (timer) clearInterval(timer);
    };
  });

  async function load(span = days) {
    days = span;
    loading = true;
    error = '';
    try {
      const payload = await api<VisitReport>(`/api/admin/analytics/visits?days=${span}`);
      report = payload;
      live = Number(payload.live || 0);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'آمار نیامد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  async function refreshLive() {
    if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
    try {
      const payload = await api<{ count: number; window_seconds: number }>('/api/admin/analytics/live');
      live = Number(payload.count || 0);
    } catch { /* the loaded report stays; the next tick tries again */ }
  }

  function showLabel(index: number): boolean {
    const total = report?.daily.length ?? 0;
    return index === 0 || index === total - 1 || index % labelStep === 0;
  }

  function barHeight(hits: number): string {
    if (!hits) return '0%';
    return `${Math.max(6, Math.round((hits / maxHits) * 100))}%`;
  }

  function pathLabel(row: TopPath): string {
    if (row.label) return row.label;
    if (row.title) return row.title;
    return '';
  }
</script>

<Seo
  title="آمار بازدید | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست وجو نمی آید."
  path="/admin/analytics"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="analytics" title="آمار بازدید"
  description="بازدید صفحه های عمومی سایت، به تفکیک روز تهران و بدون کوکی یا شناسهٔ بازدیدکننده. هر بازدید یک بار از مرورگر فرستاده می شه؛ ربات ها، صفحه های پنل و درخواست های تکراری یک IP در ۳۰ ثانیه شمرده نمی شن.">
  <div class="list-head">
    <span class="list-count">
      امروز {fa(report?.totals.today ?? 0)} بازدید
      {#if live > 0}· {fa(live)} بازدید در ۵ دقیقهٔ اخیر{/if}
    </span>
    <div class="filters">
      {#each SPANS as span (span)}
        <button class="chip" class:active={days === span} type="button" onclick={() => load(span)}>
          {fa(span)} روز
        </button>
      {/each}
    </div>
    <button class="btn secondary small" type="button" onclick={() => load(days)} disabled={loading}>
      {loading ? 'داره…' : 'تازه سازی'}
    </button>
  </div>

  {#if error}<p class="error" role="alert">{error}</p>{/if}

  {#if !report && loading}
    <div class="empty-state ic-image">آمار داره میاد…</div>
  {:else if report}
    <section class="stats" aria-label="جمع بازدیدها">
      <div class="stat"><strong>{fa(report.totals.today)}</strong><span>امروز</span></div>
      <div class="stat"><strong>{fa(report.totals.yesterday)}</strong><span>دیروز</span></div>
      <div class="stat"><strong>{fa(report.totals.week)}</strong><span>۷ روز اخیر</span></div>
      <div class="stat"><strong>{fa(report.totals.month)}</strong><span>۳۰ روز اخیر</span></div>
      <div class="stat live"><strong>{fa(live)}</strong><span>۵ دقیقهٔ اخیر</span></div>
    </section>

    <section class="simple-card chart-card" aria-labelledby="chart-head">
      <h2 id="chart-head">بازدید روز به روز ({fa(report.days)} روز)</h2>
      {#if report.daily.every((point) => point.hits === 0)}
        <p class="row-sub">هنوز بازدیدی ثبت نشده. از اولین بازدید صفحه های عمومی، نوارها این جا پر می شن.</p>
      {:else}
        <div class="bars" role="img" aria-label={`نمودار بازدید روزانه، ${fa(report.days)} روز`}>
          {#each report.daily as point, index (point.day)}
            <div class="bar-col" title={`${faDate(point.day)} — ${fa(point.hits)} بازدید، ${fa(point.unique_guess)} بازدیدکنندهٔ تخمینی`}>
              <div class="bar-track">
                <div class="bar" style={`height:${barHeight(point.hits)}`}></div>
              </div>
              <small>{showLabel(index) ? faDate(point.day, { month: 'numeric', day: 'numeric' }) : ''}</small>
            </div>
          {/each}
        </div>
        <p class="chart-hint">
          بلندترین نوار {fa(maxHits)} بازدید؛ جمع امروز {fa(report.totals.today)} و دیروز {fa(report.totals.yesterday)}.
        </p>
      {/if}
    </section>

    <div class="split analytics-grid">
      <section class="simple-card" aria-labelledby="paths-head">
        <h2 id="paths-head">۱۵ صفحهٔ پربازدید</h2>
        {#if !report.top_paths.length}
          <p class="row-sub">هنوز بازدیدی برای هیچ صفحه ای ثبت نشده.</p>
        {:else}
          <div class="table-wrap">
            <table class="dense">
              <thead>
                <tr><th>صفحه</th><th class="num">بازدید</th><th class="num">بازدیدکننده تخمینی</th></tr>
              </thead>
              <tbody>
                {#each report.top_paths as row (row.path)}
                  <tr>
                    <td>
                      <a class="path-link" href={row.path} dir="ltr">{row.path}</a>
                      {#if pathLabel(row)}<span class="path-label">{pathLabel(row)}</span>{/if}
                    </td>
                    <td class="num">{fa(row.hits)}</td>
                    <td class="num muted">{fa(row.unique_guess)}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {/if}
      </section>

      <section class="simple-card" aria-labelledby="listings-head">
        <h2 id="listings-head">پربازدیدترین مطلب ها</h2>
        {#if !report.top_listings.length}
          <p class="row-sub">هنوز صفحهٔ مطلبی بازدید نداشته.</p>
        {:else}
          <div class="table-wrap">
            <table class="dense">
              <thead>
                <tr><th>مطلب</th><th class="num">بازدید</th></tr>
              </thead>
              <tbody>
                {#each report.top_listings as row (row.path)}
                  <tr>
                    <td>
                      <a class="path-link title-link" href={row.path}>{row.title}</a>
                      <span class="path-label" dir="ltr">{row.path}</span>
                    </td>
                    <td class="num">{fa(row.hits)}</td>
                  </tr>
                {/each}
              </tbody>
            </table>
          </div>
        {/if}
      </section>
    </div>

    <p class="row-sub footnote">
      «بازدیدکننده تخمینی» تقریبیه: هر IP که در یک روز برای اولین بار یه صفحه رو باز کنه یه بار شمرده می شه؛
      چون فقط در حافظهٔ سرور نگه داشته می شه، با ری استارت سرور از صفر شروع می شه. جدول بازدید از نصب این نسخه (ریلیز ۵۰) پر می شه.
    </p>
  {/if}
</AdminShell>

<style>
  .stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(128px,1fr));gap:var(--s3);margin-bottom:var(--s4)}
  .chart-card{margin-bottom:var(--s4)}
  .bars{display:flex;align-items:stretch;gap:3px;direction:ltr;padding-top:var(--s2)}
  .bar-col{flex:1 1 0;min-width:0;display:flex;flex-direction:column;gap:4px}
  .bar-track{height:132px;display:flex;align-items:flex-end;background:var(--surface-3);border-bottom:0}
  .bar{width:100%;background:var(--ink);image-rendering:pixelated;min-height:0;transition:height .18s ease}
  .bar-col:hover .bar{background:var(--bone-2)}
  .bar-col small{height:16px;font-size:var(--fs-cap);line-height:16px;color:var(--w-56);text-align:center;white-space:nowrap;overflow:visible}
  .chart-hint{margin:var(--s2) 0 0;font-size:var(--fs-cap);color:var(--w-56)}
  .path-link{display:inline-block;direction:ltr;unicode-bidi:isolate;font-size:var(--fs-meta);color:var(--ink);border-bottom:0;overflow-wrap:anywhere;line-height:1.7}
  .path-link.title-link{direction:rtl;unicode-bidi:plaintext}
  .path-label{display:block;font-size:var(--fs-cap);color:var(--w-56);margin-top:2px;overflow-wrap:anywhere}
  .footnote{margin:var(--s4) 0 0}
  .analytics-grid{min-width:0}
  @media (hover:none) and (pointer:coarse){
    .bar-track{height:104px}
    .bar-col small{font-size:var(--fs-cap)}
  }
  @media (prefers-reduced-motion:reduce){.bar{transition:none}}
</style>
