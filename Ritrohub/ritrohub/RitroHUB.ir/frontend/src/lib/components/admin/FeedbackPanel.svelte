<script lang="ts">
  /**
   * /admin/feedback — the general feedback form's queue, in the panel's list shape.
   *
   * One dense row per message: when, what kind, which item, a one-line excerpt and where it
   * stands. A row opens for the whole message, who sent it and the contact they left, and the
   * moves staff need: «خوندم», «حل شد» and back to open, with the note the next person reads.
   * Several messages are marked resolved in one press, keeping each row's own note.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { faDate } from '$lib/dates';
  import Pager from '$lib/components/admin/Pager.svelte';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type Row = {
    id: number; kind: string; kind_label: string; status: string; status_label: string;
    message: string; contact: string; item_label: string; page_url: string;
    listing_id: number | null; listing_slug: string; listing_title: string;
    listing_missing: boolean; note: string; reporter: string; signed_in: boolean;
    handled_by: string; created_at: string | null; updated_at: string | null;
  };
  type Counts = Record<string, number>;

  const TABS: { value: string; label: string }[] = [
    { value: 'open', label: 'باز' },
    { value: 'read', label: 'خونده شده' },
    { value: 'resolved', label: 'حل شده' },
    { value: 'all', label: 'همه' }
  ];

  let rows = $state<Row[]>([]);
  let page = $state(1);
  let pages = $state(1);
  let total = $state(0);
  let counts = $state<Counts>({});
  let kinds = $state<{ value: string; label: string }[]>([]);
  let status = $state('open');
  let kind = $state('');
  let query = $state('');
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let busyId = $state<number | null>(null);
  let bulkBusy = $state(false);
  let openId = $state<number | null>(null);
  let notes = $state<Record<number, string>>({});
  let picked = $state<number[]>([]);

  const statusLabel = (value: string) =>
    ({ open: 'باز', read: 'خونده شده', resolved: 'حل شده' } as Record<string, string>)[value] ?? value;

  const pickable = $derived(rows.filter((row) => row.status !== 'resolved'));
  const excerpt = (text: string) => (text.length > 84 ? `${text.slice(0, 84)}…` : text);

  onMount(() => {
    loadPanel();
    load('open', '');
  });

  async function load(next = status, nextKind = kind, nextPage = page) {
    loading = true;
    error = '';
    try {
      const params = new URLSearchParams({
        status: next, q: query.trim(), page: String(nextPage), per_page: '30'
      });
      if (nextKind) params.set('kind', nextKind);
      const payload = await api<{
        items: Row[]; counts: Counts;
        kinds: { value: string; label: string }[]; statuses: { value: string; label: string }[];
        total: number; pages: number; page: number;
      }>(`/api/admin/feedback?${params.toString()}`);
      rows = payload.items ?? [];
      counts = payload.counts ?? {};
      if (payload.kinds?.length) kinds = payload.kinds;
      page = payload.page ?? nextPage;
      pages = payload.pages ?? 1;
      total = payload.total ?? rows.length;
      status = next;
      kind = nextKind;
      picked = [];
      notes = Object.fromEntries(rows.map((row) => [row.id, row.note ?? '']));
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'پیام ها نیامد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  async function act(row: Row, next: 'open' | 'read' | 'resolved') {
    if (busyId) return;
    busyId = row.id; error = ''; notice = '';
    try {
      await api(`/api/admin/feedback/${row.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ status: next, note: (notes[row.id] ?? '').trim() })
      });
      notice = next === 'resolved' ? 'حل شده علامت خورد' : next === 'read' ? 'خونده شده علامت خورد' : 'برگشت به صف باز';
      await load(status, kind, page);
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
        await api(`/api/admin/feedback/${id}`, {
          method: 'PATCH',
          body: JSON.stringify({ status: 'resolved', note: (notes[id] ?? '').trim() })
        });
        done += 1;
      } catch { /* the row keeps its state; the notice counts what went through */ }
    }
    await load(status, kind, page);
    loadPanel(true);
    bulkBusy = false;
    notice = done ? `${fa(done)} پیام حل شده علامت خورد` : 'هیچ پیامی بسته نشد؛ یه بار دیگه بزن';
  }

  function togglePick(id: number) {
    picked = picked.includes(id) ? picked.filter((row) => row !== id) : [...picked, id];
  }
</script>

