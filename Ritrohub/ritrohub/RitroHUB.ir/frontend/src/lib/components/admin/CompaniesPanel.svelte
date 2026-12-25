<script lang="ts">
  /** /admin/companies — the companies / publishers registry: list, create, rename, delete. */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { loadPanel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';

  type CompanyRow = {
    id: number; slug: string; name: string; name_en: string; logo: string; url: string;
    url_path: string; listings_count?: number;
  };

  let rows = $state<CompanyRow[]>([]);
  let query = $state('');
  let loading = $state(true);
  let busy = $state(false);
  let error = $state('');
  let notice = $state('');
  let newName = $state(''); let newNameEn = $state(''); let newLogo = $state(''); let newUrl = $state('');

  async function load() {
    loading = true; error = '';
    try {
      const params = new URLSearchParams();
      if (query.trim()) params.set('q', query.trim());
      const payload = await api<{ items: CompanyRow[] }>(`/api/admin/companies?${params.toString()}`);
      rows = payload.items ?? [];
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'فهرست شرکت ها نیامد؛ یه بار دیگه بزن';
    } finally { loading = false; }
  }

  onMount(() => { loadPanel(); load(); });

  async function create() {
    if (busy || !newName.trim()) return;
    busy = true; error = ''; notice = '';
    try {
      const result = await api<{ company: CompanyRow; message: string }>('/api/admin/companies', {
        method: 'POST',
        body: JSON.stringify({ name: newName.trim(), name_en: newNameEn.trim(), logo: newLogo.trim(), url: newUrl.trim() })
      });
      notice = result.message || 'شرکت ثبت شد.';
      newName = ''; newNameEn = ''; newLogo = ''; newUrl = '';
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ثبت نشد؛ یه بار دیگه بزن';
    } finally { busy = false; }
  }

  async function save(row: CompanyRow) {
    if (busy) return;
    busy = true; error = ''; notice = '';
    try {
      await api(`/api/admin/companies/${row.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ name: row.name, name_en: row.name_en, logo: row.logo, url: row.url })
      });
      notice = `«${row.name}» ذخیره شد.`;
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'ذخیره نشد؛ یه بار دیگه بزن';
    } finally { busy = false; }
  }

  async function remove(row: CompanyRow) {
    if (busy) return;
    if (!confirm(`شرکت «${row.name}» حذف بشه؟`)) return;
    busy = true; error = ''; notice = '';
    try {
      await api(`/api/admin/companies/${row.id}`, { method: 'DELETE' });
      notice = `«${row.name}» حذف شد.`;
      await load();
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'حذف نشد؛ یه بار دیگه بزن';
    } finally { busy = false; }
  }
</script>

<div class="admin-panel">

  {#if error}<p class="error" role="alert">{error}</p>{/if}
  {#if notice}<p class="success" role="status">{notice}</p>{/if}

  <section class="simple-card add-card">
    <h2>شرکت تازه</h2>
    <div class="form-grid">
      <div class="field"><label for="co-name">نام</label><input id="co-name" bind:value={newName} maxlength="80" placeholder="مثلاً Valve یا یوبی سافت" /></div>
      <div class="field"><label for="co-name-en">نام انگلیسی (اختیاری)</label><input id="co-name-en" dir="ltr" bind:value={newNameEn} maxlength="80" placeholder="Valve" /></div>
      <div class="field"><label for="co-logo">آدرس لوگو (اختیاری)</label><input id="co-logo" dir="ltr" bind:value={newLogo} maxlength="1024" placeholder="https://… یا /assets/…" /></div>
      <div class="field"><label for="co-url">آدرس سایت (اختیاری)</label><input id="co-url" dir="ltr" bind:value={newUrl} maxlength="1024" placeholder="https://…" /></div>
    </div>
    <button class="btn small" type="button" onclick={create} disabled={busy || !newName.trim()}>{busy ? 'داره ثبت می کنه…' : 'ثبت شرکت'}</button>
  </section>

  <div class="list-head">
    <span class="list-count">{fa(rows.length)} شرکت</span>
    <form class="list-tools" onsubmit={(event) => { event.preventDefault(); load(); }}>
      <label class="list-search"><input type="search" bind:value={query} maxlength="80" placeholder="اسم شرکت…" aria-label="جست وجوی شرکت" /></label>
      <button class="btn secondary small" type="submit" disabled={loading}>جست وجو</button>
    </form>
  </div>

  {#if loading && !rows.length}
    <div class="empty-state">داره میاد…</div>
  {:else if !rows.length}
    <div class="empty-state">هنوز شرکتی ثبت نشده. اولی رو از کارت بالا بساز.</div>
  {:else}
    <div class="table-wrap">
      <table class="dense company-table">
        <thead><tr><th>نام</th><th>نام انگلیسی</th><th>اسلاگ</th><th>مطلب ها</th><th>لوگو و سایت</th><th></th></tr></thead>
        <tbody>
          {#each rows as row (row.id)}
            <tr>
              <td data-label="نام"><input class="cell-input" bind:value={row.name} maxlength="80" aria-label="نام شرکت" /></td>
              <td data-label="نام انگلیسی"><input class="cell-input" dir="ltr" bind:value={row.name_en} maxlength="80" aria-label="نام انگلیسی" /></td>
              <td data-label="اسلاگ" class="row-sub">
                {#if row.slug}<a href={`/downloads?company=${encodeURIComponent(row.slug)}`} target="_blank" rel="noopener" dir="ltr">/{row.slug}</a>{/if}
              </td>
              <td data-label="مطلب ها" class="num">{fa(row.listings_count ?? 0)}</td>
              <td data-label="لوگو و سایت" class="stack">
                {#if row.logo}<img class="logo-prev" src={row.logo} alt="" loading="lazy" decoding="async" />{/if}
                <input class="cell-input" dir="ltr" bind:value={row.logo} maxlength="1024" placeholder="لوگو" aria-label="لوگو" />
                <input class="cell-input" dir="ltr" bind:value={row.url} maxlength="1024" placeholder="سایت" aria-label="سایت" />
              </td>
              <td data-label="کارها">
                <div class="row-actions">
                  <button class="btn small" type="button" onclick={() => save(row)} disabled={busy}>ذخیره</button>
                  <button class="btn secondary small" type="button" onclick={() => remove(row)} disabled={busy || Number(row.listings_count ?? 0) > 0}
                          title={Number(row.listings_count ?? 0) > 0 ? 'اول از مطلب ها برش دار' : 'حذف'}>حذف</button>
                </div>
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}

</div>


<style>
  .add-card{margin-bottom:var(--s4)}
  .form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:var(--s2);margin-bottom:var(--s3)}
  .cell-input{width:100%;min-width:100px;color:var(--ink);padding:8px 10px;font:inherit;font-size:var(--fs-cap)}
  .cell-input:focus{outline:none}
  .stack{display:grid;gap:4px}
  .logo-prev{height:28px;width:auto;max-width:120px;object-fit:contain}
  .row-actions{display:flex;gap:6px;flex-wrap:wrap}
  @media (hover:none) and (pointer:coarse){.company-table td{min-width:0}.cell-input{font-size:var(--fs-body)}}
</style>
