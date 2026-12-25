<script lang="ts">
  /**
   * /admin/reports — the «گزارش لینک خراب» queue in the panel's list shape.
   *
   * A visitor reports one numbered part (or the whole item) from a listing page; staff
   * either resolve it (the link was fixed, or the part was replaced) or ignore it (nothing
   * to reproduce). Only staff read this. Several open reports are closed in one press.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { faDate } from '$lib/dates';
  import Pager from '$lib/components/admin/Pager.svelte';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type Report = {
    id: number; listing_id: number; listing_slug: string; listing_title: string;
    part_index: number | null; part_label: string; reason: string; reason_label: string;
    note: string; status: string; reporter: string; created_at: string | null; resolved_at: string | null;
  };
  type Counts = Record<string, number>;

  const TABS: { value: string; label: string }[] = [
    { value: 'open', label: 'باز' },
    { value: 'resolved', label: 'حل شده' },
    { value: 'ignored', label: 'نادیده گرفته شده' },
    { value: 'all', label: 'همه' }
  ];

  let rows = $state<Report[]>([]);
  let page = $state(1);
  let pages = $state(1);
  let total = $state(0);
  let counts = $state<Counts>({});
  let status = $state('open');
  let query = $state('');
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let busyId = $state<number | null>(null);
  let bulkBusy = $state(false);
  let openId = $state<number | null>(null);
  let picked = $state<number[]>([]);

  const pickable = $derived(rows.filter((row) => row.status === 'open'));
  const statusLabel = (value: string) => TABS.find((tab) => tab.value === value)?.label ?? value;

  onMount(() => {
    loadPanel();
    load('open');
  });

  async function load(next = status, nextPage = page) {
    loading = true;
    error = '';
    try {
      const params = new URLSearchParams({ status: String(next), q: query.trim(), page: String(nextPage), per_page: '30' });
      const payload = await api<{ items: Report[]; counts: Counts; total: number; pages: number; page: number }>(`/api/admin/reports?${params.toString()}`);
      rows = payload.items ?? [];
      counts = payload.counts ?? {};
      page = payload.page ?? nextPage;
      pages = payload.pages ?? 1;
      total = payload.total ?? rows.length;
      status = next;
      picked = [];
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'گزارش ها نیامد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  async function act(row: Report, action: 'resolve' | 'ignore') {
    if (busyId) return;
    busyId = row.id; error = ''; notice = '';
    try {
      await api(`/api/admin/reports/${row.id}/resolve`, { method: 'POST', body: JSON.stringify({ action }) });
      notice = action === 'resolve' ? 'گزارش حل شده علامت خورد' : 'گزارش نادیده گرفته شد';
      await load(status, page);
      loadPanel(true);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'انجام نشد؛ یه بار دیگه بزن';
    } finally {
      busyId = null;
    }
  }

  async function resolvePicked() {
    if (bulkBusy || !picked.length) return;
    bulkBusy = true; error = ''; notice = '';
    let done = 0;
    for (const id of picked) {
      try {
        await api(`/api/admin/reports/${id}/resolve`, { method: 'POST', body: JSON.stringify({ action: 'resolve' }) });
        done += 1;
      } catch { /* the row stays open and the count says what went through */ }
    }
    await load(status, page);
    loadPanel(true);
    bulkBusy = false;
    notice = done ? `${fa(done)} گزارش حل شده علامت خورد` : 'هیچ گزارشی بسته نشد؛ یه بار دیگه بزن';
  }

  function togglePick(id: number) {
    picked = picked.includes(id) ? picked.filter((row) => row !== id) : [...picked, id];
  }
</script>

