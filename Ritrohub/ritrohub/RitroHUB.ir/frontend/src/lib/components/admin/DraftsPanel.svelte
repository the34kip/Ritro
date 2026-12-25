<script lang="ts">
  /**
   * /admin/drafts — every draft of the whole team (release 50).
   *
   * Someone saves a listing as «در انتظار بررسی» and leaves it half finished. It belongs to
   * the team: every content admin, admin and owner sees every draft here and can open its
   * editor (the deep link /admin/downloads?open=<id>) or look at the draft page itself. It is
   * never public — the draft page is noindex with a «پیش نویس» notice and a member gets 404.
   */
  import { onMount } from 'svelte';
  import { api } from '$lib/api';
  import { loadPanel, panel } from '$lib/admin/panel.svelte';
  import { fa } from '$lib/admin/nav';
  import { faDate } from '$lib/dates';

  type Draft = {
    id: number; slug: string; url?: string; title: string; kind: string; kind_label: string;
    contributor_name?: string; author_name?: string; created_at?: string | null;
    parts_count?: number; editions_count?: number;
  };

  let rows = $state<Draft[]>([]);
  let loading = $state(true);
  let error = $state('');
  let query = $state('');
  let allowed = $derived(Boolean(panel.data?.capabilities?.content));

  async function load() {
    loading = true; error = '';
    try {
      const qs = query.trim() ? `&q=${encodeURIComponent(query.trim())}` : '';
      const payload = await api<{ items: Draft[] }>(`/api/admin/downloads/drafts?limit=100${qs}`);
      rows = payload.items ?? [];
    } catch (cause) {
      error = cause instanceof Error ? cause.message : 'پیش نویس ها نیامد؛ یه بار دیگه بزن';
    } finally {
      loading = false;
    }
  }

  onMount(() => { loadPanel(); load(); });
</script>

<div class="admin-panel">

  {#if !allowed && panel.data}
    <p class="notice">دیدن پیش نویس ها برای حساب تو باز نیست؛ از مالک بخواه روشنش کند.</p>
  {:else}
    <form class="list-tools" onsubmit={(event) => { event.preventDefault(); load(); }}>
      <label class="list-search">
        <input type="search" bind:value={query} maxlength="80" placeholder="عنوان یا سازنده…" aria-label="جست وجو در پیش نویس ها" />
      </label>
      <button class="btn secondary small" type="submit" disabled={loading}>{loading ? 'داره میاد…' : 'جست وجو'}</button>
    </form>

    {#if error}<p class="error" role="alert">{error}</p>{/if}

    {#if loading && !rows.length}
      <div class="empty-state"><p>داره میاد…</p></div>
    {:else if !rows.length}
      <div class="empty-state">
        <p>پیش نویسی نیست. هر مطلبی که از «انتشار» یا ویرایش صف، پیش نویس ذخیره شود این جا می آید.</p>
        <a class="btn" href="/admin/publish">مطلب تازه بساز</a>
      </div>
    {:else}
      <p class="muted small">{fa(rows.length)} پیش نویس</p>
      <ul class="draft-list">
        {#each rows as row (row.id)}
          <li class="dl-card">
            <div class="draft-main">
              <span class="dl-plate">پیش نویس</span>
              <a class="draft-title" href={`/admin/downloads?open=${row.id}`}>{row.title}</a>
              <span class="muted small">
                {row.kind_label || row.kind}
                {#if row.contributor_name || row.author_name} · {row.author_name || row.contributor_name}{/if}
                {#if row.created_at} · {faDate(row.created_at)}{/if}
                {#if row.editions_count} · {fa(row.editions_count)} نسخه{/if}
                {#if row.parts_count} · {fa(row.parts_count)} پارت{/if}
              </span>
            </div>
            <div class="draft-acts">
              <a class="btn small" href={`/admin/downloads?open=${row.id}`}>ویرایش</a>
              {#if row.url}
                <a class="btn secondary small" href={row.url} target="_blank" rel="noopener">دیدن صفحه</a>
              {/if}
            </div>
          </li>
        {/each}
      </ul>
    {/if}
  {/if}

</div>


<style>
  .draft-list{list-style:none;margin:0;padding:0;display:grid;gap:10px}
  .draft-list li{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:12px 14px}
  .draft-main{display:flex;align-items:center;gap:10px;flex-wrap:wrap;min-width:0}
  .draft-title{font-size:var(--fs-body);font-weight:700;color:var(--ink);text-decoration:none}
  .draft-title:hover{color:var(--accent,var(--ink))}
  .draft-acts{display:flex;gap:8px;flex-wrap:wrap}
  .dl-plate{display:inline-flex;align-items:center;min-height:24px;padding:0 8px;border:0;background:var(--accent,var(--ink));color:var(--accent-ink,var(--paper));font-size:var(--fs-cap);font-weight:800}
</style>
