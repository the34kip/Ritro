<script lang="ts">
  /**
   * /admin/github-projects — the «پروژه های گیت هاب» queue (release 108).
   *
   * Repositories users submitted at /github wait here. Staff approve (the card appears on
   * /github) or reject with a Persian note. Same capability as the listing review queue
   * («بررسی و تأیید مطلب»).
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { faDate } from '$lib/dates';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import Pager from '$lib/components/admin/Pager.svelte';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type Project = {
    id: number; owner_login: string; repo_name: string; full_name: string; url: string;
    description: string; stars: number; language: string;
    last_release_tag: string; last_release_url: string; releases_url: string;
    topics: string[]; status: string; status_label: string; admin_note: string;
    submitter_name: string; submitter_username: string; reviewed_by: string;
    created_at: string | null; reviewed_at: string | null;
  };
  type Counts = { all: number; pending: number; approved: number; rejected: number };

  const TABS: { value: string; label: string }[] = [
    { value: 'pending', label: 'در انتظار بررسی' },
    { value: 'approved', label: 'تأییدشده' },
    { value: 'rejected', label: 'ردشده' },
    { value: 'all', label: 'همه' }
  ];

  let rows = $state<Project[]>([]);
  let page = $state(1);
  let pages = $state(1);
  let total = $state(0);
  let counts = $state<Counts>({ all: 0, pending: 0, approved: 0, rejected: 0 });
  let status = $state('pending');
  let query = $state('');
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let busyId = $state<number | null>(null);
  let openId = $state<number | null>(null);
  let noteById = $state<Record<number, string>>({});

  const statusLabel = (value: string) => TABS.find((tab) => tab.value === value)?.label ?? value;
  function countFor(value: string): number {
    return counts[value as keyof Counts] ?? 0;
  }

  onMount(() => {
    loadPanel();
    load('pending');
  });

  async function load(next = status, nextPage = page) {
    loading = true;
    error = '';
    try {
      const params = new URLSearchParams({
        status: String(next), q: query.trim(), page: String(nextPage), per_page: '30'
      });
      const payload = await api<{
        items: Project[]; counts: Counts; total: number; pages: number; page: number;
      }>(`/api/admin/github-projects?${params.toString()}`);
      rows = payload.items ?? [];
      counts = payload.counts ?? counts;
      page = payload.page ?? nextPage;
      pages = payload.pages ?? 1;
      total = payload.total ?? rows.length;
      status = next;
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فهرست پروژه ها نیومد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  function noteOf(row: Project): string {
    return noteById[row.id] ?? '';
  }

  async function approve(row: Project) {
    if (busyId) return;
    busyId = row.id; error = ''; notice = '';
    try {
      const result = await api<{ message: string }>(`/api/admin/github-projects/${row.id}/approve`, {
        method: 'POST', body: JSON.stringify({ note: noteOf(row).trim() })
      });
      notice = result.message || 'تأیید شد';
      await load(status, page);
      loadPanel(true);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'تأیید نشد؛ یه بار دیگه بزن';
    } finally {
      busyId = null;
    }
  }

  async function reject(row: Project) {
    if (busyId) return;
    const note = noteOf(row).trim();
    if (!note) {
      error = 'برای رد کردن، یادداشت بنویس';
      return;
    }
    busyId = row.id; error = ''; notice = '';
    try {
      const result = await api<{ message: string }>(`/api/admin/github-projects/${row.id}/reject`, {
        method: 'POST', body: JSON.stringify({ note })
      });
      notice = result.message || 'رد شد';
      await load(status, page);
      loadPanel(true);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'رد کردن انجام نشد؛ یه بار دیگه بزن';
    } finally {
      busyId = null;
    }
  }
</script>

<Seo
  title="پروژه های گیت هاب | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست وجو نمی آید."
  path="/admin/github-projects"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="github-projects" title="پروژه های گیت هاب"
  description="پروژه هایی که کاربرا از صفحهٔ «پروژه های گیت هاب» فرستادن. تأیید یعنی کارتش روی /github می شینه؛ هیچ فایلی از پروژه روی سرور کپی نمی شه.">
  <div class="list-head">
    <span class="list-count">{fa(total)} پروژه</span>
    <div class="filters">
      {#each TABS as tab (tab.value)}
        <button class="chip" class:active={status === tab.value} type="button" onclick={() => load(tab.value, 1)}>
          {tab.label}{#if tab.value !== 'all'}<small>{fa(countFor(tab.value))}</small>{/if}
        </button>
      {/each}
    </div>
    <form class="list-tools" onsubmit={(event) => { event.preventDefault(); load(status, 1); }}>
      <label class="list-search">
        <input type="search" bind:value={query} maxlength="80" placeholder="نام پروژه، توضیح یا زبان…" aria-label="جست وجو در پروژه ها" />
      </label>
      <button class="btn secondary small" type="submit">جست وجو</button>
    </form>
  </div>

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}

  {#if loading && !rows.length}
    <div class="empty-state">پروژه ها دارن میاد…</div>
  {:else if !rows.length}
    <div class="empty-state">
      {#if query.trim()}
        <p>پروژه ای با «{query.trim()}» پیدا نشد.</p>
        <button class="btn secondary small" type="button" onclick={() => { query = ''; load(status, 1); }}>جست وجو رو پاک کن</button>
      {:else if status === 'pending'}
        <p>پروژه ای در انتظار بررسی نیست. کاربرا از صفحهٔ «پروژه های گیت هاب» می تونن پروژه بفرستن</p>
      {:else}
        <p>پروژه ای با وضعیت «{statusLabel(status)}» نیست.</p>
        <button class="btn secondary small" type="button" onclick={() => load('pending', 1)}>برگرد به «در انتظار بررسی»</button>
      {/if}
    </div>
  {:else}
    <div class="table-wrap">
      <table class="dense">
        <thead>
          <tr>
            <th>پروژه</th>
            <th>فرستنده</th>
            <th>وضعیت</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {#each rows as row (row.id)}
            <tr>
              <td data-label="پروژه">
                <button class="row-title as-link" type="button" onclick={() => (openId = openId === row.id ? null : row.id)} aria-expanded={openId === row.id}>
                  <span dir="ltr">{row.full_name}</span>
                </button>
                <div class="row-sub">{fa(row.stars)} ستاره{row.language ? ` · ${row.language}` : ''} · {faDate(row.created_at)}</div>
              </td>
              <td data-label="فرستنده">
                {row.submitter_name || 'کاربر'}
                <div class="row-sub" dir="ltr">@{row.submitter_username}</div>
              </td>
              <td data-label="وضعیت">
                <span class="state-pill" class:on={row.status === 'pending'} class:ok={row.status === 'approved'} class:bad={row.status === 'rejected'}>
                  {row.status_label}
                </span>
              </td>
              <td>
                <div class="row-actions">
                  {#if row.status === 'pending'}
                    <button class="link-btn strong" type="button" onclick={() => approve(row)} disabled={busyId === row.id}>تأیید</button>
                  {/if}
                  <button class="link-btn" type="button" onclick={() => (openId = openId === row.id ? null : row.id)}>
                    {openId === row.id ? 'بستن' : 'جزئیات'}
                  </button>
                </div>
              </td>
            </tr>
            {#if openId === row.id}
              <tr class="detail">
                <td colspan="4">
                  <div class="detail-grid">
                    <div class="detail-block">
                      <h3>لینک ها</h3>
                      <p><a href={row.url} target="_blank" rel="noopener noreferrer" dir="ltr">{row.url}</a></p>
                      <p><a href={row.last_release_url || row.releases_url} target="_blank" rel="noopener noreferrer" dir="ltr">Releases</a></p>
                    </div>
                    <div class="detail-block">
                      <h3>توضیح</h3>
                      <p class="note">{row.description || 'توضیحی ثبت نشده'}</p>
                    </div>
                    <div class="detail-block">
                      <h3>اطلاعات گیت هاب</h3>
                      <p>ستاره: {fa(row.stars)}</p>
                      <p>زبان: <span dir="ltr">{row.language || '—'}</span></p>
                      {#if row.last_release_tag}<p>آخرین نسخه: <span dir="ltr">{row.last_release_tag}</span></p>{/if}
                      {#if row.topics.length}
                        <p class="row-sub" dir="ltr">{row.topics.map((topic) => `#${topic}`).join(' ')}</p>
                      {/if}
                    </div>
                    <div class="detail-block">
                      <h3>فرستنده</h3>
                      <p>{row.submitter_name || 'کاربر'} <span class="row-sub" dir="ltr">@{row.submitter_username}</span></p>
                    </div>
                    {#if row.status === 'pending'}
                      <div class="detail-block review-block">
                        <h3>یادداشت بررسی</h3>
                        <textarea rows="2" maxlength="500" placeholder="برای رد کردن لازمه؛ برای تأیید اختیاریه"
                                  value={noteOf(row)}
                                  oninput={(event) => (noteById[row.id] = (event.currentTarget as HTMLTextAreaElement).value)}></textarea>
                        <div class="row-actions">
                          <button class="btn small" type="button" onclick={() => approve(row)} disabled={busyId === row.id}>تأیید</button>
                          <button class="btn secondary small" type="button" onclick={() => reject(row)} disabled={busyId === row.id}>رد کردن</button>
                        </div>
                      </div>
                    {:else if row.admin_note || row.reviewed_at}
                      <div class="detail-block">
                        <h3>نتیجهٔ بررسی</h3>
                        {#if row.admin_note}<p class="note">{row.admin_note}</p>{/if}
                        <p class="row-sub">
                          {row.reviewed_by ? `بررسی کننده: ${row.reviewed_by}` : ''}
                          {#if row.reviewed_at} · {faDate(row.reviewed_at)}{/if}
                        </p>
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
    <Pager {page} {pages} {total} perPage={30} onpage={(next) => load(status, next)} />
  {/if}
</AdminShell>

<style>
  .filters{display:flex;gap:var(--s1);flex-wrap:wrap;align-items:center}
  .as-link{background:none;border:0;padding:0;text-align:start;cursor:pointer}
  .as-link:hover{color:var(--accent,var(--ink));font-weight:700}
  .note{margin:0 0 var(--s2);padding:var(--s2) var(--s3);border:0;border-radius:0;
    font-size:var(--fs-meta);line-height:var(--lh-body);color:var(--w-80);white-space:pre-line}
  .detail-grid{display:grid;gap:var(--s3);grid-template-columns:repeat(auto-fit,minmax(240px,1fr))}
  .detail-block{min-width:0}
  .detail-block h3{margin:0 0 6px;font-size:var(--fs-cap);color:var(--w-56);font-weight:600}
  .detail-block p{margin:0 0 4px;font-size:var(--fs-meta);overflow-wrap:anywhere}
  .detail-block a{font-size:var(--fs-cap);color:var(--w-72);overflow-wrap:anywhere}
  .review-block{grid-column:1/-1}
  .review-block textarea{width:100%;
    color:var(--ink);padding:8px 10px;font:inherit;font-size:var(--fs-meta);margin-bottom:8px}
  .state-pill.ok{background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper));font-weight:700}
  .state-pill.bad{color:var(--w-38)}
</style>