<div class="admin-panel">

  <div class="list-head">
    <span class="list-count">{fa(total)} گزارش</span>
    <div class="filters">
      {#each TABS as tab (tab.value)}
        <button class="chip" class:active={status === tab.value} type="button" onclick={() => load(tab.value, 1)}>
          {tab.label}{#if tab.value !== 'all'}<small>{fa(counts[tab.value] ?? 0)}</small>{/if}
        </button>
      {/each}
    </div>
    <form class="list-tools" onsubmit={(event) => { event.preventDefault(); load(status, 1); }}>
      <label class="list-search">
        <input type="search" bind:value={query} maxlength="80" placeholder="عنوان، نشانی یا متن گزارش…" aria-label="جست وجو در گزارش ها" />
      </label>
      <button class="btn secondary small" type="submit">جست وجو</button>
    </form>
  </div>

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}

  {#if picked.length}
    <div class="bulk-bar">
      <span>{fa(picked.length)} انتخاب شده</span>
      <span class="spacer"></span>
      <button class="btn small" type="button" onclick={resolvePicked} disabled={bulkBusy}>
        {bulkBusy ? 'داره می بنده…' : 'حل شده علامت بزن'}
      </button>
      <button class="link-btn" type="button" onclick={() => (picked = [])}>انتخاب رو بردار</button>
    </div>
  {/if}

  {#if loading && !rows.length}
    <div class="empty-state">گزارش ها دارن میاد…</div>
  {:else if !rows.length}
    <div class="empty-state">
      {#if query.trim()}
        <p>گزارشی با «{query.trim()}» پیدا نشد.</p>
        <button class="btn secondary small" type="button" onclick={() => { query = ''; load(status, 1); }}>جست وجو رو پاک کن</button>
      {:else if status === 'open'}
        <p>گزارش بازی نیست. یعنی هیچ کاربری نگفته لینکی خرابه — همین جا می شینی تا یکی بیاد</p>
      {:else}
        <p>گزارشی با وضعیت «{statusLabel(status)}» نیست.</p>
        <button class="btn secondary small" type="button" onclick={() => load('open', 1)}>برگرد به بازها</button>
      {/if}
    </div>
  {:else}
    <div class="table-wrap">
      <table class="dense">
        <thead>
          <tr>
            <th class="pick">
              <input type="checkbox" aria-label="انتخاب همهٔ گزارش های باز"
                     checked={picked.length > 0 && picked.length === pickable.length}
                     onchange={() => (picked = picked.length === pickable.length ? [] : pickable.map((row) => row.id))}
                     disabled={!pickable.length} />
            </th>
            <th>مطلب</th>
            <th>پارت و دلیل</th>
            <th>گزارش دهنده</th>
            <th>وضعیت</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {#each rows as row (row.id)}
            <tr class:is-selected={picked.includes(row.id)}>
              <td class="pick">
                <input type="checkbox" aria-label={`انتخاب گزارش ${row.listing_title}`} checked={picked.includes(row.id)}
                       disabled={row.status !== 'open'} onchange={() => togglePick(row.id)} />
              </td>
              <td data-label="مطلب">
                <button class="row-title as-link" type="button" onclick={() => (openId = openId === row.id ? null : row.id)} aria-expanded={openId === row.id}>
                  {row.listing_title}
                </button>
                <div class="row-sub" dir="ltr">/{row.listing_slug}</div>
              </td>
              <td data-label="پارت و دلیل">
                <span class="state-pill">{row.part_index ? (row.part_label || `پارت ${row.part_index}`) : 'کل مطلب'}</span>
                <div class="row-sub">{row.reason_label}</div>
              </td>
              <td class="row-sub" data-label="گزارش دهنده">
                {row.reporter}
                {#if row.created_at}<div>{faDate(row.created_at)}</div>{/if}
              </td>
              <td data-label="وضعیت"><span class="state-pill" class:on={row.status === 'open'}>{statusLabel(row.status)}</span></td>
              <td>
                <div class="row-actions">
                  {#if row.status === 'open'}
                    <button class="link-btn strong" type="button" onclick={() => act(row, 'resolve')} disabled={busyId === row.id}>حل شد</button>
                    <button class="link-btn" type="button" onclick={() => act(row, 'ignore')} disabled={busyId === row.id}>نادیده بگیر</button>
                  {/if}
                  <button class="link-btn" type="button" onclick={() => (openId = openId === row.id ? null : row.id)}>
                    {openId === row.id ? 'بستن' : 'جزئیات'}
                  </button>
                </div>
              </td>
            </tr>
            {#if openId === row.id}
              <tr class="detail">
                <td colspan="6">
                  <div class="detail-grid">
                    {#if row.note}
                      <p class="note">{row.note}</p>
                    {:else}
                      <p class="row-sub">گزارش دهنده توضیحی ننوشته؛ فقط پارت و دلیل رو زده</p>
                    {/if}
                    <div class="row-actions">
                      {#if row.listing_slug}
                        <a class="btn secondary small" href={`/downloads/${row.listing_slug}`} target="_blank" rel="noopener">دیدن صفحهٔ مطلب</a>
                      {/if}
                      {#if row.status === 'open'}
                        <button class="btn small" type="button" onclick={() => act(row, 'resolve')} disabled={busyId === row.id}>حل شد</button>
                        <button class="btn secondary small" type="button" onclick={() => act(row, 'ignore')} disabled={busyId === row.id}>نادیده بگیر</button>
                      {:else if row.resolved_at}
                        <span class="row-sub">بسته شد: {faDate(row.resolved_at)}</span>
                      {/if}
                    </div>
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

</div>


<style>
  .filters{display:flex;gap:var(--s1);flex-wrap:wrap}
  .as-link{background:none;border:0;padding:0;text-align:start;cursor:pointer}
  .as-link:hover{color:var(--accent,var(--ink));font-weight:700}
  .note{margin:0;padding:var(--s2) var(--s3);border:0;border-radius:0;
    font-size:var(--fs-meta);line-height:var(--lh-body);color:var(--w-80);white-space:pre-line}
</style>