<div class="admin-panel">

  <div class="list-head">
    <span class="list-count">{fa(total)} پیام</span>
    <div class="filters">
      {#each TABS as tab (tab.value)}
        <button class="chip" class:active={status === tab.value} type="button" onclick={() => load(tab.value, kind, 1)}>
          {tab.label}
          <small>{fa(tab.value === 'all' ? Object.values(counts).reduce((sum, n) => sum + Number(n || 0), 0) : (counts[tab.value] ?? 0))}</small>
        </button>
      {/each}
    </div>
    <form class="list-tools" onsubmit={(event) => { event.preventDefault(); load(status, kind, 1); }}>
      <label class="kind-filter">
        <span>نوع</span>
        <select value={kind} onchange={(event) => load(status, event.currentTarget.value, 1)}>
          <option value="">همه</option>
          {#each kinds as row (row.value)}<option value={row.value}>{row.label}</option>{/each}
        </select>
      </label>
      <label class="list-search">
        <input type="search" bind:value={query} maxlength="80" placeholder="متن، فرستنده یا مطلب…" aria-label="جست وجو در پیام ها" />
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
    <div class="empty-state">پیام ها دارن میاد…</div>
  {:else if !rows.length}
    <div class="empty-state">
      {#if query.trim()}
        <p>پیامی با «{query.trim()}» پیدا نشد.</p>
        <button class="btn secondary small" type="button" onclick={() => { query = ''; load(status, kind, 1); }}>جست وجو رو پاک کن</button>
      {:else}
        <p>پیامی با این فیلتر نیست. فرم بازخورد تو <a href="/support">/feedback</a> برای همه بازه؛ هر چی بیاد همین جا می نشینه</p>
        <button class="btn secondary small" type="button" onclick={() => { kind = ''; query = ''; load('all', '', 1); }}>همهٔ پیام ها</button>
      {/if}
    </div>
  {:else}
    <div class="table-wrap">
      <table class="dense">
        <thead>
          <tr>
            <th class="pick">
              <input type="checkbox" aria-label="انتخاب همهٔ پیام های باز"
                     checked={picked.length > 0 && picked.length === pickable.length}
                     onchange={() => (picked = picked.length === pickable.length ? [] : pickable.map((row) => row.id))}
                     disabled={!pickable.length} />
            </th>
            <th>تاریخ</th>
            <th>نوع</th>
            <th>مطلب</th>
            <th>پیام</th>
            <th>وضعیت</th>
          </tr>
        </thead>
        <tbody>
          {#each rows as row (row.id)}
            <tr class:is-selected={picked.includes(row.id)}>
              <td class="pick">
                <input type="checkbox" aria-label={`انتخاب پیام ${row.id}`} checked={picked.includes(row.id)}
                       disabled={row.status === 'resolved'} onchange={() => togglePick(row.id)} />
              </td>
              <td class="row-sub" data-label="تاریخ">{row.created_at ? faDate(row.created_at) : '—'}</td>
              <td data-label="نوع"><span class="state-pill">{row.kind_label}</span></td>
              <td class="row-sub" data-label="مطلب">
                {#if row.listing_slug}
                  <span dir="ltr">/{row.listing_slug}</span>
                {:else if row.item_label}
                  {row.item_label}
                {:else}
                  بدون مطلب
                {/if}
              </td>
              <td data-label="پیام">
                <button class="row-title as-link" type="button" onclick={() => (openId = openId === row.id ? null : row.id)} aria-expanded={openId === row.id}>
                  {excerpt(row.message)}
                </button>
              </td>
              <td data-label="وضعیت"><span class="state-pill" class:on={row.status === 'open'}>{statusLabel(row.status)}</span></td>
            </tr>
            {#if openId === row.id}
              <tr class="detail">
                <td colspan="6">
                  <div class="detail-grid">
                    <p class="message">{row.message}</p>
                    <div class="facts">
                      <span>{row.reporter}{#if row.signed_in} (وارد شده){/if}</span>
                      {#if row.contact}<span dir="ltr">{row.contact}</span>{/if}
                      {#if row.page_url}<span dir="ltr" class="page-url">{row.page_url}</span>{/if}
                      {#if row.handled_by}<span>دست: {row.handled_by}</span>{/if}
                      {#if row.listing_slug}
                        <a class="link-btn" href={`/downloads/${row.listing_slug}`} target="_blank" rel="noopener">
                          {row.listing_title || row.listing_slug}
                        </a>
                      {:else if row.listing_missing}
                        <span>مطلبش پاک شده</span>
                      {/if}
                    </div>
                    <div class="field">
                      <label for={`fb-note-${row.id}`}>یادداشت</label>
                      <input id={`fb-note-${row.id}`} bind:value={notes[row.id]} maxlength="1000"
                             placeholder="چی کارش کردی؛ برای نفر بعدی" />
                    </div>
                    <div class="row-actions">
                      {#if row.status !== 'read' && row.status !== 'resolved'}
                        <button class="btn secondary small" type="button" onclick={() => act(row, 'read')} disabled={busyId === row.id}>خوندم</button>
                      {/if}
                      {#if row.status !== 'resolved'}
                        <button class="btn small" type="button" onclick={() => act(row, 'resolved')} disabled={busyId === row.id}>حل شد</button>
                      {:else}
                        <button class="btn secondary small" type="button" onclick={() => act(row, 'open')} disabled={busyId === row.id}>برگردون به باز</button>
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
    <Pager {page} {pages} {total} perPage={30} onpage={(next) => load(status, kind, next)} />
  {/if}

</div>


<style>
  .filters{display:flex;gap:var(--s1);flex-wrap:wrap}
  .kind-filter{display:flex;align-items:center;gap:6px;font-size:var(--fs-cap);color:var(--w-56)}
  .kind-filter select{min-height:32px;width:auto;padding:0 8px;font-size:var(--fs-cap)}
  .as-link{background:none;border:0;padding:0;text-align:start;cursor:pointer;line-height:1.7}
  .as-link:hover{color:var(--accent,var(--ink));font-weight:700}
  .message{margin:0;white-space:pre-line;line-height:var(--lh-body);font-size:var(--fs-body);color:var(--ink)}
  .facts{display:flex;gap:var(--s3);flex-wrap:wrap;align-items:center;font-size:var(--fs-cap);color:var(--w-56)}
  .page-url{max-width:340px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
</style>
