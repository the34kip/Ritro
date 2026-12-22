<script lang="ts">
  /**
   * /admin/submissions — the «ارسال مطلب» queue (release 29).
   *
   * Every row a signed-in visitor sent from /submit: full fields, the submitter's name,
   * every download/source/image link. Staff approve it (a draft listing is created from it
   * and +25 XP is awarded once) or reject it with a Persian note. Every submission is free
   * (release 105: no price or payment step). The same capability as the listing review
   * queue («بررسی و تأیید مطلب») guards every action here.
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

  type UploadInfo = {
    id: number; original_name: string; size_bytes: number; sha256: string;
    verdict: string; verdict_label: string;
    reasons: { code: string; message: string; count?: number; details?: string[] }[];
    released_path: string; created_at: string | null;
  };
  type Submission = {
    id: number; kind: string; kind_label: string; title: string; description: string;
    download_parts: { label: string; url: string }[];
    uploads?: UploadInfo[];
    source_name: string; source_url: string; images: string[];
    status: string; status_label: string; admin_note: string;
    listing_id: number | null; listing_url: string; listing_title: string;
    submitter: { id: number; username: string; display_name: string; public_id: string };
    submitter_name: string; submitter_username: string; submitter_public_id: string;
    reviewed_by: string; xp_awarded: boolean; xp_reward: number;
    created_at: string | null; reviewed_at: string | null;
    ai_declared?: boolean; ai_code_declared?: boolean; ai_detected?: boolean;
    ai_made?: boolean; ai_reasons?: { code: string; label: string; where?: string }[];
    ai_checked_at?: string | null;
  };
  type Counts = {
    all: number; pending: number; approved: number; rejected: number;
  };

  const TABS: { value: string; label: string }[] = [
    { value: 'pending', label: 'در انتظار بررسی' },
    { value: 'approved', label: 'تأییدشده' },
    { value: 'rejected', label: 'ردشده' },
    { value: 'all', label: 'همه' }
  ];

  let rows = $state<Submission[]>([]);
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
  let aiBusy = $state<number | null>(null);
  let openId = $state<number | null>(null);
  let noteById = $state<Record<number, string>>({});

  const statusLabel = (value: string) => TABS.find((tab) => tab.value === value)?.label ?? value;
  const sizeLabel = (bytes: number) => {
    const value = Number(bytes || 0);
    if (value >= 1024 * 1024 * 1024) return `${(value / (1024 * 1024 * 1024)).toFixed(1)} گیگ`;
    if (value >= 1024 * 1024) return `${Math.max(1, Math.round(value / (1024 * 1024)))} مگابایت`;
    if (value >= 1024) return `${Math.max(1, Math.round(value / 1024))} کیلوبایت`;
    return `${value} بایت`;
  };

  onMount(() => {
    loadPanel();
    load('pending');
  });

  async function load(next = status, nextPage = page) {
    loading = true;
    error = '';
    try {
      const params = new URLSearchParams({
        status: String(next),
        q: query.trim(),
        page: String(nextPage),
        per_page: '30'
      });
      const payload = await api<{
        items: Submission[]; counts: Counts; total: number; pages: number; page: number;
      }>(`/api/admin/submissions?${params.toString()}`);
      rows = payload.items ?? [];
      counts = payload.counts ?? counts;
      page = payload.page ?? nextPage;
      pages = payload.pages ?? 1;
      total = payload.total ?? rows.length;
      status = next;
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فهرست ارسال‌ها نیومد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  function noteOf(row: Submission): string {
    return noteById[row.id] ?? '';
  }

  async function approve(row: Submission) {
    if (busyId) return;
    busyId = row.id; error = ''; notice = '';
    try {
      const result = await api<{ message: string }>(`/api/admin/submissions/${row.id}/approve`, {
        method: 'POST',
        body: JSON.stringify({ note: noteOf(row).trim() })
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

  async function reject(row: Submission) {
    if (busyId) return;
    const note = noteOf(row).trim();
    if (!note) {
      error = 'برای رد کردن، یادداشت بنویس';
      return;
    }
    busyId = row.id; error = ''; notice = '';
    try {
      const result = await api<{ message: string }>(`/api/admin/submissions/${row.id}/reject`, {
        method: 'POST',
        body: JSON.stringify({ note })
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

  async function checkAi(row: Submission) {
    if (aiBusy) return;
    aiBusy = row.id; error = ''; notice = '';
    try {
      const result = await api<any>(`/api/admin/submissions/${row.id}/ai-check`, { method: 'POST' });
      notice = result.message || 'بررسی هوش مصنوعی انجام شد.';
      rows = rows.map((item) => item.id === row.id ? {
        ...item,
        ai_declared: result.ai_declared,
        ai_detected: result.ai_detected,
        ai_made: result.ai_made,
        ai_reasons: result.ai_reasons ?? [],
        ai_checked_at: result.ai_checked_at ?? item.ai_checked_at
      } : item);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'بررسی هوش مصنوعی انجام نشد؛ یه بار دیگه بزن';
    } finally {
      aiBusy = null;
    }
  }
</script>

<Seo
  title="ارسال‌های کاربران | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست‌وجو نمی‌آید."
  path="/admin/submissions"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="submissions" title="ارسال محتوای کاربران"
  description="مطالبی که کاربرا از صفحهٔ «ارسال مطلب» فرستادن. روی ردیف بزن تا همهٔ فیلدها و لینک‌ها رو ببینی؛ با تأیید، یه پیش‌نویس مطلب ساخته می‌شه و ۲۵ امتیاز به لول فرستنده می‌خوره.">
  <div class="list-head">
    <span class="list-count">{fa(total)} ارسال</span>
    <div class="filters">
      {#each TABS as tab (tab.value)}
        <button class="chip" class:active={status === tab.value} type="button" onclick={() => load(tab.value, 1)}>
          {tab.label}{#if tab.value !== 'all'}<small>{fa(counts[tab.value] ?? 0)}</small>{/if}
        </button>
      {/each}
    </div>
    <form class="list-tools" onsubmit={(event) => { event.preventDefault(); load(status, 1); }}>
      <label class="list-search">
        <input type="search" bind:value={query} maxlength="80" placeholder="عنوان، منبع یا اسم فرستنده…" aria-label="جست‌وجو در ارسال‌ها" />
      </label>
      <button class="btn secondary small" type="submit">جست‌وجو</button>
    </form>
  </div>

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}

  {#if loading && !rows.length}
    <div class="empty-state">ارسال‌ها دارن میاد…</div>
  {:else if !rows.length}
    <div class="empty-state">
      {#if query.trim()}
        <p>ارسالی با «{query.trim()}» پیدا نشد.</p>
        <button class="btn secondary small" type="button" onclick={() => { query = ''; load(status, 1); }}>جست‌وجو رو پاک کن</button>
      {:else if status === 'pending'}
        <p>ارسالی در انتظار بررسی نیست. کاربرا از صفحهٔ «ارسال مطلب» می‌تونن محتوا بفرستن</p>
      {:else}
        <p>ارسالی با وضعیت «{statusLabel(status)}» نیست.</p>
        <button class="btn secondary small" type="button" onclick={() => load('pending', 1)}>برگرد به در انتظارها</button>
      {/if}
    </div>
  {:else}
    <div class="table-wrap">
      <table class="dense">
        <thead>
          <tr>
            <th>مطلب</th>
            <th>فرستنده</th>
            <th>وضعیت</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {#each rows as row (row.id)}
            <tr>
              <td data-label="مطلب">
                <button class="row-title as-link" type="button" onclick={() => (openId = openId === row.id ? null : row.id)} aria-expanded={openId === row.id}>
                  {row.title}
                </button>
                <div class="row-sub">{row.kind_label} · {faDate(row.created_at)}</div>
                {#if row.ai_made}<span class="ai-flag">ساخته شده با هوش مصنوعی{#if row.ai_declared} · اعلام‌شده{/if}{#if row.ai_detected} · تشخیص خودکار{/if}</span>{/if}
              </td>
              <td data-label="فرستنده">
                {row.submitter_name || 'کاربر'}
                <div class="row-sub" dir="ltr">@{row.submitter_username}</div>
              </td>
              <td data-label="وضعیت">
                <span class="state-pill" class:on={row.status === 'pending'} class:ok={row.status === 'approved'} class:bad={row.status === 'rejected'}>
                  {row.status_label}
                </span>
                {#if row.xp_awarded}<div class="row-sub">+{fa(row.xp_reward)} امتیاز داده شد</div>{/if}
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
                      <h3>توضیح فرستنده</h3>
                      <p class="note">{row.description || 'توضیحی ننوشته'}</p>
                    </div>

                    <div class="detail-block">
                      <h3>لینک‌های دانلود</h3>
                      {#if row.download_parts.length}
                        <ol class="link-list">
                          {#each row.download_parts as part}
                            <li>
                              <span class="part-label">{part.label}</span>
                              <a href={part.url} target="_blank" rel="noopener noreferrer nofollow" dir="ltr">{part.url}</a>
                            </li>
                          {/each}
                        </ol>
                      {:else}
                        <p class="row-sub">لینکی ثبت نشده</p>
                      {/if}
                    </div>

                    <div class="detail-block">
                      <h3>منبع</h3>
                      <p>{row.source_name || '—'}</p>
                      {#if row.source_url}
                        <a href={row.source_url} target="_blank" rel="noopener noreferrer nofollow" dir="ltr">{row.source_url}</a>
                      {/if}
                    </div>

                    {#if row.uploads?.length}
                      <div class="detail-block">
                        <h3>فایل آپلودشده</h3>
                        {#each row.uploads as upload (upload.id)}
                          <div class="upload-row">
                            <p>
                              <strong dir="auto">{upload.original_name}</strong>
                              <span class="row-sub"> · {sizeLabel(upload.size_bytes)} · </span>
                              <span class="state-pill" class:ok={upload.verdict === 'clean'} class:bad={upload.verdict !== 'clean'}>{upload.verdict_label}</span>
                            </p>
                            <p class="row-sub" dir="ltr">{upload.sha256}</p>
                            {#if upload.reasons?.length}
                              <ul class="reason-list">
                                {#each upload.reasons as reason (reason.code)}
                                  <li>{reason.message}{#if reason.count && reason.count > 1} × {fa(reason.count)}{/if}</li>
                                {/each}
                              </ul>
                            {/if}
                            {#if upload.released_path}
                              <p class="row-sub" dir="ltr">{upload.released_path}</p>
                            {/if}
                          </div>
                        {/each}
                      </div>
                    {/if}

                    {#if row.images.length}
                      <div class="detail-block">
                        <h3>تصاویر</h3>
                        <ul class="link-list">
                          {#each row.images as image}
                            <li><a href={image} target="_blank" rel="noopener noreferrer nofollow" dir="ltr">{image}</a></li>
                          {/each}
                        </ul>
                      </div>
                    {/if}

                    <div class="detail-block">
                      <h3>هوش مصنوعی</h3>
                      {#if row.ai_declared}<p>فرستنده اعلام کرده تصاویر/UI با هوش مصنوعی ساخته شده.</p>{/if}
                      {#if row.ai_code_declared}<p class="row-sub">کد با کمک هوش مصنوعی نوشته شده (اشکالی ندارد).</p>{/if}
                      {#if row.ai_detected}
                        <p>بررسی خودکار نشانه ساخت با هوش مصنوعی پیدا کرد:</p>
                        <ul class="link-list">
                          {#each row.ai_reasons ?? [] as reason (reason.code + (reason.where || ''))}
                            <li>{reason.label}{#if reason.where} <span class="row-sub">· {reason.where}</span>{/if}</li>
                          {/each}
                        </ul>
                      {:else}
                        <p class="row-sub">بررسی خودکار نشانه‌ای پیدا نکرد.</p>
                      {/if}
                      <div class="row-actions">
                        <button class="btn secondary small" type="button" onclick={() => checkAi(row)} disabled={aiBusy === row.id}>
                          {aiBusy === row.id ? 'داره بررسی می‌کنه…' : 'بررسی هوش مصنوعی'}
                        </button>
                      </div>
                    </div>

                    <div class="detail-block">
                      <h3>فرستنده</h3>
                      <p>
                        {row.submitter_name || 'کاربر'}
                        <span class="row-sub" dir="ltr">@{row.submitter_username}</span>
                      </p>
                      {#if row.submitter_public_id}
                        <a class="row-sub" href={`/member/${row.submitter_public_id}`} target="_blank" rel="noopener">صفحهٔ کاربر</a>
                      {/if}
                    </div>

                    {#if row.status === 'pending'}
                      <div class="detail-block review-block">
                        <h3>یادداشت بررسی</h3>
                        <textarea rows="2" maxlength="500" placeholder="برای رد کردن لازمه؛ برای تأیید اختیاریه"
                                  value={noteOf(row)}
                                  oninput={(event) => (noteById[row.id] = (event.currentTarget as HTMLTextAreaElement).value)}></textarea>
                        <div class="row-actions">
                          <button class="btn small" type="button" onclick={() => approve(row)} disabled={busyId === row.id}>تأیید و ساخت پیش‌نویس</button>
                          <button class="btn secondary small" type="button" onclick={() => reject(row)} disabled={busyId === row.id}>رد کردن</button>
                        </div>
                      </div>
                    {:else if row.admin_note || row.reviewed_at}
                      <div class="detail-block">
                        <h3>نتیجهٔ بررسی</h3>
                        {#if row.admin_note}<p class="note">{row.admin_note}</p>{/if}
                        <p class="row-sub">
                          {row.reviewed_by ? `بررسی‌کننده: ${row.reviewed_by}` : ''}
                          {#if row.reviewed_at} · {faDate(row.reviewed_at)}{/if}
                        </p>
                        {#if row.listing_id}
                          <a class="btn secondary small" href={`/admin/downloads?status=all`}>رفتن به صف مطلب‌ها</a>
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
  .link-list{margin:0;padding:0;list-style:none;display:grid;gap:4px}
  .link-list li{display:flex;gap:6px;flex-wrap:wrap;align-items:baseline;font-size:var(--fs-cap)}
  .part-label{color:var(--w-56);white-space:nowrap}
  .review-block{grid-column:1/-1}
  .review-block textarea{width:100%;
    color:var(--ink);padding:8px 10px;font:inherit;font-size:var(--fs-meta);margin-bottom:8px}
  .state-pill.ok{background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper));font-weight:700}
  .state-pill.bad{color:var(--w-38)}
  .ai-flag{display:inline-flex;align-items:center;margin-top:4px;background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper));font-family:var(--face-display);font-weight:800;font-size:var(--fs-cap);padding:1px 6px}
  .upload-row{margin-bottom:8px}
  .reason-list{margin:0 0 4px;padding-inline-start:18px;font-size:var(--fs-cap);color:var(--w-72);line-height:1.9}
</style>
