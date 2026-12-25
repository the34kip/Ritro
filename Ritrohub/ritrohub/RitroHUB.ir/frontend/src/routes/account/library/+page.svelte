<script lang="ts">
  /**
   * /account/library — Steam-style library: a 280px sidebar (home link, count, kind
   * filters, search, game rows with 16px pixel icons) beside a 2:3 capsule grid of the
   * saved items. Reads GET /api/account/library; removing uses the same toggle the rest
   * of the site uses.
   */
  import Seo from '$lib/components/Seo.svelte';
  import { ROBOTS_PRIVATE } from '$lib/seo';
  import { onMount } from 'svelte';
  import { api, type LibraryItem } from '$lib/api';
  import { listingPath } from '$lib/urls';

  let { data } = $props();
  let locale = $derived((data as any).locale === 'en' ? 'en' : 'fa');
  let items = $state<LibraryItem[]>([]);
  let loading = $state(true);
  let error = $state('');
  let busy = $state('');
  let query = $state('');
  let kindFilter = $state('');

  const fa = (v: number) => Number(v || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');
  const KIND_FA: Record<string, string> = { game: 'بازی', mod: 'مود', localization: 'فارسی ساز', tool: 'ابزار', featured: 'ویژه' };
  const KIND_EN: Record<string, string> = { game: 'Game', mod: 'Mod', localization: 'Localization', tool: 'Tool', featured: 'Featured' };
  const KIND_ICON: Record<string, string> = { game: 'gamepad', mod: 'puzzle', localization: 'persian-maker', tool: 'tools', featured: 'star' };
  function kindLabel(k: string) { return locale === 'en' ? (KIND_EN[k] ?? k) : (KIND_FA[k] ?? k); }
  function iconFor(k: string) { return KIND_ICON[k] ?? 'gamepad'; }

  let kinds = $derived.by(() => {
    const map = new Map<string, number>();
    for (const it of items) {
      const k = String((it as any).kind || 'game');
      map.set(k, (map.get(k) || 0) + 1);
    }
    return [...map.entries()].map(([kind, count]) => ({ kind, count, label: kindLabel(kind) }));
  });

  let shown = $derived.by(() => {
    const q = query.trim().toLowerCase();
    return items.filter((it: any) => {
      if (kindFilter && String(it.kind || 'game') !== kindFilter) return false;
      if (q && !String(it.title || '').toLowerCase().includes(q)) return false;
      return true;
    });
  });

  async function load() {
    loading = true;
    error = '';
    try {
      const r = await api<{ items: LibraryItem[] }>('/api/account/library');
      items = r.items ?? [];
    } catch (e) {
      error = e instanceof Error ? e.message : 'برای دیدن کتابخانه ات وارد شو';
    } finally {
      loading = false;
    }
  }

  async function remove(slug: string) {
    if (busy) return;
    busy = slug;
    error = '';
    try {
      await api(`/api/downloads/${encodeURIComponent(slug)}/library`, { method: 'POST' });
      items = items.filter((it) => it.slug !== slug);
    } catch (e) {
      error = e instanceof Error ? e.message : 'از کتابخانه برداشته نشد؛ یه بار دیگه بزن';
    } finally {
      busy = '';
    }
  }

  onMount(load);
</script>

<Seo
  title={locale === 'en' ? 'Library | Ritrohub' : 'کتابخانه | ریتروهاب'}
  description="این صفحه خصوصی است و در نتایج جست وجو نمی آید."
  path="/account/library"
  robots={ROBOTS_PRIVATE}
/>

<section class="page-wrap lib-page">
  <div class="lib-shell">
    <aside class="lib-side" aria-label={locale === 'en' ? 'Library navigation' : 'ناوبری کتابخانه'}>
      <a class="lib-side-home" href="/" aria-current={false}>
        <img class="px-icon" src="/assets/icons/pixel/home.png" width="16" height="16" alt="" aria-hidden="true" />
        <span>{locale === 'en' ? 'Home' : 'خانه'}</span>
      </a>
      <div class="lib-side-title">
        <span>{locale === 'en' ? 'Library' : 'کتابخانه'}</span>
        <b class="num">{fa(items.length)}</b>
      </div>
      <input class="lib-side-search" type="search" bind:value={query} placeholder={locale === 'en' ? 'Search the library' : 'جست وجو در کتابخانه'} aria-label={locale === 'en' ? 'Search the library' : 'جست وجو در کتابخانه'} />
      <div class="lib-kinds">
        <button type="button" class="lib-kind" class:is-active={!kindFilter} onclick={() => (kindFilter = '')}>{locale === 'en' ? 'All' : 'همه'} <small class="num">{fa(items.length)}</small></button>
        {#each kinds as k (k.kind)}
          <button type="button" class="lib-kind" class:is-active={kindFilter === k.kind} onclick={() => (kindFilter = k.kind)}>{k.label} <small class="num">{fa(k.count)}</small></button>
        {/each}
      </div>
      <nav class="lib-side-list" aria-label={locale === 'en' ? 'Library items' : 'آیتم های کتابخانه'}>
        {#each shown as it (it.slug)}
          <a class="lib-side-row" href={listingPath(it as any)}>
            <img class="px-icon" src={`/assets/icons/pixel/${iconFor(String((it as any).kind || 'game'))}.png`} width="16" height="16" alt="" aria-hidden="true" />
            <span class="lib-side-name"><bdi dir="auto">{it.title}</bdi></span>
          </a>
        {/each}
      </nav>
    </aside>

    <div class="lib-main">
      <header class="lib-head">
        <h1>{locale === 'en' ? 'My library' : 'کتابخانهٔ من'}</h1>
        <span class="lib-count"><bdi class="num">{fa(shown.length)}</bdi> / <bdi class="num">{fa(items.length)}</bdi></span>
      </header>

      {#if error}<p class="error" role="alert">{error} <a class="lib-login-link" href="/auth">ورود</a></p>{/if}
      {#if loading}
        <p class="muted">{locale === 'en' ? 'Loading…' : 'داره می خونه…'}</p>
      {:else if shown.length}
        <div class="lib-grid">
          {#each shown as item (item.slug)}
            <article class="ptile lib-card">
              <a class="ptile-media" href={listingPath(item as any)} aria-label={item.title}>
                {#if item.cover}
                  <img src={item.cover} alt="" loading="lazy" decoding="async" />
                {:else}
                  <span class="ptile-letter">{(item.title || 'R').trim().slice(0, 1).toUpperCase()}</span>
                {/if}
              </a>
              <div class="ptile-body">
                <a class="ptile-title" href={listingPath(item as any)}><bdi dir="auto">{item.title}</bdi></a>
                <div class="ptile-meta">
                  <span class="ptile-kind">{item.kind_label || kindLabel(String((item as any).kind || 'game'))}</span>
                  {#if (item as any).file_size_label}<span>· {(item as any).file_size_label}</span>{/if}
                </div>
              </div>
              <button class="lib-remove" type="button" disabled={busy === item.slug}
                      title={locale === 'en' ? 'Remove from library' : 'برداشتن از کتابخانه'}
                      aria-label={locale === 'en' ? 'Remove from library' : 'برداشتن از کتابخانه'}
                      onclick={() => remove(item.slug)}>
                <img class="px-icon" src="/assets/icons/pixel/x.png" width="14" height="14" alt="" aria-hidden="true" />
              </button>
            </article>
          {/each}
        </div>
      {:else if !error && !loading}
        <div class="empty-state ic-bookmark">
          <p>{locale === 'en' ? 'Nothing saved yet. Open a listing and press the bookmark to keep it in your library.' : 'کتابخانه ات خالیه؛ یه مطلب رو باز کن و نشانک بزن تا این جا بمونه.'}</p>
          <a class="btn" href="/downloads">{locale === 'en' ? 'Browse downloads' : 'دیدن دانلودها'}</a>
        </div>
      {/if}
    </div>
  </div>
</section>

<style>
  .lib-page{display:block}
  .lib-shell{display:grid;grid-template-columns:280px minmax(0,1fr);gap:0;align-items:start;min-height:60vh}
  .lib-side{position:sticky;top:calc(var(--header-h) + 16px);background:var(--surface-2);padding:20px 14px;display:grid;gap:10px;align-content:start;border-inline-end:1px solid var(--c-line,#1a1a1a)}
  .lib-side-home,.lib-side-row{display:flex;align-items:center;gap:10px;min-height:40px;padding:0 12px;color:var(--w-56);font-size:var(--fs-meta);text-decoration:none}
  .lib-side-home:hover,.lib-side-row:hover{background:var(--surface-3);color:var(--ink)}
  .lib-side-title{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:4px 12px 0;font-family:var(--face-display);font-size:11px;letter-spacing:.14em;color:var(--w-38);text-transform:uppercase}
  .lib-side-title b{color:var(--accent);font-size:12px;letter-spacing:0}
  .lib-side-search{height:38px;background:var(--surface-3);border:1px solid var(--field-border)}
  .lib-kinds{display:flex;flex-wrap:wrap;gap:4px}
  .lib-kind{display:inline-flex;align-items:center;gap:5px;min-height:30px;padding:0 9px;background:var(--surface-3);color:var(--w-56);font-size:11.5px}
  .lib-kind:hover{color:var(--ink)}
  .lib-kind.is-active{background:var(--accent);color:var(--accent-ink);font-weight:700}
  .lib-side-list{display:grid;gap:0;max-height:calc(100vh - 420px);min-height:120px;overflow:auto;margin:0 -14px;padding:4px 0;border-top:1px solid var(--c-line,#1a1a1a)}
  .lib-side-row{min-height:38px;padding:0 20px;font-size:13px}
  .lib-side-row .px-icon{opacity:.72}
  .lib-side-name{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .lib-main{padding:22px 0 10px 24px}
  [dir="ltr"] .lib-main{padding:22px 24px 10px 0}
  .lib-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin:0 0 14px}
  .lib-head h1{font-size:var(--fs-h2);margin:0}
  .lib-count{font-size:12.5px;color:var(--w-56)}
  .lib-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(176px,1fr));gap:22px 14px}
  .lib-card{position:relative}
  .lib-card .ptile-media{display:block;background:var(--surface-2)}
  .lib-remove{position:absolute;top:6px;inset-inline-start:6px;width:28px;height:28px;display:grid;place-items:center;background:rgba(0,0,0,.72);color:var(--ink);z-index:3;opacity:0;transition:opacity .15s ease,background-color .15s ease}
  .lib-card:hover .lib-remove,.lib-card:focus-within .lib-remove{opacity:1}
  .lib-remove:hover{background:var(--accent)}
  .lib-remove:hover .px-icon{filter:var(--accent-icon-filter,brightness(0))}
  .lib-remove:disabled{opacity:.4}
  .lib-login-link{color:var(--accent);text-decoration:underline}
  @media (hover:none) and (pointer:coarse){
    .lib-shell{grid-template-columns:1fr}
    .lib-side{position:static;border-inline-end:0;padding:12px}
    .lib-side-list{max-height:240px}
    .lib-main{padding:14px 0 0}
    .lib-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:18px 12px}
    .lib-remove{opacity:1;width:36px;height:36px}
  }
  @media (max-width:760px) and (hover:hover){
    .lib-shell{grid-template-columns:220px minmax(0,1fr)}
  }
</style>
