<script lang="ts">
  /**
   * The panel's one frame: the quiet sidebar, the breadcrumb, the page's title, the page.
   *
   * The sidebar groups the daily content work apart from the owner's space, marks the
   * current section by weight (never by colour) and carries only counts that are real —
   * they come from /api/admin/overview, the same read the page uses. On a narrow screen the
   * sidebar becomes a segmented bar above the content, so the panel keeps one shape
   * everywhere: same paddings, same type scale, same hairline.
   */
  import { onMount } from 'svelte';
  import type { Snippet } from 'svelte';
  import { loadPanel, panel } from '$lib/admin/panel.svelte';
  import { countOf, fa, groupsFor, itemFor } from '$lib/admin/nav';
  import { page } from '$app/state';
  import Dock from '$lib/components/Dock.svelte';

  let {
    section = '',
    title = '',
    description = '',
    children
  }: {
    /** The nav key this page is: it marks the sidebar row and builds the breadcrumb. */
    section?: string;
    title?: string;
    description?: string;
    children?: Snippet;
  } = $props();

  // Pixel icon per panel section; a section with no matching tile keeps its text only.
  const SECTION_ICON: Record<string, string> = {
    home: 'home', downloads: 'download', submissions: 'book-up', publish: 'edit', tags: 'tag',
    companies: 'folder', sources: 'library', reports: 'flag', feedback: 'comment',
    inbox: 'comment', support: 'question', users: 'user', identity: 'image',
    owner: 'puzzle', backup: 'book-down', admins: 'user', media: 'image', analytics: 'eye',
    'bot-files': 'book-down', groups: 'user', 'github-projects': 'link', 'auto-import': 'gamepad'
  };
  const groups = $derived(groupsFor(panel.data?.capabilities));
  const here = $derived(itemFor(section));
  // Release 77: upload and publish screens inside the panel need a signed-in staff
  // account; a guest sees a sign-in prompt instead of the page's forms.
  const signedIn = $derived(Boolean(page.data.currentUser));

  onMount(() => {
    loadPanel();
  });
</script>

<div class="admin-shell">
  <div class="admin-layout">
    <nav class="admin-side" aria-label="بخش‌های پنل">
      {#if !panel.data && panel.loading}
        <p class="row-sub">داره پنل رو باز می‌کنه…</p>
      {:else if !panel.data && panel.error}
        <p class="row-sub">{panel.error}</p>
      {:else}
        {#each groups as group (group.key)}
          <div class="side-group">
            <span>{group.label}</span>
            {#each group.items as item (item.key)}
              {@const badge = countOf(panel.data, item.count)}
              <a class="side-link" href={item.href} aria-current={item.key === section ? 'page' : undefined}>
                <span class="side-name">{#if SECTION_ICON[item.key]}<img loading="lazy" decoding="async" class="px-icon" src={`/assets/icons/pixel/${SECTION_ICON[item.key]}.png`} width="15" height="15" alt="" aria-hidden="true" style="image-rendering:pixelated" />{/if}<span>{item.label}</span></span>
                {#if badge > 0}<span class="n">{fa(badge)}</span>{/if}
              </a>
            {/each}
          </div>
        {/each}
      {/if}
    </nav>

    <div class="admin-main">
      <nav class="crumbs" aria-label="مسیر">
        <a class="crumb-panel" href="/admin">
          <img loading="lazy" decoding="async" class="px-icon" src="/assets/icons/pixel/panel.png" width="15" height="15" alt="" aria-hidden="true" style="image-rendering:pixelated" />
          <span>پنل</span>
        </a>
        {#if here && here.item.key !== 'home'}
          <span class="sep">/</span>
          {#if here.group.key !== 'content'}
            <span>{here.group.label}</span>
            <span class="sep">/</span>
          {/if}
          <span>{here.item.label}</span>
        {/if}
      </nav>

      <header class="admin-head">
        <h1>{title}</h1>
        {#if description}<p>{description}</p>{/if}
      </header>

      <div class="admin-page-body">
        {#if panel.data}
          {@render children?.()}
        {:else if panel.loading}
          <p class="row-sub">داره پنل رو باز می‌کنه…</p>
        {:else if panel.error}
          <div class="simple-card">
            {#if signedIn}
              <h2>دسترسی به پنل باز نیست</h2>
              <p class="muted">{panel.error}</p>
            {:else}
              <h2>برای دیدن این بخش باید وارد حساب بشی</h2>
              <p class="muted">با حساب ادمین یا مالک وارد شو.</p>
              <a class="btn" href="/auth">ورود به حساب</a>
            {/if}
          </div>
        {:else}
          {@render children?.()}
        {/if}
      </div>
    </div>
  </div>
  <Dock currentUser={page.data.currentUser} locale={page.data.locale === 'en' ? 'en' : 'fa'} />
</div>

<style>
  .side-name{display:inline-flex;align-items:center;gap:8px;min-width:0}
  .crumb-panel{display:inline-flex;align-items:center;gap:6px}
  .side-name .px-icon{width:15px;height:15px;vertical-align:0}
  .admin-shell{min-width:0}
  @media (hover:hover) and (pointer:fine){.admin-shell{padding-left:calc(var(--dock-space,180px) + var(--gutter))}}
  .admin-layout{min-width:0}
  .admin-main{min-width:0}
  .admin-page-body{min-width:0;overflow-wrap:anywhere}
  .admin-page-body :global(.table-wrap){width:100%;max-width:100%;overflow-x:auto}
  .admin-page-body :global(table){max-width:100%}
  .admin-page-body :global(.row-actions){display:flex;gap:6px;flex-wrap:wrap}
  .admin-page-body :global(.simple-card),.admin-page-body :global(.block){border:0;border-radius:0;padding:var(--s3) var(--s4);background:var(--surface-2);margin-top:var(--s3)}
  .admin-page-body :global(.simple-card h2),.admin-page-body :global(.block h2){font-family:var(--face-display);font-size:var(--fs-h3);margin:0 0 var(--s2)}
  .admin-page-body :global(input:not([type="checkbox"]):not([type="radio"]):not([type="file"])),.admin-page-body :global(select),.admin-page-body :global(textarea){max-width:100%;min-width:0}
  .admin-page-body :global(.btn),.admin-page-body :global(.link-btn){min-height:34px}
  @media (hover:none) and (pointer:coarse){
    .admin-shell{padding-bottom:calc(76px + env(safe-area-inset-bottom))}
    .admin-page-body :global(.simple-card),.admin-page-body :global(.block){padding:12px}
    .admin-page-body :global(.row-actions .btn){flex:1 1 auto}
    .admin-page-body :global(table.dense){min-width:0}
  }
</style>
