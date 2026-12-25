<script lang="ts">
  /**
   * /admin/tags — the tag registry, in the panel's one list shape.
   *
   * A tag a normal user invents waits until it is approved; until then it is kept on the
   * listing but not counted publicly. Approving, taking an approval back, renaming (which
   * rewrites the name on every listing) and merging two spellings of one thing all live in
   * the row's own details. Several pending tags are approved in one press.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import { api, type TagItem } from '$lib/api';
  import AdminShell from '$lib/components/admin/AdminShell.svelte';
  import Pager from '$lib/components/admin/Pager.svelte';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type Counts = { all: number; approved: number; pending: number };

  let rows = $state<TagItem[]>([]);
  let page = $state(1);
  let pages = $state(1);
  let total = $state(0);
  let counts = $state<Counts>({ all: 0, approved: 0, pending: 0 });
  let status = $state('all');
  let query = $state('');
  let loading = $state(true);
  let error = $state('');
  let notice = $state('');
  let busyId = $state<number | null>(null);
  let bulkBusy = $state(false);
  let openId = $state<number | null>(null);
  let draftName = $state<Record<number, string>>({});
  let draftAliases = $state<Record<number, string>>({});
  let mergeTarget = $state<Record<number, string>>({});
  let picked = $state<number[]>([]);

  const pendingRows = $derived(rows.filter((row) => !row.approved));

  onMount(() => {
    loadPanel();
    load('all', '');
  });

  async function load(next = status, q = query, nextPage = page) {
    loading = true;
    error = '';
    try {
      const params = new URLSearchParams({ status: next, q, page: String(nextPage), per_page: '30' });
      const payload = await api<{ items: TagItem[]; counts: Counts; total: number; pages: number; page: number }>(`/api/admin/tags?${params.toString()}`);
      rows = payload.items ?? [];
      counts = payload.counts ?? { all: 0, approved: 0, pending: 0 };
      page = payload.page ?? nextPage;
      pages = payload.pages ?? 1;
      total = payload.total ?? rows.length;
      status = next;
      picked = [];
      draftName = Object.fromEntries(rows.map((row) => [row.id, row.name]));
      draftAliases = Object.fromEntries(rows.map((row) => [row.id, (row.aliases ?? []).join(', ')]));
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'برچسب ها نیامد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  async function setApproved(row: TagItem, approved: boolean) {
    if (busyId) return;
    busyId = row.id; error = ''; notice = '';
    try {
      await api(`/api/admin/tags/${row.id}/approve`, { method: 'POST', body: JSON.stringify({ approved }) });
      notice = approved ? `برچسب «${row.name}» تأیید شد و از حالا عمومیه` : `تأیید «${row.name}» برداشته شد`;
      await load(status, query, page);
      loadPanel(true);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'وضعیت عوض نشد؛ یه بار دیگه بزن';
    } finally {
      busyId = null;
    }
  }

  async function approvePicked() {
    if (bulkBusy || !picked.length) return;
    bulkBusy = true; error = ''; notice = '';
    let done = 0;
    for (const id of picked) {
      try {
        await api(`/api/admin/tags/${id}/approve`, { method: 'POST', body: JSON.stringify({ approved: true }) });
        done += 1;
      } catch { /* the row stays pending; the notice counts what went through */ }
    }
    await load(status, query, page);
    loadPanel(true);
    bulkBusy = false;
    notice = done ? `${fa(done)} برچسب تأیید شد` : 'هیچ برچسبی تأیید نشد؛ یه بار دیگه بزن';
  }

  async function save(row: TagItem) {
    if (busyId) return;
    const name = (draftName[row.id] ?? row.name).trim();
    const aliases = (draftAliases[row.id] ?? '').split(/[,،\n]/).map((value) => value.trim()).filter(Boolean);
    busyId = row.id; error = ''; notice = '';
    try {
      await api(`/api/admin/tags/${row.id}`, { method: 'PATCH', body: JSON.stringify({ name, aliases }) });
      notice = `«${name}» ذخیره شد`;
      await load(status, query, page);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'برچسب ذخیره نشد؛ یه بار دیگه بزن';
    } finally {
      busyId = null;
    }
  }

  async function merge(row: TagItem) {
    const target = Number(mergeTarget[row.id] ?? 0);
    if (!target) { error = 'برچسب مقصد رو انتخاب کن'; return; }
    if (busyId) return;
    busyId = row.id; error = ''; notice = '';
    try {
      const result = await api<{ rewritten_listings: number; tag: TagItem }>('/api/admin/tags/merge', {
        method: 'POST', body: JSON.stringify({ source_id: row.id, target_id: target })
      });
      notice = `«${row.name}» تو «${result.tag.name}» ادغام شد؛ ${fa(result.rewritten_listings)} مطلب بازنویسی شد`;
      await load(status, query, page);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ادغام نشد؛ یه بار دیگه بزن';
    } finally {
      busyId = null;
    }
  }

  let purgeBusy = $state(false);

  async function purgeUnused() {
    if (purgeBusy) return;
    purgeBusy = true; error = ''; notice = '';
    try {
      const result = await api<{ removed: number }>('/api/admin/tags/purge', { method: 'POST', body: JSON.stringify({}) });
      notice = result.removed
        ? `${fa(result.removed)} برچسب بی استفاده پاک شد`
        : 'برچسب بی استفاده ای نبود';
      await load(status, query, 1);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'پاک سازی انجام نشد؛ یه بار دیگه بزن';
    } finally {
      purgeBusy = false;
    }
  }

  function togglePick(id: number) {
    picked = picked.includes(id) ? picked.filter((row) => row !== id) : [...picked, id];
  }
