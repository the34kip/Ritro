<script lang="ts">
  /**
   * /admin/sources — the registry: one list, two kinds.
   *
   *   • «منبع» — the site a download comes from; the footer lists the active ones and the
   *     publishing form picks a listing's sources from here.
   *   • «کلاینت» — a launcher, store or platform (Steam, Epic, Windows, Android, …). Its logo
   *     sits under a listing's cover, so it carries the platform whose editions it opens.
   *
   * The platform field only means something on a client row, so it is only drawn there.
   * «ساختن کلاینت‌های پایه» adds the eight well-known platform rows by name only —
   * idempotent, and a name that already exists is never touched. No logo or link is invented
   * anywhere here; the owner adds those.
   *
   * Same list shape as the rest of the panel: chips, a search, a dense row, a row that opens
   * into its fields, and every action written as a word.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import { api, type SourceSite } from '$lib/api';
  import { page as appPage } from '$app/state';
  import CompaniesPanel from '$lib/components/admin/CompaniesPanel.svelte';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import Pager from '$lib/components/admin/Pager.svelte';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type Row = SourceSite & { is_active: boolean; sort_order: number; listings?: number; kind: 'source' | 'client'; platform?: string };
  type Platform = { value: string; label: string };

  let rows = $state<Row[]>([]);
  let page = $state(1);
  let pages = $state(1);
  let total = $state(0);
  let kindCounts = $state<Record<string, number>>({ all: 0, source: 0, client: 0 });
  let activeOnPage = $state(0);
  let platforms = $state<Platform[]>([]);
  let tab = $state<'source' | 'client' | ''>('source');
  let query = $state('');
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let busyId = $state<number | null>(null);
  let creating = $state(false);
  let seeding = $state(false);
  let openId = $state<number | null>(null);
  let draft = $state({ name: '', url: '', logo: '', kind: 'source' as 'source' | 'client', platform: '' });
  let edits = $state<Record<number, { name: string; url: string; logo: string; platform: string }>>({});

  const openRows = $derived(rows.filter((row) => row.is_active).length);

  onMount(() => {
    loadPanel();
    load();
  });

  async function load(nextTab = tab, nextQuery = query, nextPage = page) {
    loading = true;
    error = '';
    try {
      const params = new URLSearchParams({ q: nextQuery.trim(), page: String(nextPage), per_page: '30' });
      if (nextTab) params.set('kind', nextTab);
      const result = await api<{
        items: Row[]; platforms: Platform[]; total: number; pages: number; page: number;
        kind_counts?: Record<string, number>; active_on_page?: number;
      }>(`/api/admin/sources?${params.toString()}`);
      rows = (result.items ?? []).map((row) => ({ ...row, kind: (row.kind ?? 'source') as 'source' | 'client' }));
      tab = nextTab;
      query = nextQuery;
      page = result.page ?? nextPage;
      pages = result.pages ?? 1;
      total = result.total ?? rows.length;
      kindCounts = { all: 0, source: 0, client: 0, ...(result.kind_counts ?? {}) };
      activeOnPage = result.active_on_page ?? rows.filter((row) => row.is_active).length;
      if (result.platforms?.length) platforms = result.platforms;
      edits = Object.fromEntries(rows.map((row) => [row.id, { name: row.name, url: row.url, logo: row.logo, platform: row.platform ?? '' }]));
      draft = { ...draft, kind: tab === 'client' ? 'client' : 'source', platform: tab === 'client' ? draft.platform : '' };
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فهرست منابع نیامد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  function changeTab(next: 'source' | 'client' | '') {
    load(next, query, 1);
  }

  async function create() {
    if (creating) return;
    creating = true;
    error = '';
    notice = '';
    try {
      await api('/api/admin/sources', {
        method: 'POST',
        body: JSON.stringify({ ...draft, platform: draft.kind === 'client' ? draft.platform : '' })
      });
      const kind = draft.kind;
      draft = { name: '', url: '', logo: '', kind, platform: '' };
      notice = kind === 'client' ? 'کلاینت اضافه شد؛ لوگوش رو همون ردیف بذار' : 'منبع اضافه شد';
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'اضافه نشد؛ یه بار دیگه بزن';
    } finally {
      creating = false;
    }
  }

  async function seed() {
    if (seeding) return;
    seeding = true;
    error = '';
    notice = '';
    try {
      const result = await api<{ created: number }>('/api/admin/sources/seed-clients', { method: 'POST' });
      notice = result.created
        ? `${fa(result.created)} کلاینت پایه ساخته شد؛ حالا لوگو و لینکشون رو بذار`
        : 'همهٔ کلاینت‌های پایه از قبل هستن؛ چیزی ساخته نشد';
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ساخته نشد؛ یه بار دیگه بزن';
    } finally {
      seeding = false;
    }
  }

  async function save(row: Row) {
    const edit = edits[row.id];
    if (!edit || busyId) return;
    busyId = row.id;
    error = '';
    notice = '';
    try {
      await api(`/api/admin/sources/${row.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ ...edit, platform: row.kind === 'client' ? edit.platform : '' })
      });
      notice = 'ذخیره شد';
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ذخیره نشد؛ یه بار دیگه بزن';
    } finally {
      busyId = null;
    }
  }

  async function toggle(row: Row) {
    busyId = row.id;
    error = '';
    notice = '';
    try {
      await api(`/api/admin/sources/${row.id}`, { method: 'PATCH', body: JSON.stringify({ is_active: !row.is_active }) });
      notice = row.is_active ? 'غیرفعال شد؛ از فرم انتشار و فوتر برداشته شد' : 'فعال شد؛ دوباره تو فرم و فوتر می‌آد';
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'وضعیت عوض نشد؛ یه بار دیگه بزن';
    } finally {
      busyId = null;
    }
  }

  // One step up or down inside the tab, written back as the whole registry's order so the
  // rows of the other tab keep their places.
  async function move(row: Row, direction: -1 | 1) {
    busyId = row.id;
    error = '';
    try {
      // The order endpoint takes the whole registry. Read every row in one call, take the
      // visible order for this tab/search, swap the two neighbours, then send it all back.
      const all = await api<{ items: Row[] }>('/api/admin/sources?page=1&per_page=100');
      const every = (all.items ?? []).map((item) => ({ ...item, kind: (item.kind ?? 'source') as 'source' | 'client' }));
      const needle = query.trim().toLowerCase();
      const visible = every.filter((item) =>
        (!tab || item.kind === tab) &&
        (!needle || [item.name, item.url].join(' ').toLowerCase().includes(needle)));
      const index = visible.findIndex((item) => item.id === row.id);
      const target = index + direction;
      if (index < 0 || target < 0 || target >= visible.length) { busyId = null; return; }
      const neighbour = visible[target];
      const full = every.map((item) => item.id);
      const a = full.indexOf(row.id);
      const b = full.indexOf(neighbour.id);
      [full[a], full[b]] = [full[b], full[a]];
      await api('/api/admin/sources/reorder', { method: 'POST', body: JSON.stringify({ ids: full }) });
      await load(tab, query, page);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'جابه‌جا نشد؛ یه بار دیگه بزن';
      await load(tab, query, page);
    } finally {
      busyId = null;
    }
  }

  async function remove(row: Row) {
    const label = row.kind === 'client' ? 'کلاینت' : 'منبع';
    if (!window.confirm(`${label} «${row.name}» از فهرست حذف بشه؟ مطلب‌هایی که بهش وصل بودن خودشون می‌مونن`)) return;
    busyId = row.id;
    error = '';
    notice = '';
    try {
      const result = await api<{ detached_listings: number }>(`/api/admin/sources/${row.id}`, { method: 'DELETE' });
      notice = `حذف شد؛ ${fa(result.detached_listings)} مطلب با مقدار‌های ذخیره‌شدهٔ خودش موند`;
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'حذف نشد؛ یه بار دیگه بزن';
    } finally {
      busyId = null;
    }
  }
  let companiesTab = $derived(appPage.url.searchParams.get('tab') === 'companies');
</script>

<Seo
  title="مدیریت منابع | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست‌وجو نمی‌آید."
  path="/admin/sources"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="sources" title="منابع و کلاینت‌ها"
  description="منبع همون سایتیه که فایل ازش می‌آد و تو فوتر دیده می‌شه؛ کلاینت لانچر یا پلتفرمه و لوگوش گوشهٔ کاور می‌شینه. ترتیب با بالا/پایین و «غیرفعال» یعنی از فرم و فوتر بره ولی سابقه‌اش بمونه.">
  <nav class="admin-tabs" aria-label="بخش‌های منابع">
    <a class="chip" class:active={!companiesTab} href="/admin/sources">منابع و کلاینت‌ها</a>
    <a class="chip" class:active={companiesTab} href="/admin/sources?tab=companies">شرکت‌ها</a>
  </nav>
{#if companiesTab}
    <CompaniesPanel />
  {:else}
  <div class="list-head">
    <span class="list-count">{fa(total)} ردیف · {fa(activeOnPage)} فعال در این صفحه</span>
    <div class="filters">
      <button class="chip" class:active={tab === 'source'} type="button" onclick={() => changeTab('source')}>
        منابع <small>{fa(kindCounts.source ?? 0)}</small>
      </button>
      <button class="chip" class:active={tab === 'client'} type="button" onclick={() => changeTab('client')}>
        کلاینت‌ها <small>{fa(kindCounts.client ?? 0)}</small>
      </button>
      <button class="chip" class:active={tab === ''} type="button" onclick={() => changeTab('')}>همه <small>{fa(kindCounts.all ?? 0)}</small></button>
    </div>
    <div class="list-tools">
      <form class="search-form" onsubmit={(event) => { event.preventDefault(); load(tab, query, 1); }}>
        <label class="list-search">
          <input type="search" bind:value={query} maxlength="60" placeholder="اسم یا آدرس…" aria-label="جست‌وجوی منبع" />
        </label>
        <button class="btn secondary small" type="submit">جست‌وجو</button>
      </form>
      <button class="btn secondary small" type="button" onclick={seed} disabled={seeding}>
        {seeding ? 'داره می‌سازه…' : 'ساختن کلاینت‌های پایه'}
      </button>
    </div>
  </div>

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}

  <form class="add-row" onsubmit={(event) => { event.preventDefault(); create(); }}>
    <label class="field">
      <span class="label">نوع</span>
      <select bind:value={draft.kind}>
        <option value="source">منبع</option>
        <option value="client">کلاینت</option>
      </select>
    </label>
    <label class="field">
      <span class="label">اسم</span>
      <input bind:value={draft.name} required minlength="2" maxlength="120" placeholder={draft.kind === 'client' ? 'مثلاً Steam' : 'مثلاً پارسی گیم'} />
    </label>
    <label class="field">
      <span class="label">آدرس</span>
      <input bind:value={draft.url} maxlength="1024" dir="ltr" placeholder="https://…" />
    </label>
    <label class="field">
      <span class="label">لوگو</span>
      <input bind:value={draft.logo} maxlength="1024" dir="ltr" placeholder="/assets/… یا https://…" />
    </label>
    {#if draft.kind === 'client'}
      <label class="field">
        <span class="label">پلتفرم</span>
        <select bind:value={draft.platform}>
          <option value="">—</option>
          {#each platforms as item (item.value)}<option value={item.value}>{item.label}</option>{/each}
        </select>
      </label>
    {/if}
    <button class="btn" type="submit" disabled={creating}>{creating ? 'داره ثبت می‌شه…' : 'اضافه کن'}</button>
  </form>
  <p class="hint add-hint">اسم و آدرس رو همین‌جا بذار؛ لوگو هم آدرس تصویره. کلاینت بدون پلتفرم هم ثبت می‌شه، ولی لوگوش چیزی رو باز نمی‌کنه</p>

  {#if loading && !rows.length}
    <div class="empty-state">فهرست داره میاد…</div>
  {:else if !rows.length}
    <div class="empty-state">
      {#if query.trim()}
        <p>چیزی با «{query.trim()}» پیدا نشد.</p>
        <button class="btn secondary small" type="button" onclick={() => { query = ''; load(tab, '', 1); }}>جست‌وجو رو پاک کن</button>
      {:else if tab === 'client'}
        <p>هنوز کلاینتی نیست. «ساختن کلاینت‌های پایه» هشت پلتفرم شناخته‌شده رو با اسم می‌سازه؛ بعد فقط لوگو رو بذار</p>
      {:else}
        <p>هنوز منبعی نیست. اولین منبع رو با فرم بالا اضافه کن؛ بعد از اون تو فرم انتشار انتخابش می‌کنی</p>
      {/if}
    </div>
  {:else}
    <div class="table-wrap">
      <table class="dense">
        <thead>
          <tr>
            <th class="order">ترتیب</th>
            <th>نام</th>
            <th>نوع</th>
            <th>مطلب</th>
            <th>وضعیت</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {#each rows as row, index (row.id)}
            <tr>
              <td class="order">
                <div class="order-tools">
                  <button class="step-btn" type="button" onclick={() => move(row, -1)} disabled={index === 0 || busyId === row.id} aria-label="برو بالا">↑</button>
                  <button class="step-btn" type="button" onclick={() => move(row, 1)} disabled={index === rows.length - 1 || busyId === row.id} aria-label="برو پایین">↓</button>
                </div>
              </td>
              <td data-label="نام">
                <div class="name-cell">
                  <span class="logo-cell">
                    {#if row.logo}<img decoding="async" src={row.logo} alt="" loading="lazy" />{:else}<span class="no-logo">{row.name.slice(0, 1)}</span>{/if}
                  </span>
                  <div>
                    <button class="row-title as-link" type="button" onclick={() => (openId = openId === row.id ? null : row.id)} aria-expanded={openId === row.id}>
                      {row.name}
                    </button>
                    <div class="row-sub" dir="ltr">{row.url || 'بی‌آدرس'}</div>
                  </div>
                </div>
              </td>
              <td class="row-sub" data-label="نوع">
                {row.kind === 'client' ? 'کلاینت' : 'منبع'}
                {#if row.kind === 'client' && row.platform}<div>{row.platform}</div>{/if}
              </td>
              <td class="num" data-label="مطلب">{fa(row.listings ?? 0)}</td>
              <td data-label="وضعیت"><span class="state-pill" class:on={row.is_active}>{row.is_active ? 'فعال' : 'غیرفعال'}</span></td>
              <td>
                <div class="row-actions">
                  <button class="link-btn" type="button" onclick={() => (openId = openId === row.id ? null : row.id)}>
                    {openId === row.id ? 'بستن' : 'ویرایش'}
                  </button>
                  <button class="link-btn" type="button" onclick={() => toggle(row)} disabled={busyId === row.id}>
                    {row.is_active ? 'غیرفعال کن' : 'فعال کن'}
                  </button>
                  <button class="link-btn" type="button" onclick={() => remove(row)} disabled={busyId === row.id}>حذف</button>
                </div>
              </td>
            </tr>
            {#if openId === row.id}
              <tr class="detail">
                <td colspan="6">
                  <div class="detail-grid">
                    <div class="edit-cells" class:with-platform={row.kind === 'client'}>
                      <label class="field"><span class="label">اسم</span><input bind:value={edits[row.id].name} maxlength="120" /></label>
                      <label class="field"><span class="label">آدرس</span><input bind:value={edits[row.id].url} maxlength="1024" dir="ltr" placeholder="https://…" /></label>
                      <label class="field"><span class="label">لوگو</span><input bind:value={edits[row.id].logo} maxlength="1024" dir="ltr" placeholder="آدرس تصویر" /></label>
                      {#if row.kind === 'client'}
                        <label class="field"><span class="label">پلتفرم</span>
                          <select bind:value={edits[row.id].platform}>
                            <option value="">بدون پلتفرم</option>
                            {#each platforms as item (item.value)}<option value={item.value}>{item.label}</option>{/each}
                          </select>
                        </label>
                      {/if}
                    </div>
                    <div class="row-actions">
                      <button class="btn small" type="button" onclick={() => save(row)} disabled={busyId === row.id}>ذخیرهٔ این ردیف</button>
                    </div>
                  </div>
                </td>
              </tr>
            {/if}
          {/each}
        </tbody>
      </table>
    </div>
    <Pager {page} {pages} {total} perPage={30} onpage={(next) => load(tab, query, next)} />
  {/if}

  {/if}
</AdminShell>

<style>
  .filters{display:flex;gap:var(--s1);flex-wrap:wrap}
  .search-form{display:flex;align-items:center;gap:var(--s2)}
  .add-row{display:grid;grid-template-columns:auto 1.1fr 1.2fr 1fr auto auto;gap:var(--s2);align-items:end;
    border:0;border-radius:0;padding:var(--s3);margin-bottom:var(--s1)}
  .add-row .field{margin:0}
  .add-row .label{display:block;margin-bottom:4px}
  .add-hint{margin:0 0 var(--s4)}
  .order{width:44px}
  .order-tools{display:grid;gap:2px}
  .step-btn{width:24px;height:20px;display:grid;place-items:center;border:0;border-radius:0;background:var(--surface-2);color:var(--w-72);font-size:var(--fs-cap);padding:0}
  .step-btn:disabled{opacity:.3}
  .name-cell{display:flex;align-items:center;gap:var(--s2);min-width:0}
  .logo-cell{width:auto;height:26px;flex:none;display:inline-flex;align-items:center;justify-content:center;overflow:visible}
  .logo-cell img{height:auto;width:auto;max-height:26px;max-width:80px;object-fit:contain;aspect-ratio:auto;display:block;background:transparent}
  .no-logo{font:800 12px var(--face-display);color:var(--w-24)}
  .as-link{background:none;border:0;padding:0;text-align:start;cursor:pointer}
  .as-link:hover{color:var(--accent,var(--ink));font-weight:700}
  .edit-cells{display:grid;grid-template-columns:1fr 1.2fr 1fr;gap:var(--s2)}
  .edit-cells.with-platform{grid-template-columns:1fr 1.1fr 1fr auto}
  .edit-cells .field{margin:0}
  .edit-cells .label{display:block;margin-bottom:4px}
  @media(max-width:900px){
    .add-row{grid-template-columns:1fr 1fr}
    .edit-cells,.edit-cells.with-platform{grid-template-columns:1fr}
    .name-cell{align-items:flex-start}
  }
  @media (hover:none) and (pointer:coarse){
    .add-row{grid-template-columns:1fr}
    .search-form{flex-wrap:wrap}
    .search-form input{min-width:0}
  }
</style>