</script>

<Seo
  title="مدیریت برچسب ها | ریتروهاب"
  description="این صفحه خصوصی است و در نتایج جست وجو نمی آید."
  path="/admin/tags"
  robots={ROBOTS_PRIVATE}
/>

<AdminShell section="tags" title="برچسب ها"
  description="برچسبی که یه کاربر می سازه «در انتظار» می مونه. با تأیید، عمومیه می شه؛ تغییر نام روی همهٔ مطلب ها بازنویسی می شه و ادغام دو املای یه چیز رو یکی می کنه.">
  <div class="list-head">
    <span class="list-count">{fa(total)} برچسب</span>
    <div class="filters">
      <button class="chip" class:active={status === 'all'} type="button" onclick={() => load('all', query, 1)}>همه <small>{fa(counts.all)}</small></button>
      <button class="chip" class:active={status === 'approved'} type="button" onclick={() => load('approved', query, 1)}>تأییدشده <small>{fa(counts.approved)}</small></button>
      <button class="chip" class:active={status === 'pending'} type="button" onclick={() => load('pending', query, 1)}>در انتظار <small>{fa(counts.pending)}</small></button>
    </div>
    <button class="btn secondary small" type="button" onclick={purgeUnused} disabled={purgeBusy}>
      {purgeBusy ? 'داره پاک می کنه…' : 'پاک کردن برچسب های بی استفاده'}
    </button>
    <form class="list-tools" onsubmit={(event) => { event.preventDefault(); load(status, query, 1); }}>
      <label class="list-search">
        <input type="search" bind:value={query} maxlength="40" placeholder="دنبال یه برچسب بگرد…" aria-label="جست وجوی برچسب" />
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
      <button class="btn small" type="button" onclick={approvePicked} disabled={bulkBusy}>
        {bulkBusy ? 'داره تأیید می کنه…' : 'تأیید همه'}
      </button>
      <button class="link-btn" type="button" onclick={() => (picked = [])}>انتخاب رو بردار</button>
    </div>
  {/if}

  {#if loading && !rows.length}
    <div class="empty-state">برچسب ها دارن میاد…</div>
  {:else if !rows.length}
    <div class="empty-state">
      {#if query.trim()}
        <p>برچسبی با «{query.trim()}» پیدا نشد.</p>
        <button class="btn secondary small" type="button" onclick={() => { query = ''; load(status, '', 1); }}>جست وجو رو پاک کن</button>
      {:else if status === 'pending'}
        <p>هیچ برچسبی منتظر تأیید نیست. برچسب تازه وقتی یه کاربر تو فرم انتشار بنویسه ساخته می شه</p>
      {:else}
        <p>هنوز برچسبی ثبت نشده. اولین برچسب با ثبت یه مطلب و نوشتن برچسبش ساخته می شه</p>
        <a class="btn" href="/admin/publish">رفتن به انتشار</a>
      {/if}
    </div>
  {:else}
    <div class="table-wrap">
      <table class="dense">
        <thead>
          <tr>
            <th class="pick">
              <input type="checkbox" aria-label="انتخاب همهٔ برچسب های در انتظار"
                     checked={picked.length > 0 && picked.length === pendingRows.length}
                     onchange={() => (picked = picked.length === pendingRows.length ? [] : pendingRows.map((row) => row.id))}
                     disabled={!pendingRows.length} />
            </th>
            <th>برچسب</th>
            <th>استفاده</th>
            <th>وضعیت</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {#each rows as row (row.id)}
            <tr class:is-selected={picked.includes(row.id)}>
              <td class="pick">
                <input type="checkbox" aria-label={`انتخاب ${row.name}`} checked={picked.includes(row.id)}
                       disabled={row.approved} onchange={() => togglePick(row.id)} />
              </td>
              <td data-label="برچسب">
                <button class="row-title as-link" type="button" onclick={() => (openId = openId === row.id ? null : row.id)} aria-expanded={openId === row.id}>
                  {row.name}
                </button>
                <div class="row-sub" dir="ltr">/tags/{row.slug}</div>
              </td>
              <td class="num" data-label="استفاده">{fa(row.usage_count)} مطلب</td>
              <td data-label="وضعیت"><span class="state-pill" class:on={row.approved}>{row.approved ? 'تأییدشده' : 'در انتظار تأیید'}</span></td>
              <td>
                <div class="row-actions">
                  {#if row.approved}
                    <button class="link-btn" type="button" onclick={() => setApproved(row, false)} disabled={busyId === row.id}>برداشتن تأیید</button>
                  {:else}
                    <button class="link-btn strong" type="button" onclick={() => setApproved(row, true)} disabled={busyId === row.id}>تأیید</button>
                  {/if}
                  <button class="link-btn" type="button" onclick={() => (openId = openId === row.id ? null : row.id)}>
                    {openId === row.id ? 'بستن' : 'ویرایش'}
                  </button>
                </div>
              </td>
            </tr>
            {#if openId === row.id}
              <tr class="detail">
                <td colspan="5">
                  <div class="detail-grid">
                    <div class="fields">
                      <label class="field">
                        <span class="label">نام</span>
                        <input bind:value={draftName[row.id]} maxlength="60" dir="auto" />
                      </label>
                      <label class="field">
                        <span class="label">اسم های دیگه (با کاما)</span>
                        <input bind:value={draftAliases[row.id]} maxlength="300" dir="auto" placeholder="مثلاً Deadlock Mod" />
                      </label>
                    </div>
                    <p class="hint">تغییر نام، برچسب رو روی همهٔ مطلب ها بازنویسی می کنه</p>
                    <div class="row-actions">
                      <button class="btn small" type="button" onclick={() => save(row)} disabled={busyId === row.id}>ذخیرهٔ نام و اسم ها</button>
                      <span class="merge">
                        <select bind:value={mergeTarget[row.id]} aria-label={`ادغام ${row.name} در`}>
                          <option value="">ادغام تو…</option>
                          {#each rows.filter((other) => other.id !== row.id) as other (other.id)}
                            <option value={other.id}>{other.name}</option>
                          {/each}
                        </select>
                        <button class="btn secondary small" type="button" onclick={() => merge(row)} disabled={busyId === row.id}>ادغام</button>
                      </span>
                    </div>
                    <p class="hint">ادغام، این برچسب رو پاک می کنه و مطالبش رو به برچسب مقصد می بره</p>
                  </div>
                </td>
              </tr>
            {/if}
          {/each}
        </tbody>
      </table>
    </div>
    <Pager {page} {pages} {total} perPage={30} onpage={(next) => load(status, query, next)} />
  {/if}
</AdminShell>

<style>
  .filters{display:flex;gap:var(--s1);flex-wrap:wrap}
  .as-link{background:none;border:0;padding:0;text-align:start;cursor:pointer}
  .as-link:hover{color:var(--accent,var(--ink));font-weight:700}
  .fields{display:grid;grid-template-columns:1fr 1.4fr;gap:var(--s3)}
  .field{margin:0}
  .field .label{display:block;margin-bottom:4px}
  .merge{display:inline-flex;align-items:center;gap:var(--s1)}
  .merge select{min-height:32px;width:auto;min-width:170px;padding:0 8px;font-size:var(--fs-cap)}
  @media(max-width:760px){.fields{grid-template-columns:1fr}.merge{flex-wrap:wrap}}
</style>
